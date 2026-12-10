from collections import defaultdict
from fractions import Fraction


def batch_totals(chunks, receipts):
    seen = {}
    pending = []
    complete = partial = target = 0
    for chunk, entry in sorted(chunks.items()):
        target += entry['usable_tokens']
        event = receipts.get(chunk)
        if event is None:
            pending.append(chunk)
            continue
        status = event['status']
        seen[chunk] = (status, event['count'])
        if status == 'ok':
            complete += event['count']
        else:
            pending.append(chunk)
            partial += event['count']
    return complete, partial, target, tuple(pending), seen


def by_document(chunks, seen):
    rows = defaultdict(lambda: {'scheduled': 0, 'finished': 0, 'partial': 0, 'waiting': 0})
    for key, value in chunks.items():
        group = rows[value['doc']]
        group['scheduled'] += value['usable_tokens']
        status, count = seen.get(key, ('waiting', 0))
        if status == 'ok':
            group['finished'] += count
        else:
            group['partial'] += count
            group['waiting'] += 1
    return dict(sorted(rows.items()))


def rate(value, target):
    if not target:
        return None
    return str(Fraction(value, target))
