"""Run JEV on all official snapshots and record the results.

A run is frozen on first start: protocol.json stores source hashes, and a
resumed run must have identical sources. Finished cases are skipped; a case
folder without result.json is an interrupted case and needs manual recovery.
"""
import dataclasses
import hashlib
import json
import os
import time
from pathlib import Path

from dotenv import dotenv_values

from . import config, evaluation, reference
from .agent import Decider, JevClient, run_episode
from .benchmark import Episode, load_snapshots
from .state import make_format


def save_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding='utf-8')


def api_key() -> str:
    key = os.environ.get(config.API_KEY_ENV) or dotenv_values(config.ROOT / '.env').get(config.API_KEY_ENV)
    if not key:
        raise RuntimeError(f'{config.API_KEY_ENV} is not configured')
    return key


def source_hashes() -> dict:
    package = Path(__file__).parent
    return {str(p.relative_to(config.ROOT).as_posix()): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(package.rglob('*.py'))}


def preflight() -> dict:
    """Check that every snapshot reproduces the scenario Claude was evaluated on."""
    claude = reference.claude_results()['by_snapshot']
    snapshots = load_snapshots()
    assert len(snapshots) == len(claude) == 100
    for snapshot in snapshots:
        episode = Episode(snapshot)
        try:
            assert episode.fingerprint == claude[snapshot['snapshot_id']]['scenario_fingerprint']
        finally:
            episode.close()
    return {'snapshots': len(snapshots), 'fingerprints_verified': len(snapshots)}


def freeze(out: Path, state_name: str, snapshots: list) -> None:
    protocol = {'state_format': state_name, 'model': config.MODEL, 'cases': len(snapshots),
                'snapshot_ids': [s['snapshot_id'] for s in snapshots],
                'max_environment_steps': config.MAX_ENVIRONMENT_STEPS,
                'max_solver_turns': config.MAX_SOLVER_TURNS,
                'episode_seconds': config.EPISODE_SECONDS, 'concurrency': 1, 'retries': 0,
                'source_hashes': source_hashes()}
    path = out / 'protocol.json'
    if path.exists():
        frozen = evaluation.read_json(path)
        if frozen['source_hashes'] != protocol['source_hashes'] or frozen['state_format'] != state_name:
            raise RuntimeError('sources or settings changed since this run was started')
        return
    save_json(path, dict(protocol, frozen_unix=time.time()))


async def run_case(snapshot: dict, state_name: str, key: str, folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    episode = Episode(snapshot)
    client = JevClient(key, folder, deadline=started + config.EPISODE_SECONDS)
    try:
        status = await run_episode(episode, Decider(client, make_format(state_name)),
                                   hint=episode.hint, network_size=episode.network_size,
                                   tool_schemas=await episode.tool_schemas(), log_dir=folder)
    finally:
        await client.close()
    result = {'snapshot_id': snapshot['snapshot_id'], 'status': status,
              'seconds': time.monotonic() - started, 'model_requests': client.calls,
              'metrics': dataclasses.asdict(episode.metrics())}
    episode.close()
    save_json(folder / 'result.json', result)
    return result


async def run(out: Path, state_name: str) -> dict:
    snapshots = load_snapshots()
    claude = reference.claude_results()['by_snapshot']
    preflight()
    freeze(out, state_name, snapshots)
    key = api_key()
    for snapshot in snapshots:
        folder = out / 'episodes' / snapshot['snapshot_id']
        if (folder / 'result.json').exists():
            continue
        if folder.exists():
            raise RuntimeError(f'interrupted case needs manual recovery: {folder}')
        result = await run_case(snapshot, state_name, key, folder)
        print(f"{result['snapshot_id']} {result['status']} requests={result['model_requests']}", flush=True)
    return write_summary(out, claude)


def write_summary(out: Path, claude: dict) -> dict:
    rows = evaluation.episode_results(out)
    summary = evaluation.summarize(rows, claude)
    summary['usage'] = evaluation.usage(out, rows)
    save_json(out / 'summary.json', summary)
    return summary
