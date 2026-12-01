# AX 업무 자동화 빌더 (ax-automation-builder)

내 업무를 질문으로 정리하면 **Claude Code용 AI 자동화 팀**(오케스트레이터·서브에이전트·스킬·훅)을 실제 파일로 만들어 주는 Claude Code 스킬입니다.

```
/ax-automation-builder 강의 끝나고 후기 정리해서 개선점 뽑는 일
```

질문 4라운드 → 업무 흐름도 HTML 확인 → AI 팀 조직도 HTML 확인 → 구성요소별 웹 리서치 → 파일 생성 → 자동 검증까지 한 번에 진행합니다.

## 무엇이 나오나요

| 구성요소 | 위치 | 역할 |
|---|---|---|
| 오케스트레이터 | `.claude/skills/<이름>/SKILL.md` | 메인 세션에서 전체 흐름을 지휘합니다. `/이름`으로 실행 |
| 서브에이전트 | `.claude/agents/<이름>.md` | 단계별 전문 작업을 독립된 대화에서 처리합니다. **스킬 2개 이상 장착** |
| 스킬 | `.claude/skills/<이름>/SKILL.md` + `references/` | 업무 기준·체크리스트. 여러 에이전트가 함께 씁니다 |
| 훅 | `.claude/hooks/*.py` + 설정 조각 | 개인정보 차단·형식 검사·기록·알림 같은 자동 규칙 |
| 도해 | `ax-docs/<프로젝트>/*.html` | 업무 흐름도, AI 팀 조직도, 종합 설계도 |
| 설계서 | `ax-docs/<프로젝트>/` | `blueprint.json`, 인터뷰 노트, 웹 리서치 노트 |

## 도해 미리보기

설계 도중에 텍스트 그림이 아니라 HTML 도해를 열어 보고 승인합니다. 외부 라이브러리 없이 열리고, 어두운 화면 모드도 지원합니다.

**업무 흐름도** — 지금 vs 자동화 후 소요 시간, 담당별 공정표(사람 확인 지점·되돌아가는 길), 자동화 적합도 진단

![업무 흐름도](docs/images/workflow.png)

**AI 팀 조직도** — 오케스트레이터·서브에이전트·장착 스킬·훅(감시 영역)·MCP(외부 서비스)를 한 장에

![AI 팀 조직도](docs/images/team.png)

**스킬·훅·MCP 설명** — 도해 아래에 각각 무엇을 하고 어디에 붙는지 정리

![스킬·훅·MCP 설명](docs/images/team-explain.png)

## 특징

- **질문이 먼저** — 업무 맥락·단계·판단 기준·위험·실행 환경을 4라운드 질문으로 정리하고, 추측한 부분은 "가정"으로 밝힙니다.
- **자동화 적합도 진단** — 단계마다 반복성·규칙성·디지털 입력·판단 위험·오류 영향 5개 기준으로 점수를 매겨 AI 위임 / AI 초안 + 사람 확인 / 사람 유지로 나눕니다.
- **만들기 전에 웹 리서치** — 서브에이전트·스킬마다 그 업무를 잘하는 방법, 흔한 실수, 품질 기준, 최신 Claude Code 형식을 조사하고 근거를 파일에 남깁니다(기본 / 깊게 / 건너뛰기).
- **서브에이전트마다 스킬 2개 이상** — 업무 기준 스킬 + 공통 품질 스킬(인용·개인정보·검수 기준). 공식 `skills:` 머리말로 시작할 때 미리 불러옵니다.
- **작성과 검수 분리** — 검수 전담 에이전트와 최대 반복 횟수가 있는 검수 루프를 둡니다.
- **사람 확인 지점** — 외부 발송·게시·삭제·결제·전문 판단 앞에는 반드시 승인 단계를 둡니다.
- **안전한 훅 설치** — 훅은 설정 조각으로 먼저 만들고, 사용자가 승인한 뒤에만 `settings.json`에 병합합니다(자동 백업).
- **자동 검증** — 파일·머리말·스킬 장착·훅 문법·훅 표본 실행·리서치 출처까지 검사합니다.

## 설치

준비물: Claude Code, Python 3.9 이상

1. 이 저장소를 내려받습니다.
   ```bash
   git clone https://github.com/dasolin139/ax-automation-builder.git
   ```
2. `ax-automation-builder/ax-automation-builder` 폴더를 스킬 폴더로 옮깁니다.
   - 모든 프로젝트에서 쓰기: `~/.claude/skills/ax-automation-builder`
   - 특정 프로젝트에서만 쓰기: `<프로젝트>/.claude/skills/ax-automation-builder`
   ```bash
   mkdir -p ~/.claude/skills && cp -r ax-automation-builder/ax-automation-builder ~/.claude/skills/
   ```
3. Claude Code를 다시 시작합니다.

> 다른 사람의 스킬을 설치하기 전에는 내용을 직접 읽어 보시길 권합니다. 이 스킬은 외부로 데이터를 보내지 않으며, 생성하는 훅도 사용자가 승인해야 활성화됩니다.

## 사용

자동화할 업무 자료가 있는 폴더에서 Claude Code를 열고 입력합니다.

```
/ax-automation-builder 매주 AI 소식 모아서 뉴스레터 초안 만드는 일
```

도해만 다시 그리고 싶을 때:

```bash
python3 ~/.claude/skills/ax-automation-builder/scripts/preview.py ax-docs/<프로젝트>/blueprint.json --open
```

Windows에서 `python3`가 없으면 `python`으로 실행합니다.

## 폴더 구조

```
ax-automation-builder/
├── SKILL.md                     # 전체 진행 절차(Phase 0~6)
├── references/
│   ├── interview-guide.md       # 질문 4라운드
│   ├── automation-scoring.md    # 자동화 적합도 진단
│   ├── component-mapping.md     # 단계 → 구성요소 판단 규칙, Claude Code 형식
│   ├── research-guide.md        # 구성요소 웹 리서치 절차
│   └── blueprint-schema.md      # 블루프린트 형식
├── scripts/
│   ├── preview.py               # 설계 중 도해 HTML 미리보기
│   ├── scaffold.py              # 블루프린트 → 파일 생성
│   ├── validate.py              # 생성 결과 검증
│   └── ax_*.py                  # 블루프린트·도해·렌더링·훅 모듈
└── examples/
    └── lecture-feedback.blueprint.json   # 완성 예시(강의 후기 분석 자동화)
```

## 라이선스

[MIT](LICENSE) — 자유롭게 쓰고, 고치고, 다시 배포할 수 있습니다. 저작권 표시와 라이선스 문구만 함께 남겨 주세요.

## 만든 사람

[다솔인](https://dasolin.net) — AI 업무 자동화 교육·컨설팅
