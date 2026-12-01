#!/usr/bin/env python3
"""설계 중간 도해 미리보기: 초안 블루프린트 → workflow.html / team.html.

Phase 2(업무 분해·진단)와 Phase 3(구조 설계)에서 승인받기 전에 보여 줄 도해를 만든다.
블루프린트가 덜 채워져 있어도(에이전트 미정, 참조 불일치) 멈추지 않고 그릴 수 있는 만큼 그린다.

사용 예:
  python3 preview.py ax-docs/<프로젝트>/blueprint.json --view workflow --open
  python3 preview.py ax-docs/<프로젝트>/blueprint.json --view team --open
  python3 preview.py ax-docs/<프로젝트>/blueprint.json            # 둘 다
"""
from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ax_blueprint import BlueprintError, load_blueprint, normalize, validate_blueprint, utf8_console  # noqa: E402
from ax_visual import render_team_page, render_workflow_page  # noqa: E402


def main(argv: list[str]) -> int:
    utf8_console()
    parser = argparse.ArgumentParser(description="초안 블루프린트로 업무 흐름도·AI 팀 조직도 HTML을 만듭니다.")
    parser.add_argument("blueprint", type=Path)
    parser.add_argument("--out", type=Path, help="저장 폴더(기본: 블루프린트와 같은 폴더)")
    parser.add_argument("--view", choices=["workflow", "team", "all"], default="all")
    parser.add_argument("--open", action="store_true", help="만든 뒤 기본 브라우저로 열기")
    args = parser.parse_args(argv)

    try:
        raw = load_blueprint(args.blueprint)
    except BlueprintError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 1
    bp = normalize(raw)
    _, errors, _ = validate_blueprint(raw)
    if errors:
        print("ℹ️  초안이라 아직 맞지 않는 곳이 있습니다(도해는 그대로 만듭니다):")
        for error in errors[:8]:
            print(f"   - {error}")

    out = (args.out or args.blueprint.parent).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    views = ["workflow", "team"] if args.view == "all" else [args.view]
    nav = views if len(views) > 1 else [args.view]
    if (out / "team.html").exists() and "team" not in nav:
        nav = [*nav, "team"]
    if (out / "workflow.html").exists() and "workflow" not in nav:
        nav = ["workflow", *nav]
    renderers = {"workflow": render_workflow_page, "team": render_team_page}
    written = []
    for view in views:
        path = out / f"{view}.html"
        path.write_text(renderers[view](bp, nav), encoding="utf-8")
        written.append(path)
        print(f"✅ {path}")
    if args.open:
        for path in written:
            webbrowser.open(path.as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
