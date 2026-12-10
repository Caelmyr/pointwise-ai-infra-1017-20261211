from fractions import Fraction


def by_document(covered):
    """Per-document distinct-position accounting and sparse interval evidence."""
    rows = {}
    for doc, entry in covered['documents'].items():
        rows[doc] = {
            'revision': entry['revision'],
            'scheduled': entry['valid'],
            'finished': entry['proven'],
            'proven': entry['proven'],
            'valid': entry['valid'],
            'remaining': entry['remaining'],
            'partial': 0,
            'waiting': 0,
            'valid_spans': entry['valid_spans'],
            'proven_spans': entry['proven_spans'],
            'remaining_spans': entry['remaining_spans'],
        }
    return rows


def rate(value, target):
    if not target:
        return None
    return str(Fraction(value, target))
