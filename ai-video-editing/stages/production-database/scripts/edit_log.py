#!/usr/bin/env python3
"""Append one editor-supplied checkpoint to a private Markdown project record."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys

FIELDS = ("version", "stage", "evidence", "decision", "why", "result", "remaining")
LABELS = ("Reviewed", "Decision", "Why", "Result", "Open")


def append(path, event):
    if not isinstance(event, dict) or set(event) != {"id", *FIELDS}:
        raise ValueError("Expected id and " + ", ".join(FIELDS))
    if any(not isinstance(v, str) or not v.strip() or len(v) > 800 or
           not v.isprintable() or "<" in v or ">" in v for v in event.values()):
        raise ValueError("Use short, plain single-line fields without markup tags")
    key = event["id"]
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", key):
        raise ValueError("Use a stable file-safe event ID")
    digest = hashlib.sha256(json.dumps(event, sort_keys=True).encode()).hexdigest()
    prefix = f"<!-- edit-log {key} "
    marker = prefix + digest + " -->"
    path = Path(path)
    if path.suffix.lower() != ".md" or path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("Choose a regular Markdown file in the private job folder")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "a+b") as file:
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX)
        old = file.read().decode("utf-8")
        if prefix in old:
            if marker in old.splitlines():
                return "Already logged"
            raise ValueError("ID already used for different evidence. Use a new ID for a correction.")
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        title = f"## {event['version']} · {event['stage']}"
        lines = [title, "", f"{stamp} · `{key}`", ""]
        lines += [f"- **{label}** {event[field]}" for label, field in zip(LABELS, FIELDS[2:])]
        body = ("\n\n" if old else "# Editing decisions\n\n") + "\n".join(lines + [marker, ""])
        data = body.encode("utf-8")
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
        file.seek(-len(data), os.SEEK_END)
        if file.read() != data:
            raise OSError("Could not verify saved checkpoint")
    return "Saved"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, help="Private project Markdown file. Read one JSON event from stdin.")
    args = parser.parse_args()
    try:
        print(append(args.record, json.load(sys.stdin)), args.record)
    except (OSError, ValueError) as error:
        parser.error(str(error))
