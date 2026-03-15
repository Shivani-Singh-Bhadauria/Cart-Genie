from __future__ import annotations

from collections import OrderedDict

from backend.config import settings
from backend.models import ComparisonResult, RuntimeSettingsPayload, RuntimeSettingsResponse

_comparisons: "OrderedDict[str, ComparisonResult]" = OrderedDict()
_runtime_settings: dict[str, str] = {
    "openai_api_key": "",
    "openai_model": "",
}


def save_comparison(result: ComparisonResult) -> ComparisonResult:
    _comparisons[result.id] = result
    while len(_comparisons) > 50:
        _comparisons.popitem(last=False)
    return result


def get_comparison(comparison_id: str) -> ComparisonResult | None:
    return _comparisons.get(comparison_id)


def update_runtime_settings(payload: RuntimeSettingsPayload) -> RuntimeSettingsResponse:
    if payload.clear_openai_api_key:
        _runtime_settings["openai_api_key"] = ""
    elif payload.openai_api_key is not None:
        _runtime_settings["openai_api_key"] = payload.openai_api_key.strip()

    if payload.openai_model is not None:
        _runtime_settings["openai_model"] = payload.openai_model.strip()

    return get_runtime_settings()


def get_runtime_settings() -> RuntimeSettingsResponse:
    session_key = _runtime_settings["openai_api_key"].strip()
    session_model = _runtime_settings["openai_model"].strip()
    env_key = settings.openai_api_key.strip()

    if session_key:
        key_source = "session"
    elif env_key:
        key_source = "env"
    else:
        key_source = "none"

    return RuntimeSettingsResponse(
        live_fetch_requires_key=False,
        has_openai_api_key=bool(session_key or env_key),
        openai_model=session_model or settings.openai_model,
        key_source=key_source,
        note="Live catalog fetch uses free public APIs and does not need a key. Add an OpenAI key only if you want AI-generated explanation text.",
    )


def get_effective_openai_credentials() -> tuple[str, str]:
    session_key = _runtime_settings["openai_api_key"].strip()
    session_model = _runtime_settings["openai_model"].strip()
    return session_key or settings.openai_api_key, session_model or settings.openai_model
