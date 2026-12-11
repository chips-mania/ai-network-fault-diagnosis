<div align="center">

# ai-network-fault-diagnosis

[![Python](https://img.shields.io/badge/python-3.13-3776AB)](https://www.python.org/downloads/release/python-3132/)
[![Benchmark](https://img.shields.io/badge/benchmark-NetHeal-0A7BBB)](https://github.com/cisco-ai-platform/netheal-ai-agent-benchmark)

시뮬레이션 네트워크에서 진단 도구를 골라 실행하고, 장애의 유형과 위치를 찾아내는 LLM 에이전트.<br>
쌓여 가는 도구 실행 기록을 구조화 상태로 정리해 입력 한도 초과를 없앴고, 원문 기록을 그대로 넣던 방식보다 정답을 36개에서 48개(100개 중)로 늘렸다.

[How it works](#how-it-works) · [Walkthrough](#walkthrough) · [Structured state](#structured-state) · [Results](#results) · [What didnt work](#what-didnt-work) · [Getting Started](#getting-started) · [Limitations](#limitations)

</div>

## Overview

| | |
|---|---|
| 기간 | 2026.10 (공식 벤치마크 실험 10.11 – 10.14) |
| 인원 | 1명 (개인 프로젝트) |
| 벤치마크 | [NetHeal](https://github.com/cisco-ai-platform/netheal-ai-agent-benchmark) 공식 평가 사례 100개. 장비 3~15대 네트워크에 장비 장애·링크 장애·설정 오류·성능 저하 중 하나가 주입되어 있다 |
| 모델 | TypeSafe [Jev](https://docs.typesafe.ai/models) (`jev-1.13.0`). 상태(state)와 질문을 받아 선택지 중 하나를 고르는 API 모델 |
| 비교 기준 | 같은 100개 사례에 대해 공개된 Claude 평가 결과 (66/100) |

## How it works

Jev는 함수 호출(tool calling)을 하지 않는다. 대신 "이 중 무엇을 고르겠는가"라는 선택형 질문에 답한다. 그래서 에이전트는 도구 하나를 실행할 때마다 질문을 두 번 던진다. 먼저 어떤 도구를 쓸지 묻고, 그다음 그 도구의 인자를 묻는다.

```mermaid
sequenceDiagram
    participant A as 에이전트 (netdiag)
    participant J as Jev API
    participant N as NetHeal 도구 서버

    A->>J: 상태 + "다음 도구는?" (8개 중 선택)
    J-->>A: ping
    A->>N: list_actions
    N-->>A: 지금 유효한 ping 인자 20개
    A->>J: 상태 + "ping 인자는?" (20개 중 선택)
    J-->>A: center → edge_0
    A->>N: ping(center, edge_0)
    N-->>A: latency 62.89 ms
    Note over A: 결과를 구조화 상태에 반영
```

인자 후보는 환경이 공개하는 유효 행동 목록에서 만든다. Jev의 선택지는 최대 255개이므로, 후보가 그보다 많으면 출발지를 먼저 고르게 한다. 장애를 제출할 때도 같은 방식으로 유형을 먼저 고른 뒤, 그 유형에 맞는 위치를 고른다.

실제 요청과 응답은 이렇게 생겼다. 아래 [Walkthrough](#walkthrough) 사례의 다섯 번째 요청이다 (`state`와 선택지 일부는 생략).

```jsonc
// 요청: POST https://api.typesafe.ai/v1/systemone
{
  "model": "jev-1.13.0",
  "state": "{\"device_state\":{...},\"diagnostic_evidence_and_action_memory\":[...],\"topology\":{...}, ...}",  // 5.3 KB
  "questions": {
    "decision": {
      "type": "choice",
      "instructions": "Follow the original agent task policy supplied in state. ... Select arguments for ping.",
      "criteria": {
        "c000": "{\"destination\":\"edge_0\",\"source\":\"center\"}",
        "c001": "{\"destination\":\"edge_1\",\"source\":\"center\"}",
        // ... c019까지 20개
      }
    }
  }
}

// 응답 (0.21초)
{
  "answers": {"decision": {"type": "choice", "choice": "c000", "confidence": 0.91,
                           "probabilities": {"c000": 0.91, "c001": 0.05, ...}}},
  "usage": {"input_tokens": 2321, "output_tokens": 220}
}
```

한 사례의 예산은 환경 100단계, 판단 100턴, 1,200초다. 요청에는 공개 과제, 힌트, 도구 정의, 도구 실행 결과만 들어간다. 정답, 평가 지표, 시뮬레이터 내부 상태는 넣지 않는다.

## Walkthrough

평가 사례 하나(`d9e247df`)를 처음부터 끝까지 따라가 본다. 장비 5대짜리 Star 네트워크이고, 사용자 힌트는 다음과 같다.

> *Everything on our internal tools is at a crawl; file shares and the intranet barely respond, but Google and email are fine.*

| 단계 | Jev의 선택 (확신도) | 관측 결과 |
|---:|---|---|
| 1 | `scan_network` (0.95) | 장비 5대 발견: center, edge_0 ~ edge_3 |
| 2 | `check_status` → center (0.96) | up |
| 3 | `ping` → center → edge_0 (0.91) | **62.89 ms**, 손실 0% |
| 4 | `traceroute` → center → edge_1 (0.52) | 3.2 ms |
| 5 | `check_interfaces` → center (0.69) | 4개 모두 up. 링크 지연은 edge_0만 **60.4 ms**, 나머지는 1.9 ~ 3.2 ms |
| 6 | `ping` → center → edge_0 (0.53) | **58.16 ms**, 손실 0% |
| 7 | `check_status` → edge_0 (0.69) | up |
| 8 | 제출: `performance_degradation` (0.89), `center->edge_0` (0.93) | **정답** |

center의 인터페이스 네 개 가운데 edge_0 쪽 링크만 지연이 20배 가까이 높다. 그런데 장비는 모두 살아 있고 패킷 손실도 없다. 끊긴 것이 아니라 느려진 것이므로, center와 edge_0 사이 링크의 성능 저하로 볼 수 있다. 이 사례는 8단계, Jev 요청 16번, 3.4초 만에 끝났다.

6단계에서 같은 ping을 다시 실행했더니 값이 바뀌었다. 구조화 상태는 이 두 측정을 버리지 않고 모두 보존한다. 다음 절에서 그 모습을 볼 수 있다.

## Structured state

도구 실행 결과를 그대로 이어 붙이면, 판단을 거듭할수록 입력이 계속 커진다. NetHeal의 결과 하나에는 15×15 발견 행렬, 장비 상태 행렬, 보상 내역까지 들어 있어서 ping 한 번에 약 3KB가 쌓인다. 실제로 원문 입력을 쓴 실행(06)에서는 100개 중 40개 사례가 입력 한도 초과(HTTP 400)로 중단됐다.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/state-size-dark.png">
  <img alt="판단 횟수에 따른 상태 크기. 원문 기록은 20번째 판단에서 중앙값 48KB까지 커지지만, 구조화 상태는 11KB에 머문다" src="docs/assets/state-size-light.png">
</picture>

최종 실행(08)의 요청마다, 같은 실행 경로를 원문으로 보냈을 때의 크기와 실제로 보낸 구조화 상태의 크기를 함께 기록했다. 20번째 판단에서 중앙값은 48KB 대 11KB다. 최대 입력은 13,200토큰이었고, 입력 한도 초과는 한 건도 없었다.

같은 ping 두 번이 각 방식에서 어떻게 보이는지 비교하면 차이가 분명하다.

<table>
<tr><th>원문 기록 (실행 1회당 약 3KB, 두 번이면 두 항목)</th><th>구조화 상태 (같은 도구·인자는 한 항목)</th></tr>
<tr><td>

```jsonc
{"tool": "ping",
 "arguments": {"source": "center",
               "destination": "edge_0"},
 "result": {
   "observation": {
     "discovery_matrix": [[0,1,1,1,1,0,...], ...],  // 15×15
     "device_status": [[0.0, ...], ...],            // 15×10
     "recent_diagnostics": [...],
     "episode_metadata": [...]},
   "reward": -0.1,
   "info": {
     "action_result": {"result": {"data": {
       "latency_ms": 62.89, "packet_loss": "0%", ...}}},
     "reward_breakdown": {...},
     "valid_actions": [...], ...}}}
// 6단계에서 같은 구조의 항목이 하나 더 쌓인다
```

</td><td>

```jsonc
{"tool": "ping",
 "arguments": {"source": "center",
               "destination": "edge_0"},
 "count": 2,
 "first_step": 3, "last_step": 6,
 "result_changed": true,
 "measurements": [
   {"observed_at": [{"step": 3, ...}],
    "result": {"data": {
      "latency_ms": 62.89,
      "packet_loss": "0%", ...}}},
   {"observed_at": [{"step": 6, ...}],
    "result": {"data": {
      "latency_ms": 58.16,
      "packet_loss": "0%", ...}}}]}
```

</td></tr>
</table>

정리 규칙은 세 가지다.

- **반복은 접고, 변화는 남긴다.** 같은 도구·인자로 같은 결과가 나오면 횟수와 관측 시점만 늘린다. 결과가 달라지면 새 측정으로 추가한다. 지연이 5 → 50 → 5ms로 바뀌었다면 세 측정이 모두 남는다.
- **관점별로 나눈다.** 장비 상태(`device_state`), 발견한 토폴로지와 그 변화(`topology`), 가장 최근 관측(`latest_observation`)을 따로 둔다.
- **판단은 모델에게 맡긴다.** 확인하지 않은 장비는 정상이 아니라 "알 수 없음"이다. 원인 추정이나 후보 우선순위처럼 모델 대신 판단하는 정보는 넣지 않는다.

이 규칙은 상태에 `"state_semantics": "Observed facts only. ... Unchecked device status is unknown. No fault inference."`로 명시되어 모델에게도 전달된다.

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/outcomes-dark.png">
  <img alt="100개 사례를 끝까지 평가한 단계별 결과. 08 구조화 상태가 48개로 가장 많이 맞혔고, 02와 06은 각각 39개, 40개 사례가 입력 초과로 중단됐다. 공개 Claude 결과는 66개" src="docs/assets/outcomes-light.png">
</picture>

- **정답 48/100.** 원문 입력(06)의 36개보다 12개 많다. 입력 초과로 중단된 사례는 40개에서 0개가 됐다.
- **입력 토큰 70.25% 감소.** 원문 입력 대비 총량이 22,906,175에서 6,814,878로 줄었다. 사례당 평균 처리 시간은 4.45초다.
- **성능 저하에 강하고, 장비·링크 장애에 약하다.** 성능 저하는 Claude보다 많이 맞혔지만(23 vs 17), 장비·링크 장애는 절반에 그쳤다(24 vs 49). 설정 오류는 양쪽 모두 거의 맞히지 못했다.

아래 표는 위 그래프와 시행착오 전체의 근거다. 단계 이름을 누르면 해당 실행 기록(사례별 결과, 도구 실행 기록, 실행 프로토콜)으로 이동한다.

<!-- RESULTS: BEGIN (auto-generated by `netdiag table`, do not edit) -->
| 단계 | 변경 내용 | 실행 사례 | 진단 성공 | 공식 가중 성공률 | 입력 초과 (HTTP 400) | 기타 중단 | API 요청 | 최대 입력 토큰 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| [01](experiments/01_v1_action_list_overflow/) | 매 요청에 전체 행동 목록과 관측 이력을 그대로 전달 | 8 | 0/8 | - | 8 | 0 | 38 | - |
| [02](experiments/02_v2_candidate_actions/) | 행동 목록은 인자 후보 생성에만 사용 | 100 | 34/100 | 25.31% | 39 | 0 | 1,571 | - |
| [03](experiments/03_v3_context_codec/) | 반복 관측을 무손실 압축하는 codec 도입 | 14 | 5/14 | - | 0 | 1 | 278 | - |
| [04](experiments/04_v4_tree_partition/) | 압축 후에도 길면 이력을 나눠 질문하고 점수를 가중 평균 | 100 | 42/100 | 35.59% | 0 | 0 | 2,916 | - |
| [05](experiments/05_readable_input_smoke/) | Claude와 같은 입력(원문 JSON, 원본 시스템 프롬프트)으로 1개 사례 확인 | 1 | 1/1 | - | 0 | 0 | 14 | - |
| [06](experiments/06_readable_input_full/) | 같은 입력으로 100개 사례 평가 (압축·분할 없음) | 100 | 36/100 | 26.69% | 40 | 0 | 1,701 | 32,984 |
| [07](experiments/07_context_safe_fallback/) | 원문 우선, 한도 초과 시 압축, 그래도 넘으면 분할 | 100 | 35/100 | 29.82% | 0 | 0 | 3,065 | - |
| [08](experiments/08_structured_state/) | 누적 관측을 구조화 상태로 변환해 한 번에 전달 | 100 | **48/100** | 43.48% | 0 | 0 | 1,946 | 13,200 |
| 기준 | Claude 공개 결과 (재실행하지 않음) | 100 | 66/100 | 65.04% | - | - | - | - |

| 실제 장애 유형 | 사례 수 | 구조화 상태 (08) | 공개 Claude |
|---|---:|---:|---:|
| 장비 장애 | 28 | 13 | 28 |
| 링크 장애 | 21 | 11 | 21 |
| 설정 오류 | 22 | 1 | 0 |
| 성능 저하 | 29 | 23 | 17 |
<!-- RESULTS: END -->

진단 성공은 장애 유형과 위치를 모두 맞힌 사례 수이며, 오류로 끝난 사례도 분모에 넣었다. 공식 가중 성공률은 NetHeal 평가기가 계산하는 장비 수 가중 지표로, 100개를 끝까지 평가한 단계에만 있다. 01과 03은 입력 문제로 도중에 멈춘 실행, 05는 1개 사례 확인용 실행이다.

## What didn't work

48개에 이르기까지 일곱 번의 실행이 있었다. 대부분은 입력 한도라는 같은 벽에 부딪힌 기록이다.

### 입력을 줄이고 쪼개 봤지만, 요청만 늘었다 (01 – 04)

첫 실행(01)은 매 요청에 전체 행동 목록과 관측 이력을 그대로 넣었고, 시작한 8개 사례가 모두 HTTP 400으로 끝났다. 행동 목록을 인자 후보 생성에만 쓰도록 바꾸자(02) 평가가 끝까지 돌았지만, 여전히 39개 사례가 도중에 끊겼다.

다음으로 반복 관측을 무손실 압축하는 codec을 만들었다(03). 그런데 `ping`처럼 인자 후보가 많은 질문에서는 후보 목록과 관측을 합친 크기가 직접 정한 로컬 한도를 넘었고, 14개 사례에서 실행을 멈췄다. 결국 압축한 뒤에도 길면 이력을 여러 조각으로 나눠 각각 묻고, 답의 확률을 조각 크기로 가중 평균했다(04).

입력 초과는 0건이 됐고 정답도 42개로 올랐다. 대신 요청이 2,916건으로 늘었고, 모델은 끝내 전체 이력을 한 번에 보지 못했다.

### 공정하게 비교하려 하자 다시 막혔다 (05 – 07)

04는 자체 압축 형식과 자체 지시문을 썼기 때문에 공개 Claude 결과와 나란히 놓기 어려웠다. 그래서 Claude 에이전트의 원본 시스템 프롬프트와 원문 JSON 이력을 그대로 넣는 방식으로 바꿨다(05, 06). 압축이 빠지자 입력은 최대 32,984토큰까지 커졌고, 40개 사례가 입력 초과로 중단됐다. 정답은 36개였다.

정말 한도 때문인지 확인하려고, 입력 초과가 났던 요청 두 개를 세 가지 표현으로 다시 보냈다.

| 입력 표현 | 사례 A | 사례 B |
|---|---:|---:|
| 당시 원문 (상태 약 42KB) | HTTP 400 | HTTP 400 |
| 도구 정의만 간소화한 원문 | 30,021토큰, 정상 | 29,648토큰, 정상 |
| 무손실 압축 | 6,451토큰, 정상 | 6,300토큰, 정상 |

도구 정의의 불필요한 필드만 걷어 내도 요청이 받아들여졌다. 직접 정한 24KB 로컬 한도가 실제 API 한도보다 훨씬 보수적이었고, 그동안 받아들여질 요청까지 쪼개고 있었던 것이다.

이를 반영해 원문을 먼저 보내고, 넘칠 때만 압축하고, 그래도 넘치면 분할하도록 바꿨다(07). 오류는 사라졌지만 정답은 35개로 제자리였고 요청은 3,065건으로 더 늘었다.

여기서 방향을 바꿨다. 한도를 피하는 요령으로는 정답이 오르지 않는다. 모델이 매번 전체 상황을 한 번에 볼 수 있도록, 입력 자체를 판단에 필요한 사실 위주로 다시 짜기로 했다. 그 결과가 [구조화 상태](#structured-state)(08)다.

### 그 밖에 확인한 것

- **정보 손실.** 보상, 반복 스냅샷, 해시 기반 배열은 버리므로 완전한 무손실은 아니다. 그래서 06의 100개 사례에 기록된 측정값 844개를 모두 구조화 상태에서 원래 값으로 복원할 수 있는지 확인했다. 정답 같은 숨은 필드나 아직 일어나지 않은 관측이 상태에 영향을 주지 않는다는 점도 테스트로 검증한다.
- **처리 시간.** 04 방식의 사례 하나(8.51초)를 분해하면 API 왕복이 73.66%, 압축·복원 검사가 16.60%, 시뮬레이터 실행은 0.17%였다. 압축·복원 검사는 판단 28회에 56회나 돌고 있었다. 구조화 상태에는 이 단계가 없고, 사례당 평균 처리 시간은 4.45초로 줄었다.
- **비교 조건.** 평가 사례 100개의 초기 시나리오 fingerprint가 Claude 공개 결과와 모두 일치하는지 실행 전에 확인한다(`netdiag preflight`). Claude 결과에 기록된 컨테이너 이미지를 받아, 원본 시스템 프롬프트가 이 저장소의 NetHeal 코드와 같은지도 대조했다([data/provenance/](data/provenance/)).
- **예비 실험 (00).** 공식 평가 전, 직접 만든 64개 사례로 GPT와 Jev를 비교했다. GPT가 더 정확했고, Jev가 더 빠르고 저렴했다. 입력과 선택 방식이 공식 평가와 달라 위 표에는 넣지 않았다([experiments/00_api_pilot/](experiments/00_api_pilot/)).

## Getting Started

Python 3.13과 Git이 필요하다. Windows 11에서 검증했다. 의존성은 실험 당시 버전을 `requirements.lock.txt`로 고정했다.

```bash
git clone --recursive https://github.com/chips-mania/ai-network-fault-diagnosis.git
cd ai-network-fault-diagnosis
py -3.13 -m venv .venv            # macOS/Linux: python3.13 -m venv .venv
.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.lock.txt
pip install -e . --no-deps
netdiag fetch-data
```

`netdiag fetch-data`는 평가 사례 100개와 Claude 공개 결과를 [리더보드 저장소](https://github.com/manikyabard/netheal-agentbeats-leaderboard)의 고정 커밋에서 받아, 실험 때 기록한 해시와 대조한다. 리더보드 저장소에 라이선스가 없어서 파일을 이 저장소에 직접 넣지 않았다.

API 키 없이 바로 확인할 수 있는 명령은 다음과 같다.

```console
$ netdiag preflight
{"snapshots": 100, "fingerprints_verified": 100}

$ netdiag table      # README 결과표를 실행 기록에서 다시 생성
$ pytest             # 리플레이 동등성, 상태 속성, 집계 재현 테스트
```

평가를 새로 돌리려면 TypeSafe API 키가 필요하다. 100개 사례에 약 $0.29가 든다 (기존 실행의 보고 토큰과 2026.10 기준 입력 100만 토큰당 $0.042로 추정).

```bash
copy .env.example .env                              # macOS/Linux: cp .env.example .env
# .env 파일의 TYPESAFE_API_KEY= 뒤에 키 입력
netdiag run --state structured --out runs/my_run    # 원문 입력 방식은 --state readable
netdiag summarize runs/my_run
```

실행을 시작하면 소스 해시를 `protocol.json`에 고정한다. 중단 후 다시 실행하면 끝난 사례를 건너뛰고, 소스가 바뀌었으면 이어서 실행하지 않는다.

README의 그래프는 `netdiag figures`로 다시 그린다. 상태 크기 그래프는 전체 요청 로그가 필요해서 로컬에서만 그릴 수 있다.

## Project Structure

```text
ai-network-fault-diagnosis/
├── src/netdiag/
│   ├── state/
│   │   ├── structured.py    # 구조화 상태 (최종 방식)
│   │   └── readable.py      # 원문 상태 (비교 기준)
│   ├── agent/
│   │   ├── client.py        # Jev 클라이언트, 선택형 질문 생성
│   │   └── loop.py          # 도구·인자 선택 루프
│   ├── benchmark.py         # NetHeal 환경과 도구 서버 연결
│   ├── reference.py         # 평가 사례·Claude 결과 다운로드와 해시 검증
│   ├── evaluation.py        # 공식 지표 집계, Claude와 사례별 비교
│   ├── runner.py            # 전체 평가 실행 (소스 해시 고정, 중단 후 이어하기)
│   ├── results_table.py     # README 결과표 생성
│   ├── figures.py           # README 그래프 생성
│   └── cli.py, config.py, prompts.py
├── tests/
├── experiments/
│   ├── 00_api_pilot/        # 공식 평가 전 GPT–Jev 예비 비교
│   ├── 01_… ~ 08_…/         # 단계별 실행 기록
│   ├── analysis/            # 입력 형식, 입력 초과 사례, 처리 시간 분석
│   └── legacy_scripts/      # 각 결과를 만든 당시 스크립트 (출처 기록용, 그대로 실행되지 않음)
├── docs/
│   ├── reports/             # 단계별 보고서
│   └── specs/               # 실행 명세
├── data/provenance/         # Claude 기준 결과의 출처 검증 기록
└── third_party/netheal/     # NetHeal (git submodule, Apache-2.0)
```

## Testing

```bash
pytest
```

핵심은 **리플레이 동등성 테스트**다. 기록된 도구 결과와 Jev 응답을 순서대로 돌려주면서, 이 패키지가 만드는 요청이 실험 당시 실제로 보낸 요청과 바이트 단위로 같은지 비교한다. 도구 선택 순서, 인자 후보, 종료 상태(완료 또는 HTTP 400)까지 일치해야 통과한다. README의 결과는 이 패키지로 다시 돌린 것이 아니라, 이 테스트로 같은 요청을 만든다는 것을 보인 것이다.

- 저장소에는 두 방식 각각 사례 1개 분량의 로그가 들어 있다. 전체 요청 로그(약 530MB)가 `experiments/`에 있으면 200개 사례, 요청 3,647건을 모두 재현한다.
- 그 밖에 구조화 상태의 속성(측정값 복원, 반복·변경 처리, 숨은 필드와 미래 관측에 대한 독립성), 실행 기록으로부터의 공식 지표 재계산, 실제 NetHeal 환경의 도구 정의와 fingerprint 일치를 확인한다. 뒤의 두 가지는 `netdiag fetch-data`가 필요하다.

## Limitations

- **통제된 모델 비교가 아니다.** Claude는 다시 실행하지 않고 공개 결과를 썼다. Claude는 대화 이력과 native tool calling을, Jev는 상태와 선택형 질문을 썼으므로 입력 조건이 다르다. Claude의 원본 대화 로그는 GitHub Actions 보관 기간이 지나 확보하지 못했고, 사례별 정답 여부만 비교했다.
- **같은 100개 사례를 반복 사용했다.** 모든 단계를 같은 사례로 평가했으므로, 처음 보는 사례에 대한 일반화 성능은 검증하지 않았다.
- **장비·링크 장애에 약하다.** 49개 중 24개만 맞혔다. 설정 오류는 22개 중 1개다.
