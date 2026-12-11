"""Diagnosis loop: pick a tool, pick its arguments, run it, repeat until submit."""
from pathlib import Path

from .. import config, prompts
from ..benchmark import TOOLS
from .client import JevHTTPError, append_jsonl

NO_ARGUMENT_TOOLS = ('scan_network', 'list_actions')


def tool_of(action: dict) -> str:
    return 'submit_diagnosis' if action['category'] == 'diagnosis' else action['action_type']


def unique(values) -> list:
    return list(dict.fromkeys(values))


async def run_episode(tools, decider, *, hint, network_size: int, tool_schemas: list,
                      log_dir: Path) -> str:
    """Run one episode and return its status.

    `tools` exposes `call(name, args)`; `decider` exposes `choose(state, purpose, options)`.
    Argument candidates come from list_actions at selection time and are logged
    to helpers.jsonl, not appended to the history the model sees.
    """
    history = []
    state = {'task_description': prompts.TASK, 'objective': prompts.OBJECTIVE, 'hint': hint,
             'network_size': network_size, 'max_steps': config.MAX_ENVIRONMENT_STEPS,
             'tool_schemas': tool_schemas, 'history': history}
    status = 'turn_limit'
    try:
        for turn in range(config.MAX_SOLVER_TURNS):
            state['solver_turn'] = turn
            tool = await decider.choose(state, 'Select the next tool.', TOOLS)
            args = {}
            if tool not in NO_ARGUMENT_TOOLS:
                public = await tools.call('list_actions', {})
                append_jsonl(log_dir / 'helpers.jsonl',
                             {'tool': 'list_actions', 'arguments': {}, 'result': public, 'turn': turn})
                candidates = [a for a in public['valid_actions'] if tool_of(a) == tool]
                if not candidates:
                    history.append({'adapter_notice': 'No currently valid arguments for ' + tool})
                    continue
                args = await choose_arguments(decider, state, tool, candidates)
            result = await tools.call(tool, args)
            history.append({'tool': tool, 'arguments': args, 'result': result})
            append_jsonl(log_dir / 'tools.jsonl', history[-1])
            if result.get('terminated') or result.get('truncated'):
                status = 'completed' if result.get('terminated') else 'step_limit'
                break
    except JevHTTPError as error:
        status = str(error)
    except Exception as error:  # message is not stored: it may contain request details
        status = 'error_' + type(error).__name__
    return status


async def choose_arguments(decider, state, tool, candidates) -> dict:
    if tool == 'submit_diagnosis':
        fault_type = await decider.choose(state, 'Select fault_type for submit_diagnosis.',
                                          unique(a['action_type'] for a in candidates))
        location = await decider.choose(
            state, 'Select location for predicted fault_type ' + fault_type + '.',
            unique(a['parameters']['location'] for a in candidates if a['action_type'] == fault_type))
        return {'fault_type': fault_type, 'location': location}
    options = [a['parameters'] for a in candidates]
    if len(options) > config.MAX_OPTIONS:  # too many pairs: pick the source first
        source = await decider.choose(state, 'Select source for ' + tool + '.',
                                      unique(o['source'] for o in options))
        options = [o for o in options if o['source'] == source]
    return await decider.choose(state, 'Select arguments for ' + tool + '.', options)
