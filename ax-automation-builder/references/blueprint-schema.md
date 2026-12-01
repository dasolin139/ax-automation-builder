# 블루프린트 형식 (blueprint.json)

인터뷰 결과를 담는 단일 명세입니다. 생성기(`scaffold.py`)와 검증기(`validate.py`)가 이 파일을 읽습니다.
완성 예시: `examples/lecture-feedback.blueprint.json`

## 최상위

```json
{
  "version": 1,
  "project": { ... },
  "research": { ... },
  "as_is": [ ... ],
  "orchestrator": { ... },
  "workflow": [ ... ],
  "agents": [ ... ],
  "skills": [ ... ],
  "mcp": [ ... ],
  "hooks": [ ... ]
}
```

## project

| 필드 | 필수 | 설명 |
|---|---|---|
| `name` | ✅ | 영문 소문자·숫자·하이픈. 설계서 폴더 이름 |
| `title` | | 업무 이름(한국어 가능) |
| `owner_role` | | 직무(도해도의 사용자 표시) |
| `goal` | | 자동화 목표 한두 문장 |
| `trigger` | | `manual`(기본) · `schedule` · `event` |
| `frequency` | | `daily` · `weekly`(기본) · `monthly` · `adhoc` |
| `runs_per_month` | | 월 실행 횟수. 없으면 frequency로 추정(20/4/1/2) |
| `scope` | | `project`(기본) · `user` |
| `workspace` | | 실행 산출물 폴더(상대 경로). 기본 `ax-workspace/<name>` |

## research (선택)

| 필드 | 설명 |
|---|---|
| `depth` | `basic`(기본) · `deep` · `skip`. Phase 3 승인 때 정함 |
| `notes_file` | 리서치 노트 파일 이름(기본 `research.md`, `ax-docs/<name>/` 아래) |

`skip`이 아니면 검증기가 노트의 출처 주소를 확인하고, `sources`가 빈 에이전트·스킬을 경고합니다.

## as_is[] (선택 · 지금 하는 방식)

Phase 2 흐름도의 "지금" 막대와 단계 칩에 쓰입니다. 없으면 `workflow`의 `as_is_minutes`로 대신 그립니다.
To-Be 단계와 개수·이름이 달라도 됩니다(예: As-Is 4단계 → To-Be 6단계).

| 필드 | 설명 |
|---|---|
| `name` | 지금 하는 단계 이름(사용자 표현 그대로) |
| `minutes` | 1회 소요 시간(분). 합계가 예상 효과의 As-Is 기준이 됩니다 |
| `note` | 어떻게 하고 있는지 한 줄(마우스를 올리면 보임) |

## orchestrator

| 필드 | 필수 | 설명 |
|---|---|---|
| `name` | ✅ | 슬래시 명령 이름(`/name`). 스킬 이름과 겹치면 안 됨 |
| `description` | | 무엇을 하는지 + 트리거 표현 |
| `argument_hint` | | 입력 안내(예: `[후기 파일 경로]`) |
| `max_review_loops` | | 검수 → 수정 반복 최대 횟수(기본 2) |

## workflow[] (실행 순서대로)

| 필드 | 필수 | 설명 |
|---|---|---|
| `id` | ✅ | 단계 id(`s1` 등, 중복 불가) |
| `name` | ✅ | 단계 이름 |
| `owner_type` | ✅ | `agent` · `skill` · `human` · `tool` |
| `owner` | agent/skill일 때 ✅ | 담당 에이전트·스킬 이름(아래 목록에 있어야 함) |
| `inputs` / `outputs` | | 파일 이름 목록. 앞 단계 outputs와 뒤 단계 inputs를 맞춤 |
| `done_when` | | 완료 조건 |
| `approval` | | `true`면 이 단계 뒤에 사람 확인 |
| `parallel_group` | | 같은 값을 가진 **연속** 단계는 병렬 실행 |
| `as_is_minutes` / `to_be_minutes` | | 효과 계산용 소요 시간(분) |
| `instructions` | | 오케스트레이터에게 줄 추가 지시 |
| `score` | | 적합도 점수 `{"R":5,"C":4,"D":5,"J":1,"E":1}` (각 1~5, `automation-scoring.md`) |
| `reason` | | 점수 근거 한 줄(진단표 `근거` 칸) |
| `classification` | | `AI 위임` · `AI 초안 + 사람 확인` · `사람 유지`. 없으면 점수로 자동 분류 |

## agents[]

| 필드 | 필수 | 설명 |
|---|---|---|
| `name` | ✅ | 영문 소문자·하이픈 |
| `description` | ✅ | 무엇을 하는지 + 누가 언제 부르는지 |
| `title`, `role`, `mission` | | 제목, 역할 한 단어, 미션 문장(없으면 description) |
| `tools` | | 기본 `["Read","Write"]`. MCP는 `mcp__서버__도구` |
| `model` | | `haiku` · `sonnet`(기본) · `opus` · `fable` · `inherit`, 또는 전체 모델 ID(`claude-...`) |
| `skills` | ✅ | 장착할 스킬 이름 목록. **서로 다른 스킬 2개 이상**(업무 기준 + 공통 품질). 다른 에이전트와 같은 스킬을 써도 됨. 머리말 `skills:`로 들어가 시작할 때 미리 불러옴 |
| `inputs` / `outputs` | | 입력과 산출물 계약 |
| `procedure` | | 작업 절차(구체적 동사로) |
| `rules` | | 이 에이전트만의 규칙(기본 안전 규칙 3개는 자동 추가) |
| `is_reviewer` | | `true`면 검수 결과 형식과 검수 루프가 붙음 |
| `sources` | | 웹 리서치 근거 목록. 생성 파일 맨 아래 "근거 자료"와 조직도 카드에 표시 |

### sources[] 항목 (에이전트·스킬·스킬 참고 문서 공통)

```json
{"title": "자료 제목", "url": "https://...", "note": "무엇을 가져와 어디에 반영했나", "checked": "YYYY-MM-DD"}
```

문자열 하나만 써도 됩니다(예: `"리서치 생략(웹 도구 없음)"`).

## skills[]

| 필드 | 필수 | 설명 |
|---|---|---|
| `name` | ✅ | 영문 소문자·하이픈 |
| `description` | ✅ | 무엇을 하는지 + 언제 쓰는지 |
| `procedure` | ✅ | 절차 |
| `title`, `when`, `checklist`, `output_format` | | 제목, 사용 시점, 품질 체크리스트, 산출물 형식 |
| `sources` | | 웹 리서치 근거(위 형식) |
| `references` | | 스킬 폴더 `references/`에 만들 참고 문서 목록(아래) |

### skills[].references[] — 스킬 참고 문서

리서치로 정리한 긴 기준표·용어집·좋은/나쁜 예시를 SKILL.md 본문 대신 따로 둡니다. SKILL.md에는 "언제 읽는지"만 적혀 필요할 때만 읽힙니다.

| 필드 | 필수 | 설명 |
|---|---|---|
| `file` | ✅ | 영문 파일 이름(`.md`). 예 `theme-codebook.md` |
| `content` | ✅ | 문서 본문(마크다운). 100줄이 넘으면 맨 위에 목차 |
| `title` | | 제목(본문이 `#`로 시작하지 않으면 붙음) |
| `when` | | 읽을 때(예: "주제가 애매한 응답을 분류할 때") |
| `sources` | | 이 문서의 근거 |

## mcp[] (외부 서비스 설명)

에이전트 `tools`에 `mcp__<서버>__<도구>`가 있으면 서버마다 하나씩 적습니다. 없으면 검증기가 경고합니다.

| 필드 | 필수 | 설명 |
|---|---|---|
| `server` | ✅ | 도구 이름 가운데 부분(`mcp__google-drive__read_file_content` → `google-drive`) |
| `title` | | 사람이 읽는 이름(예: 구글 드라이브) |
| `purpose` | | 이 업무에서 무엇에 쓰는지 한 줄 |
| `status` | | `연결됨` · `연결 필요` · `확인 필요`(기본) |
| `tools` | | 쓰는 도구 이름 목록(생략하면 에이전트 tools에서 모음) |

## hooks[]

| 필드 | 필수 | 설명 |
|---|---|---|
| `name` | ✅ | 영문 소문자·하이픈(스크립트 파일 이름) |
| `title` | | 하는 일 |
| `event` | ✅ | 아래 kind별 허용 이벤트 |
| `kind` | ✅ | `guard` · `validate-output` · `log` · `notify` · `inject-context` |
| `matcher` | | 도구 이름 정규식(`Write\|Edit`, `Bash`). PreToolUse/PostToolUse에서 사용 |
| `timeout` | | 초(기본 30) |
| `config` | kind별 | 아래 참고 |

### kind별 config

| kind | 허용 event | config |
|---|---|---|
| `guard` | PreToolUse | `patterns`(정규식 목록, 필수), `message`(차단 안내), `test_block_sample`(검증기가 차단되는지 시험할 예시 문자열, 권장) |
| `validate-output` | PostToolUse | `path_glob`(대상 파일, 예 `*03_개선안.md`), `required_sections`(필수 문자열 목록, 필수) |
| `log` | 모든 이벤트 | `log_file`(기본 `.claude/logs/ax-activity.jsonl`) |
| `notify` | Stop · SubagentStop · Notification | `title`, `message` |
| `inject-context` | SessionStart · UserPromptSubmit | `text` 또는 `context_file`(프로젝트 기준 상대 경로) 중 하나 필수, `keywords`(UserPromptSubmit에서 이 단어가 있을 때만 주입) |

guard는 도구 입력 전체(JSON 문자열)에서 패턴을 찾습니다. 예:
- 개인정보: `"\\d{6}-[1-4]\\d{6}"`(주민번호), `"01[016789]-?\\d{3,4}-?\\d{4}"`(휴대전화)
- 위험 명령(`matcher: "Bash"`): `"rm\\s+-rf"`, `"git\\s+push\\s+--force"`
- 금지 경로(`matcher: "Write|Edit"`): `"\"file_path\":\\s*\"[^\"]*/계약서/"`

## 생성기 옵션

```
python3 scaffold.py <blueprint.json> --target <폴더> [--dry-run] [--force] [--merge-settings] [--scope project|user]
```

## 미리보기 도해 (Phase 2·3)

```
python3 preview.py <blueprint.json> [--view workflow|team|all] [--out <폴더>] [--open]
```

- 초안 블루프린트로 `workflow.html`·`team.html`을 만듭니다. 참조가 안 맞거나 에이전트가 비어 있어도 멈추지 않습니다.
- `--open`: 기본 브라우저로 엽니다(Windows·macOS·Linux 공통).

- `--dry-run`: 만들 파일만 보여 줌
- `--force`: 이미 있는 에이전트·스킬·훅 파일도 덮어씀(설계서 `ax-docs/`는 항상 새로 씀)
- `--merge-settings`: 훅 설정을 `settings.json`에 병합(기존 파일 백업, 같은 명령은 건너뜀)
