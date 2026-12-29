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

    def test_entry_skill_line_count_guardrails(self):
        create_lines = len((SKILLS_DIR / "xinge-create" / "SKILL.md").read_text(encoding="utf-8").splitlines())
        migration_lines = len((SKILLS_DIR / "xinge-migration" / "SKILL.md").read_text(encoding="utf-8").splitlines())
        rpa_lines = len((SKILLS_DIR / "xinge-rpa" / "SKILL.md").read_text(encoding="utf-8").splitlines())
        self.assertLessEqual(create_lines, 195, f"xinge-create/SKILL.md 过长：{create_lines} 行")
        self.assertLessEqual(migration_lines, 195, f"xinge-migration/SKILL.md 过长：{migration_lines} 行")
        self.assertLessEqual(rpa_lines, 155, f"xinge-rpa/SKILL.md 过长：{rpa_lines} 行")

    def test_templates_use_dynamic_yesterday_and_download_log(self):
        import ast

        for tpl_name in ("flow_http_export.py.tpl", "flow_json_to_excel.py.tpl", "flow_ui_automation.py.tpl"):
            text = (TEMPLATES_DIR / tpl_name).read_text(encoding="utf-8")
            self.assertIn("datetime.timedelta(days=1)", text, f"{tpl_name} 测试桩应动态计算昨天")
            self.assertNotIn("start('2026-03-01'", text, f"{tpl_name} 不应写死过旧测试日期")
            self.assertIn("有效数据 {max(0, zd_row_count - 1)} 条", text, f"{tpl_name} 应区分总行数与有效数据条数")
            # 模式 A 连续 8 行中间不得夹杂模式 B 注释，且去掉每行首 '#' 后语法缩进合法
            idx_a = text.index("### 模式 A")
            idx_b = text.index("### 模式 B")
            mode_a_block = text[idx_a:idx_b]
            for marker in (
                "#if __name__ == '__main__':",
                "#    import datetime, global_data",
                "#    global_data.config(['main.py'])",
                "#    GLV_Z.update(",
                "#    save_msg = lambda",
                "#    _d = (datetime.date.today()",
                "#    _ok = start(",
                "#    GLV_LOG.p().info(",
            ):
                self.assertIn(marker, mode_a_block, f"{tpl_name} 模式 A 连续块缺少 {marker}")
            code_lines = [ln[1:] for ln in mode_a_block.splitlines() if ln.startswith("#") and not ln.startswith("###")]
            self.assertEqual(len(code_lines), 8, f"{tpl_name} 模式 A 应保持连续 8 行，实际 {len(code_lines)} 行")
            ast.parse("\n".join(code_lines))
            self.assertIn("'_glv_directory'", mode_a_block, f"{tpl_name} 模式 A 应内置 _glv_directory 兜底防 KeyError")
            mode_b_block = text[idx_b:]
            self.assertIn("GLV_Z['_glv_数据存储'] = {'way': 0}", mode_b_block, f"{tpl_name} 模式 B 应默认防污染正式入库")
            self.assertIn("GLV_Z.pop('_glv_robotId', None)", mode_b_block, f"{tpl_name} 模式 B 应默认免查线上幂等防调试被跳过")
        http_tpl = (TEMPLATES_DIR / "flow_http_export.py.tpl").read_text(encoding="utf-8")
        self.assertIn("str(dl_res)[:300]", http_tpl)
        self.assertIn("status={file_resp.status_code}", http_tpl)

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
        self.assertIn("dl_res = page.downlaod(", conv_md)
        self.assertIn("str(dl_res)[:300]", conv_md)
        self.assertNotIn("zbot.log.info(f'{account}-开始执行-{zd_opt_key}')", conv_md)
        self.assertNotIn("不写 `if __name__ == '__main__':`", conv_md)

        readme_md = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("├── _tools.json.tpl", readme_md)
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
