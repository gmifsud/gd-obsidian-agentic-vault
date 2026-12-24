"""Only these fields cross the persistence boundary."""
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import PurePosixPath, PureWindowsPath

CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]")
SECRET = re.compile(
    r"""(?ix)(?:(?:bearer|basic)\s+|(?:password|passwd|secret|token|api[_-]?key|authorization)["']?\s*[:=]\s*(?:(?:bearer|basic)\s+)?)(?:"[^"]*"|'[^']*'|[^\s,;]+)"""
    r"|\b(?:sk-|ghp_|github_pat_|AKIA)[a-zA-Z0-9_-]{8,}"
    r"|://[^/:\s]+:[^/@\s]+@"
)


def clean(value):
    if isinstance(value, str):
        return SECRET.sub("[REDACTED]", CONTROLS.sub(" ", value))


def label(value):
    return value if isinstance(value, str) and re.fullmatch(r"[\w.:-]{1,128}", value) and clean(value) == value else None


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode()).hexdigest()


def utc(value):
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value)
            if dt.tzinfo:
                return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")
        except (ValueError, OverflowError):
            pass


def path(value):
    return (PureWindowsPath if PureWindowsPath(value).drive else PurePosixPath)(value)


def checkout(cwd, mappings):
    if cwd:
        current = path(cwd)
        for root, repo in sorted(mappings.items(), key=lambda item: -len(item[0].parts)):
            if ".." not in current.parts and current.is_relative_to(root):
                return repo, str(root)
    return None, None


@dataclass
class Event:
    block: int
    role: str
    kind: str
    text: str = ""
    tool: str | None = None
    call: str | None = None
    outcome: str | None = None


@dataclass
class Record:
    native: str | None = None
    worker: str | None = None
    cwd: str | None = None
    branch: str | None = None
    parent: str | None = None
    fork: str | None = None
    boundary: int | None = None
    events: list = field(default_factory=list)
    issues: list = field(default_factory=list)

    def issue(self, kind, reason="unknown"):
        self.issues.append((label(kind) or "invalid", reason))
        return self

    def message(self, index, role, text):
        if role in ("assistant", "user") and isinstance(text, str):
            self.events.append(Event(index, role, "message", clean(text)))
        else:
            self.issue("message", "unsupported")

    def tool(self, index, result, name, call, error=None):
        outcome = ("error" if error else "reported_ok") if isinstance(error, bool) else None
        name = None if result else label(name)
        self.events.append(Event(index, "tool" if result else "assistant",
                                 "result" if result else "call", name or "", name, label(call), outcome))
