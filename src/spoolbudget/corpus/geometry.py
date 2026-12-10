from bisect import bisect_right
from collections.abc import Iterable
from hashlib import sha256
from json import dumps

from .contracts import Span


def normalize(items: Iterable[Span]):
    ordered = sorted(items, key=lambda span: (span.first, span.end))
    consolidated = []
    for span in ordered:
        if consolidated and span.first <= consolidated[-1].end:
            previous = consolidated[-1]
            consolidated[-1] = Span(previous.first, max(previous.end, span.end))
        else:
            consolidated.append(span)
    return consolidated


def surviving(valid, span):
    index = max(0, bisect_right(valid, span.first, key=lambda item: item.first) - 1)
    while index < len(valid) and valid[index].first < span.end:
        item = valid[index]
        lo, hi = max(item.first, span.first), min(item.end, span.end)
        if lo < hi:
            yield Span(lo, hi)
        index += 1


def masked(valid, low, high):
    cursor = low
    for span in surviving(valid, Span(low, high)):
        if span.first > cursor:
            yield Span(cursor, span.first)
        cursor = span.end
    if cursor < high:
        yield Span(cursor, high)


def digest(window):
    body = dumps(window, sort_keys=True, separators=(',', ':')).encode('utf8')
    return sha256(body).hexdigest()
