from .contracts import Span, integer, key
from .geometry import digest, masked, normalize, surviving


def freeze(state, data):
    name = key(data['window'])
    documents = {}
    for item in data['documents']:
        doc = key(item['doc'])
        revision = key(item['revision'])
        if doc in documents:
            raise ValueError(f'duplicate document {doc}')
        length = integer(item['length'], bottom=1)
        spans = normalize(Span.parse(span, length) for span in item['valid'])
        documents[doc] = {'revision': revision, 'length': length, 'valid': [span.pairs() for span in spans],
                          'tokens': sum(span.size for span in spans)}
    if not documents:
        raise ValueError('window is empty')
    packed = {'documents': documents, 'tokens': sum(row['tokens'] for row in documents.values())}
    packed['digest'] = digest(packed)
    original = state['windows'].get(name)
    if original is not None and original != packed:
        raise ValueError('window has already been frozen')
    state['windows'][name] = packed
    return {'window': name, 'created': original is None, 'digest': packed['digest'], 'tokens': packed['tokens']}


def locate(state, window, doc, revision):
    row = state['windows'][key(window)]['documents'][key(doc)]
    if row['revision'] != key(revision):
        raise ValueError('document revision is outside window')
    return row


def usable(row, start, end):
    span = Span.parse((start, end), row['length'])
    valid = [Span(*values) for values in row['valid']]
    return [item.pairs() for item in surviving(valid, span)]


def inspect(state, body):
    window = state['windows'][key(body['window'])]
    items = []
    for name, row in sorted(window['documents'].items()):
        spans = [Span(*item) for item in row['valid']]
        items.append({'doc': name, **row, 'padding': [item.pairs() for item in masked(spans, 0, row['length'])]})
    return {'digest': window['digest'], 'tokens': window['tokens'], 'documents': items}


def compare(state, body):
    left = state['windows'][key(body['left'])]['documents']
    right = state['windows'][key(body['right'])]['documents']
    shared = sorted(left.keys() & right.keys())
    changed = [doc for doc in shared if left[doc] != right[doc]]
    return {'new': sorted(right.keys() - left.keys()), 'retired': sorted(left.keys() - right.keys()),
            'changed': changed, 'unchanged': [doc for doc in shared if doc not in changed]}


def runs(state, body):
    window = state['windows'][key(body['window'])]
    document = locate(state, body['window'], body['doc'], body['revision'])
    start = integer(body.get('first', 0), top=document['length'] - 1)
    stop = integer(body.get('end', document['length']), bottom=start + 1, top=document['length'])
    valid = [Span(first, end) for first, end in document['valid']]
    output = []
    for range_list, variant in ((surviving(valid, Span(start, stop)), 'valid'), (masked(valid, start, stop), 'padding')):
        for span in range_list:
            output.append({'first': span.first, 'end': span.end, 'kind': variant, 'length': span.size})
    output.sort(key=lambda item: item['first'])
    return {'window': body['window'], 'digest': window['digest'], 'doc': body['doc'], 'runs': output}


def cover_export(state, body):
    window_name = key(body['window'])
    target = integer(body['block'], bottom=1)
    window = state['windows'][window_name]
    exported = []
    for doc, row in sorted(window['documents'].items()):
        for lo, hi in row['valid']:
            for start in range(lo, hi, target):
                end = min(start + target, hi)
                exported.append({'doc': doc, 'revision': row['revision'], 'first': start, 'end': end})
    return {'window': window_name, 'digest': window['digest'], 'runs': exported,
            'valid_positions': sum(row['end'] - row['first'] for row in exported)}


def density(state, body):
    from fractions import Fraction

    name = key(body['window'])
    group = state['windows'][name]
    packed = sum(row['length'] for row in group['documents'].values())
    valid = group['tokens']
    largest = max(group['documents'], key=lambda doc: (group['documents'][doc]['tokens'], doc))
    return {'window': name, 'positions': packed, 'valid': valid, 'padding': packed - valid,
            'fraction': str(Fraction(valid, packed)), 'largest_document': largest}


def pending_bytes(state, body):
    window = state['windows'][key(body['window'])]
    scale = integer(body['bytes_per_token'], bottom=1, top=4096)
    selection = body.get('docs', list(window['documents']))
    rows = []
    for doc in sorted(set(map(key, selection))):
        item = window['documents'][doc]
        rows.append({'doc': doc, 'revision': item['revision'], 'bytes': item['tokens'] * scale})
    return {'items': rows, 'bytes': sum(row['bytes'] for row in rows)}
