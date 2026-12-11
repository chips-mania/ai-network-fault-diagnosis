"""JEV API client and the choice-question builder."""
import json
import time
from pathlib import Path

import httpx

from .. import config, prompts


class JevHTTPError(RuntimeError):
    def __init__(self, status: int):
        super().__init__(f'Jev HTTP {status}')
        self.status = status


def append_jsonl(path: Path, value) -> None:
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(value, ensure_ascii=False, default=str) + '\n')


class JevClient:
    """Sends one request at a time and logs every request and response.

    The request is written to request_started.jsonl before it is sent, so a
    network failure still leaves a record. The API key is never logged.
    """

    def __init__(self, api_key: str, log_dir: Path, deadline: float):
        self.http = httpx.AsyncClient(headers={'Authorization': 'Bearer ' + api_key},
                                      timeout=config.REQUEST_TIMEOUT_SECONDS, follow_redirects=False)
        self.log_dir, self.deadline, self.calls = log_dir, deadline, 0

    async def send(self, body: dict) -> dict:
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('episode deadline')
        self.calls += 1
        append_jsonl(self.log_dir / 'request_started.jsonl',
                     {'call': self.calls, 'unix': time.time(), 'request': body})
        started = time.perf_counter()
        response = await self.http.post(config.API_URL, json=body,
                                        timeout=min(config.REQUEST_TIMEOUT_SECONDS, max(1, remaining)))
        try:
            data = response.json()
        except ValueError:
            data = {'invalid_json_response': True}
        append_jsonl(self.log_dir / 'requests.jsonl',
                     {'request': body, 'status': response.status_code,
                      'seconds': time.perf_counter() - started, 'response': data})
        if response.status_code != 200:
            raise JevHTTPError(response.status_code)
        return data

    async def close(self):
        await self.http.aclose()


class Decider:
    """Turns one agent decision into a JEV choice question.

    Each question carries the complete rendered state; there is no input
    splitting and no averaging of scores across partial inputs.
    """

    def __init__(self, client, state_format):
        self.client, self.format = client, state_format

    def request(self, raw_state: dict, purpose: str, options: list) -> dict:
        criteria = {f'c{i:03d}': self.format.encode_option(v) for i, v in enumerate(options)}
        assert 1 <= len(criteria) <= config.MAX_OPTIONS
        return {'model': config.MODEL, 'state': self.format.build(raw_state),
                'questions': {'decision': {'type': 'choice',
                                           'instructions': prompts.ADAPTER + purpose,
                                           'criteria': criteria}}}

    async def choose(self, raw_state: dict, purpose: str, options: list):
        body = self.request(raw_state, purpose, options)
        data = await self.client.send(body)
        choice = data['answers']['decision']['choice']
        keys = list(body['questions']['decision']['criteria'])
        if choice not in keys:
            raise RuntimeError('invalid choice')
        return options[keys.index(choice)]
