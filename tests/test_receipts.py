from support import DONE_LEFT, DONE_RIGHT, INTERRUPTED, DeskCase


class TestReceipts(DeskCase):
    def test_chunk_replay_is_idempotent(self):
        self.assertEqual(self.ack(DONE_LEFT), {'plan': 'run', 'recorded': 1, 'repeated': 0})
        self.assertEqual(self.ack(DONE_LEFT), {'plan': 'run', 'recorded': 0, 'repeated': 1})
        event = self.run_action('receipt trace', {'plan': 'run', 'chunk': 'left'})
        self.assertEqual(event['history'], [DONE_LEFT])

    def test_late_lower_revision_does_not_displace(self):
        self.ack({**DONE_RIGHT, 'attempt': 3}, INTERRUPTED)
        worker = self.run_action('receipt worker', {'plan': 'run', 'worker': 'beta'})
        self.assertEqual(worker['items'], [{'chunk': 'right', 'worker': 'beta', 'expected': 4, 'attempt': 3, 'status': 'ok'}])
        self.ok('receipt inspect', {'plan': 'run'}, {'outstanding': ['left'], 'incomplete': [], 'status': {'ok': 1}})

    def test_receipt_conflict_does_not_commit_nearby_chunk(self):
        self.ack(DONE_LEFT)
        body = {'plan': 'run', 'receipts': [DONE_RIGHT, {**DONE_LEFT, 'count': 2, 'status': 'interrupted'}]}
        self.fails(ValueError, 'receipt ack', body)
        self.ok('receipt inspect', {'plan': 'run'}, {'outstanding': ['right']})

    def test_receipt_cannot_claim_another_workers_chunk(self):
        self.fails(ValueError, 'receipt ack', {'plan': 'run', 'receipts': [{**DONE_LEFT, 'worker': 'beta'}]})
        self.ok('receipt inspect', {'plan': 'run'}, {'outstanding': ['left', 'right']})

    def test_checkpointer_can_see_pending_attempt_numbers(self):
        self.ack(DONE_LEFT, INTERRUPTED)
        jobs = self.run_action('receipt queue', {'plan': 'run'})
        self.assertEqual(jobs['items'], [{'chunk': 'right', 'worker': 'beta', 'tokens': 4, 'next_attempt': 2}])
        self.assertEqual(jobs['reservation_needed'], 4)
        self.ok('receipt failures', {'plan': 'run'}, {'failed_attempts': {'beta': 1}})

    def test_attempt_history_is_ordered_and_page_bounded(self):
        self.ack({**DONE_RIGHT, 'attempt': 3}, DONE_LEFT, INTERRUPTED)
        result = self.ok('receipt revisions', {'plan': 'run', 'after': 0, 'limit': 2}, {'remaining': 1})
        self.assertEqual(result['items'], [DONE_LEFT, INTERRUPTED])
        changed = self.run_action('receipt trace', {'plan': 'run', 'chunk': 'right'})['transitions']
        self.assertEqual(changed, [{'before': 1, 'after': 3, 'from': 'interrupted', 'to': 'ok', 'reported_delta': 3}])

    def test_more_than_valid_token_count_is_rejected(self):
        self.fails(ValueError, 'receipt ack', {'plan': 'run', 'receipts': [{**DONE_RIGHT, 'count': 5}]})
        self.fails(ValueError, 'receipt ack', {'plan': 'run', 'receipts': [{**DONE_RIGHT, 'count': 3}]})
