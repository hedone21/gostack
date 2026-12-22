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

gostack은 이 명령을 입력한 때만 동작합니다. 세션 시작 hook, Claude가 스스로 부르는 skill, 등록된 agent가 없습니다.

1. **의도 맞추기.** 목표, 끝나는 조건, 요청에 빠진 것을 적습니다. 빠진 것이 있으면 일을 시작하기 전에 묻습니다.
2. **만들기.** 주 세션이 직접 만듭니다. 작업 방법은 모델이 정합니다. 주석 없이 쓰고, commit은 스스로 하고, push는 요청할 때만 합니다.
3. **검토.** 새 검토자(opus, high)와 Gemini 4 Neon(`agy` 사용)이 끝난 결과를 동시에 검토합니다. 증명된 지적만 인정하고 주 세션이 고칩니다. `agy`에 닿지 못하면 Gemini 없이 검토하고, 보고에 그렇게 적습니다.
4. **보고.** 결과, 증거, 증명하지 못한 것, 사용자가 정할 것을 알립니다.

`/gostack:audit [세션 id]`는 세션의 역할별 토큰과 검토 판정을 보여 줍니다. 스크립트가 기록을 읽으므로 토큰을 거의 쓰지 않습니다.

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
