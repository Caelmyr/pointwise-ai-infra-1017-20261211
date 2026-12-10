from support import DeskCase, WINDOW


class TestCorpus(DeskCase):
    def test_freeze_uses_normalized_mask_for_fingerprint(self):
        before = self.run_action('source inspect', {'window': 'pool'})
        self.assertEqual(before['tokens'], 8)
        self.assertEqual(before['documents'][0]['valid'], [[0, 3], [4, 9]])
        repeated = {'window': 'pool', 'documents': [{**WINDOW['documents'][0], 'valid': [[7, 9], [0, 2], [1, 3], [4, 7]]}]}
        one = self.ok('source freeze', repeated, {'created': False, 'tokens': 8})
        self.assertEqual(before['digest'], one['digest'])

    def test_padded_spans_remain_visible(self):
        inspected = self.run_action('source inspect', {'window': 'pool'})
        self.assertEqual(inspected['documents'][0]['padding'], [[3, 4], [9, 10]])
        self.ok('source density', {'window': 'pool'}, {'positions': 10, 'valid': 8, 'fraction': '4/5', 'padding': 2})

    def test_export_only_cuts_valid_runs(self):
        result = self.ok('source blocks', {'window': 'pool', 'block': 2}, {'valid_positions': 8})
        self.assertEqual([(row['first'], row['end']) for row in result['runs']], [(0, 2), (2, 3), (4, 6), (6, 8), (8, 9)])
        self.assertEqual({row['revision'] for row in result['runs']}, {'v3'})

    def test_named_windows_are_immutable(self):
        changed = {'window': 'pool', 'documents': [{**WINDOW['documents'][0], 'revision': 'v4'}]}
        self.fails(ValueError, 'source freeze', changed)
        self.ok('source freeze', {**changed, 'window': 'next'}, {'created': True})
        self.ok('source compare', {'left': 'pool', 'right': 'next'}, {'changed': ['note'], 'unchanged': [], 'retired': []})

    def test_run_projection_trims_masks_at_window_edges(self):
        row = self.ok('source runs', {'window': 'pool', 'doc': 'note', 'revision': 'v3', 'first': 2, 'end': 6}, {'doc': 'note'})
        self.assertEqual(row['runs'], [
            {'first': 2, 'end': 3, 'kind': 'valid', 'length': 1},
            {'first': 3, 'end': 4, 'kind': 'padding', 'length': 1},
            {'first': 4, 'end': 6, 'kind': 'valid', 'length': 2},
        ])
        self.fails(ValueError, 'source runs', {'window': 'pool', 'doc': 'note', 'revision': 'v4'})

    def test_empty_active_mask_has_exact_density(self):
        self.run_action('source freeze', {'window': 'nil', 'documents': [{**WINDOW['documents'][0], 'valid': []}]})
        self.ok('source density', {'window': 'nil'}, {'positions': 10, 'valid': 0, 'fraction': '0', 'padding': 10})
        self.ok('source bytes', {'window': 'pool', 'bytes_per_token': 4}, {'bytes': 32})

    def test_invalid_range_cannot_add_ghost_window(self):
        payload = {'window': 'bad', 'documents': [{**WINDOW['documents'][0], 'valid': [[0, 11]]}]}
        self.fails(ValueError, 'source freeze', payload)
        self.fails(KeyError, 'source inspect', {'window': 'bad'})
