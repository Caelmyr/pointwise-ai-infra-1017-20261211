from hashlib import blake2s
from json import dumps


def issue(cycle, release, hold, report):
    amount = hold['held']
    record = {'grant': release.grant, 'source_job': release.job, 'plan': hold['plan'], 'tokens': amount,
              'window_digest': report['window_digest'], 'completed': report['reported_done']}
    fingerprint = blake2s(dumps(record, sort_keys=True).encode()).hexdigest()
    record['seal'] = fingerprint
    cycle['grants'][release.grant] = record
    hold['held'] = 0
    return record


def credit(cycle, claim):
    grant = cycle['grants'][claim.grant]
    amount = cycle['waiting'][claim.job]
    if amount > grant['tokens']:
        raise ValueError('consumer demand exceeds this grant')
    row = {'grant': claim.grant, 'job': claim.job, 'request': claim.request,
           'tokens': amount, 'grant_seal': grant['seal']}
    cycle['withdrawals'].append(row)
    return row


def view(cycle, name):
    record = cycle['grants'][name]
    redeemed = [item for item in cycle['withdrawals'] if item['grant'] == name]
    total = sum(item['tokens'] for item in redeemed)
    return {**record, 'withdrawn': total, 'remaining': record['tokens'] - total,
            'claims': [item.copy() for item in redeemed]}


def movement(cycle):
    entries = []
    for key in sorted(cycle['grants']):
        grant = view(cycle, key)
        entries.append({'grant': key, 'source_job': grant['source_job'],
                        'withdrawals': grant['withdrawn'], 'open': grant['remaining']})
    return entries
