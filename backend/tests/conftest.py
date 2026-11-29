import app.sandbox.manager as sandbox_mod


def pytest_runtest_setup(item):
    """Reset cached Docker client between tests."""
    sandbox_mod._docker_client = None
