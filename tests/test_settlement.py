from pathlib import Path
from tempfile import TemporaryDirectory

from spoolbudget.desk import session
from support import DONE_LEFT, DeskCase


class TestSettlement(DeskCase):
    def test_open_issue_returns_seal_and_preserves_conservation(self):
        grant = self.issue()
        self.assertEqual(len(grant['seal']), 64)
        self.ok('grant audit-owner', {'cycle': 'night', 'job': 'train'},
                {'original': 8, 'accounted': 8, 'balanced': True, 'grant_count': 1, 'open_held': 0})
        self.ok('cycle status', {'cycle': 'night'}, {'held': 0, 'total': 8, 'unreserved': 0})

    def test_waiting_window_leaves_grant_absent(self):
        self.ack(DONE_LEFT)
        response = self.ok('grant release', {'cycle': 'night', 'job': 'train', 'grant': 'later'},
                           {'status': 'held', 'job': 'train', 'tokens': 8})
        self.assertEqual(response['reason'], 'window-incomplete-retain')
        self.assertEqual(response['remaining_positions'], 4)
        self.fails(KeyError, 'grant status', {'cycle': 'night', 'grant': 'later'})

    def test_grant_issue_idempotence_survives_new_file_open(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / 'grants.json'
        with session(self.path, write=True) as disk:
            disk.update(self.state)
        self.persistent = True
        before = self.issue()
        after = self.ok('grant release', {'cycle': 'night', 'job': 'train', 'grant': 'grant1'}, {'status': 'existing'})
        self.assertEqual(before['seal'], after['seal'])
        self.assertEqual(before['tokens'], after['tokens'])
        self.fails(ValueError, 'grant release', {'cycle': 'night', 'job': 'train', 'grant': 'another'})

    def test_actual_withdrawal_matches_indivisible_demand(self):
        grant = self.issue()
        request = {'cycle': 'night', 'job': 'decode', 'grant': 'grant1', 'request': 'first'}
        self.ok('grant claim', request, {'tokens': 6, 'grant_seal': grant['seal'], 'status': 'claimed'})
        record = self.ok('grant find', request, {'charged': 6, 'grant_refs': ['grant1']})
        self.assertEqual(len(record['rows']), 1)
        self.ok('grant status', request, {'withdrawn': 6, 'remaining': 2})

    def test_oversize_job_cannot_withdraw_from_grant(self):
        self.issue()
        self.run_action('cycle wait', {'cycle': 'night', 'job': 'archive', 'tokens': 9})
        self.fails(ValueError, 'grant claim', {'cycle': 'night', 'job': 'archive', 'grant': 'grant1', 'request': 'wait'})
        who = self.run_action('grant next', {'cycle': 'night', 'grant': 'grant1'})['candidates']
        self.assertEqual(who, [{'job': 'archive', 'required': 9, 'ready': False}, {'job': 'decode', 'required': 6, 'ready': True}])

    def test_normal_grant_record_never_borrows_cycle_capacity(self):
        self.issue()
        self.run_action('cycle open', {'cycle': 'weekend', 'total': 20})
        self.fails(KeyError, 'grant status', {'cycle': 'weekend', 'grant': 'grant1'})
        self.ok('grant audit', {'cycle': 'night'}, {'duplicate_requests': [], 'overdrawn': [], 'spent': []})
