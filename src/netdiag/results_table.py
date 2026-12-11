"""Generate RESULTS.md from the run records in experiments/.

Every number comes from the files in each run folder: per-case result.json,
and summary.json where the run stored API usage. Nothing is typed by hand.
"""
import collections
from pathlib import Path

from . import config, reference
from .evaluation import read_json

# (folder, what changed) in the order the experiments were run
STAGES = [
    ('01_v1_action_list_overflow', '매 요청에 전체 행동 목록과 관측 이력을 그대로 전달'),
    ('02_v2_candidate_actions', '행동 목록은 인자 후보 생성에만 사용'),
    ('03_v3_context_codec', '반복 관측을 무손실 압축하는 codec 도입'),
    ('04_v4_tree_partition', '압축 후에도 길면 이력을 나눠 질문하고 점수를 가중 평균'),
    ('05_readable_input_smoke', 'Claude와 같은 입력(원문 JSON, 원본 시스템 프롬프트)으로 1개 사례 확인'),
    ('06_readable_input_full', '같은 입력으로 100개 사례 평가 (압축·분할 없음)'),
    ('07_context_safe_fallback', '원문 우선, 한도 초과 시 압축, 그래도 넘으면 분할'),
    ('08_structured_state', '누적 관측을 구조화 상태로 변환해 한 번에 전달'),
]
HEADER = ('| 단계 | 변경 내용 | 실행 사례 | 진단 성공 | 공식 가중 성공률 | 입력 초과 (HTTP 400) '
          '| 기타 중단 | API 요청 | 최대 입력 토큰 |\n'
          '|---|---|---:|---:|---:|---:|---:|---:|---:|')


def case_results(run_dir: Path) -> list:
    paths = sorted(run_dir.glob('episodes/*/result.json')) + sorted(run_dir.glob('episode/result.json'))
    return [read_json(p) for p in paths]


def stage_row(folder: str, change: str) -> str:
    run_dir = config.EXPERIMENTS_DIR / folder
    rows = case_results(run_dir)
    statuses = collections.Counter(r['status'] for r in rows)
    success = sum(r['metrics']['diagnosis_success'] for r in rows)
    rejected = statuses.get('Jev HTTP 400', 0)
    other = len(rows) - statuses.get('completed', 0) - rejected
    summary = read_json(run_dir / 'summary.json') if (run_dir / 'summary.json').exists() else {}
    official = summary.get('official_summary', {}).get('diagnosis_success_rate')
    tokens = (summary.get('usage') or {}).get('max_reported_input_tokens')
    name = folder.split('_', 1)[0]
    return (f'| [{name}](experiments/{folder}/) | {change} | {len(rows)} | {success}/{len(rows)} '
            f'| {f"{official:.2%}" if official is not None else "-"} | {rejected} | {other} '
            f'| {sum(r.get("model_requests", 0) for r in rows):,} | {f"{tokens:,}" if tokens else "-"} |')


def claude_row() -> str:
    claude = reference.claude_results()
    rows = claude['by_snapshot'].values()
    rate = claude['summary']['episodes']['diagnosis_success_rate']
    return (f'| 기준 | Claude 공개 결과 (재실행하지 않음) | {len(rows)} '
            f'| {sum(r["pass"] for r in rows)}/{len(rows)} | {rate:.2%} | - | - | - | - |')


def render() -> str:
    lines = [stage_row(folder, change) for folder, change in STAGES]
    return f'''# Results

`netdiag table`로 생성한 파일입니다. 모든 수치는 `experiments/` 실행 기록에서 계산합니다.

{HEADER}
{chr(10).join(lines)}
{claude_row()}

- 진단 성공: 장애 유형과 위치를 모두 맞힌 사례 수입니다. 오류로 끝난 사례도 분모에 포함합니다.
- 공식 가중 성공률: NetHeal 평가기가 계산하는 장비 수 가중 성공률입니다. 100개 사례를 끝까지 평가한 단계만 표시합니다.
- 01과 03은 입력 한도 문제로 중간에 중단한 실행이고, 05는 1개 사례 확인 실행입니다.
- 최대 입력 토큰은 사용량을 요약 파일에 기록한 단계만 표시합니다.
- Claude는 원래 대화 이력과 native tool calling을 사용했으므로, 입력 조건을 통제한 모델 간 비교가 아닙니다.
'''


def write(path: Path = config.ROOT / 'RESULTS.md') -> Path:
    path.write_text(render(), encoding='utf-8')
    return path
