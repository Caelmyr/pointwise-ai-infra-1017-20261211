from itertools import combinations, permutations
from random import Random
from unittest import TestCase

from spoolbudget.corpus.contracts import Span
from spoolbudget.corpus.geometry import masked, normalize, surviving
from spoolbudget.desk import invoke, new_state
from spoolbudget.packing.stats import sweep
from spoolbudget.runners import data
from support import DONE_LEFT, DONE_RIGHT, INTERRUPTED, LEFT, RIGHT, WINDOW


class TestIntervalProperties(TestCase):
    def test_interval_geometry_matches_small_dense_reference(self):
        random = Random(133)
        for _ in range(30):
            length = random.randint(2, 18)
            valid = []
            for _ in range(random.randint(0, 12)):
                left = random.randrange(length)
                right = random.randint(left + 1, length)
                valid.append(Span(left, right))
            ground = {point for span in valid for point in range(span.first, span.end)}
            normalized = normalize(valid)
            ranges = set(range(length))
            self.assertEqual({point for span in normalized for point in range(span.first, span.end)}, ground)
            self.assertEqual({point for span in masked(normalized, 0, length)
                              for point in range(span.first, span.end)}, ranges - ground)
            self.assertTrue(all(a.end < b.first for a, b in zip(normalized, normalized[1:])))
            for low, high in combinations(range(length + 1), 2):
                actual = {point for span in surviving(normalized, Span(low, high))
                          for point in range(span.first, span.end)}
                self.assertEqual(actual, ground.intersection(range(low, high)))

    def test_overlap_histogram_matches_dense_per_position_counter(self):
        positions = [0, 1, 4, 5, 9, 10]
        spans = [{'first': left, 'end': right} for left, right in combinations(positions, 2)]
        for first, middle, last in combinations(spans, 3):
            group = [first, middle, last]
            dense = [sum(row['first'] <= point < row['end'] for row in group) for point in range(10)]
            expected = {degree: dense.count(degree) for degree in [1, 2, 3] if degree in dense}
            self.assertEqual(sweep(group), expected)
            self.assertEqual(sum(key * width for key, width in expected.items()),
                             sum(row['end'] - row['first'] for row in group))

    def test_receipt_order_does_not_change_stats_or_worker_assignment(self):
        baseline = None
        corrected = {**DONE_RIGHT, 'attempt': 2}
        for order in permutations([DONE_LEFT, INTERRUPTED, corrected]):
            state = new_state()
            invoke(state, 'source', 'freeze', WINDOW)
            invoke(state, 'pack', 'store', {'window': 'pool', 'plan': 'run', 'chunks': [LEFT, RIGHT]})
            for receipt in order:
                invoke(state, 'receipt', 'ack', {'plan': 'run', 'receipts': [receipt]})
            summary = invoke(state, 'metrics', 'report', {'plan': 'run'})
            inspect = invoke(state, 'receipt', 'inspect', {'plan': 'run'})
            self.assertEqual(summary['reported_done'], 8)
            self.assertEqual(summary['incomplete_tokens'], 0)
            self.assertEqual(inspect['attempts_per_chunk'], {1: 1, 2: 1})
            if baseline is None:
                baseline = summary, inspect
            self.assertEqual((summary, inspect), baseline)

    def test_tail_width_is_neither_padded_nor_dropped(self):
        for width in (1, 2, 31, 32, 33, 63, 64, 65, 137):
            with self.subTest(width=width):
                window, plan, receipts = data(width)
                state = new_state()
                frozen = invoke(state, 'source', 'freeze', window)
                schedule = invoke(state, 'pack', 'store', plan)
                acknowledged = invoke(state, 'receipt', 'ack', {'plan': 'run', 'receipts': receipts})
                metrics = invoke(state, 'metrics', 'report', {'plan': 'run'})
                docs = invoke(state, 'source', 'inspect', {'window': 'cube'})
                self.assertEqual(frozen['tokens'], width)
                self.assertEqual(schedule['scheduled_tokens'], width)
                self.assertEqual(acknowledged['recorded'], len(plan['chunks']))
                self.assertEqual(metrics['reported_done'], width)
                self.assertEqual(metrics['done_ratio'], '1')
                self.assertEqual(docs['documents'][0]['padding'], [[width, width + 2]])
