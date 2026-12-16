# gostack

[English](README.md)

Claude Code용 작은 검증 stack입니다. 한 세션이 만들고, 독립된 검토자가 한 번 검토합니다.

gostack은 [pstack](https://github.com/cursor/plugins/tree/main/pstack)의 철학을 잇습니다. AI 결과물을 믿을 수 있도록 검증하고, 그 대신 사람의 개입을 줄입니다. 이 일을 되도록 짧은 대기 시간과 적은 토큰으로 합니다.

## 설치

```bash
/plugin marketplace add hedone21/gostack
/plugin install gostack@gostack
```

주 세션이 일을 직접 합니다. 그래서 주 세션의 모델이 속도와 비용 대부분을 정합니다. 대부분의 작업은 `/model sonnet`으로 충분합니다.

## 사용

```
/gostack:go <작업>
```

1. **의도 맞추기.** 목표, 끝나는 조건, 요청에 빠진 것을 적습니다. 빠진 것이 있으면 일을 시작하기 전에 질문 카드로 묻습니다.
2. **만들기.** 주 세션이 테스트부터 쓰고 직접 만듭니다. 서로 상관없는 일은 동시에 시작하고, 작업이 도는 동안 다른 일을 합니다.
3. **검토.** 새 검토자(opus, high)와 Gemini 4 Neon(`agy` 사용)이 끝난 결과를 동시에 검토합니다. 실행이나 출처로 증명된 지적만 인정합니다. 주 세션이 증명된 지적을 한 번에 모두 고칩니다. 로직, 수치, 주장이 바뀐 수정은 한 번 더 검토받습니다.
4. **보고.** 결과, 증거, 증명하지 못한 것, 사용자가 정할 것을 알립니다.

실험은 한 번 더 멈춥니다. 본 실행 전에 설정 표를 사용자가 승인합니다.

규칙은 [principle.md](principle.md)에 있고, 세션을 시작할 때마다 읽힙니다.

## Skill

| Skill | 하는 일 |
|---|---|
| `go` | 위의 시작점. |
| `review` | 독립 검토. 끝난 작업이면 무엇이든 직접 불러도 됩니다. |
| `experiment` | 스크립트, smoke 테스트, 설정 승인, 실행, 비교. |
| `watch` | 오래 도는 작업(background, launcher, 원격)을 지켜보고 성공 · 실패 · 멈춤을 알립니다. |
| `verify-notes` | 실행으로 확인한 검증 방법(기기 id, doctor 명령)을 `.gostack/verify/`에 짧게 남깁니다. lint는 비밀값을 검사하지 않으므로, 비밀값을 적지 마세요. |
| `audit` | `/gostack:audit [세션 id]`: 세션의 역할별 토큰과 검토 판정. 스크립트가 기록을 읽으므로 토큰을 거의 쓰지 않습니다. |

`agy`에 닿지 못하면 Gemini 없이 검토하고, 보고에 그렇게 적습니다.

## 개발

```bash
tests/check.sh
```

플러그인 형식, 파일 사이의 참조, 지시문의 크기를 검사하고 스크립트 테스트를 실행합니다.

`tests/bench/bench.py`는 결함을 심은 과제를 처음부터 끝까지 실행하고, 두 버전의 시간 · 비용 · 잡은 결함을 비교합니다. 실제 토큰을 씁니다.

```bash
python3 tests/bench/bench.py <출력 폴더> --arm old=main --arm new=HEAD --run-cap 8 --total-cap 40
```

## 감사의 말

gostack은 [pstack](https://github.com/cursor/plugins/tree/main/pstack)(MIT License, Copyright (c) 2026 Lauren Tan)에서 영감을 받았습니다. 일부 규칙은 pstack에서 가져와 고쳤습니다.

## 라이선스

MIT
