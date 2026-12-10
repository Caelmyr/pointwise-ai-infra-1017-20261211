from support import DONE_LEFT, DONE_RIGHT, INTERRUPTED, DeskCase, LEFT, RIGHT, WINDOW


class TestUtilization(DeskCase):
    def test_unstarted_population_uses_frozen_valid_count(self):
        view = self.ok('metrics report', {'plan': 'run'}, {'reported_done': 0, 'expected': 8, 'done_ratio': '0', 'state': 'waiting'})
        self.assertEqual(view['pending_chunks'], ['left', 'right'])
        self.assertEqual(view['scheduled'], 8)
        self.assertEqual(view['document_progress']['note']['waiting'], 2)

    def test_report_keeps_partial_receipt_out_of_completed_total(self):
        self.ack(DONE_LEFT, INTERRUPTED)
        view = self.ok('metrics report', {'plan': 'run'}, {'reported_done': 4, 'incomplete_tokens': 1, 'done_ratio': '1/2'})
        self.assertEqual(view['pending_chunks'], ['right'])
        note = view['document_progress']['note']
        self.assertEqual({key: note[key] for key in ('scheduled', 'finished', 'partial', 'waiting')},
                         {'scheduled': 8, 'finished': 4, 'partial': 1, 'waiting': 0})
        self.assertEqual(note['proven_spans'], [[0, 3], [4, 5]])
        self.assertEqual(note['remaining_spans'], [[5, 9]])

    def test_empty_valid_frame_has_no_ratio(self):
        other = {'window': 'empty', 'documents': [{**WINDOW['documents'][0], 'valid': []}]}
        self.run_action('source freeze', other)
        self.run_action('pack store', {'plan': 'none', 'window': 'empty', 'chunks': [LEFT]})
        detail = self.ok('metrics report', {'plan': 'none'}, {'state': 'empty', 'done_ratio': None, 'expected': 0})
        self.assertEqual(detail['document_progress']['note']['scheduled'], 0)
        self.ok('metrics below', {'plan': 'none'}, {'documents': [{'doc': 'note', 'rate': None, 'pending_chunks': 1}]})

    def test_worker_load_keeps_distinct_denominator(self):
        self.ack(DONE_LEFT)
        workers = self.run_action('metrics workers', {'plan': 'run'})['workers']
        self.assertEqual(workers, [{'worker': 'alpha', 'scheduled': 4, 'reported_done': 4, 'share_of_done': '1'},
                                   {'worker': 'beta', 'scheduled': 4, 'reported_done': 0, 'share_of_done': '0'}])
        self.ok('metrics load', {'plan': 'run', 'worker': 'beta'}, {'planned': 4, 'by_worker': {'beta': 4}})

    def test_head_downgrade_reopens_pending_chunk(self):
        reference = self.complete()
        self.ack({**INTERRUPTED, 'attempt': 2})
        now = self.ok('metrics report', {'plan': 'run'}, {'state': 'waiting', 'reported_done': 4})
        self.assertEqual(reference['window_digest'], now['window_digest'])
        self.assertEqual(now['pending_chunks'], ['right'])

    def test_comparison_requires_matching_frozen_window(self):
        self.run_action('source freeze', {**WINDOW, 'window': 'other'})
        self.run_action('pack store', {'plan': 'other-run', 'window': 'other', 'chunks': [LEFT, RIGHT]})
        same = self.run_action('metrics compare', {'left': 'run', 'right': 'other-run'})
        self.assertEqual(same['document_deltas'], [{'doc': 'note', 'done_delta': 0, 'relative_to_window': '0'}])
        altered = {'window': 'third', 'documents': [{**WINDOW['documents'][0], 'valid': [[0, 2]]}]}
        self.run_action('source freeze', altered)
        self.run_action('pack store', {'plan': 'third-run', 'window': 'third', 'chunks': [LEFT]})
        self.fails(ValueError, 'metrics compare', {'left': 'run', 'right': 'third-run'})

    def test_eta_explicit_when_no_throughput_baseline(self):
        self.ack(DONE_LEFT, INTERRUPTED)
        rows = self.run_action('metrics eta', {'plan': 'run', 'seconds': 10})['estimates']
        self.assertEqual(rows[0]['estimate_seconds'], '0')
        self.assertIsNone(rows[1]['estimate_seconds'])
        self.assertEqual(rows[1]['interrupted'], 1)
