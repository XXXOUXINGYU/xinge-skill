# -*- coding: utf-8 -*-
"""`validate_xinge_flow.py` 单文件与项目级规则正反例 + R6/R5 零误报 + CLI 烟雾测试。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "xinge-rpa" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import validate_xinge_flow as vf  # noqa: E402


VALID_BASE_FLOW = '''"""
示例平台-报表-单测基准流程
"""
import os
import time
import zbot.date
from zbot.zweb import zweb
from zbot.by import GLV_Z, GLV_LOG, DateOptType, DateOptMode
from a8509353705923231744.tool.Tools import get_file_name
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.data_module import data_storage
from a8509353705923231744.message_module import deter_exe_msg, save_msg

web = zweb()


def start(start_date, end_date, account, shop_name, flow_name):
    _zd_flow_result = True
    page = web.get_current_page()
    page.goto('https://example.com/report')
    time.sleep(3)
    zd_directory = folder_create(
        directory=GLV_Z['_glv_directory'], date=end_date, data_platform='示例平台', data_module='报表'
    )
    days = zbot.date.opt_difference_date(start_date, end_date)
    for lp_day in range(days + 1):
        tem_date = zbot.date.opt_increment_datetime(
            date_str=start_date, duration=lp_day, type=DateOptType.ADD, mode=DateOptMode.DAY
        )
        execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'
        if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是') == True:
            continue
        zd_file_name = get_file_name(
            start_date=tem_date, end_date=tem_date, file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'
        )
        file_path = os.path.join(zd_directory, zd_file_name)
        if os.path.exists(file_path):
            os.remove(file_path)
        page.downlaod(url=f'https://example.com/export?d={tem_date}', path=zd_directory, file_name=zd_file_name)
        add_col = {'RPA日期': "'" + tem_date, '店铺名': shop_name, 'RPA账号': account}
        zd_row_count, zd_gauge_data = add_excel_col(file_path=file_path, add_col=add_col, glv=GLV_Z)
        data_storage(
            glv=GLV_Z,
            file_path=file_path,
            file_ident=f'{flow_name}_unique',
            table_row_sum=zd_row_count,
            table_head_data=zd_gauge_data,
        )
        save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)
        GLV_LOG.p().info(f'{execute_tag}，处理完成，共 {zd_row_count} 行')
    return _zd_flow_result
'''


VALID_MAIN_PY = '''"""主入口"""
import sys
import global_data
import start_execute
from zbot.by import GLV_Z
from a8509353705923231744.param_module import paramItal


def main(args):
    paramItal(glv=GLV_Z, param=args)
    start_execute.start('acc', '示例旗舰店', '全部', '示例报表')


if __name__ == '__main__':
    pm = sys.argv
    global_data.config(pm)
    main(pm[1])
'''

VALID_GLOBAL_DATA_PY = '''"""全局配置"""
import zbot.log
from zbot.by import GLV_Z


def config(pm=None):
    zbot.log.init_log(pm if pm is not None else [])
    GLV_Z.setdefault('_glv_directory', r'C:\\RPA下载')
'''


def _codes(diags, level=None):
    return {d.code for d in diags if level is None or d.level == level}


class TestValidateSingleFlowFile(unittest.TestCase):
    """单文件 AST 规则正反例与 R6/R5 零误报测试。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _write_and_validate(self, name, code):
        p = self.tmp_dir / name
        p.write_text(code, encoding="utf-8")
        return vf.validate_single_flow_file(p)

    def test_valid_base_flow_zero_error_zero_warn(self):
        diags = self._write_and_validate("p_base_ok.py", VALID_BASE_FLOW)
        self.assertEqual(diags, [], f"期望零问题，实际：{diags}")

    def test_model_accent_type_annotations_pos_neg(self):
        bad = VALID_BASE_FLOW.replace(
            "def start(start_date, end_date, account, shop_name, flow_name):",
            "def start(start_date: str, end_date: str, account: str, shop_name: str, flow_name: str) -> bool:",
        )
        self.assertIn("MODEL_ACCENT_TYPE_ANNOTATIONS", _codes(self._write_and_validate("p_type_bad.py", bad), "ERROR"))
        self.assertNotIn("MODEL_ACCENT_TYPE_ANNOTATIONS", _codes(self._write_and_validate("p_type_ok.py", VALID_BASE_FLOW)))

    def test_model_accent_defensive_bloat_zipfile_xlsx_vs_real_zip(self):
        bad_xlsx = VALID_BASE_FLOW.replace(
            "import os\n",
            "import os\nimport zipfile\n",
        ).replace(
            "add_col = ",
            "with zipfile.ZipFile(file_path, 'r') as zf:\n            _ = zf.namelist()\n        add_col = ",
        )
        self.assertIn("MODEL_ACCENT_DEFENSIVE_BLOAT", _codes(self._write_and_validate("p_zip_xlsx.py", bad_xlsx), "ERROR"))

        ok_zip = VALID_BASE_FLOW.replace(
            "import os\n",
            "import os\nimport zipfile\n",
        ).replace(
            "file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'",
            "file_name=f'示例平台-{flow_name}-{shop_name}.zip'",
        ).replace(
            "add_col = ",
            "with zipfile.ZipFile(file_path, 'r') as zf:\n            zf.extractall(zd_directory)\n        add_col = ",
        )
        self.assertNotIn("MODEL_ACCENT_DEFENSIVE_BLOAT", _codes(self._write_and_validate("p_real_zip.py", ok_zip)))

    def test_model_accent_nested_def_and_main_guard_and_input_validation(self):
        nested = VALID_BASE_FLOW.replace(
            "_zd_flow_result = True",
            "_zd_flow_result = True\n    def _inner():\n        return 1\n    _ = _inner()",
        )
        self.assertIn("MODEL_ACCENT_NESTED_DEF", _codes(self._write_and_validate("p_nested.py", nested), "ERROR"))

        main_guard = VALID_BASE_FLOW + "\nif __name__ == '__main__':\n    start('2026-01-01', '2026-01-01', 'a', 'b', 'c')\n"
        self.assertIn("UNCOMMENTED_MAIN_DEBUG_BLOCK", _codes(self._write_and_validate("p_main.py", main_guard), "WARN"))
        commented_main = VALID_BASE_FLOW + "\n#if __name__ == '__main__':\n#    start('2026-01-01', '2026-01-01', 'a', 'b', 'c')\n"
        self.assertEqual(self._write_and_validate("p_main_commented.py", commented_main), [])

        input_val = VALID_BASE_FLOW.replace(
            "_zd_flow_result = True",
            "_zd_flow_result = True\n    if not account or not shop_name:\n        raise ValueError('bad input')",
        )
        self.assertIn("MODEL_ACCENT_INPUT_VALIDATION", _codes(self._write_and_validate("p_input_val.py", input_val), "WARN"))

    def test_mt002_unused_import_and_mt003_verbose_log_and_sc002_sec_ch_ua(self):
        unused = "import json\n" + VALID_BASE_FLOW
        self.assertIn("MT002_UNUSED_TOP_IMPORT", _codes(self._write_and_validate("p_mt002.py", unused), "ERROR"))

        verbose = VALID_BASE_FLOW.replace(
            "import os\n",
            "import os\nimport requests\n",
        ).replace(
            "page.downlaod(url=f'https://example.com/export?d={tem_date}', path=zd_directory, file_name=zd_file_name)",
            "resp = requests.get(f'https://example.com/export?d={tem_date}', timeout=30)\n        GLV_LOG.p().info(f'resp={resp.text}')",
        )
        self.assertIn("MT003_VERBOSE_RESPONSE_LOG", _codes(self._write_and_validate("p_mt003_bad.py", verbose), "WARN"))

        sliced = verbose.replace("resp.text", "resp.text[:200]")
        self.assertNotIn("MT003_VERBOSE_RESPONSE_LOG", _codes(self._write_and_validate("p_mt003_ok.py", sliced)))

        sec_ch = VALID_BASE_FLOW.replace(
            "_zd_flow_result = True",
            "_zd_flow_result = True\n    _hdr = {'sec-ch-ua': '\"Chromium\";v=\"124\"'}\n    _ = _hdr",
        )
        self.assertIn("SC002_HARDCODED_SEC_CH_UA", _codes(self._write_and_validate("p_sc002.py", sec_ch), "WARN"))

    def test_silent_data_loss_rules_pos_neg(self):
        # UNSAFE_GLV_DATE_OBJ_LOOP
        glv_loop = VALID_BASE_FLOW.replace(
            "days = zbot.date.opt_difference_date(start_date, end_date)\n    for lp_day in range(days + 1):\n        tem_date = zbot.date.opt_increment_datetime(\n            date_str=start_date, duration=lp_day, type=DateOptType.ADD, mode=DateOptMode.DAY\n        )",
            "for d_item in GLV_Z['_glv_日期对象']:\n        tem_date = d_item[0]",
        ).replace("import zbot.date\n", "").replace(", DateOptType, DateOptMode", "")
        self.assertIn("UNSAFE_GLV_DATE_OBJ_LOOP", _codes(self._write_and_validate("p_glv_loop.py", glv_loop), "ERROR"))

        # END_DATE_MIDNIGHT_TRUNCATION
        midnight_bad = VALID_BASE_FLOW.replace(
            "_zd_flow_result = True",
            "_zd_flow_result = True\n    end_ts_str = f'{end_date} 00:00:00'\n    _ = end_ts_str",
        )
        self.assertIn("END_DATE_MIDNIGHT_TRUNCATION", _codes(self._write_and_validate("p_mid_bad.py", midnight_bad), "ERROR"))
        midnight_ok = midnight_bad.replace("00:00:00", "23:59:59")
        self.assertNotIn("END_DATE_MIDNIGHT_TRUNCATION", _codes(self._write_and_validate("p_mid_ok.py", midnight_ok)))

        # DAILY_EXEC_TAG_MISSING_DATE
        tag_bad = VALID_BASE_FLOW.replace(
            "execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'",
            "execute_tag = f'{account}-{shop_name}-{flow_name}'",
        )
        self.assertIn("DAILY_EXEC_TAG_MISSING_DATE", _codes(self._write_and_validate("p_tag_bad.py", tag_bad), "ERROR"))

        # ADD_COL_SCHEMA_DRIFT (单文件筛选维度列)
        drift_bad = VALID_BASE_FLOW.replace(
            "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account}",
            "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account, '发布时间筛选': start_date}",
        )
        self.assertIn("ADD_COL_SCHEMA_DRIFT", _codes(self._write_and_validate("p_drift_bad.py", drift_bad), "WARN"))

        # HTTPSEND_MISSING_WEBDATA_POP
        httpsend_bad = VALID_BASE_FLOW.replace(
            "page.downlaod(url=f'https://example.com/export?d={tem_date}', path=zd_directory, file_name=zd_file_name)",
            "page.httpsend(method='GET', func='httpthissend', url=f'https://example.com/export?d={tem_date}', filename=file_path, timeout=60)",
        )
        self.assertIn("HTTPSEND_MISSING_WEBDATA_POP", _codes(self._write_and_validate("p_httpsend_bad.py", httpsend_bad), "WARN"))

    def test_sdk_landmines_and_implicit_none_and_toplevel_call(self):
        typo = VALID_BASE_FLOW.replace("page.downlaod(", "page.download(")
        self.assertIn("ZWEB_DOWNLOAD_TYPO", _codes(self._write_and_validate("p_typo.py", typo), "ERROR"))

        flow_key_bad = VALID_BASE_FLOW.replace(
            "add_excel_col(file_path=file_path, add_col=add_col, glv=GLV_Z)",
            "add_excel_col(file_path=file_path, add_col=add_col, glv=GLV_Z, flow_key=flow_name)",
        )
        self.assertIn("ADD_EXCEL_COL_FLOW_KEY_RISK", _codes(self._write_and_validate("p_fk.py", flow_key_bad), "ERROR"))

        end_excel_bad = VALID_BASE_FLOW.replace(
            "add_excel_col(file_path=file_path, add_col=add_col, glv=GLV_Z)",
            "add_excel_col(file_path=file_path, add_col=add_col, glv=GLV_Z, end_excel=True)",
        )
        self.assertIn("ADD_EXCEL_COL_END_EXCEL_BUG", _codes(self._write_and_validate("p_ee.py", end_excel_bad), "ERROR"))

        str_col_bad = VALID_BASE_FLOW.replace(
            "add_excel_col(file_path=file_path, add_col=add_col, glv=GLV_Z)",
            "add_excel_col(file_path=file_path, add_col=add_col, glv=GLV_Z, str_col=['订单号'])",
        )
        self.assertIn("ADD_EXCEL_COL_STR_COL_BUG", _codes(self._write_and_validate("p_sc_bad.py", str_col_bad), "ERROR"))
        str_col_empty_ok = VALID_BASE_FLOW.replace(
            "add_excel_col(file_path=file_path, add_col=add_col, glv=GLV_Z)",
            "add_excel_col(file_path=file_path, add_col=add_col, glv=GLV_Z, str_col=[])",
        )
        self.assertNotIn("ADD_EXCEL_COL_STR_COL_BUG", _codes(self._write_and_validate("p_sc_ok.py", str_col_empty_ok)))

        bypass_wps = VALID_BASE_FLOW.replace(
            "def start(",
            "def _wps_com_available():\n    return False\n\ndef _openpyxl_add_excel_col(fp, ac):\n    return 1, []\n\ndef start(",
        )
        self.assertIn("BYPASS_OFFICIAL_ADD_EXCEL_COL", _codes(self._write_and_validate("p_bypass_wps.py", bypass_wps), "ERROR"))

        no_ret = VALID_BASE_FLOW.replace("    return _zd_flow_result\n", "")
        self.assertIn("FLOW_IMPLICIT_NONE_RETURN", _codes(self._write_and_validate("p_noret.py", no_ret), "ERROR"))

        top_call = VALID_BASE_FLOW + "\nstart('2026-01-01', '2026-01-01', 'demo', '示例旗舰店', '测试')\n"
        self.assertIn("UNGUARDED_TOPLEVEL_CALL", _codes(self._write_and_validate("p_topcall.py", top_call), "ERROR"))

        # DATE_DOUBLE_NEGATIVE_MINUS 正反例
        neg_minus_bad = VALID_BASE_FLOW.replace(
            "_zd_flow_result = True",
            "_zd_flow_result = True\n    _d0 = zbot.date.opt_increment_datetime(date_str=end_date, duration=-29, type=DateOptType.MINUS, mode=DateOptMode.DAY)\n    _ = _d0",
        )
        self.assertIn("DATE_DOUBLE_NEGATIVE_MINUS", _codes(self._write_and_validate("p_neg_minus_bad.py", neg_minus_bad), "ERROR"))
        neg_minus_ok = neg_minus_bad.replace("duration=-29", "duration=29")
        self.assertNotIn("DATE_DOUBLE_NEGATIVE_MINUS", _codes(self._write_and_validate("p_neg_minus_ok.py", neg_minus_ok)))

        # ZWEB_EXECUTESCRIPT_RETURN_V3 正反例
        exec_bad = VALID_BASE_FLOW.replace(
            "_zd_flow_result = True",
            "_zd_flow_result = True\n    _tok = page.executescript('return localStorage.getItem(\"msToken\");')\n    _ = _tok",
        )
        self.assertIn("ZWEB_EXECUTESCRIPT_RETURN_V3", _codes(self._write_and_validate("p_exec_bad.py", exec_bad), "WARN"))
        exec_ok = exec_bad.replace("page.executescript(", "page.executescriptV3(")
        self.assertNotIn("ZWEB_EXECUTESCRIPT_RETURN_V3", _codes(self._write_and_validate("p_exec_ok.py", exec_ok)))

    def test_r6_and_r5_signing_flows_zero_false_positive(self):
        # 合法 R6：页面主世界 executescriptV3 触发原厂自动挂签并分片 Base64 回传写盘（规避隔离域 httpsend 不补签与单次 recv 截断）
        r6_flow = VALID_BASE_FLOW.replace(
            "import os\n",
            "import base64\nimport os\n",
        ).replace(
            "page.downlaod(url=f'https://example.com/export?d={tem_date}', path=zd_directory, file_name=zd_file_name)",
            (
                "clean_url = f'https://example.com/api/export?date={tem_date}'\n"
                "        b64_len = int(page.executescriptV3(\n"
                "            f\"(async () => {{ const r = await fetch({clean_url!r}, {{credentials: 'include'}}); \"\n"
                "            \"const buf = new Uint8Array(await r.arrayBuffer()); let s = ''; \"\n"
                "            \"for (let i = 0; i < buf.length; i++) s += String.fromCharCode(buf[i]); \"\n"
                "            \"window.__rpa_b64 = btoa(s); return window.__rpa_b64.length; }})()\",\n"
                "            wait=3,\n"
                "        ) or 0)\n"
                "        b64_parts = []\n"
                "        for offset in range(0, b64_len, 48000):\n"
                "            b64_parts.append(page.executescriptV3(f'(() => window.__rpa_b64.slice({offset}, {offset + 48000}))()', wait=1) or '')\n"
                "        page.executescriptV3('(() => { delete window.__rpa_b64; return 1; })()', wait=1)\n"
                "        with open(file_path, 'wb') as f_out:\n"
                "            f_out.write(base64.b64decode(''.join(b64_parts)))\n"
                "        with open(file_path, 'rb') as f_head:\n"
                "            head_bytes = f_head.read(64).lstrip()\n"
                "        if head_bytes.startswith((b'{', b'<')):\n"
                "            raise ValueError(f'{execute_tag}，[下载落盘] 响应异常：{head_bytes[:64]}')"
            ),
        )
        diags_r6 = self._write_and_validate("p_r6_ok.py", r6_flow)
        self.assertEqual(diags_r6, [], f"合法 R6 主世界分片下载子流程不应误报：{diags_r6}")

        # 合法 R5：IIFE 自执行闭包 page.executescriptV3 实时借签 + page.downlaod 配 finally web_data.pop
        r5_flow = VALID_BASE_FLOW.replace(
            "page.downlaod(url=f'https://example.com/export?d={tem_date}', path=zd_directory, file_name=zd_file_name)",
            (
                "sign_val = page.executescriptV3(\"(() => window.byted_acrawler ? window.byted_acrawler.sign('') : '')()\")\n"
                "        try:\n"
                "            page.downlaod(url=f'https://example.com/export?d={tem_date}&a_bogus={sign_val}', path=zd_directory, file_name=zd_file_name)\n"
                "        finally:\n"
                "            page.web_data.pop('data', None)"
            ),
        )
        diags_r5 = self._write_and_validate("p_r5_ok.py", r5_flow)
        self.assertEqual(diags_r5, [], f"合法 R5 子流程不应误报：{diags_r5}")

        # 反例：同文件混用 executescriptV3 与 page.downlaod 却漏写 web_data.pop('data', None) -> 必报 WARN
        r5_missing_pop = VALID_BASE_FLOW.replace(
            "page.downlaod(url=f'https://example.com/export?d={tem_date}', path=zd_directory, file_name=zd_file_name)",
            (
                "sign_val = page.executescriptV3(\"(() => window.byted_acrawler ? window.byted_acrawler.sign('') : '')()\")\n"
                "        page.downlaod(url=f'https://example.com/export?d={tem_date}&a_bogus={sign_val}', path=zd_directory, file_name=zd_file_name)"
            ),
        )
        self.assertIn(
            "HTTPSEND_MISSING_WEBDATA_POP",
            _codes(self._write_and_validate("p_r5_nopop.py", r5_missing_pop), "WARN"),
        )

    def test_legacy_date_col_quote_check_without_payload_false_positive(self):
        # 传给 add_excel_col 的 {'日期': tem_date} 漏单引号必须拦截
        bad_legacy_date = VALID_BASE_FLOW.replace(
            "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account}",
            "add_col = {'日期': tem_date, '店铺名': shop_name, 'RPA账号': account}",
        )
        self.assertIn(
            "RPA_DATE_MISSING_QUOTE",
            _codes(self._write_and_validate("p_legacy_date_bad.py", bad_legacy_date), "ERROR"),
        )

        # 普通业务字典含 {'日期': tem_date} 不应误报 RPA_DATE_MISSING_QUOTE
        ok_payload_date = VALID_BASE_FLOW.replace(
            "_zd_flow_result = True",
            "_zd_flow_result = True\n    _biz_filter = {'日期': start_date}\n    _ = _biz_filter",
        )
        self.assertNotIn(
            "RPA_DATE_MISSING_QUOTE",
            _codes(self._write_and_validate("p_payload_date_ok.py", ok_payload_date)),
        )

    def test_cli_subprocess_smoke_exit_code_and_json(self):
        ok_file = self.tmp_dir / "p_cli_ok.py"
        ok_file.write_text(VALID_BASE_FLOW, encoding="utf-8")
        bad_file = self.tmp_dir / "p_cli_bad.py"
        bad_file.write_text(VALID_BASE_FLOW.replace("page.downlaod(", "page.download("), encoding="utf-8")

        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        script = str(SCRIPTS_DIR / "validate_xinge_flow.py")

        r_ok = subprocess.run(
            [sys.executable, script, "--mode", "file", "--path", str(ok_file), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
        payload_ok = json.loads(r_ok.stdout)
        self.assertEqual(payload_ok["error_count"], 0)

        r_bad = subprocess.run(
            [sys.executable, script, "--mode", "file", "--path", str(bad_file), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(r_bad.returncode, 1)
        payload_bad = json.loads(r_bad.stdout)
        self.assertGreaterEqual(payload_bad["error_count"], 1)


class TestValidateXingeProject(unittest.TestCase):
    """项目级全链路审计正反例测试。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.app_dir = Path(self._tmp.name)
        (self.app_dir / "main.py").write_text(VALID_MAIN_PY, encoding="utf-8")
        (self.app_dir / "global_data.py").write_text(VALID_GLOBAL_DATA_PY, encoding="utf-8")
        (self.app_dir / "p_demo.py").write_text(VALID_BASE_FLOW, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def _write_start_execute(self, code):
        (self.app_dir / "start_execute.py").write_text(code, encoding="utf-8")

    def test_project_5param_and_7param_signature_alignment(self):
        # 5 参对齐通过
        se_5 = '''"""调度"""
from zbot.by import GLV_Z, GLV_LOG
from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg
import p_demo


def start(account='', shop_name='', data_range='全部', app_process=''):
    _zd_result = True
    start_date = GLV_Z['_glv_E_开始日期']
    end_date = GLV_Z['_glv_E_结束日期']
    shop_unique_tag = f'{account}-{shop_name}'
    result = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='示例报表')
    zd_opt_key = result['zd_opt_key']
    if result['zd_opt_result'] == False:
        ok = p_demo.start(start_date, end_date, account, shop_name, zd_opt_key)
        if ok == True:
            save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
        else:
            _zd_result = False
    return _zd_result
'''
        self._write_start_execute(se_5)
        diags = vf.validate_xinge_project(self.app_dir)
        self.assertEqual([d for d in diags if d.level == "ERROR"], [], f"5 参合法工程不应报 ERROR：{diags}")

        # 7 参调用 5 参函数 -> 必报 INVALID_START_SIGNATURE
        se_bad_sig = se_5.replace(
            "p_demo.start(start_date, end_date, account, shop_name, zd_opt_key)",
            "p_demo.start(start_date, end_date, account, shop_name, 'shop_1', zd_opt_key, {})",
        )
        self._write_start_execute(se_bad_sig)
        self.assertIn("INVALID_START_SIGNATURE", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))

    def test_duplicate_curr_process_key_parallel_vs_mutually_exclusive(self):
        se_dup = '''"""调度"""
from zbot.by import GLV_Z
from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg
import p_demo


def start(account='', shop_name='', data_range='全部', app_process=''):
    _zd_result = True
    start_date = GLV_Z['_glv_E_开始日期']
    end_date = GLV_Z['_glv_E_结束日期']
    shop_unique_tag = f'{account}-{shop_name}'
    r1 = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='重复报表')
    k1 = r1['zd_opt_key']
    if r1['zd_opt_result'] == False:
        if p_demo.start(start_date, end_date, account, shop_name, k1) == True:
            save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{k1}')
    r2 = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='重复报表')
    k2 = r2['zd_opt_key']
    if r2['zd_opt_result'] == False:
        if p_demo.start(start_date, end_date, account, shop_name, k2) == True:
            save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{k2}')
    return _zd_result
'''
        self._write_start_execute(se_dup)
        self.assertIn("DUPLICATE_CURR_PROCESS_KEY", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))

        se_branch = '''"""调度"""
from zbot.by import GLV_Z
from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg
import p_demo


def start(account='', shop_name='', data_range='全部', app_process=''):
    _zd_result = True
    start_date = GLV_Z['_glv_E_开始日期']
    end_date = GLV_Z['_glv_E_结束日期']
    shop_unique_tag = f'{account}-{shop_name}'
    if data_range == 'A':
        r1 = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='互斥报表')
        k1 = r1['zd_opt_key']
        if r1['zd_opt_result'] == False:
            if p_demo.start(start_date, end_date, account, shop_name, k1) == True:
                save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{k1}')
    else:
        r2 = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='互斥报表')
        k2 = r2['zd_opt_key']
        if r2['zd_opt_result'] == False:
            if p_demo.start(start_date, end_date, account, shop_name, k2) == True:
                save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{k2}')
    return _zd_result
'''
        self._write_start_execute(se_branch)
        self.assertNotIn("DUPLICATE_CURR_PROCESS_KEY", _codes(vf.validate_xinge_project(self.app_dir)))

    def test_mounted_temp_rp002_rp003_missing_save_msg_and_leftover_tmp(self):
        (self.app_dir / "p_bad_migration_temp.py").write_text(VALID_BASE_FLOW, encoding="utf-8")
        (self.app_dir / "tmp_debug").mkdir()
        (self.app_dir / "main.py").write_text("def main(args):\n    pass\n", encoding="utf-8")

        se_issues = '''"""调度"""
from zbot.by import GLV_Z
from a8509353705923231744.message_module import dete_exec_msg_sub
import p_bad_migration_temp


def start(account='', shop_name='', data_range='全部', app_process=''):
    start_date = GLV_Z['_glv_E_开始日期']
    end_date = GLV_Z['_glv_E_结束日期']
    shop_tag = f'{account}-{shop_name}'
    res = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_tag, app_process=app_process, curr_process='临时报表')
    k = res['zd_opt_key']
    if res['zd_opt_result'] == False:
        p_bad_migration_temp.start(start_date, end_date, account, shop_name, k)
    return True
'''
        self._write_start_execute(se_issues)
        diags = vf.validate_xinge_project(self.app_dir)
        codes = _codes(diags)
        self.assertIn("MOUNTED_TEMP_MODULE", codes)
        self.assertIn("RP002_MAIN_CONTRACT", codes)
        self.assertIn("RP003_SHOP_UNIQUE_TAG", codes)
        self.assertIn("IDEMPOTENCY_MISSING_SAVE_MSG", codes)
        self.assertIn("LEFTOVER_TEMP_DIR", codes)

    def test_project_level_add_col_schema_drift_pos_neg(self):
        (self.app_dir / "p_b1.py").write_text(VALID_BASE_FLOW, encoding="utf-8")
        (self.app_dir / "p_b2.py").write_text(VALID_BASE_FLOW, encoding="utf-8")
        extra_col_flow = VALID_BASE_FLOW.replace(
            "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account}",
            "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account, '额外自创维度': 'X'}",
        )
        (self.app_dir / "p_b3.py").write_text(extra_col_flow, encoding="utf-8")

        se_ok = '''"""调度"""
from zbot.by import GLV_Z
from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg
import p_demo
import p_b1
import p_b2
import p_b3


def start(account='', shop_name='', data_range='全部', app_process=''):
    start_date = GLV_Z['_glv_E_开始日期']
    end_date = GLV_Z['_glv_E_结束日期']
    shop_unique_tag = f'{account}-{shop_name}'
    for key, mod in [('K0', p_demo), ('K1', p_b1), ('K2', p_b2), ('K3', p_b3)]:
        r = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process=key)
        k = r['zd_opt_key']
        if r['zd_opt_result'] == False:
            if mod.start(start_date, end_date, account, shop_name, k) == True:
                save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{k}')
    return True
'''
        self._write_start_execute(se_ok)
        self.assertIn("ADD_COL_SCHEMA_DRIFT", _codes(vf.validate_xinge_project(self.app_dir), "WARN"))

        # 修正 p_b3 与主流列一致后应放行
        (self.app_dir / "p_b3.py").write_text(VALID_BASE_FLOW, encoding="utf-8")
        self.assertNotIn("ADD_COL_SCHEMA_DRIFT", _codes(vf.validate_xinge_project(self.app_dir)))

        # 老工程主流为 ['日期', '店铺名', 'RPA账号'] 时，新流程按规范写 ['RPA日期', '店铺名', 'RPA账号'] 视为同义列不误报漂移
        legacy_flow = VALID_BASE_FLOW.replace("'RPA日期':", "'日期':")
        (self.app_dir / "p_demo.py").write_text(legacy_flow, encoding="utf-8")
        (self.app_dir / "p_b1.py").write_text(legacy_flow, encoding="utf-8")
        (self.app_dir / "p_b2.py").write_text(legacy_flow, encoding="utf-8")
        (self.app_dir / "p_b3.py").write_text(VALID_BASE_FLOW, encoding="utf-8")
        self.assertNotIn("ADD_COL_SCHEMA_DRIFT", _codes(vf.validate_xinge_project(self.app_dir)))

    def test_mixed_signature_unmounted_flow_context_compat(self):
        # 模拟电商罗盘混合签名 start_execute.py（本身含 account/shop_id/cfg_data，但存量只有漏 account 的 5 参调用）
        se_mixed = '''"""混合签名调度"""
from zbot.by import GLV_Z
from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg
import p_demo


def start(account='', shop_name='', shop_id='', data_range='全部', app_process='', cfg_data=None):
    start_date = GLV_Z['_glv_E_开始日期']
    end_date = GLV_Z['_glv_E_结束日期']
    shop_unique_tag = f'{account}-{shop_name}'
    res = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='旧5参流')
    zd_opt_key = res['zd_opt_key']
    if res['zd_opt_result'] == False:
        if p_demo.start(start_date, end_date, shop_name, shop_id, zd_opt_key) == True:
            save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
    return True
'''
        self._write_start_execute(se_mixed)

        # 新建 7 参流程（全部参数均在 start_execute.py 作用域内真实可用），挂载前跑单文件校验不应误报 ENTRY_SIGNATURE_DIFFERS_FROM_PROJECT
        new_7param = VALID_BASE_FLOW.replace(
            "def start(start_date, end_date, account, shop_name, flow_name):",
            "def start(start_date, end_date, account, shop_name, shop_id, flow_name, cfg_data):\n    _ = (shop_id, cfg_data)",
        )
        new_py = self.app_dir / "p_new_compass.py"
        new_py.write_text(new_7param, encoding="utf-8")
        self.assertNotIn("ENTRY_SIGNATURE_DIFFERS_FROM_PROJECT", _codes(vf.validate_single_flow_file(new_py)))

        # 若声明了 start_execute.py 中不存在的必填参数，则应报 ENTRY_SIGNATURE_DIFFERS_FROM_PROJECT WARN
        bad_param = VALID_BASE_FLOW.replace(
            "def start(start_date, end_date, account, shop_name, flow_name):",
            "def start(start_date, end_date, account, shop_name, flow_name, nonexistent_secret_ctx):\n    _ = nonexistent_secret_ctx",
        )
        bad_py = self.app_dir / "p_bad_ctx.py"
        bad_py.write_text(bad_param, encoding="utf-8")
        self.assertIn("ENTRY_SIGNATURE_DIFFERS_FROM_PROJECT", _codes(vf.validate_single_flow_file(bad_py), "WARN"))

    def test_hardcoded_tenant_goto_url_and_openpyxl_text_format(self):
        # 1) 硬编码微盟单商户路径段触发 HARDCODED_TENANT_GOTO_URL WARN
        bad_goto = VALID_BASE_FLOW.replace(
            "page.goto('https://example.com/report')",
            "report_url = 'https://master.weimob.com/bos/products/sente/1000000000001/demoTenantKeyPlaceholder0001/dashbord/crm/view'\n"
            "    page.goto(report_url)",
        )
        bad_goto_py = self.app_dir / "p_bad_goto.py"
        bad_goto_py.write_text(bad_goto, encoding="utf-8")
        self.assertIn("HARDCODED_TENANT_GOTO_URL", _codes(vf.validate_single_flow_file(bad_goto_py), "WARN"))

        # 通用主域名第一跳不误报
        ok_goto = VALID_BASE_FLOW.replace(
            "page.goto('https://example.com/report')",
            "page.goto('https://master.weimob.com/')",
        )
        ok_goto_py = self.app_dir / "p_ok_goto.py"
        ok_goto_py.write_text(ok_goto, encoding="utf-8")
        self.assertNotIn("HARDCODED_TENANT_GOTO_URL", _codes(vf.validate_single_flow_file(ok_goto_py)))

        # 2) 使用 openpyxl.Workbook() 自建表但未设 number_format = '@' 触发 OPENPYXL_MISSING_TEXT_FORMAT WARN
        bad_wb = VALID_BASE_FLOW.replace(
            "import os\n",
            "import os\nimport openpyxl\n",
        ).replace(
            "page.downlaod(url=f'https://example.com/export?d={tem_date}', path=zd_directory, file_name=zd_file_name)",
            "wb = openpyxl.Workbook()\n        ws = wb.active\n        ws.append(['107726271.1'])\n        wb.save(file_path)\n        wb.close()",
        )
        bad_wb_py = self.app_dir / "p_bad_wb.py"
        bad_wb_py.write_text(bad_wb, encoding="utf-8")
        self.assertIn("OPENPYXL_MISSING_TEXT_FORMAT", _codes(vf.validate_single_flow_file(bad_wb_py), "WARN"))

        # 正确设 cell.number_format = '@' 后清零；且同文件若 add_excel_col 的 add_col['RPA日期'] 漏单引号仍须报错
        ok_wb = bad_wb.replace(
            "ws.append(['107726271.1'])",
            "c = ws.cell(row=1, column=1, value='107726271.1')\n        c.number_format = '@'",
        )
        ok_wb_py = self.app_dir / "p_ok_wb.py"
        ok_wb_py.write_text(ok_wb, encoding="utf-8")
        self.assertNotIn("OPENPYXL_MISSING_TEXT_FORMAT", _codes(vf.validate_single_flow_file(ok_wb_py)))

        missing_q_with_wb = ok_wb.replace("'RPA日期': \"'\" + tem_date", "'RPA日期': tem_date")
        missing_q_py = self.app_dir / "p_missing_q_wb.py"
        missing_q_py.write_text(missing_q_with_wb, encoding="utf-8")
        self.assertIn("RPA_DATE_MISSING_QUOTE", _codes(vf.validate_single_flow_file(missing_q_py), "ERROR"))

    def test_base_pack_buggy_api_blocked_and_safe_api_allowed(self):
        anchor = "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account}"
        # 1) 直接导入 tran_dict 拦截 BASE_PACK_BUGGY_API ERROR
        bad_tran = VALID_BASE_FLOW.replace(
            "from a8509353705923231744.data_module import data_storage",
            "from a8509353705923231744.data_module import data_storage, tran_dict",
        ).replace(
            anchor,
            anchor + "\n        tran_dict(add_col, ['店铺名'], '文本')",
        )
        bad_tran_py = self.app_dir / "p_bad_tran.py"
        bad_tran_py.write_text(bad_tran, encoding="utf-8")
        self.assertIn("BASE_PACK_BUGGY_API", _codes(vf.validate_single_flow_file(bad_tran_py), "ERROR"))

        # 2) 直接导入 ass_excel_data 拦截
        bad_ass = VALID_BASE_FLOW.replace(
            "from a8509353705923231744.excel_module import add_excel_col",
            "from a8509353705923231744.excel_module import add_excel_col, ass_excel_data",
        ).replace(
            anchor,
            "_ = ass_excel_data({'a': 'A'}, [{'a': 1}])\n        " + anchor,
        )
        bad_ass_py = self.app_dir / "p_bad_ass.py"
        bad_ass_py.write_text(bad_ass, encoding="utf-8")
        self.assertIn("BASE_PACK_BUGGY_API", _codes(vf.validate_single_flow_file(bad_ass_py), "ERROR"))

        # 3) 模块别名调用 split_excel_col 拦截
        bad_split = VALID_BASE_FLOW.replace(
            "from a8509353705923231744.excel_module import add_excel_col",
            "import a8509353705923231744.excel_module as em\nfrom a8509353705923231744.excel_module import add_excel_col",
        ).replace(
            anchor,
            "em.split_excel_col(file_path, ['日期'], '-')\n        " + anchor,
        )
        bad_split_py = self.app_dir / "p_bad_split.py"
        bad_split_py.write_text(bad_split, encoding="utf-8")
        self.assertIn("BASE_PACK_BUGGY_API", _codes(vf.validate_single_flow_file(bad_split_py), "ERROR"))

        # 4) 合法官方 API LIST_dic_list / judge_data_range 零误报且 0 ERROR, 0 WARN
        ok_list = VALID_BASE_FLOW.replace(
            "from a8509353705923231744.data_module import data_storage",
            "from a8509353705923231744.data_module import data_storage, LIST_dic_list, judge_data_range",
        ).replace(
            anchor,
            "_ = judge_data_range('全部', shop_name)\n        _ = LIST_dic_list(lst=[], dic_arr=['a'], col_arr=['A'], defed='', append={}, def_str='否')\n        " + anchor,
        )
        ok_list_py = self.app_dir / "p_ok_list.py"
        ok_list_py.write_text(ok_list, encoding="utf-8")
        self.assertEqual(vf.validate_single_flow_file(ok_list_py), [])

    def test_missing_local_pack_dir_warn_in_project_mode(self):
        # 导入了 a8509353705923231744 但缺少物理包目录 -> 触发 MISSING_LOCAL_PACK_DIR WARN
        (self.app_dir / "p_need_pack.py").write_text(VALID_BASE_FLOW, encoding="utf-8")
        diags = vf.validate_xinge_project(self.app_dir)
        self.assertIn("MISSING_LOCAL_PACK_DIR", _codes(diags, "WARN"))
        self.assertNotIn("MISSING_LOCAL_PACK_DIR", _codes(diags, "ERROR"))

        # 补齐物理包目录后预警消失
        (self.app_dir / "a8509353705923231744").mkdir()
        diags2 = vf.validate_xinge_project(self.app_dir)
        self.assertNotIn("MISSING_LOCAL_PACK_DIR", _codes(diags2))

    def test_py001_unimported_openpyxl_ast_rp004_dgj_dq004_and_project_gate(self):
        # 1) start_execute.py 未导入 zbot.log 却调 zbot.log.info -> 必报 PY001_UNIMPORTED_SYMBOL ERROR
        se_unimp = '''"""调度"""
from zbot.by import GLV_Z
from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg
import p_demo


def start(account='', shop_name='', data_range='全部', app_process=''):
    start_date = GLV_Z['_glv_E_开始日期']
    end_date = GLV_Z['_glv_E_结束日期']
    shop_unique_tag = f'{account}-{shop_name}'
    res = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='示例报表')
    zd_opt_key = res['zd_opt_key']
    if res['zd_opt_result'] == False:
        zbot.log.info(f'{account}-开始执行-{zd_opt_key}')
        if p_demo.start(start_date, end_date, account, shop_name, zd_opt_key) == True:
            save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
    return True
'''
        self._write_start_execute(se_unimp)
        d_unimp = vf.validate_xinge_project(self.app_dir)
        self.assertIn("PY001_UNIMPORTED_SYMBOL", _codes(d_unimp, "ERROR"))
        self.assertFalse(vf._compute_client_gate_prediction(d_unimp)["predicted_pass"])

        # 改用已导入的 GLV_LOG.p().info 后清零
        se_fixed = se_unimp.replace("from zbot.by import GLV_Z", "from zbot.by import GLV_Z, GLV_LOG").replace(
            "zbot.log.info(", "GLV_LOG.p().info("
        )
        self._write_start_execute(se_fixed)
        self.assertNotIn("PY001_UNIMPORTED_SYMBOL", _codes(vf.validate_xinge_project(self.app_dir)))

        # 2) OPENPYXL_MISSING_TEXT_FORMAT 不得被注释里的 cell.number_format = '@' 骗过
        comment_trick_wb = VALID_BASE_FLOW.replace(
            "import os\n", "import os\nimport openpyxl\n"
        ).replace(
            "page.downlaod(url=f'https://example.com/export?d={tem_date}', path=zd_directory, file_name=zd_file_name)",
            "# 注意设置 cell.number_format = '@' 防科学计数法\n        wb = openpyxl.Workbook()\n        ws = wb.active\n        ws.append(['1234567890123456789'])\n        wb.save(file_path)\n        wb.close()",
        )
        p_trick = self.app_dir / "p_trick_wb.py"
        p_trick.write_text(comment_trick_wb, encoding="utf-8")
        self.assertIn("OPENPYXL_MISSING_TEXT_FORMAT", _codes(vf.validate_single_flow_file(p_trick), "WARN"))
        p_trick.unlink()

        # 3) RP004-G 分日漏 save_msg / save_msg(store='否') / add_col 缺店铺列 / DQ004 无说明忽略日期
        no_save = VALID_BASE_FLOW.replace(
            "from a8509353705923231744.message_module import deter_exe_msg, save_msg",
            "from a8509353705923231744.message_module import deter_exe_msg",
        ).replace(
            "        save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)\n",
            "",
        )
        p_nosave = self.app_dir / "p_nosave.py"
        p_nosave.write_text(no_save, encoding="utf-8")
        self.assertIn("RP004_DAILY_LOOP_CONTRACT", _codes(vf.validate_single_flow_file(p_nosave), "ERROR"))
        p_nosave.unlink()

        store_no = VALID_BASE_FLOW.replace("store='是'", "store='否'")
        p_store_no = self.app_dir / "p_store_no.py"
        p_store_no.write_text(store_no, encoding="utf-8")
        self.assertIn("SAVE_MSG_STORE_DISABLED", _codes(vf.validate_single_flow_file(p_store_no), "ERROR"))
        p_store_no.unlink()

        no_shop_col = VALID_BASE_FLOW.replace(
            "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account}",
            "add_col = {'RPA日期': \"'\" + tem_date, 'RPA账号': account}",
        )
        p_noshop = self.app_dir / "p_noshop.py"
        p_noshop.write_text(no_shop_col, encoding="utf-8")
        self.assertIn("RP004_ADD_COL_REQUIRED_KEYS", _codes(vf.validate_single_flow_file(p_noshop), "ERROR"))
        p_noshop.unlink()

        dq004_bad = (
            "import os, datetime\n"
            "from zbot.zweb import zweb\n"
            "from zbot.by import GLV_Z, GLV_LOG\n"
            "from a8509353705923231744.tool.Tools import get_file_name\n"
            "from a8509353705923231744.create_folder import folder_create\n"
            "from a8509353705923231744.excel_module import add_excel_col\n"
            "from a8509353705923231744.data_module import data_storage\n"
            "from a8509353705923231744.message_module import deter_exe_msg, save_msg\n"
            "web = zweb()\n"
            "def start(start_date, end_date, account, shop_name, flow_name):\n"
            "    d = (datetime.date.today() - datetime.timedelta(days=1)).strftime('%Y-%m-%d')\n"
            "    tag = f'{account}-{shop_name}-{flow_name}-{d}'\n"
            "    if deter_exe_msg(glv=GLV_Z, sign=tag, uni_ident='是') == True:\n"
            "        return True\n"
            "    zdir = folder_create(directory=GLV_Z['_glv_directory'], date=d, data_platform='P', data_module='M')\n"
            "    fn = get_file_name(start_date=d, end_date=d, file_name=f'P-{flow_name}-{shop_name}.xlsx')\n"
            "    fp = os.path.join(zdir, fn)\n"
            "    web.get_current_page().downlaod(url='https://example.com/a', path=zdir, file_name=fn)\n"
            "    rc, gd = add_excel_col(file_path=fp, add_col={'RPA日期': \"'\" + d, '店铺名': shop_name}, glv=GLV_Z)\n"
            "    data_storage(glv=GLV_Z, file_path=fp, file_ident=f'{flow_name}_unique', table_row_sum=rc, table_head_data=gd)\n"
            "    save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=tag)\n"
            "    GLV_LOG.p().info('ok')\n"
            "    return True\n"
        )
        p_dq = self.app_dir / "p_dq.py"
        p_dq.write_text(dq004_bad, encoding="utf-8")
        self.assertIn("DQ004_IGNORED_DATE_PARAMS", _codes(vf.validate_single_flow_file(p_dq), "WARN"))
        p_dq.write_text("# 页面无时间筛选，忽略 start_date/end_date 固定取昨日累计快照\n" + dq004_bad, encoding="utf-8")
        self.assertEqual(vf.validate_single_flow_file(p_dq), [])
        p_dq.unlink()

        # 4) --mode project 对已挂载正式流的 RP004-I 逆序与手写 _openpyxl_add_excel_col 也能检出并纳入客户端门禁预判
        mounted_bad = VALID_BASE_FLOW.replace(
            "file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'",
            "file_name=f'示例平台-{shop_name}-{flow_name}.xlsx'",
        ).replace(
            "def start(",
            "def _openpyxl_add_excel_col(fp, ac):\n    return 1, []\n\ndef start(",
        )
        (self.app_dir / "p_demo.py").write_text(mounted_bad, encoding="utf-8")
        proj_diags = vf.validate_xinge_project(self.app_dir)
        proj_codes = _codes(proj_diags)
        self.assertIn("RP004_FILE_NAME_ORDER", proj_codes)
        self.assertIn("BYPASS_OFFICIAL_ADD_EXCEL_COL", proj_codes)
        self.assertFalse(vf._compute_client_gate_prediction(proj_diags)["predicted_pass"])


if __name__ == "__main__":
    unittest.main()
