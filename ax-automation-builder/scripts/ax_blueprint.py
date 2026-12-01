"""AX 블루프린트(JSON) 로딩·정규화·검증.

블루프린트는 인터뷰 결과를 담는 단일 명세다. 생성기(scaffold.py)와
검증기(validate.py)가 모두 이 모듈을 통해 같은 규칙으로 읽는다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

# 모든 이름 규칙은 fullmatch로 쓴다($는 끝 줄바꿈을 허용해 머리말 줄 삽입이 가능해짐)
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{1,63}")
STEP_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,32}")
TOOL_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*|mcp__[A-Za-z0-9_.-]+__[A-Za-z0-9_.-]+")
SAFE_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)

VALID_MODELS = frozenset({"haiku", "sonnet", "opus", "fable", "inherit"})
MODEL_ID_RE = re.compile(r"claude-[a-z0-9.-]+")  # 전체 모델 ID(예: claude-opus-5-5)도 허용
REF_FILE_RE = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,60}\.md")
RESEARCH_DEPTHS = frozenset({"basic", "deep", "skip"})
MIN_AGENT_SKILLS = 2  # 서브에이전트마다 최소 장착 스킬 수(같은 스킬을 여러 에이전트가 함께 써도 됨)
MAX_AGENT_SKILLS = 32  # 공식 문서: skills 미리 불러오기는 서로 다른 이름 32개까지
VALID_OWNER_TYPES = frozenset({"agent", "skill", "human", "tool"})
VALID_SCOPES = frozenset({"project", "user"})
VALID_TRIGGERS = frozenset({"manual", "schedule", "event"})
VALID_HOOK_KINDS = frozenset(
    {"log", "guard", "notify", "validate-output", "inject-context"}
)
VALID_EVENTS = frozenset(
    {
        "PreToolUse",
        "PostToolUse",
        "UserPromptSubmit",
        "Stop",
        "SubagentStop",
        "SessionStart",
        "SessionEnd",
        "Notification",
        "PreCompact",
        "PostCompact",
        "SubagentStart",
        "PostToolUseFailure",
        "StopFailure",
    }
)
# 훅 종류별로 의미가 있는 이벤트
KIND_EVENTS: dict[str, frozenset[str]] = {
    "guard": frozenset({"PreToolUse"}),
    "validate-output": frozenset({"PostToolUse"}),
    "inject-context": frozenset({"SessionStart", "UserPromptSubmit"}),
    "notify": frozenset({"Stop", "SubagentStop", "Notification", "StopFailure"}),
    "log": VALID_EVENTS,
}
KNOWN_TOOLS = frozenset(
    {
        "Read",
        "Write",
        "Edit",
        "Glob",
        "Grep",
        "Bash",
        "WebSearch",
        "WebFetch",
        "Agent",
        "Skill",
        "TodoWrite",
        "NotebookEdit",
        "AskUserQuestion",
    }
)
RUNS_PER_MONTH_DEFAULT = {"daily": 20, "weekly": 4, "monthly": 1, "adhoc": 2}


def utf8_console() -> None:
    """Windows 한글 콘솔(cp949)에서 이모지 출력으로 죽지 않게 표준 출력을 UTF-8로 바꾼다."""
    import sys

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


class BlueprintError(Exception):
    """블루프린트를 읽거나 해석할 수 없을 때."""


def load_blueprint(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise BlueprintError(f"블루프린트 파일을 찾을 수 없습니다: {path}") from exc
    except json.JSONDecodeError as exc:
        raise BlueprintError(
            f"블루프린트 JSON 형식 오류 ({exc.lineno}행 {exc.colno}열): {exc.msg}"
        ) from exc
    if not isinstance(data, dict):
        raise BlueprintError("블루프린트 최상위는 JSON 객체여야 합니다.")
    return data


def normalize(bp: dict[str, Any]) -> dict[str, Any]:
    """기본값을 채운 새 블루프린트를 돌려준다(원본은 바꾸지 않음)."""
    project = dict(bp.get("project") or {})
    name = project.get("name", "ax-project")
    project = {
        "title": name,
        "owner_role": "업무 담당자",
        "goal": "",
        "trigger": "manual",
        "frequency": "weekly",
        "scope": "project",
        "workspace": f"ax-workspace/{name}",
        **project,
    }
    if "runs_per_month" not in project:
        project = {
            **project,
            "runs_per_month": RUNS_PER_MONTH_DEFAULT.get(project["frequency"], 2),
        }

    orch = dict(bp.get("orchestrator") or {})
    orch = {
        "name": name,
        "description": f"{project['title']} 업무 자동화를 처음부터 끝까지 지휘하는 오케스트레이터.",
        "argument_hint": "[입력 자료 경로 또는 요청]",
        "max_review_loops": 2,
        **orch,
    }

    agents = [
        {
            "title": a.get("name", ""),
            "tools": ["Read", "Write"],
            "model": "sonnet",
            "inputs": [],
            "outputs": [],
            "procedure": [],
            "rules": [],
            "skills": [],
            "is_reviewer": False,
            "sources": [],
            **a,
        }
        for a in bp.get("agents") or []
    ]
    skills = [
        {
            "title": s.get("name", ""),
            "when": [],
            "procedure": [],
            "checklist": [],
            "output_format": "",
            "sources": [],
            "references": [],
            **s,
        }
        for s in bp.get("skills") or []
    ]
    hooks = [
        {"title": h.get("name", ""), "matcher": "", "config": {}, **h}
        for h in bp.get("hooks") or []
    ]
    workflow = [
        {
            "inputs": [],
            "outputs": [],
            "done_when": "",
            "approval": False,
            "parallel_group": None,
            "as_is_minutes": 0,
            "to_be_minutes": 0,
            "instructions": "",
            **st,
        }
        for st in bp.get("workflow") or []
    ]
    research = {"depth": "basic", "notes_file": "research.md", **(bp.get("research") or {})}
    return {
        **bp,
        "research": research,
        "as_is": list(bp.get("as_is") or []),
        "mcp": [m for m in bp.get("mcp") or [] if isinstance(m, dict)],
        "project": project,
        "orchestrator": orch,
        "agents": agents,
        "skills": skills,
        "hooks": hooks,
        "workflow": workflow,
    }


def is_safe_relative(value: Any) -> bool:
    """프로젝트 안의 상대 경로인가(POSIX·Windows 절대 경로, 드라이브, UNC, .. 모두 거부)."""
    text = str(value or "")
    if not text or "\x00" in text:
        return False
    win, posix = PureWindowsPath(text), PurePosixPath(text.replace("\\", "/"))
    if win.is_absolute() or win.drive or win.anchor or posix.is_absolute():
        return False
    return ".." not in win.parts and ".." not in posix.parts


def is_safe_url(value: Any) -> bool:
    return isinstance(value, str) and bool(SAFE_URL_RE.fullmatch(value.strip()))


def _check_sources(owner: str, sources: list[Any], errors: list[str]) -> None:
    for src in sources:
        url = src.get("url") if isinstance(src, dict) else None
        if url and not is_safe_url(url):
            errors.append(f"{owner}의 출처 주소 '{url}'은(는) http/https 주소가 아닙니다.")


def _check_name(kind: str, value: Any, errors: list[str]) -> None:
    if not isinstance(value, str) or not NAME_RE.fullmatch(value):
        errors.append(
            f"{kind} 이름 '{value}'이(가) 규칙에 맞지 않습니다 "
            "(영문 소문자·숫자·하이픈, 2~64자)."
        )


def _check_project(bp: dict[str, Any], errors: list[str]) -> None:
    project = bp["project"]
    _check_name("프로젝트", project.get("name"), errors)
    if project["scope"] not in VALID_SCOPES:
        errors.append(f"project.scope는 {sorted(VALID_SCOPES)} 중 하나여야 합니다.")
    if project["trigger"] not in VALID_TRIGGERS:
        errors.append(f"project.trigger는 {sorted(VALID_TRIGGERS)} 중 하나여야 합니다.")
    if not is_safe_relative(project["workspace"]):
        errors.append("project.workspace는 프로젝트 안의 상대 경로여야 합니다(절대 경로·드라이브·..금지).")


def _check_agents(bp: dict[str, Any], errors: list[str], warnings: list[str]) -> None:
    skill_names = {s.get("name") for s in bp["skills"]}
    for agent in bp["agents"]:
        _check_name("에이전트", agent.get("name"), errors)
        if not agent.get("description"):
            errors.append(f"에이전트 '{agent.get('name')}'에 description이 없습니다.")
        if agent["model"] not in VALID_MODELS and not MODEL_ID_RE.fullmatch(str(agent["model"])):
            errors.append(
                f"에이전트 '{agent.get('name')}'의 model은 {sorted(VALID_MODELS)} 또는 전체 모델 ID(claude-...)여야 합니다."
            )
        for tool in agent["tools"]:
            if not isinstance(tool, str) or not TOOL_RE.fullmatch(tool):
                errors.append(f"에이전트 '{agent.get('name')}'의 도구 이름 '{tool}'이(가) 올바르지 않습니다.")
            elif tool not in KNOWN_TOOLS and not tool.startswith("mcp__"):
                warnings.append(f"에이전트 '{agent['name']}'의 도구 '{tool}'은(는) 알려진 도구가 아닙니다.")
        _check_sources(f"에이전트 '{agent.get('name')}'", agent["sources"], errors)
        if "Agent" in agent["tools"]:
            warnings.append(
                f"에이전트 '{agent['name']}'에 Agent 도구가 있습니다. 서브에이전트 안에서는 AskUserQuestion이 빠져 "
                "사람 확인을 할 수 없으니, 지휘·확인은 오케스트레이터 스킬에 맡기고 하위 위임이 꼭 필요할 때만 주세요."
            )
        for skill in agent["skills"]:
            if skill not in skill_names:
                errors.append(f"에이전트 '{agent['name']}'가 없는 스킬 '{skill}'을(를) 참조합니다.")
        distinct = len(set(agent["skills"]))
        if distinct < MIN_AGENT_SKILLS:
            errors.append(
                f"에이전트 '{agent.get('name')}'의 장착 스킬이 {distinct}개입니다. "
                f"서브에이전트마다 {MIN_AGENT_SKILLS}개 이상 붙이세요(업무 기준 스킬 + 공통 품질 스킬, 다른 에이전트와 중복 가능)."
            )
        if distinct > MAX_AGENT_SKILLS:
            warnings.append(f"에이전트 '{agent.get('name')}'의 스킬이 {MAX_AGENT_SKILLS}개를 넘어 일부는 미리 불러오지 않습니다.")
        if not agent["outputs"]:
            warnings.append(f"에이전트 '{agent['name']}'에 outputs(산출물 계약)가 비어 있습니다.")
        if len(str(agent.get("description", ""))) > 1024:
            warnings.append(f"에이전트 '{agent['name']}'의 description이 1,024자를 넘습니다. 핵심만 남기세요.")
        if bp["research"]["depth"] != "skip" and not agent["sources"]:
            warnings.append(f"에이전트 '{agent['name']}'에 웹 리서치 근거(sources)가 없습니다(references/research-guide.md).")


def _check_skills(bp: dict[str, Any], errors: list[str], warnings: list[str]) -> None:
    for skill in bp["skills"]:
        if len(str(skill.get("description", ""))) > 1024:
            warnings.append(f"스킬 '{skill.get('name')}'의 description이 1,024자를 넘습니다(잘려서 읽힙니다).")
        _check_sources(f"스킬 '{skill.get('name')}'", skill["sources"], errors)
        for ref in skill["references"]:
            if isinstance(ref, dict):
                _check_sources(f"스킬 '{skill.get('name')}' 참고 문서", ref.get("sources") or [], errors)
        if bp["research"]["depth"] != "skip" and not skill["sources"]:
            warnings.append(f"스킬 '{skill.get('name')}'에 웹 리서치 근거(sources)가 없습니다(references/research-guide.md).")
        seen_refs: set[str] = set()
        for ref in skill["references"]:
            fname = ref.get("file") if isinstance(ref, dict) else None
            if not fname or not REF_FILE_RE.fullmatch(fname):
                errors.append(f"스킬 '{skill.get('name')}'의 references 파일 이름 '{fname}'이(가) 올바르지 않습니다(영문 .md).")
            elif fname in seen_refs:
                errors.append(f"스킬 '{skill.get('name')}'의 references 파일 '{fname}'이(가) 중복됩니다.")
            elif not str(ref.get("content", "")).strip():
                errors.append(f"스킬 '{skill.get('name')}'의 references '{fname}'에 content가 비어 있습니다.")
            else:
                seen_refs.add(fname)
        _check_name("스킬", skill.get("name"), errors)
        if not skill.get("description"):
            errors.append(f"스킬 '{skill.get('name')}'에 description이 없습니다.")
        if not skill["procedure"]:
            errors.append(f"스킬 '{skill.get('name')}'에 procedure(절차)가 비어 있습니다.")


def _check_hooks(bp: dict[str, Any], errors: list[str], warnings: list[str]) -> None:
    for hook in bp["hooks"]:
        _check_name("훅", hook.get("name"), errors)
        event, kind = hook.get("event"), hook.get("kind")
        if event not in VALID_EVENTS:
            errors.append(f"훅 '{hook.get('name')}'의 event '{event}'은(는) 지원하지 않습니다.")
            continue
        if kind not in VALID_HOOK_KINDS:
            errors.append(f"훅 '{hook.get('name')}'의 kind는 {sorted(VALID_HOOK_KINDS)} 중 하나여야 합니다.")
            continue
        if event not in KIND_EVENTS[kind]:
            errors.append(
                f"훅 '{hook['name']}': kind '{kind}'은(는) {sorted(KIND_EVENTS[kind])} 이벤트에서만 동작합니다."
            )
        config = hook["config"]
        if kind == "guard":
            patterns = config.get("patterns") or []
            if not patterns:
                errors.append(f"guard 훅 '{hook['name']}'에 config.patterns가 없습니다.")
            for pattern in patterns:
                try:
                    re.compile(pattern)
                except re.error as exc:
                    errors.append(f"guard 훅 '{hook['name']}'의 정규식 '{pattern}' 오류: {exc}")
        if kind == "validate-output" and not config.get("required_sections"):
            errors.append(f"validate-output 훅 '{hook['name']}'에 config.required_sections가 없습니다.")
        for key in ("log_file", "context_file"):
            if config.get(key) and not is_safe_relative(config[key]):
                errors.append(f"훅 '{hook['name']}'의 {key}는 프로젝트 안의 상대 경로여야 합니다(절대 경로·드라이브·..금지).")
        if kind == "inject-context" and not (config.get("text") or config.get("context_file")):
            errors.append(f"inject-context 훅 '{hook['name']}'에 config.text 또는 context_file이 필요합니다.")
        if event in {"PreToolUse", "PostToolUse"} and not hook.get("matcher"):
            warnings.append(f"훅 '{hook['name']}'에 matcher가 없어 모든 도구 호출마다 실행됩니다.")


def _check_workflow(bp: dict[str, Any], errors: list[str], warnings: list[str]) -> None:
    workflow = bp["workflow"]
    if not workflow:
        errors.append("workflow가 비어 있습니다. 최소 1개 단계가 필요합니다.")
        return
    agent_names = {a.get("name") for a in bp["agents"]}
    skill_names = {s.get("name") for s in bp["skills"]}
    seen: set[str] = set()
    for step in workflow:
        sid = step.get("id")
        if not isinstance(sid, str) or not STEP_ID_RE.fullmatch(sid):
            errors.append(f"단계 id '{sid}'이(가) 올바르지 않습니다.")
        elif sid in seen:
            errors.append(f"단계 id '{sid}'이(가) 중복됩니다.")
        else:
            seen.add(sid)
        if not step.get("name"):
            errors.append(f"단계 '{sid}'에 name이 없습니다.")
        owner_type, owner = step.get("owner_type"), step.get("owner")
        if owner_type not in VALID_OWNER_TYPES:
            errors.append(f"단계 '{sid}'의 owner_type은 {sorted(VALID_OWNER_TYPES)} 중 하나여야 합니다.")
        elif owner_type == "agent" and owner not in agent_names:
            errors.append(f"단계 '{sid}'의 담당 에이전트 '{owner}'이(가) agents에 없습니다.")
        elif owner_type == "skill" and owner not in skill_names:
            errors.append(f"단계 '{sid}'의 담당 스킬 '{owner}'이(가) skills에 없습니다.")
    used_skills = {s for a in bp["agents"] for s in a["skills"]} | {
        s.get("owner") for s in workflow if s.get("owner_type") == "skill"
    }
    for name in sorted(skill_names - used_skills):
        warnings.append(f"스킬 '{name}'은(는) 어떤 에이전트에도 장착되지 않고 어떤 단계에서도 쓰이지 않습니다.")
    declared_mcp = {m.get("server") for m in bp["mcp"]}
    used_mcp = {
        str(t).split("__")[1]
        for a in bp["agents"]
        for t in a["tools"]
        if str(t).startswith("mcp__") and str(t).count("__") >= 2
    }
    for server in sorted(used_mcp - declared_mcp):
        warnings.append(f"MCP 서버 '{server}'의 설명(mcp[].title·purpose·status)이 없습니다. 조직도 설명란이 비게 됩니다.")
    used_agents = {s.get("owner") for s in workflow if s.get("owner_type") == "agent"}
    for name in sorted(agent_names - used_agents):
        warnings.append(f"에이전트 '{name}'은(는) 어떤 단계에서도 쓰이지 않습니다.")
    if not any(a["is_reviewer"] for a in bp["agents"]):
        warnings.append("검수 전담 에이전트(is_reviewer=true)가 없습니다. 작성·검수 분리를 권장합니다.")


def validate_blueprint(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str], list[str]]:
    """(정규화된 블루프린트, 오류 목록, 경고 목록)을 돌려준다."""
    bp = normalize(raw)
    errors: list[str] = []
    warnings: list[str] = []
    _check_project(bp, errors)
    _check_name("오케스트레이터", bp["orchestrator"].get("name"), errors)
    _check_agents(bp, errors, warnings)
    _check_skills(bp, errors, warnings)
    if bp["research"]["depth"] not in RESEARCH_DEPTHS:
        errors.append(f"research.depth는 {sorted(RESEARCH_DEPTHS)} 중 하나여야 합니다.")
    _check_hooks(bp, errors, warnings)
    _check_workflow(bp, errors, warnings)

    names = [bp["orchestrator"]["name"], *(s.get("name") for s in bp["skills"])]
    if len(names) != len(set(names)):
        errors.append("오케스트레이터 이름과 스킬 이름이 겹칩니다(같은 skills 폴더에 생성됨).")
    agent_list = [a.get("name") for a in bp["agents"]]
    if len(agent_list) != len(set(agent_list)):
        errors.append("에이전트 이름이 중복됩니다.")
    hook_list = [h.get("name") for h in bp["hooks"]]
    if len(hook_list) != len(set(hook_list)):
        errors.append("훅 이름이 중복됩니다.")
    return bp, errors, warnings


def roi_summary(bp: dict[str, Any]) -> dict[str, float]:
    explicit = [s for s in bp.get("as_is") or [] if isinstance(s, dict)]
    as_is = (
        sum(float(s.get("minutes") or 0) for s in explicit)
        if explicit
        else sum(float(s.get("as_is_minutes") or 0) for s in bp["workflow"])
    )
    to_be = sum(float(s.get("to_be_minutes") or 0) for s in bp["workflow"])
    runs = float(bp["project"]["runs_per_month"])
    saved_hours = max(as_is - to_be, 0) * runs / 60
    ratio = (1 - to_be / as_is) * 100 if as_is else 0.0
    return {
        "as_is_minutes": as_is,
        "to_be_minutes": to_be,
        "runs_per_month": runs,
        "saved_hours_per_month": round(saved_hours, 1),
        "reduction_percent": round(ratio, 1),
    }
