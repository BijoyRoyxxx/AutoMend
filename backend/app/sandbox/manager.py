from dataclasses import dataclass
import os
import docker
from docker.errors import APIError, ContainerError, DockerException
from requests.exceptions import ConnectionError as RequestsConnectionError
from requests.exceptions import ReadTimeout

from app.config import get_settings


@dataclass
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False


class SandboxManager:
    """Runs untrusted code and tests inside an isolated Docker container."""

    def __init__(
        self,
        image: str | None = None,
        mem_limit: str | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        settings = get_settings()
        self.image = image or settings.sandbox_image
        self.mem_limit = mem_limit or settings.sandbox_mem_limit
        self.timeout_seconds = timeout_seconds or settings.sandbox_timeout_seconds
        self.client = docker.from_env()

    def run_command(
        self,
        workspace_path: str,
        command: str,
        timeout: int | None = None,
    ) -> SandboxResult:
        effective_timeout = timeout or self.timeout_seconds
        abs_workspace = os.path.abspath(workspace_path)
        container = None

        try:
            container = self.client.containers.run(
                image=self.image,
                command=["sh", "-c", command],
                working_dir="/workspace",
                volumes={abs_workspace: {"bind": "/workspace", "mode": "rw"}},
                network_mode="none",
                mem_limit=self.mem_limit,
                memswap_limit=self.mem_limit,
                pids_limit=128,
                detach=True,
            )

            timed_out = False
            try:
                wait_res = container.wait(timeout=effective_timeout)
                exit_code = int(wait_res.get("StatusCode", 1))
            except (ReadTimeout, RequestsConnectionError, TimeoutError):
                timed_out = True
                exit_code = -1
                try:
                    container.kill()
                except DockerException:
                    pass

            stdout = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
            stderr = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")
            if timed_out:
                stderr = f"{stderr}\nCommand timed out after {effective_timeout}s".strip()

            return SandboxResult(
                exit_code=exit_code,
                stdout=stdout,
                stderr=stderr,
                timed_out=timed_out,
            )
        except (ContainerError, APIError, DockerException) as exc:
            return SandboxResult(exit_code=1, stdout="", stderr=str(exc), timed_out=False)
        finally:
            if container is not None:
                try:
                    container.remove(force=True)
                except DockerException:
                    pass
