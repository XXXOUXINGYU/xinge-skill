"""只用合成报文验证批量摘要、隔离边界和失败语义。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "xinge-rpa" / "scripts" / "summarize_capture.py"


class TestCaptureSummary(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_cli(self, *args, expect=0):
        before = {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "--dir", str(self.root), *args],
                              capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode, expect, proc.stderr)
        after = {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        self.assertEqual(before, after)
        return proc

    def test_component_and_period_diff_no_data_values(self):
        for n in range(6):
            for period, span in (("day", 1), ("week", 7), ("month", 30)):
                name = f"组件{n}__{period}"
                request = {"filter": {"span": span, "group": "private-value"}, "token": "do-not-print",
                           "columns": [{"name": "sensitive"}, {"name": "z" if n == 1 else "x"}],
                           "override": None if period == "day" else False}
                response = {"results": [{"price": 12.34, "name": "不可泄露", "authToken": "sensitive"}] * 8}
                for kind, content in (("request", request), ("response", response)):
                    (self.root / f"{name}.network-{kind}").write_text(json.dumps(content), encoding="utf-8")
        output = self.run_cli("--json").stdout
        for value in ("private-value", "do-not-print", "authToken", "sensitive", "不可泄露", "12.34"):
            self.assertNotIn(value, output)
        data = json.loads(output)
        self.assertEqual(data["issues"], [])
        self.assertEqual(data["unpaired"], [])
        self.assertEqual(len(data["components"]), 6)
        for periods in data["components"].values():
            self.assertEqual(len(periods), 3)
            for period in ("week", "month"):
                entry = periods[period]
                self.assertEqual(entry["request"]["compared_with"], "day")
                self.assertEqual(entry["request"]["diff"]["changed_paths"], ["$.filter.span", "$.override"])
                rows = entry["response"]["arrays"]["$.results"]
                self.assertEqual(rows["count"], 8)
                self.assertEqual(rows["sample_rows"], [{"price": "number", "name": "str"}] * 2)
        compact = self.run_cli("--limit", "1").stdout
        self.assertIn("变化 2 处", compact)
        self.assertIn("仅展示部分变化路径", compact)
        self.assertNotIn("private-value", compact)

    def test_form_payload_invalid_files_and_scope(self):
        self.assertIn("没有可读", self.run_cli(expect=1).stderr)
        (self.root / "x__one.network-request").write_text(
            "q=%7B%22nested%22%3A0%7D&q=%5B%5D&sign=x", encoding="utf-8")
        nested = self.root / "not-in-scope"
        nested.mkdir()
        (nested / "other.json").write_text("{}", encoding="utf-8")
        (self.root / "payload.json").write_text('{"x":true}', encoding="utf-8-sig")
        for file, raw in [("bad.json", b'{"broken"'), ("empty.network-response", b""),
                          ("page.network-response", b"<html>"), ("binary.network-response", b"\xff")]:
            (self.root / file).write_bytes(raw)
        data = json.loads(self.run_cli("--json", expect=2).stdout)
        self.assertEqual(len(data["issues"]), 4)
        self.assertEqual(set(data["components"]), {"x", "payload"})
        shape = data["components"]["x"]["one"]["request"]["shape"]
        self.assertEqual(shape["$.q[0].nested"], "number")
        self.assertNotIn("$.sign", shape)
        self.assertEqual(self.run_cli("--limit", "0", expect=2).stdout, "")

    def test_dotted_field_and_nested_path_are_distinct_and_get_is_advisory(self):
        for period in ("a", "b"):
            payload = {"outer.key": period, "outer": {"key": 1}, "session": "synthetic"}
            (self.root / f"x__{period}.network-request").write_text(json.dumps(payload), encoding="utf-8")
        (self.root / "get.network-response").write_text("[]", encoding="utf-8")
        data = json.loads(self.run_cli("--json").stdout)
        self.assertEqual(len(data["unpaired"]), 3)
        self.assertIn({"component": "get", "period": "default", "missing": "request"}, data["unpaired"])
        entry = data["components"]["x"]["b"]["request"]
        self.assertTrue(entry["masked_keys"])
        self.assertIn("$.outer.key", entry["shape"])
        self.assertEqual(entry["diff"]["changed_paths"], ['$["outer.key"]'])
        self.assertIn("仅单侧报文", self.run_cli().stdout)

    def test_null_zero_false_array_order_and_long_keys(self):
        for period, values in (("a", [False, 0, None, "id"]), ("b", [0, False, "", "id"])):
            (self.root / f"component__{period}.json").write_text(
                json.dumps({"data": values, "18800000000": "value"}), encoding="utf-8")
        result = self.run_cli("--json")
        self.assertNotIn("18800000000", result.stdout)
        entry = json.loads(result.stdout)["components"]["component"]["b"]["json"]
        self.assertEqual(entry["diff"]["changed_paths"], ["$.data[0]", "$.data[1]", "$.data[2]"])
