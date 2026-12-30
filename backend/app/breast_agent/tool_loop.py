"""Bounded patient evidence expansion. KB execution belongs to service."""
import os
from dataclasses import dataclass

from ..db import engine
from . import llm, runtime
from .tools import FOLLOWUP, OVERVIEW, PATHOLOGY, TIMELINE, TRIAGE


@dataclass(frozen=True)
class ToolLoopLimits:
    max_steps: int = 4
    max_tool_calls: int = 5
    max_kb_calls: int = 1


LIMITS = ToolLoopLimits()


def signature(limits=LIMITS):
    return (os.getenv("AGENT_TOOL_LOOP_AUTO_KB") == "1",
            os.getenv("AGENT_TOOL_LOOP_LLM") == "1", limits)


def call_count(results, query_mode):
    # The stage always executes an overview probe, even for a single explicit intent.
    return len(results) + int(all(r.name != OVERVIEW for r in results)) + int(query_mode == "combined")


def wants_kb(query_mode, total, steps, limits=LIMITS):
    return (query_mode in ("auto", "patient") and signature(limits)[0]
            and limits.max_kb_calls > 0 and total < limits.max_tool_calls and steps < limits.max_steps)


def _gaps(probe, results):
    # Only fixed signal names can cross the selector boundary.
    flags = set(probe.flags)
    conflict = False
    for result in (probe, *results):
        flags.update(result.flags)
        conflict |= bool(result.meta.get("has_conflict"))
    pathology = any("HER2" in f.upper() or "PATH" in f.upper() or
                    (conflict and ("REVIEW" in f.upper() or "复核" in f or "病理" in f)) for f in flags)
    gaps = {}
    if "triage_overridden" in flags:
        gaps[TRIAGE] = "triage_overridden"
    if "malignant_incomplete" in flags or pathology:
        gaps[PATHOLOGY] = "malignant_incomplete" if "malignant_incomplete" in flags else "pathology_conflict"
    if "missing_followup_plan" in flags:
        gaps[FOLLOWUP] = "missing_followup_plan"
    if "profile_missing" in flags:
        gaps[TIMELINE] = "profile_missing"
    return gaps


async def run_loop(conn, actor, person, data, profile, probe, results, limits=LIMITS):
    """Append validated patient results and return whether service should add KB."""
    released = False
    visited = {r.name for r in results}
    total = call_count(results, data.query_mode)
    steps = 0
    while results and steps < limits.max_steps and total < limits.max_tool_calls:
        gaps = _gaps(probe, results)
        order = dict.fromkeys((*profile.preferred_tools, *gaps))
        allowed = [t for t in order if t in gaps and t not in visited
                   and actor.role in runtime.TOOL_BY_NAME[t].roles]
        if not allowed:
            break
        name = allowed[0]
        if signature(limits)[1]:
            if conn is not None and not released:
                await conn.close()
                released = True
            choice = await llm.choose_next_tool(actor.role, profile.workspace_tab,
                                                [gaps[t] for t in allowed], allowed)
            if choice in allowed:
                name = choice
        stage = runtime.Stage1Plan(tools=(name,), kb=False, source="hybrid")
        runtime.validate_stage1_plan(stage, actor, patient_context=True)
        if released:
            async with engine.connect() as fresh:
                result = await runtime.execute_tool(name, fresh, actor, person, data.question)
        else:
            result = await runtime.execute_tool(name, conn, actor, person, data.question)
        results.append(result)
        visited.add(name)
        steps += 1
        total += 1
    return bool(results) and wants_kb(data.query_mode, total, steps, limits)
