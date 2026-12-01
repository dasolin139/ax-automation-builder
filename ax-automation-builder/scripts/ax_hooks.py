"""훅 스크립트 생성과 settings.json 훅 설정 생성·병합."""
from __future__ import annotations

import datetime as _dt
import json
import shutil
from pathlib import Path
from typing import Any

HOOK_TEMPLATE = r'''#!/usr/bin/env python3
"""__AX_TITLE__ — AX 자동화 훅 (종류: __AX_KIND__, 이벤트: __AX_EVENT__)

생성: ax-automation-builder. 동작을 바꾸려면 아래 CONFIG만 고치세요.
종료 코드: 0=통과, 2=차단(오류 메시지가 Claude에게 전달됨), 그 밖=비차단 오류.
"""
import datetime
import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path

KIND = "__AX_KIND__"
CONFIG = json.loads(__AX_CONFIG__)
MAX_CONTEXT_CHARS = 4000


def read_input():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def project_dir(data):
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd())


def inside_project(data, relative):
    """설정에 적힌 상대 경로를 프로젝트 폴더 안으로만 풀어 준다. 밖을 가리키면 None."""
    root = project_dir(data).resolve()
    path = (root / str(relative)).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        print(f"[AX 훅] 프로젝트 밖 경로는 쓰지 않습니다: {relative}", file=sys.stderr)
        return None
    return path


def run_log(data):
    tool_input = data.get("tool_input") or {}
    entry = {
        "ts": datetime.datetime.now().isoformat(timespec="seconds"),
        "event": data.get("hook_event_name"),
        "tool": data.get("tool_name"),
        "file": tool_input.get("file_path") if isinstance(tool_input, dict) else None,
        "session": data.get("session_id"),
    }
    log_path = inside_project(data, CONFIG.get("log_file", ".claude/logs/ax-activity.jsonl"))
    if log_path is None:
        return 0
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return 0


def run_guard(data):
    text = json.dumps(data.get("tool_input") or {}, ensure_ascii=False)
    for pattern in CONFIG.get("patterns", []):
        if re.search(pattern, text):
            message = CONFIG.get("message", "AX 규칙에 따라 이 작업은 차단되었습니다.")
            print(f"[AX 차단] {message} (규칙: {pattern})", file=sys.stderr)
            return 2
    return 0


def run_validate_output(data):
    tool_input = data.get("tool_input") or {}
    file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not file_path:
        return 0
    glob = CONFIG.get("path_glob", "*")
    if not (fnmatch.fnmatch(file_path, glob) or fnmatch.fnmatch(Path(file_path).name, glob)):
        return 0
    try:
        content = Path(file_path).read_text(encoding="utf-8")
    except OSError:
        return 0
    missing = [s for s in CONFIG.get("required_sections", []) if s not in content]
    if missing:
        print(
            f"[AX 산출물 검사] {Path(file_path).name}에 필수 항목이 빠졌습니다: "
            + ", ".join(missing)
            + ". 산출물 계약에 맞게 보완하세요.",
            file=sys.stderr,
        )
        return 2
    return 0


def _osascript_quote(text):
    return str(text).replace("\\", "\\\\").replace('"', '\\"')


def run_notify(data):
    if data.get("stop_hook_active"):
        return 0
    title = CONFIG.get("title", "Claude Code")
    message = CONFIG.get("message", "작업이 끝났습니다.")
    if os.environ.get("AX_HOOK_DRY_RUN") or sys.platform != "darwin":
        print(f"[알림] {title}: {message}")
        return 0
    script = f'display notification "{_osascript_quote(message)}" with title "{_osascript_quote(title)}"'
    subprocess.run(["osascript", "-e", script], check=False, timeout=5, capture_output=True)
    return 0


def run_inject_context(data):
    keywords = CONFIG.get("keywords") or []
    prompt = str(data.get("prompt") or "")
    if keywords and data.get("hook_event_name") == "UserPromptSubmit":
        if not any(k in prompt for k in keywords):
            return 0
    parts = [CONFIG["text"]] if CONFIG.get("text") else []
    context_file = CONFIG.get("context_file")
    if context_file:
        path = inside_project(data, context_file)
        if path is not None and path.is_file():
            parts.append(path.read_text(encoding="utf-8")[:MAX_CONTEXT_CHARS])
    if parts:
        print("\n\n".join(parts))
    return 0


HANDLERS = {
    "log": run_log,
    "guard": run_guard,
    "validate-output": run_validate_output,
    "notify": run_notify,
    "inject-context": run_inject_context,
}


def main():
    data = read_input()
    try:
        code = HANDLERS[KIND](data)
    except Exception as exc:  # 훅 자체 오류가 작업 전체를 막지 않도록 비차단 오류로 처리
        print(f"[AX 훅 오류] {KIND}: {exc}", file=sys.stderr)
        code = 1
    sys.exit(code)


if __name__ == "__main__":
    main()
'''


def render_hook_script(hook: dict[str, Any]) -> str:
    config_literal = repr(json.dumps(hook["config"], ensure_ascii=False))
    return (
        HOOK_TEMPLATE.replace("__AX_TITLE__", str(hook["title"]).replace('"""', "'''"))
        .replace("__AX_KIND__", hook["kind"])
        .replace("__AX_EVENT__", hook["event"])
        .replace("__AX_CONFIG__", config_literal)
    )


def hook_command(hook_name: str, scope: str, hooks_dir: Path) -> str:
    if scope == "project":
        return f'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/{hook_name}.py"'
    return f'python3 "{hooks_dir / (hook_name + ".py")}"'


def build_hook_settings(hooks: list[dict[str, Any]], scope: str, hooks_dir: Path) -> dict[str, Any]:
    events: dict[str, list[dict[str, Any]]] = {}
    for hook in hooks:
        handler = {
            "type": "command",
            "command": hook_command(hook["name"], scope, hooks_dir),
            "timeout": int(hook.get("timeout", 30)),
        }
        entry = {"matcher": hook["matcher"], "hooks": [handler]} if hook["matcher"] else {"hooks": [handler]}
        events = {**events, hook["event"]: [*events.get(hook["event"], []), entry]}
    return {"hooks": events}


def _commands(entries: list[dict[str, Any]]) -> set[str]:
    return {h.get("command", "") for e in entries for h in e.get("hooks", [])}


def merge_hook_settings(settings_path: Path, addition: dict[str, Any]) -> tuple[Path | None, int]:
    """settings.json에 훅을 병합한다. (백업 경로, 추가한 항목 수)를 돌려준다."""
    current: dict[str, Any] = {}
    if settings_path.exists():
        try:
            current = json.loads(settings_path.read_text(encoding="utf-8") or "{}")
        except json.JSONDecodeError as exc:
            raise ValueError(f"{settings_path}의 JSON이 올바르지 않아 병합하지 않았습니다: {exc}") from exc

    merged_events = dict(current.get("hooks") or {})
    added = 0
    for event, entries in addition["hooks"].items():
        existing = list(merged_events.get(event) or [])
        known = _commands(existing)
        fresh = [e for e in entries if not (_commands([e]) & known)]
        added += len(fresh)
        merged_events = {**merged_events, event: [*existing, *fresh]}

    if added == 0:
        return None, 0
    backup = None
    if settings_path.exists():
        stamp = _dt.datetime.now().strftime("%Y%m%d%H%M%S")
        backup = settings_path.with_name(f"{settings_path.name}.bak-{stamp}")
        shutil.copy2(settings_path, backup)
    merged = {**current, "hooks": merged_events}
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return backup, added
