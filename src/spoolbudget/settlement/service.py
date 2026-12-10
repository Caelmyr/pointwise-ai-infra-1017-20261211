from ..corpus.contracts import key
from ..reserve.service import job, read, require_open
from ..utilization.service import report
from .contracts import Claim, Release
from .transfers import credit, issue, movement, view


def release(state, body):
    request = Release.read(body)
    cycle = read(state, request.cycle)
    existing = cycle['grants'].get(request.grant)
    if existing is not None:
        if existing['source_job'] != request.job:
            raise ValueError('grant belongs to another source job')
        return {'status': 'existing', **existing}
    require_open(cycle)
    original = job(cycle, request.job)
    if original['held'] <= 0:
        raise ValueError('job has no capacity left to release')
    readiness = report(state, {'plan': original['plan']})
    if readiness['state'] != 'ready':
        return {'status': 'held', 'job': request.job, 'reason': 'waiting-for-window', 'tokens': original['held']}
    return {'status': 'released', **issue(cycle, request, original, readiness)}


def claim(state, body):
    request = Claim.read(body)
    cycle = read(state, request.cycle)
    require_open(cycle)
    return {'status': 'claimed', **credit(cycle, request)}


def grant_status(state, body):
    cycle = read(state, body['cycle'])
    return view(cycle, key(body['grant']))


def trail(state, body):
    cycle = read(state, body['cycle'])
    target = body.get('job')
    rows = [row.copy() for row in cycle['withdrawals'] if target is None or row['job'] == target]
    return {'cycle': body['cycle'], 'withdrawals': rows, 'grants': movement(cycle)}


def take_candidates(state, body):
    cycle = read(state, body['cycle'])
    value = view(cycle, key(body['grant']))
    claimed = {row['job'] for row in value['claims']}
    result = []
    for job_name, need in sorted(cycle['waiting'].items()):
        if job_name not in claimed:
            result.append({'job': job_name, 'required': need, 'ready': need <= value['remaining']})
    return {'grant': body['grant'], 'remaining': value['remaining'], 'candidates': result}


def audit_grants(state, body):
    cycle = read(state, body['cycle'])
    entries = movement(cycle)
    excess = []
    empty = []
    seen_requests = set()
    repeated_requests = []
    for entry in entries:
        if entry['open'] == 0:
            empty.append(entry['grant'])
        elif entry['open'] < 0:
            excess.append({'grant': entry['grant'], 'overdrawn': -entry['open']})
    for row in cycle['withdrawals']:
        identity = row['job'], row['request']
        if identity in seen_requests:
            repeated_requests.append({'job': row['job'], 'request': row['request']})
        seen_requests.add(identity)
    return {'cycle': body['cycle'], 'spent': empty, 'overdrawn': excess, 'duplicate_requests': repeated_requests}


def audit_owner(state, body):
    cycle = read(state, body['cycle'])
    target = key(body['job'])
    reservation = job(cycle, target)
    transfer = [value for value in cycle['grants'].values() if value['source_job'] == target]
    before = reservation['original']
    accounting = sum(value['tokens'] for value in transfer) + reservation['held']
    return {'job': target, 'original': before, 'accounted': accounting, 'balanced': before == accounting,
            'grant_count': len(transfer), 'open_held': reservation['held']}


def find_claim(state, body):
    request = key(body['request'])
    owner = key(body['job'])
    cycle = read(state, body['cycle'])
    rows = [row.copy() for row in cycle['withdrawals'] if (row['request'], row['job']) == (request, owner)]
    if not rows:
        raise KeyError('no withdrawal with this id')
    grant_refs = sorted({entry['grant'] for entry in rows})
    amount = sum(entry['tokens'] for entry in rows)
    return {'request': request, 'job': owner, 'grant_refs': grant_refs, 'charged': amount, 'rows': rows}


def accounting(state, body):
    cycle = read(state, body['cycle'])
    jobs = {}
    for row in cycle['withdrawals']:
        balance = jobs.setdefault(row['job'], {'tokens': 0, 'claims': 0, 'grants': set()})
        balance['tokens'] += row['tokens']
        balance['claims'] += 1
        balance['grants'].add(row['grant'])
    for balance in jobs.values():
        balance['grants'] = sorted(balance['grants'])
    return {'cycle': body['cycle'], 'accounts': jobs}
