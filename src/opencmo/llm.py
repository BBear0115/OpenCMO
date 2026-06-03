"""Centralized LLM client management with per-request key isolation.

Solves the BYOK (Bring Your Own Key) concurrency bug where os.environ
was used as shared mutable state across concurrent requests.

Key resolution priority (sync ``get_key`` — used by tools that can't await):
    1. ContextVar (per-request BYOK keys, set by BYOK middleware)
    2. os.environ (from .env or system environment)

Key resolution priority (async ``get_key_async`` — used by web routes):
    1. ContextVar (per-request BYOK keys, set by BYOK middleware)
    2. Per-account row in ``account_settings`` for the account_id ContextVar
       (set by ``session_context_middleware``)
    3. os.environ (for router-default keys, applied early)
    4. Legacy global ``settings`` table (system fallback, via ``get_system_setting``)
    5. os.environ (final fallback)

Usage:
    from opencmo import llm

    # In BYOK middleware — inject per-request keys:
    token = llm.set_request_keys({"OPENAI_API_KEY": "sk-user-xxx"})
    try:
        await call_next(request)
    finally:
        llm.reset_request_keys(token)

    # In the session-context middleware — bind the active account:
    acct_token = llm.set_current_account_id(account["id"])
    try:
        await call_next(request)
    finally:
        llm.reset_current_account_id(acct_token)

    # Anywhere in the codebase — read a key safely:
    api_key = llm.get_key("OPENAI_API_KEY")

    # Get an OpenAI client scoped to the current request:
    client = await llm.get_openai_client()

    # Unified chat completion call:
    text = await llm.chat_completion(system_prompt, user_prompt)
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from contextvars import ContextVar, Token
from typing import Any

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

_MODEL_DEFAULT = "gpt-5.4-mini"
_ENV_PRIORITY_KEYS = frozenset({
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "OPENCMO_MODEL_DEFAULT",
})
_MODEL_CALL_MODE_KEY = "OPENCMO_MODEL_CALL_MODE"
_MODEL_CALL_MODES = frozenset({"platform_credit", "byok"})
_MODEL_CREDENTIAL_KEYS = frozenset({
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "OPENCMO_MODEL_DEFAULT",
})
_ACCOUNT_SCOPED_SECRET_KEYS = frozenset({
    "REDDIT_CLIENT_ID",
    "REDDIT_CLIENT_SECRET",
    "REDDIT_USERNAME",
    "REDDIT_PASSWORD",
    "TWITTER_API_KEY",
    "TWITTER_API_SECRET",
    "TWITTER_ACCESS_TOKEN",
    "TWITTER_ACCESS_SECRET",
})


class LLMAccessError(RuntimeError):
    """Raised when account plan, mode, or quota prevents an LLM call."""


_BYOK_ALLOWED_PLANS = frozenset({"pro", "ultra", "enterprise"})


def _free_daily_llm_token_limit() -> int:
    try:
        return int(os.environ.get("OPENCMO_FREE_DAILY_LLM_TOKENS", "20000"))
    except ValueError:
        return 20000


def plan_allows_byok(plan: str | None) -> bool:
    return str(plan or "").strip().lower() in _BYOK_ALLOWED_PLANS

# ---------------------------------------------------------------------------
# ContextVar — per-request key isolation (asyncio Task-local)
# ---------------------------------------------------------------------------

_request_keys: ContextVar[dict[str, str]] = ContextVar("request_keys", default={})
_current_account_id: ContextVar[int | None] = ContextVar("current_account_id", default=None)
# Snapshot of the active account's account_settings rows, populated by the
# session middleware so synchronous ``get_key`` callers (publishers, SMTP) can
# see per-account values without an awaitable DB lookup.
_current_account_settings: ContextVar[dict[str, str]] = ContextVar(
    "current_account_settings", default={}
)


def set_request_keys(keys: dict[str, str]) -> Token:
    """Set per-request API keys. Called by BYOK middleware.

    Returns a Token that MUST be passed to reset_request_keys() in a finally block.
    """
    # Filter to only valid non-empty string values
    clean = {k: v.strip() for k, v in keys.items() if isinstance(v, str) and v.strip()}
    return _request_keys.set(clean)


def reset_request_keys(token: Token) -> None:
    """Restore the previous ContextVar state. Called in finally block."""
    _request_keys.reset(token)


def get_request_keys() -> dict[str, str]:
    """Return the current per-request API keys context. Used to capture state for background tasks."""
    return _request_keys.get({}).copy()


def set_current_account_id(account_id: int | None) -> Token:
    """Bind the active account id to this asyncio Task for the duration of the request.

    Used by the web middleware so per-account settings lookups in
    ``get_key_async`` resolve to the right tenant. Background workers must
    capture the queueing account id and restore it before executing a job.

    Returns a Token that MUST be passed to reset_current_account_id().
    """
    value = int(account_id) if account_id else None
    return _current_account_id.set(value)


def reset_current_account_id(token: Token) -> None:
    """Restore the previous account_id ContextVar state."""
    _current_account_id.reset(token)


def get_current_account_id() -> int | None:
    """Return the bound account id, or ``None`` when no account is in scope."""
    return _current_account_id.get(None)


def set_current_account_settings(settings: dict[str, str]) -> Token:
    """Cache the active account's settings dict so sync ``get_key`` can read them.

    The web middleware calls ``storage.list_account_settings`` once per request
    and stores the result here. Sync code paths (e.g. SMTP, Reddit publisher)
    can then call ``llm.get_key`` and transparently see per-account values
    without needing to await the DB.

    Returns a Token that MUST be passed to ``reset_current_account_settings``.
    """
    clean: dict[str, str] = {}
    for key, value in (settings or {}).items():
        if isinstance(value, str) and value.strip():
            clean[str(key)] = value
    return _current_account_settings.set(clean)


def reset_current_account_settings(token: Token) -> None:
    """Restore the previous account settings ContextVar state."""
    _current_account_settings.reset(token)


def get_current_account_settings() -> dict[str, str]:
    """Return a copy of the active account's cached settings dict."""
    return _current_account_settings.get({}).copy()



def normalize_model_call_mode(value: str | None) -> str:
    """Return the supported model call mode, defaulting to platform Credit."""
    normalized = (value or "").strip().lower()
    return normalized if normalized in _MODEL_CALL_MODES else "platform_credit"


def _get_model_call_mode_sync() -> str:
    request = _request_keys.get({})
    account_settings = _current_account_settings.get({})
    return normalize_model_call_mode(
        request.get(_MODEL_CALL_MODE_KEY)
        or account_settings.get(_MODEL_CALL_MODE_KEY)
        or os.environ.get(_MODEL_CALL_MODE_KEY)
    )


def _should_use_platform_model_credentials(name: str) -> bool:
    return name in _MODEL_CREDENTIAL_KEYS and _get_model_call_mode_sync() == "platform_credit"


# ---------------------------------------------------------------------------
# Key resolution — ContextVar > env/.env > DB for router defaults
# ---------------------------------------------------------------------------


def get_key(name: str, default: str | None = None) -> str | None:
    """Get a configuration key value with proper isolation."""
    if name == _MODEL_CALL_MODE_KEY:
        return _get_model_call_mode_sync()

    use_platform_model = _should_use_platform_model_credentials(name)

    request = _request_keys.get({})
    if not use_platform_model:
        val = request.get(name)
        if val:
            return val

    account_settings = _current_account_settings.get({})
    if not use_platform_model:
        val = account_settings.get(name)
        if val:
            return val

    if name in _ACCOUNT_SCOPED_SECRET_KEYS:
        return default

    val = os.environ.get(name)
    if val:
        return val

    return default


async def get_key_async(name: str, default: str | None = None) -> str | None:
    """Get a configuration key with multi-tenant DB fallback."""
    if name == _MODEL_CALL_MODE_KEY:
        return _get_model_call_mode_sync()

    use_platform_model = _should_use_platform_model_credentials(name)

    request = _request_keys.get({})
    if not use_platform_model:
        val = request.get(name)
        if val:
            return val

    account_settings = _current_account_settings.get({})
    if not use_platform_model:
        val = account_settings.get(name)
        if val:
            return val

    account_id = _current_account_id.get(None)
    if account_id and not use_platform_model:
        try:
            from opencmo import storage
            val = await storage.get_account_setting(account_id, name)
            if val:
                return val
        except Exception:
            pass

    if name in _ACCOUNT_SCOPED_SECRET_KEYS:
        return default

    if name in _ENV_PRIORITY_KEYS:
        val = os.environ.get(name)
        if val:
            return val

    try:
        from opencmo import storage
        val = await storage.get_system_setting(name)
        if val:
            return val
    except Exception:
        pass

    val = os.environ.get(name)
    if val:
        return val

    return default


# ---------------------------------------------------------------------------
# OpenAI client factory — creates a client for the current request scope
# ---------------------------------------------------------------------------


async def get_openai_client() -> Any:
    """Get an AsyncOpenAI client configured for the current request.

    Uses ContextVar keys if available, falls back to env/DB.
    A new client is created each time because different requests may
    have different API keys (BYOK).
    """
    from openai import AsyncOpenAI

    api_key = await get_key_async("OPENAI_API_KEY")
    base_url = await get_key_async("OPENAI_BASE_URL")

    base_url = normalize_base_url(base_url)

    model = await get_model()
    logger.debug("LLM client: model=%s, base_url=%s", model, base_url or "OpenAI Default")

    return AsyncOpenAI(
        api_key=api_key,
        base_url=base_url or None,
    )


def normalize_base_url(base_url: str | None) -> str | None:
    """Normalize OpenAI-compatible endpoints to the form expected by SDK clients."""
    if not base_url:
        return None

    normalized = base_url.strip().rstrip("/")
    if not normalized:
        return None

    # OpenAI official endpoints already route correctly without an explicit /v1 suffix.
    skip_v1_domains = {"api.openai.com", "api.anthropic.com"}
    from urllib.parse import urlparse

    host = urlparse(normalized).hostname or ""
    if host in skip_v1_domains or normalized.endswith("/v1"):
        return normalized
    if normalized.count("/") <= 2:
        return f"{normalized}/v1"
    return normalized


async def get_model(purpose: str = "default") -> str:
    """Get the model name for a given purpose.

    Resolution: OPENCMO_MODEL_{PURPOSE} > OPENCMO_MODEL_DEFAULT > 'gpt-5.4-mini'
    """
    if purpose and purpose != "default":
        specific = await get_key_async(f"OPENCMO_MODEL_{purpose.upper()}")
        if specific:
            return specific
    return (await get_key_async("OPENCMO_MODEL_DEFAULT")) or _MODEL_DEFAULT


# ---------------------------------------------------------------------------
# Unified chat completion — single entry point for all LLM calls
# ---------------------------------------------------------------------------


_MAX_RETRIES = 8
_RETRY_BACKOFF = [2, 5, 10, 20, 30, 60, 120, 300]  # seconds


def _is_non_retryable_provider_error(exc: Exception) -> bool:
    """Return True for provider request errors that retries cannot fix."""
    status_code = getattr(exc, "status_code", None)
    if status_code is None:
        response = getattr(exc, "response", None)
        status_code = getattr(response, "status_code", None)
    if status_code is not None:
        try:
            code = int(status_code)
        except (TypeError, ValueError):
            code = 0
        if 400 <= code < 500 and code != 429:
            return True

    text = str(exc).lower()
    non_retryable_markers = (
        "invalid_request_error",
        "badrequesterror",
        "error code: 400",
        "model is not supported",
        "unsupported model",
    )
    return any(marker in text for marker in non_retryable_markers)


def _extract_retry_delay_seconds(exc: Exception) -> float | None:
    """Best-effort parse of provider retry hints from exception text."""
    text = str(exc)
    patterns = [
        r"reset_seconds['\"]?\s*:\s*(\d+)",
        r"Retry-After['\"]?\s*:\s*(\d+)",
        r"retryDelay['\"]?\s*:\s*['\"]?([0-9.]+)s['\"]?",
        r"quotaResetDelay['\"]?\s*:\s*['\"]?([0-9.]+)s['\"]?",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                return None
    return None


async def _call_with_retry(coro_factory, *, timeout: float | None = None) -> Any:
    """Call an LLM coroutine with retry + exponential backoff."""
    for attempt in range(_MAX_RETRIES):
        try:
            coro = coro_factory()
            if timeout:
                resp = await asyncio.wait_for(coro, timeout=timeout)
            else:
                resp = await asyncio.wait_for(coro, timeout=120)
            return resp
        except Exception as exc:
            if _is_non_retryable_provider_error(exc):
                raise
            if attempt < _MAX_RETRIES - 1:
                provider_wait = _extract_retry_delay_seconds(exc)
                if provider_wait is not None:
                    wait = provider_wait
                else:
                    wait = _RETRY_BACKOFF[min(attempt, len(_RETRY_BACKOFF) - 1)]
                logger.warning("LLM call failed (attempt %d/%d): %s — retrying in %ds",
                               attempt + 1, _MAX_RETRIES, exc, wait)
                await asyncio.sleep(wait)
            else:
                raise


async def chat_completion(
    system: str,
    user: str,
    *,
    temperature: float = 0.7,
    timeout: float | None = None,
    model_override: str | None = None,
) -> str:
    """Unified LLM chat completion call with automatic retry."""
    model = model_override or await get_model()
    return await chat_completion_messages(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=temperature,
        timeout=timeout,
        model_override=model,
    )


def _extract_content(resp: Any) -> str:
    """Extract text from a chat completion response.

    Handles MiniMax-style responses where content may be null/empty
    and the actual text lives in reasoning_content.
    """
    msg = resp.choices[0].message
    content = msg.content
    if not content:
        # MiniMax / TeamoRouter: text may be in reasoning_content
        content = getattr(msg, "reasoning_content", None) or ""
    return content.strip()


def _token_usage(resp: Any) -> tuple[int, int, int]:
    usage = getattr(resp, "usage", None)
    if usage is None:
        return 0, 0, 0
    prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion = int(getattr(usage, "completion_tokens", 0) or 0)
    total = int(getattr(usage, "total_tokens", 0) or 0)
    return prompt, completion, total



async def _account_plan(account_id: int | None) -> str:
    if not account_id:
        return ""
    try:
        from opencmo import storage
        account = await storage.get_account(account_id)
        return str((account or {}).get("plan") or "")
    except Exception:
        return ""


async def _validate_model_access(*, provider_source: str, model: str, role: str) -> None:
    """Enforce model mode and plan policy before making provider calls."""
    account_id = get_current_account_id()
    mode = _get_model_call_mode_sync()
    plan = await _account_plan(account_id)
    if provider_source == "byok":
        if not plan_allows_byok(plan):
            raise LLMAccessError("BYOK model access requires a Pro, Ultra, or Enterprise account.")
        if not await get_key_async("OPENAI_API_KEY"):
            raise LLMAccessError("BYOK mode is enabled but no model API key is configured.")

    if provider_source == "platform" and str(plan or "free_trial") == "free_trial":
        from opencmo import storage
        usage = await storage.get_daily_llm_usage(account_id)
        limit = _free_daily_llm_token_limit()
        if limit > 0 and int(usage.get("total_tokens") or 0) >= limit:
            raise LLMAccessError(
                f"Platform Credit daily token quota exceeded for free account: {usage.get('total_tokens', 0)}/{limit} tokens."
            )

def _provider_source(*, api_key_override: str | None, base_url_override: str | None) -> str:
    if api_key_override is not None or base_url_override is not None:
        return "ai_model"
    return "byok" if _get_model_call_mode_sync() == "byok" else "platform"


async def _record_llm_call_safe(
    *,
    role: str,
    model: str,
    provider_source: str,
    ai_model_id: int | None,
    status: str,
    resp: Any | None = None,
    error: Exception | None = None,
) -> None:
    try:
        from opencmo import storage

        prompt_tokens, completion_tokens, total_tokens = _token_usage(resp) if resp is not None else (0, 0, 0)
        await storage.record_llm_call(
            account_id=get_current_account_id(),
            mode=_get_model_call_mode_sync(),
            provider_source=provider_source,
            role=role,
            model_id=model,
            ai_model_id=ai_model_id,
            status=status,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            error=str(error) if error else "",
        )
    except Exception as log_exc:
        logger.debug("failed to record llm call usage: %s", log_exc)


async def chat_completion_messages(
    messages: list[dict],
    *,
    temperature: float = 0.7,
    timeout: float | None = None,
    model_override: str | None = None,
    max_tokens: int | None = None,
    api_key_override: str | None = None,
    base_url_override: str | None = None,
    role: str = "default",
    ai_model_id: int | None = None,
) -> str:
    """LLM chat completion with custom message list.

    For cases where the caller needs more than system+user (e.g. multi-turn).
    """
    provider_source = _provider_source(
        api_key_override=api_key_override,
        base_url_override=base_url_override,
    )
    model = model_override or await get_model()
    try:
        await _validate_model_access(provider_source=provider_source, model=model, role=role)
    except Exception as exc:
        await _record_llm_call_safe(
            role=role,
            model=model,
            provider_source=provider_source,
            ai_model_id=ai_model_id,
            status="failed",
            error=exc if isinstance(exc, Exception) else None,
        )
        raise

    if api_key_override is not None or base_url_override is not None:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=api_key_override if api_key_override is not None else await get_key_async("OPENAI_API_KEY"),
            base_url=base_url_override if base_url_override is not None else await get_key_async("OPENAI_BASE_URL"),
        )
    else:
        client = await get_openai_client()

    kwargs: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
        "messages": messages,
    }
    if max_tokens:
        kwargs["max_tokens"] = max_tokens

    def make_coro():
        return client.chat.completions.create(**kwargs)

    try:
        resp = await _call_with_retry(make_coro, timeout=timeout)
    except Exception as exc:
        await _record_llm_call_safe(
            role=role,
            model=model,
            provider_source=provider_source,
            ai_model_id=ai_model_id,
            status="failed",
            error=exc,
        )
        raise

    await _record_llm_call_safe(
        role=role,
        model=model,
        provider_source=provider_source,
        ai_model_id=ai_model_id,
        status="success",
        resp=resp,
    )
    return _extract_content(resp)


async def chat_completion_with_failover(
    role: str,
    *,
    messages: list[dict] | None = None,
    system: str | None = None,
    user: str | None = None,
    temperature: float = 0.7,
    timeout: float | None = None,
    max_tokens: int | None = None,
) -> str:
    """LLM chat completion with multi-model failover by role.

    Looks up ai_models rows for ``role`` ordered by failover_priority ASC,
    then attempts each enabled candidate in turn. Per-attempt retry uses
    the existing exponential backoff inside chat_completion_messages.

    A candidate is skipped (and we move to the next) when:
        - claim_quota returns False (disabled or daily_limit reached), or
        - chat_completion_messages raises after exhausting its retries.

    If no ai_models rows exist for the role, falls back to the standard
    single-model chat_completion_messages path so existing callers keep
    working during incremental adoption.

    Raises:
        ValueError: when both ``messages`` and ``system``/``user`` are absent.
        RuntimeError: when every model was skipped due to exhausted quotas.
        Exception: the last exception raised by an LLM provider when every
            candidate failed for non-quota reasons.
    """
    if messages is None:
        if system is None or user is None:
            raise ValueError(
                "chat_completion_with_failover requires either messages=[...] "
                "or both system=... and user=..."
            )
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

    from opencmo.storage.ai_models import claim_quota, list_ai_models

    candidates = await list_ai_models(role=role, enabled_only=True)
    if not candidates:
        return await chat_completion_messages(
            messages,
            temperature=temperature,
            timeout=timeout,
            max_tokens=max_tokens,
            role=role,
        )

    last_exc: Exception | None = None
    any_attempted = False
    for candidate in candidates:
        claimed = await claim_quota(candidate["id"])
        if not claimed:
            logger.warning(
                "ai_models id=%s name=%r skipped — quota exhausted or disabled",
                candidate["id"],
                candidate.get("name"),
            )
            continue
        any_attempted = True
        try:
            return await chat_completion_messages(
                messages,
                temperature=temperature,
                timeout=timeout,
                max_tokens=max_tokens,
                model_override=candidate["model_id"],
                api_key_override=candidate.get("api_key") or None,
                base_url_override=candidate.get("base_url") or None,
                role=role,
                ai_model_id=candidate["id"],
            )
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "ai_models id=%s name=%r failed: %s — failing over to next",
                candidate["id"],
                candidate.get("name"),
                exc,
            )
            continue

    if not any_attempted:
        raise RuntimeError(
            f"All ai_models for role={role!r} skipped — daily quota exhausted"
        )
    assert last_exc is not None
    raise last_exc
