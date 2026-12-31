# -*- coding: utf-8 -*-
"""模板 0 ERROR/WARN 校验与 Skill 文档防漂移健康断言。"""

import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
SCRIPTS_DIR = SKILLS_DIR / "xinge-rpa" / "scripts"
TEMPLATES_DIR = SKILLS_DIR / "xinge-rpa" / "templates"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import validate_xinge_flow as vf  # noqa: E402

_RE_REAL_BASE65 = re.compile(r"BASE65:[A-Za-z0-9+/=_-]{24,}")
_RE_LEGACY_V2 = re.compile(r"(?:·\s*v2\.0|（v2\.0）|\bv2\.0\b)")


def _parse_frontmatter(md_text: str):
    lines = md_text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fm = {}
    for ln in lines[1:]:
        if ln.strip() == "---":
            break
        if ":" in ln and not ln.startswith(" "):
            k, v = ln.split(":", 1)
            fm[k.strip()] = v.strip()
    return fm


class TestTemplatesAndDocsHealth(unittest.TestCase):
    """模板合规性与文档健康断言。"""

    def test_flow_templates_zero_error_zero_warn(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cases = [
                ("flow_http_export.py.tpl", "p_http_demo.py"),
                ("flow_json_to_excel.py.tpl", "p_json_excel_demo.py"),
                ("flow_ui_automation.py.tpl", "p_ui_demo.py"),
            ]
            for tpl_name, dst_name in cases:
                dst = tmp_dir / dst_name
                dst.write_text((TEMPLATES_DIR / tpl_name).read_text(encoding="utf-8"), encoding="utf-8")
                diags = vf.validate_single_flow_file(dst)
                self.assertEqual(diags, [], f"{tpl_name} 期望 0 ERROR, 0 WARN，实际：{diags}")

    def test_app_scaffold_templates_project_zero_error(self):
        scaffold_dir = TEMPLATES_DIR / "app_scaffold"
        self.assertFalse(
            (scaffold_dir / "_tools.json.tpl").exists(),
            "app_scaffold 不得包含 _tools.json.tpl（防止制造假安装覆盖客户端 _tools.json）",
        )
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp)
            for tpl_file in scaffold_dir.glob("*.tpl"):
                dst_name = tpl_file.name[:-4]  # strip .tpl
                (app_dir / dst_name).write_text(tpl_file.read_text(encoding="utf-8"), encoding="utf-8")
            diags = vf.validate_xinge_project(app_dir)
            errors = [d for d in diags if d.level == "ERROR"]
            self.assertEqual(errors, [], f"app_scaffold 组装工程期望 0 ERROR，实际：{errors}")

            # 进一步模拟在空白骨架 start_execute.py 中按 xinge-conventions.md §6 标准挂载首个模板流程，验证 0 ERROR（无未导入 zbot NameError）
            (app_dir / "flow_first.py").write_text(
                (TEMPLATES_DIR / "flow_http_export.py.tpl").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            se_txt = (app_dir / "start_execute.py").read_text(encoding="utf-8")
            mount_block = (
                "            result = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='示例报表')\n"
                "            zd_opt_key = result['zd_opt_key']\n"
                "            if result['zd_opt_result'] == False:\n"
                "                GLV_LOG.p().info(f'{account}-开始执行-{zd_opt_key}')\n"
                "                flow_ok = flow_first.start(start_date, end_date, account, shop_name, zd_opt_key)\n"
                "                if flow_ok == True:\n"
                "                    save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')\n"
                "                else:\n"
                "                    _zd_result = False\n"
                "            else:\n"
                "                GLV_LOG.p().info(f'{account}-未配置或已执行-{zd_opt_key}，当前跳过')\n"
            )
            se_mounted = "import flow_first\n" + se_txt.replace("            err_status = False", mount_block + "            err_status = False")
            (app_dir / "start_execute.py").write_text(se_mounted, encoding="utf-8")
            mounted_diags = vf.validate_xinge_project(app_dir)
            mounted_errors = [d for d in mounted_diags if d.level == "ERROR"]
            self.assertEqual(mounted_errors, [], f"骨架挂载首流后期望 0 ERROR，实际：{mounted_errors}")

    def test_scaffold_retry_reinitializes_result(self):
        import ast
        from unittest.mock import MagicMock

        code = (TEMPLATES_DIR / "app_scaffold" / "start_execute.py.tpl").read_text(encoding="utf-8")
        code = code.replace("            err_status = False", (
            "            if idx == 0:\n"
            "                _zd_result = False\n"
            "                raise ValueError('first iteration')\n"
            "            err_status = False"
        ))
        fn = next(n for n in ast.parse(code).body if isinstance(n, ast.FunctionDef))
        ns = {"GLV_Z": {"_glv_E_开始日期": "d", "_glv_E_结束日期": "d"}, "GLV_LOG": MagicMock()}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "<scaffold>", "exec"), ns)
        self.assertIs(ns["start"](), True)
        ns["GLV_Z"]["_glv_retry"] = 1
        with self.assertRaisesRegex(ValueError, "first iteration"):
            ns["start"]()
        main = (TEMPLATES_DIR / "app_scaffold" / "main.py.tpl").read_text(encoding="utf-8")
        self.assertNotIn("single_login", main)
        self.assertIn("zd_login_result, login_page = False, None", main)

    def test_skill_frontmatter_integrity(self):
        expected_skills = ["xinge-check", "xinge-create", "xinge-migration", "xinge-rpa"]
        for name in expected_skills:
            md_path = SKILLS_DIR / name / "SKILL.md"
            self.assertTrue(md_path.is_file(), f"缺少 {md_path}")
            fm = _parse_frontmatter(md_path.read_text(encoding="utf-8"))
            self.assertEqual(fm.get("name"), name, f"{md_path} frontmatter name 不一致")
            if name == "xinge-rpa":
                self.assertEqual(fm.get("disable-slash-command"), "true")
                self.assertEqual(fm.get("user-invocable"), "false")

    def test_no_raw_open_read_file_lock_in_skills(self):
        for p in SKILLS_DIR.rglob("*"):
            if p.is_file() and p.suffix in (".md", ".tpl"):
                text = p.read_text(encoding="utf-8")
                self.assertNotIn(
                    "open(file_path, 'rb').read(",
                    text,
                    f"{p.relative_to(REPO_ROOT)} 残留裸 open(file_path, 'rb').read( 存在 Windows 文件锁隐患",
                )

    def test_migration_template_a_no_temp_contradiction(self):
        mig_md = (SKILLS_DIR / "xinge-migration" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("将自动生成 `*_migration_temp.py`", mig_md)

    def test_no_legacy_v2_markers_in_docs_and_script_headers(self):
        for p in SKILLS_DIR.rglob("*"):
            if not p.is_file():
                continue
            if p.suffix in (".md", ".tpl"):
                text = p.read_text(encoding="utf-8")
                self.assertIsNone(
                    _RE_LEGACY_V2.search(text),
                    f"{p.relative_to(REPO_ROOT)} 残留旧版 v2.0 标记",
                )
            elif p.suffix == ".py" and p.parent.name == "scripts":
                head = "\n".join(p.read_text(encoding="utf-8").splitlines()[:20])
                self.assertIsNone(
                    _RE_LEGACY_V2.search(head),
                    f"{p.relative_to(REPO_ROOT)} 顶部 docstring 残留旧版 v2.0 标记",
                )

    def test_document_character_budgets_and_layout(self):
        # UTF-8、通用换行归一化，按字符而非行数计费，含标题和各入口 frontmatter。
        budgets = {"xinge-create": 5000, "xinge-migration": 5000, "xinge-check": 5000, "xinge-rpa": 2500}
        files = {p: p.read_text(encoding="utf-8") for p in SKILLS_DIR.rglob("*.md")}
        total = sum(map(len, files.values()))
        self.assertLessEqual(total, 159006 * 55 // 100, f"文档合计 {total} 字符，优先去除重复规则")
        for name, budget in budgets.items():
            self.assertLessEqual(len(files[SKILLS_DIR / name / "SKILL.md"]), budget, name)
        readme = REPO_ROOT / "README.md"
        files[readme] = readme.read_text(encoding="utf-8")
        self.assertLessEqual(len(files[readme]), 8500)
        for p, source in files.items():
            with self.subTest(doc=p.name):
                self.assertNotIn("<SKILL_DIR>", source)
                self.assertNotIn("连续 8 行", source)
                self.assertNotIn("严禁 AI 自行解决加签", source)
                self.assertNotIn("统一宽表", source)
                self.assertNotIn("ringRateConfig", source)
                self.assertNotIn("getBosDataByKey", source)
                self.assertNotIn("这两处覆写", source)
                self.assertNotIn("\u00a4", source)
                width = 0
                for ln, line in enumerate(source.splitlines(), 1):
                    self.assertLessEqual(len(line), 450, f"{p}:{ln}")
                    if line.startswith("|"):
                        columns = line.replace("\\|", "").count("|")
                        self.assertTrue(width == 0 or width == columns, f"{p}:{ln} 表格列数不齐")
                        width = columns
                    else:
                        width = 0

    def test_links_example_code_and_cli_contracts(self):
        import ast
        import json
        import shlex
        import inspect_xinge_env as ixe
        import locate_and_extract_yingdao as lay
        parsers = {
            "inspect_xinge_env.py": ixe.build_arg_parser(),
            "validate_xinge_flow.py": vf.build_arg_parser(),
            "locate_and_extract_yingdao.py": lay.build_arg_parser(),
        }
        readme = REPO_ROOT / "README.md"
        referenced = set()
        for p in list(SKILLS_DIR.rglob("*.md")) + [readme]:
            text = p.read_text(encoding="utf-8")
            self.assertEqual(text.count("```") % 2, 0, p)
            for href in re.findall(r"\]\(([^)]+)\)", text):
                if href.startswith(("http://", "https://", "#")):
                    continue
                dest = (p.parent / href.split("#", 1)[0]).resolve()
                self.assertIn(REPO_ROOT, dest.parents)
                self.assertTrue(dest.is_file(), f"{p} 的链接失效 {href}")
                referenced.add(dest)
            for lang, block in re.findall(r"```(\w+)\n(.*?)\n```", text, flags=re.S):
                if lang == "python":
                    ast.parse(block, filename=str(p))
                elif lang == "json":
                    json.loads(block)
                elif lang == "powershell":
                    for line in block.splitlines():
                        if not line.startswith("python -B ") or "scripts/" not in line:
                            continue
                        parts = shlex.split(line)
                        script_name = Path(parts[2]).name
                        self.assertTrue((SCRIPTS_DIR / script_name).is_file(), script_name)
                        if script_name in parsers and "--help" not in parts:
                            cmd = parsers[script_name].parse_args(parts[3:])
                            if p.parent.name == "xinge-check":
                                self.assertFalse(getattr(cmd, "ensure_packs", False))
                                self.assertFalse(getattr(cmd, "init_scaffold", False))
                            if p.parent.name in ("xinge-create", "xinge-migration") and getattr(cmd, "mode", "") == "project":
                                self.assertTrue(cmd.strict_files, line)
        for p in list((SKILLS_DIR / "xinge-rpa" / "references").glob("*.md")) + list(TEMPLATES_DIR.glob("flow_*.tpl")):
            self.assertIn(p, referenced, f"没有可达的业务文档或模板 {p}")

    def test_route_and_handoff_contracts(self):
        core = SKILLS_DIR / "xinge-rpa"
        create = (SKILLS_DIR / "xinge-create" / "SKILL.md").read_text(encoding="utf-8")
        migrate = (SKILLS_DIR / "xinge-migration" / "SKILL.md").read_text(encoding="utf-8")
        check = (SKILLS_DIR / "xinge-check" / "SKILL.md").read_text(encoding="utf-8")
        for text in (create, migrate, check):
            self.assertIn("--mode file", text)
            self.assertIn("--strict-files", text)
            self.assertIn("--mode project", text)
            self.assertIn("<CORE_DIR>", text)
        for text in (create, migrate):
            for marker in ("--brief", "--init-scaffold", "--ensure-packs", "unresolved_packs", "0 ERROR, 0 WARN",
                           "flow_http_export.py.tpl", "flow_json_to_excel.py.tpl", "flow_ui_automation.py.tpl",
                           "产物：\n1. 文件名：", "调试：\n1.", "待完成：\n1."):
                self.assertIn(marker, text)
            self.assertNotIn("app_scaffold/*.tpl", text)
        for marker in ("summarize_capture.py", "get_network_request", "if override is not None:",
                       "get_file_name(", "get_flow_cfg(", "generate_date_data_dwm(", "0 次"):
            self.assertIn(marker, create)
        for marker in ("upstream_flow_keys", "--dump-payloads", "processN.py", "字节", "workflow.test"):
            self.assertIn(marker, migrate)
        for marker in ("只读", "client_review_gate", "review_warning_codes",
                       "检查结论：\n1.", "问题清单：", "待完成：\n1."):
            self.assertIn(marker, check)
        convention = (core / "references" / "xinge-conventions.md").read_text(encoding="utf-8")
        for marker in ("分天", "区间", "昨日累计快照", "日周月", "日期类型", "uni_ident", "zd_row_count < 2",
                       "GLV_Z.pop('_glv_robotId', None)", "data_storage", "save_msg", "GLV_Z['_glv_数据存储'] = {'way': 0}", "19 行",
                       "产物：\n1. 文件名：", "待完成：\n1."):
            self.assertIn(marker, convention, f"共享文档缺少 {marker}")

    def test_templates_use_dynamic_yesterday_and_download_log(self):
        import ast

        for tpl_name in ("flow_http_export.py.tpl", "flow_json_to_excel.py.tpl", "flow_ui_automation.py.tpl"):
            text = (TEMPLATES_DIR / tpl_name).read_text(encoding="utf-8")
            self.assertIn("datetime.timedelta(days=1)", text, f"{tpl_name} 测试桩应动态计算昨天")
            self.assertNotIn("start('2026-03-01'", text, f"{tpl_name} 不应写死过旧测试日期")
            self.assertIn("有效数据 {max(0, zd_row_count - 1)} 条", text, f"{tpl_name} 应区分总行数与有效数据条数")
            # 模式 A 连续 19 行中间不得夹杂模式 B 注释，且去掉每行首 '#' 后语法缩进合法
            idx_a = text.index("### 模式 A")
            idx_b = text.index("### 模式 B")
            mode_a_block = text[idx_a:idx_b]
            for marker in (
                "#if __name__ == '__main__':",
                "#    import datetime, global_data",
                "#    global_data.config(['main.py'])",
                "#    GLV_Z.update(",
                "#    save_msg = lambda",
                "#    try: winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, 'ket.Application')",
                "#        def add_excel_col(",
                "#    _d = (datetime.date.today()",
                "#    _ok = start(",
                "#    GLV_LOG.p().info(",
            ):
                self.assertIn(marker, mode_a_block, f"{tpl_name} 模式 A 连续块缺少 {marker}")
            code_lines = [ln[1:] for ln in mode_a_block.splitlines() if ln.startswith("#") and not ln.startswith("###")]
            self.assertEqual(len(code_lines), 19, f"{tpl_name} 模式 A 应保持连续 19 行（含无 WPS 自动降级补列），实际 {len(code_lines)} 行")
            parsed_stub = ast.parse("\n".join(code_lines))
            self.assertIn("'_glv_directory'", mode_a_block, f"{tpl_name} 模式 A 应内置 _glv_directory 兜底防 KeyError")

            # 提取并实测无 WPS 降级 add_excel_col 函数的真实 openpyxl 补列行为（剥离字面单引号 + '@' 文本格式 + 幂等）
            with self.subTest(template=tpl_name):
                import tempfile
                import time as _time
                import openpyxl as _openpyxl

                fn_node = next(n for n in ast.walk(parsed_stub) if isinstance(n, ast.FunctionDef) and n.name == "add_excel_col")
                ns = {"openpyxl": _openpyxl, "time": _time}
                exec(compile(ast.Module(body=[fn_node], type_ignores=[]), "<mode_a_stub>", "exec"), ns)
                fallback_fn = ns["add_excel_col"]
                with tempfile.TemporaryDirectory() as td:
                    xlsx_p = Path(td) / "sample.xlsx"
                    wb = _openpyxl.Workbook()
                    ws = wb.active
                    ws.append(["说明头将被删"])
                    ws.append(["日期粒度", "新增客户数", "环比"])
                    ws.append(["日", "80", "33.33%"])
                    wb.save(xlsx_p)
                    wb.close()
                    rc, hdr = fallback_fn(
                        str(xlsx_p),
                        {"RPA日期": "'2026-12-29", "店铺名": "示例旗舰店", "RPA账号": "demo"},
                        {},
                        del_excel_before=1,
                    )
                    self.assertEqual(rc, 2)
                    self.assertEqual(hdr, ["日期粒度", "新增客户数", "环比"])
                    wb2 = _openpyxl.load_workbook(xlsx_p)
                    ws2 = wb2.active
                    self.assertEqual(
                        [ws2.cell(1, c).value for c in range(1, ws2.max_column + 1)],
                        ["日期粒度", "新增客户数", "环比", "RPA日期", "店铺名", "RPA账号", "时间戳"],
                    )
                    self.assertEqual(ws2.cell(2, 4).value, "2026-12-29")
                    self.assertEqual(ws2.cell(2, 4).number_format, "@")
                    wb2.close()
                    # 二次调用遇已有 '时间戳' 列自动幂等跳过不重复加列
                    rc2, _ = fallback_fn(str(xlsx_p), {"RPA日期": "'2026-12-29"}, {})
                    self.assertEqual(rc2, 2)
                    wb3 = _openpyxl.load_workbook(xlsx_p)
                    self.assertEqual(wb3.active.max_column, 7)
                    wb3.close()
                    for before, after in ((8, 0), (0, 8), (3, 3)):
                        short = _openpyxl.Workbook()
                        for val in ("表头", "A", "B"):
                            short.active.append([val])
                        short.save(xlsx_p)
                        short.close()
                        rows, header = fallback_fn(str(xlsx_p), {}, {}, del_excel_before=before, del_excel_after=after)
                        self.assertEqual(header, "表头")
                        self.assertEqual(rows, 3)
                        check = _openpyxl.load_workbook(xlsx_p)
                        self.assertEqual([r[0].value for r in check.active.rows], ["表头", "A", "B"])
                        check.close()
            mode_b_block = text[idx_b:]
            note = "\n".join(line for line in mode_b_block.splitlines() if line.startswith("###"))
            for guard in ("save_msg", "data_storage", "way=0", "GLV_Z.pop('_glv_robotId', None)"):
                self.assertIn(guard, note)
            self.assertIn("GLV_Z['_glv_数据存储'] = {'way': 0}", mode_b_block, f"{tpl_name} 模式 B 应默认防污染正式入库")
            self.assertIn("GLV_Z.pop('_glv_robotId', None)", mode_b_block, f"{tpl_name} 模式 B 应默认免查线上幂等防调试被跳过")
        http_tpl = (TEMPLATES_DIR / "flow_http_export.py.tpl").read_text(encoding="utf-8")
        self.assertIn("str(dl_res)[:300]", http_tpl)
        self.assertIn("status={file_resp.status_code}", http_tpl)

    def test_debug_stub_blocks_real_storage_and_success_writes(self):
        import ast
        import sys
        from unittest.mock import MagicMock, patch
        from types import SimpleNamespace
        for path in TEMPLATES_DIR.glob("flow_*.tpl"):
            lines = path.read_text(encoding="utf-8").split("### 模式 A")[1].split("### 模式 B")[0].splitlines()
            mode_a = "\n".join(line[1:] for line in lines if line.startswith("#"))
            mode_b = "\n".join(
                line[1:] for line in path.read_text(encoding="utf-8").split("### 模式 B")[1].splitlines()
                if line.startswith("#") and not line.startswith("###")
            )
            for real_param in (False, True):
                with self.subTest(path=path.name, mode_b=real_param):
                    source = "\n".join(mode_b if real_param and "GLV_Z.update" in ln else ln for ln in mode_a.splitlines())
                    store = MagicMock(side_effect=AssertionError("真实 data_storage 不应触发"))
                    save = MagicMock(side_effect=AssertionError("真实 save_msg 不应触发"))
                    ns = dict(__name__="__main__", GLV_Z={}, GLV_LOG=MagicMock(), data_storage=store, save_msg=save)
                    def invoke(*args):
                        self.assertEqual(ns["GLV_Z"]["_glv_数据存储"], {"way": 0})
                        self.assertNotIn("_glv_robotId", ns["GLV_Z"])
                        ns["data_storage"](glv=ns["GLV_Z"])
                        return ns["save_msg"](glv=ns["GLV_Z"])
                    ns["start"] = invoke
                    fake_param = SimpleNamespace(paramItal=lambda glv, param: glv.update(
                        {"_glv_数据存储": {"way": 1}, "_glv_robotId": "mock"}))
                    with patch.dict(sys.modules, {"global_data": MagicMock(), "winreg": MagicMock(), "openpyxl": MagicMock(),
                                                  "a8509353705923231744.param_module": fake_param}):
                        exec(compile(ast.parse(source), "<debug>", "exec"), ns)
                    self.assertIs(ns["_ok"], True)
                    save.assert_not_called()
                    store.assert_not_called()

    def test_desensitization_no_real_base65_secret(self):
        for scan_root in (SKILLS_DIR, REPO_ROOT / "tests"):
            for p in scan_root.rglob("*"):
                if p.is_file() and p.suffix in (".md", ".tpl", ".py", ".json"):
                    text = p.read_text(encoding="utf-8")
                    self.assertIsNone(
                        _RE_REAL_BASE65.search(text),
                        f"{p.relative_to(REPO_ROOT)} 疑似包含真实 BASE65 长密文",
                    )

    def test_no_misleading_r6_httpsend_clean_url_and_unused_main_zweb(self):
        main_tpl = (TEMPLATES_DIR / "app_scaffold" / "main.py.tpl").read_text(encoding="utf-8")
        self.assertNotIn("web = zweb()", main_tpl, "app_scaffold/main.py.tpl 不应残留未使用的顶层 web = zweb()")

        conv_md = (SKILLS_DIR / "xinge-rpa" / "references" / "xinge-conventions.md").read_text(encoding="utf-8")
        http = (TEMPLATES_DIR / "flow_http_export.py.tpl").read_text(encoding="utf-8")
        self.assertIn("flow_http_export.py.tpl", conv_md)
        self.assertIn("dl_res = page.downlaod(", http)
        self.assertIn("str(dl_res)[:300]", http)
        self.assertIn("page.web_data.pop('data', None)", http)
        self.assertNotIn("zbot.log.info(f'{account}-开始执行-{zd_opt_key}')", conv_md)
        self.assertNotIn("不写 `if __name__ == '__main__':`", conv_md)

        readme_md = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("├── _tools.json.tpl", readme_md)
        self.assertNotIn("交给客户端安装", readme_md)
        self.assertIn("发给 AI Agent 自动安装", readme_md)
        self.assertIn("https://github.com/XXXOUXINGYU/xinge-skill.git", readme_md)
        self.assertIn("https://gitee.com/ouxingyudee/xinge-skill.git", readme_md)
        self.assertIn("flow_json_to_excel.py.tpl", readme_md)
        self.assertNotIn("传无签名 `clean_url` 走 `page.httpsend", readme_md)

        for p in SKILLS_DIR.rglob("*"):
            if p.is_file() and p.suffix in (".md", ".tpl"):
                txt = p.read_text(encoding="utf-8")
                self.assertNotIn(
                    "url=clean_url, header=req_headers, filename=file_path",
                    txt,
                    f"{p.relative_to(REPO_ROOT)} 仍残留将无签名 clean_url 传给隔离域 page.httpsend 的误导写法",
                )
                self.assertNotIn(
                    "底层即页面主世界 XHR",
                    txt,
                    f"{p.relative_to(REPO_ROOT)} 仍残留将隔离域 httpthissend 误称为页面主世界 XHR 的描述",
                )
                self.assertNotIn(
                    "询问是否一并初始化四层骨架",
                    txt,
                    f"{p.relative_to(REPO_ROOT)} 不应要求空白新应用暂停询问骨架初始化",
                )
                self.assertNotIn(
                    "经模板 B 确认初始化",
                    txt,
                    f"{p.relative_to(REPO_ROOT)} 不应要求空白新应用经模板 B 确认初始化",
                )
                self.assertNotIn(
                    "条件确认单模板",
                    txt,
                    f"{p.relative_to(REPO_ROOT)} 不应残留诱发多余停顿的条件确认单模板",
                )
                self.assertNotIn(
                    "str_col=['订单号'",
                    txt,
                    f"{p.relative_to(REPO_ROOT)} 不应残留触发底层 TypeError 的 str_col=['订单号'] 误导写法",
                )


if __name__ == "__main__":
    unittest.main()
