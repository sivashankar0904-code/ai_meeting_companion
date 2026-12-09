"""Is the Anthropic API key usable? Checked at start so a missing/wrong key shows in the overlay title instead of
stopping the app. Uses the models list endpoint: free, no tokens."""

from __future__ import annotations

from typing import Callable

KEY_OK = ""
KEY_MISSING = "No API key"
KEY_INVALID = "Invalid API key"
KEY_UNREACHABLE = "API unreachable"

# Phrases in an agent's error text that mean the key itself was refused (HTTP 401/403).
_AUTH_MARKERS = (
    "AuthenticationError", "PermissionDeniedError", "invalid x-api-key", "authentication_error",
    "Anthropic authentication failed",  # langchain-anthropic, raised before any request when no key is set
)


def check_api_key(key: str, *, list_models: Callable[[str], object] | None = None) -> str:
    """KEY_OK, or a short problem to show in the title. ``list_models`` is replaced in tests."""
    if not key.strip():
        return KEY_MISSING
    import anthropic

    call = list_models or (lambda k: anthropic.Anthropic(api_key=k, max_retries=0, timeout=10).models.list(limit=1))
    try:
        call(key)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        return KEY_INVALID
    except anthropic.APIConnectionError:  # offline, proxy, timeout: the key may be fine
        return KEY_UNREACHABLE
    except anthropic.APIStatusError:  # rate limit, overload: the key was accepted
        return KEY_OK
    return KEY_OK


def is_auth_error(text: str) -> bool:
    return any(marker in text for marker in _AUTH_MARKERS)
