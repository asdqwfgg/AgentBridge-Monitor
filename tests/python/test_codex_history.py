"""Codex paginated-history adapter tests (no real user data involved)."""
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import sys  # noqa: E402

sys.path.insert(0, str(ROOT / "backend"))

from agentbridge_monitor import codex, codex_history  # noqa: E402


def _item(itype, **payload):
    body = {"type": itype}
    body.update(payload)
    return json.dumps(body, ensure_ascii=False)


def _build_store(home: Path) -> None:
    history = home / "thread_history_1.sqlite"
    con = sqlite3.connect(history)
    con.executescript(
        """
        create table thread_turns (
            thread_id text, turn_id text, status text, started_at integer, completed_at integer
        );
        create table thread_items (
            thread_id text, turn_id text, item_id text, rollout_ordinal integer,
            created_at_ms integer, item_json text, item_type text
        );
        """
    )
    thread = "01a00000-0000-7000-0000-000000000001"
    con.execute(
        "insert into thread_turns values (?,?,?,?,?)",
        (thread, "turn-1", "completed", 1796690000, 1796690100),
    )
    rows = [
        ("user-1", 1, 1796690001000, "userMessage", _item("userMessage", content=[{"type": "text", "text": "please run task-x"}])),
        ("call-1", 2, 1796690002000, "mcpToolCall", _item(
            "mcpToolCall", server="deepseek_worker", tool="submit_task", status="completed",
            arguments={"task_id": "task-x", "stage": "stage-a", "objective": "Do the thing exactly."})),
        ("call-2", 3, 1796690003000, "mcpToolCall", _item(
            "mcpToolCall", server="deepseek_worker", tool="review_task", status="completed",
            arguments={"task_id": "task-x", "decision": "ACCEPTED", "findings": "Accepted: evidence present."})),
        ("call-3", 4, 1796690004000, "mcpToolCall", _item(
            "mcpToolCall", server="codex_app", tool="update_running_summary", arguments={"labels": ["x"]})),
        ("msg-1", 5, 1796690005000, "agentMessage", _item("agentMessage", text="done, verified.")),
    ]
    con.executemany(
        "insert into thread_items values (?,?,?,?,?,?,?)",
        [(thread, "turn-1", item_id, ordn, ms, blob, itype) for item_id, ordn, ms, itype, blob in rows],
    )
    con.commit()
    con.close()

    state = home / "state_5.sqlite"
    con = sqlite3.connect(state)
    con.execute(
        "create table threads (id text, title text, cwd text, model text, created_at_ms integer, "
        "updated_at_ms integer, tokens_used integer, first_user_message text)"
    )
    con.execute(
        "insert into threads values (?,?,?,?,?,?,?,?)",
        (thread, "Supervisor thread", r"\\?\D:\AgentBridge", "gpt-6.1", 1796690000000, 1796690100000, 1234, "please run task-x"),
    )
    con.commit()
    con.close()


class CodexHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.old_codex = os.environ.get("CODEX_HOME")
        self.old_app = os.environ.get("AGENTBRIDGE_MONITOR_HOME")
        os.environ["CODEX_HOME"] = str(self.home)
        os.environ["AGENTBRIDGE_MONITOR_HOME"] = str(self.home / "app")
        _build_store(self.home)
        codex_history.reset_cache()
        codex.reset_cache()

    def tearDown(self):
        for key, old in (("CODEX_HOME", self.old_codex), ("AGENTBRIDGE_MONITOR_HOME", self.old_app)):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self.tmp.cleanup()

    def test_worker_calls_review_findings_and_metadata(self):
        recs = codex_history.scan(force=True)
        self.assertEqual(len(recs), 1)
        rec = recs[0]
        self.assertEqual(rec["source"], "codex-history")
        self.assertEqual(rec["cwd"], r"D:\AgentBridge")
        self.assertEqual(rec["title"], "Supervisor thread")
        self.assertEqual(rec["users"][0]["text"], "please run task-x")
        self.assertEqual(rec["assistants"][0]["text"], "done, verified.")
        self.assertEqual(rec["turns"][0]["status"], "completed")

        tools = [c["tool"] for c in rec["calls"]]
        self.assertEqual(tools, ["submit_task", "review_task"], "non-worker MCP servers must be ignored")
        submit, review = rec["calls"]
        self.assertEqual(submit["task_id"], "task-x")
        self.assertEqual(submit["stage"], "stage-a")
        self.assertEqual(submit["objective"], "Do the thing exactly.")
        self.assertEqual(review["decision"], "ACCEPTED")
        self.assertIn("Accepted", review["findings"])

    def test_codex_scan_merges_history_records(self):
        recs = codex.scan(force=True)
        history = [r for r in recs if r.get("source") == "codex-history"]
        self.assertEqual(len(history), 1)
        summary = codex.summary()
        self.assertEqual(summary["history_threads"], 1)
        self.assertEqual(summary["history_calls"], 2)
        self.assertEqual(summary["with_task_id"], 2)

    def test_missing_store_is_empty_and_harmless(self):
        os.environ["CODEX_HOME"] = str(self.home / "nope")
        codex_history.reset_cache()
        codex.reset_cache()
        self.assertEqual(codex_history.scan(force=True), [])
        self.assertEqual(codex.scan(force=True), [])
        self.assertEqual(codex_history.thread_count(), 0)


if __name__ == "__main__":
    unittest.main()
