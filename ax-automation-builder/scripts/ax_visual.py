"""AX 도해 HTML 렌더러.

- workflow.html : As-Is/To-Be 업무 흐름도(담당별 줄 공정표) + 자동화 적합도 진단
- team.html     : AI 팀 조직도(사원증 카드) + 공용 스킬 + 자동 규칙(훅)
- diagram.html  : 위 두 장 + 구성요소·파일 목록을 합친 종합 설계도

외부 라이브러리·CDN 스크립트 없이 열리는 단일 파일이다(글꼴만 온라인이면 Pretendard).
Phase 2처럼 에이전트가 아직 정해지지 않은 초안 블루프린트도 그릴 수 있게 모든 필드를 느슨하게 읽는다.
"""
from __future__ import annotations

import html
import json
import re
from typing import Any

from ax_blueprint import is_safe_url, roi_summary

# ── 공통 ────────────────────────────────────────────────────────────────

ICON_PATHS = {
    "human": '<circle cx="12" cy="8" r="3.6"/><path d="M4.5 20.5c.6-4 3.8-6 7.5-6s6.9 2 7.5 6"/>',
    "lead": '<path d="M6 21V3.5"/><path d="M6 4h11.5l-2.6 4 2.6 4H6"/>',
    "agent": '<rect x="4.5" y="7.5" width="15" height="11.5" rx="3"/><path d="M12 7.5V4"/>'
    '<circle cx="12" cy="3.4" r="1"/><circle cx="9.3" cy="13" r="1.1"/><circle cx="14.7" cy="13" r="1.1"/>',
    "tool": '<path d="M14.6 5.2a4.2 4.2 0 0 0-5.3 5.3L4 15.8 7.2 19l5.3-5.3a4.2 4.2 0 0 0 5.3-5.3l-2.6 2.6-2.4-.6-.6-2.4z"/>',
    "skill": '<path d="M5 4.5h9.5A3.5 3.5 0 0 1 18 8v12H8.5A3.5 3.5 0 0 1 5 16.5z"/><path d="M5 16.5A3.5 3.5 0 0 1 8.5 13H18"/>',
    "hook": '<path d="M12 3.2 19.5 6v6c0 4.6-3.2 7.7-7.5 8.8C7.7 19.7 4.5 16.6 4.5 12V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>',
    "gate": '<path d="M12 3 21 12 12 21 3 12z"/><path d="m8.6 12 2.3 2.3 4.5-4.6"/>',
    "plug": '<path d="M9 3v5M15 3v5"/><path d="M6.5 8h11v3a5.5 5.5 0 0 1-11 0z"/><path d="M12 16.5V21"/>',
    "folder": '<path d="M3.5 7.5A2 2 0 0 1 5.5 5.5h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
}

LANES = [
    ("human", "사람", "확인·결정"),
    ("lead", "지휘", "오케스트레이터·스킬"),
    ("agent", "AI 팀원", "서브에이전트"),
    ("tool", "도구", "명령·외부 서비스"),
]
LANE_OF = {"human": "human", "skill": "lead", "agent": "agent", "tool": "tool"}

TOOL_KO = {
    "Read": "읽기", "Write": "쓰기", "Edit": "고치기", "Glob": "파일 찾기", "Grep": "내용 찾기",
    "Bash": "명령 실행", "WebSearch": "웹 검색", "WebFetch": "웹 읽기", "Skill": "스킬 사용",
    "Agent": "하위 위임", "TodoWrite": "할 일 관리", "NotebookEdit": "노트북 편집", "AskUserQuestion": "질문",
}
MODEL_RANK = {
    "haiku": ("실무", "빠르고 저렴한 정리·분류"),
    "sonnet": ("주력", "작성·분석의 기본 모델"),
    "opus": ("선임", "검수·어려운 판단"),
    "fable": ("수석", "가장 어려운 판단"),
    "inherit": ("기본", "대화 중인 모델을 따름"),
}
EVENT_KO = {
    "PreToolUse": "도구 실행 직전", "PostToolUse": "도구 실행 직후", "UserPromptSubmit": "요청을 입력할 때",
    "Stop": "작업이 끝날 때", "SubagentStop": "팀원이 끝날 때", "SubagentStart": "팀원이 시작할 때",
    "SessionStart": "세션 시작", "SessionEnd": "세션 종료", "Notification": "알림이 뜰 때",
    "PreCompact": "대화 압축 직전", "PostCompact": "대화 압축 직후",
    "PostToolUseFailure": "도구 실패 직후", "StopFailure": "오류로 끝날 때",
}
KIND_KO = {"guard": "차단", "validate-output": "형식 검사", "log": "기록", "notify": "알림", "inject-context": "맥락 주입"}
CLASS_STYLE = {"AI 위임": "agent", "AI 초안 + 사람 확인": "mixed", "사람 유지": "human"}


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def icon(kind: str, cls: str = "ico") -> str:
    return (
        f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICON_PATHS[kind]}</svg>'
    )


def _minutes(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _fmt_min(value: float) -> str:
    return f"{value:g}분"


def _agent_map(bp: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {a.get("name"): a for a in bp.get("agents") or []}


def _owner_type(step: dict[str, Any]) -> str:
    kind = step.get("owner_type") or "agent"
    return kind if kind in LANE_OF else "agent"


def _owner_label(step: dict[str, Any], agents: dict[str, dict[str, Any]]) -> str:
    kind = _owner_type(step)
    owner = step.get("owner") or ""
    if kind == "agent" and owner in agents:
        return agents[owner].get("role") or agents[owner].get("title") or owner
    if kind == "human":
        return owner or "담당자"
    if kind == "tool":
        return owner or "명령 실행"
    return owner or "-"


def _stages(workflow: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """연속된 같은 parallel_group 단계를 한 묶음으로."""
    stages: list[list[dict[str, Any]]] = []
    for step in workflow:
        group = step.get("parallel_group")
        if stages and group and stages[-1][0].get("parallel_group") == group:
            stages = [*stages[:-1], [*stages[-1], step]]
        else:
            stages = [*stages, [step]]
    return stages


def as_is_steps(bp: dict[str, Any]) -> list[dict[str, Any]]:
    """As-Is 단계: 블루프린트의 as_is가 있으면 그것, 없으면 workflow의 as_is_minutes로 추정."""
    explicit = [s for s in bp.get("as_is") or [] if isinstance(s, dict) and s.get("name")]
    if explicit:
        return [{"name": s["name"], "minutes": _minutes(s.get("minutes")), "note": s.get("note", "")} for s in explicit]
    return [
        {"name": s.get("name", ""), "minutes": _minutes(s.get("as_is_minutes")), "note": ""}
        for s in bp.get("workflow") or []
        if _minutes(s.get("as_is_minutes")) > 0
    ]


def _score(step: dict[str, Any]) -> dict[str, Any] | None:
    raw = step.get("score")
    if not isinstance(raw, dict):
        return None
    vals = {k: int(_minutes(raw.get(k, raw.get(k.lower())))) for k in "RCDJE"}
    total = vals["R"] + vals["C"] + vals["D"] + (6 - vals["J"]) + (6 - vals["E"])
    auto = "AI 위임" if total >= 20 else "AI 초안 + 사람 확인" if total >= 14 else "사람 유지"
    return {**vals, "total": total, "class": step.get("classification") or auto, "reason": step.get("reason", "")}


# ── 스타일·스크립트 ─────────────────────────────────────────────────────

CSS = r"""
:root{
  --paper:#F3F5F8;--surface:#FFFFFF;--ink:#172030;--muted:#5A6476;--faint:#8B94A3;--line:#DCE1E8;--wire:#9AA4B4;
  --agent:#4656D6;--agent-soft:#ECEEFD;--skill:#0E8C7D;--skill-soft:#E2F4F1;
  --human:#C97A12;--human-soft:#FCF0DD;--tool:#7652C4;--tool-soft:#F0EBFA;--lead:#25324A;--lead-soft:#E7EBF2;
  --stamp:#C2413A;--asis:#B9C0CB;--radius-l:18px;--radius-m:12px;--radius-s:8px;
  --shadow:0 1px 0 rgba(23,32,48,.04),0 6px 18px -10px rgba(23,32,48,.22);
}
@media (prefers-color-scheme:dark){:root{
  --paper:#0E131B;--surface:#171F2B;--ink:#E6EBF2;--muted:#A2ACBB;--faint:#76808F;--line:#2A3443;--wire:#5D6879;
  --agent:#8C98FF;--agent-soft:rgba(140,152,255,.13);--skill:#4FD0BE;--skill-soft:rgba(79,208,190,.12);
  --human:#F2AE4B;--human-soft:rgba(242,174,75,.13);--tool:#B79CF5;--tool-soft:rgba(183,156,245,.13);
  --lead:#C9D3E3;--lead-soft:rgba(201,211,227,.1);--stamp:#FF7B70;--asis:#465163;
  --shadow:0 1px 0 rgba(0,0,0,.3),0 10px 24px -14px rgba(0,0,0,.7);
}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);
  font:15px/1.65 "Pretendard Variable",Pretendard,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,sans-serif;
  font-feature-settings:"tnum" 1;word-break:keep-all}
a{color:var(--agent)}
a:focus-visible,button:focus-visible,summary:focus-visible{outline:2px solid var(--agent);outline-offset:2px;border-radius:4px}
.wrap{max-width:1240px;margin:0 auto;padding:28px 22px 80px}
.topbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;margin-bottom:34px}
.brand{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:13px;font-weight:600}
.brand .ico{width:20px;height:20px;color:var(--agent)}
.nav{display:flex;gap:4px;background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:4px}
.nav a{padding:6px 14px;border-radius:999px;color:var(--muted);text-decoration:none;font-size:13.5px;font-weight:600}
.nav a[aria-current=page]{background:var(--ink);color:var(--paper)}
h1{font-size:clamp(26px,3.4vw,38px);line-height:1.25;letter-spacing:-.025em;margin:0 0 10px;font-weight:800}
.lede{color:var(--muted);max-width:68ch;margin:0;font-size:16px}
h2{font-size:20px;letter-spacing:-.015em;margin:0;font-weight:750}
.sec{margin-top:56px}
.sec-head{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:8px 20px;margin-bottom:16px}
.sec-head p{margin:0;color:var(--muted);font-size:14px;max-width:70ch}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius-l);box-shadow:var(--shadow)}
.ico{width:16px;height:16px;flex:none}

/* ROI 비교 */
.roi{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:28px 40px;align-items:end;margin-top:30px;padding:28px}
.roi-big{font-size:clamp(34px,5vw,56px);font-weight:800;letter-spacing:-.04em;line-height:1}
.roi-big .from{color:var(--faint);font-weight:700}
.roi-big .arrow{color:var(--faint);font-weight:400;margin:0 .18em}
.roi-big small{font-size:.38em;font-weight:700;letter-spacing:0;color:var(--muted);margin-left:.3em}
.roi-facts{display:flex;gap:26px;flex-wrap:wrap}
.fact b{display:block;font-size:22px;font-weight:800;letter-spacing:-.02em}
.fact span{font-size:12.5px;color:var(--muted)}
.bars{grid-column:1/-1;display:grid;grid-template-columns:64px 1fr;gap:10px 14px;align-items:center}
.bar-label{font-size:12.5px;font-weight:700;color:var(--muted)}
.bar{display:flex;height:34px;border-radius:9px;overflow:hidden;gap:2px;min-width:0}
.seg{display:flex;align-items:center;padding:0 9px;font-size:12px;font-weight:650;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis;min-width:6px;color:#fff}
.seg.asis{background:var(--asis);color:var(--ink)}
.seg.agent{background:var(--agent)}.seg.lead{background:var(--skill)}.seg.human{background:var(--human)}.seg.tool{background:var(--tool)}
.bar-note{grid-column:2;font-size:12px;color:var(--faint);margin-top:-4px}

/* As-Is 체인 */
.chain{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:18px 20px}
.chip-step{display:flex;align-items:baseline;gap:8px;padding:8px 13px;border-radius:10px;background:var(--paper);
  border:1px dashed var(--line);font-size:14px;font-weight:600}
.chip-step em{font-style:normal;color:var(--muted);font-weight:500;font-size:12.5px}
.chain .sep{color:var(--faint)}

/* 공정표(세로 스윔레인: 열 = 담당, 행 = 순서) */
.lanes-scroll{overflow-x:auto;padding:18px 18px 8px;-webkit-overflow-scrolling:touch}
.lanes{position:relative;display:grid;grid-template-columns:repeat(var(--lanes),minmax(210px,1fr)) 150px;grid-template-rows:auto repeat(var(--rows),auto);
  column-gap:26px;row-gap:34px;min-width:calc(var(--lanes)*236px + 150px);padding-bottom:22px}
.wires{position:absolute;inset:0;pointer-events:none;overflow:visible;z-index:1}
.lane-band{grid-row:1/-1;border-radius:var(--radius-m);margin-bottom:-22px;z-index:0}
.lane-band.human{background:var(--human-soft)}.lane-band.lead{background:var(--lead-soft)}
.lane-band.agent{background:var(--agent-soft)}.lane-band.tool{background:var(--tool-soft)}
.lane-label{grid-row:1;z-index:3;display:flex;flex-direction:column;align-items:center;gap:1px;padding:16px 10px 2px;
  font-weight:750;font-size:14.5px;text-align:center}
.lane-label .t{display:flex;align-items:center;gap:7px}
.lane-label small{color:var(--muted);font-weight:500;font-size:11.5px}
.lane-label.human{color:var(--human)}.lane-label.lead{color:var(--lead)}.lane-label.agent{color:var(--agent)}.lane-label.tool{color:var(--tool)}
.gutter-label{grid-row:1;grid-column:-2;align-self:end;font-size:11.5px;color:var(--faint);padding:0 0 2px 14px}
.cell{position:relative;z-index:2;display:flex;flex-direction:column;align-items:center;gap:12px;padding:0 16px}
.cell>*{width:100%;max-width:290px}
.node{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius-m);padding:11px 14px 12px;
  box-shadow:var(--shadow);border-left:4px solid var(--wire)}
.node.agent{border-left-color:var(--agent)}.node.lead{border-left-color:var(--skill)}
.node.human{border-left-color:var(--human)}.node.tool{border-left-color:var(--tool)}
.node-top{display:flex;justify-content:space-between;align-items:center;font-size:11.5px;color:var(--muted);font-weight:650}
.num{display:inline-grid;place-items:center;min-width:20px;height:20px;padding:0 5px;border-radius:6px;background:var(--paper);
  color:var(--ink);font-size:11.5px;font-weight:800}
.node-name{font-size:14.5px;font-weight:750;line-height:1.35;margin:6px 0 2px;letter-spacing:-.01em}
.node-owner{font-size:12.5px;color:var(--muted)}
.files{display:flex;flex-wrap:wrap;gap:4px;margin-top:8px}
.file{font-size:11px;padding:1px 7px;border-radius:5px;background:var(--paper);color:var(--muted);border:1px solid var(--line)}
.node.gate{border:1.5px solid var(--human);background:var(--surface);text-align:center;padding:12px 12px 14px;
  border-radius:var(--radius-m) var(--radius-m) 40px 40px}
.node.gate .ico{width:24px;height:24px;color:var(--human);margin:0 auto 4px;display:block}
.node.gate .node-name{margin:0}
.node.gate small{display:block;color:var(--muted);font-size:11.5px;margin-top:2px}
.term{display:flex;flex-direction:column;justify-content:center;align-items:center;gap:1px;padding:10px 16px;border-radius:22px;
  font-weight:750;font-size:14px;background:var(--ink);color:var(--paper);box-shadow:var(--shadow);text-align:center;word-break:break-all}
.para{position:relative;display:flex;flex-direction:column;gap:10px;padding:26px 10px 10px;border:1.5px dashed var(--wire);
  border-radius:16px;background:var(--surface)}
.para-label{position:absolute;top:6px;left:12px;font-size:11.5px;font-weight:700;color:var(--muted)}
.para .node{box-shadow:none}
.term.end{background:var(--surface);color:var(--ink);border:1.5px solid var(--ink)}
.term small{font-weight:500;opacity:.75;font-size:12px}
.wire-label{font:650 11.5px "Pretendard Variable",Pretendard,"Malgun Gothic",sans-serif;fill:var(--human)}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;padding:12px 20px 16px;border-top:1px solid var(--line);font-size:12.5px;color:var(--muted)}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend i{width:22px;height:0;border-top:2px solid var(--wire);display:inline-block}
.legend i.back{border-top:2px dashed var(--human)}
.dot{width:10px;height:10px;border-radius:3px;display:inline-block}
.dot.agent{background:var(--agent)}.dot.lead{background:var(--skill)}.dot.human{background:var(--human)}.dot.tool{background:var(--tool)}

/* 표 */
.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:11px 14px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12.5px;color:var(--muted);font-weight:650;white-space:nowrap}
tbody tr:last-child td{border-bottom:0}
td.n{text-align:center;font-weight:700;white-space:nowrap}
.meter{display:flex;align-items:center;gap:8px;white-space:nowrap}
.meter i{display:block;width:64px;height:6px;border-radius:9px;background:var(--line);overflow:hidden}
.meter i::after{content:"";display:block;height:100%;width:var(--w);background:var(--ink);border-radius:9px}
.pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:700;white-space:nowrap}
.pill.agent{background:var(--agent-soft);color:var(--agent)}.pill.mixed{background:var(--skill-soft);color:var(--skill)}
.pill.human{background:var(--human-soft);color:var(--human)}

/* 조직도: 오케스트레이터·서브에이전트·스킬·훅·MCP를 한 장에 */
.org{padding:40px 18px 34px;overflow-x:auto}
.org-inner{position:relative;display:flex;flex-direction:column;align-items:center;min-width:max-content;padding:0 10px}
.tree,.tu{list-style:none;margin:0;padding:0}
.tree{display:flex;justify-content:center;position:relative;z-index:2}
.tu{display:flex;justify-content:center;padding-top:28px;position:relative}
.tn{position:relative;padding:28px 9px 0;display:flex;flex-direction:column;align-items:center}
.tree>.tn{padding-top:0}
.tn::before,.tn::after{content:"";position:absolute;top:0;width:50%;height:28px;border-top:1.5px solid var(--wire)}
.tn::before{right:50%}.tn::after{left:50%;border-left:1.5px solid var(--wire)}
.tn:only-child::before,.tn:only-child::after{display:none}
.tn:first-child::before,.tn:last-child::after{border-top:0}
.tn:last-child::before{border-right:1.5px solid var(--wire);border-radius:0 10px 0 0}
.tn:first-child::after{border-radius:10px 0 0 0}
.tree>.tn::before,.tree>.tn::after{display:none}
.tu::before{content:"";position:absolute;top:0;left:50%;height:28px;border-left:1.5px solid var(--wire)}
.solo-line{position:absolute;top:0;left:50%;height:28px;border-left:1.5px solid var(--wire)}
.person{display:flex;align-items:center;gap:12px;padding:12px 20px 12px 14px;border-radius:999px;
  background:var(--surface);border:1.5px solid var(--human);box-shadow:var(--shadow)}
.person .av{display:grid;place-items:center;width:38px;height:38px;border-radius:50%;background:var(--human-soft);color:var(--human)}
.person .av .ico{width:22px;height:22px}
.person b{display:block;font-size:15px}.person span{font-size:12.5px;color:var(--muted)}
.hook-frame{position:relative;border:1.5px dashed var(--tool);border-radius:26px;padding:36px 20px 26px;
  display:flex;flex-direction:column;align-items:center}
.hook-frame::before{content:"";position:absolute;top:0;left:50%;height:36px;border-left:1.5px solid var(--wire)}
.hook-legend{position:absolute;top:-13px;left:24px;display:flex;align-items:center;gap:6px;padding:3px 12px 3px 9px;
  border-radius:999px;background:var(--surface);border:1.5px solid var(--tool);color:var(--tool);font-size:12.5px;font-weight:750}
.hook-legend .ico{width:15px;height:15px}
.hook-legend span{color:var(--muted);font-weight:500}
.conductor{width:min(560px,86vw);padding:18px 22px;border-radius:var(--radius-l);background:var(--lead);color:var(--paper);
  box-shadow:var(--shadow);text-align:left}
.conductor .row{display:flex;align-items:center;gap:10px;font-size:12.5px;opacity:.8;font-weight:600}
.conductor .row .ico{width:18px;height:18px}
.conductor h3{margin:6px 0 4px;font-size:20px;letter-spacing:-.02em}
.conductor p{margin:0;font-size:13.5px;opacity:.85;line-height:1.55}
.conductor .duties{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}
.conductor .duties span{font-size:12px;padding:3px 10px;border-radius:999px;background:rgba(255,255,255,.13)}
.conductor .cond-slot{display:flex;flex-wrap:wrap;align-items:center;gap:5px;margin-top:10px;font-size:12px}
.conductor .cond-slot>i{font-style:normal;opacity:.7;margin-right:2px}
.conductor .cond-slot .sk,.conductor .cond-slot .hk{background:rgba(255,255,255,.13);color:var(--paper)}
@media (prefers-color-scheme:dark){.conductor .duties span,.conductor .cond-slot .sk,.conductor .cond-slot .hk{background:rgba(0,0,0,.14)}}
.badge{position:relative;width:244px;background:var(--surface);border:1px solid var(--line);border-radius:16px;
  box-shadow:var(--shadow);padding:0 0 14px;text-align:left;overflow:hidden}
.badge .strap{height:30px;background:var(--agent);position:relative}
.badge .strap::after{content:"";position:absolute;left:50%;top:9px;width:38px;height:9px;margin-left:-19px;border-radius:9px;
  background:var(--surface);opacity:.92}
.badge.reviewer .strap{background:var(--stamp)}
.badge .body{padding:14px 15px 0}
.badge .face{display:grid;place-items:center;width:44px;height:44px;border-radius:12px;background:var(--agent-soft);color:var(--agent);
  margin-top:-36px;border:3px solid var(--surface);position:relative}
.badge.reviewer .face{background:var(--human-soft);color:var(--stamp)}
.badge .face .ico{width:24px;height:24px}
.badge h4{margin:10px 0 0;font-size:16.5px;letter-spacing:-.02em;line-height:1.3}
.badge .id{font-size:12px;color:var(--faint);word-break:break-all}
.badge .mission{font-size:12.6px;color:var(--muted);margin:8px 0 8px;line-height:1.5;
  display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.rank-line{font-size:12px;color:var(--muted)}
.rank{font-weight:800;color:var(--ink)}
.slot{margin-top:10px;padding-top:10px;border-top:1px dashed var(--line)}
.slot-h{display:flex;align-items:center;gap:6px;font-size:11.5px;font-weight:750;color:var(--muted);margin-bottom:6px}
.slot-h .ico{width:14px;height:14px}
.slot-h b{margin-left:auto;font-size:11px;padding:0 7px;border-radius:999px;background:var(--paper);color:var(--ink)}
.slot.skills .slot-h{color:var(--skill)}.slot.mcp .slot-h{color:var(--tool)}.slot.hooks .slot-h{color:var(--tool)}
.sk-list{display:flex;flex-direction:column;gap:5px}
.sk-item{padding:6px 9px;border-radius:8px;background:var(--skill-soft);font-size:12px;line-height:1.35}
.sk-item b{display:block;color:var(--ink);font-weight:700}
.sk-item em{font-style:normal;color:var(--skill);font-size:11px}
.sk-item.shared{box-shadow:inset 3px 0 0 var(--skill)}
.chips{display:flex;flex-wrap:wrap;gap:4px}
.sk,.hk,.mc{display:inline-flex;align-items:center;gap:4px;padding:1px 8px;border-radius:6px;font-size:11.5px;font-weight:650}
.sk{background:var(--skill-soft);color:var(--skill)}
.hk{background:var(--tool-soft);color:var(--tool)}
.mc{background:var(--surface);color:var(--tool);border:1px solid var(--tool)}
.hk .ico,.mc .ico{width:12px;height:12px}
.perm{padding:1px 7px;border-radius:5px;background:var(--paper);border:1px solid var(--line);color:var(--ink);font-size:11.5px}
.perms{display:flex;flex-wrap:wrap;gap:4px;margin-top:10px;padding-top:10px;border-top:1px dashed var(--line)}
.perms>i{font-style:normal;font-size:11.5px;color:var(--faint);font-weight:650;width:100%}
.stamp{position:absolute;right:12px;top:40px;width:58px;height:58px;border-radius:50%;border:2.5px solid var(--stamp);
  color:var(--stamp);display:grid;place-items:center;font-weight:800;font-size:15px;transform:rotate(-14deg);opacity:.85;
  box-shadow:inset 0 0 0 3px var(--surface),inset 0 0 0 4.5px var(--stamp)}
details.src{margin-top:10px;font-size:12px}
details.src summary{cursor:pointer;color:var(--muted);font-weight:650}
details.src ul{margin:6px 0 0;padding-left:16px}
details.src li{margin:3px 0;color:var(--muted)}
.mcp-row{position:relative;z-index:2;display:flex;flex-wrap:wrap;justify-content:center;gap:16px;margin-top:54px}
.svc{display:flex;align-items:center;gap:11px;padding:11px 16px 11px 12px;border-radius:14px;background:var(--surface);
  border:1.5px solid var(--tool);box-shadow:var(--shadow)}
.svc .av{display:grid;place-items:center;width:34px;height:34px;border-radius:10px;background:var(--tool-soft);color:var(--tool)}
.svc .av .ico{width:20px;height:20px}
.svc b{display:block;font-size:14px}.svc span{font-size:12px;color:var(--muted)}
.mcp-caption{margin-top:10px;font-size:12px;color:var(--faint)}
.st{display:inline-block;padding:0 8px;border-radius:999px;font-size:11px;font-weight:700;margin-left:4px}
.st.ok{background:var(--skill-soft);color:var(--skill)}.st.need{background:var(--human-soft);color:var(--human)}
.empty{padding:26px;text-align:center;color:var(--muted);border:1.5px dashed var(--line);border-radius:var(--radius-m);font-size:14px}
.org-legend{display:flex;flex-wrap:wrap;gap:6px 18px;padding:12px 20px 16px;border-top:1px solid var(--line);font-size:12.5px;color:var(--muted)}
.org-legend span{display:inline-flex;align-items:center;gap:6px}
.org-legend i{width:22px;height:0;display:inline-block}
.org-legend i.solid{border-top:1.5px solid var(--wire)}.org-legend i.dash{border-top:1.5px dashed var(--tool)}
/* 설명 목록 */
.ex{padding:2px 0}
.ex-row{display:grid;grid-template-columns:230px minmax(0,1fr) 230px;gap:20px;padding:16px 22px;border-bottom:1px solid var(--line)}
.ex-row:last-child{border-bottom:0}
.ex-name .ico{width:20px;height:20px;margin-bottom:4px}
.ex-name b{display:block;font-size:14.5px;line-height:1.35}
.ex-name code{font-size:12px;color:var(--faint);word-break:break-all}
.ex-name.skill .ico{color:var(--skill)}.ex-name.hook .ico,.ex-name.mcp .ico{color:var(--tool)}
.ex-body p{margin:0 0 6px;font-size:13.5px}
.ex-meta{font-size:12px;color:var(--muted)}
.ex-meta b{color:var(--ink);font-weight:650}
.ex-list{margin:6px 0 0;padding-left:18px;font-size:12.5px;color:var(--muted)}
.ex-list li{margin:2px 0}
.ex-users{display:flex;flex-wrap:wrap;gap:4px;align-content:flex-start}
.ex-users .cap{width:100%;font-size:11.5px;color:var(--faint);font-weight:650}
.ex-sub{display:flex;align-items:baseline;gap:10px;margin:30px 0 10px}
.ex-sub h3{margin:0;font-size:16px}
.ex-sub span{font-size:13px;color:var(--muted)}
.workspace{display:flex;gap:14px;align-items:flex-start;padding:16px 18px}
.workspace .ico{width:26px;height:26px;color:var(--muted)}
.workspace b{font-size:14.5px}
.foot{margin-top:60px;color:var(--faint);font-size:12.5px}
ul.plain{margin:0;padding:14px 20px 14px 36px;font-size:13.5px}
ul.plain li{margin:3px 0}
@media (max-width:760px){
  .wrap{padding:20px 14px 60px}.roi{grid-template-columns:1fr;padding:20px}.bars{grid-template-columns:52px 1fr}
  .ex-row{grid-template-columns:1fr;gap:8px}
  .lanes{grid-template-columns:repeat(var(--lanes),minmax(180px,1fr)) 120px;column-gap:16px;min-width:calc(var(--lanes)*196px + 120px)}
  .cell{padding:0 10px}
}
@media print{body{background:#fff}.nav{display:none}.panel,.node,.badge{box-shadow:none}}
"""

WIRE_JS = r"""
(function(){
  function down(x1,y1,x2,y2){
    var my=(y1+y2)/2, dx=x2-x1, r=Math.min(10,Math.abs(dx)/2,Math.abs(my-y1));
    if(Math.abs(dx)<1) return 'M'+x1+','+y1+' V'+y2;
    var s=dx>0?1:-1;
    return 'M'+x1+','+y1+' V'+(my-r)+' Q'+x1+','+my+' '+(x1+s*r)+','+my+' H'+(x2-s*r)+' Q'+x2+','+my+' '+x2+','+(my+r)+' V'+y2;
  }
  function loop(x1,y1,x2,y2,xx){
    var r=10;
    return 'M'+x1+','+y1+' H'+(xx-r)+' Q'+xx+','+y1+' '+xx+','+(y1-r)+' V'+(y2+r)+' Q'+xx+','+y2+' '+(xx-r)+','+y2+' H'+x2;
  }
  function draw(root){
    var svg=root.querySelector('svg.wires'); if(!svg) return;
    var edges=JSON.parse(document.getElementById(root.getAttribute('data-edges')).textContent);
    var box=root.getBoundingClientRect();
    svg.setAttribute('width',root.scrollWidth); svg.setAttribute('height',root.scrollHeight);
    function rect(el){var b=el.getBoundingClientRect();return {l:b.left-box.left,r:b.right-box.left,t:b.top-box.top,b:b.bottom-box.top,
      cx:(b.left+b.right)/2-box.left,cy:(b.top+b.bottom)/2-box.top};}
    function node(id){var el=root.querySelector('[data-node="'+id+'"]');return el?rect(el):null;}
    var gut=root.querySelector('.gutter-label'), gx=gut?rect(gut).l:box.width-150;
    var out='<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'+
      '<path d="M0,1 L9,5 L0,9 z" style="fill:var(--wire)"/></marker>'+
      '<marker id="ahb" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'+
      '<path d="M0,1 L9,5 L0,9 z" style="fill:var(--human)"/></marker></defs>';
    var k=0, labels='';
    edges.forEach(function(e){
      var a=node(e.from), b=node(e.to); if(!a||!b) return;
      if(e.kind==='mcp'){
        out+='<path d="'+down(a.cx,a.b,b.cx,b.t)+'" fill="none" style="stroke:var(--tool)" stroke-width="1.5" stroke-dasharray="4 4"/>'+
          '<circle cx="'+b.cx+'" cy="'+b.t+'" r="3.5" style="fill:var(--tool)"/>';
      }else if(e.kind==='flow'){
        out+='<path class="flow" d="'+down(a.cx,a.b+1,b.cx,b.t-3)+'" fill="none" style="stroke:var(--wire)" stroke-width="1.7" marker-end="url(#ah)"/>';
      }else{
        var xx=gx+4+k*10; k++;
        out+='<path d="'+loop(a.r+1,a.cy,b.r+3,b.cy,xx)+'" fill="none" style="stroke:var(--human)" stroke-width="1.6" stroke-dasharray="5 4" marker-end="url(#ahb)"/>';
        if(e.label){
          var lines=String(e.label).split('\n'), y0=(a.cy+b.cy)/2-(lines.length-1)*8;
          labels+='<text class="wire-label" x="'+(xx+8)+'" y="'+y0+'">'+lines.map(function(t,i){
            return '<tspan x="'+(xx+8)+'" dy="'+(i?16:0)+'">'+t.replace(/&/g,'&amp;').replace(/</g,'&lt;')+'</tspan>';}).join('')+'</text>';
        }
      }
    });
    svg.innerHTML=out+labels;
  }
  function all(){document.querySelectorAll('[data-edges]').forEach(draw);}
  window.addEventListener('resize',all);window.addEventListener('load',all);
  if(document.fonts&&document.fonts.ready){document.fonts.ready.then(all);}
  all();
})();
"""


# ── 업무 흐름도 ─────────────────────────────────────────────────────────


def roi_section(bp: dict[str, Any]) -> str:
    roi = roi_summary(bp)
    as_is = as_is_steps(bp)
    as_is_total = sum(s["minutes"] for s in as_is) or roi["as_is_minutes"]
    workflow = bp.get("workflow") or []
    human_minutes = sum(_minutes(s.get("to_be_minutes")) for s in workflow if _owner_type(s) == "human")
    to_be_total = roi["to_be_minutes"]
    if not as_is_total:
        return ""
    width = max(to_be_total / as_is_total * 100, 4) if to_be_total else 4
    asis_segs = "".join(
        f'<div class="seg asis" style="flex:{max(s["minutes"], 0.1):g}" title="{esc(s["name"])} {_fmt_min(s["minutes"])}">'
        f'{esc(s["name"])} {_fmt_min(s["minutes"])}</div>'
        for s in as_is
    )
    tobe_segs = "".join(
        f'<div class="seg {LANE_OF[_owner_type(s)]}" style="flex:{max(_minutes(s.get("to_be_minutes")), 0.1):g}" '
        f'title="{esc(s.get("name", ""))} {_fmt_min(_minutes(s.get("to_be_minutes")))}"></div>'
        for s in workflow
        if _minutes(s.get("to_be_minutes")) > 0
    )
    facts = [
        (f"{roi['reduction_percent']:g}%", "1회 소요 시간 단축"),
        (f"{roi['saved_hours_per_month']:g}시간", f"월 절감(월 {roi['runs_per_month']:g}회 기준)"),
        (_fmt_min(human_minutes), "사람이 직접 쓰는 시간"),
    ]
    fact_html = "".join(f'<div class="fact"><b>{esc(v)}</b><span>{esc(k)}</span></div>' for v, k in facts)
    return f"""
<div class="panel roi">
  <div class="roi-big"><span class="from">{as_is_total:g}</span><span class="arrow">→</span>{to_be_total:g}<small>분 / 1회</small></div>
  <div class="roi-facts">{fact_html}</div>
  <div class="bars">
    <div class="bar-label">지금</div><div class="bar">{asis_segs}</div>
    <div class="bar-label">자동화 후</div><div class="bar" style="width:{width:.1f}%">{tobe_segs}</div>
    <div class="bar-note">사용자가 답한 시간을 기준으로 한 추정치입니다. 첫 실행 뒤 실제 시간으로 고칩니다.</div>
  </div>
</div>"""


def as_is_section(bp: dict[str, Any]) -> str:
    steps = as_is_steps(bp)
    if not steps:
        return ""
    sep = '<span class="sep">›</span>'
    chips = sep.join(
        f'<span class="chip-step" title="{esc(s["note"])}">{esc(s["name"])}<em>{_fmt_min(s["minutes"])}</em></span>'
        for s in steps
    )
    return f"""
<section class="sec">
  <div class="sec-head"><h2>지금 일하는 방식</h2><p>모든 단계를 사람이 직접 합니다.</p></div>
  <div class="panel chain">{chips}</div>
</section>"""


def _flow_model(bp: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    agents = _agent_map(bp)
    orch = bp.get("orchestrator") or {}
    loops = orch.get("max_review_loops", 2)
    trigger = {"manual": "직접 실행", "schedule": "예약 실행", "event": "이벤트 발생"}
    nodes: list[dict[str, Any]] = [
        {"id": "n-start", "lane": "human", "col": 0, "kind": "start",
         "name": f"/{orch.get('name') or bp['project'].get('name', '')}",
         "sub": trigger.get(bp["project"].get("trigger", "manual"), "실행")}
    ]
    edges: list[dict[str, Any]] = []
    prev, col = ["n-start"], 0
    index = {id(step): i for i, step in enumerate(bp.get("workflow") or [], 1)}
    for stage in _stages(bp.get("workflow") or []):
        col += 1
        ids = []
        gate_stage = all(_owner_type(s) == "human" and s.get("approval") for s in stage)
        for step in stage:
            nid = f"n-{step.get('id') or index[id(step)]}"
            kind = _owner_type(step)
            nodes.append({
                "id": nid, "lane": LANE_OF[kind], "col": col, "kind": "gate" if gate_stage else "step",
                "type": kind, "num": index[id(step)], "name": step.get("name", ""),
                "owner": _flow_owner(step, kind, agents),
                "minutes": _minutes(step.get("to_be_minutes")),
                "files": step.get("outputs") or [],
                "reviewer": kind == "agent" and bool(agents.get(step.get("owner"), {}).get("is_reviewer")),
            })
            ids.append(nid)
        edges.extend({"from": p, "to": n, "kind": "flow"} for p in prev for n in ids)
        reviewer_ids = [n["id"] for n in nodes if n["id"] in ids and n.get("reviewer")]
        if reviewer_ids and prev != ["n-start"]:
            edges.append({"from": reviewer_ids[0], "to": prev[0], "kind": "back", "label": f"필수수정이면\n다시 작성(최대 {loops}회)"})
        if gate_stage:
            if prev != ["n-start"]:
                edges.extend({"from": n, "to": prev[0], "kind": "back", "label": "수정 요청"} for n in ids[:1])
            prev = ids
        elif any(s.get("approval") for s in stage):
            col += 1
            gid = f"n-gate{col}"
            nodes.append({"id": gid, "lane": "human", "col": col, "kind": "gate", "type": "human",
                          "name": "사람 확인", "owner": "승인해야 다음 단계로", "minutes": 0, "files": [], "num": None})
            edges.extend({"from": n, "to": gid, "kind": "flow"} for n in ids)
            edges.append({"from": gid, "to": ids[0], "kind": "back", "label": "수정 요청"})
            prev = [gid]
        else:
            prev = ids
    col += 1
    nodes.append({"id": "n-end", "lane": "lead", "col": col, "kind": "end", "name": "완료 보고", "sub": "산출물·남은 확인 사항"})
    edges.extend({"from": p, "to": "n-end", "kind": "flow"} for p in prev)
    return nodes, edges, col + 1


def _flow_owner(step: dict[str, Any], kind: str, agents: dict[str, dict[str, Any]]) -> str:
    owner = step.get("owner") or "-"
    if kind == "agent" and owner in agents:
        count = len(agents[owner].get("skills") or [])
        return f"{owner} · 스킬 {count}개" if count else owner
    if kind == "skill":
        return owner
    return _owner_label(step, agents)


def _node_html(node: dict[str, Any]) -> str:
    kind = node["kind"]
    if kind in {"start", "end"}:
        cls = "term" if kind == "start" else "term end"
        mark = "▶" if kind == "start" else "■"
        return (f'<div class="{cls}" data-node="{esc(node["id"])}">{mark} {esc(node["name"])} '
                f'<small>{esc(node["sub"])}</small></div>')
    files = "".join(f'<span class="file">{esc(f)}</span>' for f in node["files"][:4])
    files_html = f'<div class="files">{files}</div>' if files else ""
    if kind == "gate":
        minutes = f"<small>{_fmt_min(node['minutes'])}</small>" if node["minutes"] else ""
        num = f'<span class="num">{node["num"]}</span> ' if node.get("num") else ""
        return (f'<div class="node gate" data-node="{esc(node["id"])}">{icon("gate")}'
                f'<div class="node-name">{num}{esc(node["name"])}</div><small>{esc(node["owner"])}</small>{minutes}</div>')
    lane = node["lane"]
    tag = " · 검수" if node.get("reviewer") else ""
    minutes = _fmt_min(node["minutes"]) if node["minutes"] else ""
    return f"""<div class="node {lane}" data-node="{esc(node['id'])}">
  <div class="node-top"><span class="num">{node['num']}</span><span>{esc(minutes)}</span></div>
  <div class="node-name">{esc(node['name'])}</div>
  <div class="node-owner">{esc(node['owner'])}{tag}</div>{files_html}
</div>"""


def flow_section(bp: dict[str, Any], uid: str = "flow") -> str:
    nodes, edges, _ = _flow_model(bp)
    rows = max(n["col"] for n in nodes) + 1
    used = {n["lane"] for n in nodes}
    lanes = [lane for lane in LANES if lane[0] in used]
    col_of = {lane[0]: i + 1 for i, lane in enumerate(lanes)}
    parts = []
    for key, name, sub in lanes:
        c = col_of[key]
        parts.append(f'<div class="lane-band {key}" data-band="{key}" style="grid-column:{c}"></div>')
        parts.append(
            f'<div class="lane-label {key}" style="grid-column:{c}">'
            f'<span class="t">{icon(key)}{esc(name)}</span><small>{esc(sub)}</small></div>'
        )
    has_back = any(e["kind"] == "back" for e in edges)
    parts.append(f'<div class="gutter-label">{"되돌아가는 길" if has_back else ""}</div>')
    cells: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for node in nodes:
        cells.setdefault((node["lane"], node["col"]), []).append(node)
    alias: dict[str, str] = {}
    for (lane, row), group in cells.items():
        inner = "".join(_node_html(n) for n in group)
        if len(group) > 1:
            # 같은 담당 열에서 동시에 도는 단계는 한 상자로 묶고, 선은 상자에 잇는다(세로로 쌓으면 순서처럼 보임)
            gid = f"grp-{lane}-{row}"
            alias.update({n["id"]: gid for n in group})
            inner = (f'<div class="para" data-node="{gid}"><span class="para-label">동시에 실행 {len(group)}개</span>'
                     f'{inner}</div>')
        parts.append(
            f'<div class="cell" data-lane="{lane}" style="grid-column:{col_of[lane]};grid-row:{row + 2}">{inner}</div>'
        )
    if alias:
        seen, merged = set(), []
        for e in edges:
            e2 = {**e, "from": alias.get(e["from"], e["from"]), "to": alias.get(e["to"], e["to"])}
            key = (e2["from"], e2["to"], e2["kind"])
            if e2["from"] != e2["to"] and key not in seen:
                seen.add(key)
                merged.append(e2)
        edges = merged
    edges_json = json.dumps(edges, ensure_ascii=False).replace("</", "<\\/")
    legend = "".join(
        f'<span><span class="dot {k}"></span>{esc(n)}</span>' for k, n, _ in lanes
    ) + '<span><i></i>진행 방향</span><span><i class="back"></i>되돌아가는 길</span>'
    return f"""
<div class="panel">
  <div class="lanes-scroll"><div class="lanes" style="--lanes:{len(lanes)};--rows:{rows}" data-edges="{uid}-edges">
    <svg class="wires" aria-hidden="true"></svg>
    {''.join(parts)}
  </div></div>
  <div class="legend">{legend}</div>
</div>
<script type="application/json" id="{uid}-edges">{edges_json}</script>"""


def diagnosis_section(bp: dict[str, Any]) -> str:
    rows = []
    for idx, step in enumerate(bp.get("workflow") or [], 1):
        sc = _score(step)
        if not sc:
            continue
        style = CLASS_STYLE.get(sc["class"], "mixed")
        rows.append(
            f'<tr><td class="n">{idx}</td><td><b>{esc(step.get("name", ""))}</b></td>'
            + "".join(f'<td class="n">{sc[k]}</td>' for k in "RCDJE")
            + f'<td><span class="meter"><i style="--w:{sc["total"] / 25 * 100:.0f}%"></i><b>{sc["total"]}</b></span></td>'
            f'<td><span class="pill {style}">{esc(sc["class"])}</span></td><td>{esc(sc["reason"])}</td></tr>'
        )
    if not rows:
        return ""
    return f"""
<section class="sec">
  <div class="sec-head"><h2>단계별 자동화 적합도</h2>
  <p>점수 = 반복 + 규칙 + 디지털 + (6 − 판단위험) + (6 − 오류영향). 20점 이상 AI 위임, 14~19점 AI 초안 + 사람 확인, 13점 이하 사람 유지.</p></div>
  <div class="panel table-wrap"><table>
    <thead><tr><th>#</th><th>단계</th><th>반복</th><th>규칙</th><th>디지털</th><th>판단위험</th><th>오류영향</th><th>점수</th><th>분류</th><th>근거</th></tr></thead>
    <tbody>{''.join(rows)}</tbody></table></div>
</section>"""


def roles_section(bp: dict[str, Any]) -> str:
    agents = _agent_map(bp)
    rows = []
    for idx, step in enumerate(bp.get("workflow") or [], 1):
        kind = _owner_type(step)
        mode = "사람 확인 후 진행" if step.get("approval") else "자동"
        rows.append(
            f'<tr><td class="n">{idx}</td><td><b>{esc(step.get("name", ""))}</b></td>'
            f'<td><span class="dot {LANE_OF[kind]}"></span> {esc(_owner_label(step, agents))}</td><td>{mode}</td>'
            f'<td>{_fmt_min(_minutes(step.get("as_is_minutes")))} → {_fmt_min(_minutes(step.get("to_be_minutes")))}</td>'
            f'<td>{esc(", ".join(step.get("outputs") or []) or "-")}</td></tr>'
        )
    return f"""
<section class="sec">
  <div class="sec-head"><h2>단계별 분담</h2></div>
  <div class="panel table-wrap"><table>
    <thead><tr><th>#</th><th>단계</th><th>담당</th><th>방식</th><th>소요 시간</th><th>산출물</th></tr></thead>
    <tbody>{''.join(rows)}</tbody></table></div>
</section>"""


# ── AI 팀 조직도 ────────────────────────────────────────────────────────

KIND_DESC = {
    "guard": "도구가 실행되기 직전에 입력을 검사해, 금지 패턴이 있으면 실행을 막고 이유를 알려 줍니다.",
    "validate-output": "파일을 쓴 직후 필수 항목이 빠졌는지 검사하고, 빠졌으면 고치라고 되돌려 보냅니다.",
    "log": "누가 어떤 파일·명령을 다뤘는지 한 줄씩 기록 파일에 남깁니다.",
    "notify": "작업이 끝나면 데스크톱 알림을 띄워 확인할 때를 알려 줍니다.",
    "inject-context": "세션을 시작하거나 특정 요청을 할 때 업무 규칙을 자동으로 알려 줍니다.",
}
TOOL_EVENTS = {"PreToolUse", "PostToolUse", "PostToolUseFailure"}
SUBAGENT_EVENTS = {"SubagentStart", "SubagentStop"}
MAIN_TOOLS = ["Read", "Write", "Edit", "Bash", "Agent", "AskUserQuestion", "Skill", "TodoWrite"]


def _model_rank(model: str) -> tuple[str, str]:
    model = str(model or "inherit")
    for key, value in MODEL_RANK.items():
        if key in model:
            return value
    return ("지정", model)


def _tool_ko(tool: str) -> str:
    if str(tool).startswith("mcp__"):
        parts = str(tool).split("__")
        return f"{parts[1]} 연동" if len(parts) >= 3 else str(tool)
    return TOOL_KO.get(tool, tool)


def _perm_chips(tools: list[str]) -> str:
    return "".join(
        f'<span class="perm" title="{esc(t)}">{esc(_tool_ko(t))}</span>'
        for t in dict.fromkeys(tools)
        if not str(t).startswith("mcp__")
    )


def _sources_html(sources: list[Any]) -> str:
    items = []
    for src in sources or []:
        if isinstance(src, str):
            items.append(f"<li>{esc(src)}</li>")
            continue
        title = esc(src.get("title") or src.get("url") or "출처")
        link = (f'<a href="{esc(src["url"].strip())}" target="_blank" rel="noopener noreferrer">{title}</a>'
                if is_safe_url(src.get("url")) else title)
        note = f" — {esc(src['note'])}" if src.get("note") else ""
        items.append(f"<li>{link}{note}</li>")
    if not items:
        return ""
    return f'<details class="src"><summary>근거 자료 {len(items)}건</summary><ul>{"".join(items)}</ul></details>'


def mcp_servers(bp: dict[str, Any]) -> list[dict[str, Any]]:
    """블루프린트 mcp 선언 + 에이전트 tools의 mcp__서버__도구를 합친 외부 서비스 목록."""
    declared = {m.get("server"): m for m in bp.get("mcp") or [] if isinstance(m, dict) and m.get("server")}
    used: dict[str, dict[str, list[str]]] = {}
    for agent in bp.get("agents") or []:
        for tool in agent.get("tools") or []:
            parts = str(tool).split("__")
            if str(tool).startswith("mcp__") and len(parts) >= 3:
                entry = used.setdefault(parts[1], {"tools": [], "users": []})
                entry["tools"].append(parts[2])
                entry["users"].append(agent.get("name", ""))
    servers = []
    for name in [*declared, *(n for n in used if n not in declared)]:
        decl, use = declared.get(name, {}), used.get(name, {"tools": [], "users": []})
        servers.append({
            "server": name,
            "title": decl.get("title") or name,
            "purpose": decl.get("purpose", ""),
            "status": decl.get("status", "확인 필요"),
            "tools": list(dict.fromkeys([*(decl.get("tools") or []), *use["tools"]])),
            "users": list(dict.fromkeys(use["users"])),
        })
    return servers


def hook_applies(hook: dict[str, Any], tools: list[str], main: bool) -> bool:
    """이 훅이 해당 실행 주체(메인 세션 또는 서브에이전트)의 작업에 걸리는가."""
    event = hook.get("event")
    if event in TOOL_EVENTS:
        matcher = hook.get("matcher") or ""
        if not matcher:
            return True
        try:
            rx = re.compile(matcher)
        except re.error:
            return False
        return any(rx.fullmatch(str(t)) for t in tools)
    if event in SUBAGENT_EVENTS:
        return not main
    return main


def _matcher_ko(matcher: str) -> str:
    if not matcher:
        return "모든 도구"
    return ", ".join(_tool_ko(t) for t in matcher.split("|"))


def _skill_users(bp: dict[str, Any]) -> dict[str, list[str]]:
    users: dict[str, list[str]] = {}
    for agent in bp.get("agents") or []:
        for name in agent.get("skills") or []:
            users.setdefault(name, []).append(agent.get("role") or agent.get("name", ""))
    for step in bp.get("workflow") or []:
        if _owner_type(step) == "skill":
            users.setdefault(step.get("owner", ""), []).append("오케스트레이터")
    return {k: list(dict.fromkeys(v)) for k, v in users.items()}


def _badge(agent: dict[str, Any], steps: list[int], bp: dict[str, Any], users: dict[str, list[str]]) -> str:
    skills = {s.get("name"): s for s in bp.get("skills") or []}
    rank, rank_note = _model_rank(agent.get("model", "sonnet"))
    reviewer = bool(agent.get("is_reviewer"))
    tools = list(agent.get("tools") or [])
    names = list(dict.fromkeys(agent.get("skills") or []))
    skill_items = "".join(
        f'<div class="sk-item{" shared" if len(users.get(n, [])) > 1 else ""}">'
        f'<b>{esc((skills.get(n) or {}).get("title") or n)}</b><em>{esc(n)}</em></div>'
        for n in names
    ) or '<div class="sk-item"><b>스킬 미정</b><em>2개 이상 필요</em></div>'
    mcps = sorted({str(t).split("__")[1] for t in tools if str(t).startswith("mcp__") and str(t).count("__") >= 2})
    titles = {m["server"]: m["title"] for m in mcp_servers(bp)}
    mcp_slot = ""
    if mcps:
        chips = "".join(f'<span class="mc">{icon("plug")}{esc(titles.get(m, m))}</span>' for m in mcps)
        mcp_slot = f'<div class="slot mcp"><div class="slot-h">{icon("plug")}연결 서비스(MCP)</div><div class="chips">{chips}</div></div>'
    hooks = [h for h in bp.get("hooks") or [] if hook_applies(h, tools, main=False)]
    hook_slot = ""
    if hooks:
        chips = "".join(f'<span class="hk">{icon("hook")}{esc(h.get("title") or h.get("name", ""))}</span>' for h in hooks)
        hook_slot = f'<div class="slot hooks"><div class="slot-h">{icon("hook")}적용되는 훅</div><div class="chips">{chips}</div></div>'
    step_txt = ", ".join(f"{n}단계" for n in steps) or "배정 전"
    stamp = '<div class="stamp">검수</div>' if reviewer else ""
    return f"""<article class="badge{' reviewer' if reviewer else ''}" data-node="ag-{esc(agent.get('name', ''))}">
  <div class="strap"></div>{stamp}
  <div class="body">
    <div class="face">{icon('agent')}</div>
    <h4>{esc(agent.get('role') or agent.get('title') or agent.get('name', ''))}</h4>
    <div class="id">{esc(agent.get('name', ''))}</div>
    <p class="mission">{esc(agent.get('mission') or agent.get('description', ''))}</p>
    <div class="rank-line"><span class="rank">{esc(rank)}</span> {esc(agent.get('model', 'sonnet'))} · {esc(rank_note)} · {esc(step_txt)}</div>
    <div class="slot skills"><div class="slot-h">{icon('skill')}장착 스킬<b>{len(names)}</b></div><div class="sk-list">{skill_items}</div></div>
    {mcp_slot}{hook_slot}
    <div class="perms"><i>권한</i>{_perm_chips(tools) or '<span class="perm">기본</span>'}</div>
    {_sources_html(agent.get('sources') or [])}
  </div>
</article>"""


def org_section(bp: dict[str, Any], uid: str = "org") -> str:
    project, orch = bp["project"], bp.get("orchestrator") or {}
    agents = bp.get("agents") or []
    workflow = bp.get("workflow") or []
    users = _skill_users(bp)
    steps_of: dict[str, list[int]] = {}
    for idx, step in enumerate(workflow, 1):
        if _owner_type(step) == "agent":
            steps_of.setdefault(step.get("owner", ""), []).append(idx)
    gates = sum(1 for s in workflow if s.get("approval"))
    duties = ["단계 순서 지휘", "파일로 결과 전달"]
    if gates:
        duties.append(f"사람 확인 {gates}곳")
    if any(a.get("is_reviewer") for a in agents):
        duties.append(f"검수 반복 최대 {orch.get('max_review_loops', 2)}회")
    duty_html = "".join(f"<span>{esc(d)}</span>" for d in duties)
    own_skills = [s.get("owner", "") for s in workflow if _owner_type(s) == "skill"]
    titles = {s.get("name"): s.get("title") or s.get("name") for s in bp.get("skills") or []}
    cond_skills = "".join(f'<span class="sk">{esc(titles.get(n, n))}</span>' for n in dict.fromkeys(own_skills))
    main_hooks = [h for h in bp.get("hooks") or [] if hook_applies(h, MAIN_TOOLS, main=True)]
    cond_hooks = "".join(f'<span class="hk">{icon("hook")}{esc(h.get("title") or h.get("name", ""))}</span>' for h in main_hooks)
    cond_extra = ""
    if cond_skills:
        cond_extra += f'<div class="cond-slot"><i>직접 쓰는 스킬</i>{cond_skills}</div>'
    if cond_hooks:
        cond_extra += f'<div class="cond-slot"><i>적용되는 훅</i>{cond_hooks}</div>'
    if agents:
        team = '<ul class="tu">' + "".join(
            f'<li class="tn">{_badge(a, steps_of.get(a.get("name", ""), []), bp, users)}</li>' for a in agents
        ) + "</ul>"
    else:
        team = '<ul class="tu"><li class="tn"><div class="empty">구조 설계 단계에서 AI 팀원이 정해집니다.</div></li></ul>'
    hooks = bp.get("hooks") or []
    legend = (
        f'<div class="hook-legend">{icon("hook")}훅 {len(hooks)}개가 감시하는 영역<span>· 메인 세션과 팀원의 작업</span></div>'
        if hooks else ""
    )
    servers = mcp_servers(bp)
    edges = []
    mcp_html = ""
    if servers:
        nodes = []
        for m in servers:
            status = m["status"]
            cls = "ok" if "연결됨" in status else "need"
            nodes.append(
                f'<div class="svc" data-node="mcp-{esc(m["server"])}"><span class="av">{icon("plug")}</span>'
                f'<div><b>{esc(m["title"])}<span class="st {cls}">{esc(status)}</span></b><span>MCP · {esc(m["server"])}</span></div></div>'
            )
            edges.extend({"from": f"ag-{u}", "to": f"mcp-{m['server']}", "kind": "mcp"} for u in m["users"])
        mcp_html = (f'<div class="mcp-row">{"".join(nodes)}</div>'
                    '<div class="mcp-caption">테두리 밖 = 외부 서비스. 점선은 그 서비스를 쓰는 팀원입니다.</div>')
    edges_json = json.dumps(edges, ensure_ascii=False).replace("</", "<\\/")
    legend_row = (
        '<div class="org-legend"><span><span class="dot agent"></span>서브에이전트</span>'
        '<span><span class="dot lead"></span>스킬(팀원에게 장착)</span><span><span class="dot tool"></span>훅·MCP</span>'
        '<span><i class="solid"></i>지휘 관계</span><span><i class="dash"></i>외부 서비스 연결</span></div>'
    )
    return f"""
<div class="panel">
<div class="org"><div class="org-inner" data-edges="{uid}-edges">
  <svg class="wires" aria-hidden="true"></svg>
  <ul class="tree"><li class="tn">
    <div class="person"><span class="av">{icon('human')}</span><div><b>{esc(project.get('owner_role', '업무 담당자'))}</b>
      <span>/{esc(orch.get('name', project.get('name', '')))} 로 일을 맡김</span></div></div>
    <ul class="tu"><li class="tn"><span class="solo-line"></span>
      <div class="hook-frame">{legend}
        <div class="conductor"><div class="row">{icon('lead')}오케스트레이터 스킬 · 메인 세션</div>
          <h3>/{esc(orch.get('name', ''))}</h3><p>{esc(orch.get('description', ''))}</p>
          <div class="duties">{duty_html}</div>{cond_extra}</div>
        {team}
      </div>
    </li></ul>
  </li></ul>
  {mcp_html}
</div></div>
{legend_row}
</div>
<script type="application/json" id="{uid}-edges">{edges_json}</script>"""


def workspace_section(bp: dict[str, Any]) -> str:
    outputs = [o for s in bp.get("workflow") or [] for o in s.get("outputs") or []]
    files = "".join(f'<span class="file">{esc(o)}</span>' for o in dict.fromkeys(outputs))
    return f"""
<div class="panel workspace" style="margin-top:14px">{icon('folder')}<div><b>{esc(bp['project'].get('workspace', ''))}/&lt;날짜&gt;/</b>
  <div class="files">{files or '<span class="file">산출물 미정</span>'}</div></div></div>"""


def _user_chips(names: list[str], empty: str = "아직 없음") -> str:
    return "".join(f'<span class="perm">{esc(n)}</span>' for n in names) or f'<span class="perm">{esc(empty)}</span>'


def explain_skills(bp: dict[str, Any]) -> str:
    skills = bp.get("skills") or []
    if not skills:
        return ""
    users = _skill_users(bp)
    rows = []
    for sk in skills:
        name = sk.get("name", "")
        checks = "".join(f"<li>{esc(c)}</li>" for c in (sk.get("checklist") or [])[:3])
        refs = sk.get("references") or []
        meta = [f"절차 <b>{len(sk.get('procedure') or [])}단계</b>", f"체크리스트 <b>{len(sk.get('checklist') or [])}개</b>"]
        if refs:
            meta.append("참고 문서 " + ", ".join(f"<b>{esc(r.get('file', ''))}</b>" for r in refs))
        rows.append(f"""<div class="ex-row">
  <div class="ex-name skill">{icon('skill')}<b>{esc(sk.get('title') or name)}</b><code>{esc(name)}</code></div>
  <div class="ex-body"><p>{esc(sk.get('description', ''))}</p><div class="ex-meta">{' · '.join(meta)}</div>
    {f'<ul class="ex-list">{checks}</ul>' if checks else ''}{_sources_html(sk.get('sources') or [])}</div>
  <div class="ex-users"><span class="cap">장착한 곳 {len(users.get(name, []))}</span>{_user_chips(users.get(name, []))}</div>
</div>""")
    return (f'<div class="ex-sub"><h3>스킬 {len(skills)}개</h3><span>팀원에게 장착되는 업무 매뉴얼. 시작할 때 내용 전체가 미리 들어갑니다.</span></div>'
            f'<div class="panel ex">{"".join(rows)}</div>')


def _hook_detail(hook: dict[str, Any]) -> str:
    cfg = hook.get("config") or {}
    kind = hook.get("kind", "")
    if kind == "guard":
        return f"금지 패턴 {len(cfg.get('patterns') or [])}개 · 막을 때 안내: “{cfg.get('message', '')}”"
    if kind == "validate-output":
        return f"대상 {cfg.get('path_glob', '모든 파일')} · 필수 항목: {', '.join(cfg.get('required_sections') or [])}"
    if kind == "log":
        return f"기록 파일: {cfg.get('log_file', '.claude/logs/ax-activity.jsonl')}"
    if kind == "notify":
        return f"알림: {cfg.get('title', '')} — {cfg.get('message', '')}"
    if kind == "inject-context":
        keys = cfg.get("keywords") or []
        return "주입 내용: " + (cfg.get("context_file") or "고정 문구") + (f" · 키워드: {', '.join(keys)}" if keys else "")
    return ""


def explain_hooks(bp: dict[str, Any]) -> str:
    hooks = bp.get("hooks") or []
    if not hooks:
        return ""
    rows = []
    for h in hooks:
        targets = ["오케스트레이터"] if hook_applies(h, MAIN_TOOLS, main=True) else []
        targets += [a.get("role") or a.get("name", "") for a in bp.get("agents") or []
                    if hook_applies(h, list(a.get("tools") or []), main=False)]
        when = EVENT_KO.get(h.get("event", ""), h.get("event", ""))
        target_tools = f" · 대상 도구: {_matcher_ko(h.get('matcher', ''))}" if h.get("event") in TOOL_EVENTS else ""
        rows.append(f"""<div class="ex-row">
  <div class="ex-name hook">{icon('hook')}<b>{esc(h.get('title') or h.get('name', ''))}</b><code>{esc(h.get('name', ''))} · {esc(KIND_KO.get(h.get('kind', ''), ''))}</code></div>
  <div class="ex-body"><p>{esc(KIND_DESC.get(h.get('kind', ''), ''))}</p>
    <div class="ex-meta">언제: <b>{esc(when)}</b> ({esc(h.get('event', ''))}){esc(target_tools)}</div>
    <div class="ex-meta">{esc(_hook_detail(h))}</div></div>
  <div class="ex-users"><span class="cap">걸리는 곳 {len(targets)}</span>{_user_chips(targets, '해당 없음')}</div>
</div>""")
    return (f'<div class="ex-sub"><h3>훅 {len(hooks)}개</h3><span>모델이 잊어도 실행 환경이 매번 대신 지키는 규칙. 승인 후 settings.json에 병합됩니다.</span></div>'
            f'<div class="panel ex">{"".join(rows)}</div>')


def explain_mcp(bp: dict[str, Any]) -> str:
    servers = mcp_servers(bp)
    if not servers:
        return ""
    roles = {a.get("name"): a.get("role") or a.get("name") for a in bp.get("agents") or []}
    rows = []
    for m in servers:
        cls = "ok" if "연결됨" in m["status"] else "need"
        tools = ", ".join(m["tools"]) or "-"
        rows.append(f"""<div class="ex-row">
  <div class="ex-name mcp">{icon('plug')}<b>{esc(m['title'])}</b><code>mcp__{esc(m['server'])}__*</code></div>
  <div class="ex-body"><p>{esc(m['purpose'] or '이 서비스의 자료를 읽거나 쓰는 데 씁니다.')}</p>
    <div class="ex-meta">쓰는 도구: <b>{esc(tools)}</b></div>
    <div class="ex-meta">상태: <span class="st {cls}">{esc(m['status'])}</span>{' — 연결 전에는 이 단계가 동작하지 않습니다.' if cls == 'need' else ''}</div></div>
  <div class="ex-users"><span class="cap">쓰는 팀원 {len(m['users'])}</span>{_user_chips([roles.get(u, u) for u in m['users']])}</div>
</div>""")
    return (f'<div class="ex-sub"><h3>MCP {len(servers)}개</h3><span>팀원이 바깥 서비스(드라이브·노션·슬랙 등)에 접속하는 통로입니다.</span></div>'
            f'<div class="panel ex">{"".join(rows)}</div>')


def explain_section(bp: dict[str, Any]) -> str:
    body = explain_skills(bp) + explain_hooks(bp) + explain_mcp(bp)
    if not body:
        return ""
    return f"""
<section class="sec">
  <div class="sec-head"><h2>도해에 쓰인 스킬·훅·MCP</h2><p>위 조직도의 초록 칩(스킬), 보라 칩(훅·MCP)이 무엇을 하는지 정리했습니다.</p></div>
  {body}
</section>"""


def components_section(bp: dict[str, Any]) -> str:
    rows = [
        *[("서브에이전트", a.get("name", ""), a.get("description", "")) for a in bp.get("agents") or []],
        ("오케스트레이터", (bp.get("orchestrator") or {}).get("name", ""), (bp.get("orchestrator") or {}).get("description", "")),
        *[("스킬", s.get("name", ""), s.get("description", "")) for s in bp.get("skills") or []],
        *[("훅", h.get("name", ""), f"{h.get('event', '')} — {h.get('title', '')}") for h in bp.get("hooks") or []],
        *[("MCP", m["server"], m["purpose"]) for m in mcp_servers(bp)],
    ]
    body = "".join(f"<tr><td>{esc(k)}</td><td><b>{esc(n)}</b></td><td>{esc(d)}</td></tr>" for k, n, d in rows)
    return f"""
<section class="sec">
  <div class="sec-head"><h2>구성 요소</h2></div>
  <div class="panel table-wrap"><table><thead><tr><th>종류</th><th>이름</th><th>설명</th></tr></thead>
  <tbody>{body}</tbody></table></div>
</section>"""


def files_section(files: list[str]) -> str:
    if not files:
        return ""
    items = "".join(f"<li><code>{esc(f)}</code></li>" for f in files)
    return f"""
<section class="sec"><div class="sec-head"><h2>생성된 파일</h2></div>
<div class="panel"><ul class="plain">{items}</ul></div></section>"""


# ── 페이지 조립 ─────────────────────────────────────────────────────────

PAGES = {"workflow": ("workflow.html", "업무 흐름도"), "team": ("team.html", "AI 팀 조직도"), "diagram": ("diagram.html", "종합 설계도")}


def _page(bp: dict[str, Any], current: str, title: str, lede: str, body: str, nav: list[str]) -> str:
    project = bp["project"]
    links = "".join(
        f'<a href="{PAGES[p][0]}"{" aria-current=page" if p == current else ""}>{PAGES[p][1]}</a>' for p in nav if p in PAGES
    )
    nav_html = f'<nav class="nav" aria-label="도해 페이지">{links}</nav>' if len(nav) > 1 else ""
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(project.get('title', ''))} — {esc(title)}</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<style>{CSS}</style></head>
<body><div class="wrap">
<header class="topbar"><div class="brand">{icon('agent')}AX 자동화 설계 · {esc(project.get('title', ''))}</div>{nav_html}</header>
<h1>{esc(title)}</h1>
<p class="lede">{esc(lede)}</p>
{body}
<p class="foot">ax-automation-builder가 blueprint.json으로 만든 도해입니다. 블루프린트를 고치고 다시 생성하면 갱신됩니다.</p>
</div>
<script>{WIRE_JS}</script>
</body></html>
"""


def render_workflow_page(bp: dict[str, Any], nav: list[str] | None = None) -> str:
    project = bp["project"]
    body = (
        roi_section(bp)
        + as_is_section(bp)
        + f"""
<section class="sec">
  <div class="sec-head"><h2>자동화 후 일하는 방식</h2>
  <p>위에서 아래로 진행합니다. 열마다 담당이 다르고, 사람 열의 확인 지점은 승인해야 다음으로 넘어갑니다.</p></div>
  {flow_section(bp)}
</section>"""
        + diagnosis_section(bp)
        + roles_section(bp)
    )
    lede = f"{project.get('owner_role', '')}의 '{project.get('title', '')}' 업무. {project.get('goal', '')}"
    return _page(bp, "workflow", "업무 흐름도", lede, body, nav or ["workflow"])


def render_team_page(bp: dict[str, Any], nav: list[str] | None = None) -> str:
    project = bp["project"]
    agents = bp.get("agents") or []
    body = (
        f'<section class="sec" style="margin-top:34px">{org_section(bp)}{workspace_section(bp)}</section>'
        + explain_section(bp)
    )
    lede = (
        f"{project.get('owner_role', '')} 한 명과 오케스트레이터, AI 팀원 {len(agents)}명으로 꾸린 팀입니다. "
        "팀원마다 스킬을 장착하고, 훅이 모든 작업을 감시하며, 바깥 서비스는 MCP로 연결합니다."
    )
    return _page(bp, "team", "AI 팀 조직도", lede, body, nav or ["team"])


def render_overview_page(bp: dict[str, Any], files: list[str]) -> str:
    project = bp["project"]
    body = (
        roi_section(bp)
        + f"""
<section class="sec"><div class="sec-head"><h2>업무 흐름</h2></div>{flow_section(bp, 'ovflow')}</section>
<section class="sec"><div class="sec-head"><h2>AI 팀 조직도</h2></div>{org_section(bp, 'ovorg')}{workspace_section(bp)}</section>"""
        + explain_section(bp)
        + diagnosis_section(bp)
        + roles_section(bp)
        + components_section(bp)
        + files_section(files)
    )
    lede = f"{project.get('owner_role', '')} · {project.get('goal', '')}"
    return _page(bp, "diagram", project.get("title", "AX 설계도"), lede, body, ["workflow", "team", "diagram"])
