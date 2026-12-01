# 단계 → 구성요소 연결 규칙과 Claude Code 형식

## 1. 무엇으로 만들까 — 판단 순서

단계마다 위에서부터 차례로 묻고, 처음 "예"가 나오는 곳에서 정합니다.

| 질문 | 예 → | 이유 |
|---|---|---|
| 매번 예외 없이 지켜야 하는 기계적 규칙인가? (차단·형식 검사·기록·알림) | **훅** | 모델의 기억이나 판단에 맡기지 않고 실행 환경이 강제합니다 |
| 사람이 직접 해야 하는가? (진단표에서 사람 유지·확인) | **human 단계** | 오케스트레이터가 안내하고 승인받습니다 |
| 결정적인 명령 한두 개로 끝나는가? (파일 변환, 폴더 정리, API 한 번 호출) | **tool 단계** | 에이전트를 두면 오히려 느리고 비쌉니다 |
| 많은 자료를 읽거나 전문 관점이 필요해 메인 대화와 분리해야 하는가? | **서브에이전트** | 독립 컨텍스트라 메인 대화가 깨끗하게 유지되고, 병렬 실행이 됩니다 |
| 여러 단계·에이전트가 같은 절차·기준을 쓰는가? 또는 메인 세션에서 짧게 끝나는 절차인가? | **스킬** | 한 곳에서 고치면 모든 사용처에 반영됩니다 |

전체 흐름 지휘, 사람 확인, 검수 루프는 항상 **오케스트레이터 스킬**이 맡습니다.

## 2. 설계 규칙

- **서브에이전트마다 스킬 2개 이상**: 에이전트 본문에는 "무엇을 언제 하는지"만 두고, 판단 기준·체크리스트는 스킬로 뺍니다. 같은 기준을 여러 에이전트가 쓰면 스킬 하나를 함께 장착합니다(중복 장착 권장).
  - 업무 기준 스킬(그 에이전트의 전문 영역): 예 `feedback-analysis-framework`, `improvement-plan-framework`
  - 공통 품질 스킬(여러 에이전트가 공유): 예 `quote-citation-rules`(인용·근거), `privacy-masking`(개인정보), `report-review-checklist`(검수 기준), `brand-tone`(문체)
  - 장착은 에이전트 머리말 `skills:` 목록으로 합니다. 시작할 때 스킬 본문 전체가 미리 들어가므로 `Skill` 도구를 따로 주지 않아도 됩니다(최대 32개).
  - 스킬 하나는 한 가지 기준만 담습니다. 서로 다른 기준을 한 스킬에 섞으면 장착할 때 불필요한 내용까지 따라 들어갑니다.
- **에이전트 한 개에 미션 한 개**: "수집하고 분석하고 보고서까지" 같은 에이전트는 나눕니다. 보통 3~6개가 적당합니다.
- **산출물 계약**: 모든 에이전트는 `outputs`에 파일 이름과 들어갈 항목을 적습니다. 다음 단계 `inputs`의 파일 이름과 글자까지 맞춥니다.
- **검수 분리**: 결과물을 내는 흐름에는 검수 에이전트(`is_reviewer: true`, 쓰기는 검수 결과 파일만)를 둡니다. 검수자는 직접 고치지 않습니다.
- **병렬**: 서로의 결과가 필요 없는 단계는 같은 `parallel_group`을 줍니다(예: 경쟁사 3곳 조사).
- **도구 최소화**: 에이전트 `tools`는 필요한 것만 줍니다. 읽기만 하는 분석가 → `Read, Grep, Glob, Write`(결과 저장용). `Bash`는 실제로 명령을 실행해야 할 때만 줍니다.
- **모델 배정**(R4 균형 기준): 정제·변환·분류 → haiku, 작성·분석 → sonnet, 검수·고난도 판단 → opus. 가장 어려운 판단에는 `fable`을 쓸 수 있고, 특정 모델을 고정하려면 전체 모델 ID를 씁니다.
- **근거 남기기**: 에이전트·스킬의 절차와 규칙은 Phase 3.5 웹 리서치(`research-guide.md`)로 확인한 방법·기준을 바탕으로 쓰고, 출처를 `sources`에 남깁니다.
- **MCP 연동**: 외부 서비스 도구는 정확한 이름(`mcp__<서버>__<도구>`)을 `tools`에 넣고, 블루프린트 `mcp`에 서버별 `title`·`purpose`·`status`를 적습니다(조직도 설명란에 쓰임). 이름을 모르면 `ToolSearch`로 확인하고, 연결이 안 되어 있으면 `status: "연결 필요"`로 남깁니다. 쓰기(게시·발송) 도구는 사람 확인 지점 뒤 단계에만 줍니다.

## 3. 훅 종류 고르기

| 사용자의 바람 | kind | event | matcher 예 |
|---|---|---|---|
| 개인정보·위험 명령·금지 경로를 막고 싶다 | `guard` | PreToolUse | `Write\|Edit`, `Bash` |
| 결과물에 필수 항목이 꼭 있어야 한다 | `validate-output` | PostToolUse | `Write\|Edit` |
| 무엇을 했는지 기록을 남기고 싶다 | `log` | PostToolUse (또는 아무 이벤트) | `Write\|Edit\|Bash` |
| 끝나면 알려 줬으면 한다 | `notify` | Stop / SubagentStop / Notification | (없음) |
| 시작할 때·특정 요청 때 업무 규칙을 자동으로 알려 주고 싶다 | `inject-context` | SessionStart / UserPromptSubmit | (없음) |

## 4. Claude Code 형식 요약

### 서브에이전트 — `.claude/agents/<name>.md`

```markdown
---
name: feedback-analyst            # 영문 소문자·하이픈, 파일 이름과 같게
description: "무엇을 하는지 + 언제 호출되는지"   # 자동 위임 판단에 쓰임
tools: Read, Write, Grep          # 생략하면 모든 도구 상속 → 되도록 명시
model: sonnet                     # haiku | sonnet | opus | fable | inherit | 전체 모델 ID
---
(본문 = 이 에이전트의 시스템 프롬프트)
```

- 호출: 메인 세션에서 `Agent` 도구, `subagent_type`에 `name`.
- 서브에이전트는 메인 대화 내용을 모릅니다. 필요한 맥락(실행 폴더, 입력 파일 경로, 기준)은 프롬프트로 넘깁니다.
- 서브에이전트 안에서는 `AskUserQuestion`이 항상 빠집니다. 사람 확인은 메인 세션의 오케스트레이터만 할 수 있습니다.
- 하위 서브에이전트 호출은 기술적으로 가능해졌지만(깊이 제한 있음), 흐름이 숨어 디버깅이 어려워지므로 이 빌더는 쓰지 않습니다. 지휘는 오케스트레이터 하나가 맡습니다.
- 서브에이전트의 마지막 메시지만 메인으로 돌아옵니다. 긴 결과는 파일에 쓰고 요약만 반환하게 합니다(생성기의 완료 보고 형식).
- 그 밖에 쓸 수 있는 머리말: `disallowedTools`, `permissionMode`, `maxTurns`, `skills`(시작 시 스킬 본문 주입), `hooks`, `memory`, `color` 등. 필요하면 생성 후 직접 추가합니다. 최신 목록은 Phase 3.5에서 공식 문서로 확인합니다.

### 스킬 — `.claude/skills/<name>/SKILL.md`

```markdown
---
name: lecture-feedback
description: "무엇을 하는지 + 언제 쓰는지(트리거 표현)"
argument-hint: "[입력 설명]"      # 선택
---
(본문 = 절차)
```

- `/name 인자`로 직접 실행하거나, description이 맞으면 자동으로 불립니다. 본문에서 `$ARGUMENTS`로 인자를 받고, 스킬 폴더는 `${CLAUDE_SKILL_DIR}`로 가리킵니다.
- 참고 자료는 같은 폴더의 `references/`에 두고 본문에서 "무엇이 있고 언제 읽는지"를 안내하면 필요할 때만 읽습니다(블루프린트 `references`). 참고 문서는 SKILL.md에서 한 단계만 연결합니다.
- 작성 요령(공식 모범 사례): `name`은 64자 이하 소문자·숫자·하이픈, `description`은 1,024자 이하로 "무엇을 + 언제"를 핵심 용어와 함께, 본문은 500줄 이하. Claude가 이미 아는 설명은 빼고, 실수가 위험한 작업일수록 정확한 명령과 체크리스트를 줍니다.
- 부작용이 있는 스킬(발송·게시)은 `disable-model-invocation: true`로 사용자가 직접 부를 때만 실행되게 할 수 있습니다. 필요하면 생성 후 추가합니다.

### 훅 — `settings.json`의 `hooks`

```json
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Write|Edit",
        "hooks": [ { "type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/ax-privacy-guard.py\"", "timeout": 30 } ] }
    ]
  }
}
```

- 훅 스크립트는 표준 입력으로 JSON을 받습니다: `session_id`, `cwd`, `hook_event_name`, 그리고 이벤트별로 `tool_name`·`tool_input`(도구 이벤트), `prompt`(UserPromptSubmit), `stop_hook_active`(Stop) 등.
- 종료 코드: **0** 통과(SessionStart·UserPromptSubmit에서는 표준 출력이 맥락으로 추가됨) · **2** 차단(표준 오류가 Claude에게 전달됨. PreToolUse는 도구 실행을 막고, PostToolUse는 이미 실행된 뒤 수정 지시로 전달) · 그 밖의 코드는 비차단 오류.
- Stop 훅에서 종료 코드 2를 쓰면 Claude가 멈추지 않고 계속 일하므로 무한 반복을 조심합니다. 생성기의 notify 훅은 항상 0을 돌려주고 `stop_hook_active`면 아무것도 하지 않습니다.
- 설정 위치: 프로젝트 `.claude/settings.json`(팀 공유), `.claude/settings.local.json`(개인), `~/.claude/settings.json`(모든 프로젝트). 바꾼 뒤에는 `/hooks`에서 확인하거나 세션을 다시 시작합니다.

형식 확인 날짜: 2026-12-01 (code.claude.com/docs의 sub-agents·skills·hooks 문서 기준). 형식은 바뀔 수 있으니 Phase 3.5에서 세션마다 한 번 다시 확인합니다.

## 5. 설치 범위

| scope | 생성 위치 | 언제 |
|---|---|---|
| `project` | `<target>/.claude/...` | 특정 폴더(업무 자료가 있는 곳)에서만 쓰는 자동화. 기본값 |
| `user` | `~/.claude/...` | 어느 폴더에서든 쓰는 개인 업무 자동화 |

설계서·도해도(`ax-docs/`)는 범위와 상관없이 `<target>`에 만들어집니다.
