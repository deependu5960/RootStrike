"""Conservative intent routing. This layer never executes tools."""
from __future__ import annotations
import re

TASK = re.compile(r"\b(scan|assess|enumerate|probe|test|audit|fuzz|pentest|penetration test|investigate)\b", re.I)
STATUS = re.compile(r"\b(task status|show my tasks?|assessment status|what is running)\b", re.I)
FOLLOWUP = re.compile(r"\b(continue|resume|previous scan|last scan|previous assessment|what did .* find|those results|the results)\b", re.I)
TARGET = re.compile(r"(?<![a-zA-Z0-9_-])(?:https?://)?((?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,63}|(?:\d{1,3}\.){3}\d{1,3})(?![a-zA-Z0-9_-])", re.I)
HOST_CUE = re.compile(r"\b(?:target|host|hostname|address)\s+(?:is\s+)?([a-zA-Z0-9-]+)\b", re.I)

def route(message: str, has_active_task: bool = False) -> dict[str, str | None]:
    text = message.strip()
    if STATUS.search(text):
        return {"intent": "task_status", "target": None}
    if FOLLOWUP.search(text) and has_active_task:
        return {"intent": "task_followup", "target": None}
    # Questions that explain a tool or concept are informational, even when they
    # mention scanning/testing vocabulary.
    informational_form = re.match(r"^(what|how|why|explain|define|tell me|difference)\b", text, re.I)
    if informational_form or (text.endswith("?") and not TASK.search(text)):
        return {"intent": "cybersecurity_question" if re.search(r"\b(sql|xss|csrf|nmap|scan|vulnerab|jwt|security|burp|sqlmap)\b", text, re.I) else "normal_chat", "target": None}
    if TASK.search(text):
        m = TARGET.search(text)
        cue = HOST_CUE.search(text)
        target = (m.group(1).rstrip(".") if m else (cue.group(1) if cue and cue.group(1).lower() not in {"this", "the", "a", "an", "authorized", "in", "scope"} else None))
        return {"intent": "task_request" if target else "clarification_required", "target": target}
    if FOLLOWUP.search(text) and has_active_task:
        return {"intent": "task_followup", "target": None}
    return {"intent": "normal_chat", "target": None}
