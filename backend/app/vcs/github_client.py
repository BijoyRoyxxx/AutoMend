import os
import shutil
import stat
from urllib.parse import urlparse, urlunparse

from git import Repo
from github import Github

from app.config import get_settings


class GitHubClient:
    """Handles cloning repositories, creating fix branches, diffing, and opening PRs."""

    def __init__(self, token: str | None = None) -> None:
        settings = get_settings()
        self.token = token if token is not None else settings.github_token

    def _auth_url(self, repo_url: str) -> str:
        if not self.token or not repo_url.startswith("https://"):
            return repo_url
        parsed = urlparse(repo_url)
        if "@" in parsed.netloc:
            return repo_url
        authed_netloc = f"x-access-token:{self.token}@{parsed.netloc}"
        return urlunparse(parsed._replace(netloc=authed_netloc))

    def clone_repo(self, repo_url: str, dest_dir: str, branch: str | None = None) -> Repo:
        dest_dir = os.path.abspath(dest_dir)
        if os.path.exists(dest_dir):
            def _handle_readonly(func, path, _exc_info):
                os.chmod(path, stat.S_IWRITE)
                func(path)

            shutil.rmtree(dest_dir, onerror=_handle_readonly)
        os.makedirs(os.path.dirname(dest_dir), exist_ok=True)
        kwargs = {"branch": branch} if branch else {}
        return Repo.clone_from(self._auth_url(repo_url), dest_dir, **kwargs)

    def create_fix_branch(self, repo_dir: str, branch_name: str) -> str:
        repo = Repo(repo_dir)
        repo.git.checkout("-b", branch_name)
        return branch_name

    def get_unified_diff(self, repo_dir: str) -> str:
        repo = Repo(repo_dir)
        # Intent-to-add ensures newly created files appear in the unified diff.
        repo.git.add(A=True, N=True)
        return repo.git.diff("HEAD")

    def commit_and_push(self, repo_dir: str, branch_name: str, message: str) -> None:
        repo = Repo(repo_dir)
        repo.git.add(A=True)
        if repo.is_dirty(untracked_files=True):
            repo.index.commit(message)
        origin = repo.remote(name="origin")
        origin.push(refspec=f"{branch_name}:{branch_name}")

    def create_pull_request(
        self,
        repo_full_name: str,
        branch_name: str,
        title: str,
        body: str,
        base_branch: str | None = None,
    ) -> str:
        if not self.token:
            raise ValueError("GITHUB_TOKEN is required to open a pull request.")
        gh = Github(self.token)
        gh_repo = gh.get_repo(repo_full_name)
        target_base = base_branch or gh_repo.default_branch
        pr = gh_repo.create_pull(
            title=title,
            body=body,
            head=branch_name,
            base=target_base,
        )
        return pr.html_url
