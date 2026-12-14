"""Fail-closed first-turn Messages fallback selection for the tested free cohort."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3
import time

LOCAL_MODEL = "ollama/qwen3.5:2b-q4_K_M"
FREE_MODELS = {
    "gemini/models/gemini-3.5-flash-lite": ("gemini", "gemini-3.5-flash-lite"),
    "nvidia_nim/nvidia/nemotron-3.5-lightning-30b-a3b": ("nvidia_nim", "nvidia/nemotron-3.5-lightning-30b-a3b"),
    "open_router/liquid/lfm-3-1.7b:free": ("openrouter_free", "liquid/lfm-3-1.7b:free"),
}


@dataclass(frozen=True)
class Budget:
    count_minute: int
    tokens_minute: int
    count_day: int


def scope_budget(conn, scope, now):
    row = conn.execute("""SELECT count(*),
        coalesce(sum(CASE WHEN timestamp > ? THEN 1 END), 0),
        coalesce(sum(CASE WHEN timestamp > ? THEN tokens END), 0)
        FROM usage WHERE scope = ? AND timestamp > ?""",
        (now - 60, now - 60, scope, now - 86400)).fetchone()
    return Budget(row[1], row[2], row[0])


def within_limits(budget, caps, tokens):
    return all(caps.get(key) is None or total <= caps[key] for key, total in (
        ("rpm", budget.count_minute + 1), ("tpm", budget.tokens_minute + tokens),
        ("daily", budget.count_day + 1)))


def portable_messages(request):
    """Require first-turn text and leave provider-specific state on its origin."""
    if set(request) - {"model", "system", "messages", "max_tokens", "stream"}:
        return False
    if not isinstance(request.get("system", ""), str):
        return False
    messages = request.get("messages")
    if not isinstance(messages, list) or len(messages) != 1:
        return False
    turn = messages[0]
    if not isinstance(turn, dict) or set(turn) != {"role", "content"} or turn["role"] != "user":
        return False
    return isinstance(turn["content"], str) and bool(turn["content"].strip())


def choose_fallback(*, protocol, primary, request, reserved_input_tokens, policy,
                    quota_db: Path, health, now=None):
    """Select one candidate without writes. Transport still owns atomic reservation."""
    if (protocol != "messages" or primary not in FREE_MODELS
            or type(reserved_input_tokens) is not int or not 1 <= reserved_input_tokens <= 12000
            or type(request.get("max_tokens")) is not int or not 1 <= request["max_tokens"] <= 4096
            or not portable_messages(request) or not quota_db.is_file()):
        return ()
    now = time.time() if now is None else now
    try:
        with closing(sqlite3.connect(quota_db.as_uri() + "?mode=ro", uri=True, timeout=2)) as conn:
            conn.execute("BEGIN")
            eligible = []
            for model, (scope, native_model) in FREE_MODELS.items():
                route_health = health.get(model, {})
                if (model == primary or route_health.get("verified_free") is not True
                        or route_health.get("unavailable_until", float("inf")) > now):
                    continue
                caps = policy.get(scope, {})
                if not caps.get("enabled") or (scope == "openrouter_free" and not caps.get("free_only")):
                    continue
                model_caps = caps.get("models", {}).get(native_model)
                if scope == "gemini" and not model_caps:
                    continue
                if not within_limits(scope_budget(conn, scope, now), caps, reserved_input_tokens):
                    continue
                if model_caps and not within_limits(
                    scope_budget(conn, f"{scope}/model/{native_model}", now),
                    model_caps, reserved_input_tokens,
                ):
                    continue
                eligible.append((route_health.get("latency_ms", float("inf")), model))
            local = health.get(LOCAL_MODEL, {})
            if (
                local.get("verified_free") is True and local.get("local_only") is True
                and local.get("destination") in {"http://127.0.0.1:11434", "http://localhost:11434"}
                and local.get("unavailable_until", float("inf")) <= now
                and reserved_input_tokens + request["max_tokens"] <= 3584
            ):
                eligible.append((local.get("latency_ms", float("inf")), LOCAL_MODEL))
            return (min(eligible)[1],) if eligible else ()
    except (OSError, sqlite3.Error, ValueError):
        return ()
