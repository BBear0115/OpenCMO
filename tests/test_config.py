from __future__ import annotations

import types
from unittest.mock import Mock, patch

from opencmo.config import configure_agent_tracing


def _install_fake_agents(monkeypatch):
    mock_disable = Mock()
    module = types.SimpleNamespace(set_tracing_disabled=mock_disable)
    monkeypatch.setitem(__import__("sys").modules, "agents", module)
    return mock_disable


def test_configure_agent_tracing_disables_for_custom_provider(monkeypatch):
    mock_disable = _install_fake_agents(monkeypatch)
    with patch("opencmo.config.is_custom_provider", return_value=True):
        assert configure_agent_tracing() is True
        mock_disable.assert_called_once_with(True)


def test_configure_agent_tracing_keeps_openai_tracing_enabled(monkeypatch):
    mock_disable = _install_fake_agents(monkeypatch)
    with patch("opencmo.config.is_custom_provider", return_value=False):
        assert configure_agent_tracing() is False
        mock_disable.assert_called_once_with(False)


def test_configure_agent_tracing_skips_missing_agents_sdk(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "agents":
            raise ModuleNotFoundError("No module named 'agents'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    assert configure_agent_tracing() is False
