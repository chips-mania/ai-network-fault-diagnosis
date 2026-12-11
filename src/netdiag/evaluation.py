"""Aggregate a run: official NetHeal metrics, pairing with Claude, API usage."""
import collections
import json
import statistics
from pathlib import Path

from .benchmark import CompetitionEvaluator, EpisodeMetrics


def read_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def episode_results(run_dir: Path) -> list:
    return [read_json(p) for p in sorted((run_dir / 'episodes').glob('*/result.json'))]


def paired_outcome(jev_success: bool, claude_success: bool) -> str:
    if jev_success and claude_success:
        return 'both'
    if jev_success:
        return 'jev_only'
    return 'claude_only' if claude_success else 'neither'


def summarize(rows: list, claude: dict) -> dict:
    evaluator = CompetitionEvaluator()
    pairs = collections.Counter()
    for row in rows:
        metrics = row['metrics']
        reference = claude[row['snapshot_id']]
        assert metrics['scenario_fingerprint'] == reference['scenario_fingerprint']
        evaluator.add_episode_metrics(EpisodeMetrics(**metrics))
        pairs[paired_outcome(metrics['diagnosis_success'], reference['pass'])] += 1
    return {'status': 'completed' if len(rows) == len(claude) else 'running',
            'evaluated': len(rows), 'total': len(claude),
            'success': sum(r['metrics']['diagnosis_success'] for r in rows),
            'statuses': dict(collections.Counter(r['status'] for r in rows)),
            'paired_published_claude': dict(pairs),
            'official_summary': evaluator.compute_summary(), 'episodes': rows}


def usage(run_dir: Path, rows: list) -> dict:
    """API usage from the raw request logs (kept locally, not in the repository)."""
    records = [json.loads(line) for p in sorted((run_dir / 'episodes').glob('*/requests.jsonl'))
               for line in p.read_text(encoding='utf-8').splitlines()]
    if not records:
        return {}
    tokens = [(r.get('response') or {}).get('usage', {}).get('input_tokens', 0) for r in records]
    return {'requests': len(records), 'reported_input_tokens': sum(tokens),
            'max_reported_input_tokens': max(tokens),
            'http_statuses': dict(collections.Counter(r['status'] for r in records)),
            'api_seconds': sum(r['seconds'] for r in records),
            'mean_episode_seconds': statistics.mean(r['seconds'] for r in rows)}
