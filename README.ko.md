# gostack

[English](README.md)

토큰을 적게 쓰는 Claude Code용 검증 stack입니다.

gostack은 [pstack](https://github.com/cursor/plugins/tree/main/pstack)의 철학을 잇습니다. AI 결과물을 믿을 수 있도록 검증하는 대신, 사람의 개입을 줄이고 자율적으로 작업을 수행합니다. 하지만 pstack의 구조(3-모델 검토 panel, 같은 일의 병렬 후보, 대부분 역할의 높은 reasoning effort)는 토큰 한도를 빠르게 소진합니다. gostack은 토큰이 늘 부족한 대부분의 개발자를 위한 pstack입니다. 검증 루프는 유지하고, 판단이 필요한 곳 위주로 토큰을 사용합니다.

## 설치

```bash
/plugin marketplace add hedone21/gostack
/plugin install gostack@gostack
```

주 세션은 Sonnet, medium effort로 실행합니다(`/model sonnet`). 무거운 판단은 역할 에이전트가 합니다.

## 사용

```
/gostack:go <작업>
```

`go`는 목표를 다시 말하고, 요청에 빠진 의도가 있으면 작업 전에 질문 카드로 묻습니다. 그다음 흐름을 고르고 역할 에이전트를 보냅니다. 방향이 합의되면 되돌릴 수 있는 세부 사항은 [principle.md](principle.md)에 따라 스스로 정합니다.

```
/gostack:audit [세션 id]
```

`audit`는 이 프로젝트의 가장 최근 세션(또는 id로 지정한 세션)에 대해 짧은 보고를 출력합니다: 역할별 토큰, `n/a`로 표시한 흐름 단계, 리뷰 판정. 스크립트가 transcript를 읽으므로 토큰을 거의 쓰지 않습니다. Claude Code는 세션이 끝날 때만 비용을 기록합니다. 진행 중인 세션에서는 토큰만 나옵니다.

이제 글에 `git push`가 있는 Bash 명령은 먼저 사용자에게 묻습니다. 그래서 headless(대화 화면이 없는) `claude -p` 실행은 이 방법으로 push할 수 없습니다. hook(도구 실행 전에 도는 스크립트)은 명령 글을 실행하지 않습니다. 글을 `;`, `&`, `|`, 줄바꿈에서 나누고, 한 조각에 단어 `git`과 그 뒤의 단어 `push`가 있거나 글에 `git-push`나 `send-pack`이 있으면 묻습니다(`git stash push`는 세지 않습니다). 그래서 `git commit -m "push the fix"`, `echo git push`, here-document 안의 메모처럼 push를 말하기만 하는 글에도 묻습니다. script나 make·npm target 안의 push, alias나 함수(`git pp`, `git -c alias.p=push p`), 다른 프로그램(`gh repo create --push`), 다른 조각에 나뉜 `git`과 `push`(`c=push; git $c`, `git -C 'a; b' push`), shell이 만드는 push 단어(`"pu"sh`, `pu\sh`), Bash가 아닌 도구의 명령은 보지 못합니다.

## 역할

| 에이전트 | 기본값 | 하는 일 |
|---|---|---|
| designer (설계자) | opus, high | 데이터 구조, 인터페이스, 테스트 계획. fable은 opus가 두 번 실패하거나 사용자가 요청할 때만. |
| implementer (구현자) | sonnet, medium | TDD: 실패하는 테스트 먼저, 그다음 최소 변경. |
| experimenter (실험가) | sonnet, medium | 실험 스크립트, smoke 테스트, 결과 parser, 공개 점수와 비교. 지표나 방법을 직접 구현하거나 공개 설정을 세부까지 맞춰야 하면 high. |
| analyst (분석가) | sonnet, high | 원인 모르는 문제를 가설과 증거로 추적. opus, fable 순으로 올림. |
| reviewer (검토자) | opus, high | 엄격한 검토. 위험 영역이나 설계는 xhigh. 실행으로 증명된 문제만 남김. 작은 diff에 강한 오라클이 있고, 위험 영역도 설계도 아니면 sonnet(high). |
| aggregator (취합가) | sonnet, medium | 병렬 결과를 모아 검증. 코드 통합이나 충돌 판단은 opus(high). |

## 흐름

| 흐름 | 파일 |
|---|---|
| 기능 구현 (새 기능, 또는 다른 프로그램의 기능) | [feature](skills/go/flows/feature.md) |
| 동작은 두고 구조만 변경 | [refactor](skills/go/flows/refactor.md) |
| 버그나 낮은 수치의 원인 찾기와 수정 | [diagnose](skills/go/flows/diagnose.md) |
| 실험 (새 run, 또는 저장된 결과의 재생) | [experiment](skills/go/flows/experiment.md) |
| 질문에 답하기 (논문, 코드, 문서 조사) | [investigate](skills/go/flows/investigate.md) |
| 증거로 문서 쓰기 (논문, 보고서, 심사 답변) | [write](skills/go/flows/write.md) |
| 보여 줄 문서 만들기 (슬라이드, HTML 페이지) | [make-doc](skills/go/flows/make-doc.md) |

`tdd`, `review`, `root-cause`, `experiment`, `swarm` skill은 흐름이 부르는 단계입니다. 직접 불러도 됩니다.

experiment · feature · refactor · diagnose · write · investigate 흐름은 마지막에 `agy`로 Gemini 4 Neon 검토를 한 번 합니다(`gemini-review` skill). investigate에서는 Gemini가 답변 초안과 그 답변이 인용한 로컬 파일(프로젝트 밖 파일 포함)을 읽습니다. Claude 검토자가 각 지적을 실행으로 증명합니다. `agy`에 닿지 못하면 보고에 그렇게 적습니다.

`watch` skill은 오래 도는 작업(background, 프로젝트 launcher, 원격)을 지켜보고, 성공 · 실패 · 멈춤을 대화에 알립니다.

`verify-notes` skill은 검증 방법(기기 id, doctor 명령, 실행 명령)에 대해 실행으로 확인한 짧은 메모를 `.gostack/verify/`에 남깁니다. 그래서 재시도할 때 다시 찾지 않고 메모를 읽습니다. 메모는 검증을 실행하는 단계(flow, `experiment` · `review` skill, implementer · experimenter agent)가 읽습니다. 일반 대화에서 메인 세션이 직접 점검하면 읽지 않습니다(인수 시험, 2026-12-02). lint는 크기와 형식만 검사하고 비밀값은 검사하지 않으므로, 비밀값을 적지 마세요.

## 토큰을 줄이는 방법

- 대부분의 일은 Sonnet이 합니다. Opus와 Fable은 판단하는 지점에서만 씁니다.
- 같은 일의 병렬 후보는 없습니다.
- 기계적 검사(테스트, lint, 범위)는 모델이 아니라 스크립트로 합니다.
- 하위 에이전트는 파일 경로를 받고 짧은 요약을 돌려줍니다. 자세한 내용은 `/tmp`의 notes 폴더에 쓰고, 작업이 끝나면 `summary*` 파일만 남깁니다.
- 첫 재시도는 같은 에이전트를 이어서 씁니다. 그래서 모든 것을 다시 읽지 않습니다. 모델은 두 번째 실패 뒤에만 올립니다.

## 개발

```bash
tests/check.sh
```

## 감사의 말

gostack은 [pstack](https://github.com/cursor/plugins/tree/main/pstack)(MIT License, Copyright (c) 2026 Lauren Tan)에서 영감을 받았습니다. 일부 규칙은 pstack에서 가져와 고쳤습니다.

## 라이선스

MIT
