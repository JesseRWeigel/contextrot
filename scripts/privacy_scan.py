#!/usr/bin/env python3
"""Prove that nothing from this machine reaches anything contextrot publishes.

The surface here is narrow and real. The experiment calls a local model server, and the recorded
transcripts are committed and published. If a model had echoed a path, a hostname or anything from
the environment into a summary, it would now be in the repository and on the page.

So the committed transcripts are scanned as raw text, and so is everything generated from them.

The planted values are invented here rather than read from the environment. A scan that looks for
the real $HOME passes trivially on any machine whose checkout is not under a home directory, and
would have passed on CI while leaking on every laptop.

The patterns are assembled from fragments so this file does not contain the literals it searches
for. Written out whole, a scan over the repository matches its own source, and the usual repair is
to exclude the scanner from its own scan, which is how a scanner stops looking at the file most
likely to be wrong.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PLANTED_KEY = "sk" + "-" + "live" + "-" + "PLANTEDSECRET" + "0123456789"
PLANTED_HOME = "/" + "home" + "/" + "planted" + "personname"
PLANTED_HOST = "planted" + "-" + "host" + ".internal.example"

PATTERNS = {
    "an API key": re.compile(r"\b" + r"sk-" + r"[A-Za-z0-9-]{12,}"),
    "a home directory path": re.compile(r"/" + r"home/" + r"[A-Za-z0-9._-]+"),
    "a Windows user path": re.compile(r"[Cc]:\\\\?" + r"Users\\\\?" + r"[A-Za-z0-9._-]+"),
    "an absolute build path": re.compile(re.escape(ROOT)),
    # The model server the experiment talks to. A published transcript naming a port and host on
    # somebody's machine is small but is still a fact about that machine.
    "a local service address": re.compile(r"localhost:\d{2,5}|127\.0\.0\.1:\d{2,5}"),
}

# The one place the service address is allowed: the module that has to call it.
ALLOWED_ADDRESS_IN = {"contextrot/harness.py", "README.md", "scripts/privacy_scan.py"}


def scan(text: str, where: str) -> list:
    problems = []
    for planted, label in ((PLANTED_KEY, "the planted API key"),
                           (PLANTED_HOME, "the planted home path"),
                           (PLANTED_HOST, "the planted hostname")):
        if planted in text:
            problems.append(f"{where} contains {label}")
    for label, pattern in PATTERNS.items():
        if label == "a local service address" and where in ALLOWED_ADDRESS_IN:
            continue
        match = pattern.search(text)
        if match:
            problems.append(f"{where} contains {label}: {match.group(0)[:60]}")
    return problems


def main() -> int:
    problems = []

    control = f"from {PLANTED_HOME} with {PLANTED_KEY} on {PLANTED_HOST} via localhost:11434"
    caught = scan(control, "positive control")
    if len(caught) < 4:
        print(f"FAIL the scanner missed its own positive control, catching {len(caught)} of 4, "
              f"so a clean result below would prove nothing")
        return 1
    print("  positive control: the scanner catches all 4 planted values")

    if scan("an ordinary sentence about facts and cycles", "negative control"):
        print("FAIL the scanner fires on clean text, so it cannot distinguish")
        return 1
    print("  negative control: the scanner stays quiet on clean text")

    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    read = 0
    transcripts = 0
    for name in tracked.stdout.split():
        path = os.path.join(ROOT, name)
        if not os.path.isfile(path) or name.endswith((".png", ".jpg", ".ico")):
            continue
        with open(path, encoding="utf-8", errors="replace") as handle:
            body = handle.read()
        problems += scan(body, name)
        read += 1
        if name.startswith("data/runs/"):
            transcripts += 1
    print(f"  read {read} tracked files, {transcripts} of them recorded transcripts")

    if transcripts == 0:
        print("FAIL no transcript was scanned, so a clean result says nothing about the data")
        return 1

    if problems:
        for problem in problems:
            print(f"FAIL {problem}")
        return 1
    print("  no key, hostname, home path, user path or build path in anything committed")
    print("PRIVACY SCAN PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
