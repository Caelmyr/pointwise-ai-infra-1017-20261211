from ..corpus.contracts import key
from ..packing.service import get
from .contracts import Capacity, Demand, Hold
from .ledger import amounts, find_job, job, read, require_open


def open_cycle(state, body):
    capacity = Capacity.parse(body)
    current = state['cycles'].get(capacity.cycle)
    if current is None:
        current = {'total': capacity.total, 'holds': {}, 'grants': {}, 'withdrawals': [],
                   'waiting': {}, 'checkpoints': {}, 'closed': False}
        state['cycles'][capacity.cycle] = current
    elif current['total'] != capacity.total:
        raise ValueError('cycle token budget is sealed')
    return {'cycle': capacity.cycle, 'total': current['total'], 'state': 'closed' if current['closed'] else 'open'}


def hold(state, body):
    request = Hold.parse(body)
    cycle = read(state, request.cycle)
    require_open(cycle)
    get(state, request.plan)
    previous = cycle['holds'].get(request.job)
    if previous:
        if (previous['plan'], previous['original']) != (request.plan, request.requested):
            raise ValueError('job already has a different reservation')
        return {'job': request.job, **previous}
    if request.job in cycle['waiting'] or find_job(cycle, request.plan) is not None:
        raise ValueError('job or packing plan already has an owner')
    if request.requested > amounts(cycle)['unreserved']:
        raise ValueError('insufficient unreserved capacity')
    item = {'plan': request.plan, 'original': request.requested, 'held': request.requested}
    cycle['holds'][request.job] = item
    return {'job': request.job, **item}


def wait(state, body):
    request = Demand.parse(body)
    cycle = read(state, request.cycle)
    require_open(cycle)
    if request.job in cycle['holds']:
        raise ValueError('training job cannot also consume its grant')
    previous = cycle['waiting'].get(request.job, request.tokens)
    if previous != request.tokens:
        raise ValueError('demand has already been registered')
    cycle['waiting'][request.job] = request.tokens
    return {'job': request.job, 'cycle': request.cycle, 'tokens': request.tokens}


def status(state, body):
    name = key(body['cycle'])
    cycle = read(state, name)
    return {'cycle': name, 'closed': cycle['closed'], **amounts(cycle),
            'holds': {name: row.copy() for name, row in cycle['holds'].items()}, 'waiting': cycle['waiting'].copy()}


def close(state, body):
    name = key(body['cycle'])
    cycle = read(state, name)
    if any(item['held'] for item in cycle['holds'].values()):
        raise ValueError('original training holds still exist')
    cycle['closed'] = True
    return {'cycle': name, 'closed': True}


def demand_snapshot(state, body):
    cycle = read(state, body['cycle'])
    claimed = {entry['job'] for entry in cycle['withdrawals']}
    groups = {'started': [], 'queued': []}
    for job_name, amount in sorted(cycle['waiting'].items()):
        groups['started' if job_name in claimed else 'queued'].append({'job': job_name, 'tokens': amount})
    return {'cycle': body['cycle'], **groups,
            'queued_tokens': sum(entry['tokens'] for entry in groups['queued'])}


def change_demand(state, body):
    request = Demand.parse(body)
    cycle = read(state, request.cycle)
    require_open(cycle)
    previous = cycle['waiting'][request.job]
    if any(row['job'] == request.job for row in cycle['withdrawals']):
        raise ValueError('already running job cannot revise its demand')
    cycle['waiting'][request.job] = request.tokens
    return {'job': request.job, 'before': previous, 'tokens': request.tokens}


def owners(state, body):
    cycle = read(state, body['cycle'])
    target = key(body['plan'])
    owner = find_job(cycle, target)
    if owner is None:
        return {'owner': None, 'plan': target, 'grants': []}
    held = job(cycle, owner)
    transfers = [name for name, row in sorted(cycle['grants'].items()) if row['source_job'] == owner]
    return {'owner': owner, 'plan': target, 'tokens_held': held['held'], 'grants': transfers}


def abandon_wait(state, body):
    name = key(body['job'])
    cycle = read(state, body['cycle'])
    require_open(cycle)
    if any(row['job'] == name for row in cycle['withdrawals']):
        raise ValueError('already running job cannot be dropped')
    if name not in cycle['waiting']:
        raise KeyError('job was never queued')
    released = cycle['waiting'].pop(name)
    return {'job': name, 'removed_demand': released}


def forecasts(state, body):
    cycle = read(state, body['cycle'])
    free = amounts(cycle)['unreserved']
    options = []
    for plan_name in body['plans']:
        plan = get(state, key(plan_name))
        need = state['windows'][plan['window']]['tokens']
        options.append({'plan': plan_name, 'required': need, 'can_reserve': not cycle['closed'] and need <= free})
    return {'capacity_free': free, 'plans': options}
