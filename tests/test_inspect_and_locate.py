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


if __name__ == "__main__":
    unittest.main()
