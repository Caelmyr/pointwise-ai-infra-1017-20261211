from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from json import loads
from os import environ
from pathlib import Path
from subprocess import CompletedProcess, run
from sys import executable
from unittest.mock import patch

from spoolbudget.__main__ import main
from spoolbudget.desk import operate
from support import DONE_LEFT, DONE_RIGHT, DeskCase


class TestEntry(DeskCase):
    persistent = True

    def shell(self, *after, input=None):
        source = Path(__file__).resolve().parents[1] / 'src'
        env = dict(environ, PYTHONPATH=str(source), PYTHONDONTWRITEBYTECODE='1')
        return run([executable, '-m', 'spoolbudget', '--state', str(self.path), *after],
                   input=input, capture_output=True, check=False, env=env, text=True)

    def invoke_cli(self, *after, input=''):
        args = ['--state', str(self.path), *after]
        stdout = StringIO()
        stderr = StringIO()
        with patch('sys.stdin', StringIO(input)), redirect_stdout(stdout), redirect_stderr(stderr):
            status = main(args)
        return CompletedProcess(args, status, stdout.getvalue(), stderr.getvalue())

    def test_cli_reads_existing_capacity_across_restart(self):
        update = self.invoke_cli('cycle', 'wait', input='{"cycle":"night","job":"shadow","tokens":1}')
        self.assertEqual(update.returncode, 0, update.stderr)
        state = self.shell('cycle', 'status', input='{"cycle":"night"}')
        self.assertEqual(state.returncode, 0, state.stderr)
        target = loads(state.stdout)
        self.assertEqual(target['holds']['train']['held'], 8)
        self.assertEqual(target['waiting']['decode'], 6)
        self.assertEqual(target['waiting']['shadow'], 1)
        self.assertEqual(target['issued_grants'], 0)

    def test_cli_reports_parse_error_with_no_ledger_change(self):
        before = self.path.read_bytes()
        error = self.invoke_cli('receipt', 'ack', input='broken')
        self.assertEqual(error.returncode, 2)
        self.assertFalse(error.stdout)
        self.assertIn('error', loads(error.stderr))
        self.assertEqual(self.path.read_bytes(), before)

    def test_concurrent_acknowledgments_commit_both_writers(self):
        def worker(item):
            return operate(self.path, 'receipt', 'ack', {'plan': 'run', 'receipts': [item]})
        with ThreadPoolExecutor(max_workers=2) as pool:
            observed = list(pool.map(worker, [DONE_LEFT, DONE_RIGHT]))
        self.assertEqual([row['recorded'] for row in observed], [1, 1])
        self.ok('metrics report', {'plan': 'run'}, {'reported_done': 8, 'expected': 8, 'state': 'ready'})

    def test_fuzz_replays_the_same_seed_without_storage_mutation(self):
        previous = self.path.read_bytes()
        responses = [self.invoke_cli('fuzz', '--rounds', '5', '--seed', '99') for _ in range(2)]
        for item in responses:
            self.assertEqual(item.returncode, 0, item.stderr)
            self.assertEqual(loads(item.stdout)['seed'], 99)
        self.assertEqual(responses[0].stdout, responses[1].stdout)
        self.assertEqual(self.path.read_bytes(), previous)

    def test_demo_and_bench_use_public_core_operations(self):
        trial = self.invoke_cli('demo')
        self.assertEqual(trial.returncode, 0, trial.stderr)
        data = loads(trial.stdout)
        self.assertEqual(data['measurement']['done_ratio'], '1')
        self.assertEqual(data['first_claim']['tokens'], 40)
        self.assertEqual(data['ledger']['open_grants'], 35)
        timed = self.invoke_cli('bench', '--chunks', '8', '--rounds', '2')
        self.assertEqual(timed.returncode, 0, timed.stderr)
        counters = loads(timed.stdout)
        self.assertEqual(counters['chunks'], 8)
        self.assertEqual(counters['loops'], 2)
        self.assertGreater(counters['chunks_per_s'], 0)
        self.assertGreater(counters['peak_bytes'], 0)

    def test_http_routes_and_reads_shared_inventory(self):
        from functools import partial
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.request import Request, urlopen

        from spoolbudget.web import DeskHandler

        class Quiet(DeskHandler):
            def log_message(self, *_):
                return

        factory = partial(Quiet, path=self.path)
        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), factory))
        worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01})
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_port}'
        with urlopen(base + '/healthz', timeout=2) as response:
            self.assertEqual(loads(response.read()), {'ready': True, 'state_schema': 1})
        with urlopen(base + '/routes', timeout=2) as response:
            inventory = loads(response.read())
            self.assertIn('report', inventory['metrics'])
            self.assertIn('claim', inventory['grant'])
        check = Request(base + '/metrics/report', b'{"plan":"run"}', headers={'Content-Type': 'application/json'})
        with urlopen(check, timeout=2) as response:
            report = loads(response.read())
        self.assertEqual(report['expected'], 8)
        self.assertEqual(report['pending_chunks'], ['left', 'right'])
