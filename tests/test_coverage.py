from random import Random
from unittest import TestCase

from spoolbudget.corpus.coverage import compute
from spoolbudget.desk import invoke, new_state
from spoolbudget.receipts.service import latest


def build(window, chunks, receipts=None):
    state = new_state()
    invoke(state, 'source', 'freeze', window)
    invoke(state, 'pack', 'store', {'window': window['window'], 'plan': 'run', 'chunks': chunks})
    if receipts:
        invoke(state, 'receipt', 'ack', {'plan': 'run', 'receipts': receipts})
    plan = state['plans']['run']
    window_row = state['windows'][window['window']]
    return state, compute(plan, window_row, latest(state, 'run'))


def chunk(cid, first, end, *, doc='story', rev='r0', worker='local'):
    return {'chunk': cid, 'doc': doc, 'revision': rev, 'first': first, 'end': end, 'worker': worker}


def ok(cid, count, *, worker='local', attempt=1):
    return {'chunk': cid, 'worker': worker, 'attempt': attempt, 'status': 'ok', 'count': count}


def interrupted(cid, count, *, worker='local', attempt=1):
    return {'chunk': cid, 'worker': worker, 'attempt': attempt, 'status': 'interrupted', 'count': count}


class TestCoverage(TestCase):
    def test_overlapping_ok_chunks_count_distinct_positions_once(self):
        window = {'window': 'cube', 'documents': [
            {'doc': 'story', 'revision': 'r0', 'length': 10, 'valid': [[0, 8]]}]}
        _, covered = build(window, [chunk('a', 0, 4), chunk('b', 2, 6)],
                           [ok('a', 4), ok('b', 4)])
        self.assertEqual(covered['valid'], 8)
        self.assertEqual(covered['proven'], 6)
        self.assertEqual(covered['remaining'], 2)
        self.assertEqual(covered['documents']['story']['proven_spans'], [[0, 6]])
        self.assertEqual(covered['documents']['story']['remaining_spans'], [[6, 8]])
        self.assertEqual(covered['interrupted'], 0)
        self.assertEqual(covered['pending_chunks'], ())

    def test_full_adjacent_chunks_prove_the_whole_window(self):
        window = {'window': 'cube', 'documents': [
            {'doc': 'story', 'revision': 'r0', 'length': 10, 'valid': [[0, 8]]}]}
        _, covered = build(window, [chunk('a', 0, 4), chunk('b', 4, 8)],
                           [ok('a', 4), ok('b', 4)])
        self.assertEqual((covered['valid'], covered['proven'], covered['remaining']), (8, 8, 0))
        self.assertEqual(covered['documents']['story']['proven_spans'], [[0, 8]])

    def test_interrupted_receipt_adds_no_proven_positions(self):
        window = {'window': 'cube', 'documents': [
            {'doc': 'story', 'revision': 'r0', 'length': 10, 'valid': [[0, 8]]}]}
        _, covered = build(window, [chunk('a', 0, 4), chunk('b', 4, 8)],
                           [ok('a', 4), interrupted('b', 3)])
        self.assertEqual(covered['proven'], 4)
        self.assertEqual(covered['remaining'], 4)
        self.assertEqual(covered['interrupted'], 3)
        self.assertEqual(covered['pending_chunks'], ('b',))

    def test_only_highest_attempt_receipt_counts(self):
        window = {'window': 'cube', 'documents': [
            {'doc': 'story', 'revision': 'r0', 'length': 10, 'valid': [[0, 8]]}]}
        state, covered = build(window, [chunk('a', 0, 4), chunk('b', 4, 8)],
                               [ok('a', 4), ok('b', 4, attempt=1),
                                interrupted('b', 2, attempt=2)])
        self.assertEqual(covered['proven'], 4)
        self.assertEqual(covered['pending_chunks'], ('b',))
        invoke(state, 'receipt', 'ack', {'plan': 'run', 'receipts': [ok('b', 4, attempt=3)]})
        again = compute(state['plans']['run'], state['windows']['cube'], latest(state, 'run'))
        self.assertEqual(again['proven'], 8)
        self.assertEqual(again['pending_chunks'], ())

    def test_repeated_and_unordered_receipts_are_stable(self):
        window = {'window': 'cube', 'documents': [
            {'doc': 'story', 'revision': 'r0', 'length': 10, 'valid': [[0, 8]]}]}
        state, first = build(window, [chunk('a', 0, 4), chunk('b', 4, 8)],
                             [ok('b', 4), ok('a', 4)])
        invoke(state, 'receipt', 'ack', {'plan': 'run', 'receipts': [ok('a', 4), ok('b', 4)]})
        second = compute(state['plans']['run'], state['windows']['cube'], latest(state, 'run'))
        self.assertEqual(first['proven'], 8)
        self.assertEqual(second['proven'], 8)
        self.assertEqual(second['documents'], first['documents'])

    def test_padding_inside_a_chunk_never_counts(self):
        window = {'window': 'masked', 'documents': [
            {'doc': 'note', 'revision': 'v1', 'length': 10, 'valid': [[0, 3], [4, 9]]}]}
        _, covered = build(window, [chunk('a', 0, 10, doc='note', rev='v1')], [ok('a', 8)])
        self.assertEqual(covered['valid'], 8)
        self.assertEqual(covered['proven'], 8)
        self.assertEqual(covered['remaining'], 0)
        self.assertEqual(covered['scheduled'], 8)

    def test_span_crossing_padding_proves_only_valid_pieces(self):
        window = {'window': 'masked', 'documents': [
            {'doc': 'note', 'revision': 'v1', 'length': 10, 'valid': [[0, 3], [4, 9]]}]}
        _, covered = build(window, [chunk('a', 2, 6, doc='note', rev='v1')], [ok('a', 3)])
        self.assertEqual(covered['documents']['note']['proven_spans'], [[2, 3], [4, 6]])
        self.assertEqual(covered['proven'], 3)
        self.assertEqual(covered['remaining'], 5)

    def test_empty_valid_window_has_no_ratio_and_no_positions(self):
        window = {'window': 'nil', 'documents': [
            {'doc': 'note', 'revision': 'v1', 'length': 10, 'valid': []}]}
        state, covered = build(window, [chunk('a', 0, 5, doc='note', rev='v1')])
        self.assertEqual((covered['valid'], covered['proven'], covered['remaining']), (0, 0, 0))
        report = invoke(state, 'metrics', 'report', {'plan': 'run'})
        self.assertEqual(report['state'], 'empty')
        self.assertIsNone(report['done_ratio'])
        self.assertEqual(report['valid_positions'], 0)

    def test_same_numeric_position_in_different_documents_is_distinct(self):
        window = {'window': 'twin', 'documents': [
            {'doc': 'one', 'revision': 'r', 'length': 4, 'valid': [[0, 4]]},
            {'doc': 'two', 'revision': 'r', 'length': 4, 'valid': [[0, 4]]}]}
        chunks = [chunk('a', 0, 4, doc='one', rev='r'), chunk('b', 0, 4, doc='two', rev='r')]
        _, covered = build(window, chunks, [ok('a', 4), ok('b', 4)])
        self.assertEqual(covered['valid'], 8)
        self.assertEqual(covered['proven'], 8)
        self.assertEqual(set(covered['documents']), {'one', 'two'})

    def test_large_coordinates_remain_sparse(self):
        huge = 10_000_000
        window = {'window': 'big', 'documents': [
            {'doc': 'story', 'revision': 'r0', 'length': huge, 'valid': [[huge - 4, huge]]}]}
        _, covered = build(window, [chunk('a', huge - 4, huge)], [ok('a', 4)])
        self.assertEqual(covered['valid'], 4)
        self.assertEqual(covered['proven'], 4)
        spans = covered['documents']['story']['proven_spans']
        self.assertEqual(spans, [[huge - 4, huge]])

    def test_worker_filter_only_merges_that_workers_footprints(self):
        window = {'window': 'cube', 'documents': [
            {'doc': 'story', 'revision': 'r0', 'length': 10, 'valid': [[0, 8]]}]}
        state, _ = build(window, [chunk('a', 0, 4, worker='x'), chunk('b', 4, 8, worker='y')],
                         [ok('a', 4, worker='x'), ok('b', 4, worker='y')])
        plan = state['plans']['run']
        heads = {name: row for name, row in latest(state, 'run').items() if row['worker'] == 'x'}
        covered = compute(plan, state['windows']['cube'], heads, worker='x')
        self.assertEqual(covered['proven'], 4)
        self.assertEqual(covered['chunks_seen'], 1)
        self.assertEqual(covered['documents']['story']['proven_spans'], [[0, 4]])

    def test_matches_dense_oracle_across_random_masks_and_overlaps(self):
        rng = Random(2024)
        for _ in range(60):
            length = rng.randint(4, 24)
            mask = sorted({rng.randrange(length) for _ in range(rng.randint(0, length))})
            valid = []
            for pos in mask:
                if valid and pos == valid[-1][1]:
                    valid[-1][1] = pos + 1
                else:
                    valid.append([pos, pos + 1])
            state = new_state()
            window = {'window': 'w', 'documents': [
                {'doc': 'story', 'revision': 'r0', 'length': length, 'valid': valid}]}
            invoke(state, 'source', 'freeze', window)
            rows = []
            for cid in range(rng.randint(1, 6)):
                lo = rng.randrange(length)
                hi = rng.randrange(lo + 1, length + 1)
                rows.append(chunk(f'c{cid}', lo, hi))
            invoke(state, 'pack', 'store', {'window': 'w', 'plan': 'run', 'chunks': rows})
            receipts = []
            proven_dense = set()
            for row in rows:
                if rng.random() < 0.7:
                    receipts.append(ok(row['chunk'],
                                       sum(1 for p in range(row['first'], row['end']) if p in set(mask))))
                    proven_dense |= {p for p in range(row['first'], row['end']) if p in set(mask)}
            invoke(state, 'receipt', 'ack', {'plan': 'run', 'receipts': receipts})
            covered = compute(state['plans']['run'], state['windows']['w'], latest(state, 'run'))
            valid_set = set(mask)
            self.assertEqual(covered['valid'], len(valid_set))
            self.assertEqual(covered['proven'], len(proven_dense))
            self.assertEqual(covered['remaining'], len(valid_set - proven_dense))
            union = {p for lo, hi in covered['documents']['story']['proven_spans']
                     for p in range(lo, hi)}
            self.assertEqual(union, proven_dense)
            left = {p for lo, hi in covered['documents']['story']['remaining_spans']
                    for p in range(lo, hi)}
            self.assertEqual(left, valid_set - proven_dense)
