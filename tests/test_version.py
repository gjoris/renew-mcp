import tomllib
from pathlib import Path

import renew_mcp
from renew_mcp import server

ROOT = Path(__file__).parent.parent


def test_version_comes_from_pyproject():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    assert renew_mcp.__version__ == pyproject["project"]["version"]


def test_server_reports_the_package_version():
    assert server.server.version == renew_mcp.__version__
