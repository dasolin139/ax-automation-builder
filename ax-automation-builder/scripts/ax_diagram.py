"""마크다운용 Mermaid 도해(오케스트레이터 SKILL.md·blueprint.md). HTML 도해는 ax_visual.py가 만든다."""
from __future__ import annotations

from typing import Any

from ax_blueprint import roi_summary

ICON = {"agent": "🤖", "skill": "📘", "human": "👤", "tool": "🔧"}
CLASS_DEFS = [
    "classDef agent fill:#E8F0FE,stroke:#3B6FD8,color:#14213D",
    "classDef skill fill:#E6F6EC,stroke:#2E8B57,color:#123524",
    "classDef human fill:#FFF1DF,stroke:#D9822B,color:#3D2306",
    "classDef tool fill:#F1E8FF,stroke:#7E4FD0,color:#2A1450",
    "classDef gate fill:#FFFFFF,stroke:#D9822B,stroke-dasharray:4 3,color:#3D2306",
    "classDef term fill:#F2F2F2,stroke:#888888,color:#222222",
]
MODE_LABEL = {True: "AI+사람 확인", False: "자동"}


def _label(text: str) -> str:
    """Mermaid 따옴표 라벨 안에서 안전한 문자열."""
    return str(text).replace('"', "#quot;").replace("\n", " ")


def _node_id(prefix: str, raw: str) -> str:
    safe = "".join(ch if ch.isalnum() else "_" for ch in raw)
    return f"{prefix}_{safe}"


def _stages(workflow: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """연속된 같은 parallel_group 단계를 하나의 묶음으로."""
    stages: list[list[dict[str, Any]]] = []
    for step in workflow:
        group = step.get("parallel_group")
        if stages and group and stages[-1][0].get("parallel_group") == group:
            stages = [*stages[:-1], [*stages[-1], step]]
        else:
            stages = [*stages, [step]]
    return stages


def workflow_mermaid(bp: dict[str, Any]) -> str:
    trigger = {"manual": "수동 실행", "schedule": "예약 실행", "event": "이벤트 발생"}
    start = f"/{bp['orchestrator']['name']} · {trigger.get(bp['project']['trigger'], '실행')}"
    lines = ["flowchart LR", f'  START(["▶ {_label(start)}"]):::term']
    prev_ids = ["START"]
    for idx, stage in enumerate(_stages(bp["workflow"])):
        human_gate = all(s["owner_type"] == "human" and s["approval"] for s in stage)
        ids = []
        for step in stage:
            nid = _node_id("S", step["id"])
            owner = step.get("owner") or {"human": "담당자", "tool": "도구"}.get(step["owner_type"], "")
            text = f"{ICON[step['owner_type']]} {step['name']}<br/>{owner}"
            shape = f'{{"✅ {_label(text)}"}}' if human_gate else f'["{_label(text)}"]'
            lines.append(f"  {nid}{shape}:::{'gate' if human_gate else step['owner_type']}")
            ids.append(nid)
        lines.extend(f"  {p} --> {n}" for p in prev_ids for n in ids)
        if human_gate:
            # 사람이 맡는 확인 단계 자체가 게이트: 수정 요청은 직전 단계로 되돌린다
            if prev_ids != ["START"]:
                lines.extend(f"  {n} -.->|수정 요청| {prev_ids[0]}" for n in ids)
            prev_ids = ids
        elif any(s["approval"] for s in stage):
            gate = f"G{idx}"
            lines.append(f'  {gate}{{"✅ 사람 확인"}}:::gate')
            lines.extend(f"  {n} --> {gate}" for n in ids)
            lines.append(f"  {gate} -.->|수정 요청| {ids[0]}")
            prev_ids = [gate]
        else:
            prev_ids = ids
    lines.append('  END(["■ 완료 보고"]):::term')
    lines.extend(f"  {p} --> END" for p in prev_ids)
    return "\n".join([*lines, *(f"  {c}" for c in CLASS_DEFS)])


def architecture_mermaid(bp: dict[str, Any]) -> str:
    orch = bp["orchestrator"]["name"]
    lines = [
        "flowchart TB",
        f'  USER(["👤 {_label(bp["project"]["owner_role"])}"]):::human',
        f'  ORCH[["🎯 오케스트레이터 스킬<br/>/{_label(orch)}"]]:::term',
        f'  USER -->|"/{_label(orch)}"| ORCH',
    ]
    if bp["agents"]:
        lines.append('  subgraph AG["🤖 서브에이전트 (각자 독립 컨텍스트)"]')
        for agent in bp["agents"]:
            tag = " · 검수" if agent["is_reviewer"] else ""
            text = f"{agent['name']}<br/>{agent['model']}{tag}"
            lines.append(f'    {_node_id("A", agent["name"])}["{_label(text)}"]:::agent')
        lines.append("  end")
        lines.extend(f'  ORCH --> {_node_id("A", a["name"])}' for a in bp["agents"])
    if bp["skills"]:
        lines.append('  subgraph SK["📘 스킬 (재사용 절차·기준)"]')
        lines.extend(
            f'    {_node_id("K", s["name"])}["{_label(s["name"])}"]:::skill' for s in bp["skills"]
        )
        lines.append("  end")
        for step in bp["workflow"]:
            if step["owner_type"] == "skill":
                lines.append(f'  ORCH -.-> {_node_id("K", step["owner"])}')
        for agent in bp["agents"]:
            lines.extend(
                f'  {_node_id("A", agent["name"])} -.->|참조| {_node_id("K", s)}' for s in agent["skills"]
            )
    if bp["hooks"]:
        lines.append('  subgraph HK["⚙️ 훅 (매번 자동 실행되는 규칙)"]')
        for hook in bp["hooks"]:
            text = f"{hook['name']}<br/>{hook['event']}"
            lines.append(f'    {_node_id("H", hook["name"])}["{_label(text)}"]:::tool')
        lines.append("  end")
        lines.append("  HK -. 도구 호출·종료 시점 감시 .-> ORCH")
    lines.append(f'  WS[("📁 {_label(bp["project"]["workspace"])}")]:::term')
    lines.append("  ORCH --> WS")
    return "\n".join([*lines, *(f"  {c}" for c in CLASS_DEFS)])


def _workflow_rows(bp: dict[str, Any]) -> list[tuple[str, ...]]:
    rows = []
    for idx, step in enumerate(bp["workflow"], 1):
        owner = step.get("owner") or {"human": "담당자", "tool": "도구"}.get(step["owner_type"], "-")
        rows.append(
            (
                str(idx),
                step["name"],
                f"{ICON[step['owner_type']]} {owner}",
                MODE_LABEL[bool(step["approval"])],
                f"{step['as_is_minutes']}분 → {step['to_be_minutes']}분",
            )
        )
    return rows


def render_blueprint_md(bp: dict[str, Any], files: list[str]) -> str:
    roi = roi_summary(bp)
    rows = "\n".join("| " + " | ".join(r) + " |" for r in _workflow_rows(bp))
    tree = "\n".join(f"- `{f}`" for f in files)
    return f"""# {bp['project']['title']} — AX 설계서

- 담당 업무: {bp['project']['owner_role']}
- 목표: {bp['project']['goal']}
- 실행: `/{bp['orchestrator']['name']}` · 월 {roi['runs_per_month']:g}회 예상
- 예상 효과: 1회 {roi['as_is_minutes']:g}분 → {roi['to_be_minutes']:g}분 ({roi['reduction_percent']:g}% 단축), 월 약 {roi['saved_hours_per_month']:g}시간 절감

## To-Be 업무 흐름

```mermaid
{workflow_mermaid(bp)}
```

## 시스템 구조

```mermaid
{architecture_mermaid(bp)}
```

## 단계별 분담

| # | 단계 | 담당 | 방식 | 소요 시간(As-Is → To-Be) |
|---|---|---|---|---|
{rows}

## 생성된 파일

{tree}
"""
