import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import product_review as review


class ReviewScopeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.git("init", "-q")
        self.git("config", "user.email", "review@example.invalid")
        self.git("config", "user.name", "Review test")
        (self.root / "app.txt").write_text("original")
        self.git("add", ".")
        self.git("commit", "-qm", "initial")
        self.session = "review-test"
        self.state = review.begin(self.root, self.session)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args])

    def report(self, verdict="pass"):
        directory, fingerprint = review.packet(self.root, self.session, self.state)
        report = {
            "fingerprint": fingerprint,
            "reviewer": "independent-test",
            "verdict": verdict,
            "scenarios": ["edit -> save -> retained"],
            "evidence": ["test result"],
            "findings": [],
            "unverified": [],
        }
        path = self.root.parent / (self.root.name + "-report.json")
        self.addCleanup(path.unlink, missing_ok=True)
        path.write_text(json.dumps(report))
        review.record(self.root, self.session, self.state, path)
        return path, directory

    def test_clean_session_needs_no_new_review(self):
        self.assertTrue(review.check(self.root, self.session, self.state)[0])

    def test_staged_unstaged_untracked_and_committed_changes_invalidate_review(self):
        (self.root / "app.txt").write_text("staged")
        self.git("add", "app.txt")
        (self.root / "new file.txt").write_text("new")
        path, directory = self.report()
        diff = (directory / "changes.diff").read_text()
        self.assertIn("staged", diff)
        self.assertIn("new file.txt", diff)
        self.assertTrue(review.check(self.root, self.session, self.state)[0])
        (self.root / "app.txt").write_text("unstaged")
        self.assertFalse(review.check(self.root, self.session, self.state)[0])
        with self.assertRaisesRegex(ValueError, "stale"):
            review.record(self.root, self.session, self.state, path)
        self.git("add", ".")
        self.git("commit", "-qm", "task commit")
        self.assertFalse(review.check(self.root, self.session, self.state)[0])
        new_directory, _ = review.packet(self.root, self.session, self.state)
        self.assertIn("unstaged", (new_directory / "changes.diff").read_text())

    def test_no_pass_with_material_unknowns(self):
        path, _ = self.report()
        report = json.loads(path.read_text())
        report["unverified"] = ["browser interaction not exercised"]
        path.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, "unknowns"):
            review.record(self.root, self.session, self.state, path)

    def test_stop_continues_once_and_reports_incomplete_on_repeat(self):
        (self.root / "app.txt").write_text("changed")
        event = {
            "cwd": str(self.root),
            "session_id": self.session,
            "hook_event_name": "Stop",
        }
        self.assertEqual(review.hook(event)["decision"], "block")
        repeated = review.hook({**event, "stop_hook_active": True})
        self.assertNotIn("decision", repeated)
        self.assertIn("incomplete", repeated["systemMessage"])
        self.report()
        self.assertEqual(review.hook(event), {})

    def test_session_start_does_not_reset_base_after_commits(self):
        (self.root / "app.txt").write_text("changed")
        self.git("commit", "-qam", "task")
        review.hook(
            {
                "cwd": str(self.root),
                "session_id": self.session,
                "hook_event_name": "SessionStart",
            }
        )
        self.assertEqual(
            review.read_state(self.root, self.session)["base"], self.state["base"]
        )

    def test_missing_session_start_is_not_reported_as_pass(self):
        result = review.hook(
            {"cwd": str(self.root), "session_id": "missing", "hook_event_name": "Stop"}
        )
        self.assertIn("not been reviewed", result["systemMessage"])

    def test_source_deletion_invalidates_review(self):
        self.report()
        (self.root / "app.txt").unlink()
        self.assertFalse(review.check(self.root, self.session, self.state)[0])

    def test_index_only_changes_invalidate_review_and_are_in_packet(self):
        self.report()
        blob = (
            subprocess.check_output(
                ["git", "-C", str(self.root), "hash-object", "-w", "--stdin"],
                input=b"staged-only implementation",
            )
            .decode()
            .strip()
        )
        self.git("update-index", "--cacheinfo", f"100644,{blob},app.txt")
        self.assertEqual((self.root / "app.txt").read_text(), "original")
        self.assertFalse(review.check(self.root, self.session, self.state)[0])
        directory, _ = review.packet(self.root, self.session, self.state)
        self.assertIn(
            "staged-only implementation", (directory / "staged.diff").read_text()
        )
        self.assertIn(
            "staged-only implementation", (directory / "unstaged.diff").read_text()
        )

    def test_registered_commands_handle_protocol_from_a_subdirectory(self):
        source = Path(review.__file__).resolve()
        target = self.root / "scripts/review/product_review.py"
        target.parent.mkdir(parents=True)
        shutil.copyfile(source, target)
        self.git("add", ".")
        self.git("commit", "-qm", "review tooling")
        nested = self.root / "frontend"
        nested.mkdir()
        config = json.loads((source.parents[2] / ".codex/hooks.json").read_text())

        def run(event, active=False):
            command = config["hooks"][event][0]["hooks"][0]["command"]
            result = subprocess.run(
                command,
                shell=True,
                cwd=nested,
                text=True,
                input=json.dumps(
                    {
                        "cwd": str(nested),
                        "session_id": "protocol-test",
                        "hook_event_name": event,
                        "stop_hook_active": active,
                    }
                ),
                capture_output=True,
                check=True,
            )
            return json.loads(result.stdout)

        self.assertEqual(run("SessionStart"), {})
        self.assertEqual(run("Stop"), {})
        (self.root / "app.txt").write_text("changed")
        self.assertEqual(run("Stop")["decision"], "block")
        self.assertIn("incomplete", run("Stop", active=True)["systemMessage"])


if __name__ == "__main__":
    unittest.main()
