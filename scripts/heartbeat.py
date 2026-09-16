#!/usr/bin/env python3
"""Ping a healthchecks.io-style dead-man-switch URL.

Standalone, stdlib-only (no `requests` dependency) so it works from a bare
`python3` invocation in a cron/Task Scheduler job without the project's venv.
This is the off-laptop side of the reliability scaffolding: the scheduled
session pings on completion, so a stalled run or a dead machine shows up as
a missed check-in on a separate channel instead of silence.

Usage:
    python3 scripts/heartbeat.py                    # success ping
    python3 scripts/heartbeat.py start               # "job started" ping
    python3 scripts/heartbeat.py fail                # "job failed" ping
    python3 scripts/heartbeat.py fail "short reason"  # failure ping with a body

Reads the ping URL from $CLOUDSTREAM_HEALTHCHECK_URL. If that's unset, ping()
is a silent no-op success - so heartbeat calls are safe to leave in scripts
even before a monitor is configured.
"""

import sys
import urllib.error
import urllib.request
from os import environ

VALID_EVENTS = ("", "start", "fail")


def ping(event: str = "", message: str = "") -> bool:
    base_url = environ.get("CLOUDSTREAM_HEALTHCHECK_URL", "").strip()
    if not base_url:
        return True  # not configured - no-op

    url = base_url.rstrip("/")
    if event:
        url = f"{url}/{event}"

    data = message.encode("utf-8") if message else None
    try:
        urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=10)
        return True
    except urllib.error.URLError as exc:
        print(f"[heartbeat] ping to {url} failed: {exc}", file=sys.stderr)
        return False


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    event = argv[0] if argv else ""
    message = argv[1] if len(argv) > 1 else ""
    if event not in VALID_EVENTS:
        print(
            f"[heartbeat] '{event}' isn't 'start'/'fail'/empty - sending it as a "
            f"custom healthchecks.io path segment anyway",
            file=sys.stderr,
        )
    return 0 if ping(event, message) else 1


if __name__ == "__main__":
    raise SystemExit(main())
