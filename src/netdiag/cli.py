"""Command line entry point: `netdiag <command>`."""
import argparse
import asyncio
import json
from pathlib import Path

from . import config


def main(argv=None):
    parser = argparse.ArgumentParser(prog='netdiag', description='JEV network fault diagnosis on NetHeal')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('fetch-data', help='download evaluation snapshots and Claude results')
    commands.add_parser('preflight', help='check all 100 snapshot fingerprints (no API calls)')
    run = commands.add_parser('run', help='evaluate JEV on all snapshots (paid API calls)')
    run.add_argument('--state', choices=['structured', 'readable'], default='structured')
    run.add_argument('--out', type=Path, required=True, help='new or resumable run directory')
    summary = commands.add_parser('summarize', help='recompute summary.json for a run directory')
    summary.add_argument('run_dir', type=Path)
    commands.add_parser('table', help='regenerate the results tables in README.md from experiments/')
    commands.add_parser('figures', help='redraw the README figures in docs/assets/ (needs local request logs)')
    args = parser.parse_args(argv)

    if args.command == 'fetch-data':
        from . import reference
        reference.fetch()
        print(f'reference data written to {config.REFERENCE_DIR}')
    elif args.command == 'preflight':
        from . import runner
        print(json.dumps(runner.preflight()))
    elif args.command == 'run':
        from . import runner
        result = asyncio.run(runner.run(args.out, args.state))
        print(json.dumps({k: result[k] for k in ('evaluated', 'success', 'statuses')}))
    elif args.command == 'summarize':
        from . import reference, runner
        result = runner.write_summary(args.run_dir, reference.claude_results()['by_snapshot'])
        print(json.dumps({k: result[k] for k in ('evaluated', 'success', 'statuses')}))
    elif args.command == 'table':
        from . import results_table
        path = results_table.write()
        print(f'wrote {path}')
    elif args.command == 'figures':
        from . import figures
        for path in figures.write():
            print(f'wrote {path}')


if __name__ == '__main__':
    main()
