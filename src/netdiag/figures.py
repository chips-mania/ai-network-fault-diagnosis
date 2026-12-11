"""Draw the README figures from the run records in experiments/.

`state_size` needs the per-request logs of the final run (requests.jsonl),
which are kept locally and not committed; `outcomes` needs only result.json
files and the Claude reference data. Each figure is written in a light and a
dark variant so the README can switch with the viewer's GitHub theme.
"""
import collections
import json
import statistics
from pathlib import Path

from . import config, reference
from .results_table import FINAL_RUN, case_results

ASSETS = config.ROOT / 'docs' / 'assets'

THEMES = {
    'light': {'surface': '#ffffff', 'text': '#191919', 'muted': '#666666', 'grid': '#e6e6e6',
              'ours': '#257de0', 'raw': '#f47230', 'rest': '#d4d4d4', 'on_rest': '#191919'},
    'dark': {'surface': '#0d1117', 'text': '#efefef', 'muted': '#9c9c9c', 'grid': '#30363d',
             'ours': '#338ced', 'raw': '#e76624', 'rest': '#3d444d', 'on_rest': '#efefef'},
}

# full 100-case runs, in the order they were made
OUTCOME_STAGES = [
    ('02_v2_candidate_actions', '02  candidate actions'),
    ('04_v4_tree_partition', '04  compress + split'),
    ('06_readable_input_full', '06  raw input (Claude format)'),
    ('07_context_safe_fallback', '07  raw, fallback on overflow'),
    (FINAL_RUN, '08  structured state'),
]
MIN_CASES_PER_POINT = 20


def _style(plt, theme):
    plt.rcParams.update({
        'font.family': 'DejaVu Sans', 'font.size': 11,
        'figure.facecolor': theme['surface'], 'axes.facecolor': theme['surface'],
        'savefig.facecolor': theme['surface'], 'axes.edgecolor': theme['grid'],
        'axes.labelcolor': theme['muted'], 'xtick.color': theme['muted'], 'ytick.color': theme['muted'],
        'text.color': theme['text'], 'axes.spines.top': False, 'axes.spines.right': False,
    })


def state_size_series(run_dir: Path = config.EXPERIMENTS_DIR / FINAL_RUN) -> dict:
    """Median and quartiles of state bytes by decision number, over all cases."""
    by_index = collections.defaultdict(lambda: ([], []))
    logs = sorted(run_dir.glob('episodes/*/requests.jsonl'))
    if not logs:
        raise FileNotFoundError(f'no requests.jsonl under {run_dir}; the full request logs are local only')
    for path in logs:
        with path.open(encoding='utf-8') as f:
            for i, line in enumerate(f, 1):
                row = json.loads(line)
                by_index[i][0].append(row['raw_history_state_bytes'] / 1000)
                by_index[i][1].append(row['structured_state_bytes'] / 1000)
    series = {'x': [], 'raw': [], 'structured': [], 'cases': len(logs)}
    for i in sorted(by_index):
        raw, structured = by_index[i]
        if len(raw) < MIN_CASES_PER_POINT:
            break
        series['x'].append(i)
        for key, values in (('raw', raw), ('structured', structured)):
            q1, median, q3 = statistics.quantiles(values, n=4, method='inclusive')
            series[key].append((q1, median, q3))
    return series


def draw_state_size(series: dict, theme: dict, path: Path):
    import matplotlib.pyplot as plt
    _style(plt, theme)
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    x = series['x']
    for key, color, label in (('raw', theme['raw'], 'Raw history (same trajectory)'),
                              ('structured', theme['ours'], 'Structured state (sent)')):
        q1, median, q3 = zip(*series[key])
        ax.fill_between(x, q1, q3, color=color, alpha=0.18, linewidth=0)
        ax.plot(x, median, color=color, linewidth=2, label=label)
        ax.annotate(f'{median[-1]:.0f} KB', (x[-1], median[-1]), xytext=(6, 0), textcoords='offset points',
                    va='center', color=theme['text'], fontsize=10)
    ax.set_xlabel('Decision number within a case')
    ax.set_ylabel('State size (KB)')
    ax.set_xlim(1, x[-1])
    ax.set_xticks([1, *range(5, x[-1] + 1, 5)])
    ax.set_ylim(0, None)
    ax.grid(axis='y', color=theme['grid'], linewidth=0.8)
    ax.legend(loc='upper left', frameon=False, labelcolor=theme['text'])
    ax.text(1.0, -0.2, f'Median and interquartile range over {series["cases"]} cases of run 08; '
            f'shown while at least {MIN_CASES_PER_POINT} cases are still running.',
            transform=ax.transAxes, ha='right', fontsize=8, color=theme['muted'])
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def outcome_rows() -> list:
    rows = []
    for folder, label in OUTCOME_STAGES:
        results = case_results(config.EXPERIMENTS_DIR / folder)
        correct = sum(r['metrics']['diagnosis_success'] for r in results)
        overflow = sum(r['status'] == 'Jev HTTP 400' for r in results)
        rows.append((label, correct, overflow, len(results) - correct - overflow))
    claude = reference.claude_results()['by_snapshot'].values()
    correct = sum(r['pass'] for r in claude)
    rows.append(('Claude (published)', correct, 0, len(claude) - correct))
    return rows


def draw_outcomes(rows: list, theme: dict, path: Path):
    import matplotlib.pyplot as plt
    _style(plt, theme)
    fig, ax = plt.subplots(figsize=(8, 3.9), dpi=150)
    segments = (('Correct', theme['ours'], 'white'),
                ('Stopped: input too long (HTTP 400)', theme['raw'], 'white'),
                ('Wrong or other', theme['rest'], theme['on_rest']))
    labelled = set()
    for y, (label, *values) in enumerate(reversed(rows)):
        left = 0
        for (name, color, ink), value in zip(segments, values):
            if value:
                ax.barh(y, value - 0.6, left=left + 0.3, height=0.62, color=color,
                        label=None if name in labelled else name)
                labelled.add(name)
                if value >= 6:
                    ax.text(left + 1.6, y, str(value), va='center', ha='left', color=ink, fontsize=10)
            left += value
    names = [label for label, *_ in reversed(rows)]
    ax.set_yticks(range(len(rows)), names)
    for tick in ax.get_yticklabels():
        if tick.get_text().startswith('08'):
            tick.set_fontweight('bold')
            tick.set_color(theme['text'])
    ax.axhline(0.5, color=theme['grid'], linewidth=1)
    ax.set_xlim(0, 100)
    ax.set_xlabel('Cases (out of 100)')
    ax.tick_params(axis='y', length=0)
    ax.spines['left'].set_visible(False)
    handles, labels = ax.get_legend_handles_labels()
    order = [labels.index(name) for name, *_ in segments if name in labels]
    ax.legend([handles[i] for i in order], [labels[i] for i in order], loc='lower center',
              bbox_to_anchor=(0.4, 1.0), ncol=3, frameon=False, fontsize=9, labelcolor=theme['text'])
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def write() -> list:
    ASSETS.mkdir(parents=True, exist_ok=True)
    written = []
    series = state_size_series()
    rows = outcome_rows()
    for name, theme in THEMES.items():
        for stem, draw, data in (('state-size', draw_state_size, series), ('outcomes', draw_outcomes, rows)):
            path = ASSETS / f'{stem}-{name}.png'
            draw(data, theme, path)
            written.append(path)
    return written
