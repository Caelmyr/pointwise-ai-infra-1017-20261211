from collections import defaultdict
from itertools import pairwise


def sweep(rows):
    edges = defaultdict(int)
    for row in rows:
        edges[row['first']] += 1
        edges[row['end']] -= 1
    levels = defaultdict(int)
    level = 0
    for left, right in pairwise(sorted(edges)):
        level += edges[left]
        if level:
            levels[level] += right - left
    return dict(sorted(levels.items()))


def by_worker(chunks):
    totals = defaultdict(lambda: {'chunks': 0, 'scheduled_tokens': 0, 'span_tokens': 0})
    for row in chunks:
        worker = totals[row['worker']]
        worker['chunks'] += 1
        worker['span_tokens'] += row['end'] - row['first']
        worker['scheduled_tokens'] += row['usable_tokens']
    return dict(sorted(totals.items()))


def pack_diagnostics(chunks):
    groups = defaultdict(list)
    for row in chunks:
        groups[row['doc']].append(row)
    documents = {}
    for doc, rows in sorted(groups.items()):
        track = sweep(rows)
        documents[doc] = {'scheduled_span_tokens': sum(width * level for level, width in track.items()),
                          'overlap_span_tokens': sum(width for level, width in track.items() if level > 1),
                          'unique_span_tokens': sum(track.values()), 'peak_cover': max(track, default=0)}
    return documents
