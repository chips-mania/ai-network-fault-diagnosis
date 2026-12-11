"""Replay a recorded episode through the current code without the API or the simulator.

Recorded tool results are returned in order, and every request the code builds
must equal the recorded request byte for byte. Passing means the current code
sends JEV exactly what the original experiment sent.
"""
import asyncio
import json
from pathlib import Path

from netdiag.agent import Decider, JevHTTPError, run_episode
from netdiag.state import make_format


def read_jsonl(path: Path) -> list:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


class ReplayMismatch(AssertionError):
    pass


class ReplayClient:
    def __init__(self, records):
        self.records, self.calls, self.last_tool, self.failure = records, 0, None, None

    async def send(self, body):
        try:
            assert self.calls < len(self.records), 'more requests than recorded'
            record = self.records[self.calls]
            assert body == record['request'], f'request {self.calls + 1} differs from the recording'
        except AssertionError as error:
            # run_episode turns exceptions into a status; keep the cause for the test.
            self.failure = self.failure or ReplayMismatch(str(error))
            raise
        self.calls += 1
        if record['status'] != 200:
            raise JevHTTPError(record['status'])
        question = body['questions']['decision']
        if question['instructions'].endswith('Select the next tool.'):
            self.last_tool = question['criteria'][record['response']['answers']['decision']['choice']]
        return record['response']


class ReplayTools:
    """list_actions is either an argument helper (helpers.jsonl) or a chosen tool (tools.jsonl)."""

    def __init__(self, tools, helpers, client):
        self.tools, self.helpers, self.client = list(tools), list(helpers), client

    async def call(self, name, args):
        try:
            if name == 'list_actions' and self.client.last_tool != 'list_actions':
                assert self.helpers, 'unexpected list_actions helper call'
                return self.helpers.pop(0)['result']
            assert self.tools, f'unexpected tool call {name}'
            event = self.tools.pop(0)
            assert (event['tool'], event['arguments']) == (name, args), \
                f'tool call {name} {args} differs from recorded {event["tool"]} {event["arguments"]}'
            return event['result']
        except AssertionError as error:
            self.client.failure = self.client.failure or ReplayMismatch(str(error))
            raise


def initial_context(mode: str, first_request: dict) -> dict:
    state = json.loads(first_request['state'])
    task = state['task'] if mode == 'structured' else state
    return {'hint': task['hint'], 'network_size': task['network_size']}


def replay(mode: str, episode_dir: Path, tool_schemas: list, log_dir: Path) -> None:
    records = read_jsonl(episode_dir / 'requests.jsonl')
    client = ReplayClient(records)
    tools = ReplayTools(read_jsonl(episode_dir / 'tools.jsonl'),
                        read_jsonl(episode_dir / 'helpers.jsonl'), client)
    status = asyncio.run(run_episode(tools, Decider(client, make_format(mode)),
                                     tool_schemas=tool_schemas, log_dir=log_dir,
                                     **initial_context(mode, records[0]['request'])))
    if client.failure:
        raise client.failure
    expected = json.loads((episode_dir / 'result.json').read_text(encoding='utf-8-sig'))['status']
    assert status == expected
    assert client.calls == len(records)
    assert not tools.tools and not tools.helpers
