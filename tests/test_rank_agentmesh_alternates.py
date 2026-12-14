from dataclasses import replace
from decimal import Decimal
import unittest

from alternate_policy import Alternate, Attempt
from rank_agentmesh_alternates import CandidateObservation, TaskComplexity, rank_alternates


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.attempt = Attempt(True, 'fixture/origin', 1500, 500, False, False, False, False,
                               frozenset(), False, 'rate_limit', True, False)
        route = Alternate('fixture/a', True, True, 6000, frozenset({'streaming', 'tools', 'vision', 'reasoning'}),
                          5, 4000, 35, 9)
        self.a = CandidateObservation(route, Decimal(0), Decimal(0), True, .8, 82, 100, 400, 10, 8000, 50)
        self.b = replace(self.a, route=replace(route, model='fixture/b'), quality_score=.94,
                         successful_requests=72, latency_p95_ms=850)

    def models(self, *observations, attempt=None, complexity=TaskComplexity.ROUTINE, requires_reasoning=False):
        return tuple(item.model for item in rank_alternates(attempt or self.attempt, observations,
                     complexity=complexity, requires_reasoning=requires_reasoning, now=10))

    def test_priority_changes_with_task_complexity(self):
        self.assertEqual(self.models(self.b, self.a), ('fixture/a', 'fixture/b'))
        self.assertEqual(self.models(self.a, self.b, complexity=TaskComplexity.COMPLEX), ('fixture/b', 'fixture/a'))

    def test_unverified_cost_and_unhealthy_routes_are_excluded(self):
        for unverified in (None, Decimal('0.0001'), Decimal('NaN')):
            with self.subTest(price=unverified):
                self.assertEqual(self.models(replace(self.a, output_price=unverified), self.b), ('fixture/b',))
        self.assertFalse(self.models(replace(self.a, healthy=False), replace(self.b, route=replace(self.b.route, fresh_entitlement=False))))

    def test_context_reasoning_and_vision_are_required(self):
        narrow = replace(self.a, route=replace(self.a.route, usable_context=1900))
        basic = replace(self.b, route=replace(self.b.route, capabilities=frozenset({'streaming'})))
        self.assertFalse(self.models(narrow, basic, attempt=replace(self.attempt, has_images=True), requires_reasoning=True))

    def test_unsafe_replay_is_refused_regardless_of_score(self):
        for flag in ('released_output', 'opaque_state_present', 'pending_tool', 'completed_side_effect', 'alternate_already_used'):
            with self.subTest(flag=flag):
                self.assertFalse(self.models(self.a, self.b, attempt=replace(self.attempt, **{flag: True})))

    def test_quota_cooldown_and_invalid_realism_are_enforced(self):
        for route in (replace(self.a.route, free_tpm=100), replace(self.a.route, cooldown_until=11),
                      replace(self.a.route, free_requests=0)):
            self.assertEqual(self.models(replace(self.a, route=route), self.b), ('fixture/b',))
        self.assertFalse(self.models(replace(self.a, rpm_limit=0), replace(self.b, quality_score=float('nan'))))

    def test_ties_are_deterministic_and_duplicate_observations_are_rejected(self):
        tied = replace(self.a, route=replace(self.a.route, model='fixture/b'))
        self.assertEqual(self.models(tied, self.a), ('fixture/a', 'fixture/b'))
        with self.assertRaises(ValueError):
            self.models(self.a, self.a)

    def test_tool_scope_requires_explicit_admission(self):
        attempt = replace(self.attempt, tools=frozenset({'fixture_lookup'}))
        self.assertFalse(self.models(self.a, attempt=attempt))
        result = rank_alternates(attempt, (self.a,), complexity=TaskComplexity.ROUTINE,
                                 approved_tools=frozenset({'fixture_lookup'}), now=10)
        self.assertEqual(tuple(item.model for item in result), ('fixture/a',))
