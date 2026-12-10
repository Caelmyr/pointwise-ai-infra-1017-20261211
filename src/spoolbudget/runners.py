from random import Random
from statistics import quantiles
from time import perf_counter_ns
from tracemalloc import get_traced_memory, start, stop

from .desk import invoke, new_state


def data(size, *, tail=False):
    inputs = [{'doc': 'story', 'revision': 'r0', 'length': size + 2, 'valid': [[0, size]]}]
    cuts = [(i, min(i + 32, size)) for i in range(0, size, 32)]
    if tail and len(cuts) > 1:
        cuts = cuts[:-1]
    chunks = [{'chunk': f'part-{i}', 'doc': 'story', 'revision': 'r0', 'first': first, 'end': end}
              for i, (first, end) in enumerate(cuts)]
    receipts = [{'chunk': row['chunk'], 'attempt': 1, 'status': 'ok', 'count': row['end'] - row['first']}
                for row in chunks]
    return ({'window': 'cube', 'documents': inputs}, {'window': 'cube', 'plan': 'run', 'chunks': chunks}, receipts)


def setup(state, size):
    corpus, plan, receipts = data(size)
    invoke(state, 'source', 'freeze', corpus)
    invoke(state, 'pack', 'store', plan)
    return receipts


def demo(state):
    items = setup(state, 75)
    cycle = {'cycle': 'night'}
    invoke(state, 'cycle', 'open', {**cycle, 'total': 75})
    invoke(state, 'cycle', 'hold', {**cycle, 'job': 'train', 'plan': 'run', 'tokens': 75})
    invoke(state, 'cycle', 'wait', {**cycle, 'job': 'decode', 'tokens': 40})
    invoke(state, 'receipt', 'ack', {'plan': 'run', 'receipts': items})
    measurement = invoke(state, 'metrics', 'report', {'plan': 'run'})
    release = invoke(state, 'grant', 'release', {**cycle, 'job': 'train', 'grant': 'yielded'})
    claim = invoke(state, 'grant', 'claim', {**cycle, 'job': 'decode', 'grant': 'yielded', 'request': '1'})
    return {'measurement': measurement, 'release': release, 'first_claim': claim,
            'ledger': invoke(state, 'cycle', 'status', cycle)}


def bench(count, loops):
    state = new_state()
    results = setup(state, count * 32 - 1)
    invoke(state, 'receipt', 'ack', {'plan': 'run', 'receipts': results})
    latency = []
    start()
    try:
        for _ in range(loops):
            before = perf_counter_ns()
            invoke(state, 'metrics', 'report', {'plan': 'run'})
            latency.append(perf_counter_ns() - before)
        peak = get_traced_memory()[1]
    finally:
        stop()
    high = quantiles(latency, n=20, method='inclusive')[-1] if loops > 1 else latency[0]
    return {'chunks': count, 'loops': loops, 'p95_ms': high / 1e6, 'peak_bytes': peak,
            'chunks_per_s': count * loops * 1e9 / sum(latency)}


def fuzz(rounds, seed):
    rng = Random(seed)
    for _ in range(rounds):
        size = rng.randint(34, 325)
        state = new_state()
        receipts = setup(state, size)
        receipts.append({**receipts[-1], 'attempt': 2})
        rng.shuffle(receipts)
        for item in receipts:
            invoke(state, 'receipt', 'ack', {'plan': 'run', 'receipts': [item]})
        report = invoke(state, 'metrics', 'report', {'plan': 'run'})
        if (report['expected'], report['reported_done'], report['done_ratio']) != (size, size, '1'):
            raise AssertionError('tail chunk or late receipt distorted the report')
    return {'rounds': rounds, 'seed': seed, 'checked': 'tail apertures and receipt permutations'}
