# ai-network-fault-diagnosis

시뮬레이션 네트워크에서 진단 도구를 직접 골라 실행하고, 장애의 유형과 위치를 찾아내는 LLM 에이전트입니다. 누적 관측을 구조화 상태로 바꿔 입력 한도 초과 문제를 없앴고, 같은 모델의 원문 입력 방식보다 정답률을 36%에서 48%로 높였습니다.

![에이전트가 검사 결과를 바탕으로 장애 위치와 유형을 선택하는 구조](docs/assets/jev-network-diagnosis.png)

*개념 예시입니다. 실제 실행 기록이 아니며, 정답은 에이전트에 제공하지 않습니다.*

## Overview

- 기간: 2026.10 (공식 벤치마크 실험 2026.10.11 – 10.14)
- 인원: 1명 (개인 프로젝트)
- 벤치마크: [NetHeal](https://github.com/cisco-ai-platform/netheal-ai-agent-benchmark) 공식 평가 사례 100개. 공개된 Claude 평가 결과와 같은 초기 사례로 비교했습니다.
- 모델: TypeSafe의 [Jev](https://docs.typesafe.ai/models) (`jev-1.13.0`). 긴 상태(state)와 질문을 받아 답하는 API 모델이며, 이 프로젝트에서는 선택형(choice) 질문을 사용했습니다.

에이전트는 매 턴마다 Jev에게 "다음에 실행할 도구"를 묻고, 이어서 "그 도구의 인자"를 묻습니다. 선택지는 환경이 공개하는 유효 행동 목록에서 만듭니다. 도구를 실행한 결과는 상태에 누적되고, 충분히 조사했다고 판단하면 장애 유형과 위치를 골라 제출합니다.

## Results

| 방식 | 진단 성공 | 공식 가중 성공률 | API 요청 | 최대 입력 토큰 | 입력 초과 오류 |
|---|---:|---:|---:|---:|---:|
| 원문 입력 (Claude와 같은 형식) | 36/100 | 26.69% | 1,701 | 32,984 | 40건 |
| **구조화 상태 (최종)** | **48/100** | **43.48%** | **1,946** | **13,200** | **0건** |
| 참고: 공개 Claude 결과 | 66/100 | 65.04% | - | - | - |

- 입력 토큰 총량이 원문 입력 대비 70.25% 줄었습니다 (22,906,175 → 6,814,878).
- 장애 유형별로는 성능 저하 장애에서 Claude보다 높았고 (23/29 vs 17/29), 장비·링크 장애는 낮았습니다 (24/49 vs 49/49).
- Claude는 다시 실행하지 않고 공개 결과를 사용했습니다. Claude는 대화 이력과 native tool calling을 사용했으므로 입력 조건을 통제한 모델 비교는 아닙니다.

8단계 시행착오 전체의 결과는 [RESULTS.md](RESULTS.md)에 있습니다. 모든 수치는 `experiments/`의 실행 기록에서 생성합니다.

## Tech Stack

- Language: Python 3.13
- Model API: Jev (`httpx` 비동기 클라이언트)
- Environment: NetHeal (gymnasium 기반 네트워크 시뮬레이터, MCP 도구 서버)
- Test: pytest

## Getting Started

### Prerequisites

- Python 3.13
- Git (평가 사례 다운로드에 사용)
- 평가를 새로 실행할 경우에만 TypeSafe API 키

### Installation

```bash
git clone --recursive https://github.com/chips-mania/ai-network-fault-diagnosis.git
cd ai-network-fault-diagnosis
py -3.13 -m venv .venv            # macOS/Linux: python3.13 -m venv .venv
.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.lock.txt
pip install -e . --no-deps
netdiag fetch-data                # 평가 사례 100개와 Claude 결과를 고정 커밋에서 받고 해시 검증
```

### Run

```bash
netdiag preflight                 # 100개 사례가 Claude 평가와 같은 시나리오인지 확인 (API 호출 없음)
pytest                            # 동등성·상태·집계 테스트 (API 호출 없음)
netdiag table                     # RESULTS.md 재생성
```

평가를 새로 실행하려면 `.env.example`을 `.env`로 복사해 API 키를 넣고 실행합니다. 유료 API를 호출하며, 기존 실행의 보고 토큰 기준으로 100개 사례에 약 $0.29가 듭니다 (입력 100만 토큰당 $0.042 기준 추정).

```bash
netdiag run --state structured --out runs/my_run
```

공개 저장소의 결과는 이 패키지로 다시 실행한 결과가 아닙니다. 대신 기록된 요청 1,946건을 이 패키지로 재현했을 때 바이트 단위로 같은 요청이 만들어지는지 테스트로 검증했습니다 ([Testing](#testing)).

## Project Structure

```text
ai-network-fault-diagnosis/
├── src/netdiag/
│   ├── state/           # 구조화 상태(최종)와 원문 상태(비교 기준)
│   ├── agent/           # Jev 클라이언트, 도구·인자 선택 루프
│   ├── benchmark.py     # NetHeal 환경과 도구 서버 연결
│   ├── reference.py     # 평가 사례·Claude 결과 다운로드와 해시 검증
│   ├── evaluation.py    # 공식 지표 집계, Claude와 사례별 비교
│   ├── runner.py        # 전체 평가 실행 (소스 해시 고정, 중단 후 이어하기)
│   └── cli.py
├── tests/               # 리플레이 동등성, 상태 속성, 집계 재현
├── experiments/         # 단계별 실행 기록과 당시 스크립트
├── docs/                # 단계별 보고서, 실행 명세, 비교 논문 초안
├── data/provenance/     # Claude 기준 결과의 출처 검증 기록
└── third_party/netheal/ # NetHeal (git submodule, Apache-2.0)
```

에이전트에게는 공개 과제, 힌트, 도구 정의, 도구 실행 결과만 전달합니다. 정답, 평가 지표, 시뮬레이터 내부 상태는 요청에 들어가지 않습니다.

## Troubleshooting & Decisions

- **문제: 관측이 쌓이면서 입력 한도를 넘었습니다.**
  - 원인: 매 요청에 전체 행동 목록과 관측 이력을 그대로 넣었습니다. 첫 실행(v1)은 8개 사례가 모두 HTTP 400으로 끝났습니다.
  - 해결: 행동 목록은 인자 후보로만 쓰고(v2, 39건 초과), 반복 관측을 압축하고(v3), 그래도 길면 이력을 나눠 질문했습니다(v4).
  - 결과: v4에서 입력 초과는 0건이 됐지만, 요청 수가 2,916건으로 늘었고 조각별 답의 점수를 평균하는 방식이 남았습니다.

- **문제: 공정한 비교를 위해 Claude와 같은 입력으로 바꾸자 정답률이 떨어졌습니다.**
  - 원인: Claude와 같은 원문 이력과 시스템 프롬프트를 쓰자 v4의 압축이 빠져서 입력이 다시 커졌습니다 (최대 32,984토큰, 100개 중 40개 사례 HTTP 400).
  - 시도: 한도를 넘을 때만 압축·분할하도록 바꿨습니다. 오류는 0건이 됐지만 35/100으로 오르지 않았고, 요청은 3,065건으로 늘었습니다.
  - 판단: 입력을 나누면 모델이 전체 상황을 한 번에 보지 못합니다. 나누는 대신 입력 자체를 줄이기로 했습니다.

- **해결: 누적 관측을 구조화 상태로 바꿨습니다.**
  - 같은 도구 호출의 같은 결과는 횟수와 관측 시점만 남기고 합칩니다. 결과가 바뀌면 새 버전으로 모두 보존합니다. 확인하지 않은 장비는 정상이 아니라 "알 수 없음"으로 둡니다.
  - 결과: 질문마다 전체 상태를 한 번에 보내면서도 입력 초과 0건, 최대 13,200토큰, 48/100을 기록했습니다.

- **결정: 상태가 정보를 잃지 않는지 검증했습니다.**
  - 보상, 반복 스냅샷, 해시 배열을 버리므로 완전한 무손실은 아닙니다. 대신 100개 사례의 측정값 844개를 상태에서 원래 값으로 복원할 수 있는지, 미래 관측이나 숨은 필드가 상태에 영향을 주지 않는지 테스트로 확인합니다.

단계별 상세 기록은 [docs/reports/](docs/reports/)에 있습니다.

## Testing

```bash
pytest
```

- 리플레이 동등성: 기록된 도구 결과와 Jev 응답을 순서대로 돌려주면서, 이 패키지가 만드는 요청이 실험 때 보낸 요청과 바이트 단위로 같은지 확인합니다. 저장소에는 사례 1개 분량의 로그가 들어 있습니다. 전체 요청 로그(약 530MB)가 `experiments/`에 있으면 200개 사례를 모두 재현합니다.
- 상태 속성: 측정값 복원, 반복·변경 처리, 미래 관측과 숨은 필드에 대한 독립성
- 집계 재현: 각 실행의 사례별 결과로 공식 지표를 다시 계산해 저장된 값과 비교 (`netdiag fetch-data` 필요)

`experiments/legacy_scripts/`의 스크립트는 각 결과를 만든 당시 코드입니다. 옛 디렉터리 경로를 기준으로 작성되어 그대로 실행되지는 않습니다.
