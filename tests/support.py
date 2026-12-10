from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from spoolbudget.desk import invoke, new_state, operate, session

WINDOW = {'window': 'pool', 'documents': [
    {'doc': 'note', 'revision': 'v3', 'length': 10, 'valid': [[0, 3], [4, 9]]}
]}
LEFT = {'chunk': 'left', 'doc': 'note', 'revision': 'v3', 'first': 0, 'end': 5, 'worker': 'alpha'}
RIGHT = {'chunk': 'right', 'doc': 'note', 'revision': 'v3', 'first': 5, 'end': 10, 'worker': 'beta'}
DONE_LEFT = {'chunk': 'left', 'worker': 'alpha', 'attempt': 1, 'status': 'ok', 'count': 4}
DONE_RIGHT = {'chunk': 'right', 'worker': 'beta', 'attempt': 1, 'status': 'ok', 'count': 4}
INTERRUPTED = {**DONE_RIGHT, 'status': 'interrupted', 'count': 1}


class DeskCase(TestCase):
    persistent = False

    def setUp(self):
        if self.persistent:
            tmp = self.enterContext(TemporaryDirectory())
            self.path = Path(tmp) / 'session.json'
            with session(self.path, write=True) as state:
                self.populate(state)
        else:
            self.state = new_state()
            self.populate(self.state)

    @staticmethod
    def populate(state):
        invoke(state, 'source', 'freeze', WINDOW)
        invoke(state, 'pack', 'store', {'window': 'pool', 'plan': 'run', 'chunks': [LEFT, RIGHT]})
        invoke(state, 'cycle', 'open', {'cycle': 'night', 'total': 8})
        invoke(state, 'cycle', 'hold', {'cycle': 'night', 'job': 'train', 'plan': 'run', 'tokens': 8})
        invoke(state, 'cycle', 'wait', {'cycle': 'night', 'job': 'decode', 'tokens': 6})

    def run_action(self, route, body):
        if self.persistent:
            return operate(self.path, *route.split(), body)
        snapshot = deepcopy(self.state)
        result = invoke(snapshot, *route.split(), body)
        self.state = snapshot
        return result

    def observe(self):
        return self.path.read_bytes() if self.persistent else deepcopy(self.state)

    def ok(self, route, body, expected):
        actual = self.run_action(route, body)
        self.assertIsInstance(actual, dict)
        for field, value in expected.items():
            with self.subTest(route=route, field=field):
                self.assertIn(field, actual)
                self.assertEqual(actual[field], value)
        return actual

    def fails(self, exception, route, body):
        original = self.observe()
        with self.assertRaises(exception):
            self.run_action(route, body)
        self.assertEqual(self.observe(), original)

    def ack(self, *items):
        return self.run_action('receipt ack', {'plan': 'run', 'receipts': list(items)})

    def complete(self):
        counts = self.ack(DONE_LEFT, DONE_RIGHT)
        self.assertEqual(counts, {'plan': 'run', 'recorded': 2, 'repeated': 0})
        result = self.run_action('metrics report', {'plan': 'run'})
        self.assertEqual(result['reported_done'], 8)
        self.assertEqual(result['incomplete_tokens'], 0)
        return result

    def issue(self):
        self.complete()
        grant = self.run_action('grant release', {'cycle': 'night', 'job': 'train', 'grant': 'grant1'})
        self.assertEqual(grant['status'], 'released')
        self.assertEqual(grant['tokens'], 8)
        return grant

    def mark(self, name, tick):
        return self.run_action('checkpoint capture', {'cycle': 'night', 'job': 'train', 'checkpoint': name, 'tick': tick})
