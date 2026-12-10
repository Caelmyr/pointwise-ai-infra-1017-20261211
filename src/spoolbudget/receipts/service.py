from dataclasses import asdict

from ..corpus.contracts import key
from ..packing.service import get
from .contracts import Acknowledgment
from .history import chronology, current, histograms, insert, transitions


def acknowledge(state, body):
    name = key(body['plan'])
    plan = get(state, name)
    entries = state['receipts'].setdefault(name, {})
    recorded = 0
    for item in body['receipts']:
        event = Acknowledgment.read(item)
        chunk = plan['chunks'][event.chunk]
        if event.worker != chunk['worker']:
            raise ValueError('acknowledgment worker does not own chunk')
        if event.count > chunk['usable_tokens']:
            raise ValueError('event exceeds chunk valid token area')
        if event.status == 'ok' and event.count != chunk['usable_tokens']:
            raise ValueError('completed chunk must account for its entire valid token count')
        recorded += insert(entries, asdict(event))
    return {'plan': name, 'recorded': recorded, 'repeated': len(body['receipts']) - recorded}


def latest(state, plan):
    return current(state['receipts'].get(key(plan), {}))


def inspect(state, body):
    name = key(body['plan'])
    assigned = get(state, name)['chunks']
    entries = state['receipts'].get(name, {})
    heads = current(entries)
    return {'plan': name, **histograms(entries), 'outstanding': sorted(assigned.keys() - heads.keys()),
            'incomplete': sorted(chunk for chunk, value in heads.items() if value['status'] != 'ok')}


def trace(state, body):
    name = key(body['plan'])
    chunk = key(body['chunk'])
    if chunk not in get(state, name)['chunks']:
        raise KeyError('chunk absent from plan')
    history = chronology(state['receipts'].get(name, {}).get(chunk, {}))
    return {'plan': name, 'chunk': chunk, 'history': history, 'transitions': transitions(history)}


def reconcile_worker(state, body):
    name = key(body['plan'])
    worker = key(body['worker'])
    chunks = get(state, name)['chunks']
    heads = latest(state, name)
    emitted = []
    for chunk, row in sorted(chunks.items()):
        if row['worker'] == worker:
            receipt = heads.get(chunk)
            emitted.append({'chunk': chunk, 'worker': worker, 'expected': row['usable_tokens'],
                            'attempt': receipt['attempt'] if receipt else None,
                            'status': receipt['status'] if receipt else 'waiting'})
    return {'plan': name, 'worker': worker, 'items': emitted}


def revisions_after(state, body):
    from ..corpus.contracts import integer

    name = key(body['plan'])
    worker = key(body['worker']) if 'worker' in body else None
    get(state, name)
    floor = integer(body.get('after', 0))
    cap = integer(body.get('limit', 40), bottom=1, top=1000)
    found = []
    for attempts in state['receipts'].get(name, {}).values():
        for row in attempts.values():
            if row['attempt'] > floor and (worker is None or row['worker'] == worker):
                found.append(row)
    found.sort(key=lambda item: (item['attempt'], item['chunk']))
    return {'plan': name, 'items': found[:cap], 'remaining': max(0, len(found) - cap)}


def requeue(state, body):
    name = key(body['plan'])
    entries = state['receipts'].get(name, {})
    plan = get(state, name)
    worker = key(body['worker']) if 'worker' in body else None
    next_steps = []
    for chunk, row in sorted(plan['chunks'].items()):
        if worker is not None and row['worker'] != worker:
            continue
        attempts = entries.get(chunk, {})
        head = attempts[str(max(map(int, attempts)))] if attempts else None
        if head is not None and head['status'] == 'ok':
            continue
        next_steps.append({'chunk': chunk, 'worker': row['worker'], 'tokens': row['usable_tokens'],
                           'next_attempt': 1 if head is None else head['attempt'] + 1})
    return {'plan': name, 'items': next_steps, 'reservation_needed': sum(row['tokens'] for row in next_steps)}


def worker_failures(state, body):
    from collections import Counter

    plan = key(body['plan'])
    get(state, plan)
    totals = Counter()
    for stream in state['receipts'].get(plan, {}).values():
        for row in stream.values():
            if row['status'] != 'ok':
                totals[row['worker']] += 1
    return {'plan': plan, 'failed_attempts': dict(sorted(totals.items()))}


def lagging(state, body):
    from ..corpus.contracts import integer

    plan = key(body['plan'])
    get(state, plan)
    limit = integer(body.get('minimum_attempt', 2), bottom=1)
    rows = []
    for chunk, head in sorted(latest(state, plan).items()):
        if head['attempt'] >= limit and head['status'] != 'ok':
            rows.append({'chunk': chunk, 'worker': head['worker'], 'attempt': head['attempt']})
    return {'plan': plan, 'flagged': rows}
