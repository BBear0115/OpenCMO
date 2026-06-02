"""Compatibility helpers for optional OpenAI Agents SDK imports."""

from __future__ import annotations

from typing import Callable, TypeVar

F = TypeVar("F", bound=Callable)

try:
    from agents import function_tool as function_tool
except ModuleNotFoundError:
    def function_tool(func: F | None = None, **_kwargs):
        def decorator(inner: F) -> F:
            return inner

        return decorator if func is None else decorator(func)
