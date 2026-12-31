# -*- coding: utf-8 -*-
"""`inspect_xinge_env.py` 与 `locate_and_extract_yingdao.py` 离线合成目录测试。"""

import json
import os
from unittest import mock
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "xinge-rpa" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import inspect_xinge_env as ixe  # noqa: E402
import locate_and_extract_yingdao as lay  # noqa: E402


real_preflight = ixe._check_local_debug_preflight


class TestInspectXingeEnv(unittest.TestCase):
    """信鸽环境探针离线合成目录测试。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self._sys_tmp = self.root / "_sys_tmp"
        self._sys_tmp.mkdir()
        # 在所有探测入口隔离真实客户端、注册表、进程与 Node。专门测试再模拟各环境。
        for ctx in (
            mock.patch.dict(
                os.environ,
                {
                    "LOCALAPPDATA": str(self.root),
                    "APPDATA": str(self.root),
                    "USERPROFILE": str(self.root),
                    "HOME": str(self.root),
                    "XINGE_DISABLE_PROC_HOST_DETECT": "1",
                },
            ),
            mock.patch.object(Path, "home", return_value=self.root),
            mock.patch.object(tempfile, "gettempdir", return_value=str(self._sys_tmp)),
            mock.patch.object(ixe, "_check_local_debug_preflight", return_value=[]),
            mock.patch.object(ixe, "_check_chrome_devtools_mcp_preflight", return_value={}),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def test_blank_new_app_detection(self):
        blank_dir = self.root / "blank_app"
        blank_dir.mkdir()
        report = ixe.probe_xinge_environment(str(blank_dir))
        self.assertTrue(report["is_blank_new_app"])
        self.assertFalse(report["scaffold_initialized"])
        self.assertFalse(report["is_registered_xinge_app"])
        self.assertEqual(
            report["missing_core_packs"],
            ["a8509353705923231744", "a8499646584401379328"],
        )
        md = ixe._render_markdown(report)
        self.assertIn("[非信鸽注册目录提醒]", md)
        self.assertIn("[缺失核心基础包提醒]", md)
        self.assertIn("--init-scaffold", md)
        self.assertIn("--ensure-packs", md)
        self.assertIn("19 行", md)
        self.assertNotIn("8 行调试桩", md)
        self.assertNotIn("MISSING_WPS_COM", md)
        self.assertNotIn("请触发条件确认单询问用户", md)

        # 模拟信鸽客户端已注册 19 位 ID 目录且已安装两套基础包目录
        reg_dir = self.root / "8826148399400681472" / "1"
        (reg_dir / "a8509353705923231744").mkdir(parents=True)
        (reg_dir / "a8499646584401379328").mkdir(parents=True)
        self.assertEqual(len(ixe.probe_xinge_environment(str(reg_dir))["missing_core_packs"]), 2)
        ids = ["8509353705923231744", "8499646584401379328"]
        for pid in ids:
            (reg_dir / ("a" + pid) / "mock.py").write_text("pass", encoding="utf-8")
        self.assertEqual(len(ixe.probe_xinge_environment(str(reg_dir))["missing_core_packs"]), 2)
        (reg_dir / "_tools.json").write_text(json.dumps([{"id": i, "currentVersion": "5"} for i in ids]), encoding="utf-8")
        reg_report = ixe.probe_xinge_environment(str(reg_dir))
        self.assertTrue(reg_report["is_registered_xinge_app"])
        self.assertEqual(reg_report["missing_core_packs"], [])
        reg_md = ixe._render_markdown(reg_report)
        self.assertNotIn("[非信鸽注册目录提醒]", reg_md)
        self.assertNotIn("[缺失核心基础包提醒]", reg_md)

    def test_toml_comments_and_command_flags(self):
        config = self.root / "config.toml"
        prefix = '[mcp_servers.chrome-devtools]\ncommand = "npx"\n'
        config.write_text(prefix + 'args = ["chrome-devtools-mcp@latest"] # -y --autoConnect\n', encoding="utf-8")
        result = ixe._probe_codex_toml(config)
        self.assertTrue(result["npx_missing_yes"])
        self.assertTrue(result["missing_auto_connect"])
        config.write_text(prefix + 'args = ["-y", "chrome-devtools-mcp@latest", "--autoConnect=false"]\n', encoding="utf-8")
        result = ixe._probe_codex_toml(config)
        self.assertFalse(result["npx_missing_yes"])
        self.assertTrue(result["missing_auto_connect"])

    def test_brief_probe_keeps_contracts_and_flags_legacy_without_copying(self):
        tpl = (SCRIPTS_DIR.parent / "templates" / "flow_json_to_excel.py.tpl").read_text(encoding="utf-8")
        (self.root / "modern.py").write_text(tpl, encoding="utf-8")
        (self.root / "old.py").write_text(
            "def start(a,b,c,d,e):\n    return GLV_Z['_glv_日期对象']\n#if __name__ == '__main__':\n#    start()\n",
            encoding="utf-8",
        )
        (self.root / "old_open.py").write_text(
            "def start(a,b,c,d,e): return True\nif __name__ == '__main__': start()\n", encoding="utf-8"
        )
        pack = self.root / "a8509353705923231744"
        pack.mkdir()
        (pack / "util.py").write_text("def test_signature_probe(p): return p\n", encoding="utf-8")
        report = ixe.probe_xinge_environment(str(self.root))
        risks = {f["stem"]: f["reference_risks"] for f in report["business_flows"]}
        self.assertEqual(risks["modern"], [])
        self.assertEqual(risks["old"], ["旧调试桩", "含_glv_日期对象"])
        self.assertEqual(risks["old_open"], ["未注释__main__"])
        full = ixe._render_markdown(report)
        brief = ixe._render_markdown(report, brief=True)
        self.assertIn("test_signature_probe", full)
        self.assertNotIn("test_signature_probe", brief)
        self.assertIn("旧调试桩", brief)
        self.assertIn("modern.py", brief)
        self.assertIn("a8509353705923231744", brief)

    def test_dispatch_key_history_and_legacy_source_probe(self):
        se = self.root / "start_execute.py"
        se.write_text(
            "import p_first\n"
            "def start(account, shop_name, data_range, app_process):\n"
            "    key = '主表'\n    r = dete_exec_msg_sub(curr_process=key)\n"
            "    key = '副表'\n    r = dete_exec_msg_sub(curr_process=key)\n"
            "    r = dete_exec_msg_sub(curr_process='日志后报表')\n"
            "    res.get('k')\n    log.info('ok')\n    p_first.start()\n", encoding="gbk"
        )
        report = ixe.probe_xinge_environment(str(self.root))
        self.assertEqual([m["expanded_keys"] for m in report["start_execute"]["mounted_processes"]],
                         [["主表"], ["副表"], ["日志后报表"]])
        self.assertEqual(ixe._extract_start_execute_flow_pairs(se), [("日志后报表", "p_first")])

    def test_debug_preflight_wps_platform_matrix(self):
        from types import SimpleNamespace
        for platform, available, expected in (("linux", False, False), ("win32", False, True), ("win32", True, False)):
            reg = SimpleNamespace(HKEY_CLASSES_ROOT=0, OpenKey=mock.MagicMock())
            if not available:
                reg.OpenKey.side_effect = FileNotFoundError
            with self.subTest(platform=platform, available=available), mock.patch.object(sys, "platform", platform), \
                    mock.patch.dict(sys.modules, {"winreg": reg}):
                alerts = real_preflight(self.root, [], [])
                self.assertEqual("MISSING_WPS_COM" in {x["code"] for x in alerts}, expected)
                self.assertEqual(reg.OpenKey.called, platform == "win32")
                ixe._check_local_debug_preflight.return_value = alerts
                rendered = ixe._render_markdown(ixe.probe_xinge_environment(str(self.root)))
                self.assertEqual("_openpyxl_add_excel_col" in rendered, expected)

    def _make_source(self, root, version="20", marker="original"):
        src = root / "8800000000000000010" / version
        entries = []
        for pid in ("8499646584401379328", "8509353705923231744"):
            path = src / f"a{pid}"
            path.mkdir(parents=True)
            (path / "entry.py").write_text(marker, encoding="utf-8")
            if pid == "8509353705923231744":
                for module in ("message_module.py", "param_module.py"):
                    (path / module).write_text("pass", encoding="utf-8")
            entries.append({"id": pid, "name": pid, "currentVersion": version})
        (src / "_tools.json").write_text(json.dumps(entries), encoding="utf-8")
        return src

    def test_explicit_root_boundaries_and_incomplete_exit(self):
        import contextlib
        import io
        target = self.root / "isolated" / "app"
        target.mkdir(parents=True)
        allowed = self.root / "empty"
        allowed.mkdir()
        self._make_source(self.root / "Xinge" / "project", "900")
        self._make_source(self.root, "901")
        self.assertNotIn(self.root, ixe._pack_root_candidates(target, None))
        self.assertEqual(ixe._pack_root_candidates(target, str(allowed)), [allowed])
        with self.assertRaises(FileNotFoundError):
            ixe.ensure_xinge_scaffold_and_packs(str(target), ensure_packs=True, root_arg=str(allowed / "gone"))
        args = ["inspect", "--xinge", str(target), "--root", str(allowed), "--ensure-packs", "--json"]
        for extra in (["--find", "应用", "--ensure-packs"], ["--packs", "8509353705923231744"]):
            argv = ["inspect", "--xinge", str(target), "--init-scaffold", *extra]
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as err:
                ixe.main()
            self.assertEqual(err.exception.code, 2)
            self.assertEqual(list(target.iterdir()), [])
        stream = io.StringIO()
        with mock.patch.object(sys, "argv", args), contextlib.redirect_stdout(stream), \
                mock.patch.object(ixe, "_discover_cross_app_sign_assets", return_value=[]) as discover:
            self.assertEqual(ixe.main(), 2)
            self.assertEqual(discover.call_args.kwargs["project_root_arg"], str(allowed))
        self.assertEqual(len(json.loads(stream.getvalue())["bootstrap_actions"]["unresolved_packs"]), 2)
        self.assertEqual(list(target.iterdir()), [])
        self._make_source(allowed)
        with mock.patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ixe.main(), 0)
        self.assertEqual({x["currentVersion"] for x in json.loads((target / "_tools.json").read_bytes())}, {"20"})

    def test_module_presence_required_for_pack_selection_and_registration(self):
        import contextlib
        import io
        root = self.root / "project"
        pid = "8509353705923231744"
        src = self._make_source(root, "20")
        incomplete = self._make_source(root, "30", "incomplete")
        (incomplete / f"a{pid}" / "message_module.py").unlink()
        target = self.root / "app"
        target.mkdir()
        with self.assertRaises(FileNotFoundError):
            ixe.ensure_xinge_scaffold_and_packs(str(target), init_scaffold=True, root_arg=str(root / "absent"))
        self.assertEqual(list(target.iterdir()), [])
        result = ixe.ensure_xinge_scaffold_and_packs(str(target), True, True, root_arg=str(root))
        self.assertEqual(result["unresolved_packs"], [])
        self.assertEqual({p["id"]: p["version"] for p in result["installed_packs"]}[pid], "20")
        self.assertTrue((target / f"a{pid}" / "message_module.py").is_file())
        (target / "report.py").write_text(
            "PRIVATE_SETTING = 'synthetic-value-must-not-be-reported'\n"
            "def start():\n"
            f"    import a{pid}.tool.Tools as tools\n"
            "    return tools.execute()\n", encoding="utf-8"
        )
        old = (target / "_tools.json").read_bytes()
        stream = io.StringIO()
        argv = ["inspect", "--xinge", str(target), "--root", str(root), "--ensure-packs", "--json"]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(stream):
            self.assertEqual(ixe.main(), 2)
        self.assertNotIn("synthetic-value-must-not-be-reported", stream.getvalue())
        data = json.loads(stream.getvalue())
        self.assertEqual(data["missing_pack_modules"], [f"a{pid}.tool.Tools"])
        self.assertEqual(data["missing_core_packs"], [f"a{pid}"])
        self.assertEqual(data["bootstrap_actions"]["unresolved_packs"], [pid])
        self.assertIn("tool.Tools", ixe._render_markdown(data, brief=True))
        self.assertEqual((target / "_tools.json").read_bytes(), old)
        self.assertTrue(ixe._same_pack_files(target / f"a{pid}", src / f"a{pid}"))

    def test_pack_repair_preserves_original_and_proves_version(self):
        sources = self.root / "project"
        first = self._make_source(sources, "20")
        self._make_source(sources, "30", "updated")
        target = self.root / "app"
        target.mkdir()
        tools = target / "_tools.json"
        old = b'[{"id":"8509353705923231744","currentVersion":"10","custom":"keep"}]'
        tools.write_bytes(old)
        local = target / "a8499646584401379328"
        local.mkdir()
        (local / "entry.py").write_bytes((first / local.name / "entry.py").read_bytes())
        res = ixe.ensure_xinge_scaffold_and_packs(str(target), ensure_packs=True, root_arg=str(sources))
        backup_path = Path(res["tools_backup"])
        self.assertEqual(backup_path.read_bytes(), old)
        self.assertEqual(backup_path.parent.name, "xinge-rpa-backups")
        self.assertEqual(list(target.glob("*.bak")), [], "app_dir 内不得残留任何 .bak 文件")
        self.assertFalse(res["unresolved_packs"])
        meta = {i["id"]: i for i in json.loads(tools.read_bytes())}
        self.assertEqual(meta["8499646584401379328"]["currentVersion"], "20")
        self.assertEqual(meta["8509353705923231744"]["currentVersion"], "30")
        self.assertEqual(meta["8509353705923231744"]["custom"], "keep")
        self.assertEqual((target / "a8509353705923231744" / "entry.py").read_bytes(), b"updated")
        (local / "entry.py").write_text("local_changes", encoding="utf-8")
        tools.write_bytes(json.dumps([meta["8509353705923231744"]]).encode())
        res = ixe.ensure_xinge_scaffold_and_packs(str(target), ensure_packs=True, root_arg=str(sources))
        self.assertEqual(res["unresolved_packs"], ["8499646584401379328"])
        self.assertEqual((local / "entry.py").read_bytes(), b"local_changes")
        self.assertEqual(len(json.loads(tools.read_bytes())), 1)

    def test_pack_malformed_meta_collision_and_transaction_rollback(self):
        root = self.root / "project"
        src = self._make_source(root)
        target = self.root / "app"
        target.mkdir()
        tools = target / "_tools.json"
        def install():
            return ixe.ensure_xinge_scaffold_and_packs(
                str(target), init_scaffold=True, ensure_packs=True, root_arg=str(root)
            )
        for raw in (b"{", b"{}", b"[null]", b'[{"id":"1"},{"id":"a1"}]'):
            tools.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "_tools.json"):
                install()
            self.assertEqual(tools.read_bytes(), raw)
            self.assertEqual(list(target.iterdir()), [tools])
        tools.write_bytes(b"[]")
        path = target / "a8509353705923231744"
        path.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            install()
        self.assertEqual(path.read_bytes(), b"keep")
        path.unlink()
        path.mkdir()
        replace = os.replace
        def fail_metadata(a, b):
            if Path(b) == tools:
                raise PermissionError("simulated")
            return replace(a, b)
        for ctx in (mock.patch.object(ixe.os, "replace", side_effect=fail_metadata),
                    mock.patch.object(ixe.shutil, "copytree", side_effect=OSError("simulated"))):
            with ctx, self.assertRaises(OSError):
                install()
            self.assertEqual(tools.read_bytes(), b"[]")
            self.assertTrue(path.is_dir())
            self.assertEqual(list(path.iterdir()), [])
            self.assertFalse((target / "a8499646584401379328").exists())
            self.assertFalse((target / "main.py").exists())
            self.assertFalse(list(target.glob(".xinge-stage-*")))
            self.assertEqual(list(target.glob("*.bak")), [])
            self.assertEqual(list((self._sys_tmp / "xinge-rpa-backups").glob("*.bak")) if (self._sys_tmp / "xinge-rpa-backups").exists() else [], [])
        (src / "_tools.json").write_bytes(b"{")
        self.assertEqual(len(install()["unresolved_packs"]), 2)
        self.assertEqual(tools.read_bytes(), b"[]")

    def test_ensure_xinge_scaffold_and_packs_atomic_sync(self):
        proj_root = self.root / "project"
        # 源成熟项目：带有 v230 基础流程包与 v60 基础工具包 + __pycache__ 垃圾
        src_app = proj_root / "8800000000000000010" / "5"
        (src_app / "a8509353705923231744" / "__pycache__").mkdir(parents=True)
        (src_app / "a8509353705923231744" / "_config.json").write_text("[]", encoding="utf-8")
        (src_app / "a8509353705923231744" / "excel_module.py").write_text("def add_excel_col(*a, **kw): pass\n", encoding="utf-8")
        for module in ("message_module.py", "param_module.py"):
            (src_app / "a8509353705923231744" / module).write_text("pass", encoding="utf-8")
        (src_app / "a8509353705923231744" / "__pycache__" / "junk.pyc").write_bytes(b"00")
        (src_app / "a8499646584401379328").mkdir(parents=True)
        (src_app / "a8499646584401379328" / "_config.json").write_text("[]", encoding="utf-8")
        (src_app / "a8499646584401379328" / "tools.py").write_text("pass", encoding="utf-8")
        (src_app / "_tools.json").write_text(
            json.dumps(
                [
                    {
                        "id": "8499646584401379328",
                        "name": "纵道基础工具指令集",
                        "currentVersion": "60",
                        "currentTime": "2026-11-18 18:37:28",
                        "latestVersion": "60",
                        "latestTime": "2026-11-18 18:37:28",
                    },
                    {
                        "id": "8509353705923231744",
                        "name": "纵道基础流程指令集",
                        "currentVersion": "230",
                        "currentTime": "2026-12-02 16:33:51",
                        "latestVersion": "231",
                        "latestTime": "2026-12-26 22:30:51",
                    },
                ],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        # 目标新建空白应用（仅含空 _tools.json: []）
        dst_app = proj_root / "8800000000000000099" / "1"
        dst_app.mkdir(parents=True)
        (dst_app / "_tools.json").write_text("[]", encoding="utf-8")

        res = ixe.ensure_xinge_scaffold_and_packs(
            str(dst_app),
            init_scaffold=True,
            ensure_packs=True,
            root_arg=str(proj_root),
        )
        self.assertEqual(set(res["created_scaffold_files"]), {"main.py", "global_data.py", "start_execute.py"})
        self.assertEqual({p["id"] for p in res["installed_packs"]}, {"8509353705923231744", "8499646584401379328"})
        self.assertEqual(res["unresolved_packs"], [])
        self.assertTrue((dst_app / "a8509353705923231744" / "excel_module.py").is_file())
        self.assertFalse((dst_app / "a8509353705923231744" / "__pycache__").exists())

        synced_tools = json.loads((dst_app / "_tools.json").read_text(encoding="utf-8"))
        self.assertEqual({t["id"] for t in synced_tools}, {"8509353705923231744", "8499646584401379328"})

        # 二次重复执行完全幂等，不重复写入或覆盖已有骨架
        (dst_app / "start_execute.py").write_text("# custom marker\n", encoding="utf-8")
        res2 = ixe.ensure_xinge_scaffold_and_packs(
            str(dst_app),
            init_scaffold=True,
            ensure_packs=True,
            root_arg=str(proj_root),
        )
        self.assertEqual(res2["created_scaffold_files"], [])
        self.assertEqual(res2["installed_packs"], [])
        self.assertEqual(set(res2["already_present_packs"]), {"8509353705923231744", "8499646584401379328"})
        self.assertEqual((dst_app / "start_execute.py").read_text(encoding="utf-8"), "# custom marker\n")

    def test_mature_app_prefix_signature_sign_module_and_add_col(self):
        app_dir = self.root / "dy_app"
        app_dir.mkdir()
        (app_dir / "dy_sign.py").write_text(
            '"""抖店加签模块"""\n'
            "class _InternalCipher:\n"
            "    def _step(self):\n"
            "        return 1\n\n"
            "def get_a_bogus(query_str, user_agent):\n"
            '    """生成 a_bogus 参数"""\n'
            "    return ''\n",
            encoding="utf-8",
        )
        flow_code = (
            '"""抖店-资金账单"""\n'
            "from zbot.by import GLV_Z, GLV_LOG\n"
            "from a8509353705923231744.excel_module import add_excel_col\n\n"
            "def start(start_date, end_date, account, shop_name, shop_id, flow_name, cfg_data=None):\n"
            "    add_col = {'RPA日期': \"'\" + start_date, '店铺名': shop_name, 'RPA店铺ID': shop_id}\n"
            "    add_excel_col(file_path='a.xlsx', add_col=add_col, glv=GLV_Z)\n"
            "    GLV_LOG.p().info('ok')\n"
            "    return True\n"
        )
        (app_dir / "dy_bill.py").write_text(flow_code, encoding="utf-8")
        (app_dir / "dy_order.py").write_text(flow_code, encoding="utf-8")
        (app_dir / "start_execute.py").write_text(
            "import dy_bill\n"
            "import dy_order\n"
            "from zbot.by import GLV_Z\n"
            "from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg\n\n"
            "def start(account='', shop_name='', shop_id='', data_range='全部', app_process='', cfg_data=None):\n"
            "    shop_unique_tag = f'{account}-{shop_name}'\n"
            "    res = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='资金账单')\n"
            "    k = res['zd_opt_key']\n"
            "    if res['zd_opt_result'] == False:\n"
            "        dy_bill.start('2026-01-01', '2026-01-01', account, shop_name, shop_id, k, cfg_data)\n"
            "        save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{k}')\n"
            "    return True\n",
            encoding="utf-8",
        )

        report = ixe.probe_xinge_environment(str(app_dir))
        self.assertFalse(report["is_blank_new_app"])
        self.assertEqual(report["naming_convention"]["inferred_prefixes"][0], "dy_")
        self.assertEqual(
            report["conventions"]["dominant_add_col_keys"],
            ["RPA日期", "店铺名", "RPA店铺ID"],
        )
        self.assertTrue(any(m["module_import"] == "dy_sign" for m in report["reusable_tool_modules"]))
        md = ixe._render_markdown(report)
        self.assertIn("[推荐加签入口]", md)
        self.assertIn("get_a_bogus", md)

    def test_find_xinge_apps_in_synthetic_project_root(self):
        proj_root = self.root / "project"
        app_v2 = proj_root / "8800000000000000001" / "2"
        app_v2.mkdir(parents=True)
        (app_v2 / "start_execute.py").write_text(
            "import sycm_rank\n"
            "def start():\n"
            "    res = dete_exec_msg_sub(curr_process='生意参谋-商品排行-日')\n",
            encoding="utf-8",
        )
        (app_v2 / "sycm_rank.py").write_text('"""生意参谋-商品排行-日"""\n', encoding="utf-8")

        found = ixe._find_xinge_apps("生意参谋 商品排行", root_arg=str(proj_root))
        self.assertGreaterEqual(len(found["results"]), 1)
        self.assertTrue(found["results"][0]["app_dir"].endswith(str(Path("8800000000000000001") / "2")))

    def test_mixed_signature_prefers_account_and_mcp_host_preflight(self):
        app_dir = self.root / "compass_mixed"
        app_dir.mkdir()
        for fname in ("p_old1.py", "p_old2.py", "p_good6.py", "p_enum9.py"):
            (app_dir / fname).write_text('"""罗盘子流程"""\ndef start(*args):\n    return True\n', encoding="utf-8")
        (app_dir / "start_execute.py").write_text(
            "import p_old1, p_old2, p_good6, p_enum9\n"
            "from zbot.by import GLV_Z\n"
            "from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg\n\n"
            "def start(account='', shop_name='', shop_id='', data_range='全部', app_process='', cfg_data=None):\n"
            "    start_date = GLV_Z['_glv_E_开始日期']\n"
            "    end_date = GLV_Z['_glv_E_结束日期']\n"
            "    shop_unique_tag = f'{account}-{shop_name}'\n"
            "    for sell_S in ['全部', '自营']:\n"
            "        for content_S in ['直播', '短视频']:\n"
            "            r0 = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process=f'细分-{sell_S}-{content_S}')\n"
            "            if r0['zd_opt_result'] == False:\n"
            "                p_enum9.start(start_date, end_date, account, shop_name, shop_id, '细分', sell_S, content_S, cfg_data)\n"
            "    r1 = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='旧1')\n"
            "    zd_opt_key = r1['zd_opt_key']\n"
            "    if r1['zd_opt_result'] == False:\n"
            "        p_old1.start(start_date, end_date, shop_name, shop_id, zd_opt_key)\n"
            "        p_old2.start(start_date, end_date, shop_name, shop_id, zd_opt_key)\n"
            "        p_good6.start(start_date, end_date, account, shop_name, shop_id, zd_opt_key)\n"
            "    return True\n",
            encoding="utf-8",
        )
        report = ixe.probe_xinge_environment(str(app_dir))
        ec = report["start_execute"]["entry_convention"]
        self.assertEqual(ec["dominant_arg_count"], 6)
        self.assertIn("account", ec["sample_dispatch_call"])
        self.assertIn("cfg_data", ec["available_context_vars"])

        # 验证 npx 漏 -y 检测、漏 --autoConnect 检测、Antigravity 拒绝空插件目录假阳性与 CLAUDECODE 识别
        self.assertTrue(
            ixe._srv_has_npx_missing_yes({"command": "cmd", "args": ["/c", "npx", "chrome-devtools-mcp@latest"]})
        )
        self.assertFalse(
            ixe._srv_has_npx_missing_yes({"command": "cmd", "args": ["/c", "npx", "-y", "chrome-devtools-mcp@latest"]})
        )
        self.assertTrue(
            ixe._srv_missing_attach_arg({"command": "cmd", "args": ["/c", "npx", "-y", "chrome-devtools-mcp@latest"]})
        )
        self.assertFalse(
            ixe._srv_missing_attach_arg(
                {"command": "cmd", "args": ["/c", "npx", "-y", "chrome-devtools-mcp@latest", "--autoConnect"]}
            )
        )
        self.assertFalse(
            ixe._srv_missing_attach_arg(
                {"command": "npx", "args": ["-y", "chrome-devtools-mcp@latest", "--browserUrl=http://127.0.0.1:9222"]}
            )
        )

        # 构造模拟 home：chrome-devtools-plugin 目录仅含 skills 无 mcp_config.json，且 ~/.gemini/config/mcp_config.json 漏 --autoConnect
        fake_home = self.root / "fake_home"
        (fake_home / ".gemini" / "config" / "plugins" / "chrome-devtools-plugin" / "skills").mkdir(parents=True)
        agy_mcp_cfg = fake_home / ".gemini" / "config" / "mcp_config.json"
        agy_mcp_cfg.write_text(
            json.dumps(
                {"mcpServers": {"chrome-devtools": {"command": "cmd", "args": ["/c", "npx", "-y", "chrome-devtools-mcp@latest"]}}},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        agy_probe_bad = ixe._probe_single_host_mcp("antigravity", fake_home)
        self.assertTrue(agy_probe_bad["configured"])
        self.assertTrue(agy_probe_bad["missing_auto_connect"])
        self.assertEqual(agy_probe_bad["source"], str(agy_mcp_cfg))

        # 补上 --autoConnect 后 missing_auto_connect 应为 False
        agy_mcp_cfg.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "chrome-devtools": {
                            "command": "cmd",
                            "args": ["/c", "npx", "-y", "chrome-devtools-mcp@latest", "--autoConnect"],
                        }
                    }
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        agy_probe_ok = ixe._probe_single_host_mcp("antigravity", fake_home)
        self.assertTrue(agy_probe_ok["configured"])
        self.assertFalse(agy_probe_ok["missing_auto_connect"])

        # Codex config.toml 漏 --autoConnect vs 含 --autoConnect
        codex_cfg = fake_home / ".codex" / "config.toml"
        codex_cfg.parent.mkdir(parents=True, exist_ok=True)
        codex_cfg.write_text(
            '[mcp_servers.chrome-devtools]\ncommand = "cmd"\nargs = ["/c", "npx", "-y", "chrome-devtools-mcp@latest"]\n',
            encoding="utf-8",
        )
        self.assertTrue(ixe._probe_codex_toml(codex_cfg)["missing_auto_connect"])
        codex_cfg.write_text(
            '[mcp_servers.chrome-devtools]\ncommand = "cmd"\nargs = ["/c", "npx", "-y", "chrome-devtools-mcp@latest", "--autoConnect"]\ndefault_tools_approval_mode = "approve"\n',
            encoding="utf-8",
        )
        codex_ok = ixe._probe_codex_toml(codex_cfg)
        self.assertFalse(codex_ok["missing_auto_connect"])
        self.assertTrue(codex_ok["approval_mode_approved"])

        import os as _os
        saved_env = dict(_os.environ)
        try:
            _os.environ["XINGE_DISABLE_PROC_HOST_DETECT"] = "1"
            for k in list(_os.environ.keys()):
                if k.startswith(("CODEX_", "CODEBUDDY", "WORKBUDDY", "ZCODE", "CLAUDE", "CURSOR_", "ANTIGRAVITY_", "VSCODE_")) or k in ("GEMINI_CLI", "TERM_PROGRAM", "ACP_AGENT"):
                    _os.environ.pop(k, None)
            _os.environ["CLAUDECODE"] = "1"
            self.assertEqual(ixe._detect_current_mcp_host(), "claude")
            _os.environ.pop("CLAUDECODE", None)
            _os.environ["VSCODE_IPC_HOOK"] = r"\\.\pipe\CodeBuddy-ipc-sock"
            self.assertEqual(ixe._detect_current_mcp_host(), "codebuddy")
        finally:
            _os.environ.clear()
            _os.environ.update(saved_env)

        # 验证下划线命名 chrome_devtools 同样可被识别并检查 --autoConnect
        underscore_cfg = fake_home / "underscore_mcp.json"
        underscore_cfg.write_text(
            json.dumps(
                {"mcpServers": {"chrome_devtools": {"command": "npx", "args": ["-y", "chrome-devtools-mcp@latest"]}}},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        ok_u, _, _, miss_ac_u = ixe._probe_json_mcp_file(underscore_cfg)
        self.assertTrue(ok_u)
        self.assertTrue(miss_ac_u)

    def test_implicit_sign_wrapper_local_js_sibling_clues_and_cross_app_fallback(self):
        proj_root = self.root / "project"
        # 应用 1：得物风格（函数名无 sign 但带 signer 形参 + md5，顶层有 DE_WU_SIGIN.js，兄弟流内联 execjs）
        dw_app = proj_root / "8811000000000000001" / "17"
        dw_app.mkdir(parents=True)
        (dw_app / "DE_WU_SIGIN.js").write_text("// obfuscated sign js\n", encoding="utf-8")
        (dw_app / "dw_h5.py").write_text(
            '"""得物 H5 请求封装"""\n'
            "import hashlib\n\n"
            "def read_response(raw):\n"
            "    return raw\n\n"
            "def h5_request(page, headers, signer, path, params):\n"
            "    raw_tok = signer.call('get_encoded_parse_token', params)\n"
            "    signed = {**params, 'sign': hashlib.md5(str(raw_tok).encode()).hexdigest()}\n"
            "    return signed\n",
            encoding="utf-8",
        )
        (dw_app / "dw_http_plain.py").write_text(
            "def post(session, url, body):\n"
            "    return session.post(url, json=body)\n",
            encoding="utf-8",
        )
        (dw_app / "dw_bill_export.py").write_text(
            '"""得物账单导出"""\n'
            "import execjs\n"
            "from dw_h5 import h5_request\n\n"
            "def start(start_date, end_date, account, shop_name, flow_name):\n"
            "    return True\n",
            encoding="utf-8",
        )
        rep_dw = ixe.probe_xinge_environment(str(dw_app), project_root=str(proj_root))
        self.assertEqual(rep_dw["local_js_assets"], ["DE_WU_SIGIN.js"])
        dw_h5_mod = next(m for m in rep_dw["reusable_tool_modules"] if m["module_import"] == "dw_h5")
        h5_fn = next(f for f in dw_h5_mod["public_functions"] if f["name"] == "h5_request")
        self.assertTrue(h5_fn["is_sign_entry"])
        plain_mod = next(m for m in rep_dw["reusable_tool_modules"] if m["module_import"] == "dw_http_plain")
        self.assertFalse(plain_mod["public_functions"][0]["is_sign_entry"])
        bf_dw = rep_dw["business_flows"][0]
        self.assertIn("execjs", bf_dw["inline_sign_clues"])
        self.assertIn("dw_h5.h5_request", bf_dw["inline_sign_clues"])
        # 当前应用已有加签模块与 .js，不应冗余触发跨应用兜底扫描
        self.assertEqual(rep_dw["cross_app_sign_assets"], [])
        md_dw = ixe._render_markdown(rep_dw)
        self.assertIn("DE_WU_SIGIN.js", md_dw)
        self.assertIn("[含加签/鉴权参考:", md_dw)

        # 应用 2：抖店成熟工程（含 dy_sign.py + resources/douyin_sign/new_AB_SIGN.js）
        dy_mature = proj_root / "8784000000000000002" / "107"
        (dy_mature / "resources" / "douyin_sign").mkdir(parents=True)
        (dy_mature / "dy_sign.py").write_text("def get_a_bogus(q, ua): return ''\n", encoding="utf-8")
        (dy_mature / "resources" / "douyin_sign" / "new_AB_SIGN.js").write_text("// ab\n", encoding="utf-8")

        # 应用 3：同属抖音生态的电商罗盘工程（自身尚无 dy_sign.py 与 .js）
        compass_app = proj_root / "8824000000000000003" / "1"
        compass_app.mkdir(parents=True)
        (compass_app / "p_compass_overview.py").write_text(
            '"""电商罗盘-流量概览"""\n'
            "from a8728973842398773248.opt_by_auth import generate_auth_lid\n\n"
            "def _generate_ms_token():\n"
            "    return 'tok'\n\n"
            "def start(start_date, end_date, account, shop_name, shop_id, flow_name):\n"
            "    return True\n",
            encoding="utf-8",
        )
        (compass_app / "start_execute.py").write_text(
            "import p_compass_overview\n"
            "from a8509353705923231744.message_module import dete_exec_msg_sub\n"
            "def start(account='', shop_name='', shop_id='', app_process=''):\n"
            "    r = dete_exec_msg_sub(curr_process='电商罗盘-流量概览')\n"
            "    if not r['zd_opt_result']:\n"
            "        p_compass_overview.start('2026-01-01', '2026-01-01', account, shop_name, shop_id, '电商罗盘-流量概览')\n",
            encoding="utf-8",
        )
        rep_cp = ixe.probe_xinge_environment(str(compass_app), project_root=str(proj_root))
        # 兄弟流内联线索识别
        self.assertIn("_generate_ms_token()", rep_cp["business_flows"][0]["inline_sign_clues"])
        # 跨应用同平台（抖音/罗盘）精准匹配到 dy_mature，且排除了无关的得物应用 dw_app！
        self.assertEqual(len(rep_cp["cross_app_sign_assets"]), 1)
        ca = rep_cp["cross_app_sign_assets"][0]
        self.assertEqual(ca["project_id"], "8784000000000000002")
        self.assertIn("dy_sign.py", ca["sign_py_files"])
        self.assertIn("resources/douyin_sign/new_AB_SIGN.js", ca["js_assets"])
        md_cp = ixe._render_markdown(rep_cp)
        self.assertIn("本机其他信鸽应用可参考的同平台加签兜底资产", md_cp)
        self.assertNotIn("DE_WU_SIGIN.js", md_cp)

    def test_from_pack_import_missing_submodule_and_completeness_preference(self):
        proj_root = self.root / "project"
        # 高版本 v30 残缺包（缺大部分核心模块）
        partial = proj_root / "8800000000000000011" / "30"
        (partial / "a8499646584401379328").mkdir(parents=True)
        (partial / "a8499646584401379328" / "other.py").write_text("pass\n", encoding="utf-8")
        (partial / "a8509353705923231744").mkdir(parents=True)
        (partial / "a8509353705923231744" / "param_module.py").write_text("pass\n", encoding="utf-8")
        (partial / "_tools.json").write_text(
            json.dumps([
                {"id": "8499646584401379328", "currentVersion": "30"},
                {"id": "8509353705923231744", "currentVersion": "30"},
            ]),
            encoding="utf-8",
        )

        # 低版本 v20 完整包（放在带备注项目目录下，核心模块齐全）
        complete = proj_root / "8825000000000000099_正式旗舰版" / "20"
        (complete / "a8499646584401379328").mkdir(parents=True)
        (complete / "a8499646584401379328" / "change_chrome.py").write_text("def open_chrome(): pass\n", encoding="utf-8")
        for mod in ("param_module.py", "message_module.py", "create_folder.py", "excel_module.py", "data_module.py", "tool/Tools.py"):
            p = complete / "a8509353705923231744" / mod
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("pass\n", encoding="utf-8")
        (complete / "_tools.json").write_text(
            json.dumps([
                {"id": "8499646584401379328", "currentVersion": "20"},
                {"id": "8509353705923231744", "currentVersion": "20"},
            ]),
            encoding="utf-8",
        )

        # 空白应用初始化：无显式业务代码导入，但应按基线完整度击败高版本残缺包选中 v20
        blank = self.root / "blank_init"
        blank.mkdir()
        res = ixe.ensure_xinge_scaffold_and_packs(str(blank), ensure_packs=True, root_arg=str(proj_root))
        self.assertEqual(res["unresolved_packs"], [])
        self.assertEqual({p["id"]: p["version"] for p in res["installed_packs"]}, {
            "8499646584401379328": "20",
            "8509353705923231744": "20",
        })
        self.assertTrue((blank / "a8499646584401379328" / "change_chrome.py").is_file())
        self.assertEqual(list(blank.glob("*.bak")), [])

        # `from a8499646584401379328 import change_chrome` 缺少 change_chrome.py 时须规范拦截
        (blank / "a8499646584401379328" / "change_chrome.py").unlink()
        (blank / "a8499646584401379328" / "other.py").write_text("pass\n", encoding="utf-8")
        (blank / "flow_demo.py").write_text(
            "from a8499646584401379328 import change_chrome\n"
            "def start(start_date, end_date, account, shop_name, flow_name): return True\n",
            encoding="utf-8",
        )
        rep = ixe.probe_xinge_environment(str(blank), project_root=str(proj_root))
        self.assertEqual(rep["missing_pack_modules"], ["a8499646584401379328.change_chrome"])
        self.assertIn("a8499646584401379328", rep["missing_core_packs"])
        res2 = ixe.ensure_xinge_scaffold_and_packs(str(blank), ensure_packs=True, root_arg=str(proj_root))
        self.assertIn("8499646584401379328", res2["unresolved_packs"])
        self.assertIn("a8499646584401379328.change_chrome", res2["unresolved_reasons"]["8499646584401379328"])

    def test_brief_mode_shows_local_tools_ext_packs_and_distinct_dispatch_shapes(self):
        app = self.root / "brief_app"
        app.mkdir()
        (app / "my_helper.py").write_text(
            '"""本地工具与加签类"""\n'
            "class SignClient:\n"
            "    def make_sign(self, data): return data\n"
            "def helper_alpha(x): return x\n"
            "def helper_beta(x): return x\n",
            encoding="utf-8",
        )
        # 基础包与非基础扩展登录包
        base_pack = app / "a8509353705923231744"
        base_pack.mkdir()
        (base_pack / "base_util.py").write_text("def base_hidden_fn(a): return a\n", encoding="utf-8")
        ext_pack = app / "a8509782927837839360"
        ext_pack.mkdir()
        (ext_pack / "login_mod.py").write_text(
            "def single_login(account, password, shop_name): return True\n",
            encoding="utf-8",
        )
        (app / "_tools.json").write_text(
            json.dumps([
                {"id": "8509353705923231744", "name": "纵道基础流程指令集", "currentVersion": "230"},
                {"id": "8509782927837839360", "name": "纵道登录扩展指令集", "currentVersion": "15"},
            ], ensure_ascii=False),
            encoding="utf-8",
        )
        for fn in ("f5.py", "f6.py", "f9.py"):
            (app / fn).write_text("def start(*a): return True\n", encoding="utf-8")
        (app / "start_execute.py").write_text(
            "import f5, f6, f9\n"
            "from a8509353705923231744.message_module import dete_exec_msg_sub\n"
            "def start(account='', shop_name='', shop_id='', app_process='', cfg_data=None):\n"
            "    r = dete_exec_msg_sub(curr_process='流A')\n"
            "    if r['zd_opt_result'] == False:\n"
            "        f5.start('d1', 'd2', account, shop_name, '流A')\n"
            "        f6.start('d1', 'd2', account, shop_name, shop_id, '流B')\n"
            "        f9.start('d1', 'd2', account, shop_name, shop_id, '流C', '全部', '直播', cfg_data)\n",
            encoding="utf-8",
        )
        report = ixe.probe_xinge_environment(str(app))
        brief_md = ixe._render_markdown(report, brief=True)
        # 本地工具函数与加签类在 --brief 下均保留
        self.assertIn("SignClient.make_sign(data)", brief_md)
        self.assertIn("helper_alpha(x)", brief_md)
        self.assertIn("helper_beta(x)", brief_md)
        # 基础包仍单行概览；非基础扩展登录包保留紧凑签名预览
        self.assertNotIn("base_hidden_fn", brief_md)
        self.assertIn("a8509782927837839360.login_mod.single_login(account, password, shop_name)", brief_md)
        # 调度签名按不同参数形态去重保留 3 条代表
        self.assertIn("f5.start(", brief_md)
        self.assertIn("f6.start(", brief_md)
        self.assertIn("f9.start(", brief_md)

    def test_registered_container_toml_fallback_and_flow_pairs_imports(self):
        # 外层 19 位容器目录不得误判为注册版本目录
        container = self.root / "8826148399400681472"
        ver_dir = container / "1"
        ver_dir.mkdir(parents=True)
        self.assertFalse(ixe.probe_xinge_environment(str(container))["is_registered_xinge_app"])
        self.assertTrue(ixe.probe_xinge_environment(str(ver_dir))["is_registered_xinge_app"])

        # Python 3.8~3.10 简易 TOML 回退：多行数组含独立行 ["--autoConnect"] 不误判为 section
        toml_path = self.root / "fallback_config.toml"
        toml_path.write_text(
            '[mcp_servers.chrome-devtools]\n'
            'command = "cmd"\n'
            'args = [\n'
            '  "/c",\n'
            '  "npx",\n'
            '  "-y",\n'
            '  "chrome-devtools-mcp@latest",\n'
            '  ["--autoConnect"]\n'
            ']\n'
            'default_tools_approval_mode = "approve"\n'
            '[other_section]\n'
            'enabled = false\n',
            encoding="utf-8",
        )
        with mock.patch.dict(sys.modules, {"tomllib": None}):
            parsed = ixe._probe_codex_toml(toml_path)
        self.assertTrue(parsed["configured"])
        self.assertFalse(parsed["missing_auto_connect"])
        self.assertFalse(parsed["npx_missing_yes"])
        self.assertTrue(parsed["approval_mode_approved"])

        # _extract_start_execute_flow_pairs：不误杀 import res_flow as res，也不把局部变量 cfg.get() 误认成模块
        se = self.root / "se_pairs.py"
        se.write_text(
            "import res_flow as res\n"
            "import p_real\n"
            "def start():\n"
            "    r1 = dete_exec_msg_sub(curr_process='流一')\n"
            "    cfg.get('k')\n"
            "    res.start()\n"
            "    r2 = dete_exec_msg_sub(curr_process='流二')\n"
            "    item.strip()\n"
            "    p_real.start()\n",
            encoding="utf-8",
        )
        self.assertEqual(ixe._extract_start_execute_flow_pairs(se), [("流一", "res_flow"), ("流二", "p_real")])


class TestLocateAndExtractYingdao(unittest.TestCase):
    """影刀定点解包与跨应用秒查离线合成测试。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for ctx in (
            mock.patch.dict(
                os.environ,
                {
                    "LOCALAPPDATA": str(self.root),
                    "APPDATA": str(self.root),
                    "USERPROFILE": str(self.root),
                    "HOME": str(self.root),
                },
            ),
            mock.patch.object(Path, "home", return_value=self.root),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def _build_synthetic_yingdao_app(self, app_dir: Path):
        robot_dir = app_dir / "xbot_robot"
        robot_dir.mkdir(parents=True)
        pkg = {
            "name": "示例抖店取数应用",
            "flows": [
                {"name": "主流程", "filename": "main", "groupName": ""},
                {"name": "主控调度", "filename": "process8", "groupName": ""},
                {"name": "交易-商品明细（分天）", "filename": "process1", "groupName": "交易"},
                {"name": "辅助-下载落盘", "filename": "process2", "groupName": "辅助"},
            ],
        }
        (robot_dir / "package.json").write_text(json.dumps(pkg, ensure_ascii=False), encoding="utf-8")

        (robot_dir / "main.py").write_text(
            "import xbot_visual\n"
            "def main(args):\n"
            "    xbot_visual.process.run(process='process8', package=__name__, inputs={}, outputs=[])\n",
            encoding="utf-8",
        )

        (robot_dir / "process8.py").write_text(
            "import xbot_visual\n"
            "def main(args):\n"
            "    flow_key = '交易-商品明细-日'\n"
            "    xbot_visual.process.run(process='process1', package=__name__, inputs={'流程KEY': flow_key}, outputs=[])\n",
            encoding="utf-8",
        )

        cols_json = json.dumps([{"field": "order_id", "title": "订单号"}, {"field": "amount", "title": "金额"}], ensure_ascii=False)
        (robot_dir / "process1.py").write_text(
            "import xbot_visual\n"
            "def main(args):\n"
            "    for idx in xbot_visual.workflow.range_iterator(start='0', stop='3', step='1'):\n"
            "        if xbot_visual.workflow.test(operand1='操作成功', operator='in', operand2='成功'):\n"
            "            resp = xbot_visual.web_service.rest_request(\n"
            "                url='https://example.com/api/export',\n"
            "                method='POST',\n"
            f"                body={cols_json!r},\n"
            "                send_by_web=True,\n"
            "            )\n"
            "            res = xbot_visual.process.run(process='process2', package=__name__, inputs={'url': resp}, outputs=['saved'])\n",
            encoding="utf-8",
        )

        (robot_dir / "process2.py").write_text(
            "import xbot_visual\n"
            "def main(args):\n"
            "    try:\n"
            "        saved = 'ok'\n"
            "    finally:\n"
            "        args['saved'] = saved\n",
            encoding="utf-8",
        )
        return robot_dir

    def test_single_app_scope_and_ambiguous_names(self):
        target = self.root / "apps" / "app_a"
        robot = self._build_synthetic_yingdao_app(target)
        self._build_synthetic_yingdao_app(target.parent / "app_b")
        for root in (target, robot):
            with mock.patch.object(lay.os, "scandir", side_effect=AssertionError("单应用禁止枚举兄弟")):
                data = lay._find_yingdao_apps_and_flows("示例", root_arg=str(root))
            self.assertEqual((data["scanned_apps"], data["matched_count"]), (1, 1))
        pkg = robot / "package.json"
        meta = json.loads(pkg.read_bytes())
        meta["flows"].append({"name": "主控调度", "filename": "process10", "groupName": "其他"})
        pkg.write_text(json.dumps(meta, ensure_ascii=False), encoding="gbk")
        _, _, selection, choices = lay._locate_flow_by_name(target, "主控调度")
        self.assertIsNone(selection)
        self.assertEqual([x["filename"] for x in choices], ["process8", "process10"])
        self.assertEqual(lay._locate_flow_by_name(target, "process10.py")[2]["groupName"], "其他")

    def test_external_package_recognition_nested_reporting_and_main_key(self):
        app = self.root / "app"
        robot = self._build_synthetic_yingdao_app(app)
        (robot / "main.py").write_text(
            "def main(args):\n    xbot_visual.process.run(process='process8', package=__name__, "
            "inputs={'流程KEY': '上游报表'})\n", encoding="gbk"
        )
        self.assertIn("上游报表", str(lay._find_upstream_flow_keys(robot, "process8", {})))
        (robot / "process2.py").write_text(
            "def main(args):\n"
            "    with handle():\n"
            "        xbot_visual.process.run(process='process2', package='web_action')\n"
            "    try:\n        pass\n    except Exception:\n        pass\n"
            "    else:\n"
            "        xbot_visual.process.run(process='process2', package='custom_tool')\n"
            "        if not xbot_visual.workflow.test(operand1='abcd', operator='in', operand2='b'):\n"
            "            xbot_visual.web_service.rest_request(url='https://example.com/nested', method='GET:/?')\n",
            encoding="utf-8",
        )
        report = lay._parse_yingdao_flow(
            robot / "process8.py", robot, app, {}, lay.ExtensionMetadataResolver(app),
            lay.CustomModuleResolver(robot), set(), {}, [0], dump_dir=self.root / "dump",
        )
        detail = report["subflow_calls"][0]["subflow_detail"]["subflow_calls"][0]["subflow_detail"]
        self.assertEqual([e["activity_code"] for e in detail["extension_calls"]], ["web_action", "custom_tool"])
        self.assertEqual(detail["subflow_calls"], [])
        self.assertTrue(any("workflow.test" in t for t in detail["semantic_traps"]))
        self.assertEqual(len(list((self.root / "dump").glob("req_*.json"))), 2)
        self.assertEqual(len(list((self.root / "dump").glob("cols_*.json"))), 1)
        text = lay._render_markdown_report({
            "target_flow": report, "project_root": str(app), "robot_dir": str(robot),
            "selectors": {}, "upstream_flow_keys": [],
        })
        self.assertIn("https://example.com/nested", text)
        xml = robot / "selectorsV2.xml"
        xml.write_text('<root><group name="a"><group name="b"><selector name="订单"/></group></group></root>', encoding="utf-8")
        self.assertEqual(lay._extract_selectors_from_xml(xml, {"订单"})["订单"]["group"], "b")

    def test_locate_upstream_keys_subflow_counts_and_dump_payloads(self):
        app_dir = self.root / "apps" / "00000000-0000-0000-0000-000000000001"
        robot_dir = self._build_synthetic_yingdao_app(app_dir)
        dump_dir = self.root / "dumped_payloads"

        project_root, resolved_robot, matched, _ = lay._locate_flow_by_name(app_dir, "交易-商品明细（分天）")
        self.assertIsNotNone(matched)
        self.assertEqual(matched["filename"], "process1")

        pkg_data = lay._read_json_file(resolved_robot / "package.json")
        pkg_flows_by_filename = {str(f["filename"]): f for f in pkg_data["flows"]}
        ext_resolver = lay.ExtensionMetadataResolver(project_root)
        mod_resolver = lay.CustomModuleResolver(resolved_robot)

        flow_report = lay._parse_yingdao_flow(
            file_path=resolved_robot / "process1.py",
            robot_dir=resolved_robot,
            project_root=project_root,
            pkg_flows_by_filename=pkg_flows_by_filename,
            ext_resolver=ext_resolver,
            mod_resolver=mod_resolver,
            call_stack=set(),
            subflow_cache={},
            req_counter=[0],
            dump_dir=dump_dir,
        )
        lay._annotate_subflow_counts_and_hints(flow_report, ext_resolver.ext_dir_exists)
        flow_name_map = {k: str(v.get("name") or k) for k, v in pkg_flows_by_filename.items()}
        upstream_keys = lay._find_upstream_flow_keys(resolved_robot, "process1", flow_name_map)

        # 验证上游流程 KEY 反查
        self.assertTrue(
            any("交易-商品明细-日" in str(item) for item in upstream_keys),
            f"未反查到上游流程 KEY：{upstream_keys}",
        )
        # 验证单次调用子流程频次统计与拍平提示
        sub_calls = flow_report.get("subflow_calls", [])
        p2_calls = [sc for sc in sub_calls if sc.get("process") == "process2"]
        self.assertEqual(len(p2_calls), 1, f"未提取到 process2 调用：{sub_calls}")
        self.assertEqual(p2_calls[0].get("total_call_count"), 1)
        self.assertTrue(
            any("process2" in h for h in flow_report.get("migration_hints", [])),
            f"未生成单次子流程拍平提示：{flow_report.get('migration_hints')}",
        )
        # 验证 --dump-payloads 导出 JSON 文件
        dumped_files = list(dump_dir.glob("*.json"))
        self.assertGreaterEqual(len(dumped_files), 1)
        dumped_text = dumped_files[0].read_text(encoding="utf-8")
        self.assertIn("order_id", dumped_text)

        # 验证 --find 跨应用秒查
        found = lay._find_yingdao_apps_and_flows("商品明细", root_arg=str(self.root / "apps"))
        self.assertGreaterEqual(len(found["results"]), 1)
        self.assertEqual(found["results"][0]["app_name"], "示例抖店取数应用")

    def test_extension_lambda_and_implicit_resource_path(self):
        ext = self.root / "ext"
        (ext / "resources").mkdir(parents=True)
        (ext / "resources" / "helper.js").write_bytes(b"// local")
        (ext / "impl.py").write_text("def get(): pass\n", encoding="utf-8")
        entry = ext / "process1.py"
        entry.write_text("xbot_visual.process.invoke_module(module=lambda: 'impl', function=lambda: 'get')\n", encoding="utf-8")
        catalog = lay.ExtensionMetadataResolver._inspect_ext_source(entry, ext)
        self.assertEqual(catalog["invoked_modules"][0]["function"], "get")
        self.assertEqual(catalog["resource_files"][0]["file_name"], "helper.js")

    def test_extension_signing_assets_auto_discovered(self):
        app_dir = self.root / "apps" / "00000000-0000-0000-0000-000000000002"
        robot_dir = app_dir / "xbot_robot"
        ext_dir = app_dir / "xbot_extensions" / "activity_4d679685"
        res_dir = ext_dir / "resources"
        robot_dir.mkdir(parents=True)
        res_dir.mkdir(parents=True)

        (robot_dir / "package.json").write_text(
            json.dumps({"name": "示例罗盘应用", "flows": [{"name": "合作视频明细", "filename": "process1"}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        (robot_dir / "process1.py").write_text(
            "import xbot_visual\n"
            "def main(args):\n"
            "    ab = xbot_visual.process.run(\n"
            "        process='xbot_extensions.activity_4d679685.process12',\n"
            "        package=__name__,\n"
            "        inputs={'加签参数': 'a=1'},\n"
            "        outputs=['zd_a_bogus'],\n"
            "        _block=('合作视频明细', 1, '01抖店-获取A-Bogus-去除版权符'),\n"
            "    )\n",
            encoding="utf-8",
        )
        (ext_dir / "package.json").write_text(
            json.dumps({"name": "纵道抖音流程指令集", "flows": [{"name": "01抖店-获取A-Bogus-去除版权符", "filename": "process12"}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        (ext_dir / "Tools.py").write_text(
            "def get_generate_ab_sign(path, agent, param, body):\n    return 'signed'\n",
            encoding="utf-8",
        )
        (res_dir / "new_AB_SIGN.js").write_text("function abSign(d) { return 'ok'; }\n", encoding="utf-8")
        (ext_dir / "process12.py").write_text(
            "import xbot_visual\n"
            "def main(args):\n"
            "    p = xbot_visual.resourcesfile.get_resourcesfile_path(file_name='new_AB_SIGN.js')\n"
            "    args['zd_a_bogus'] = xbot_visual.process.invoke_module(\n"
            "        module='Tools', package=__name__, function='get_generate_ab_sign', params={'path': p}\n"
            "    )\n",
            encoding="utf-8",
        )

        ext_resolver = lay.ExtensionMetadataResolver(app_dir)
        mod_resolver = lay.CustomModuleResolver(robot_dir)
        flow_report = lay._parse_yingdao_flow(
            file_path=robot_dir / "process1.py",
            robot_dir=robot_dir,
            project_root=app_dir,
            pkg_flows_by_filename={"process1": {"name": "合作视频明细", "filename": "process1"}},
            ext_resolver=ext_resolver,
            mod_resolver=mod_resolver,
            call_stack=set(),
            subflow_cache={},
            req_counter=[0],
            dump_dir=None,
        )
        lay._annotate_subflow_counts_and_hints(flow_report, ext_resolver.ext_dir_exists)

        ecs = flow_report.get("extension_calls", [])
        self.assertEqual(len(ecs), 1)
        la = ecs[0].get("local_assets", {})
        self.assertEqual(la["invoked_modules"][0]["module"], "Tools")
        self.assertEqual(la["invoked_modules"][0]["function"], "get_generate_ab_sign")
        self.assertTrue(la["invoked_modules"][0]["file_path"].endswith("Tools.py"))
        self.assertEqual(la["resource_files"][0]["file_name"], "new_AB_SIGN.js")
        self.assertTrue(la["resource_files"][0]["file_path"].endswith("new_AB_SIGN.js"))
        self.assertTrue(
            any(
                "无损迁出" in h
                and "new_AB_SIGN.js" in h
                and "严禁重复搬运" in h
                and "原样复制" in h
                and "dy_sign.py" in h
                and "_tempfile" in h
                for h in flow_report.get("migration_hints", [])
            ),
            f"期望迁移指引包含先复用/禁读改原样复制/统一命名规范：{flow_report.get('migration_hints')}",
        )
        md_report = lay._render_markdown_report(
            {
                "upstream_flow_keys": [],
                "target_flow": flow_report,
                "selectors": {},
            }
        )
        self.assertIn("严禁读取或改写 `.js` 内容", md_report)

    def test_flat_export_find_app_resources_js_and_expanded_hints(self):
        flat_root = self.root / "flat_export"
        app_dir = flat_root / "Z-JD01-京东商智示例"
        res_dir = app_dir / "resources"
        res_dir.mkdir(parents=True)
        (res_dir / "DE_WU_SIGIN.js").write_text("function sign() { return 'ok'; }\n", encoding="utf-8")
        (app_dir / "package.json").write_text(
            json.dumps(
                {"name": "Z-JD01-京东商智示例", "flows": [{"name": "行业排行看板", "filename": "process1"}]},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (app_dir / "process1.py").write_text(
            "import xbot_visual\n"
            "def main(args):\n"
            "    u = xbot_visual.process.run(\n"
            "        process='xbot_extensions.activity_1fb702bb.process2',\n"
            "        package=__name__, inputs={}, outputs=['jd_dict'],\n"
            "        _block=('行业排行看板', 1, '01获取京东商智uuid'),\n"
            "    )\n"
            "    arr = xbot_visual.process.run(\n"
            "        process='xbot_extensions.activity_7d3d5b02.process19',\n"
            "        package=__name__, inputs={}, outputs=['zd_arr_data'],\n"
            "        _block=('行业排行看板', 2, '06LIST转数组'),\n"
            "    )\n"
            "    xbot_visual.process.run(\n"
            "        process='xbot_extensions.activity_7d3d5b02.process36',\n"
            "        package=__name__, inputs={}, outputs=[],\n"
            "        _block=('行业排行看板', 3, '05表格列拆分'),\n"
            "    )\n",
            encoding="utf-8",
        )

        # 1) 平铺导出目录 --find 秒查生效
        found = lay._find_yingdao_apps_and_flows("行业排行", root_arg=str(flat_root))
        self.assertEqual(found["scanned_apps"], 1)
        self.assertEqual(found["results"][0]["app_name"], "Z-JD01-京东商智示例")
        self.assertEqual(found["results"][0]["matched_flows"][0]["filename"], "process1.py")

        # 2) 主应用 resources/*.js 自动发现 + 扩展反解精准提示
        app_res = lay._collect_app_resource_files(app_dir, app_dir)
        self.assertEqual(len(app_res), 1)
        self.assertEqual(app_res[0]["file_name"], "DE_WU_SIGIN.js")

        ext_resolver = lay.ExtensionMetadataResolver(app_dir)
        mod_resolver = lay.CustomModuleResolver(app_dir)
        flow_report = lay._parse_yingdao_flow(
            file_path=app_dir / "process1.py",
            robot_dir=app_dir,
            project_root=app_dir,
            pkg_flows_by_filename={"process1": {"name": "行业排行看板", "filename": "process1"}},
            ext_resolver=ext_resolver,
            mod_resolver=mod_resolver,
            call_stack=set(),
            subflow_cache={},
            req_counter=[0],
            dump_dir=None,
        )
        flow_report["app_resource_files"] = app_res
        lay._annotate_subflow_counts_and_hints(flow_report, ext_resolver.ext_dir_exists, app_res)

        hints_by_target = {ec["target"]: ec["xinge_migration_hint"] for ec in flow_report["extension_calls"]}
        self.assertIn("get_uuid_sign", hints_by_target["process2"])
        self.assertIn("LIST_dic_list", hints_by_target["process19"])
        self.assertIn("split_excel_col", hints_by_target["process36"])
        self.assertTrue(any("DE_WU_SIGIN.js" in h for h in flow_report["migration_hints"]))

        md = lay._render_markdown_report(
            {
                "upstream_flow_keys": [],
                "app_resource_files": app_res,
                "target_flow": flow_report,
                "selectors": {},
            }
        )
        self.assertIn("主应用 `resources/*.js` 资源资产", md)
        self.assertIn("DE_WU_SIGIN.js", md)

        # 3) 二级分类归档目录（如 `<归档根>/应用/<应用名>/package.json` + `<归档根>/指令集/...`）--find 秒查与坏语法辅助流容错
        archive_root = self.root / "archive_all"
        cat_app = archive_root / "应用" / "电商罗盘归档示例"
        cat_pkg = archive_root / "指令集" / "干扰指令集"
        cat_app.mkdir(parents=True)
        cat_pkg.mkdir(parents=True)
        (cat_pkg / "package.json").write_text(
            json.dumps({"name": "干扰罗盘指令集", "flows": [{"name": "罗盘指令", "filename": "process1"}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        (cat_app / "package.json").write_text(
            json.dumps(
                {"name": "电商罗盘归档示例", "flows": [{"name": "短视频明细", "filename": "process1"}, {"name": "损坏子流程", "filename": "process2"}]},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (cat_app / "process1.py").write_text(
            "import xbot_visual\n"
            "def main(args):\n"
            "    xbot_visual.process.run(process='process2', package=__name__, inputs={}, outputs=[])\n",
            encoding="utf-8",
        )
        (cat_app / "process2.py").write_text("def main(args):\n    try:\n        pass\n        finally:\n            pass\n", encoding="utf-8")

        found_cat = lay._find_yingdao_apps_and_flows("短视频", root_arg=str(archive_root))
        self.assertEqual(found_cat["scanned_apps"], 1)
        self.assertEqual(found_cat["results"][0]["app_name"], "电商罗盘归档示例")

        # 解析含损坏子流程 process2 的 process1 时不应整体崩溃
        cat_flow = lay._parse_yingdao_flow(
            file_path=cat_app / "process1.py",
            robot_dir=cat_app,
            project_root=cat_app,
            pkg_flows_by_filename={"process1": {"name": "短视频明细", "filename": "process1"}, "process2": {"name": "损坏子流程", "filename": "process2"}},
            ext_resolver=lay.ExtensionMetadataResolver(cat_app),
            mod_resolver=lay.CustomModuleResolver(cat_app),
            call_stack=set(),
            subflow_cache={},
            req_counter=[0],
            dump_dir=None,
        )
        self.assertIn("SyntaxError", cat_flow["subflow_calls"][0].get("parse_error", ""))


if __name__ == "__main__":
    unittest.main()
