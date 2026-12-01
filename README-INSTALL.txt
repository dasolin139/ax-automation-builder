AX 업무 자동화 빌더 (ax-automation-builder) — Claude Code 스킬

[무엇을 하나요]
내 업무를 질문 인터뷰로 정리하고, 업무 흐름도(workflow.html)와 AI 팀 조직도(team.html)를
별도 HTML 도해로 보여 준 뒤, 구성요소마다 웹 리서치로 업무 방법·품질 기준·최신 형식을 확인해
Claude Code용 오케스트레이터·서브에이전트·스킬·훅 파일을 만들어 검증까지 해 줍니다.

[준비물]
- Claude Code (터미널 또는 데스크톱 앱)
- Python 3.9 이상 (macOS: 터미널에서 python3 --version 으로 확인)

[설치]
1) 압축을 풉니다. 'ax-automation-builder' 폴더가 나옵니다.
2) 이 폴더를 아래 위치로 옮깁니다.
   - macOS/Linux: ~/.claude/skills/ax-automation-builder
   - Windows:     C:\Users\<사용자이름>\.claude\skills\ax-automation-builder
   - 특정 프로젝트에서만 쓰려면: <프로젝트 폴더>\.claude\skills\ax-automation-builder
   (터미널 예: mkdir -p ~/.claude/skills && mv ax-automation-builder ~/.claude/skills/)
3) Claude Code를 다시 시작합니다.

[사용]
자동화할 업무가 있는 폴더에서 Claude Code를 열고 입력합니다.
  /ax-automation-builder 강의 끝나고 후기 정리해서 개선점 뽑는 일

[도해 HTML]
- 질문 도중(진단·구조 설계 단계)에 ax-docs/<프로젝트>/workflow.html, team.html이 브라우저로 열립니다.
- 다 만든 뒤에는 종합 설계도 diagram.html도 생깁니다. 인터넷이 없어도 열립니다(글꼴만 기본 글꼴로 바뀜).
- 도해만 다시 그리기: python3 ax-automation-builder/scripts/preview.py <blueprint.json> --open

[웹 리서치]
- 서브에이전트·스킬을 만들기 전에 구성요소마다 웹에서 업무 방법·흔한 실수·품질 기준을 조사하고,
  근거를 research.md와 각 파일의 '근거 자료'에 남깁니다.
- 깊이(기본/깊게/건너뛰기)는 구조를 승인할 때 고릅니다.

[참고]
- 완성 예시: ax-automation-builder/examples/lecture-feedback.blueprint.json
- 훅(자동 규칙)은 사용자가 승인한 뒤에만 settings.json에 병합되며, 기존 설정은 자동 백업됩니다.
- Windows에서 훅을 쓰려면 python3 명령이 동작해야 합니다(안 되면 설정의 python3를 python으로 바꾸세요).
