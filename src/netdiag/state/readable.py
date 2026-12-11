"""Readable state: the raw public history as plain JSON (comparison baseline).

Mirrors what the published Claude agent saw: full history, tool schemas,
the original system prompt and its first user message.
"""
import copy
import json

from .. import prompts


def simplify_schema(schema):
    """Drop schema `title` annotations; names, types and constraints remain."""
    if isinstance(schema, list):
        return [simplify_schema(v) for v in schema]
    if not isinstance(schema, dict):
        return schema
    return {k: simplify_schema(v) for k, v in schema.items() if k != 'title'}


class ReadableFormat:
    name = 'readable'

    def build(self, raw: dict) -> str:
        state = copy.deepcopy(raw)
        state['tool_schemas'] = [{'name': t['name'], 'description': t['description'],
                                  'inputSchema': simplify_schema(t['inputSchema'])}
                                 for t in raw['tool_schemas']]
        state['original_agent_system_prompt'] = prompts.claude_system_prompt()
        hint = f"**Hint/Context**: {raw['hint']}\n\n" if raw.get('hint') else ''
        state['initial_user_message'] = (
            hint + f"**Available Tools**: {', '.join(t['name'] for t in state['tool_schemas'])}\n\n"
            'Begin by exploring the environment and gathering information to complete the task.')
        return json.dumps(state, ensure_ascii=False, separators=(',', ':'))

    def encode_option(self, value) -> str:
        return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
