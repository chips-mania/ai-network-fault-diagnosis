"""Task text given to the agent, and the original Claude agent policy."""
import ast
from functools import lru_cache

from . import config

TASK = ('Diagnose the network fault. The simulated network has an injected fault '
        '(device failure, link failure, misconfiguration, or performance degradation). '
        'Use the diagnostic tools to explore the network, identify the fault, '
        'and submit your diagnosis using the submit_diagnosis tool.')

OBJECTIVE = ('Identify the fault type and location within 100 tool calls. '
             'Call submit_diagnosis(fault_type, location) with your answer. '
             'Each tool call (except list_actions) consumes one step from your budget.')

# JEV answers typed choice questions instead of emitting native tool calls,
# so the original policy is adapted with this preamble.
ADAPTER = ('Follow the original agent task policy supplied in state. This interface returns a choice only; '
           'the original requirement to emit explanation text and native tool calls is replaced by the '
           'typed decision requested here. Select from all supplied options using the public observations. ')


@lru_cache(maxsize=1)
def claude_system_prompt() -> str:
    """SYSTEM_PROMPT of the agent used in the published Claude evaluation."""
    tree = ast.parse(config.CLAUDE_AGENT_SOURCE.read_text(encoding='utf-8'))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == 'SYSTEM_PROMPT' for t in node.targets):
            return ast.literal_eval(node.value)
    raise LookupError(f'SYSTEM_PROMPT not found in {config.CLAUDE_AGENT_SOURCE}')
