#!/usr/bin/env python3
"""Collect review scope and require an explicit verdict for the current source state."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args], stderr=subprocess.PIPE
    )


def root_at(cwd):
    return Path(git(cwd, "rev-parse", "--show-toplevel").decode().strip())


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
        name = stream.name
    os.replace(name, path)


def state_path(root, session):
    name = hashlib.sha256(session.encode()).hexdigest()[:24]
    return Path(
        git(
            root,
            "rev-parse",
            "--path-format=absolute",
            "--git-path",
            f"product-review/{name}/state.json",
        )
        .decode()
        .strip()
    )


def fingerprint(root, base):
    names = set(
        git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(
            b"\0"
        )
    ) - {b""}
    digest = hashlib.sha256(base.encode())
    digest.update(git(root, "ls-files", "--stage", "-z"))
    for name in sorted(names):
        path = root / os.fsdecode(name)
        digest.update(name + b"\0")
        if path.is_symlink():
            digest.update(b"link\0" + os.fsencode(os.readlink(path)))
        elif path.is_file():
            digest.update(str(path.stat().st_mode & 0o777).encode() + b"\0")
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    digest.update(chunk)
        elif path.is_dir():
            raise ValueError(
                f"Submodule or directory requires explicit review: {name!r}"
            )
        else:
            digest.update(b"deleted")
        digest.update(b"\0")
    return digest.hexdigest()


def begin(root, session, base="HEAD", initial=True):
    path = state_path(root, session)
    if path.exists():
        return json.loads(path.read_text())
    revision = git(root, "rev-parse", "--verify", f"{base}^{{commit}}").decode().strip()
    state = {
        "base": revision,
        "session": session,
        "initial_status": git(root, "status", "--short").decode(),
        "initial_fingerprint": fingerprint(root, revision) if initial else None,
    }
    atomic_json(path, state)
    return state


def read_state(root, session):
    path = state_path(root, session)
    if not path.exists():
        raise ValueError(
            "Review scope is missing. Run begin --base REF before making changes."
        )
    return json.loads(path.read_text())


def packet(root, session, state):
    before = fingerprint(root, state["base"])
    directory = state_path(root, session).parent / before
    directory.mkdir(parents=True, exist_ok=True)
    diff = git(root, "diff", "--no-ext-diff", "--binary", state["base"], "--")
    staged = git(
        root, "diff", "--no-ext-diff", "--binary", "--cached", state["base"], "--"
    )
    unstaged = git(root, "diff", "--no-ext-diff", "--binary", "--")
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z")
    for name in untracked.split(b"\0"):
        if name:
            result = subprocess.run(
                [
                    "git",
                    "-C",
                    str(root),
                    "diff",
                    "--no-index",
                    "--binary",
                    "--",
                    "/dev/null",
                    os.fsdecode(name),
                ],
                capture_output=True,
            )
            if result.returncode not in (0, 1):
                raise ValueError(result.stderr.decode())
            diff += result.stdout
    manifest = {
        **state,
        "root": str(root),
        "fingerprint": before,
        "head": git(root, "rev-parse", "HEAD").decode().strip(),
        "status": git(root, "status", "--short").decode(),
    }
    if fingerprint(root, state["base"]) != before:
        raise ValueError("Files changed while collecting the packet. Collect it again.")
    (directory / "changes.diff").write_bytes(diff)
    (directory / "staged.diff").write_bytes(staged)
    (directory / "unstaged.diff").write_bytes(unstaged)
    atomic_json(directory / "manifest.json", manifest)
    return directory, before


def check(root, session, state):
    current = fingerprint(root, state["base"])
    report_path = state_path(root, session).parent / current / "report.json"
    if report_path.exists():
        report = json.loads(report_path.read_text())
        if report["verdict"] == "pass":
            return True, "Product review passed for the current source state."
        return False, f"Product review is {report['verdict']}: {report_path}"
    if current == state.get("initial_fingerprint"):
        return (
            True,
            "No source changes since this session began; no new review is recorded.",
        )
    return False, "The current source state has no passing product review."


def record(root, session, state, path):
    report = json.loads(Path(path).read_text())
    if report.get("fingerprint") != fingerprint(root, state["base"]):
        raise ValueError("Review is stale or belongs to a different scope.")
    if report.get("verdict") not in ("pass", "changes_required", "incomplete"):
        raise ValueError("Invalid verdict.")
    if not isinstance(report.get("reviewer"), str) or not report["reviewer"].strip():
        raise ValueError("Reviewer identity is required.")
    for field in ("scenarios", "evidence", "findings", "unverified"):
        if not isinstance(report.get(field), list) or not all(
            isinstance(item, str) and item.strip() for item in report[field]
        ):
            raise ValueError(f"{field} must be a list of nonempty strings.")
    if not report["scenarios"] or not report["evidence"]:
        raise ValueError("Scenarios and evidence are required.")
    if report["verdict"] == "pass" and (report["findings"] or report["unverified"]):
        raise ValueError("Outstanding findings or material unknowns cannot pass.")
    directory = state_path(root, session).parent / report["fingerprint"]
    if not (directory / "manifest.json").exists():
        raise ValueError("Collect a packet before recording a review.")
    atomic_json(directory / "report.json", report)


def hook(event):
    root = root_at(event.get("cwd", os.getcwd()))
    session = event.get("session_id")
    if not isinstance(session, str) or not session:
        raise ValueError("Hook input is missing session_id.")
    if event.get("hook_event_name") == "SessionStart":
        begin(root, session)
        return {}
    if event.get("hook_event_name") != "Stop":
        return {}
    path = state_path(root, session)
    if not path.exists():
        return {
            "systemMessage": "Product review unavailable: SessionStart did not establish a base. Run begin --base REF with an explicit task base; this turn has not been reviewed."
        }
    state = read_state(root, session)
    passed, message = check(root, session, state)
    if passed:
        return {}
    directory, _ = packet(root, session, state)
    if event.get("stop_hook_active"):
        return {
            "systemMessage": f"Product review remains incomplete. {message} Packet: {directory}. Report this limitation; do not claim the task passed review."
        }
    return {
        "decision": "block",
        "reason": (
            f"Complete independent product review before declaring the task finished. "
            f"Use .agents/skills/product-review/SKILL.md. Session: {session}. Packet: {directory}. "
            "Give a fresh reviewing agent the original task and packet without suggesting findings. "
            "Resolve demonstrated defects, record the review, and check the final source fingerprint. "
            "If independent review or required verification is unavailable, record incomplete and explain it. "
            "Do not change the baseline, waive review, or repeatedly restart the hook."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("begin", "packet", "record", "check", "hook")
    )
    parser.add_argument("report", nargs="?")
    parser.add_argument("--session", default="manual")
    parser.add_argument("--base", default="HEAD")
    args = parser.parse_args()
    try:
        if args.command == "hook":
            print(json.dumps(hook(json.load(sys.stdin))))
            return 0
        root = root_at(Path.cwd())
        if args.command == "begin":
            # Explicit review includes existing edits, even if no further edits follow.
            print(
                json.dumps(
                    begin(root, args.session, args.base, initial=False), indent=2
                )
            )
            return 0
        state = read_state(root, args.session)
        if args.command == "packet":
            directory, current = packet(root, args.session, state)
            print(
                json.dumps({"packet": str(directory), "fingerprint": current}, indent=2)
            )
        elif args.command == "record":
            if not args.report:
                raise ValueError("Provide a JSON report path.")
            record(root, args.session, state, args.report)
        else:
            passed, message = check(root, args.session, state)
            print(message)
            return 0 if passed else 1
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        if args.command == "hook":
            print(
                json.dumps(
                    {
                        "systemMessage": f"Product review failed to run: {error}. No passing review was established."
                    }
                )
            )
        else:
            print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
