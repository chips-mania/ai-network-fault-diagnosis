"""Recomputing each run's summary from its episode results must match the stored summary.

Needs the reference data (`netdiag fetch-data`).
"""
import pytest

from netdiag import config
from netdiag.evaluation import episode_results, read_json, summarize

pytestmark = pytest.mark.skipif(not config.CLAUDE_RESULTS.exists(), reason='run `netdiag fetch-data` first')

RUNS = ['02_v2_candidate_actions', '04_v4_tree_partition', '06_readable_input_full',
        '07_context_safe_fallback', '08_structured_state']
COMPARED = ['evaluated', 'success', 'statuses', 'official_summary']  # when the run stored them


@pytest.fixture(scope='module')
def claude():
    from netdiag.reference import claude_results
    return claude_results()['by_snapshot']


@pytest.mark.parametrize('run', RUNS)
def test_summary_is_reproduced(run, claude):
    run_dir = config.EXPERIMENTS_DIR / run
    stored = read_json(run_dir / 'summary.json')
    computed = summarize(episode_results(run_dir), claude)
    for key in COMPARED:
        if key in stored:
            assert computed[key] == stored[key], key
    pairs = stored.get('paired_published_claude') or stored.get('paired_claude')
    if pairs is not None:
        assert computed['paired_published_claude'] == pairs
