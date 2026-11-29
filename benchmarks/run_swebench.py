import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from git import Repo  # noqa: E402
from app.agents.graph import MAX_RETRIES, get_bug_hunter_app  # noqa: E402
from app.vcs.github_client import GitHubClient  # noqa: E402


def evaluate_task(task: dict, work_root: str) -> dict:
    instance_id = task["instance_id"]
    repo_full_name = task["repo"]
    repo_url = f"https://github.com/{repo_full_name}.git"
    repo_dir = os.path.join(work_root, instance_id)

    gh = GitHubClient()
    gh.clone_repo(repo_url, repo_dir)
    if task.get("base_commit"):
        Repo(repo_dir).git.checkout(task["base_commit"])

    initial_state = {
        "job_id": instance_id,
        "repo_url": repo_url,
        "repo_full_name": repo_full_name,
        "repo_dir": repo_dir,
        "issue_title": instance_id,
        "issue_body": task.get("problem_statement", ""),
        "branch_name": f"bench/{instance_id}",
        "plan": "",
        "target_files": [],
        "repro_test_path": "",
        "repro_test_code": "",
        "repro_passed": False,
        "patch_diff": "",
        "logs": [],
        "retry_count": 0,
        "max_retries": MAX_RETRIES,
        "verified": False,
        "pr_url": "",
        "status": "running",
        "error": "",
    }

    start = time.time()
    result = get_bug_hunter_app().invoke(initial_state)
    elapsed = round(time.time() - start, 2)

    return {
        "instance_id": instance_id,
        "verified": bool(result.get("verified")),
        "retries": result.get("retry_count", 0),
        "elapsed_seconds": elapsed,
        "has_diff": bool(result.get("patch_diff")),
    }


def load_tasks(dataset_path: str, limit: int) -> list[dict]:
    path = Path(dataset_path)
    if path.suffix == ".jsonl":
        lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        return lines[:limit]
    data = json.loads(path.read_text(encoding="utf-8"))
    return data[:limit]


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate AutoMend on SWE-bench Lite tasks")
    parser.add_argument("--dataset", required=True, help="Path to SWE-bench Lite JSON or JSONL file")
    parser.add_argument("--limit", type=int, default=5, help="Maximum number of tasks to run")
    parser.add_argument("--output", default="benchmarks/results.json", help="Output JSON path")
    args = parser.parse_args()

    tasks = load_tasks(args.dataset, args.limit)
    results: list[dict] = []

    with tempfile.TemporaryDirectory(prefix="automend_bench_") as work_root:
        for task in tasks:
            print(f"Running {task['instance_id']} ({task['repo']})...")
            try:
                res = evaluate_task(task, work_root)
            except Exception as exc:
                res = {
                    "instance_id": task["instance_id"],
                    "verified": False,
                    "retries": 0,
                    "elapsed_seconds": 0.0,
                    "error": str(exc),
                }
            results.append(res)
            print(f"  -> verified={res['verified']} retries={res['retries']} time={res['elapsed_seconds']}s")

    solved = sum(1 for r in results if r["verified"])
    total = len(results)
    rate = (solved / total * 100) if total else 0.0
    print(f"\nSummary: {solved}/{total} solved ({rate:.1f}%)")

    Path(args.output).write_text(json.dumps({"solved": solved, "total": total, "results": results}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
