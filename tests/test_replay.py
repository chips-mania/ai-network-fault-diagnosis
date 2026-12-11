"""The current code must send exactly the requests recorded in the experiments.

One episode per state format ships with the repository. The full request logs
(requests.jsonl, helpers.jsonl) are kept locally only; when they are present in
experiments/, all 100 episodes of each run are replayed as well.
"""
import json
from pathlib import Path

import pytest

from netdiag import config
from replay import replay

FIXTURES = Path(__file__).parent / 'fixtures'
RUNS = {'structured': '08_structured_state', 'readable': '06_readable_input_full'}


def schemas(path: Path) -> list:
    return json.loads(path.read_text(encoding='utf-8-sig'))


@pytest.mark.parametrize('mode', ['structured', 'readable'])
def test_fixture_episode_replays_exactly(mode, tmp_path):
    for episode in sorted(p for p in (FIXTURES / mode).iterdir() if p.is_dir()):
        replay(mode, episode, schemas(FIXTURES / mode / 'tool_schemas.json'), tmp_path)


def recorded_episodes():
    for mode, run in RUNS.items():
        for path in sorted((config.EXPERIMENTS_DIR / run / 'episodes').iterdir()):
            if (path / 'requests.jsonl').exists():
                yield pytest.param(mode, path, id=f'{mode}-{path.name[:8]}')


EPISODES = list(recorded_episodes())


@pytest.mark.skipif(not EPISODES, reason='full request logs are kept locally only')
@pytest.mark.parametrize('mode,episode', EPISODES or [pytest.param(None, None, id='none')])
def test_recorded_run_replays_exactly(mode, episode, tmp_path):
    replay(mode, episode, schemas(episode.parents[1] / 'tool_schemas.json'), tmp_path)
