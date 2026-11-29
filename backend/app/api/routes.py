import asyncio
import hashlib
import hmac
import json
import os
import uuid
from urllib.parse import urlparse

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.agents.graph import MAX_RETRIES, get_bug_hunter_app
from app.agents.state import AgentState
from app.config import get_settings
from app.vcs.github_client import GitHubClient

router = APIRouter()

# In-memory job state store for active runs and SSE streaming.
JOBS: dict[str, dict] = {}
TERMINAL_STATUSES = {"verified", "failed", "completed"}


class JobTriggerRequest(BaseModel):
    repo_url: str
    issue_title: str
    issue_body: str = ""
    auto_pr: bool = False


def _extract_repo_full_name(repo_url: str) -> str:
    path = urlparse(repo_url).path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    return path


def _verify_signature(payload: bytes, signature: str | None, secret: str) -> bool:
    if not secret:
        return True
    if not signature or not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.HMAC(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def _append_log(job_id: str, line: str) -> None:
    job = JOBS.get(job_id)
    if job is not None:
        job["logs"].append(line)


def _run_job_sync(job_id: str, req: JobTriggerRequest) -> None:
    settings = get_settings()
    job = JOBS[job_id]
    repo_dir = os.path.join(settings.workspace_base_dir, job_id)
    branch_name = f"automend/fix-{job_id[:8]}"
    repo_full_name = _extract_repo_full_name(req.repo_url)
    gh = GitHubClient()

    try:
        job["status"] = "cloning"
        _append_log(job_id, f"[system] Cloning {req.repo_url}...")
        gh.clone_repo(req.repo_url, repo_dir)
        gh.create_fix_branch(repo_dir, branch_name)
        _append_log(job_id, f"[system] Checked out fix branch {branch_name}")

        initial_state: AgentState = {
            "job_id": job_id,
            "repo_url": req.repo_url,
            "repo_full_name": repo_full_name,
            "repo_dir": repo_dir,
            "issue_title": req.issue_title,
            "issue_body": req.issue_body,
            "branch_name": branch_name,
            "plan": "",
            "target_files": [],
            "repro_test_path": "",
            "repro_test_code": "",
            "repro_passed": False,
            "patch_diff": "",
            "logs": list(job["logs"]),
            "retry_count": 0,
            "max_retries": MAX_RETRIES,
            "verified": False,
            "pr_url": "",
            "status": "running",
            "error": "",
        }

        final_state: dict = dict(initial_state)
        graph = get_bug_hunter_app()
        for event in graph.stream(initial_state):
            for _, node_update in event.items():
                final_state.update(node_update)
                job["status"] = final_state.get("status", job["status"])
                job["plan"] = final_state.get("plan", "")
                job["patch_diff"] = final_state.get("patch_diff", "")
                job["verified"] = final_state.get("verified", False)
                job["retry_count"] = final_state.get("retry_count", 0)
                job["logs"] = list(final_state.get("logs", job["logs"]))

        if final_state.get("verified") and req.auto_pr and settings.github_token:
            _append_log(job_id, "[system] Pushing fix branch and opening pull request...")
            gh.commit_and_push(repo_dir, branch_name, f"fix: {req.issue_title}")
            pr_url = gh.create_pull_request(
                repo_full_name=repo_full_name,
                branch_name=branch_name,
                title=f"Fix: {req.issue_title}",
                body=f"Automated fix for: {req.issue_title}\n\n{final_state.get('plan', '')}",
            )
            job["pr_url"] = pr_url
            _append_log(job_id, f"[system] Pull request opened: {pr_url}")
            job["status"] = "completed"
        elif final_state.get("verified"):
            job["status"] = "verified"
        else:
            job["status"] = "failed"
    except Exception as exc:
        job["error"] = str(exc)
        job["status"] = "failed"
        _append_log(job_id, f"[error] {exc}")


def _create_and_start_job(req: JobTriggerRequest) -> str:
    job_id = str(uuid.uuid4())
    JOBS[job_id] = {
        "job_id": job_id,
        "repo_url": req.repo_url,
        "issue_title": req.issue_title,
        "status": "queued",
        "plan": "",
        "patch_diff": "",
        "verified": False,
        "retry_count": 0,
        "pr_url": "",
        "error": "",
        "logs": [f"[system] Job {job_id[:8]} queued for {req.repo_url}"],
    }
    asyncio.create_task(asyncio.to_thread(_run_job_sync, job_id, req))
    return job_id


@router.post("/jobs/trigger")
async def trigger_job(req: JobTriggerRequest):
    job_id = _create_and_start_job(req)
    return {"job_id": job_id, "status": "queued"}


@router.post("/webhook/github")
async def github_webhook(
    request: Request,
    x_github_event: str = Header(default=""),
    x_hub_signature_256: str | None = Header(default=None),
):
    raw_body = await request.body()
    secret = get_settings().github_webhook_secret
    if not _verify_signature(raw_body, x_hub_signature_256, secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    payload = json.loads(raw_body.decode("utf-8") or "{}")
    if x_github_event != "issues" or payload.get("action") not in {"opened", "labeled"}:
        return {"status": "ignored", "event": x_github_event}

    issue = payload.get("issue", {})
    repo = payload.get("repository", {})
    req = JobTriggerRequest(
        repo_url=repo.get("clone_url", ""),
        issue_title=issue.get("title", "Untitled issue"),
        issue_body=issue.get("body") or "",
        auto_pr=True,
    )
    job_id = _create_and_start_job(req)
    return {"job_id": job_id, "status": "queued"}


@router.get("/jobs/{job_id}")
async def get_job(job_id: str):
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/jobs/{job_id}/stream")
async def stream_job(job_id: str, request: Request):
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator():
        sent_logs = 0
        last_status = None
        last_diff = None

        while True:
            if await request.is_disconnected():
                break

            job = JOBS[job_id]
            logs = job["logs"]
            while sent_logs < len(logs):
                yield {"event": "log", "data": logs[sent_logs]}
                sent_logs += 1

            if job["status"] != last_status or job["patch_diff"] != last_diff:
                last_status = job["status"]
                last_diff = job["patch_diff"]
                snapshot = {
                    "status": job["status"],
                    "verified": job["verified"],
                    "retry_count": job["retry_count"],
                    "patch_diff": job["patch_diff"],
                    "pr_url": job["pr_url"],
                    "error": job["error"],
                }
                yield {"event": "state", "data": json.dumps(snapshot)}

            if job["status"] in TERMINAL_STATUSES and sent_logs >= len(logs):
                break

            await asyncio.sleep(0.4)

    return EventSourceResponse(event_generator())
