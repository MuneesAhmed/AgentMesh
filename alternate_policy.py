"""Admission checks for a bounded alternate route."""

from dataclasses import dataclass
import time


TRANSIENT = {"rate_limit", "overloaded", "timeout", "upstream", "unavailable"}


@dataclass(frozen=True)
class Alternate:
    model: str
    verified_free: bool
    fresh_entitlement: bool
    usable_context: int
    capabilities: frozenset[str]
    free_rpm: int
    free_tpm: int
    free_requests: int
    cooldown_until: float


@dataclass(frozen=True)
class Attempt:
    session_bound: bool
    origin: str
    input_estimate: int
    reserved_output: int
    released_output: bool
    opaque_state_present: bool
    pending_tool: bool
    completed_side_effect: bool
    tools: frozenset[str]
    has_images: bool
    failure: str
    retryable: bool
    alternate_already_used: bool


def choose_alternate(attempt, candidate, *, approved_tools=frozenset(), now=None):
    """Single pre-output retry. Active provider guard still owns atomic quota reservations."""
    now = time.time() if now is None else now
    if (not attempt.session_bound or not attempt.origin
            or attempt.released_output or attempt.opaque_state_present or attempt.pending_tool
            or attempt.completed_side_effect or attempt.alternate_already_used
            or not attempt.retryable or attempt.failure not in TRANSIENT
            or not attempt.tools.issubset(approved_tools)):
        return None
    required = {"streaming"} | ({"tools"} if attempt.tools else set()) | ({"vision"} if attempt.has_images else set())
    estimated_input = attempt.input_estimate + max(256, (attempt.input_estimate+7)//8)
    if (candidate.model == attempt.origin or not candidate.verified_free or not candidate.fresh_entitlement
            or candidate.cooldown_until > now or not required.issubset(candidate.capabilities)
            or min(attempt.input_estimate,attempt.reserved_output) < 1
            or estimated_input + attempt.reserved_output > candidate.usable_context
            or candidate.free_rpm < 1 or candidate.free_requests < 1 or candidate.free_tpm < estimated_input):
        return None
    return candidate.model
