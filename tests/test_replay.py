"""The current code must send exactly the requests recorded in the experiments.

The repository ships one episode per state format. Point NETDIAG_RAW_RUNS at a
directory holding the full raw run folders to replay all 100 episodes of each.
"""
import json
import os
from pathlib import Path

import pytest

from replay import replay

FIXTURES = Path(__file__).parent / 'fixtures'
RAW_RUNS = {'structured': '2026-10-13_structured_state_r01',
            'readable': '2026-10-13_readable_baseline_full_r01'}


def schemas(path: Path) -> list:
    return json.loads(path.read_text(encoding='utf-8-sig'))


@pytest.mark.parametrize('mode', ['structured', 'readable'])
def test_fixture_episode_replays_exactly(mode, tmp_path):
    for episode in sorted(p for p in (FIXTURES / mode).iterdir() if p.is_dir()):
        replay(mode, episode, schemas(FIXTURES / mode / 'tool_schemas.json'), tmp_path)


def raw_episodes():
    root = os.environ.get('NETDIAG_RAW_RUNS')
    if not root:
        return []
    return [pytest.param(mode, path, id=f'{mode}-{path.name[:8]}')
            for mode, run in RAW_RUNS.items()
            for path in sorted((Path(root) / run / 'episodes').iterdir())]


@pytest.mark.skipif(not os.environ.get('NETDIAG_RAW_RUNS'), reason='NETDIAG_RAW_RUNS not set')
@pytest.mark.parametrize('mode,episode', raw_episodes())
def test_recorded_run_replays_exactly(mode, episode, tmp_path):
    replay(mode, episode, schemas(episode.parents[1] / 'tool_schemas.json'), tmp_path)
