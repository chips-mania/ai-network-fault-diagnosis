"""Evaluation snapshots and published Claude results from the NetHeal leaderboard.

The leaderboard repository has no license, so its files are downloaded at a
pinned commit instead of being redistributed here. Hashes match the files the
experiments used.
"""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from . import config

LEADERBOARD_URL = 'https://github.com/manikyabard/netheal-agentbeats-leaderboard.git'
LEADERBOARD_COMMIT = '496a07b13bdc1174325afefd8a7d63416e246c41'
CLAUDE_RUN = 'manikyabard-20260201-100940'

FILES = {  # repository path -> local name, sha256
    f'results/{CLAUDE_RUN}.json': (
        'claude_results.json', '1834dc51f64ee9207cdfdaeb5d64a0ab076237087a849f6d2500779049b2bb6b'),
    f'submissions/{CLAUDE_RUN}.provenance.json': (
        'claude_provenance.json', 'b69981e3b4ccaac1bba88bd49d304e461902b2ea23d142d78706b6b360128c25'),
}
SNAPSHOTS_PATH = 'snapshots/v1/'
SNAPSHOTS_SHA256 = '5a844e47f7c48aa3195f7f689ff1aaac33e42e311eed4e21e24b2e450eb8bf78'


def _git(*args, cwd=None) -> bytes:
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, check=True).stdout


def snapshots_digest(directory: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(directory.glob('*.json')):
        digest.update(path.name.encode() + b'\0' + path.read_bytes())
    return digest.hexdigest()


def fetch(dest: Path = config.REFERENCE_DIR) -> None:
    """Download the pinned files with `git show`, so bytes are not line-ending converted."""
    with tempfile.TemporaryDirectory() as tmp:
        _git('clone', '--quiet', '--filter=blob:none', '--no-checkout', LEADERBOARD_URL, tmp)
        show = lambda path: _git('show', f'{LEADERBOARD_COMMIT}:{path}', cwd=tmp)  # noqa: E731
        for path, (name, expected) in FILES.items():
            data = show(path)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f'hash mismatch: {path}')
            dest.mkdir(parents=True, exist_ok=True)
            (dest / name).write_bytes(data)
        snapshot_dir = dest / 'snapshots'
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        listing = _git('ls-tree', '--name-only', LEADERBOARD_COMMIT, SNAPSHOTS_PATH, cwd=tmp).decode().split()
        for path in listing:
            if path.endswith('.json'):
                (snapshot_dir / Path(path).name).write_bytes(show(path))
    if snapshots_digest(snapshot_dir) != SNAPSHOTS_SHA256:
        raise ValueError('snapshot hash mismatch')


def claude_results(path: Path = config.CLAUDE_RESULTS) -> dict:
    """Published Claude result per snapshot id, plus the published summary."""
    run = json.loads(path.read_text(encoding='utf-8'))['results'][0]
    rows = next(a['data']['results'] for a in run['artifacts'] if a['label'] == 'aaa_metrics')
    return {'by_snapshot': {r['snapshot_id']: r for r in rows}, 'summary': run['summary']}
