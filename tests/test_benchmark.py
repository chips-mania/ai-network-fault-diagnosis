"""The live NetHeal setup must match what the experiments recorded. Needs `netdiag fetch-data`."""
import asyncio
import json

import pytest

from netdiag import config, prompts

needs_data = pytest.mark.skipif(not config.SNAPSHOT_DIR.exists(), reason='run `netdiag fetch-data` first')


def test_claude_system_prompt_matches_recorded_requests():
    request = json.loads((config.ROOT / 'tests/fixtures/structured').glob('*/requests.jsonl')
                         .__next__().read_text(encoding='utf-8').splitlines()[0])['request']
    assert json.loads(request['state'])['original_agent_system_prompt'] == prompts.claude_system_prompt()


@needs_data
def test_tool_schemas_match_recording():
    from netdiag.benchmark import Episode, load_snapshots
    episode = Episode(load_snapshots()[0])
    try:
        live = asyncio.run(episode.tool_schemas())
    finally:
        episode.close()
    recorded = json.loads((config.EXPERIMENTS_DIR / '08_structured_state/tool_schemas.json')
                          .read_text(encoding='utf-8-sig'))
    assert live == recorded


@needs_data
def test_all_snapshots_match_claude_scenarios():
    from netdiag.runner import preflight
    assert preflight() == {'snapshots': 100, 'fingerprints_verified': 100}
