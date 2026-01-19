#!/usr/bin/env python3
import json
import re
import sys


def _read():
    raw = sys.stdin.read()
    return json.loads(raw) if raw.strip() else {}


def _pick(d, *keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default


def _respond(continue_, permission, user=None, agent=None):
    out = {"continue": bool(continue_), "permission": permission}
    if user:
        out["userMessage"] = user
    if agent:
        out["agentMessage"] = agent
    print(json.dumps(out))


DENY_PATH_PATTERNS = [
    r"(^|/)\.env(\.|$)",
    r"(^|/)\.env\..+",
    r"(^|/)id_rsa$",
    r"\.pem$",
    r"\.p12$",
    r"(^|/)(\.cursor/project/)?tmp/agent/",
]


def main():
    data = _read()
    path = (_pick(data, "file_path", "filePath", "path", default="") or "").replace("\\", "/")

    # Allow-list: hook reports are meant to be readable by the agent to self-correct.
    if ".cursor/project/tmp/agent/_hooks/reports/" in path:
        return _respond(True, "allow")
    if path.endswith(".cursor/project/tmp/agent/_hooks/state.json"):
        return _respond(True, "allow")
    if "tmp/agent/_hooks/reports/" in path:
        return _respond(True, "allow")
    if path.endswith("tmp/agent/_hooks/state.json"):
        return _respond(True, "allow")
    
    # Allow-list: debugging workflow needs access to the per-track last command log.
    # Keep the broader tmp/agent deny below to avoid sharing other raw artifacts.
    if re.search(r"(^|/)tmp/agent/[^/]+/last_cmd\.log$", path):
        return _respond(True, "allow")

    for pat in DENY_PATH_PATTERNS:
        if re.search(pat, path):
            return _respond(False, "deny", user="Denied: sensitive file cannot be sent to the model.")
    return _respond(True, "allow")


if __name__ == "__main__":
    main()

