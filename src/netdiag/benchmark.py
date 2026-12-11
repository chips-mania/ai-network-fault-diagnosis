"""Thin wrapper over the unmodified NetHeal benchmark.

The agent only sees the public task, hint, tool schemas and tool results.
Snapshots, ground truth and evaluator metrics never enter a model request.
"""
import json
import sys
from pathlib import Path

from . import config

if str(config.NETHEAL_DIR) not in sys.path:  # NetHeal is not packaged for pip
    sys.path.insert(0, str(config.NETHEAL_DIR))

from netheal.aaa.mcp_server import EpisodeRuntime, NetHealMCPServer  # noqa: E402
from netheal.evaluation.metrics import CompetitionEvaluator, EpisodeMetrics  # noqa: E402,F401
from netheal.evaluation.wrapper import MetricsCollectorWrapper  # noqa: E402
from netheal.scenario import create_env_from_snapshot, load_snapshot_episodes  # noqa: E402

TOOLS = ['list_actions', 'scan_network', 'discover_neighbors', 'ping', 'traceroute',
         'check_status', 'check_interfaces', 'submit_diagnosis']


def load_snapshots(directory: Path = config.SNAPSHOT_DIR) -> list:
    return load_snapshot_episodes(directory)


class Episode:
    """One NetHeal environment exposed through its MCP tool server."""

    def __init__(self, snapshot: dict):
        self.snapshot = snapshot
        self.env = create_env_from_snapshot(snapshot)
        self.wrapper = MetricsCollectorWrapper(self.env)
        obs, info = self.env.observation.to_dict(), self.env._get_info()
        self.wrapper._start_new_trace(obs, info, seed=snapshot.get('seed'),
                                      snapshot_id=snapshot['snapshot_id'])
        self.server = NetHealMCPServer(EpisodeRuntime(self.wrapper, obs, info))

    @property
    def hint(self):
        return self.env.user_hint

    @property
    def network_size(self) -> int:
        return len(self.env.network.get_all_devices())

    @property
    def fingerprint(self) -> str:
        return self.wrapper._trace.scenario_fingerprint

    async def tool_schemas(self) -> list:
        return [t.model_dump(mode='json') for t in await self.server._mcp.list_tools()]

    async def call(self, name: str, args: dict) -> dict:
        result = await self.server._mcp.call_tool(name, args)
        # FastMCP structured tools return (content, structuredContent) in MCP 1.x.
        if isinstance(result, tuple):
            if isinstance(result[1], dict):
                return result[1].get('result', result[1])
            result = result[0]
        if isinstance(result, dict):
            return result
        return json.loads(''.join(x.text for x in result if hasattr(x, 'text')))

    def metrics(self):
        """Official metrics; an unfinished episode is closed as truncated."""
        if self.wrapper.last_episode_metrics is None:
            runtime = self.server.runtime
            self.wrapper._finalize_trace(final_observation=runtime.observation,
                                         final_info=runtime.info, terminated=False, truncated=True)
        return self.wrapper.last_episode_metrics

    def close(self):
        self.env.close()
