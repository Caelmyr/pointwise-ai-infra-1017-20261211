from ..corpus.contracts import key
from ..corpus.coverage import compute as coverage
from ..packing.service import get
from ..receipts.service import latest
from ..reserve.service import job, read, require_open
from ..utilization.service import report
from .contracts import EARLY, RETAIN, Claim, Release
from .transfers import credit, issue, movement, view


def window_coverage(state, plan_name):
    plan = get(state, plan_name)
    heads = latest(state, plan_name)
    window = state['windows'][plan['window']]
    return coverage(plan, window, heads)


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
    measured = window_coverage(state, original['plan'])
    if measured['remaining'] == 0:
        # Every distinct valid position is proven: return the book reservation.
        record = issue(cycle, request, original, measured, original['held'])
        return {'status': 'released', **record, 'reservation_kept': original['held'],
                'recovery_remaining': 0}

    readiness = report(state, {'plan': original['plan']})
    if request.policy == RETAIN:
        # Partial window, default policy: keep the whole reservation so training
        # can rescan the full window; successor jobs continue to wait.
        return {'status': 'held', 'job': request.job, 'reason': 'window-incomplete-retain',
                'policy': RETAIN, 'tokens': original['held'], **_progress(measured, readiness)}

    # Early release: only budget backed by proven distinct positions may leave.
    already = sum(row['tokens'] for name, row in cycle['grants'].items()
                  if row['source_job'] == request.job)
    # Positions proven since the job's previous grant(s); never cumulative.
    amount = measured['proven'] - already
    if amount <= 0:
        return {'status': 'held', 'job': request.job, 'reason': 'no-new-proven-positions',
                'policy': EARLY, 'tokens': original['held'], **_progress(measured, readiness)}
    if amount > original['held']:
        raise ValueError('proven positions exceed the outstanding reservation')
    record = issue(cycle, request, original, measured, amount)
    # The reservation left behind must still cover every unproven valid position.
    if original['held'] < measured['remaining']:
        raise ValueError('remaining reservation cannot cover unproven positions')
    return {'status': 'released', **record, 'reservation_kept': original['held'],
            'recovery_remaining': measured['remaining']}


def _progress(measured, readiness):
    return {'proven_positions': measured['proven'], 'valid_positions': measured['valid'],
            'remaining_positions': measured['remaining'],
            'safe_completion': readiness['done_ratio'], 'state': readiness['state']}


def claim(state, body):
    request = Claim.read(body)
    cycle = read(state, request.cycle)
    require_open(cycle)
    # Request identity is a cycle-wide idempotency key: check it before grant
    # existence so a retried request cannot be turned into a second receipt by
    # pointing it at another (or missing) grant.
    for row in cycle['withdrawals']:
        if row['request'] == request.request and (row['job'], row['grant']) != (request.job, request.grant):
            raise ValueError('request id already seals a different withdrawal')
    if request.job not in cycle['waiting']:
        raise KeyError('job has no registered successor demand')
    if request.grant not in cycle['grants']:
        raise KeyError('grant does not exist')
    return credit(cycle, request)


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
    request_conflicts = []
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
    # A request id must seal exactly one withdrawal across the whole cycle.
    requests = {}
    for row in cycle['withdrawals']:
        prior = requests.get(row['request'])
        if prior is not None and prior != row:
            request_conflicts.append({'request': row['request'],
                                      'first': {'job': prior['job'], 'grant': prior['grant']},
                                      'conflict': {'job': row['job'], 'grant': row['grant']}})
        requests.setdefault(row['request'], row)
    return {'cycle': body['cycle'], 'spent': empty, 'overdrawn': excess,
            'duplicate_requests': repeated_requests, 'request_conflicts': request_conflicts}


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
