"""离线执行三个模板的业务函数。只注入合成依赖，不导入信鸽、企业包或浏览器。"""

import ast
import datetime
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import openpyxl


CORE = Path(__file__).resolve().parents[1] / "skills" / "xinge-rpa"


def _difference(start, end):
    return (datetime.date.fromisoformat(end) - datetime.date.fromisoformat(start)).days


def _increment(date_str, duration, **kwargs):
    return (datetime.date.fromisoformat(date_str) + datetime.timedelta(days=duration)).isoformat()


def _table(lst, dic_arr, col_arr, defed, append, def_str):
    return [col_arr] + [[row.get(k) if row.get(k) is not None else defed for k in dic_arr] for row in lst]


def _response(data):
    return SimpleNamespace(text=json.dumps(data), status_code=200, raise_for_status=MagicMock())


def _start_from_template(filename, ns):
    src = (CORE / "templates" / filename).read_text(encoding="utf-8")
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "start")
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(filename), "exec"), ns)
    return ns["start"]


class TestScaffoldIntegration(unittest.TestCase):
    """在独立目录按实际文档挂载三个模板，用 CLI 检查两端契约。"""

    def test_manual_dwm_example_per_period_across_leap_month_and_week(self):
        manual = (CORE / "references" / "xinge-conventions.md").read_text(encoding="utf-8")
        example = manual.split("### 3.2 ", 1)[1].split("```python\n", 1)[1].split("```", 1)[0]
        code = compile(example + "    completed[execute_tag] = zd_file_name\n", "<manual-dwm>", "exec")
        completed = {}
        def periods(day_type, stat_date):
            stat = datetime.date.fromisoformat(stat_date)
            if day_type == "day":
                return stat_date, stat_date
            if day_type == "week":
                end = stat - datetime.timedelta(days=stat.weekday() + 1)
                start = end - datetime.timedelta(days=6)
            elif day_type == "month":
                end = stat.replace(day=1) - datetime.timedelta(days=1)
                start = end.replace(day=1)
            else:
                self.fail(day_type)
            return start.isoformat(), end.isoformat()
        skip = MagicMock(side_effect=lambda glv, sign, uni_ident: sign in completed)
        save_path = MagicMock(side_effect=lambda start, end, name: f"{start}~{end}-{name}")
        ns = dict(GLV_Z={}, GLV_LOG=MagicMock(), account="账号", shop_name="店铺", flow_name="报表",
                  completed=completed, generate_date_data_dwm=periods, get_flow_cfg=lambda **kw: {},
                  get_file_name=save_path, deter_exe_msg=skip)
        days = ["2024-02-29", "2024-03-01", "2024-03-02", "2024-03-04"]
        for day in days:
            ns["tem_date"] = day
            exec(code, ns)
        self.assertEqual(skip.call_count, 12)
        self.assertTrue(all(call.kwargs["uni_ident"] == "是" for call in skip.call_args_list))
        self.assertEqual(save_path.call_count, 8)
        self.assertEqual(len(set(completed.values())), 8)
        windows = {f"day-{day}~{day}" for day in days} | {
            "week-2024-02-19~2024-02-25", "week-2024-02-26~2024-03-03",
            "month-2024-01-01~2024-01-31", "month-2024-02-01~2024-02-29",
        }
        self.assertEqual(set(completed), {"账号-店铺-报表-" + period for period in windows})

    def test_bootstrap_mount_strict_and_missing_dependency(self):
        with tempfile.TemporaryDirectory(prefix="信鸽 离线 ") as tmp:
            root = Path(tmp)
            app = root / "新建应用"
            app.mkdir()
            cache = root / "project"
            source = cache / "8800000000000000001" / "7"
            modules = {
                "8499646584401379328": ["change_chrome"],
                "8509353705923231744": ["param_module", "message_module", "tool/Tools",
                                         "create_folder", "excel_module", "data_module"],
            }
            for pid, names in modules.items():
                for name in names:
                    module = source / f"a{pid}" / (name + ".py")
                    module.parent.mkdir(parents=True, exist_ok=True)
                    module.write_text("raise AssertionError('必须只读 AST')\n", encoding="utf-8")
            (source / "_tools.json").write_text(json.dumps([
                {"id": pid, "currentVersion": "7"} for pid in modules
            ]), encoding="utf-8")
            env = dict(os.environ, HOME=tmp, USERPROFILE=tmp, APPDATA=tmp, LOCALAPPDATA=tmp,
                       XINGE_DISABLE_PROC_HOST_DETECT="1", PYTHONDONTWRITEBYTECODE="1")

            def run(script, flags, expected=0):
                proc = subprocess.run(
                    [sys.executable, "-B", str(CORE / "scripts" / script),
                     "--xinge", str(app), "--json", *flags],
                    env=env, cwd=tmp, capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(proc.returncode, expected, proc.stderr or proc.stdout[-2000:])
                return json.loads(proc.stdout)

            probe = "inspect_xinge_env.py"
            flags = ["--root", str(cache), "--init-scaffold", "--ensure-packs"]
            data = run(probe, flags)
            self.assertTrue(data["scaffold_initialized"])
            self.assertEqual(data["missing_core_packs"], [])
            manual = (CORE / "references" / "xinge-conventions.md").read_text(encoding="utf-8")
            example = manual.split("### 6.1 ", 1)[1].split("```python\n", 1)[1].split("```", 1)[0]
            dispatch = app / "start_execute.py"
            code = dispatch.read_text(encoding="utf-8")
            blocks = []
            stems = []
            for tpl in sorted((CORE / "templates").glob("flow_*.py.tpl")):
                stem = tpl.name.split(".")[0]
                (app / f"{stem}.py").write_bytes(tpl.read_bytes())
                stems.append(stem)
                entry = example.replace("flow_report", stem).replace("示例报表", f"示例报表{len(stems)}")
                blocks.append(textwrap.indent(entry, " " * 12))
            self.assertEqual(len(stems), 3)
            imports = "".join(f"import {name}\n" for name in stems)
            code = code.replace("from zbot.by", imports + "from zbot.by", 1)
            anchor = "            err_status = False"
            self.assertEqual(code.count(anchor), 1)
            dispatch.write_text(code.replace(anchor, "\n".join(blocks) + anchor), encoding="utf-8")
            data = run(probe, flags)
            self.assertEqual(data["bootstrap_actions"]["created_scaffold_files"], [])
            self.assertEqual(data["bootstrap_actions"]["installed_packs"], [])
            self.assertEqual({m["stem"] for m in data["business_flows"] if m["is_mounted"]}, set(stems))
            validator = "validate_xinge_flow.py"
            strict = ["--mode", "project", "--strict-files", ",".join(s + ".py" for s in stems)]
            report = run(validator, strict)
            self.assertEqual([d["code"] for d in report["diagnostics"]], ["SCAFFOLD_LOGIN_PLACEHOLDER"])
            main = app / "main.py"
            src = main.read_text(encoding="utf-8")
            (app / "login_helper.py").write_text("def login(account, password): raise AssertionError\n", encoding="utf-8")
            src = src.replace("import sys", "import sys\nfrom login_helper import login", 1)
            src = src.replace("zd_login_result, login_page = False, None",
                              "zd_login_result, login_page = login(account=p_account, password=p_password)")
            main.write_text(src, encoding="utf-8")
            report = run(validator, strict)
            self.assertEqual(report["diagnostics"], [])
            (app / "a8509353705923231744" / "tool" / "Tools.py").unlink()
            data = run(probe, flags, 2)
            self.assertEqual(data["missing_pack_modules"], ["a8509353705923231744.tool.Tools"])
            report = run(validator, strict, 1)
            self.assertEqual([d["code"] for d in report["diagnostics"]], ["MISSING_LOCAL_PACK_MODULE"])


class TestTemplateScenarios(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.events = []
        self.page = MagicMock()
        self.page.web_data = {}
        self.page.get_cookies.return_value = SimpleNamespace(str="demo-session", dic={})
        self.page.get_user_agent.return_value = "demo-agent"
        self.web = MagicMock()
        self.web.get_current_page.return_value = self.page
        self.web.open.return_value = self.page
        self.http = MagicMock()
        self.ui = MagicMock()
        self.skip = MagicMock(return_value=False)
        self.storage = MagicMock(side_effect=lambda **kw: self.events.append(("storage", kw)))
        self.success = MagicMock(side_effect=lambda **kw: self.events.append(("success", kw)))
        self.logger = MagicMock()
        self.ns = {
            "os": os, "json": json, "Decimal": Decimal, "Workbook": openpyxl.Workbook,
            "web": self.web, "requests": self.http, "tools_chrome": self.ui,
            "GLV_Z": {"_glv_directory": str(self.root)}, "GLV_LOG": self.logger,
            "DateOptMode": SimpleNamespace(DAY="DAY"), "DateOptType": SimpleNamespace(ADD="ADD"),
            "PathType": SimpleNamespace(XPATH="xpath", ZPATH="zpath"), "ClickType": SimpleNamespace(Manual="manual"),
            "zbot": SimpleNamespace(
                date=SimpleNamespace(opt_difference_date=_difference, opt_increment_datetime=_increment),
                text=SimpleNamespace(convert_json_object=json.loads,
                                     replace_content=lambda t, a, b: t.replace(a, b)),
                file=MagicMock(),
            ),
            "random": MagicMock(), "time": SimpleNamespace(time=lambda: 0, sleep=lambda _: None),
            "deter_exe_msg": self.skip, "save_msg": self.success, "data_storage": self.storage,
            "add_excel_col": self.add_columns, "LIST_dic_list": _table,
            "get_file_name": lambda start_date, end_date, file_name: start_date + "-" + file_name,
            "folder_create": lambda directory, **kw: directory,
        }

    def add_columns(self, file_path, add_col, glv):
        path = Path(file_path)
        self.assertEqual(path.parent, self.root)
        self.assertTrue(path.is_file())
        self.assertEqual(add_col["RPA日期"], "'" + path.name[:10])
        self.events.append(("add", add_col))
        return 3, ["原表列"]

    def invoke(self, kind, end="2024-02-29"):
        entry = _start_from_template("flow_" + kind + ".py.tpl", self.ns)
        return entry("2024-02-29", end, "示例账号", "示例店铺", "示例业务")

    def assert_completed_once(self):
        self.assertEqual([e[0] for e in self.events], ["add", "storage", "success"])
        self.assertEqual(self.storage.call_args.kwargs["table_head_data"], ["原表列"])
        self.assertEqual(self.storage.call_args.kwargs["table_row_sum"], 3)
        self.assertEqual(self.storage.call_args.kwargs["file_ident"], "示例业务_unique")
        self.assertEqual(self.success.call_args.kwargs["sign"], self.skip.call_args.kwargs["sign"])
        self.assertEqual(self.success.call_args.kwargs["store"], "是")

    def test_reversed_range_never_returns_success_or_opens_page(self):
        for kind in ("json_to_excel", "http_export", "ui_automation"):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "开始日期"):
                self.invoke(kind, end="2024-02-28")
        self.assertEqual(self.events, [])
        self.assertEqual(self.web.mock_calls, [])
        self.assertEqual(self.http.mock_calls, [])

    def test_http_task_identity_and_cookie_isolation(self):
        self.http.post.return_value = _response({"task_id": "502-B"})
        def get(url, headers, timeout):
            if "export_list" in url:
                return _response({"datas": [
                    {"id": "502", "status": "导出完成", "url": "https://other.invalid/wrong"},
                    {"id": "502-B", "status": "导出完成", "url": "https://static.invalid/report"},
                ]})
            self.assertEqual(url, "https://static.invalid/report")
            self.assertNotIn("Cookie", headers)
            self.assertNotIn("Authorization", headers)
            self.assertEqual(timeout, 120)
            return SimpleNamespace(content=b"PK\x03\x04mock", status_code=200, raise_for_status=MagicMock())
        self.http.get.side_effect = get
        self.assertTrue(self.invoke("http_export"))
        self.assert_completed_once()
        self.assertNotIn("https://static.invalid", str(self.logger.mock_calls))
        self.assertNotIn("demo-session", str(self.logger.mock_calls))

    def test_http_timeout_or_failure_never_writes_success(self):
        self.http.post.return_value = _response({"task_id": "502"})
        self.http.get.return_value = _response({"datas": [{"id": 501, "status": "导出完成"}]})
        with self.assertRaises(TimeoutError):
            self.invoke("http_export")
        self.assertEqual(self.http.get.call_count, 30)
        self.http.get.return_value = _response({"datas": [{"id": 502, "status": "导出失败"}]})
        with self.assertRaisesRegex(ValueError, "导出失败"):
            self.invoke("http_export")
        self.assertEqual(self.events, [])

    def test_json_page_totals_excel_text_and_first_day_skipped(self):
        self.skip.side_effect = [True, False]
        rows = [
            {"stat_date": "2024-03-01", "item_id": "0000123456789012345678", "item_name": "=1+1",
             "pay_amt": "107758445", "pay_cnt": 0, "pay_rate": "0.9717"},
            {"stat_date": "2024-03-01", "item_id": "002", "item_name": "商品乙", "pay_amt": 0,
             "pay_cnt": 0.000000000045, "pay_rate": 0},
        ]
        def send(body, **kwargs):
            self.assertNotIn("data", self.page.web_data)
            self.page.web_data["data"] = body
            query = json.loads(body)
            self.assertEqual(query["startDate"], "2024-03-01")
            # 每页实返 1 条，远少于申请的 pageSize。仍须尊重明确的 total。
            return json.dumps({"code": 0, "data": {"list": [rows[query["pageNum"] - 1]], "total": 2}})
        self.page.httpsend.side_effect = send
        self.assertTrue(self.invoke("json_to_excel", end="2024-03-01"))
        self.assertEqual(self.page.httpsend.call_count, 2)
        self.assertNotIn("data", self.page.web_data)
        self.assert_completed_once()
        self.assertNotIn("0000123456789012345678", str(self.logger.mock_calls))
        workbook = openpyxl.load_workbook(next(self.root.glob("*.xlsx")))
        self.addCleanup(workbook.close)
        self.assertEqual(len(workbook.worksheets), 1)
        values = list(workbook.active.values)
        self.assertEqual(values[0], ("统计日期", "商品ID", "商品名称", "成交金额", "成交件数", "成交转化率"))
        self.assertEqual(values[1][1:], ("0000123456789012345678", "=1+1", "107758445.00", "0", "97.17%"))
        self.assertEqual(values[2][3:], ("0.00", "0.000000000045", "0.00%"))
        for row in workbook.active.rows:
            for cell in row:
                self.assertEqual((cell.number_format, cell.data_type), ("@", "s"))

    def test_short_page_without_total_or_later_omission(self):
        for first_total, pages in ((None, 3), (2, 2)):
            with self.subTest(first_total=first_total):
                self.events.clear()
                self.page.httpsend.reset_mock()
                self.page.httpsend.side_effect = [
                    {"code": "0", "data": {"list": [{"item_id": "A"}], "total": first_total}},
                    {"code": 0, "data": {"list": [{"item_id": "B"}]}},
                    {"code": 0, "data": {"list": []}},
                ]
                self.assertTrue(self.invoke("json_to_excel"))
                self.assertEqual(self.page.httpsend.call_count, pages)
                self.assert_completed_once()
                book = openpyxl.load_workbook(next(self.root.glob("*.xlsx")), read_only=True)
                try:
                    self.assertEqual([row[1] for row in book.active.values], ["商品ID", "A", "B"])
                finally:
                    book.close()

    def test_json_error_empty_repeat_and_incomplete_are_distinct(self):
        def row_page(items, total):
            return {"code": 0, "data": {"list": items, "total": total}}
        first = row_page([{"item_id": "x"}], 2)
        for response in ([None], [{"code": 0}], [{"code": 0, "data": {"other": []}}],
                         [first, first], [first, row_page([], 2)], [row_page([{}], 0)],
                         [{"code": False, "data": {"list": []}}], [first, row_page([], None)],
                         [first, row_page([{"item_id": "y"}], 3)]):
            with self.subTest(response=response):
                self.page.httpsend.side_effect = response
                with self.assertRaises(ValueError):
                    self.invoke("json_to_excel")
                self.assertEqual(self.events, [])
        self.page.httpsend.side_effect = [row_page([], 0)]
        self.assertTrue(self.invoke("json_to_excel"))
        self.assertEqual([e[0] for e in self.events], ["success"])
        self.storage.assert_not_called()

    def test_ui_releases_temporary_page_on_error_and_success(self):
        self.ui.handle_download_box.side_effect = lambda path, **kw: Path(path).write_bytes(b"\xef\xbb\xbf  <html>login")
        with self.assertRaisesRegex(ValueError, "下载落盘"):
            self.invoke("ui_automation")
        self.assertEqual(self.events, [])
        self.page.close.assert_called_once()
        self.ui.handle_download_box.side_effect = lambda path, **kw: Path(path).write_bytes(b"PK\x03\x04demo")
        self.assertTrue(self.invoke("ui_automation"))
        self.assert_completed_once()
        self.assertEqual(self.page.close.call_count, 2)
