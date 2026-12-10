from support import DeskCase, LEFT, RIGHT


class TestPacking(DeskCase):
    def test_packing_replays_after_chunk_reordering(self):
        payload = {'window': 'pool', 'plan': 'run', 'chunks': [RIGHT, LEFT]}
        self.ok('pack store', payload, {'created': False, 'scheduled_chunks': 2, 'scheduled_tokens': 8})
        details = self.run_action('pack describe', {'plan': 'run'})
        self.assertEqual(details['documents']['note']['peak_cover'], 1)
        self.assertEqual(sum(row['scheduled_tokens'] for row in details['workers'].values()), 8)

    def test_plan_seal_rejects_worker_change(self):
        new = {**LEFT, 'worker': 'beta'}
        self.fails(ValueError, 'pack store', {'window': 'pool', 'plan': 'run', 'chunks': [new, RIGHT]})
        assignment = self.run_action('pack assign', {'plan': 'run', 'worker': 'alpha'})
        self.assertEqual([row['chunk'] for row in assignment['chunks']], ['left'])

    def test_overlapping_footprint_is_visible(self):
        right = {**RIGHT, 'first': 2, 'end': 7}
        self.run_action('pack store', {'window': 'pool', 'plan': 'overlap', 'chunks': [LEFT, right]})
        value = self.run_action('pack describe', {'plan': 'overlap'})
        self.assertEqual(value['documents']['note'], {'peak_cover': 2, 'unique_span_tokens': 7,
                                                      'overlap_span_tokens': 3, 'scheduled_span_tokens': 10})
        delta = self.run_action('pack compare', {'left': 'run', 'right': 'overlap'})
        self.assertEqual(delta['changed'][0]['chunk'], 'right')
        self.assertEqual(delta['unchanged'], 1)

    def test_suggestion_respects_mask_at_split(self):
        piece = self.run_action('pack split', {'plan': 'run', 'chunk': 'left', 'at': 3})
        self.assertEqual([row['usable_tokens'] for row in piece['suggested']], [3, 1])
        self.assertEqual(piece['suggested'][1]['usable'], [[4, 5]])
        self.fails(ValueError, 'pack split', {'plan': 'run', 'chunk': 'left', 'at': 5})

    def test_wrong_window_revision_cannot_be_packed(self):
        invalid = {'plan': 'ghost', 'window': 'pool', 'chunks': [{**LEFT, 'revision': 'v2'}]}
        self.fails(ValueError, 'pack store', invalid)
        self.fails(KeyError, 'pack describe', {'plan': 'ghost'})

    def test_preview_caps_output_and_uses_valid_count(self):
        data = {'window': 'pool', 'limit': 1, 'chunks': [LEFT, RIGHT]}
        value = self.ok('pack preview', data, {'clipped': True, 'total_candidates': 2})
        self.assertEqual(value['items'], [{'chunk': 'left', 'scheduled_tokens': 4, 'valid_ranges': [[0, 3], [4, 5]]}])
        self.ok('pack locality', {'plan': 'run'}, {'shared': [{'doc': 'note', 'workers': ['alpha', 'beta']}]})

    def test_chunk_identity_is_unique(self):
        new = {**RIGHT, 'chunk': 'left'}
        self.fails(ValueError, 'pack store', {'window': 'pool', 'plan': 'ghost', 'chunks': [LEFT, new]})
