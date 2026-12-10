from copy import deepcopy
from unittest import TestCase

from spoolbudget.desk import invoke, new_state
from support import DONE_LEFT, DONE_RIGHT, INTERRUPTED, LEFT, RIGHT, WINDOW


class TestChain(TestCase):
    def setUp(self):
        self.runtime = new_state()
        self.ask('source', 'freeze', WINDOW)
        self.ask('pack', 'store', {'window': 'pool', 'plan': 'run', 'chunks': [LEFT, RIGHT]})
        self.ask('cycle', 'open', {'cycle': 'night', 'total': 8})
        self.ask('cycle', 'hold', {'cycle': 'night', 'job': 'train', 'plan': 'run', 'tokens': 8})
        self.ask('cycle', 'wait', {'cycle': 'night', 'job': 'decode', 'tokens': 6})

    def ask(self, group, action, payload):
        working = deepcopy(self.runtime)
        result = invoke(working, group, action, payload)
        self.runtime = working
        return result

    def test_checkpoint_changes_recovery_activity_along_normal_chain(self):
        cycle = {'cycle': 'night', 'job': 'train'}
        original = self.ask('checkpoint', 'capture', {**cycle, 'checkpoint': 'initial', 'tick': 3})
        self.ask('receipt', 'ack', {'plan': 'run', 'receipts': [DONE_LEFT, INTERRUPTED]})
        adjusted = self.ask('checkpoint', 'capture', {**cycle, 'checkpoint': 'partial', 'tick': 4})
        self.assertEqual(original['pending'], ['left', 'right'])
        self.assertEqual(adjusted['pending'], ['right'])
        waiting = self.ask('grant', 'release', {**cycle, 'grant': 'slot'})
        self.assertEqual(waiting['tokens'], 8)
        self.assertEqual(waiting['status'], 'held')
        self.ask('receipt', 'ack', {'plan': 'run', 'receipts': [{**DONE_RIGHT, 'attempt': 2}]})
        measured = self.ask('metrics', 'report', {'plan': 'run'})
        self.assertEqual(measured['state'], 'ready')
        self.assertFalse(measured['pending_chunks'])
        done = self.ask('grant', 'release', {**cycle, 'grant': 'slot'})
        self.assertEqual(done['status'], 'released')
        self.assertEqual(done['window_digest'], original['window'])
        restart = self.ask('checkpoint', 'resume', {**cycle, 'from_checkpoint': 'partial'})
        self.assertFalse(restart['authorized'])
        self.assertEqual(restart['tokens_needed'], 4)
        debited = self.ask('grant', 'claim', {**cycle, 'job': 'decode', 'grant': 'slot', 'request': 'job-1'})
        self.assertEqual(debited['tokens'], 6)
        self.assertEqual(debited['grant_seal'], done['seal'])

    def test_two_windows_keep_attempts_readiness_and_budgets_separate(self):
        other = {'window': 'beta', 'documents': [{**WINDOW['documents'][0], 'valid': [[0, 5]]}]}
        self.ask('source', 'freeze', other)
        left = {**LEFT, 'end': 5}
        self.ask('pack', 'store', {'window': 'beta', 'plan': 'second', 'chunks': [left]})
        self.ask('cycle', 'open', {'cycle': 'morning', 'total': 5})
        self.ask('cycle', 'hold', {'cycle': 'morning', 'job': 'train', 'plan': 'second', 'tokens': 5})
        self.ask('receipt', 'ack', {'plan': 'second', 'receipts': [{**DONE_LEFT, 'count': 5}]})
        reports = [self.ask('metrics', 'report', {'plan': plan}) for plan in ('run', 'second')]
        self.assertEqual(reports[0]['reported_done'], 0)
        self.assertEqual(reports[0]['pending_chunks'], ['left', 'right'])
        self.assertEqual(reports[1]['reported_done'], 5)
        self.assertNotEqual(reports[0]['window_digest'], reports[1]['window_digest'])
        released = self.ask('grant', 'release', {'cycle': 'morning', 'job': 'train', 'grant': 'slot'})
        self.assertEqual(released['tokens'], 5)
        self.assertEqual(released['plan'], 'second')
        hold = self.ask('cycle', 'status', {'cycle': 'night'})
        self.assertEqual(hold['held'], 8)
        self.assertEqual(hold['withdrawn'], 0)
        self.assertEqual(hold['open_grants'], 0)
