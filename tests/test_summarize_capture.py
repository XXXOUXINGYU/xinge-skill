"""只用合成报文验证批量摘要、脱敏边界、数值格式线索、GBK 管道兼容和失败语义。"""

import json
import os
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

    def run_cli(self, *args, expect=0, env=None):
        before = {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--dir", str(self.root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=15,
        )
        self.assertEqual(proc.returncode, expect, proc.stderr)
        after = {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        self.assertEqual(before, after)
        return proc

    def test_component_and_period_diff_preview_and_response_privacy(self):
        for n in range(6):
            for period, span in (("day", 1), ("week", 7), ("month", 30)):
                name = f"组件{n}__{period}"
                request = {
                    "filter": {"span": span, "interval": period},
                    "token": "do-not-print",
                    "columns": [{"name": "uv"}, {"name": "z" if n == 1 else "x"}],
                    "override": None if period == "day" else False,
                }
                response = {
                    "results": [
                        {
                            "price": 12.34,
                            "name": "不可泄露客户旗舰店",
                            "authToken": "sensitive-secret",
                        }
                    ] * 8
                }
                for kind, content in (("request", request), ("response", response)):
                    (self.root / f"{name}.network-{kind}").write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
        output = self.run_cli("--json").stdout
        for value in ("do-not-print", "authToken", "sensitive-secret", "不可泄露客户旗舰店", "12.34"):
            self.assertNotIn(value, output)
        data = json.loads(output)
        self.assertEqual(data["issues"], [])
        self.assertEqual(data["unpaired"], [])
        self.assertEqual(len(data["components"]), 6)
        for periods in data["components"].values():
            self.assertEqual(len(periods), 3)
            day_req = periods["day"]["request"]
            self.assertEqual(day_req["sample_values"]["$.filter.span"], 1)
            self.assertEqual(day_req["sample_values"]["$.filter.interval"], "day")
            for period, expected_span in (("week", 7), ("month", 30)):
                entry = periods[period]
                self.assertEqual(entry["request"]["compared_with"], "day")
                self.assertEqual(
                    entry["request"]["diff"]["changed_paths"],
                    ["$.filter.interval", "$.filter.span", "$.override"],
                )
                changes_map = {c["path"]: (c["before"], c["after"]) for c in entry["request"]["diff"]["changes"]}
                self.assertEqual(changes_map["$.filter.span"], (1, expected_span))
                self.assertEqual(changes_map["$.filter.interval"], ("day", period))
                self.assertEqual(changes_map["$.override"], (None, False))
                rows = entry["response"]["arrays"]["$.results"]
                self.assertEqual(rows["count"], 8)
                self.assertEqual(rows["sample_rows"], [{"price": "number(float)", "name": "str"}] * 2)
                self.assertNotIn("sample_values", entry["response"])
        compact = self.run_cli("--limit", "1").stdout
        self.assertIn("变化 3 处", compact)
        self.assertIn("$.filter.interval: \"day\" -> \"month\"", compact)
        self.assertIn("仅展示部分变化路径", compact)
        self.assertNotIn("do-not-print", compact)
        self.assertNotIn("不可泄露", compact)

    def test_form_payload_invalid_files_and_scope(self):
        self.assertIn("没有可读", self.run_cli(expect=1).stderr)
        # 含末尾多余 & 与空段，验证 strict_parsing=False 容错。
        (self.root / "x__one.network-request").write_text(
            "q=%7B%22nested%22%3A0%7D&q=%5B%5D&sign=x&&", encoding="utf-8"
        )
        nested = self.root / "not-in-scope"
        nested.mkdir()
        (nested / "other.json").write_text("{}", encoding="utf-8")
        (self.root / "payload.json").write_text('{"x":true}', encoding="utf-8-sig")
        for file, raw in [
            ("bad.json", b'{"broken"'),
            ("empty.network-response", b""),
            ("page.network-response", b"<html>"),
            ("binary.network-response", b"\xff"),
        ]:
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
        self.assertEqual(entry["diff"]["changes"], [{"path": '$["outer.key"]', "before": "a", "after": "b"}])
        self.assertIn("仅单侧报文", self.run_cli().stdout)

    def test_null_zero_false_array_order_and_long_keys(self):
        for period, values in (("a", [False, 0, None, "id"]), ("b", [0, False, "", "id"])):
            (self.root / f"component__{period}.json").write_text(
                json.dumps({"data": values, "18800000000": "value"}), encoding="utf-8"
            )
        result = self.run_cli("--json")
        self.assertNotIn("18800000000", result.stdout)
        entry = json.loads(result.stdout)["components"]["component"]["b"]["json"]
        self.assertEqual(entry["diff"]["changed_paths"], ["$.data[0]", "$.data[1]", "$.data[2]"])
        self.assertIn("$.<id>", entry["shape"])

    def test_sensitive_precision_report_headers_dynamic_subtrees_and_formats(self):
        req_payload = {
            "session_count": 42,
            "sessions": 10,
            "token_usage": 256,
            "10023456": {"widget_interval": "day", "fieldCode": "pay_rate"},
            "507f1f77bcf86cd799439011": {"sort": "desc"},
            "short_100": "ok",
            "header_auth": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.sig",
            "extra_hdr": "sid=abcd1234; uid=efgh5678",
            "extra_hash": "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789ABCDEF",
            "mobile": "13812345678",
            "id_no": "11010119900101123X",
            "mail": "demo@example.com",
            "note": "这是一段用于测试超过三十二个字符截断长度上限的普通中文业务备注文本内容",
        }
        resp_payload = {
            "summary": {
                "成交金额(元)": "107758.00",
                "转化率(%)": "36.37%",
                "UV/PV": 0.3637,
                "件数": 120,
                "客单价": 89.5,
                "统计日期": "2026-12-30",
                "店铺名": "严禁泄露的客户店铺名",
                "20261230": {"当日UV": 500},
            },
            "rows": [
                {
                    "成交金额(元)": "107758.00",
                    "转化率(%)": "36.37%",
                    "UV/PV": 0.3637,
                    "件数": 120,
                    "客单价": 89.5,
                    "统计日期": "2026-12-30",
                    "客户昵称": "张三不可见",
                    "access_token": "secret-tok",
                }
            ],
        }
        (self.root / "看板(核心)__20261230.network-request").write_text(
            json.dumps(req_payload, ensure_ascii=False), encoding="utf-8"
        )
        (self.root / "看板(核心)__20261230.network-response").write_text(
            json.dumps(resp_payload, ensure_ascii=False), encoding="utf-8"
        )
        (self.root / "token__day.network-request").write_text("{}", encoding="utf-8")

        out = self.run_cli("--json", expect=2).stdout
        for leaked in (
            "10023456",
            "507f1f77bcf86cd799439011",
            "eyJhbGciOiJIUzI1Ni",
            "abcd1234",
            "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789ABCDEF",
            "13812345678",
            "11010119900101123X",
            "demo@example.com",
            "严禁泄露的客户店铺名",
            "张三不可见",
            "secret-tok",
            "107758.00",
            "36.37%",
            "0.3637",
        ):
            self.assertNotIn(leaked, out)

        data = json.loads(out)
        self.assertEqual(data["issues"], [{"file": "[未显示文件名]", "reason": "请使用不含敏感信息的简短组件和周期名"}])
        comp = data["components"]["看板(核心)"]["20261230"]
        req = comp["request"]
        self.assertTrue(req["masked_keys"])
        self.assertTrue(req["masked_values"])
        self.assertEqual(req["sample_values"]["$.session_count"], 42)
        self.assertEqual(req["sample_values"]["$.sessions"], 10)
        self.assertEqual(req["sample_values"]["$.token_usage"], 256)
        self.assertEqual(req["sample_values"]["$.<id>.widget_interval"], "day")
        self.assertEqual(req["sample_values"]["$.<id>.fieldCode"], "pay_rate")
        self.assertEqual(req["sample_values"]["$[<hex>].sort"], "desc")
        for red_k in ("$.header_auth", "$.extra_hdr", "$.extra_hash", "$.mobile", "$.id_no", "$.mail"):
            self.assertEqual(req["sample_values"][red_k], "[redacted]")
        self.assertLessEqual(len(req["sample_values"]["$.note"]), 32)

        resp = comp["response"]
        fmts = resp["field_formats"]
        self.assertEqual(fmts['$.summary["成交金额(元)"]'], "str(numeric)")
        self.assertEqual(fmts['$.summary["转化率(%)"]'], "str(percent)")
        self.assertEqual(fmts['$.summary["UV/PV"]'], "number(ratio_or_float)")
        self.assertEqual(fmts["$.summary.件数"], "number(int)")
        self.assertEqual(fmts["$.summary.客单价"], "number(float)")
        self.assertEqual(fmts["$.summary.统计日期"], "str(date)")
        self.assertEqual(fmts["$.summary.店铺名"], "str")
        self.assertEqual(fmts["$.summary.<id>.当日UV"], "number(int)")
        sample_row = resp["arrays"]["$.rows"]["sample_rows"][0]
        self.assertEqual(
            sample_row,
            {
                "成交金额(元)": "str(numeric)",
                "转化率(%)": "str(percent)",
                "UV/PV": "number(ratio_or_float)",
                "件数": "number(int)",
                "客单价": "number(float)",
                "统计日期": "str(date)",
                "客户昵称": "str",
            },
        )

    def test_bfs_shallow_priority_preserves_trailing_top_level_fields(self):
        payload = {
            "columns": [{"field": f"col_{i}", "title": f"列{i}"} for i in range(40)],
            "startDate": "2026-12-30",
            "endDate": "2026-12-30",
            "pageNum": 1,
            "interval": "day",
        }
        (self.root / "board__day.network-request").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        data = json.loads(self.run_cli("--json", "--limit", "10").stdout)
        req = data["components"]["board"]["day"]["request"]
        for key in ("$.startDate", "$.endDate", "$.pageNum", "$.interval"):
            self.assertIn(key, req["shape"])
            self.assertIn(key, req["sample_values"])
        self.assertEqual(req["sample_values"]["$.startDate"], "2026-12-30")
        self.assertEqual(req["sample_values"]["$.interval"], "day")

    def test_gbk_pipe_stdout_and_stderr_do_not_crash(self):
        gbk_env = dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="gbk")
        # 空目录错误流在 GBK 管道下不得抛 UnicodeEncodeError
        err_empty = self.run_cli(expect=1, env=gbk_env)
        self.assertIn("没有可读", err_empty.stderr)

        # 参数范围报错（parser.error 走 stderr）在 GBK 管道下同样不崩
        err_limit = self.run_cli("--limit", "0", expect=2, env=gbk_env)
        self.assertIn("1 到 500", err_limit.stderr)

        # 正常输出含中文与 GBK 外字符（如 ≤ / 超长截断省略号 …）在 GBK 管道下正常 UTF-8 输出
        (self.root / "核心指标__1日.network-request").write_text(
            json.dumps({"label": "门槛≤100且这是一段明显超过三十二个字符限制的中文业务说明用于验证截断与省略号", "interval": "day"}, ensure_ascii=False),
            encoding="utf-8",
        )
        (self.root / "核心指标__2周.network-request").write_text(
            json.dumps({"label": "门槛≤200", "interval": "week"}, ensure_ascii=False),
            encoding="utf-8",
        )
        ok_proc = self.run_cli(expect=0, env=gbk_env)
        self.assertIn("核心指标 / 1日 / request", ok_proc.stdout)
        self.assertIn("…", ok_proc.stdout)
        self.assertIn("$.interval: \"day\" -> \"week\"", ok_proc.stdout)


if __name__ == "__main__":
    unittest.main()
