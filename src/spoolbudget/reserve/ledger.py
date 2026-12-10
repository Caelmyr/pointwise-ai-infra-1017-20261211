from ..corpus.contracts import key


def read(state, cycle):
    return state['cycles'][key(cycle)]


def amounts(cycle):
    held = sum(item['held'] for item in cycle['holds'].values())
    redeemed = sum(item['tokens'] for item in cycle['withdrawals'])
    released = sum(item['tokens'] for item in cycle['grants'].values())
    return {'total': cycle['total'], 'held': held, 'open_grants': max(0, released - redeemed),
            'issued_grants': released, 'withdrawn': redeemed, 'unreserved': cycle['total'] - held - released}


def job(cycle, job_name):
    return cycle['holds'][key(job_name)]


def require_open(cycle):
    if cycle['closed']:
        raise ValueError('capacity cycle has closed')


def find_job(cycle, plan):
    for job_name, hold in cycle['holds'].items():
        if hold['plan'] == plan:
            return job_name
    return None
