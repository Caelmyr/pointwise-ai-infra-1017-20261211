from ..packing.service import get
from ..receipts.service import latest
from .contracts import Frame, Snapshot
from .metrics import batch_totals, by_document, rate


def report(state, body):
    query = Frame.read(body)
    plan = get(state, query.plan)
    receipts = latest(state, query.plan)
    window = state['windows'][plan['window']]
    chunks = plan['chunks']
    if query.worker is not None:
        chunks = {key: row for key, row in chunks.items() if row['worker'] == query.worker}
    complete, partial, scheduled, pending, seen = batch_totals(chunks, receipts)
    totals = Snapshot(query.plan, plan['window'], window['tokens'], scheduled, complete, partial, pending)
    return {**totals.export(), 'window_digest': window['digest'], 'worker': query.worker,
            'document_progress': by_document(chunks, seen)}


def compare(state, body):
    left = report(state, {'plan': body['left']})
    right = report(state, {'plan': body['right']})
    if left['window_digest'] != right['window_digest']:
        raise ValueError('packing change report requires one frozen window')
    left_counts, right_counts = left['document_progress'], right['document_progress']
    by_doc = []
    for doc in sorted(left_counts.keys() | right_counts.keys()):
        before, after = left_counts.get(doc, {}), right_counts.get(doc, {})
        change = after.get('finished', 0) - before.get('finished', 0)
        by_doc.append({'doc': doc, 'done_delta': change, 'relative_to_window': rate(change, left['expected'])})
    return {'left': left['plan'], 'right': right['plan'], 'expected': left['expected'], 'document_deltas': by_doc}


def monitor(state, body):
    plan = get(state, body['plan'])
    selected = body.get('worker')
    base = report(state, {'plan': body['plan']})
    workers = sorted({entry['worker'] for entry in plan['chunks'].values()})
    if selected is not None:
        workers = [worker for worker in workers if worker == selected]
    out = []
    for worker in workers:
        row = report(state, {'plan': body['plan'], 'worker': worker})
        out.append({'worker': worker, 'scheduled': row['scheduled'], 'reported_done': row['reported_done'],
                    'share_of_done': rate(row['reported_done'], base['reported_done'])})
    return {'plan': body['plan'], 'workers': out}


def estimate(state, body):
    from ..corpus.contracts import integer

    hours = integer(body.get('seconds'), bottom=1)
    query = Frame.read(body)
    plan = get(state, query.plan)
    receipts = latest(state, query.plan)
    by_worker = {}
    for name, row in plan['chunks'].items():
        if query.worker is not None and query.worker != row['worker']:
            continue
        group = by_worker.setdefault(row['worker'], {'complete': 0, 'remaining': 0, 'interrupted': 0})
        receipt = receipts.get(name)
        if receipt and receipt['status'] == 'ok':
            group['complete'] += receipt['count']
        else:
            group['remaining'] += row['usable_tokens']
            group['interrupted'] += receipt['count'] if receipt else 0
    estimates = []
    for worker, row in sorted(by_worker.items()):
        eta = rate(hours * row['remaining'], row['complete'])
        estimates.append({'worker': worker, **row, 'estimate_seconds': eta})
    return {'plan': query.plan, 'measurement_seconds': hours, 'estimates': estimates}


def below_target(state, body):
    from fractions import Fraction

    limit = Fraction(body.get('target', '1/2'))
    if not 0 <= limit <= 1:
        raise ValueError('target must be between zero and one')
    stats = report(state, body)
    rows = []
    for doc, entry in stats['document_progress'].items():
        observed = entry['scheduled']
        performance = Fraction(entry['finished'], observed) if observed else None
        if performance is None or performance < limit:
            rows.append({'doc': doc, 'rate': str(performance) if performance is not None else None,
                         'pending_chunks': entry['waiting']})
    return {'target': str(limit), 'plan': stats['plan'], 'documents': rows}


def expected_worker_load(state, body):
    frame = Frame.read(body)
    plan = get(state, frame.plan)
    totals = {}
    for item in plan['chunks'].values():
        worker = item['worker']
        if frame.worker is None or frame.worker == worker:
            totals[worker] = totals.get(worker, 0) + item['usable_tokens']
    return {'planned': sum(totals.values()), 'by_worker': dict(sorted(totals.items()))}
