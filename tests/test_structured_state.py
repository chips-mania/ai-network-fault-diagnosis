"""Properties the structured state must keep, on synthetic and recorded histories."""
import copy
import json
from pathlib import Path

import pytest

from netdiag.state.structured import StructuredState, measurement

FIXTURES = Path(__file__).parent / 'fixtures'


def ping(latency, timestamp, step):
    return {'tool': 'ping', 'arguments': {'source': 'a', 'destination': 'b'},
            'result': {'info': {'step_count': step, 'reward_breakdown': {'secret': 999},
                                'action_result': {'source': 'a', 'destination': 'b', 'timestamp': timestamp,
                                                  'result': {'success': True, 'data': {
                                                      'latency_ms': latency, 'packet_loss': 0.25,
                                                      'hops': [{'node': 'b', 'latency_ms': latency}]}}}}}}


def raw(history):
    return {'history': history, 'objective': 'diagnose', 'network_size': 9, 'max_steps': 100}


def recorded_histories():
    for path in sorted(FIXTURES.glob('*/*/tools.jsonl')):
        yield [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


SYNTHETIC = [ping(5, 1, 1), ping(5, 2, 2), ping(50, 3, 3), ping(5, 4, 4)]
HISTORIES = [SYNTHETIC, *recorded_histories()]


@pytest.mark.parametrize('events', HISTORIES)
def test_every_measurement_can_be_rebuilt(events):
    reducer = StructuredState()
    for i in range(len(events)):
        out = reducer.render(raw(events[:i + 1]))
        if 'result' in events[i]:
            assert out['latest_observation']['observation'] == measurement(events[i])
    rebuilt = {}
    for action in reducer.memory.values():
        for version in action['measurements']:
            for point in version['observed_at']:
                original = measurement(events[point['event'] - 1])
                value = dict(copy.deepcopy(version['result']))
                if 'timestamp' in original:
                    value['timestamp'] = point['timestamp']
                assert value == original
                rebuilt[point['event']] = value
        same_call = [measurement(e) for e in events if 'result' in e and e['tool'] == action['tool']
                     and e['arguments'] == action['arguments']]
        assert action['count'] == len(same_call)
    assert len(rebuilt) == sum('result' in e for e in events)


def test_repeated_identical_results_are_merged_and_changes_kept():
    reducer = StructuredState()
    reducer.render(raw(SYNTHETIC))
    [record] = reducer.memory.values()
    assert record['count'] == 4 and record['result_changed']
    latencies = [v['result']['result']['data']['latency_ms'] for v in record['measurements']]
    assert latencies == [5, 50, 5]  # a return to an earlier value is a new version


@pytest.mark.parametrize('events', HISTORIES)
def test_state_ignores_hidden_fields_and_future_events(events):
    prefix = raw(events[:len(events) // 2])
    poisoned = dict(prefix, ground_truth='FUTURE_SECRET', reward_breakdown={'secret': 999})
    assert StructuredState().render(prefix) == StructuredState().render(poisoned)
    reducer = StructuredState()
    first = reducer.render(prefix)
    snapshot = copy.deepcopy(first)
    reducer.render(raw(events))
    assert first == snapshot  # a returned state is not mutated by later updates
