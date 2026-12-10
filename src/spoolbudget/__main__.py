import argparse
import json
import os
import sys
from pathlib import Path

from .desk import GROUPS, operate, session
from .runners import bench, demo, fuzz
from .web import listen


def parser_for():
    cli = argparse.ArgumentParser(prog='spoolbudget')
    cli.add_argument('--state', default=os.environ.get('SPOOL_STATE', 'spool.json'))
    sub = cli.add_subparsers(dest='group', required=True)
    for group, actions in GROUPS.items():
        child = sub.add_parser(group)
        child.add_argument('action', choices=sorted(actions))
        child.add_argument('--input', default='-', metavar='FILE')
    sub.add_parser('demo')
    timing = sub.add_parser('bench')
    timing.add_argument('--chunks', type=int, default=800)
    timing.add_argument('--rounds', type=int, default=7)
    faults = sub.add_parser('fuzz')
    faults.add_argument('--rounds', type=int, default=40)
    faults.add_argument('--seed', type=int, default=122)
    web = sub.add_parser('serve')
    web.add_argument('--bind', default='127.0.0.1')
    web.add_argument('--port', type=int, default=8090)
    return cli


def main(argv=None):
    cli = parser_for()
    args = cli.parse_args(argv)
    try:
        if args.group == 'serve':
            listen(args.state, args.bind, args.port)
            return 0
        if args.group == 'demo':
            with session(':memory:') as state:
                response = demo(state)
        elif args.group == 'bench':
            if not 1 <= args.chunks <= 100_000 or not 1 <= args.rounds <= 200:
                cli.error('unsupported benchmark dimensions')
            response = bench(args.chunks, args.rounds)
        elif args.group == 'fuzz':
            if not 1 <= args.rounds <= 1000:
                cli.error('unsupported replay depth')
            response = fuzz(args.rounds, args.seed)
        else:
            stream = sys.stdin.read() if args.input == '-' else Path(args.input).read_text(encoding='utf8')
            response = operate(args.state, args.group, args.action, json.loads(stream))
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(response, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
