from contextlib import contextmanager
from fcntl import LOCK_EX, flock
from json import dump, load
from os import fsync, replace
from pathlib import Path
from tempfile import NamedTemporaryFile

from .corpus import service as corpus
from .packing import service as packing
from .receipts import service as receipts
from .recovery import service as recovery
from .reserve import service as reserve
from .settlement import service as settlement
from .utilization import service as utilization

GROUPS = {
    'source': {'freeze': corpus.freeze, 'inspect': corpus.inspect, 'compare': corpus.compare,
               'runs': corpus.runs, 'blocks': corpus.cover_export, 'density': corpus.density,
               'bytes': corpus.pending_bytes},
    'pack': {'store': packing.store, 'describe': packing.describe, 'assign': packing.assignment,
             'split': packing.split, 'compare': packing.compare, 'locality': packing.locality, 'preview': packing.preview},
    'receipt': {'ack': receipts.acknowledge, 'inspect': receipts.inspect, 'trace': receipts.trace,
                'worker': receipts.reconcile_worker, 'revisions': receipts.revisions_after, 'queue': receipts.requeue,
                'failures': receipts.worker_failures, 'lagging': receipts.lagging},
    'metrics': {'report': utilization.report, 'compare': utilization.compare, 'workers': utilization.monitor,
                'eta': utilization.estimate, 'below': utilization.below_target, 'load': utilization.expected_worker_load},
    'cycle': {'open': reserve.open_cycle, 'hold': reserve.hold, 'wait': reserve.wait, 'status': reserve.status,
              'close': reserve.close, 'demand': reserve.demand_snapshot, 'change': reserve.change_demand,
              'owners': reserve.owners, 'cancel': reserve.abandon_wait, 'forecast': reserve.forecasts},
    'grant': {'release': settlement.release, 'claim': settlement.claim, 'status': settlement.grant_status,
              'trail': settlement.trail, 'next': settlement.take_candidates, 'audit': settlement.audit_grants,
              'audit-owner': settlement.audit_owner, 'find': settlement.find_claim, 'accounting': settlement.accounting},
    'checkpoint': {'capture': recovery.snapshot, 'resume': recovery.restart, 'list': recovery.list_snapshots,
                   'diff': recovery.delta, 'pending': recovery.pending, 'full': recovery.estimate_all,
                   'discard': recovery.discard, 'links': recovery.link_status},
}

MUTATIONS = {
    ('source', 'freeze'), ('pack', 'store'), ('receipt', 'ack'), ('cycle', 'open'), ('cycle', 'hold'),
    ('cycle', 'wait'), ('cycle', 'close'), ('cycle', 'change'), ('cycle', 'cancel'), ('grant', 'release'),
    ('grant', 'claim'), ('checkpoint', 'capture'), ('checkpoint', 'discard'),
}


def new_state():
    return {'schema': 1, 'windows': {}, 'plans': {}, 'receipts': {}, 'cycles': {}}


def invoke(state, group, action, body):
    if not isinstance(body, dict):
        raise ValueError('payload must be one JSON object')
    return GROUPS[group][action](state, body)


def load_state(journal):
    with journal.open(encoding='utf-8') as file:
        state = load(file)
    if state.get('schema') != 1:
        raise ValueError('unsupported state schema')
    return state


def atomic_write(journal, state):
    stage = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=journal.parent, delete=False) as stream:
            stage = Path(stream.name)
            dump(state, stream, ensure_ascii=False, separators=(',', ':'), sort_keys=True, allow_nan=False)
            stream.flush()
            fsync(stream.fileno())
        replace(stage, journal)
    finally:
        if stage is not None:
            stage.unlink(missing_ok=True)


@contextmanager
def session(path, *, write=False):
    if path == ':memory:':
        yield new_state()
        return
    journal = Path(path).resolve()
    with journal.with_name(journal.name + '.lock').open('a') as lock:
        flock(lock.fileno(), LOCK_EX)
        state = load_state(journal) if journal.is_file() else new_state()
        yield state
        if write:
            atomic_write(journal, state)


def operate(path, group, action, body):
    with session(path, write=(group, action) in MUTATIONS) as state:
        return invoke(state, group, action, body)
