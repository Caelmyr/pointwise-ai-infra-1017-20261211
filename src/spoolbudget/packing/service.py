from ..corpus.contracts import key
from ..corpus.service import locate, usable
from .contracts import Plan
from .stats import by_worker, pack_diagnostics


def store(state, data):
    plan = Plan.load(data)
    if plan.window not in state['windows']:
        raise KeyError('no such source window')
    chunks = {}
    for chunk in plan.chunks:
        document = locate(state, plan.window, chunk.doc, chunk.revision)
        ranges = usable(document, chunk.first, chunk.end)
        chunks[chunk.chunk] = {**chunk.record(), 'usable': ranges,
                               'usable_tokens': sum(stop - begin for begin, stop in ranges)}
    next_plan = {'window': plan.window, 'chunks': chunks}
    current = state['plans'].get(plan.name)
    if current is not None and current != next_plan:
        raise ValueError('packing plan already sealed')
    state['plans'][plan.name] = next_plan
    return {'plan': plan.name, 'created': current is None, 'scheduled_chunks': len(chunks),
            'scheduled_tokens': sum(value['usable_tokens'] for value in chunks.values())}


def get(state, name):
    return state['plans'][key(name)]


def describe(state, data):
    plan = get(state, data['plan'])
    chunks = plan['chunks'].values()
    return {'name': data['plan'], 'window': plan['window'], 'workers': by_worker(chunks),
            'documents': pack_diagnostics(chunks)}


def assignment(state, body):
    plan = get(state, body['plan'])
    worker = key(body['worker'])
    return {'plan': body['plan'], 'worker': worker, 'window': plan['window'],
            'chunks': [row for _, row in sorted(plan['chunks'].items()) if row['worker'] == worker]}


def split(state, body):
    plan = get(state, body['plan'])
    original = plan['chunks'][key(body['chunk'])]
    at = body['at']
    if type(at) is not int or not original['first'] < at < original['end']:
        raise ValueError('split must fall within original span')
    source = locate(state, plan['window'], original['doc'], original['revision'])
    halves = []
    for suffix, first, stop in [('lo', original['first'], at), ('hi', at, original['end'])]:
        spans = usable(source, first, stop)
        halves.append({**original, 'chunk': original['chunk'] + '-' + suffix, 'first': first, 'end': stop,
                       'usable': spans, 'usable_tokens': sum(hi - lo for lo, hi in spans)})
    return {'window': plan['window'], 'suggested': halves, 'original': original['chunk']}


def compare(state, body):
    old = get(state, body['left'])
    new = get(state, body['right'])
    if old['window'] != new['window']:
        raise ValueError('comparison requires a common source window')
    previous, latest = old['chunks'], new['chunks']
    modified = []
    unchanged = 0
    for chunk in sorted(previous.keys() & latest.keys()):
        fields = [field for field, value in previous[chunk].items() if latest[chunk][field] != value]
        if fields:
            modified.append({'chunk': chunk, 'fields': sorted(fields)})
        else:
            unchanged += 1
    return {'window': old['window'], 'removed': sorted(previous.keys() - latest.keys()),
            'added': sorted(latest.keys() - previous.keys()), 'changed': modified, 'unchanged': unchanged}


def locality(state, body):
    from collections import defaultdict

    plan = get(state, body['plan'])
    groups = defaultdict(set)
    for row in plan['chunks'].values():
        groups[row['doc']].add(row['worker'])
    return {'plan': body['plan'], 'shared': [{'doc': doc, 'workers': sorted(workers)}
                                            for doc, workers in sorted(groups.items()) if len(workers) > 1]}


def preview(state, body):
    from ..corpus.contracts import integer
    from .contracts import Slice

    window = key(body['window'])
    limit = integer(body.get('limit', 100), bottom=1, top=10_000)
    candidates = list(map(Slice.load, body['chunks']))
    result = []
    for chunk in candidates[:limit]:
        doc = locate(state, window, chunk.doc, chunk.revision)
        spans = usable(doc, chunk.first, chunk.end)
        result.append({'chunk': chunk.chunk, 'scheduled_tokens': sum(last - start for start, last in spans),
                       'valid_ranges': spans})
    return {'window': window, 'total_candidates': len(candidates), 'clipped': len(candidates) > limit, 'items': result}
