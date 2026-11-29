from typing import TypedDict


class AgentState(TypedDict):
    job_id: str
    repo_url: str
    repo_full_name: str
    repo_dir: str
    issue_title: str
    issue_body: str
    branch_name: str
    plan: str
    target_files: list[str]
    repro_test_path: str
    repro_test_code: str
    repro_passed: bool
    patch_diff: str
    logs: list[str]
    retry_count: int
    max_retries: int
    verified: bool
    pr_url: str
    status: str
    error: str
