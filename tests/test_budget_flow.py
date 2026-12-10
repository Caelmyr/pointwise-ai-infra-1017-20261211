import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from spoolbudget.desk import new_state, operate, session

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = REPO / 'examples'


def load(name):
    return json.loads((EXAMPLES / name).read_text(encoding='utf8'))


class ExampleLedgerCase(TestCase):
    """Builds one ledger per example variant exactly as the CLI scenario does."""

    def make_ledger(self, packing_file):
        directory = self.enterContext(TemporaryDirectory())
        path = Path(directory) / 'ledger.json'
        window = load('window.json')
        plan = load(packing_file)
        acks = load('acknowledge.json')
        with session(path, write=True) as state:
            state.update(new_state())
        operate(path, 'source', 'freeze', window)
        operate(path, 'pack', 'store', plan)
        operate(path, 'cycle', 'open', {'cycle': 'night', 'total': 8})
        operate(path, 'cycle', 'hold', {'cycle': 'night', 'job': 'train', 'plan': 'run', 'tokens': 8})
        # Checkpoint saved before any training, mirroring the task sequence.
        untrained = Path(directory) / 'untrained.json'
        untrained.write_bytes(path.read_bytes())
        operate(path, 'cycle', 'wait', {'cycle': 'night', 'job': 'decode', 'tokens': 6})
        operate(path, 'receipt', 'ack', acks)
        return path, untrained

    def test_full_sample_proves_all_eight_positions_and_releases_eight(self):
        path, _ = self.make_ledger('full.json')
        report = operate(path, 'metrics', 'report', {'plan': 'run'})
        self.assertEqual((report['valid_positions'], report['proven_positions'],
                          report['remaining_positions']), (8, 8, 0))
        self.assertEqual(report['state'], 'ready')
        grant = operate(path, 'grant', 'release',
                        {'cycle': 'night', 'job': 'train', 'grant': 'g1'})
        self.assertEqual(grant['status'], 'released')
        self.assertEqual(grant['tokens'], 8)
        status = operate(path, 'cycle', 'status', {'cycle': 'night'})
        self.assertEqual((status['held'], status['open_grants']), (0, 8))

    def test_overlap_sample_reports_six_distinct_positions_not_eight(self):
        path, _ = self.make_ledger('overlap.json')
        report = operate(path, 'metrics', 'report', {'plan': 'run'})
        self.assertEqual((report['valid_positions'], report['proven_positions'],
                          report['remaining_positions']), (8, 6, 2))
        self.assertEqual(report['scheduled'], 8)  # each receipt still reports 4
        self.assertEqual(report['done_ratio'], '3/4')
        self.assertEqual(report['state'], 'waiting')
        self.assertEqual(report['document_progress']['story']['proven_spans'], [[0, 6]])
        self.assertEqual(report['document_progress']['story']['remaining_spans'], [[6, 8]])

    def test_retain_default_keeps_full_reservation_for_partial_window(self):
        path, _ = self.make_ledger('overlap.json')
        held = operate(path, 'grant', 'release',
                       {'cycle': 'night', 'job': 'train', 'grant': 'g1'})
        self.assertEqual(held['status'], 'held')
        self.assertEqual(held['policy'], 'retain')
        self.assertEqual(held['tokens'], 8)
        # No grant exists, so the successor cannot start.
        with self.assertRaises(KeyError):
            operate(path, 'grant', 'claim',
                    {'cycle': 'night', 'job': 'decode', 'grant': 'g1', 'request': 'r'})
        status = operate(path, 'cycle', 'status', {'cycle': 'night'})
        self.assertEqual((status['held'], status['issued_grants']), (8, 0))

    def test_early_release_caps_at_proven_and_keeps_remaining_covered(self):
        path, _ = self.make_ledger('overlap.json')
        grant = operate(path, 'grant', 'release',
                        {'cycle': 'night', 'job': 'train', 'grant': 'g1', 'policy': 'early-release'})
        self.assertEqual(grant['status'], 'released')
        self.assertEqual(grant['tokens'], 6)
        self.assertEqual(grant['reservation_kept'], 2)
        owner = operate(path, 'grant', 'audit-owner', {'cycle': 'night', 'job': 'train'})
        self.assertTrue(owner['balanced'])
        self.assertEqual(owner['accounted'], 8)
        full = operate(path, 'checkpoint', 'full', {'cycle': 'night', 'job': 'train'})
        self.assertEqual(full['remaining_positions'], 2)
        self.assertEqual(full['remaining_ranges'], {'story': [[6, 8]]})

    def test_untrained_checkpoint_shows_zero_proven_and_full_remaining(self):
        path, untrained = self.make_ledger('overlap.json')
        mark = operate(untrained, 'checkpoint', 'capture',
                       {'cycle': 'night', 'job': 'train', 'checkpoint': 'start', 'tick': 1})
        self.assertEqual(mark['proven_positions'], 0)
        self.assertEqual(mark['remaining_positions'], 8)
        self.assertEqual(mark['pending'], ['a', 'b'])


class ProgressiveReleaseCase(TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / 'ledger.json'
        with session(self.path, write=True) as state:
            state.update(new_state())
        operate(self.path, 'source', 'freeze', load('window.json'))
        operate(self.path, 'pack', 'store', load('full.json'))
        operate(self.path, 'cycle', 'open', {'cycle': 'night', 'total': 8})
        operate(self.path, 'cycle', 'hold', {'cycle': 'night', 'job': 'train', 'plan': 'run', 'tokens': 8})

    def release(self, grant):
        return operate(self.path, 'grant', 'release',
                       {'cycle': 'night', 'job': 'train', 'grant': grant, 'policy': 'early-release'})

    def test_each_early_release_caps_at_newly_proven_positions(self):
        operate(self.path, 'receipt', 'ack',
                {'plan': 'run', 'receipts': [{'chunk': 'a', 'attempt': 1, 'status': 'ok', 'count': 4}]})
        first = self.release('g1')
        self.assertEqual(first['tokens'], 4)
        self.assertEqual(first['reservation_kept'], 4)
        # Repeating before more proof releases nothing new.
        again = self.release('g2')
        self.assertEqual(again['status'], 'held')
        self.assertEqual(again['reason'], 'no-new-proven-positions')
        self.assertEqual(again['tokens'], 4)
        with self.assertRaises(KeyError):
            operate(self.path, 'grant', 'status', {'cycle': 'night', 'grant': 'g2'})
        operate(self.path, 'receipt', 'ack',
                {'plan': 'run', 'receipts': [{'chunk': 'b', 'attempt': 1, 'status': 'ok', 'count': 4}]})
        second = self.release('g2')
        self.assertEqual(second['tokens'], 4)
        self.assertEqual(second['reservation_kept'], 0)
        self.assertTrue(second['completed'])
        owner = operate(self.path, 'grant', 'audit-owner', {'cycle': 'night', 'job': 'train'})
        self.assertTrue(owner['balanced'])
        self.assertEqual(owner['accounted'], 8)
        status = operate(self.path, 'cycle', 'status', {'cycle': 'night'})
        self.assertEqual(status['issued_grants'], 8)
        self.assertEqual(status['held'], 0)


class SchedulerRetryCase(TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / 'ledger.json'
        with session(self.path, write=True) as state:
            state.update(new_state())
        operate(self.path, 'source', 'freeze', load('window.json'))
        operate(self.path, 'pack', 'store', load('full.json'))
        operate(self.path, 'cycle', 'open', {'cycle': 'night', 'total': 8})
        operate(self.path, 'cycle', 'hold', {'cycle': 'night', 'job': 'train', 'plan': 'run', 'tokens': 8})
        operate(self.path, 'cycle', 'wait', {'cycle': 'night', 'job': 'decode', 'tokens': 6})
        operate(self.path, 'cycle', 'wait', {'cycle': 'night', 'job': 'relay', 'tokens': 6})
        operate(self.path, 'receipt', 'ack', load('acknowledge.json'))
        operate(self.path, 'grant', 'release',
                {'cycle': 'night', 'job': 'train', 'grant': 'g1'})
        self.claim = {'cycle': 'night', 'job': 'decode', 'grant': 'g1', 'request': 'req-1'}

    def test_replayed_request_reads_back_original_and_debits_once(self):
        first = operate(self.path, 'grant', 'claim', self.claim)
        self.assertEqual(first['status'], 'claimed')
        # Re-open via a fresh process/session and replay the identical request.
        replay = operate(self.path, 'grant', 'claim', dict(self.claim))
        self.assertEqual(replay['status'], 'existing')
        self.assertEqual(replay['grant_seal'], first['grant_seal'])
        view = operate(self.path, 'grant', 'status', {'cycle': 'night', 'grant': 'g1'})
        self.assertEqual(view['withdrawn'], 6)
        self.assertEqual(view['remaining'], 2)
        self.assertEqual(len(view['claims']), 1)

    def test_same_job_new_request_cannot_spend_the_original_again(self):
        operate(self.path, 'grant', 'claim', self.claim)
        with self.assertRaises(ValueError):
            operate(self.path, 'grant', 'claim', {**self.claim, 'request': 'req-2'})
        view = operate(self.path, 'grant', 'status', {'cycle': 'night', 'grant': 'g1'})
        self.assertEqual(view['withdrawn'], 6)
        self.assertEqual(len(view['claims']), 1)

    def test_other_registered_job_with_same_need_is_blocked_by_balance(self):
        operate(self.path, 'grant', 'claim', self.claim)
        with self.assertRaises(ValueError):
            operate(self.path, 'grant', 'claim',
                    {'cycle': 'night', 'job': 'relay', 'grant': 'g1', 'request': 'req-9'})

    def test_request_id_conflict_cannot_open_second_receipt(self):
        operate(self.path, 'grant', 'claim', self.claim)
        # Same request id, different job.
        with self.assertRaises(ValueError):
            operate(self.path, 'grant', 'claim',
                    {'cycle': 'night', 'job': 'relay', 'grant': 'g1', 'request': 'req-1'})
        # Same request id, different (missing) grant.
        with self.assertRaises(ValueError):
            operate(self.path, 'grant', 'claim',
                    {'cycle': 'night', 'job': 'relay', 'grant': 'g2', 'request': 'req-1'})
        audit = operate(self.path, 'grant', 'audit', {'cycle': 'night'})
        self.assertEqual(audit['duplicate_requests'], [])
        self.assertEqual(audit['request_conflicts'], [])
        status = operate(self.path, 'cycle', 'status', {'cycle': 'night'})
        self.assertEqual(status['withdrawn'], 6)
        self.assertEqual(status['open_grants'], 2)
