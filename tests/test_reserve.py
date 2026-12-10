from support import DeskCase, LEFT, RIGHT


class TestReserve(DeskCase):
    def test_cycle_identity_prevents_budget_inflation(self):
        self.ok('cycle open', {'cycle': 'night', 'total': 8}, {'total': 8, 'state': 'open'})
        self.fails(ValueError, 'cycle open', {'cycle': 'night', 'total': 9})
        self.ok('cycle status', {'cycle': 'night'}, {'held': 8, 'unreserved': 0, 'withdrawn': 0})

    def test_hold_is_replayed_for_same_job(self):
        hold = {'cycle': 'night', 'job': 'train', 'plan': 'run', 'tokens': 8}
        self.ok('cycle hold', hold, {'job': 'train', 'held': 8, 'original': 8})
        self.fails(ValueError, 'cycle hold', {**hold, 'tokens': 7})
        self.ok('cycle owners', {'cycle': 'night', 'plan': 'run'}, {'owner': 'train', 'tokens_held': 8})

    def test_training_plan_cannot_be_reserved_under_second_owner(self):
        self.fails(ValueError, 'cycle hold', {'cycle': 'night', 'job': 'trainer2', 'plan': 'run', 'tokens': 1})
        self.run_action('pack store', {'plan': 'second', 'window': 'pool', 'chunks': [LEFT, RIGHT]})
        self.fails(ValueError, 'cycle hold', {'cycle': 'night', 'job': 'trainer2', 'plan': 'second', 'tokens': 1})
        result = self.run_action('cycle owners', {'cycle': 'night', 'plan': 'second'})
        self.assertIsNone(result['owner'])

    def test_queued_demand_can_be_changed_or_dropped(self):
        change = self.ok('cycle change', {'cycle': 'night', 'job': 'decode', 'tokens': 5}, {'before': 6, 'tokens': 5})
        self.assertEqual(change['job'], 'decode')
        self.ok('cycle demand', {'cycle': 'night'}, {'queued': [{'job': 'decode', 'tokens': 5}], 'queued_tokens': 5})
        self.ok('cycle cancel', {'cycle': 'night', 'job': 'decode'}, {'removed_demand': 5})
        self.ok('cycle demand', {'cycle': 'night'}, {'queued': [], 'queued_tokens': 0})

    def test_cycle_cannot_close_against_training_reserve(self):
        self.fails(ValueError, 'cycle close', {'cycle': 'night'})
        self.issue()
        self.ok('cycle close', {'cycle': 'night'}, {'closed': True})
        self.fails(ValueError, 'cycle wait', {'cycle': 'night', 'job': 'late', 'tokens': 1})

    def test_started_demand_cannot_be_changed(self):
        self.issue()
        self.run_action('grant claim', {'cycle': 'night', 'job': 'decode', 'grant': 'grant1', 'request': 'ask'})
        self.fails(ValueError, 'cycle change', {'cycle': 'night', 'job': 'decode', 'tokens': 1})
        self.fails(ValueError, 'cycle cancel', {'cycle': 'night', 'job': 'decode'})
        self.ok('cycle demand', {'cycle': 'night'}, {'started': [{'job': 'decode', 'tokens': 6}], 'queued_tokens': 0})
