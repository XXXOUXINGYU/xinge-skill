# -*- coding: utf-8 -*-
"""`inspect_xinge_env.py` 与 `locate_and_extract_yingdao.py` 离线合成目录测试。"""

import json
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


class TestInspectXingeEnv(unittest.TestCase):
    """信鸽环境探针离线合成目录测试。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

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
        self.assertIn("严禁以确认骨架、确认流程中文 KEY、页面无导出按钮拼表口径或缺少指令集为由中途暂停让用户回复确认", md)
        self.assertIn("严禁在业务代码内手写 `winreg` 或 `_openpyxl_add_excel_col`", md)
        self.assertNotIn("请触发条件确认单询问用户", md)

        # 模拟信鸽客户端已注册 19 位 ID 目录且已安装两套基础包目录
        reg_dir = self.root / "8826148399400681472" / "1"
        (reg_dir / "a8509353705923231744").mkdir(parents=True)
        (reg_dir / "a8499646584401379328").mkdir(parents=True)
        reg_report = ixe.probe_xinge_environment(str(reg_dir))
        self.assertTrue(reg_report["is_registered_xinge_app"])
        self.assertEqual(reg_report["missing_core_packs"], [])
        reg_md = ixe._render_markdown(reg_report)
        self.assertNotIn("[非信鸽注册目录提醒]", reg_md)
        self.assertNotIn("[缺失核心基础包提醒]", reg_md)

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


class TestLocateAndExtractYingdao(unittest.TestCase):
    """影刀定点解包与跨应用秒查离线合成测试。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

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
