"""Rank eligible fallback candidates without dispatching or changing quota state."""

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from alternate_policy import Alternate, Attempt, choose_alternate


class TaskComplexity(Enum):
    ROUTINE = 'routine'
    COMPLEX = 'complex'


@dataclass(frozen=True)
class CandidateObservation:
    route: Alternate
    input_price: Decimal | None
    output_price: Decimal | None
    healthy: bool
    quality_score: float
    successful_requests: int
    measured_requests: int
    latency_p95_ms: int
    rpm_limit: int
    tpm_limit: int
    daily_limit: int


@dataclass(frozen=True)
class RankedAlternate:
    model: str
    reliability: float
    quality: float
    quota_headroom: float
    p95_latency_ms: int
    context_capacity: int


def is_verified_zero(price):
    return isinstance(price, Decimal) and price.is_finite() and price.is_zero()


def measure_candidate(observation):
    limits = observation.rpm_limit, observation.tpm_limit, observation.daily_limit
    remaining = observation.route.free_rpm, observation.route.free_tpm, observation.route.free_requests
    if any(type(limit) is not int or limit <= 0 for limit in limits):
        return None
    if any(type(free) is not int or not 0 < free <= limit for free, limit in zip(remaining, limits)):
        return None
    if (type(observation.successful_requests) is not int or type(observation.measured_requests) is not int
            or not 0 <= observation.successful_requests <= observation.measured_requests or observation.measured_requests < 1
            or type(observation.latency_p95_ms) is not int or observation.latency_p95_ms <= 0
            or type(observation.quality_score) not in (float, int)
            or not 0 <= observation.quality_score <= 1):
        return None
    # Shrink very small samples toward a neutral prior so a one-off result
    # does not receive the same confidence as a longer measured record.
    reliability = (observation.successful_requests + 2) / (observation.measured_requests + 4)
    quota_headroom = min(free / limit for free, limit in zip(remaining, limits))
    return RankedAlternate(observation.route.model, reliability, observation.quality_score,
                           quota_headroom, observation.latency_p95_ms, observation.route.usable_context)


def rank_alternates(attempt: Attempt, observations, *, complexity: TaskComplexity, requires_reasoning=False, approved_tools=frozenset(), now=None):
    if not isinstance(complexity, TaskComplexity):
        raise ValueError('Choose a supported task complexity')
    ranked = []
    declared_models = set()
    for observation in observations:
        route = observation.route
        if route.model in declared_models:
            raise ValueError('A candidate model must have one current observation')
        declared_models.add(route.model)
        if observation.healthy is not True or not all(map(is_verified_zero, (observation.input_price, observation.output_price))):
            continue
        if requires_reasoning and 'reasoning' not in route.capabilities:
            continue
        measured = measure_candidate(observation)
        if measured is None or choose_alternate(attempt, route, approved_tools=approved_tools, now=now) is None:
            continue
        ranked.append(measured)

    def priority(candidate):
        if complexity is TaskComplexity.COMPLEX:
            return (-candidate.quality, -candidate.reliability, -candidate.quota_headroom,
                    candidate.p95_latency_ms, -candidate.context_capacity, candidate.model)
        return (-candidate.reliability, candidate.p95_latency_ms, -candidate.quota_headroom,
                -candidate.quality, -candidate.context_capacity, candidate.model)

    return tuple(sorted(ranked, key=priority))
