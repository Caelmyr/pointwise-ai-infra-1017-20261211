from hashlib import sha256
from json import dumps


def freeze(mark, window, pending, budget, proven=0, remaining=0):
    record = {'job': mark.job, 'checkpoint': mark.checkpoint, 'tick': mark.tick, 'window': window,
              'pending': list(pending), 'reserved_at_checkpoint': budget,
              'proven_positions': proven, 'remaining_positions': remaining}
    proof = dumps(record, sort_keys=True, separators=(',', ':')).encode()
    return {**record, 'proof': sha256(proof).hexdigest()}


def write(cycle, new):
    checkpoints = cycle['checkpoints'].setdefault(new['job'], {})
    checkpoint_name = new['checkpoint']
    old = checkpoints.get(checkpoint_name)
    if old is not None:
        if old != new:
            raise ValueError('checkpoint identity is sealed')
        return False
    if checkpoints and max(entry['tick'] for entry in checkpoints.values()) >= new['tick']:
        raise ValueError('checkpoint clock must increase')
    checkpoints[checkpoint_name] = new
    return True


def get(cycle, job, checkpoint):
    return cycle['checkpoints'][job][checkpoint]


def all_marks(cycle, job):
    values = cycle['checkpoints'].get(job, {}).values()
    return sorted(values, key=lambda entry: entry['tick'])


def estimates(chunks, pending):
    grouped = {}
    for name in pending:
        item = chunks[name]
        totals = grouped.setdefault(item['worker'], {'queued': 0, 'tokens': 0})
        totals['queued'] += 1
        totals['tokens'] += item['usable_tokens']
    return grouped
