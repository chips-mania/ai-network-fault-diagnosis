"""Fixed evaluation settings and repository paths."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# JEV API
MODEL = 'jev-1.13.0'
API_URL = 'https://api.typesafe.ai/v1/systemone'
API_KEY_ENV = 'TYPESAFE_API_KEY'
REQUEST_TIMEOUT_SECONDS = 120
MAX_OPTIONS = 255  # JEV choice questions accept at most 255 criteria

# Episode budget (same as the published Claude evaluation)
MAX_ENVIRONMENT_STEPS = 100
MAX_SOLVER_TURNS = 100
EPISODE_SECONDS = 1200

# Third-party benchmark (git submodule, Apache-2.0)
NETHEAL_DIR = ROOT / 'third_party' / 'netheal'
CLAUDE_AGENT_SOURCE = NETHEAL_DIR / 'netheal' / 'aaa' / 'gpt_agent.py'

# Reference data fetched by `netdiag fetch-data` (not redistributed)
REFERENCE_DIR = ROOT / 'data' / 'reference'
SNAPSHOT_DIR = REFERENCE_DIR / 'snapshots'
CLAUDE_RESULTS = REFERENCE_DIR / 'claude_results.json'

EXPERIMENTS_DIR = ROOT / 'experiments'
