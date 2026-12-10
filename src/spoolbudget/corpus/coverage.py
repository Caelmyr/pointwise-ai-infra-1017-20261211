"""Source-position coverage derived from frozen windows, chunks and head receipts.

A frozen window fixes, per (document, revision), the intervals of valid token
positions.  A chunk covers a (doc, revision, first, end) footprint; only the
intersection with the frozen valid mask is usable, so padding never enters any
count.  Only the highest-attempt receipt of a chunk is considered, and only an
``ok`` head receipt proves that the chunk's valid positions were trained.

Progress is therefore the union of the usable spans of ``ok`` chunks, merged
within each source document.  Positions are stored as merged half-open
intervals only -- never as a per-position array -- so windows with very large
coordinates stay sparse.
"""

from .contracts import Span
from .geometry import normalize


def _spans(pairs):
    return [Span(first, end) for first, end in pairs]


def compute(plan, window, heads, *, worker=None):
    """Return distinct valid/proven position coverage for a packing plan.

    ``heads`` maps chunk id to its highest-attempt receipt (see
    ``receipts.service.latest``).  When ``worker`` is given, only chunks owned
    by that worker contribute.
    """
    chunks = plan['chunks']

    proven = {doc: [] for doc in window['documents']}
    pending = []
    interrupted = 0
    scheduled = 0
    seen = 0
    for name, chunk in sorted(chunks.items()):
        if worker is not None and chunk['worker'] != worker:
            continue
        seen += 1
        usable = _spans(chunk['usable'])
        scheduled += sum(span.size for span in usable)
        receipt = heads.get(name)
        if receipt is None or receipt['status'] != 'ok':
            pending.append(name)
            if receipt is not None:
                # interrupted/bad counts carry no per-position evidence
                interrupted += receipt['count']
            continue
        proven[chunk['doc']].extend(usable)

    documents = {}
    total_valid = total_proven = 0
    for doc, row in sorted(window['documents'].items()):
        valid_spans = _spans(row['valid'])
        proven_spans = normalize(proven.get(doc, []))
        valid_count = sum(span.size for span in valid_spans)
        proven_count = sum(span.size for span in proven_spans)
        remaining_spans = _difference(valid_spans, proven_spans)
        documents[doc] = {
            'revision': row['revision'],
            'valid': valid_count,
            'proven': proven_count,
            'remaining': valid_count - proven_count,
            'valid_spans': [span.pairs() for span in valid_spans],
            'proven_spans': [span.pairs() for span in proven_spans],
            'remaining_spans': [span.pairs() for span in remaining_spans],
        }
        total_valid += valid_count
        total_proven += proven_count

    return {
        'window': plan['window'],
        'window_digest': window['digest'],
        'chunks_seen': seen,
        'scheduled': scheduled,
        'proven': total_proven,
        'valid': total_valid,
        'remaining': total_valid - total_proven,
        'interrupted': interrupted,
        'pending_chunks': tuple(pending),
        'documents': documents,
    }


def _difference(valid_spans, proven_spans):
    """Valid positions not covered by proven spans (both normalized, sorted)."""
    result = []
    for span in valid_spans:
        cursor = span.first
        for covered in proven_spans:
            if covered.end <= cursor:
                continue
            if covered.first >= span.end:
                break
            lo, hi = max(cursor, covered.first), min(span.end, covered.end)
            if lo > cursor:
                result.append(Span(cursor, lo))
            cursor = max(cursor, hi)
        if cursor < span.end:
            result.append(Span(cursor, span.end))
    return normalize(result)
