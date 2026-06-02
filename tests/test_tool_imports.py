"""Tool imports that should work without the OpenAI Agents SDK."""

from __future__ import annotations

import builtins
import importlib
import sys


def _purge_tool_modules():
    for name in (
        "opencmo.tools._agents_compat",
        "opencmo.tools.publishers",
        "opencmo.tools.email_report",
    ):
        sys.modules.pop(name, None)

    tools = sys.modules.get("opencmo.tools")
    if tools is None:
        return
    for attr in ("publishers", "email_report"):
        if attr in vars(tools):
            delattr(tools, attr)


def _block_agents(monkeypatch):
    _purge_tool_modules()
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "agents":
            raise ModuleNotFoundError("No module named 'agents'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)


def test_publishers_import_without_agents_sdk(monkeypatch):
    _block_agents(monkeypatch)

    module = importlib.import_module("opencmo.tools.publishers")

    assert module.publish_to_twitter.__name__ == "publish_to_twitter"
    assert module.publish_to_reddit.__name__ == "publish_to_reddit"


def test_email_report_import_without_agents_sdk(monkeypatch):
    _block_agents(monkeypatch)

    module = importlib.import_module("opencmo.tools.email_report")

    assert module.send_email_report.__name__ == "send_email_report"


def test_tools_package_exposes_lazy_submodules_without_agents_sdk(monkeypatch):
    _block_agents(monkeypatch)

    import opencmo.tools as tools

    assert tools.email_report.__name__ == "opencmo.tools.email_report"
    assert tools.publishers.__name__ == "opencmo.tools.publishers"
