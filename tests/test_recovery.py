from support import DONE_LEFT, DeskCase


class TestRecovery(DeskCase):
    def test_snapshot_captures_only_pending_workers(self):
        self.ack(DONE_LEFT)
        seen = self.mark('partial', 9)
        self.assertEqual(seen['pending'], ['right'])
        self.assertEqual(seen['reserved_at_checkpoint'], 8)
        self.assertEqual(len(seen['proof']), 64)
        restored = self.ok('checkpoint resume', {'cycle': 'night', 'job': 'train', 'from_checkpoint': 'partial'},
                           {'authorized': True, 'chunks': ['right'], 'tokens_needed': 4})
        self.assertEqual(restored['workers'], {'beta': {'queued': 1, 'tokens': 4}})

    def test_checkpoint_clock_cannot_rewind(self):
        first = self.mark('prelude', 2)
        repeat = self.mark('prelude', 2)
        self.assertFalse(repeat['created'])
        self.assertEqual(first['proof'], repeat['proof'])
        self.fails(ValueError, 'checkpoint capture', {'cycle': 'night', 'job': 'train', 'checkpoint': 'old', 'tick': 1})
        self.assertTrue(first['created'])

    def test_reserving_zero_after_release_changes_replay_permission(self):
        self.mark('early', 1)
        self.issue()
        restored = self.run_action('checkpoint resume', {'cycle': 'night', 'job': 'train', 'from_checkpoint': 'early'})
        self.assertEqual((restored['tokens_reserved'], restored['authorized'], restored['chunks']), (0, False, []))
        self.ok('checkpoint full', {'cycle': 'night', 'job': 'train'}, {'complete_replay': False, 'tokens_needed': 8})

    def test_progress_does_not_rewrite_earlier_checkpoint(self):
        old = self.mark('prelude', 1)
        self.ack(DONE_LEFT)
        self.mark('mid', 3)
        self.ok('checkpoint diff', {'cycle': 'night', 'job': 'train', 'before': 'prelude', 'after': 'mid'},
                {'elapsed_ticks': 2, 'progressed': ['left'], 'now_waiting': []})
        listed = self.run_action('checkpoint list', {'cycle': 'night', 'job': 'train'})['checkpoints']
        self.assertEqual(listed[0]['proof'], old['proof'])
        self.assertEqual(listed[0]['pending'], ['left', 'right'])

    def test_pruning_requires_proof_and_keeps_latest(self):
        old = self.mark('earliest', 1)
        newer = self.mark('current', 2)
        body = {'cycle': 'night', 'job': 'train', 'checkpoint': 'earliest', 'proof': 'different'}
        self.fails(ValueError, 'checkpoint discard', body)
        self.fails(ValueError, 'checkpoint discard', {**body, 'checkpoint': 'current', 'proof': newer['proof']})
        self.ok('checkpoint discard', {**body, 'proof': old['proof']}, {'removed': 'earliest', 'retained': 1})
        self.fails(KeyError, 'checkpoint resume', {'cycle': 'night', 'job': 'train', 'from_checkpoint': 'earliest'})

    def test_recovery_report_lists_exact_scope_of_progress(self):
        self.mark('early', 1)
        self.ack(DONE_LEFT)
        self.ok('checkpoint pending', {'cycle': 'night', 'job': 'train', 'checkpoint': 'early'},
                {'still_pending': ['right'], 'completed_since': ['left'], 'reserved': 8})
        self.ok('checkpoint links', {'cycle': 'night', 'job': 'train'},
                {'window': 'pool', 'checkpoints': [{'id': 'early', 'valid': True, 'pending': 2}]})
