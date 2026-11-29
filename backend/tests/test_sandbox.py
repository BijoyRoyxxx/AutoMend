from unittest.mock import MagicMock, patch
from requests.exceptions import ReadTimeout

from app.sandbox.manager import SandboxManager


def _make_mock_container(exit_code: int = 0, stdout: bytes = b"ok\n", stderr: bytes = b""):
    container = MagicMock()
    container.wait.return_value = {"StatusCode": exit_code}

    def fake_logs(stdout=True, stderr=False):
        if stdout and not stderr:
            return b"ok\n"
        if stderr and not stdout:
            return b""
        return b"ok\n"

    container.logs.side_effect = fake_logs
    return container


@patch("app.sandbox.manager._get_docker_client")
def test_sandbox_isolation_flags_and_cleanup(mock_get_client, tmp_path):
    mock_client = MagicMock()
    mock_container = _make_mock_container(exit_code=0)
    mock_client.containers.run.return_value = mock_container
    mock_get_client.return_value = mock_client

    manager = SandboxManager(image="python:3.11-slim", mem_limit="512m", timeout_seconds=30)
    result = manager.run_command(str(tmp_path), "pytest -q")

    assert result.exit_code == 0
    assert result.stdout == "ok\n"
    assert result.timed_out is False

    _, kwargs = mock_client.containers.run.call_args
    assert kwargs["network_mode"] == "none"
    assert kwargs["mem_limit"] == "512m"
    assert kwargs["memswap_limit"] == "512m"
    assert kwargs["pids_limit"] == 128
    assert kwargs["working_dir"] == "/workspace"
    assert kwargs["detach"] is True
    assert kwargs["cpu_period"] == 100000
    assert kwargs["cpu_quota"] == 50000

    mock_container.remove.assert_called_once_with(force=True)


@patch("app.sandbox.manager._get_docker_client")
def test_sandbox_timeout_kills_and_cleans_up(mock_get_client, tmp_path):
    mock_client = MagicMock()
    mock_container = MagicMock()
    mock_container.wait.side_effect = ReadTimeout("timed out")
    mock_container.logs.return_value = b""
    mock_client.containers.run.return_value = mock_container
    mock_get_client.return_value = mock_client

    manager = SandboxManager(timeout_seconds=5)
    result = manager.run_command(str(tmp_path), "sleep 60")

    assert result.timed_out is True
    assert result.exit_code == -1
    assert "timed out after 5s" in result.stderr
    mock_container.kill.assert_called_once()
    mock_container.remove.assert_called_once_with(force=True)


@patch("app.sandbox.manager._get_docker_client")
def test_sandbox_output_truncation(mock_get_client, tmp_path):
    mock_client = MagicMock()
    mock_container = MagicMock()
    mock_container.wait.return_value = {"StatusCode": 0}
    # Simulate very large output
    large_output = b"x" * 100_000
    mock_container.logs.return_value = large_output
    mock_client.containers.run.return_value = mock_container
    mock_get_client.return_value = mock_client

    manager = SandboxManager(timeout_seconds=30)
    result = manager.run_command(str(tmp_path), "echo test")

    assert len(result.stdout) <= 50_000
    mock_container.remove.assert_called_once_with(force=True)
