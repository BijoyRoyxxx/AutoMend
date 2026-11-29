import json
from pathlib import Path
import litellm

from app.agents.state import AgentState
from app.config import get_settings
from app.parser.ast_indexer import find_symbol, get_repo_tree, read_file_lines
from app.sandbox.manager import SandboxManager
from app.vcs.github_client import GitHubClient


def _call_llm_json(system_prompt: str, user_prompt: str) -> dict:
    settings = get_settings()
    kwargs: dict = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
    }
    if settings.gemini_api_key and settings.llm_model.startswith("gemini/"):
        kwargs["api_key"] = settings.gemini_api_key
    elif settings.openai_api_key:
        kwargs["api_key"] = settings.openai_api_key
    if settings.ollama_api_base and settings.llm_model.startswith("ollama/"):
        kwargs["api_base"] = settings.ollama_api_base

    resp = litellm.completion(**kwargs)
    raw = resp.choices[0].message.content or "{}"
    # Strip markdown code fences if present
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        first_newline = cleaned.index("\n") if "\n" in cleaned else 3
        cleaned = cleaned[first_newline + 1:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()
    # Find the outermost JSON object by matching balanced braces
    start = cleaned.find("{")
    if start == -1:
        return json.loads(raw)
    depth, end = 0, start
    for i in range(start, len(cleaned)):
        if cleaned[i] == "{":
            depth += 1
        elif cleaned[i] == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    return json.loads(cleaned[start:end + 1])


def _safe_repo_path(repo_dir: str, rel_path: str) -> Path:
    root = Path(repo_dir).resolve()
    target = (root / rel_path).resolve()
    if root not in target.parents and target != root:
        raise ValueError(f"Unsafe path outside repository: {rel_path}")
    return target


def _read_context_files(repo_dir: str, files: list[str], max_lines: int = 200) -> str:
    chunks: list[str] = []
    for rel in files[:5]:
        try:
            content = read_file_lines(repo_dir, rel, start_line=1, end_line=max_lines)
            chunks.append(f"### {rel}\n{content}")
        except (FileNotFoundError, ValueError):
            continue
    return "\n\n".join(chunks)


def planner_node(state: AgentState) -> dict:
    logs = list(state.get("logs", []))
    logs.append("[planner] Scanning repository tree and locating relevant symbols...")
    tree = get_repo_tree(state["repo_dir"])

    system = (
        "You are a senior software engineer diagnosing a bug. "
        "Return strict JSON with keys: plan (string), target_files (list of relative paths), symbols (list of symbol names)."
    )
    user = (
        f"Issue Title: {state['issue_title']}\n"
        f"Issue Body:\n{state['issue_body']}\n\n"
        f"Repository Tree:\n{tree}"
    )
    data = _call_llm_json(system, user)
    target_files = data.get("target_files", [])
    symbols = data.get("symbols", [])

    for sym in symbols[:5]:
        hits = find_symbol(state["repo_dir"], sym)
        for hit in hits:
            if hit["file"] not in target_files:
                target_files.append(hit["file"])

    logs.append(f"[planner] Plan ready. Target files: {target_files}")
    return {
        "plan": data.get("plan", ""),
        "target_files": target_files,
        "logs": logs,
        "status": "planned",
    }


def reproducer_node(state: AgentState) -> dict:
    logs = list(state.get("logs", []))
    logs.append("[reproducer] Writing reproduction test...")
    context = _read_context_files(state["repo_dir"], state.get("target_files", []))

    system = (
        "You write minimal pytest reproduction tests for reported bugs. "
        "Return strict JSON with keys: test_path (e.g. 'tests/test_repro_automend.py'), test_code (string)."
    )
    user = (
        f"Issue: {state['issue_title']}\n{state['issue_body']}\n\n"
        f"Plan:\n{state.get('plan', '')}\n\n"
        f"Relevant Code:\n{context}"
    )
    data = _call_llm_json(system, user)
    test_path = data.get("test_path", "tests/test_repro_automend.py")
    test_code = data.get("test_code", "")

    target = _safe_repo_path(state["repo_dir"], test_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(test_code, encoding="utf-8")

    sandbox = SandboxManager()
    res = sandbox.run_command(state["repo_dir"], f"pytest -q {test_path}")
    reproduced = res.exit_code != 0
    logs.append(
        f"[reproducer] Sandbox exit={res.exit_code} ({'bug reproduced' if reproduced else 'test passed unexpectedly'})"
    )
    if res.stdout.strip():
        logs.append(f"[reproducer] stdout:\n{res.stdout.strip()}")
    if res.stderr.strip():
        logs.append(f"[reproducer] stderr:\n{res.stderr.strip()}")

    return {
        "repro_test_path": test_path,
        "repro_test_code": test_code,
        "repro_passed": not reproduced,
        "logs": logs,
        "status": "reproduced" if reproduced else "repro_inconclusive",
    }


def coder_node(state: AgentState) -> dict:
    logs = list(state.get("logs", []))
    attempt = state.get("retry_count", 0) + 1
    logs.append(f"[coder] Generating fix (attempt {attempt})...")
    context = _read_context_files(state["repo_dir"], state.get("target_files", []), max_lines=300)
    recent_logs = "\n".join(logs[-6:])

    system = (
        "You fix software bugs cleanly without breaking existing behavior. "
        "Return strict JSON with keys: summary (string), edits (list of objects with 'file' and full 'content')."
    )
    user = (
        f"Issue: {state['issue_title']}\n{state['issue_body']}\n\n"
        f"Plan:\n{state.get('plan', '')}\n\n"
        f"Recent Logs:\n{recent_logs}\n\n"
        f"Target Files:\n{context}"
    )
    data = _call_llm_json(system, user)

    for edit in data.get("edits", []):
        rel_file = edit.get("file", "")
        content = edit.get("content", "")
        if not rel_file:
            continue
        target = _safe_repo_path(state["repo_dir"], rel_file)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    diff = GitHubClient().get_unified_diff(state["repo_dir"])
    logs.append(f"[coder] Applied edits: {data.get('summary', 'patch generated')}")
    return {
        "patch_diff": diff,
        "logs": logs,
        "status": "patched",
    }


def verifier_node(state: AgentState) -> dict:
    logs = list(state.get("logs", []))
    logs.append("[verifier] Running tests inside isolated Docker sandbox...")

    repro_path = state.get("repro_test_path", "")
    cmd = f"pytest -q {repro_path}" if repro_path else "pytest -q"
    res = SandboxManager().run_command(state["repo_dir"], cmd)

    if res.exit_code == 0:
        logs.append("[verifier] All checks passed in sandbox.")
        return {
            "verified": True,
            "logs": logs,
            "status": "verified",
        }

    retry_count = state.get("retry_count", 0) + 1
    logs.append(f"[verifier] Verification failed (exit={res.exit_code}, retry={retry_count}).")
    if res.stdout.strip():
        logs.append(f"[verifier] stdout:\n{res.stdout.strip()}")
    if res.stderr.strip():
        logs.append(f"[verifier] stderr:\n{res.stderr.strip()}")

    return {
        "verified": False,
        "retry_count": retry_count,
        "logs": logs,
        "status": "retrying" if retry_count < state.get("max_retries", 5) else "failed",
    }
