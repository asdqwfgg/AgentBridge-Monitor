import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import zstandard  # noqa: E402

from agentbridge_monitor import api, config, pricing, sessions  # noqa: E402

CN = timezone(timedelta(hours=8))


class PricingTests(unittest.TestCase):
    def ts(self, text):
        return int(datetime.fromisoformat(text).replace(tzinfo=CN).timestamp() * 1000)

    def test_weekday_peak_and_weekend_offpeak(self):
        self.assertTrue(pricing.is_peak(self.ts("2026-12-08T10:00:00")))
        self.assertFalse(pricing.is_peak(self.ts("2026-12-08T12:30:00")))
        self.assertFalse(pricing.is_peak(self.ts("2026-12-12T10:00:00")))

    def test_cost_uses_tier_and_returns_none_for_unknown_model(self):
        peak = pricing.cost_cny("deepseek-flash", self.ts("2026-12-08T10:00:00"), 0, 1_000_000, 0)
        off = pricing.cost_cny("deepseek-flash", self.ts("2026-12-08T20:00:00"), 0, 1_000_000, 0)
        self.assertAlmostEqual(peak, 2.0, places=6)
        self.assertAlmostEqual(off, 1.0, places=6)
        self.assertIsNone(pricing.cost_cny("unknown-model", self.ts("2026-12-08T10:00:00"), 0, 1, 0))

    def test_cache_hit_is_cheaper(self):
        ts = self.ts("2026-12-08T10:00:00")
        hit = pricing.cost_cny("deepseek-flash", ts, 1_000_000, 0, 0)
        miss = pricing.cost_cny("deepseek-flash", ts, 0, 1_000_000, 0)
        self.assertLess(hit, miss)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_home = os.environ.get("AGENTBRIDGE_MONITOR_HOME")
        os.environ["AGENTBRIDGE_MONITOR_HOME"] = self.tmp.name
        config.load_config(force=True)

    def tearDown(self):
        if self.old_home is None:
            os.environ.pop("AGENTBRIDGE_MONITOR_HOME", None)
        else:
            os.environ["AGENTBRIDGE_MONITOR_HOME"] = self.old_home
        self.tmp.cleanup()

    def test_empty_discovery_is_explicit(self):
        os.environ["CODEX_HOME"] = str(Path(self.tmp.name) / "nope-codex")
        os.environ["DSH_HOME"] = str(Path(self.tmp.name) / "nope-dsh")
        os.environ["AGENTBRIDGE_HOME"] = str(Path(self.tmp.name) / "nope-bridge")
        try:
            found = config.discover()
            self.assertEqual(found["mode"], "empty")
            self.assertEqual(found["sources"]["codex"]["status"], "unconfigured")
        finally:
            for key in ("CODEX_HOME", "DSH_HOME", "AGENTBRIDGE_HOME"):
                os.environ.pop(key, None)

    def test_demo_mode_when_configured_and_empty(self):
        os.environ["CODEX_HOME"] = str(Path(self.tmp.name) / "nope-codex")
        os.environ["DSH_HOME"] = str(Path(self.tmp.name) / "nope-dsh")
        os.environ["AGENTBRIDGE_HOME"] = str(Path(self.tmp.name) / "nope-bridge")
        try:
            config.save_config({"demo": True, "bridge_root": None})
            found = config.discover()
            self.assertEqual(found["mode"], "demo")
        finally:
            for key in ("CODEX_HOME", "DSH_HOME", "AGENTBRIDGE_HOME"):
                os.environ.pop(key, None)


class LogsTests(unittest.TestCase):
    """The NDJSON reader must survive real bridge lines, including long fields."""

    def test_ndjson_entries_are_parsed_and_bounded(self):
        from agentbridge_monitor import logs

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task-abc.1.jsonl"
            long_text = "x" * (config.MAX_FIELD_CHARS + 500)
            lines = [
                '{"type":"session","sessionId":"s-1","cwd":"C:/ws"}',
                '{"type":"status","phase":"run","turn":2}',
                '{"type":"thinking","text":"planning"}',
                '{"type":"tool_call","tool":"pwsh","callId":"c1","input":{"cmd":"ls"}}',
                '{"type":"tool_result","callId":"c1","status":"completed","result":"ok"}',
                '{"type":"error","error":"boom"}',
                json.dumps({"type": "text", "text": long_text}),
            ]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")

            entries = logs.read_task_log({"task_id": "task-abc", "log_paths": {"ndjson": str(path)}})

            self.assertEqual(len(entries), len(lines))
            self.assertEqual([e["type"] for e in entries][:5], ["session", "status", "thinking", "tool_call", "tool_result"])
            self.assertEqual(entries[3]["callId"], "c1")
            self.assertFalse(entries[4]["error"])
            self.assertTrue(entries[5]["error"])
            self.assertGreater(len(entries[6]["text"]), config.MAX_FIELD_CHARS)
            self.assertIn("已截断", entries[6]["text"])


class DemoTests(unittest.TestCase):
    def test_demo_stream_has_revisions_and_no_zero_cost_claims(self):
        payload = api.stream_payload("demo:task-alpha")
        self.assertIsNotNone(payload)
        self.assertTrue(payload.get("demo"))
        self.assertEqual(len(payload["revisions"]), 2)
        self.assertGreater(payload["cost"]["cny"], 0)


class SessionParserTests(unittest.TestCase):
    def test_multiframe_zstd_turn_usage_and_tool_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.v4.jsonl.zstd"
            lines = [
                '{"type":"session","id":"session-test","createdAt":1,"cwd":"/tmp/demo"}',
                '{"type":"user/message","seq":1,"time":10,"data":{"content":[{"type":"text","text":"hello"}]}}',
                '{"type":"turn/start","seq":2,"time":11,"data":{"turn":1}}',
                '{"type":"assistant/message","seq":3,"time":12,"data":{"turn":1,"step":1,"message":{"role":"assistant","content":[{"type":"text","text":"working"}],"source":{"provider":"p","model":"deepseek-flash"}},"usage":{"inputTokens":1000,"outputTokens":100,"cacheReadTokens":500,"cacheWriteTokens":0,"totalTokens":1600}}}',
                '{"type":"tool/call","seq":4,"time":13,"data":{"turn":1,"callId":"c1","name":"pwsh","arguments":"{}"}}',
                '{"type":"tool/result","seq":5,"time":14,"data":{"turn":1,"message":{"source":{"callId":"c1"},"content":[{"type":"text","text":"ok"}]}}}',
            ]
            cctx = zstandard.ZstdCompressor()
            # two separate frames, like the host rewrites
            blob = cctx.compress(("\n".join(lines[:3]) + "\n").encode()) + cctx.compress(("\n".join(lines[3:]) + "\n").encode())
            path.write_bytes(blob)
            rec = sessions._parse_file(path, path.stat().st_size, 0)
            self.assertEqual(rec["id"], "session-test")
            self.assertEqual(len(rec["requests"]), 1)
            self.assertEqual(rec["requests"][0]["turn"], 1)
            self.assertEqual(rec["requests"][0]["cache_read"], 500)
            self.assertEqual(len(rec["tool_calls"]), 1)
            self.assertTrue(rec["first_user_text"].startswith("hello"))


if __name__ == "__main__":
    unittest.main()
