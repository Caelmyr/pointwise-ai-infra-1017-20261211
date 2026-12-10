from collections import Counter


def current(entries):
    return {chunk: attempts[str(max(map(int, attempts)))]
            for chunk, attempts in entries.items() if attempts}


def insert(entries, payload):
    loaded = entries.setdefault(payload['chunk'], {})
    name = str(payload['attempt'])
    if name in loaded:
        if loaded[name] != payload:
            raise ValueError('conflicting acknowledgment for same attempt')
        return False
    loaded[name] = payload
    return True


def chronology(entries):
    return [entries[item] for item in sorted(entries, key=int)]


def histograms(entries):
    statuses = Counter(row['status'] for row in current(entries).values())
    distributions = Counter(len(attempts) for attempts in entries.values())
    return {'status': dict(sorted(statuses.items())), 'attempts_per_chunk': dict(sorted(distributions.items()))}


def transitions(history):
    output = []
    for previous, later in zip(history, history[1:]):
        if (previous['status'], previous['count']) != (later['status'], later['count']):
            output.append({'before': previous['attempt'], 'after': later['attempt'],
                           'from': previous['status'], 'to': later['status'],
                           'reported_delta': later['count'] - previous['count']})
    return output
