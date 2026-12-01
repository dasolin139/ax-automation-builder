#!/usr/bin/env python3
"""AX 블루프린트(JSON) → Claude Code 구성요소 생성기.

사용 예:
  python3 scaffold.py blueprint.json --target ~/Projects/my-work --dry-run
  python3 scaffold.py blueprint.json --target ~/Projects/my-work
  python3 scaffold.py blueprint.json --target ~/Projects/my-work --merge-settings

생성물:
  .claude/agents/<agent>.md            서브에이전트
  .claude/skills/<orchestrator>/SKILL.md  오케스트레이터(메인 세션 지휘 스킬)
  .claude/skills/<skill>/SKILL.md      재사용 스킬
  .claude/hooks/<hook>.py              훅 스크립트
  .claude/settings.ax-<name>.json      훅 설정 조각(병합 전 검토용)
  .claude/skills/<skill>/references/*.md 스킬 참고 문서(웹 리서치로 정리한 기준)
  ax-docs/<name>/blueprint.json|md        설계서
  ax-docs/<name>/workflow.html            업무 흐름도(As-Is/To-Be·진단)
  ax-docs/<name>/team.html                AI 팀 조직도
  ax-docs/<name>/diagram.html             종합 설계도
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ax_blueprint import BlueprintError, load_blueprint, validate_blueprint, utf8_console  # noqa: E402
from ax_diagram import render_blueprint_md  # noqa: E402
from ax_hooks import build_hook_settings, merge_hook_settings, render_hook_script  # noqa: E402
from ax_render import render_agent, render_orchestrator, render_skill, render_skill_reference  # noqa: E402
from ax_visual import render_overview_page, render_team_page, render_workflow_page  # noqa: E402


def claude_root(target: Path, scope: str) -> Path:
    return target / ".claude" if scope == "project" else Path.home() / ".claude"


def plan_files(bp: dict[str, Any], target: Path, scope: str) -> list[tuple[Path, str]]:
    """만들 파일 목록 (경로, 내용). 디스크에는 쓰지 않는다."""
    root = claude_root(target, scope)
    name = bp["project"]["name"]
    docs = target / "ax-docs" / name
    hooks_dir = root / "hooks"

    planned: list[tuple[Path, str]] = [
        *[(root / "agents" / f"{a['name']}.md", render_agent(a, bp)) for a in bp["agents"]],
        (root / "skills" / bp["orchestrator"]["name"] / "SKILL.md", render_orchestrator(bp)),
        *[(root / "skills" / s["name"] / "SKILL.md", render_skill(s, bp)) for s in bp["skills"]],
        *[
            (root / "skills" / s["name"] / "references" / r["file"], render_skill_reference(r, s))
            for s in bp["skills"]
            for r in s["references"]
        ],
        *[(hooks_dir / f"{h['name']}.py", render_hook_script(h)) for h in bp["hooks"]],
    ]
    if bp["hooks"]:
        snippet = build_hook_settings(bp["hooks"], scope, hooks_dir)
        planned.append(
            (root / f"settings.ax-{name}.json", json.dumps(snippet, ensure_ascii=False, indent=2) + "\n")
        )
    listing = [_display(p, target) for p, _ in planned]
    doc_paths = [
        docs / "blueprint.json",
        docs / "blueprint.md",
        docs / "diagram.html",
        docs / "workflow.html",
        docs / "team.html",
    ]
    nav = ["workflow", "team", "diagram"]
    listing_all = [*listing, *(_display(p, target) for p in doc_paths)]
    planned.extend(
        [
            (doc_paths[0], json.dumps(bp, ensure_ascii=False, indent=2) + "\n"),
            (doc_paths[1], render_blueprint_md(bp, listing_all)),
            (doc_paths[2], render_overview_page(bp, listing_all)),
            (doc_paths[3], render_workflow_page(bp, nav)),
            (doc_paths[4], render_team_page(bp, nav)),
        ]
    )
    return planned


def _display(path: Path, target: Path) -> str:
    try:
        return str(path.relative_to(target))
    except ValueError:
        return str(path).replace(str(Path.home()), "~", 1)


def write_files(planned: list[tuple[Path, str]], force: bool) -> tuple[list[Path], list[Path]]:
    written, skipped = [], []
    for path, content in planned:
        is_doc = "ax-docs" in path.parts
        if path.exists() and not force and not is_doc:
            skipped.append(path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        if path.suffix == ".py":
            path.chmod(0o755)
        written.append(path)
    return written, skipped


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AX 블루프린트로 Claude Code 구성요소를 생성합니다.")
    parser.add_argument("blueprint", type=Path, help="블루프린트 JSON 경로")
    parser.add_argument("--target", type=Path, default=Path.cwd(), help="설치할 프로젝트 폴더(기본: 현재 폴더)")
    parser.add_argument("--scope", choices=["project", "user"], help="블루프린트의 project.scope 대신 사용")
    parser.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 계획만 출력")
    parser.add_argument("--force", action="store_true", help="이미 있는 구성요소 파일도 덮어쓰기")
    parser.add_argument("--merge-settings", action="store_true", help="훅 설정을 settings.json에 병합(백업 생성)")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    utf8_console()
    args = parse_args(argv)
    try:
        raw = load_blueprint(args.blueprint)
    except BlueprintError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 1
    if args.scope:
        raw = {**raw, "project": {**(raw.get("project") or {}), "scope": args.scope}}
    bp, errors, warnings = validate_blueprint(raw)
    for warning in warnings:
        print(f"⚠️  {warning}")
    if errors:
        print("❌ 블루프린트 오류로 생성을 멈춥니다:", file=sys.stderr)
        for error in errors:
            print(f"   - {error}", file=sys.stderr)
        return 1

    target = args.target.expanduser().resolve()
    scope = bp["project"]["scope"]
    planned = plan_files(bp, target, scope)

    if args.dry_run:
        print(f"🧪 미리보기 (scope={scope}, target={target})")
        for path, content in planned:
            mark = "덮어쓰기 예정" if path.exists() else "새로 생성"
            print(f"   [{mark}] {_display(path, target)} ({len(content.splitlines())}줄)")
        return 0

    target.mkdir(parents=True, exist_ok=True)
    written, skipped = write_files(planned, args.force)
    print(f"✅ 생성 {len(written)}개 (scope={scope}, target={target})")
    for path in written:
        print(f"   + {_display(path, target)}")
    for path in skipped:
        print(f"   = 건너뜀(이미 있음, --force로 덮어쓰기): {_display(path, target)}")

    if args.merge_settings and bp["hooks"]:
        root = claude_root(target, scope)
        settings = root / "settings.json"
        snippet = build_hook_settings(bp["hooks"], scope, root / "hooks")
        try:
            backup, added = merge_hook_settings(settings, snippet)
        except ValueError as exc:
            print(f"❌ {exc}", file=sys.stderr)
            return 1
        backup_note = f", 백업: {_display(backup, target)}" if backup else ""
        print(f"🔗 훅 {added}개를 {_display(settings, target)}에 병합했습니다{backup_note}")
    elif bp["hooks"]:
        print("ℹ️  훅 설정은 아직 활성화되지 않았습니다. 검토 후 --merge-settings로 병합하세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
