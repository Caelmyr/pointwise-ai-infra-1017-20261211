from hashlib import blake2s
from json import dumps


def issue(cycle, release, hold, coverage, amount):
    """Seal a grant of ``amount`` tokens, backed by proven source positions."""
    record = {'grant': release.grant, 'source_job': release.job, 'plan': hold['plan'], 'tokens': amount,
              'policy': release.policy, 'window_digest': coverage['window_digest'],
              'valid_positions': coverage['valid'], 'proven_positions': coverage['proven'],
              'remaining_positions': coverage['remaining'], 'completed': coverage['remaining'] == 0}
    fingerprint = blake2s(dumps(record, sort_keys=True).encode()).hexdigest()
    record['seal'] = fingerprint
    cycle['grants'][release.grant] = record
    hold['held'] -= amount
    return record


def credit(cycle, claim):
    """Redeem a grant for a registered demand, with request-id idempotency.

    A (job, request) identity may only ever produce one withdrawal.  Replaying
    the exact request returns the original receipt and never debits again.  A
    request id reused by another job, against another grant, or for another
    amount is a conflict, not a second receipt.
    """
    grant = cycle['grants'][claim.grant]
    amount = cycle['waiting'][claim.job]

    prior = _find(cycle, claim.request)
    if prior is not None:
        if (prior['job'], prior['grant'], prior['tokens']) == (claim.job, claim.grant, amount):
            return {'status': 'existing', **prior}
        raise ValueError('request id already seals a different withdrawal')

    # One job may spend a grant more than once only via distinct requests, and
    # each request must still fit the grant's open balance.
    if amount > grant['tokens'] - _redeemed(cycle, claim.grant):
        raise ValueError('consumer demand exceeds this grant')
    row = {'grant': claim.grant, 'job': claim.job, 'request': claim.request,
           'tokens': amount, 'grant_seal': grant['seal']}
    cycle['withdrawals'].append(row)
    return {'status': 'claimed', **row}


def _find(cycle, request):
    for row in cycle['withdrawals']:
        if row['request'] == request:
            return row
    return None


def _redeemed(cycle, grant_name):
    return sum(row['tokens'] for row in cycle['withdrawals'] if row['grant'] == grant_name)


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
