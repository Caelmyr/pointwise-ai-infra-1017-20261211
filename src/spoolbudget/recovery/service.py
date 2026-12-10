from ..corpus.contracts import key
from ..packing.service import get as get_plan
from ..reserve.service import job, read, require_open
from ..settlement.service import window_coverage
from ..utilization.service import report
from .checkpoints import all_marks, estimates, freeze, get, write
from .contracts import Mark, Restart


def snapshot(state, body):
    mark = Mark.load(body)
    cycle = read(state, mark.cycle)
    require_open(cycle)
    original = job(cycle, mark.job)
    measured = report(state, {'plan': original['plan']})
    coverage = window_coverage(state, original['plan'])
    manifest = freeze(mark, measured['window_digest'], measured['pending_chunks'], original['held'],
                      coverage['proven'], coverage['remaining'])
    added = write(cycle, manifest)
    return {'created': added, **manifest}


def restart(state, body):
    request = Restart.load(body)
    cycle = read(state, request.cycle)
    require_open(cycle)
    original = job(cycle, request.job)
    record = get(cycle, request.job, request.from_mark)
    measured = report(state, {'plan': original['plan']})
    if record['window'] != measured['window_digest']:
        raise ValueError('source window no longer matches checkpoint')
    plan = get_plan(state, original['plan'])
    widths = estimates(plan['chunks'], record['pending'])
    required = sum(group['tokens'] for group in widths.values())
    allowed = required <= original['held']
    coverage = window_coverage(state, original['plan'])
    remaining = {doc: entry['remaining_spans'] for doc, entry in coverage['documents'].items()
                 if entry['remaining']}
    # Chunks still lacking an ok head define the checkpoint replay set; chunks
    # whose usable footprint intersects a remaining range name work that is still
    # executable even when every chunk already carries an (overlapping) ok head.
    replayable = set(record['pending'])
    for name, chunk in plan['chunks'].items():
        if _intersects(chunk['usable'], remaining.get(chunk['doc'], [])):
            replayable.add(name)
    return {'job': request.job, 'checkpoint': request.from_mark, 'authorized': allowed,
            'chunks': record['pending'] if allowed else [],
            'replayable_chunks': sorted(replayable),
            'tokens_needed': required,
            'tokens_reserved': original['held'], 'workers': widths,
            'proven_positions': coverage['proven'], 'remaining_positions': coverage['remaining'],
            'remaining_ranges': remaining}


def _intersects(spans, others):
    return any(lo < hi_end and hi > lo_end for lo, hi in spans for lo_end, hi_end in others)


def list_snapshots(state, body):
    cycle = read(state, body['cycle'])
    name = key(body['job'])
    job(cycle, name)
    return {'job': name, 'checkpoints': [record.copy() for record in all_marks(cycle, name)]}


def delta(state, body):
    cycle = read(state, body['cycle'])
    name = key(body['job'])
    before = get(cycle, name, key(body['before']))
    after = get(cycle, name, key(body['after']))
    if before['tick'] >= after['tick']:
        raise ValueError('expected earlier checkpoint first')
    older, newer = set(before['pending']), set(after['pending'])
    return {'job': name, 'elapsed_ticks': after['tick'] - before['tick'], 'now_waiting': sorted(newer - older),
            'progressed': sorted(older - newer), 'held_change': after['reserved_at_checkpoint'] - before['reserved_at_checkpoint']}


def pending(state, body):
    cycle = read(state, body['cycle'])
    name = key(body['job'])
    mark_name = key(body['checkpoint'])
    entry = get(cycle, name, mark_name)
    reservation = job(cycle, name)
    actual = report(state, {'plan': reservation['plan']})
    old = set(entry['pending'])
    now = set(actual['pending_chunks'])
    return {'checkpoint': mark_name, 'job': name, 'still_pending': sorted(now & old),
            'new_pending': sorted(now - old), 'completed_since': sorted(old - now),
            'reserved': reservation['held']}


def estimate_all(state, body):
    cycle = read(state, body['cycle'])
    name = key(body['job'])
    reservation = job(cycle, name)
    plan = get_plan(state, reservation['plan'])
    chunks = plan['chunks']
    worker_widths = estimates(chunks, chunks.keys())
    coverage = window_coverage(state, reservation['plan'])
    # A full-window replay still rescans every scheduled chunk footprint, so the
    # per-worker scan width uses chunk sizes; distinct positions describe how
    # much source work remains after overlapping footprints are merged.
    total = sum(worker['tokens'] for worker in worker_widths.values())
    return {'job': name, 'complete_replay': total <= reservation['held'],
            'tokens_needed': total, 'held': reservation['held'], 'by_worker': worker_widths,
            'remaining_positions': coverage['remaining'], 'proven_positions': coverage['proven'],
            'remaining_ranges': {doc: entry['remaining_spans']
                                 for doc, entry in coverage['documents'].items() if entry['remaining']}}


def discard(state, body):
    cycle = read(state, body['cycle'])
    name = key(body['job'])
    mark = key(body['checkpoint'])
    require_open(cycle)
    current = get(cycle, name, mark)
    if current['proof'] != body.get('proof'):
        raise ValueError('checkpoint changed before cleanup')
    timeline = all_marks(cycle, name)
    if len(timeline) <= 1:
        raise ValueError('job must retain at least one checkpoint')
    if timeline[-1]['checkpoint'] == mark:
        raise ValueError('cannot remove latest checkpoint')
    del cycle['checkpoints'][name][mark]
    return {'job': name, 'removed': mark, 'retained': len(timeline) - 1}


def link_status(state, body):
    cycle = read(state, body['cycle'])
    target = key(body['job'])
    row = job(cycle, target)
    planned = get_plan(state, row['plan'])
    source = state['windows'][planned['window']]
    entries = all_marks(cycle, target)
    status = [{'id': entry['checkpoint'], 'valid': entry['window'] == source['digest'],
               'pending': len(entry['pending'])} for entry in entries]
    return {'job': target, 'window': planned['window'], 'checkpoints': status}
