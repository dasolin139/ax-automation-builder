#!/usr/bin/env python3
"""생성된 AX 구성요소 검증기.

사용 예:
  python3 validate.py --target ~/Projects/my-work --blueprint ~/Projects/my-work/ax-docs/<name>/blueprint.json

검사 항목:
  1. 블루프린트 규칙(이름·참조·이벤트·정규식)
  2. 파일 존재, 머리말(name/description/model) 형식과 이름 일치
  3. 미완성 표시(TODO/TBD/FIXME/lorem) 없음
  4. 훅 스크립트 문법 컴파일 + 표본 입력 실행(임시 폴더, 실제 프로젝트 오염 없음)
  5. 훅 설정 JSON 유효성과 스크립트 경로 존재
  6. 웹 리서치 노트(research.md)와 출처 주소(경고: 구성요소별 sources 누락)
"""
from __future__ import annotations

import argparse
import json
import os
import py_compile
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ax_blueprint import MIN_AGENT_SKILLS, VALID_MODELS, BlueprintError, load_blueprint, validate_blueprint, utf8_console  # noqa: E402
from scaffold import claude_root, plan_files  # noqa: E402

PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|lorem ipsum)\b", re.IGNORECASE)
SAMPLE_INPUT = {
    "PreToolUse": {"tool_name": "Write", "tool_input": {"file_path": "ax-smoke.md", "content": "안녕하세요"}},
    "PostToolUse": {"tool_name": "Write", "tool_input": {"file_path": "ax-smoke.md"}, "tool_response": {}},
    "UserPromptSubmit": {"prompt": "테스트 요청"},
    "Stop": {"stop_hook_active": False},
    "SubagentStop": {"stop_hook_active": False},
    "SessionStart": {"source": "startup"},
    "SessionEnd": {"reason": "exit"},
    "Notification": {"message": "테스트"},
    "PreCompact": {"trigger": "manual"},
}


class Report:
    def __init__(self) -> None:
        self.passed: list[str] = []
        self.failed: list[str] = []
        self.warned: list[str] = []

    def check(self, ok: bool, label: str) -> None:
        (self.passed if ok else self.failed).append(label)


def parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        key, sep, value = line.partition(":")
        if sep:
            value = value.strip()
            if value.startswith('"'):
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    return {}
            fields = {**fields, key.strip(): value}
    return {}


def check_markdown(path: Path, expected_name: str, is_agent: bool, report: Report) -> None:
    text = path.read_text(encoding="utf-8")
    fm = parse_frontmatter(text)
    label = path.name if is_agent else f"{path.parent.name}/SKILL.md"
    report.check(bool(fm), f"{label}: 머리말 파싱")
    report.check(fm.get("name") == expected_name, f"{label}: name='{expected_name}' 일치")
    report.check(len(fm.get("description", "")) >= 10, f"{label}: description 10자 이상")
    if is_agent:
        report.check(fm.get("model") in VALID_MODELS, f"{label}: model 유효")
        report.check(bool(fm.get("tools")), f"{label}: tools 지정")
    found = PLACEHOLDER_RE.findall(text)
    report.check(not found, f"{label}: 미완성 표시 없음" + (f" (발견: {set(found)})" if found else ""))


def check_agent_skills(path: Path, agent: dict[str, Any], root: Path, report: Report) -> None:
    """머리말 skills 목록이 블루프린트와 같고, 2개 이상이며, 스킬 파일이 실제로 있는가."""
    text = path.read_text(encoding="utf-8")
    match = re.search(r"^skills:\n((?:  - .+\n)+)", text, re.MULTILINE)
    listed = [line.strip()[2:].strip() for line in match.group(1).splitlines()] if match else []
    expected = list(dict.fromkeys(agent["skills"]))
    report.check(listed == expected, f"{path.name}: 머리말 skills {len(listed)}개가 블루프린트와 일치")
    report.check(len(set(listed)) >= MIN_AGENT_SKILLS, f"{path.name}: 장착 스킬 {MIN_AGENT_SKILLS}개 이상")
    missing = [s for s in listed if not (root / "skills" / s / "SKILL.md").is_file()]
    report.check(not missing, f"{path.name}: 장착 스킬 파일 존재" + (f" (없음: {missing})" if missing else ""))


def smoke_hook(script: Path, hook: dict[str, Any], report: Report) -> None:
    try:
        py_compile.compile(str(script), doraise=True)
        report.check(True, f"{script.name}: 문법 컴파일")
    except py_compile.PyCompileError as exc:
        report.check(False, f"{script.name}: 문법 컴파일 실패 — {exc.msg}")
        return
    sample = {**SAMPLE_INPUT.get(hook["event"], {}), "hook_event_name": hook["event"], "session_id": "ax-smoke"}
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "CLAUDE_PROJECT_DIR": tmp, "AX_HOOK_DRY_RUN": "1"}
        cases = [("표본 입력 통과(종료 0)", sample, 0)]
        block_sample = hook["config"].get("test_block_sample")
        if hook["kind"] == "guard" and block_sample:
            blocked = {**sample, "tool_input": {"file_path": "x.md", "content": block_sample}}
            cases.append(("차단 표본 차단(종료 2)", blocked, 2))
        for label, payload, expected in cases:
            proc = subprocess.run(
                [sys.executable, str(script)],
                input=json.dumps(payload, ensure_ascii=False),
                capture_output=True,
                text=True,
                env=env,
                cwd=tmp,
                timeout=20,
            )
            detail = f" (실제 {proc.returncode}: {proc.stderr.strip()[:120]})" if proc.returncode != expected else ""
            report.check(proc.returncode == expected, f"{script.name}: {label}{detail}")


def check_settings(path: Path, target: Path, report: Report) -> None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        report.check(False, f"{path.name}: JSON 유효 — {exc}")
        return
    report.check(isinstance(data.get("hooks"), dict), f"{path.name}: hooks 객체 존재")
    for event, entries in (data.get("hooks") or {}).items():
        for entry in entries:
            for handler in entry.get("hooks", []):
                command = handler.get("command", "")
                match = re.search(r'"([^"]+\.py)"', command)
                script = match.group(1).replace("$CLAUDE_PROJECT_DIR", str(target)) if match else ""
                report.check(bool(script) and Path(script).is_file(), f"{path.name}: {event} → {Path(script).name} 존재")


def run(target: Path, blueprint: Path) -> Report:
    report = Report()
    try:
        raw = load_blueprint(blueprint)
    except BlueprintError as exc:
        report.check(False, f"블루프린트 로딩 — {exc}")
        return report
    bp, errors, warnings = validate_blueprint(raw)
    report.warned.extend(warnings)
    report.check(not errors, "블루프린트 규칙" + (f" — {errors}" if errors else ""))
    if errors:
        return report

    scope = bp["project"]["scope"]
    root = claude_root(target, scope)
    for path, _ in plan_files(bp, target, scope):
        report.check(path.is_file(), f"파일 존재: {path.relative_to(target) if target in path.parents else path}")

    for agent in bp["agents"]:
        path = root / "agents" / f"{agent['name']}.md"
        if path.is_file():
            check_markdown(path, agent["name"], True, report)
            check_agent_skills(path, agent, root, report)
    for skill_name in [bp["orchestrator"]["name"], *(s["name"] for s in bp["skills"])]:
        path = root / "skills" / skill_name / "SKILL.md"
        if path.is_file():
            check_markdown(path, skill_name, False, report)
    for hook in bp["hooks"]:
        script = root / "hooks" / f"{hook['name']}.py"
        if script.is_file():
            smoke_hook(script, hook, report)
    research = bp["research"]
    if research["depth"] != "skip":
        notes = target / "ax-docs" / bp["project"]["name"] / research["notes_file"]
        if notes.is_file():
            text = notes.read_text(encoding="utf-8")
            report.check(bool(re.search(r"https?://", text)), f"리서치 노트 {notes.name}: 출처 주소 포함")
        else:
            report.warned.append(f"리서치 노트가 없습니다: ax-docs/{bp['project']['name']}/{research['notes_file']}")
    snippet = root / f"settings.ax-{bp['project']['name']}.json"
    if bp["hooks"] and snippet.is_file():
        check_settings(snippet, target, report)
    return report


def main(argv: list[str]) -> int:
    utf8_console()
    parser = argparse.ArgumentParser(description="생성된 AX 구성요소를 검증합니다.")
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--blueprint", type=Path, required=True)
    args = parser.parse_args(argv)
    report = run(args.target.expanduser().resolve(), args.blueprint.expanduser())
    for label in report.passed:
        print(f"  ✅ {label}")
    for label in report.failed:
        print(f"  ❌ {label}")
    for label in report.warned:
        print(f"  ⚠️  {label}")
    total = len(report.passed) + len(report.failed)
    print(f"\n결과: {len(report.passed)}/{total} 통과" + (" — 실패 항목을 고친 뒤 다시 실행하세요." if report.failed else ""))
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
