"""A stand-in for the curl program in the network tests: no network, scripted answers.

``http.CurlOpener`` runs ``<program> -q --config -`` and writes the request to its
standard input as a curl config file. This program reads that file, appends the
request it was given (as one JSON line) to the file named by ``FAKE_CURL_LOG``, and
answers from the plan in the file named by ``FAKE_CURL_PLAN``: a JSON object mapping
each address to ``status``, ``headers``, ``body``, and optionally ``proto`` (status
line protocol), ``before`` (interim status lines sent first) and ``exit`` (curl's
exit code, for a transfer cut short). The answer is written the way curl writes it
with ``include``: status line, headers, a blank line, then the body.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def _unquote(text: str) -> str:
    text = text.strip()
    if not (len(text) >= 2 and text[0] == text[-1] == '"'):
        return text
    out, i, inner = [], 0, text[1:-1]
    while i < len(inner):
        if inner[i] == "\\" and i + 1 < len(inner):
            out.append(inner[i + 1])
            i += 2
        else:
            out.append(inner[i])
            i += 1
    return "".join(out)


def main() -> int:
    """Read the config, log the request, write the planned answer; return the exit code."""
    req: dict = {"argv": sys.argv[1:], "headers": [], "flags": [], "options": {}}
    for line in sys.stdin.read().splitlines():
        name, sep, value = line.partition("=")
        name = name.strip()
        if not name:
            continue
        if not sep:
            req["flags"].append(name)
        elif name == "header":
            req["headers"].append(_unquote(value))
        elif name == "url":
            req["url"] = _unquote(value)
        else:
            req["options"][name] = _unquote(value)
    with Path(os.environ["FAKE_CURL_LOG"]).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(req) + "\n")
    plan = json.loads(Path(os.environ["FAKE_CURL_PLAN"]).read_text(encoding="utf-8"))
    answer = plan[req["url"]]
    out = sys.stdout.buffer
    for line in answer.get("before", []):
        out.write(f"{line}\r\n\r\n".encode("latin-1"))
    out.write(f"{answer.get('proto', 'HTTP/2')} {answer['status']} \r\n".encode("latin-1"))
    for key, value in answer.get("headers", {}).items():
        out.write(f"{key}: {value}\r\n".encode("latin-1"))
    out.write(b"\r\n")
    if "head" not in req["flags"]:
        out.write(answer.get("body", "").encode("utf-8"))
    out.flush()
    code = int(answer.get("exit", 0))
    if code:
        sys.stderr.write(f"curl: ({code}) transfer closed with data left\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
