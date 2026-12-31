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

    def test_dwm_nested_periods_and_multihop_dates(self):
        import textwrap
        prefix, body = VALID_BASE_FLOW.split("        execute_tag =", 1)
        for target in ("zd_start_date, zd_end_date", "[zd_start_date, zd_end_date]"):
            loop = (
                "        for loop_date_type in ('day', 'week', 'month'):\n"
                f"            {target} = generate_date_data_dwm(day_type=loop_date_type, stat_date=tem_date)\n"
                "            if zd_start_date:\n"
                "                first = zd_start_date.replace('-', '')\n"
                "            else:\n"
                "                first = zd_end_date\n"
                "            second = first\n"
                "            window = f'{second}~{zd_end_date}'\n"
            )
            original = "        execute_tag =" + body
            source = (
                "from a8509353705923231744.tools_module import generate_date_data_dwm\n"
                + prefix + loop + textwrap.indent(
                    original.partition("    return _zd_flow_result")[0].replace(
                        "-{flow_name}-{tem_date}'", "-{flow_name}-{loop_date_type}-{window}'"
                    ), "    "
                ) + "    return _zd_flow_result\n"
            )
            self.assertEqual(self._write_and_validate("periods.py", source), [])
            repeated = source.replace("{loop_date_type}-{window}", "{loop_date_type}-{window}-{tem_date}")
            self.assertIn("DWM_KEY_INCLUDES_ANCHOR_DAY", _codes(self._write_and_validate("periods.py", repeated), "WARN"))
            for period_key in ("日期类型", "日期粒度"):
                added = source.replace("'RPA日期':", f"'{period_key}': loop_date_type, 'RPA日期':")
                self.assertIn("ADD_COL_SCHEMA_DRIFT", _codes(self._write_and_validate("periods.py", added), "WARN"))
            for suffix in ("{loop_date_type}", "{account}"):
                broken = source.replace("{loop_date_type}-{window}", suffix)
                self.assertIn("DAILY_EXEC_TAG_MISSING_DATE", _codes(self._write_and_validate("periods.py", broken)))
            overwritten = source.replace("            execute_tag =", "            window = 'constant'\n            execute_tag =")
            self.assertIn("DAILY_EXEC_TAG_MISSING_DATE", _codes(self._write_and_validate("periods.py", overwritten)))
            no_save = source.replace("save_msg(glv=GLV_Z, content='操作成功',", "save_msg(glv=GLV_Z, state='失败',")
            self.assertIn("RP004_DAILY_LOOP_CONTRACT", _codes(self._write_and_validate("periods.py", no_save)))
        # 使用 datetime.timedelta 的分日循环同样需要日期键。
        simple = (
            "import datetime\n"
            "def start(start_date, end_date, account, shop_name, flow_name):\n"
            "    for n in range(3):\n"
            "        d = (start_date + datetime.timedelta(days=n)).strftime('%Y-%m-%d')\n"
            "        execute_tag = f'{account}-{shop_name}-{flow_name}'\n"
            "    return True\n"
        )
        self.assertIn("DAILY_EXEC_TAG_MISSING_DATE", _codes(self._write_and_validate("td.py", simple)))
        self.assertNotIn("DAILY_EXEC_TAG_MISSING_DATE", _codes(
            self._write_and_validate("td.py", simple.replace("{flow_name}'", "{flow_name}-{d}'"))
        ))

    def test_scope_imports_and_chained_logger_exceptions(self):
        for prefix in ("from unrelated import *\n", "def helper():\n    import datetime\n",
                       "if __name__ == '__main__':\n    import datetime\n"):
            snippet = prefix + "def start(a, b, c, d, e):\n    return datetime.date.today()\n"
            self.assertIn("PY001_UNIMPORTED_SYMBOL", _codes(self._write_and_validate("imports.py", snippet)))
        src = VALID_BASE_FLOW.replace("GLV_LOG.p().info(", "zbot.log.info(")
        self.assertIn("PY001_UNIMPORTED_SYMBOL", _codes(self._write_and_validate("imports.py", src)))
        self.assertNotIn("PY001_UNIMPORTED_SYMBOL", _codes(self._write_and_validate("imports.py", "import zbot.log\n" + src)))
        src_unimp = "def start(a,b,c,d,e):\n    return GLV_Z\n"
        self.assertIn("PY001_UNIMPORTED_SYMBOL", _codes(self._write_and_validate("imports.py", src_unimp)))
        src = "from zbot.by import *\ndef start(a,b,c,d,e):\n    return GLV_Z\n"
        self.assertNotIn("PY001_UNIMPORTED_SYMBOL", _codes(self._write_and_validate("imports.py", src)))
        for catch in ("Exception", "(ValueError, Exception)", "BaseException"):
            sample = VALID_BASE_FLOW.replace("    _zd_flow_result = True", (
                "    try:\n        _zd_flow_result = True\n"
                f"    except {catch} as exc:\n        GLV_LOG.p().error(str(exc))"
            ))
            self.assertIn("PY002_SILENT_EXCEPT", _codes(self._write_and_validate("log.py", sample), "ERROR"))
            for action in ("raise", "return False", "recover()"):
                safe = sample.replace("error(str(exc))", f"error(str(exc))\n        {action}")
                self.assertNotIn("PY002_SILENT_EXCEPT", _codes(self._write_and_validate("log.py", safe)))

    def test_file_and_storage_positional_contracts(self):
        source = VALID_BASE_FLOW.replace(
            "        zd_file_name = get_file_name(",
            "        clean_store_name = shop_name.strip()\n        flow_key = flow_name\n        zd_file_name = get_file_name(",
        ).replace("start_date=tem_date, end_date=tem_date, file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'",
                  "tem_date, tem_date, f'示例平台-{flow_key}-{clean_store_name}.xlsx'")
        self.assertEqual(self._write_and_validate("name.py", source), [])
        reversed_name = source.replace("{flow_key}-{clean_store_name}", "{clean_store_name}-{flow_key}")
        self.assertIn("RP004_FILE_NAME_ORDER", _codes(self._write_and_validate("name.py", reversed_name)))
        pre, rest = VALID_BASE_FLOW.split("        data_storage(", 1)
        post = rest[rest.index("        save_msg("):]
        args = ["GLV_Z", "''", "file_path", "flow_name", "'跳过'", "'否'", "[]", "zd_row_count", "zd_gauge_data"]
        for count in (6, 7, 8, 9):
            src = pre + "        data_storage(" + ", ".join(args[:count]) + ")\n" + post
            codes = _codes(self._write_and_validate("pair.py", src), "ERROR")
            self.assertEqual("RP004_ADD_COL_AND_STORAGE_PAIR" in codes, count < 9)

    def test_add_col_literal_unpack_subscript_and_duplicate_header(self):
        original = """add_col = {'RPA日期': "'" + tem_date, '店铺名': shop_name, 'RPA账号': account}"""
        valid = VALID_BASE_FLOW.replace(original, (
            "base_col = {}\n        base_col['店铺名'] = shop_name\n"
            "        if tem_date:\n            quoted = \"'\" + tem_date\n"
            "        else:\n            quoted = \"'\" + start_date\n"
            "        alias = quoted\n        add_col = {**base_col, 'RPA日期': alias}"
        ))
        self.assertEqual(self._write_and_validate("columns.py", valid), [])
        for bad in ("add_col = {}", "add_col = {}\n        add_col['RPA日期'] = \"'\" + tem_date",
                    "add_col = {'店铺名': shop_name}"):
            src = VALID_BASE_FLOW.replace(original, bad)
            self.assertIn("RP004_ADD_COL_REQUIRED_KEYS", _codes(self._write_and_validate("columns.py", src)))
        src = VALID_BASE_FLOW.replace(original, (
            "add_col = dict(店铺名=shop_name)\n        add_col.update({'RPA日期': \"'\" + tem_date})"
        ))
        self.assertEqual(self._write_and_validate("columns.py", src), [])
        book = "from openpyxl import Workbook\n" + valid.replace("        base_col = {}", (
            "        wb = Workbook()\n        ws = wb.active\n        headers = ['金额', '店铺名']\n"
            "        ws.append(headers)\n        ws['A1'].number_format = '@'\n        wb.save(file_path)\n"
            "        base_col = {}"
        ))
        self.assertIn("ADD_COL_DUPLICATE_HEADER", _codes(self._write_and_validate("columns.py", book), "WARN"))
        self.assertEqual(self._write_and_validate("columns.py", book.replace("'金额', '店铺名'", "'金额', '日期类型'")), [])

    def test_workbook_identity_default_sheet_and_ratio_field(self):
        src = "from openpyxl import Workbook\n" + VALID_BASE_FLOW.replace("        add_col = {", (
            "        wb = Workbook()\n        ws = wb.create_sheet('明细')\n"
            "        ws.append(['成交占比'])\n        ws['A1'].number_format = '@'\n"
            "        ws.append([item.get('memberPercent')])\n        cents = amount * 100\n"
            "        discard = [1]\n        discard.remove(1)\n        del item['temp']\n"
            "        wb.save(file_path)\n        add_col = {"
        ))
        warnings = _codes(self._write_and_validate("wb.py", src), "WARN")
        self.assertIn("UI_API_RAW_RATIO_UNFORMATTED", warnings)
        self.assertIn("MULTI_SHEET_SILENT_DROP", warnings)
        src = src.replace("item.get('memberPercent')", "format(item.get('memberPercent'), '.2%')")
        src = src.replace("        ws = wb.create_sheet", "        wb.remove(wb.active)\n        ws = wb.create_sheet")
        self.assertEqual(self._write_and_validate("wb.py", src), [])
        second = src.replace("        wb.save(file_path)", (
            "        wb.save(file_path)\n        other = Workbook()\n        del other['Sheet']\n"
            "        other.create_sheet('说明')\n        other.save('other.xlsx')"
        ))
        self.assertNotIn("MULTI_SHEET_SILENT_DROP", _codes(self._write_and_validate("wb.py", second)))
        self.assertIn("MULTI_SHEET_SILENT_DROP", _codes(
            self._write_and_validate("wb.py", second.replace("wb.remove(wb.active)", "pass"))
        ))

    def test_bounded_polling_session_and_logging_are_local_to_loop(self):
        import textwrap
        src = VALID_BASE_FLOW.replace("import time", "import time, requests")
        def check(loop, extra="", url="export_list"):
            code = (
                "session = requests.Session()\n" + loop + ":\n"
                "    time.sleep(1)\n    ts = int(time.time() * 1000)\n"
                f"    resp = session.get('https://example.com/{url}', timeout=30)\n"
                "    first = resp.json().get('datas')[0]\n"
                "    GLV_LOG.p().info('下载文件')\n" + extra
            )
            return self._write_and_validate("poll.py", src.replace("        add_col = {",
                textwrap.indent(code, "        ") + "\n        add_col = {"))
        for loop in ("for i in range(0, 180, 5)", "for i in range(120, 0, -5)", "for i in range(10)"):
            found = check(loop)
            self.assertNotIn("RP001_UNBOUNDED_POLL_LOOP", _codes(found))
            self.assertEqual(sum(d.code == "DQ002_BLIND_FIRST_TASK_MATCH" for d in found), 1)
        for loop in ("while True", "for i in range(0, 350, 2)"):
            self.assertIn("RP001_UNBOUNDED_POLL_LOOP", _codes(check(loop)))
        safe = check("while True", "    if time.monotonic() > deadline:\n        break\n", "page_list")
        self.assertNotIn("RP001_UNBOUNDED_POLL_LOOP", _codes(safe))
        self.assertNotIn("DQ002_BLIND_FIRST_TASK_MATCH", _codes(safe))
        match = check("for i in range(1, 30)", "    if first.get('id') == task_id:\n        break\n")
        self.assertNotIn("DQ002_BLIND_FIRST_TASK_MATCH", _codes(match))

    def test_per_call_cleanup_and_browser_close(self):
        src = VALID_BASE_FLOW.replace("        add_col = {", (
            "        try:\n            page.httpsend(url='https://example.com')\n"
            "        finally:\n            page.web_data.pop('data', None)\n"
            "            page.web_data.pop('data', None)\n"
            "        page.httpsend(url='https://example.com/second')\n"
            "        add_col = {"
        ))
        self.assertIn("HTTPSEND_MISSING_WEBDATA_POP", _codes(self._write_and_validate("clean.py", src)))
        src = src.replace("        page.httpsend(url='https://example.com/second')\n", "")
        self.assertNotIn("HTTPSEND_MISSING_WEBDATA_POP", _codes(self._write_and_validate("clean.py", src)))
        other = src.replace("page.web_data.", "other.web_data.")
        self.assertIn("HTTPSEND_MISSING_WEBDATA_POP", _codes(self._write_and_validate("clean.py", other)))
        bad = "from openpyxl import Workbook\n" + src.replace(
            "page = web.get_current_page()", "page = web.open('https://example.com')\n    wb = Workbook()\n    wb.close()"
        )
        self.assertIn("WEB_OPEN_WITHOUT_CLOSE", _codes(self._write_and_validate("clean.py", bad)))

    def test_single_flow_diagnostic_matrix(self):
        anchor = "    _zd_flow_result = True"
        self.assertEqual(self._write_and_validate("case.py", VALID_BASE_FLOW), [])
        cases = [
            ("YINGDAO_IMPORT_RESIDUE", "import xbot_visual\n", ""),
            ("YINGDAO_SYMBOL_RESIDUE", "", "xbot_visual.process.run()"),
            ("NESTED_PACK_IMPORT", "import a123.a456.foo\n", ""),
            ("PY008_DUP_FUNC_DEF", "def start(): pass\n", ""),
            ("EXCESSIVE_SINGLE_USE_HELPERS", "def _first(): pass\ndef _second(): pass\n", ""),
            ("EXCESSIVE_TOPLEVEL_CONSTANTS", "KEY_A = 1\nKEY_B = 2\nKEY_C = 3\n", ""),
            ("MODEL_ACCENT_OVER_TRY_EXCEPT", "", "try:\n        run()\n    except ValueError:\n        raise\n    " * 4),
            ("PY001_BAD_EXCEPT_NAME", "", "try:\n        run()\n    except ValueErroe:\n        raise"),
            ("PY006_COMPARE_STMT", "", "account == 'unused'"),
            ("ZBOT_WAIT_ELEMENT_BUG", "", "web.get_current_page().wait_element(path='//div', wait=1)"),
            ("REQUESTS_MISSING_TIMEOUT", "import requests\n", "requests.get('https://example.com')"),
            ("MT001_BACKSLASH_PATH_JOIN", "", r"path = f'{account}\\{shop_name}'"),
            ("HARDCODED_PRIVATE_KEY", "", "label = 'PRIVATE KEY'"),
            ("UNCOMMENTED_BASE65_PARAM", "", "param = 'BASE65:" + "X" * 30 + "'"),
            ("SC002_HARDCODED_CHROME_UA", "", "ua = 'Chrome/123.4.5.6'"),
            ("HARDCODED_TIMESTAMP", "", "url = '?ts___=1234567890'"),
            ("HARDCODED_TENANT_ID", "", "url = '?owner_co_id=123456'"),
        ]
        for code, header, statement in cases:
            with self.subTest(rule=code):
                src = header + VALID_BASE_FLOW.replace(anchor, anchor + "\n    " + statement)
                self.assertIn(code, _codes(self._write_and_validate("case.py", src)))
        for code, pattern, replacement in (
            ("FLOW_RETURNS_NONE", "return _zd_flow_result", "return None"),
            ("RP004_EXEC_TAG_ORDER", "{account}-{shop_name}-{flow_name}", "{shop_name}-{flow_name}-{account}"),
        ):
            src = VALID_BASE_FLOW.replace(pattern, replacement)
            self.assertIn(code, _codes(self._write_and_validate("case.py", src)))
        self.assertIn("FILE_NOT_FOUND", _codes(vf.validate_single_flow_file(self.tmp_dir / "missing.py")))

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
        self.assertFalse(payload_bad["client_review_gate"]["predicted_pass"])

    def test_dwm_missing_range_error_tuple_unpack_nesting_and_daily_upgrades(self):
        import textwrap

        prefix, body = VALID_BASE_FLOW.split("        execute_tag =", 1)
        tail = ("        execute_tag =" + body).partition("    return _zd_flow_result")[0]

        # 1) DWM 调用后 sign 只拼锚点日 {tem_date} 或 {dt}-{tem_date} 而漏拼周期起止区间 -> 必报 DAILY_EXEC_TAG_MISSING_DATE ERROR
        for bad_tag in ("-{flow_name}-{tem_date}'", "-{flow_name}-{dt}-{tem_date}'"):
            dwm_missing_range = (
                "from a8509353705923231744.tools_module import generate_date_data_dwm\n"
                + prefix
                + "        for dt, label in [('day', '日'), ('week', '周'), ('month', '月')]:\n"
                + "            _ = label\n"
                + "            p_start, p_end = generate_date_data_dwm(day_type=dt, stat_date=tem_date)\n"
                + textwrap.indent(tail.replace("-{flow_name}-{tem_date}'", bad_tag), "    ")
                + "    return _zd_flow_result\n"
            )
            diags_miss = self._write_and_validate("dwm_miss_range.py", dwm_missing_range)
            self.assertIn("DAILY_EXEC_TAG_MISSING_DATE", _codes(diags_miss, "ERROR"), diags_miss)
            self.assertTrue(
                any("generate_date_data_dwm" in d.message for d in diags_miss if d.code == "DAILY_EXEC_TAG_MISSING_DATE"),
                diags_miss,
            )
            self.assertNotIn("DWM_KEY_INCLUDES_ANCHOR_DAY", _codes(diags_miss))

        # 2) 元组解包 + 外层分天/内层周期 & 外层周期/内层分天两种嵌套顺序的 DWM_KEY_INCLUDES_ANCHOR_DAY 正反例
        outer_day_inner_dwm = (
            "from a8509353705923231744.tools_module import generate_date_data_dwm\n"
            + prefix
            + "        for dt, label in [('day', '日'), ('week', '周'), ('month', '月')]:\n"
            + "            _ = label\n"
            + "            p_start, p_end = generate_date_data_dwm(day_type=dt, stat_date=tem_date)\n"
            + textwrap.indent(
                tail.replace("-{flow_name}-{tem_date}'", "-{flow_name}-{dt}-{p_start}_{p_end}'"),
                "    ",
            )
            + "    return _zd_flow_result\n"
        )
        self.assertEqual(self._write_and_validate("dwm_outer_day_ok.py", outer_day_inner_dwm), [])
        outer_day_anchor_bad = outer_day_inner_dwm.replace("{p_start}_{p_end}'", "{p_start}_{p_end}-{tem_date}'")
        self.assertIn("DWM_KEY_INCLUDES_ANCHOR_DAY", _codes(self._write_and_validate("dwm_outer_day_bad.py", outer_day_anchor_bad), "WARN"))

        outer_dwm_inner_day = (
            "from a8509353705923231744.tools_module import generate_date_data_dwm\n"
            + VALID_BASE_FLOW.replace(
                "    for lp_day in range(days + 1):\n",
                "    for dt, label in [('day', '日'), ('week', '周'), ('month', '月')]:\n"
                "        _ = label\n"
                "        for lp_day in range(days + 1):\n",
            )
            .replace(
                "        tem_date = zbot.date.opt_increment_datetime(\n"
                "            date_str=start_date, duration=lp_day, type=DateOptType.ADD, mode=DateOptMode.DAY\n"
                "        )\n",
                "            tem_date = zbot.date.opt_increment_datetime(\n"
                "                date_str=start_date, duration=lp_day, type=DateOptType.ADD, mode=DateOptMode.DAY\n"
                "            )\n"
                "            p_start, p_end = generate_date_data_dwm(day_type=dt, stat_date=tem_date)\n",
            )
        )
        # 缩进内层分天体
        hdr, rest_after_dwm = outer_dwm_inner_day.split("p_start, p_end = generate_date_data_dwm(day_type=dt, stat_date=tem_date)\n", 1)
        body_part, ret_part = rest_after_dwm.split("    return _zd_flow_result", 1)
        outer_dwm_ok = (
            hdr
            + "p_start, p_end = generate_date_data_dwm(day_type=dt, stat_date=tem_date)\n"
            + textwrap.indent(body_part.replace("-{flow_name}-{tem_date}'", "-{flow_name}-{dt}-{p_start}_{p_end}'"), "    ")
            + "    return _zd_flow_result"
            + ret_part
        )
        self.assertEqual(self._write_and_validate("dwm_outer_period_ok.py", outer_dwm_ok), [])
        outer_dwm_anchor_bad = outer_dwm_ok.replace("{p_start}_{p_end}'", "{p_start}_{p_end}-{tem_date}'")
        self.assertIn("DWM_KEY_INCLUDES_ANCHOR_DAY", _codes(self._write_and_validate("dwm_outer_period_bad.py", outer_dwm_anchor_bad), "WARN"))
        outer_dwm_miss_bad = outer_dwm_ok.replace("{dt}-{p_start}_{p_end}'", "{dt}-{tem_date}'")
        self.assertIn("DAILY_EXEC_TAG_MISSING_DATE", _codes(self._write_and_validate("dwm_outer_period_miss.py", outer_dwm_miss_bad), "ERROR"))

        # 3) 循环前初始化 + 循环底更新（含 while 循环）+ execute_tag += 多步拼接 + 字典下标传播
        while_bottom_update = VALID_BASE_FLOW.replace(
            "    days = zbot.date.opt_difference_date(start_date, end_date)\n"
            "    for lp_day in range(days + 1):\n"
            "        tem_date = zbot.date.opt_increment_datetime(\n"
            "            date_str=start_date, duration=lp_day, type=DateOptType.ADD, mode=DateOptMode.DAY\n"
            "        )\n"
            "        execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'\n"
            "        if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是') == True:\n"
            "            continue",
            "    days = zbot.date.opt_difference_date(start_date, end_date)\n"
            "    _ = days\n"
            "    tem_date = start_date\n"
            "    while tem_date <= end_date:\n"
            "        ctx = {}\n"
            "        ctx['d'] = tem_date\n"
            "        execute_tag = f'{account}-{shop_name}'\n"
            "        execute_tag += f'-{flow_name}-{ctx[\"d\"]}'\n"
            "        if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是') == True:\n"
            "            tem_date = zbot.date.opt_increment_datetime(\n"
            "                date_str=tem_date, duration=1, type=DateOptType.ADD, mode=DateOptMode.DAY\n"
            "            )\n"
            "            continue",
        ).replace(
            "        GLV_LOG.p().info(f'{execute_tag}，处理完成，共 {zd_row_count} 行')\n",
            "        GLV_LOG.p().info(f'{execute_tag}，处理完成，共 {zd_row_count} 行')\n"
            "        tem_date = zbot.date.opt_increment_datetime(\n"
            "            date_str=tem_date, duration=1, type=DateOptType.ADD, mode=DateOptMode.DAY\n"
            "        )\n",
        )
        self.assertEqual(self._write_and_validate("while_bottom_ok.py", while_bottom_update), [])
        while_missing_date = while_bottom_update.replace("execute_tag += f'-{flow_name}-{ctx[\"d\"]}'", "execute_tag += f'-{flow_name}'")
        self.assertIn("DAILY_EXEC_TAG_MISSING_DATE", _codes(self._write_and_validate("while_bottom_bad.py", while_missing_date), "ERROR"))

    def test_py002_dead_local_traceback_and_optional_degrade_exemption(self):
        # 1) traceback.print_exc / format_exc 与死局部变量赋值不能绕过 PY002_SILENT_EXCEPT
        for snippet in (
            "    try:\n        _zd_flow_result = True\n    except Exception:\n        traceback.print_exc()",
            "    try:\n        _zd_flow_result = True\n    except Exception as exc:\n        err_msg = str(exc)\n        GLV_LOG.p().error(err_msg)",
            "    try:\n        _zd_flow_result = True\n    except Exception:\n        tb = traceback.format_exc()\n        GLV_LOG.p().error(tb)",
        ):
            src = "import traceback\n" + VALID_BASE_FLOW.replace("    _zd_flow_result = True", snippet)
            if "traceback." not in snippet:
                src = src.replace("import traceback\n", "")
            self.assertIn("PY002_SILENT_EXCEPT", _codes(self._write_and_validate("py002_bypass.py", src), "ERROR"), snippet)

        # 2) 外层存活变量赋值（含循环体内）、属性赋值、下标赋值仍视为有效恢复
        for snippet in (
            "    _zd_flow_result = True\n    try:\n        _ = 1\n    except Exception:\n        _zd_flow_result = False",
            "    state = {}\n    _zd_flow_result = True\n    try:\n        _ = 1\n    except Exception as exc:\n        state['err'] = str(exc)\n    _ = state",
            "    _zd_flow_result = True\n    has_err = False\n    for _i in range(2):\n        if has_err:\n            break\n        try:\n            _ = 1\n        except Exception:\n            has_err = True",
        ):
            src = VALID_BASE_FLOW.replace("    _zd_flow_result = True", snippet)
            self.assertNotIn("PY002_SILENT_EXCEPT", _codes(self._write_and_validate("py002_recover.py", src)), snippet)

        # 3) 小型非关键诊断 try（<=8 行且不含 data_storage/save_msg/add_excel_col）+ 明确降级日志词豁免；含核心入库或超长仍拦截
        small_degrade = VALID_BASE_FLOW.replace(
            "    _zd_flow_result = True",
            "    _zd_flow_result = True\n"
            "    try:\n"
            "        hint = page.url\n"
            "        GLV_LOG.p().info(f'diag={hint}')\n"
            "    except Exception as exc:\n"
            "        GLV_LOG.p().warning(f'可选诊断信息获取失败，跳过不影响主流程：{exc}')",
        )
        self.assertNotIn("PY002_SILENT_EXCEPT", _codes(self._write_and_validate("py002_degrade_ok.py", small_degrade)))

        critical_degrade = VALID_BASE_FLOW.replace(
            "        save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)",
            "        try:\n"
            "            save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)\n"
            "        except Exception as exc:\n"
            "            GLV_LOG.p().warning(f'保存失败跳过不影响：{exc}')",
        )
        self.assertIn("PY002_SILENT_EXCEPT", _codes(self._write_and_validate("py002_crit_bad.py", critical_degrade), "ERROR"))

    def test_workbook_diagnostics_enhancements(self):
        # 1) old = wb['Sheet']; wb.remove(old) 正确扣减页签计数，不误报 MULTI_SHEET_SILENT_DROP
        wb_old_rm = "from openpyxl import Workbook\n" + VALID_BASE_FLOW.replace(
            "        add_col = {",
            "        wb = Workbook()\n"
            "        old = wb['Sheet']\n"
            "        ws = wb.create_sheet('明细')\n"
            "        wb.remove(old)\n"
            "        cols = ['金额'] + ['数量']\n"
            "        for idx, col in enumerate(cols, 1):\n"
            "            c = ws.cell(row=1, column=idx, value=col)\n"
            "            c.number_format = '@'\n"
            "        ws.append(['店铺名', '100'])\n"
            "        out_path = file_path\n"
            "        wb.save(out_path)\n"
            "        add_col = {",
        )
        diags_ok = self._write_and_validate("wb_enh_ok.py", wb_old_rm)
        self.assertNotIn("MULTI_SHEET_SILENT_DROP", _codes(diags_ok))
        self.assertNotIn("ADD_COL_DUPLICATE_HEADER", _codes(diags_ok))

        # 2) 对照坏样本：删掉 wb.remove(old) -> 必报 MULTI_SHEET_SILENT_DROP；cols 含 '店铺名'（无 "head" 字样 + 列表拼接）-> 必报 ADD_COL_DUPLICATE_HEADER
        wb_no_rm = wb_old_rm.replace("        wb.remove(old)\n", "")
        self.assertIn("MULTI_SHEET_SILENT_DROP", _codes(self._write_and_validate("wb_enh_multi.py", wb_no_rm), "WARN"))
        wb_dup_hdr = wb_old_rm.replace("cols = ['金额'] + ['数量']", "cols = ['金额'] + ['店铺名']")
        self.assertIn("ADD_COL_DUPLICATE_HEADER", _codes(self._write_and_validate("wb_enh_dup.py", wb_dup_hdr), "WARN"))

    def test_helper_utility_role_auto_and_p2_rules(self):
        # 1) 工具后缀模块含 2 参 start_export(s, url) 在 --mode file (role='auto') 下按 utility 校验，不报 MISSING_START_FUNC / INVALID_START_SIGNATURE
        util_ok = (
            "import requests\n"
            "def start_export(s, url):\n"
            "    sess = s or requests.Session()\n"
            "    return sess.get(url, timeout=30)\n"
        )
        self.assertEqual(self._write_and_validate("demo_http.py", util_ok), [])
        self.assertEqual(self._write_and_validate("auth_signer.py", "def sign_payload(a, b):\n    return f'{a}:{b}'\n"), [])
        self.assertEqual(self._write_and_validate("erp_client.py", "def start_session(url):\n    return url\n"), [])

        # 工具模块通用代码质量照常严格检查（MT002 / PY001 / PY002 / SC002 / UNGUARDED_TOPLEVEL_CALL / HTTPSEND_MISSING_WEBDATA_POP）
        util_bad = (
            "import json\n"
            "def start_export(page, url):\n"
            "    ua = 'Chrome/124.0.0.0'\n"
            "    try:\n"
            "        _ = os.getcwd()\n"
            "    except Exception as exc:\n"
            "        GLV_LOG.p().error(str(exc))\n"
            "    return page.httpsend(method='GET', url=url, headers={'User-Agent': ua}, timeout=30)\n"
            "start_export(None, 'https://example.com')\n"
        )
        util_bad_diags = self._write_and_validate("demo_api.py", util_bad)
        util_bad_codes = _codes(util_bad_diags, "ERROR")
        self.assertNotIn("MISSING_START_FUNC", util_bad_codes)
        self.assertNotIn("INVALID_START_SIGNATURE", util_bad_codes)
        self.assertTrue(
            {"MT002_UNUSED_TOP_IMPORT", "PY001_UNIMPORTED_SYMBOL", "PY002_SILENT_EXCEPT",
             "SC002_HARDCODED_CHROME_UA", "UNGUARDED_TOPLEVEL_CALL"} <= util_bad_codes,
            util_bad_codes,
        )
        self.assertIn("HTTPSEND_MISSING_WEBDATA_POP", _codes(util_bad_diags, "WARN"))
        # 非工具后缀的普通业务文件缺 start 仍报 MISSING_START_FUNC
        self.assertIn("MISSING_START_FUNC", _codes(self._write_and_validate("my_flow.py", "def helper(x):\n    return x\n"), "ERROR"))

        # 2) Null byte 容错（Python 3.8~3.11 ast.parse ValueError -> SYNTAX_ERROR 不崩溃）
        nul_file = self.tmp_dir / "has_nul.py"
        nul_file.write_bytes(b"x = 1\n\x00")
        nul_diags = vf.validate_single_flow_file(nul_file)
        self.assertIn("SYNTAX_ERROR", _codes(nul_diags, "ERROR"))
        self.assertFalse(vf._compute_client_gate_prediction(nul_diags)["predicted_pass"])

        # 3) PY001：推导式子作用域不泄漏到外层 + zbot.text / zbot.logging / zbot.win 检查
        comp_leak = (
            "def start(a, b, c, d, e):\n"
            "    xs = [json for json in ['1', '2']]\n"
            "    return json.dumps(xs)\n"
        )
        self.assertIn("PY001_UNIMPORTED_SYMBOL", _codes(self._write_and_validate("comp_leak.py", comp_leak), "ERROR"))
        for submod in ("text", "logging", "win"):
            z_bad = f"import zbot.date\ndef start(a, b, c, d, e):\n    return zbot.{submod}\n"
            self.assertIn("PY001_UNIMPORTED_SYMBOL", _codes(self._write_and_validate(f"z_{submod}.py", z_bad), "ERROR"))
            z_ok = f"import zbot.date\nimport zbot.{submod}\ndef start(a, b, c, d, e):\n    return zbot.{submod}\n"
            self.assertNotIn("PY001_UNIMPORTED_SYMBOL", _codes(self._write_and_validate(f"z_{submod}_ok.py", z_ok)))

        # 4) session_vars：识别 Session() 与 with requests.Session() as s / with Session() as s
        for hdr, body_req in (
            ("from requests import Session\n", "    s = Session()\n    _ = s.get('https://example.com')"),
            ("import requests\n", "    with requests.Session() as s:\n        _ = s.post('https://example.com')"),
            ("from requests import Session\n", "    with Session() as s:\n        _ = s.get('https://example.com')"),
        ):
            s_bad = hdr + VALID_BASE_FLOW.replace("    _zd_flow_result = True", "    _zd_flow_result = True\n" + body_req)
            self.assertIn("REQUESTS_MISSING_TIMEOUT", _codes(self._write_and_validate("sess_bad.py", s_bad), "WARN"), body_req)
            s_ok = s_bad.replace("'https://example.com')", "'https://example.com', timeout=30)")
            self.assertNotIn("REQUESTS_MISSING_TIMEOUT", _codes(self._write_and_validate("sess_ok.py", s_ok)), body_req)

        # 5) RP001 退出分析纳入 if.orelse + DQ002 认可过滤推导式 / filter() / .startswith() 过滤后取 [0]
        poll_base = VALID_BASE_FLOW.replace("import time", "import time, requests")
        rp001_orelse_ok = poll_base.replace(
            "        add_col = {",
            "        retry = 0\n"
            "        while True:\n"
            "            time.sleep(1)\n"
            "            resp = requests.get('https://example.com/export_list', timeout=30)\n"
            "            matched = [x for x in resp.json().get('datas', []) if str(x.get('fileName', '')).startswith('示例')]\n"
            "            if matched:\n"
            "                _ = matched[0]\n"
            "                break\n"
            "            if retry < 20:\n"
            "                retry += 1\n"
            "            else:\n"
            "                break\n"
            "        add_col = {",
        )
        rp001_codes = _codes(self._write_and_validate("rp001_orelse_ok.py", rp001_orelse_ok))
        self.assertNotIn("RP001_UNBOUNDED_POLL_LOOP", rp001_codes)
        self.assertNotIn("DQ002_BLIND_FIRST_TASK_MATCH", rp001_codes)

        dq002_filter_ok = rp001_orelse_ok.replace(
            "matched = [x for x in resp.json().get('datas', []) if str(x.get('fileName', '')).startswith('示例')]",
            "matched = list(filter(lambda x: x.get('status') == 1, resp.json().get('datas', [])))",
        )
        self.assertNotIn("DQ002_BLIND_FIRST_TASK_MATCH", _codes(self._write_and_validate("dq002_filter_ok.py", dq002_filter_ok)))

        # 对照坏样本：盲取 datas[0] 仅查 url.startswith('http') 仍须报 DQ002
        dq002_url_bad = rp001_orelse_ok.replace(
            "            matched = [x for x in resp.json().get('datas', []) if str(x.get('fileName', '')).startswith('示例')]\n"
            "            if matched:\n"
            "                _ = matched[0]\n"
            "                break\n",
            "            first = resp.json().get('datas')[0]\n"
            "            if str(first.get('url', '')).startswith('http'):\n"
            "                break\n",
        )
        self.assertIn("DQ002_BLIND_FIRST_TASK_MATCH", _codes(self._write_and_validate("dq002_url_bad.py", dq002_url_bad), "WARN"))

        # 6) DQ004 支持模块/函数 docstring 说明无周期累计快照或固定滑窗
        dq004_doc = (
            "\"\"\"页面无时间筛选，固定取昨日累计快照。\"\"\"\n"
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
        self.assertNotIn("DQ004_IGNORED_DATE_PARAMS", _codes(self._write_and_validate("dq004_doc_ok.py", dq004_doc)))
        dq004_nodoc = dq004_doc.replace('"""页面无时间筛选，固定取昨日累计快照。"""\n', "")
        self.assertIn("DQ004_IGNORED_DATE_PARAMS", _codes(self._write_and_validate("dq004_nodoc_bad.py", dq004_nodoc), "WARN"))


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

    def _dispatch_code(self, suffix="", fail_alert=""):
        return (
            "import p_demo\n"
            "from zbot.by import GLV_Z\n"
            "from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg\n"
            "def start(account, shop_name, data_range, app_process):\n"
            "    start_date = end_date = 'd'\n"
            "    shop_unique_tag = f'{account}-{shop_name}'\n"
            "    r = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='报表A')\n"
            "    key = r['zd_opt_key']\n"
            "    if not r['zd_opt_result']:\n"
            "        ok = p_demo.start(start_date, end_date, account, shop_name, key)\n"
            "        if ok == True:\n"
            "            save_msg(glv=GLV_Z, store='是', sign=f'{shop_unique_tag}-{key}')\n"
            + fail_alert + suffix +
            "    return True\n"
        )

    def test_fail_alert_does_not_replace_success_and_nested_dispatch_boundary(self):
        import textwrap
        unit = "    r =" + self._dispatch_code().split("    r =", 1)[1].split("    return True")[0]
        unit_b = textwrap.indent(unit.replace("报表A", "报表B"), "    ")
        for alert in ("save_msg(glv=GLV_Z, store='否', send='是', state='失败', content='failed')",
                      "save_msg(GLV_Z, 'failed', '是', '否', '失败')"):
            fail = f"        else:\n            {alert}\n"
            for head, tail in [("if data_range == '全部':", ""), ("try:", "    finally:\n        pass\n")]:
                with self.subTest(head=head, alert=alert):
                    self._write_start_execute(self._dispatch_code("    " + head + "\n" + unit_b + tail, fail))
                    ds = vf.validate_xinge_project(self.app_dir)
                    self.assertEqual([d for d in ds if d.level == "ERROR" or d.code == "SAVE_MSG_STORE_DISABLED"], [])
            no_success = self._dispatch_code(fail_alert=fail).replace(
                "save_msg(glv=GLV_Z, store='是', sign=f'{shop_unique_tag}-{key}')", "pass"
            )
            self._write_start_execute(no_success)
            self.assertIn("IDEMPOTENCY_MISSING_SAVE_MSG", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))
        for naked in ("    p_demo.start(start_date, end_date, account, shop_name, key)\n",
                      "    if p_demo.start(start_date, end_date, account, shop_name, key) == True:\n        pass\n",
                      "    if data_range == '全部':\n        p_demo.start(start_date, end_date, account, shop_name, key)\n"):
            self._write_start_execute(self._dispatch_code(naked))
            self.assertIn("UNGUARDED_FLOW_DISPATCH", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))

    def test_project_strict_selection_cli_and_legacy_compatibility(self):
        self._write_start_execute(self._dispatch_code())
        bad = VALID_BASE_FLOW.replace("import os", "import random\nimport os").replace(
            """'RPA日期': "'" + tem_date""", "'RPA日期': tem_date"
        )
        for name in ("p_demo.py", "p_sibling.py"):
            (self.app_dir / name).write_text(bad, encoding="utf-8")
        def run(*extra):
            process = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "validate_xinge_flow.py"),
                 "--mode", "project", "--xinge", str(self.app_dir), "--json", *extra],
                capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(process.stderr, "")
            payload = json.loads(process.stdout)
            self.assertEqual(process.returncode, int(payload["error_count"] > 0))
            return payload
        self.assertTrue(run()["passed"])
        flags = {"MT002_UNUSED_TOP_IMPORT", "RPA_DATE_MISSING_QUOTE"}
        for extra, expected in [
            (["--strict-files", "p_demo.py"], {"p_demo.py"}),
            (["--strict-files", "p_demo.py,p_sibling.py"], {"p_demo.py", "p_sibling.py"}),
            (["--strict-files", str(self.app_dir / "p_demo.py"), "--strict-files", "p_sibling.py"], {"p_demo.py", "p_sibling.py"}),
        ]:
            payload = run(*extra)
            self.assertFalse(payload["passed"])
            self.assertEqual({Path(p).name for p in payload["requested_strict_files"]}, expected)
            for code in flags:
                self.assertEqual({Path(d["file"]).name for d in payload["diagnostics"]
                                  if d["code"] == code and d["level"] == "ERROR"}, expected)
        (self.app_dir / "utility.py").write_text("def utility(): pass\n", encoding="utf-8")
        for name in ("not_found.py", "main.py", "../test_other.py", "utility.py", "p_demo.py,"):
            self.assertIn("INVALID_STRICT_FILE", _codes(vf.validate_xinge_project(self.app_dir, strict_files=[name]), "ERROR"))
        p = self.app_dir / "p_demo.py"
        p.write_text(VALID_BASE_FLOW.replace("    return _zd_flow_result", ""), encoding="utf-8")
        self.assertIn("FLOW_IMPLICIT_NONE_RETURN", _codes(vf.validate_xinge_project(self.app_dir), "WARN"))
        self.assertIn("FLOW_IMPLICIT_NONE_RETURN", _codes(vf.validate_xinge_project(self.app_dir, ["p_demo.py"]), "ERROR"))
        self._write_start_execute(self._dispatch_code().replace("if ok == True:", "if data_range:"))
        self.assertNotIn("FLOW_IMPLICIT_NONE_RETURN", _codes(vf.validate_xinge_project(self.app_dir)))

    def test_strict_flow_entry_takes_precedence_over_helper_suffix(self):
        self._write_start_execute(self._dispatch_code().replace("p_demo", "report_http"))
        path = self.app_dir / "report_http.py"
        path.write_text(VALID_BASE_FLOW.replace("import os", "import random\nimport os"), encoding="utf-8")
        strict = vf.validate_xinge_project(self.app_dir, [path.name])
        self.assertIn("MT002_UNUSED_TOP_IMPORT", _codes(strict, "ERROR"))
        self.assertNotIn("IDEMPOTENCY_MISSING_FLOW_CALL", _codes(strict))
        self.assertNotIn("MT002_UNUSED_TOP_IMPORT", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))
        # 对照坏样本：移除调度调用后应触发 IDEMPOTENCY_MISSING_FLOW_CALL
        self._write_start_execute(
            self._dispatch_code().replace("p_demo.start(start_date, end_date, account, shop_name, key)", "True")
        )
        self.assertIn("IDEMPOTENCY_MISSING_FLOW_CALL", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))

    def test_encoding_diagnostics_and_per_run_cache(self):
        from unittest import mock
        self._write_start_execute(self._dispatch_code())
        (self.app_dir / "global_data.py").write_text(
            VALID_GLOBAL_DATA_PY.replace("import zbot.log", "from zbot.log import init_log as setup").replace(
                "zbot.log.init_log(pm", "setup(pm"), encoding="utf-8"
        )
        with mock.patch.object(vf, "_parse_ast_quiet", wraps=vf._parse_ast_quiet) as parse:
            ds = vf.validate_xinge_project(self.app_dir)
            self.assertNotIn("RP002_MAIN_CONTRACT", _codes(ds))
            files = [c.kwargs["filename"] for c in parse.call_args_list]
            self.assertEqual(len(files), len(set(files)))
        # 对照坏样本：global_data.py 缺失日志初始化应触发 RP002_MAIN_CONTRACT
        (self.app_dir / "global_data.py").write_text("def config(pm=None):\n    pass\n", encoding="utf-8")
        self.assertIn("RP002_MAIN_CONTRACT", _codes(vf.validate_xinge_project(self.app_dir), "WARN"))
        (self.app_dir / "global_data.py").write_text(VALID_GLOBAL_DATA_PY, encoding="utf-8")
        (self.app_dir / "gbk_declared.py").write_bytes("# coding: gbk\n# 中文\n".encode("gbk"))
        self.assertNotIn("READ_ERROR", _codes(vf.validate_xinge_project(self.app_dir)))
        paths = ["start_execute.py", "main.py", "global_data.py", "other.py"]
        for name in paths:
            (self.app_dir / name).write_bytes("# 中文测试\n".encode("gbk"))
        diagnostics = vf.validate_xinge_project(self.app_dir)
        self.assertEqual({Path(d.file).name for d in diagnostics if d.code == "READ_ERROR"}, set(paths))
        self.assertTrue(all(d.level == "ERROR" for d in diagnostics if d.code == "READ_ERROR"))
        (self.app_dir / "p_demo.py").write_bytes(b"def invalid(:")
        self.assertIn("SYNTAX_ERROR", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))

    def test_damaged_manifests_module_presence_and_helper_credentials(self):
        self._write_start_execute(self._dispatch_code())
        tools = self.app_dir / "_tools.json"
        tools.write_text("{", encoding="utf-8")
        self.assertIn("INVALID_TOOLS_JSON", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))
        tools.write_text('[{"id":"8509353705923231744","currentVersion":"1"}]', encoding="utf-8")
        folder = self.app_dir / "a8509353705923231744"
        folder.mkdir()
        # 空目录或仅含空壳 __init__.py / _lib.py 应按 MISSING_LOCAL_PACK_DIR 拦截
        self.assertIn("MISSING_LOCAL_PACK_DIR", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))
        (folder / "_lib.py").write_text("requests==2.31.0\n", encoding="utf-8")
        (folder / "__init__.py").write_text("# empty shell\npass\n", encoding="utf-8")
        self.assertIn("MISSING_LOCAL_PACK_DIR", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))
        # 落盘至少一个真实模块后，未补齐的其他子模块报 MISSING_LOCAL_PACK_MODULE，且不得泄露内部 .: 分隔符
        (folder / "param_module.py").write_text("def paramItal(**kw):\n    return kw\n", encoding="utf-8")
        missing_mod_diags = vf.validate_xinge_project(self.app_dir)
        self.assertIn("MISSING_LOCAL_PACK_MODULE", _codes(missing_mod_diags, "ERROR"))
        self.assertNotIn("MISSING_LOCAL_PACK_DIR", _codes(missing_mod_diags))
        mod_msgs = [d.message for d in missing_mod_diags if d.code == "MISSING_LOCAL_PACK_MODULE"]
        self.assertTrue(any("a8509353705923231744.tool.Tools" in m for m in mod_msgs), mod_msgs)
        self.assertFalse(any(".:" in m for m in mod_msgs), mod_msgs)
        for name in ("param_module", "tool/Tools", "create_folder", "excel_module", "message_module", "data_module"):
            path = folder / (name + ".py")
            path.parent.mkdir(exist_ok=True)
            path.write_text("pass", encoding="utf-8")
        helper = self.app_dir / "helper.py"
        helper.write_text("password = 'input[type=password]'\n", encoding="utf-8")
        self.assertEqual(vf.validate_xinge_project(self.app_dir), [])
        helper.write_text("password = 'abcdefgh12345'\n", encoding="utf-8")
        ds = vf.validate_xinge_project(self.app_dir)
        self.assertIn("SC001_HARDCODED_CREDENTIAL", _codes(ds, "WARN"))
        self.assertNotIn("abcdefgh12345", str(ds))

    def test_dispatch_diagnostic_matrix(self):
        self.assertIn("DIR_NOT_FOUND", _codes(vf.validate_xinge_project(self.app_dir / "gone"), "ERROR"))
        self.assertIn("MISSING_START_EXECUTE", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))
        self._write_start_execute(self._dispatch_code())
        self.assertEqual(_codes(vf.validate_xinge_project(self.app_dir), "ERROR"), set())
        sign = ", sign=f'{shop_unique_tag}-{key}'"
        for code, old, new in (
            ("IDEMPOTENCY_SIGN_MISMATCH", sign, ", sign='other'"),
            ("SAVE_MSG_MISSING_SIGN", sign, ""),
            ("FLOW_KEY_ARG_MISMATCH", "shop_name, key)", "shop_name, '报表B')"),
            ("CALL_SIGNATURE_MISMATCH", "shop_name, key)", "shop_name, key, 1)"),
            ("MISSING_IMPORTED_MODULE", "import p_demo", "import p_demo, missing_flow_unit"),
            ("MISSING_TARGET_FUNC", "p_demo.start(", "p_demo.collect("),
            ("MISSING_START_FUNC", "p_demo.start(", "p_demo.collect("),
            ("IDEMPOTENCY_MISSING_FLOW_CALL", "p_demo.start(start_date, end_date, account, shop_name, key)", "True"),
        ):
            with self.subTest(rule=code):
                self._write_start_execute(self._dispatch_code().replace(old, new))
                self.assertIn(code, _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))
        self._write_start_execute(self._dispatch_code())
        for name in ("unused_temp.py", "unused.py", "test_demo.py"):
            (self.app_dir / name).write_text("pass" if name.startswith("test") else VALID_BASE_FLOW, encoding="utf-8")
        warnings = _codes(vf.validate_xinge_project(self.app_dir), "WARN")
        self.assertTrue({"UNCLEANED_TEMP_FLOW", "UNMOUNTED_BUSINESS_FLOW", "UNMOUNTED_TEST_SCRIPT"} <= warnings)
        self._write_start_execute(self._dispatch_code().replace("p_demo", "unused_temp"))
        self.assertIn("CALLED_TEMP_MODULE", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))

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
        schema_diags = vf.validate_xinge_project(self.app_dir)
        self.assertEqual([d for d in schema_diags if d.level == "ERROR"], [])
        self.assertIn("ADD_COL_SCHEMA_DRIFT", _codes(schema_diags, "WARN"))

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
        # 1) 纯离线无 _tools.json 备份目录：缺物理包触发 MISSING_LOCAL_PACK_DIR WARN
        (self.app_dir / "p_need_pack.py").write_text(VALID_BASE_FLOW, encoding="utf-8")
        diags = vf.validate_xinge_project(self.app_dir)
        self.assertIn("MISSING_LOCAL_PACK_DIR", _codes(diags, "WARN"))
        self.assertNotIn("MISSING_LOCAL_PACK_DIR", _codes(diags, "ERROR"))

        # 2) 真实信鸽项目（存在 _tools.json，例如新建空白项目的 []）：缺物理包必须报 ERROR 硬阻断！
        (self.app_dir / "_tools.json").write_text("[]", encoding="utf-8")
        diags_real = vf.validate_xinge_project(self.app_dir)
        self.assertIn("MISSING_LOCAL_PACK_DIR", _codes(diags_real, "ERROR"))

        # 3) 空目录 / 仅含空壳文件仍报 MISSING_LOCAL_PACK_DIR；落盘真实模块但未在 _tools.json 登记 -> 报 UNREGISTERED_PACK_IN_TOOLS_JSON ERROR
        pack_dir = self.app_dir / "a8509353705923231744"
        pack_dir.mkdir()
        (pack_dir / "_lib.py").write_text("openpyxl\n", encoding="utf-8")
        (pack_dir / "__init__.py").write_text("", encoding="utf-8")
        self.assertIn("MISSING_LOCAL_PACK_DIR", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))

        for name in ("param_module", "tool/Tools", "create_folder", "excel_module", "message_module", "data_module"):
            p_mod = pack_dir / (name + ".py")
            p_mod.parent.mkdir(exist_ok=True)
            p_mod.write_text("def _ok():\n    return 1\n", encoding="utf-8")
        diags_unreg = vf.validate_xinge_project(self.app_dir)
        self.assertNotIn("MISSING_LOCAL_PACK_DIR", _codes(diags_unreg))
        self.assertIn("UNREGISTERED_PACK_IN_TOOLS_JSON", _codes(diags_unreg, "ERROR"))

        # 4) 成对补齐物理包与 _tools.json 登记后彻底清零
        (self.app_dir / "_tools.json").write_text('[{"id": "8509353705923231744", "name": "纵道基础流程指令集"}]', encoding="utf-8")
        diags2 = vf.validate_xinge_project(self.app_dir)
        self.assertNotIn("MISSING_LOCAL_PACK_DIR", _codes(diags2))
        self.assertNotIn("MISSING_LOCAL_PACK_MODULE", _codes(diags2))
        self.assertNotIn("UNREGISTERED_PACK_IN_TOOLS_JSON", _codes(diags2))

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

    def test_official_checklist_gaps_sc001_sc002_rp001_dq002_dq005_rp003_rp004(self) -> None:
        # 1) --mode file 直接单审三大框架文件：自动跳过业务流规则，专项校验 RP002-B (GLV_Z) 与 RP003-B (account-shop_name 顺序)
        se_valid = (
            "from zbot.by import GLV_Z\n"
            "from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg\n"
            "import p_demo\n"
            "def start(account='', shop_name='', data_range='全部', app_process=''):\n"
            "    start_date = GLV_Z['_glv_E_开始日期']\n"
            "    end_date = GLV_Z['_glv_E_结束日期']\n"
            "    shop_unique_tag = f'{account}-{shop_name}'\n"
            "    r = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='示例报表')\n"
            "    k = r['zd_opt_key']\n"
            "    if r['zd_opt_result'] == False:\n"
            "        if p_demo.start(start_date, end_date, account, shop_name, k) == True:\n"
            "            save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{k}')\n"
            "    return True\n"
        )
        self._write_start_execute(se_valid)
        self.assertEqual(vf.validate_single_flow_file(self.app_dir / "main.py"), [])
        self.assertEqual(vf.validate_single_flow_file(self.app_dir / "global_data.py"), [])
        self.assertEqual(vf.validate_single_flow_file(self.app_dir / "start_execute.py"), [])

        bad_main = (self.app_dir / "main.py").read_text(encoding="utf-8").replace(
            "glv=GLV_Z",
            "glv={}",
        )
        (self.app_dir / "main.py").write_text(bad_main, encoding="utf-8")
        self.assertIn("RP002_MAIN_CONTRACT", _codes(vf.validate_single_flow_file(self.app_dir / "main.py"), "WARN"))

        bad_se = (self.app_dir / "start_execute.py").read_text(encoding="utf-8").replace(
            "shop_unique_tag = f'{account}-{shop_name}'",
            "shop_unique_tag = f'{shop_name}-{account}'",
        )
        (self.app_dir / "start_execute.py").write_text(bad_se, encoding="utf-8")
        self.assertIn("RP003_SHOP_UNIQUE_TAG", _codes(vf.validate_single_flow_file(self.app_dir / "start_execute.py"), "WARN"))

        # 2) RP004-A 标准 5 参数名 + RP004-I 局部变量文件名追踪与缺失占位符 ERROR
        bad_param_flow = VALID_BASE_FLOW.replace(
            "def start(start_date, end_date, account, shop_name, flow_name):",
            "def start(begin_date, end_date, account, shop_name, flow_name):",
        ).replace(
            "days = zbot.date.opt_difference_date(start_date, end_date)",
            "days = zbot.date.opt_difference_date(begin_date, end_date)",
        ).replace(
            "date_str=start_date,",
            "date_str=begin_date,",
        )
        p_rp004a = self.app_dir / "p_rp004a.py"
        p_rp004a.write_text(bad_param_flow, encoding="utf-8")
        self.assertIn("RP004_ENTRY_PARAM_NAMES", _codes(vf.validate_single_flow_file(p_rp004a), "ERROR"))

        local_fn_ok = VALID_BASE_FLOW.replace(
            "        zd_file_name = get_file_name(\n"
            "            start_date=tem_date, end_date=tem_date, file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'\n"
            "        )",
            "        raw_fname = f'示例平台-{flow_name}-{shop_name}.xlsx'\n"
            "        zd_file_name = get_file_name(start_date=tem_date, end_date=tem_date, file_name=raw_fname)",
        )
        self.assertIn("raw_fname", local_fn_ok)
        p_rp004a.write_text(local_fn_ok, encoding="utf-8")
        self.assertEqual(vf.validate_single_flow_file(p_rp004a), [])

        missing_placeholder = VALID_BASE_FLOW.replace(
            "file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'",
            "file_name=f'示例平台-{shop_name}.xlsx'",
        )
        p_rp004a.write_text(missing_placeholder, encoding="utf-8")
        self.assertIn("RP004_FILE_NAME_ORDER", _codes(vf.validate_single_flow_file(p_rp004a), "ERROR"))
        p_rp004a.unlink()

        # 3) RP004-F / RP004-H：generate_date_data_dwm 白名单豁免 + 范围下载跳过 D/E/F/G
        dwm_flow = VALID_BASE_FLOW.replace(
            "from a8509353705923231744.tool.Tools import get_file_name",
            "from a8509353705923231744.tool.Tools import get_file_name\nfrom a8509353705923231744.tools_module import generate_date_data_dwm",
        ).replace(
            "execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'",
            "loop_date_type = 'week'\n"
            "        zd_start_date, zd_end_date = generate_date_data_dwm(day_type=loop_date_type, stat_date=tem_date)\n"
            "        execute_tag = f'{account}-{shop_name}-{flow_name}-{loop_date_type}-{zd_start_date}~{zd_end_date}'",
        )
        p_dwm = self.app_dir / "p_dwm.py"
        p_dwm.write_text(dwm_flow, encoding="utf-8")
        self.assertEqual(vf.validate_single_flow_file(p_dwm), [])
        p_dwm.unlink()

        # 4) SC001（明文密码/Token）+ SC002（硬编码业务日期 / __VIEWSTATE）+ DQ005（.replace 丢弃返回值 vs os.replace 放行）
        fake_jwt = "Bea" + "rer eyJ" + ("a" * 24) + ".eyJ" + ("b" * 24) + "." + ("c" * 16)
        sc_dq_flow = VALID_BASE_FLOW.replace(
            "GLV_LOG.p().info(f'{execute_tag}，处理完成，共 {zd_row_count} 行')",
            f"headers = {{'Authorization': '{fake_jwt}', '__VIEWSTATE': '{'V' * 24}'}}\n"
            f"        fixed_dt = '2026-03-01'\n"
            f"        tem_date.replace('-', '/')\n"
            f"        os.replace(file_path, file_path)\n"
            f"        GLV_LOG.p().info(f'{{execute_tag}}，{{headers}}，{{fixed_dt}}，{{zd_row_count}}')",
        )
        self.assertIn("__VIEWSTATE", sc_dq_flow)
        p_sc = self.app_dir / "p_sc.py"
        p_sc.write_text(sc_dq_flow, encoding="utf-8")
        sc_diags = vf.validate_single_flow_file(p_sc)
        self.assertIn("SC001_HARDCODED_CREDENTIAL", _codes(sc_diags, "ERROR"))
        self.assertIn("DQ005_DISCARDED_STR_REPLACE", _codes(sc_diags, "ERROR"))
        self.assertIn("SC002_HARDCODED_VOLATILE_CONST", _codes(sc_diags, "WARN"))
        # os.replace 不得误报 DQ005（仅 1 条 DQ005）
        self.assertEqual([d.code for d in sc_diags].count("DQ005_DISCARDED_STR_REPLACE"), 1)
        p_sc.unlink()

        # 5) RP001（无界 while True 轮询 vs 正常 page_num += 1 分页放行）& DQ002（异步导出盲取 datas[0]）
        poll_bad = (
            "import os, time, requests\n"
            "import zbot.date\n"
            "from zbot.by import GLV_Z, GLV_LOG, DateOptType, DateOptMode\n"
            "from a8509353705923231744.tool.Tools import get_file_name\n"
            "from a8509353705923231744.create_folder import folder_create\n"
            "from a8509353705923231744.excel_module import add_excel_col\n"
            "from a8509353705923231744.data_module import data_storage\n"
            "from a8509353705923231744.message_module import deter_exe_msg, save_msg\n"
            "def start(start_date, end_date, account, shop_name, flow_name):\n"
            "    zdir = folder_create(directory=GLV_Z['_glv_directory'], date=end_date, data_platform='P', data_module='M')\n"
            "    days = zbot.date.opt_difference_date(start_date, end_date)\n"
            "    for lp in range(days + 1):\n"
            "        tem_date = zbot.date.opt_increment_datetime(date_str=start_date, duration=lp, type=DateOptType.ADD, mode=DateOptMode.DAY)\n"
            "        execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'\n"
            "        if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是') == True:\n"
            "            continue\n"
            "        fn = get_file_name(start_date=tem_date, end_date=tem_date, file_name=f'P-{flow_name}-{shop_name}.xlsx')\n"
            "        fp = os.path.join(zdir, fn)\n"
            "        while True:\n"
            "            time.sleep(3)\n"
            "            r = requests.get('https://example.com/api/export_list', timeout=30)\n"
            "            first_item = r.json().get('datas')[0]\n"
            "            if first_item.get('url'):\n"
            "                GLV_LOG.p().info(str(first_item)[:100])\n"
            "                break\n"
            "        rc, gd = add_excel_col(file_path=fp, add_col={'RPA日期': \"'\" + tem_date, '店铺名': shop_name}, glv=GLV_Z)\n"
            "        data_storage(glv=GLV_Z, file_path=fp, file_ident=f'{flow_name}_unique', table_row_sum=rc, table_head_data=gd)\n"
            "        save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)\n"
            "    return True\n"
        )
        p_poll = self.app_dir / "p_poll.py"
        p_poll.write_text(poll_bad, encoding="utf-8")
        poll_warns = _codes(vf.validate_single_flow_file(p_poll), "WARN")
        self.assertIn("RP001_UNBOUNDED_POLL_LOOP", poll_warns)
        self.assertIn("DQ002_BLIND_FIRST_TASK_MATCH", poll_warns)
        p_poll.unlink()

        # 6) UI_API_RAW_RATIO_UNFORMATTED：openpyxl 自建表含占比/比率表头且仅有 strftime('%Y-%m-%d') 而无真实百分比格式化时必预警
        raw_ratio_bad = VALID_BASE_FLOW.replace(
            "import os\n", "import os, datetime\nfrom openpyxl import Workbook\n"
        ).replace(
            "page.downlaod(url=f'https://example.com/export?d={tem_date}', path=zd_directory, file_name=zd_file_name)",
            "_snap = datetime.date.today().strftime('%Y-%m-%d')\n"
            "        wb = Workbook()\n"
            "        ws = wb.active\n"
            "        for r_i, row_v in enumerate([['会员营业额', '会销比', '关注公众号占比'], [107758445.0, 0.97168559, 4.47e-05]], 1):\n"
            "            for c_i, v in enumerate(row_v, 1):\n"
            "                c = ws.cell(row=r_i, column=c_i, value=str(v))\n"
            "                c.number_format = '@'\n"
            "        wb.save(file_path)\n"
            "        wb.close()\n"
            "        GLV_LOG.p().info(_snap)",
        )
        p_ratio = self.app_dir / "p_ratio.py"
        p_ratio.write_text(raw_ratio_bad, encoding="utf-8")
        self.assertIn("UI_API_RAW_RATIO_UNFORMATTED", _codes(vf.validate_single_flow_file(p_ratio), "WARN"))

        # 补齐百分比展示态格式化（选项 B：f'{float(v)*100:.2f}%' + 金额 :.2f 无千分位）后告警清零
        ratio_fixed = raw_ratio_bad.replace(
            "[107758445.0, 0.97168559, 4.47e-05]",
            "[f'{107758445.0:.2f}', f'{0.97168559 * 100:.2f}%', f'{4.47e-05 * 100:.2f}%']",
        )
        p_ratio.write_text(ratio_fixed, encoding="utf-8")
        self.assertEqual(vf.validate_single_flow_file(p_ratio), [])
        p_ratio.unlink()

        # 7) DQ004_IGNORED_START_DATE：仅消费 end_date 硬编码近7天/近4周滑窗而忽略 start_date 时必预警；改用 DWM 后清零
        sliding_bad = (
            "'''微盟-拉新'''\n"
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
            "    page = web.get_current_page()\n"
            "    zdir = folder_create(directory=GLV_Z['_glv_directory'], date=end_date, data_platform='微盟', data_module='CRM')\n"
            "    day_start = (datetime.date.fromisoformat(end_date) - datetime.timedelta(days=6)).isoformat()\n"
            "    execute_tag = f'{account}-{shop_name}-{flow_name}-日-{day_start}~{end_date}'\n"
            "    if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='否') == True:\n"
            "        return True\n"
            "    fn = get_file_name(start_date=day_start, end_date=end_date, file_name=f'{flow_name}-日-{shop_name}.xlsx')\n"
            "    fp = os.path.join(zdir, fn)\n"
            "    try:\n"
            "        dl_res = page.downlaod(url=f'https://example.com/export?s={day_start}&e={end_date}', path=zdir, file_name=fn)\n"
            "    finally:\n"
            "        page.web_data.pop('data', None)\n"
            "    GLV_LOG.p().info(str(dl_res)[:100])\n"
            "    rc, gd = add_excel_col(file_path=fp, add_col={'RPA日期': f\"'{day_start}~{end_date}\", '店铺名': shop_name}, glv=GLV_Z)\n"
            "    data_storage(glv=GLV_Z, file_path=fp, file_ident=f'{flow_name}_unique', table_row_sum=rc, table_head_data=gd)\n"
            "    save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)\n"
            "    return True\n"
        )
        p_dwm = self.app_dir / "p_dwm.py"
        p_dwm.write_text(sliding_bad, encoding="utf-8")
        self.assertIn("DQ004_IGNORED_START_DATE", _codes(vf.validate_single_flow_file(p_dwm), "WARN"))
        p_dwm.write_text("# 忽略 `start_date`，按平台结束日期滑窗\n" + sliding_bad, encoding="utf-8")
        self.assertNotIn("DQ004_IGNORED_START_DATE", _codes(vf.validate_single_flow_file(p_dwm)))
        p_dwm.unlink()

        # 8) 模板模式 A 无 WPS 自动降级调试桩：全注释态 0 告警，取消注释仅报 UNCOMMENTED_MAIN_DEBUG_BLOCK 且 openpyxl 补列行为精确
        tpl_path = Path(vf.__file__).resolve().parents[1] / "templates" / "flow_json_to_excel.py.tpl"
        tpl_src = tpl_path.read_text(encoding="utf-8")
        p_tpl = self.app_dir / "p_tpl_check.py"
        p_tpl.write_text(tpl_src, encoding="utf-8")
        self.assertEqual(vf.validate_single_flow_file(p_tpl), [])

        lines = tpl_src.splitlines()
        uncommented_lines = []
        in_mode_a = False
        for ln in lines:
            if ln.startswith("### 模式 A"):
                in_mode_a = True
                uncommented_lines.append(ln)
                continue
            if ln.startswith("### 模式 B"):
                in_mode_a = False
            if in_mode_a and ln.startswith("#"):
                uncommented_lines.append(ln[1:])
            else:
                uncommented_lines.append(ln)
        p_tpl.write_text("\n".join(uncommented_lines) + "\n", encoding="utf-8")
        uncommented_diags = vf.validate_single_flow_file(p_tpl)
        self.assertEqual(_codes(uncommented_diags, "ERROR"), set())
        self.assertEqual(_codes(uncommented_diags, "WARN"), {"UNCOMMENTED_MAIN_DEBUG_BLOCK"})
        p_tpl.unlink()

        # 9) MULTI_SHEET_SILENT_DROP：openpyxl 循环/并列 create_sheet 多页签却直接单次 data_storage 时必预警；单页签宽表或 remove 默认页签后清零
        multi_sheet_bad = ratio_fixed.replace(
            "        wb.save(file_path)",
            "        for _extra in ('趋势', '渠道'):\n"
            "            _ws2 = wb.create_sheet(title=_extra)\n"
            "            _ws2.cell(row=1, column=1, value='日期').number_format = '@'\n"
            "        wb.save(file_path)",
        )
        p_ms = self.app_dir / "p_multisheet.py"
        p_ms.write_text(multi_sheet_bad, encoding="utf-8")
        self.assertIn("MULTI_SHEET_SILENT_DROP", _codes(vf.validate_single_flow_file(p_ms), "WARN"))

        parallel_two_sheets_bad = ratio_fixed.replace(
            "        wb.save(file_path)",
            "        _ws2 = wb.create_sheet(title='副表')\n"
            "        _ws2.cell(row=1, column=1, value='日期').number_format = '@'\n"
            "        wb.save(file_path)",
        )
        p_ms.write_text(parallel_two_sheets_bad, encoding="utf-8")
        self.assertIn("MULTI_SHEET_SILENT_DROP", _codes(vf.validate_single_flow_file(p_ms), "WARN"))

        single_sheet_replaced = ratio_fixed.replace(
            "        ws = wb.active",
            "        wb.remove(wb.active)\n        ws = wb.create_sheet(title='拉新宽表')",
        )
        p_ms.write_text(single_sheet_replaced, encoding="utf-8")
        self.assertEqual(vf.validate_single_flow_file(p_ms), [])
        p_ms.unlink()

    def test_start_execute_nested_assign_inline_dete_and_helper_call(self):
        # 1) 嵌套 if / try / with 内局部变量赋值（curr_key = r['zd_opt_key'], sign_val = ...）+ 辅助工具模块调用不误报 FLOW_KEY_ARG_MISMATCH
        (self.app_dir / "req_utils.py").write_text(
            "def start_export(s, url):\n    return url\n"
            "def build_ctx(a, b, c, d, extra):\n    return extra\n",
            encoding="utf-8",
        )
        se_nested = (
            "import p_demo\n"
            "import req_utils\n"
            "from zbot.by import GLV_Z\n"
            "from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg\n"
            "def start(account, shop_name, data_range, app_process):\n"
            "    start_date = end_date = '2026-01-01'\n"
            "    shop_unique_tag = f'{account}-{shop_name}'\n"
            "    r = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='报表A')\n"
            "    if not r['zd_opt_result']:\n"
            "        try:\n"
            "            curr_key = r['zd_opt_key']\n"
            "            sign_val = f'{shop_unique_tag}-{curr_key}'\n"
            "            _ = req_utils.build_ctx(start_date, end_date, account, shop_name, 'not_flow_key')\n"
            "            _ = req_utils.start_export(None, 'https://example.com')\n"
            "            ok = p_demo.start(start_date, end_date, account, shop_name, curr_key)\n"
            "            if ok == True:\n"
            "                save_msg(glv=GLV_Z, store='是', sign=sign_val)\n"
            "        except Exception:\n"
            "            raise\n"
            "    return True\n"
        )
        self._write_start_execute(se_nested)
        ds_ok = vf.validate_xinge_project(self.app_dir)
        self.assertEqual([d for d in ds_ok if d.level == "ERROR"], [], ds_ok)
        self.assertNotIn("UNMOUNTED_BUSINESS_FLOW", _codes(ds_ok))

        # 对照坏样本：嵌套 sign_val 错写 -> 必报 IDEMPOTENCY_SIGN_MISMATCH
        self._write_start_execute(se_nested.replace("sign_val = f'{shop_unique_tag}-{curr_key}'", "sign_val = f'{shop_unique_tag}-错误键'"))
        self.assertIn("IDEMPOTENCY_SIGN_MISMATCH", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"))

        # 2) 内联 `if not dete_exec_msg_sub(...)['zd_opt_result']:` 与 `== False`
        for cond in (
            "if not dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='报表B')['zd_opt_result']:",
            "if dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='报表B')['zd_opt_result'] == False:",
        ):
            se_inline = (
                "import p_demo\n"
                "from zbot.by import GLV_Z\n"
                "from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg\n"
                "def start(account, shop_name, data_range, app_process):\n"
                "    start_date = end_date = '2026-01-01'\n"
                "    shop_unique_tag = f'{account}-{shop_name}'\n"
                f"    {cond}\n"
                "        if p_demo.start(start_date, end_date, account, shop_name, '报表B') == True:\n"
                "            save_msg(glv=GLV_Z, store='是', sign=f'{shop_unique_tag}-报表B')\n"
                "    return True\n"
            )
            self._write_start_execute(se_inline)
            self.assertEqual([d for d in vf.validate_xinge_project(self.app_dir) if d.level == "ERROR"], [], cond)
            # 对照坏样本：删掉 save_msg -> 必报 IDEMPOTENCY_MISSING_SAVE_MSG
            self._write_start_execute(se_inline.replace("save_msg(glv=GLV_Z, store='是', sign=f'{shop_unique_tag}-报表B')", "pass"))
            self.assertIn("IDEMPOTENCY_MISSING_SAVE_MSG", _codes(vf.validate_xinge_project(self.app_dir), "ERROR"), cond)

    def test_project_add_col_period_compat_strict_cwd_upper_helper_and_leftovers(self):
        # 1) 项目级 add_col 主流基线兼容多周期列，但非周期杂列仍报 WARN
        (self.app_dir / "p_d1.py").write_text(VALID_BASE_FLOW, encoding="utf-8")
        (self.app_dir / "p_d2.py").write_text(VALID_BASE_FLOW, encoding="utf-8")
        dwm_4col = VALID_BASE_FLOW.replace(
            "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account}",
            "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account, '日期类型': '周'}",
        )
        (self.app_dir / "p_dwm4.py").write_text(dwm_4col, encoding="utf-8")
        self._write_start_execute(self._dispatch_code())
        self.assertNotIn("ADD_COL_SCHEMA_DRIFT", _codes(vf.validate_xinge_project(self.app_dir)))

        # 反向：4 列 DWM 基线工程 + 3 列快照流不误报；额外 '测试列' 照常报 WARN
        (self.app_dir / "p_d1.py").write_text(dwm_4col, encoding="utf-8")
        (self.app_dir / "p_d2.py").write_text(dwm_4col, encoding="utf-8")
        self.assertNotIn("ADD_COL_SCHEMA_DRIFT", _codes(vf.validate_xinge_project(self.app_dir)))
        bad_extra = VALID_BASE_FLOW.replace(
            "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account}",
            "add_col = {'RPA日期': \"'\" + tem_date, '店铺名': shop_name, 'RPA账号': account, '日期类型': '日', '测试列': 'x'}",
        )
        (self.app_dir / "p_dwm4.py").write_text(bad_extra, encoding="utf-8")
        self.assertIn("ADD_COL_SCHEMA_DRIFT", _codes(vf.validate_xinge_project(self.app_dir), "WARN"))
        (self.app_dir / "p_dwm4.py").unlink()
        (self.app_dir / "p_d1.py").unlink()
        (self.app_dir / "p_d2.py").unlink()

        # 2) --strict-files 支持相对 CWD 路径、大写 .PY 后缀，且辅助工具模块即使传入 --strict-files 也按 utility 严格校验
        upper_flow = self.app_dir / "NEW_FLOW.PY"
        upper_flow.write_text(VALID_BASE_FLOW.replace("import os", "import random\nimport os"), encoding="utf-8")
        helper_mod = self.app_dir / "sign_helper.py"
        helper_mod.write_text("import json\ndef start_sign(a, b):\n    return a + b\n", encoding="utf-8")
        old_cwd = os.getcwd()
        try:
            os.chdir(self.app_dir.parent)
            rel_upper = f"{self.app_dir.name}/NEW_FLOW.PY"
            rel_helper = f"{self.app_dir.name}/sign_helper.py"
            ds_strict = vf.validate_xinge_project(self.app_dir, strict_files=[rel_upper, rel_helper])
        finally:
            os.chdir(old_cwd)
        self.assertNotIn("INVALID_STRICT_FILE", _codes(ds_strict))
        self.assertNotIn("MISSING_START_FUNC", _codes(ds_strict))
        self.assertNotIn("INVALID_START_SIGNATURE", _codes(ds_strict))
        mt002_files = {Path(d.file).name.upper() for d in ds_strict if d.code == "MT002_UNUSED_TOP_IMPORT" and d.level == "ERROR"}
        self.assertEqual(mt002_files, {"NEW_FLOW.PY", "SIGN_HELPER.PY"})

        # 3) 残留 .xinge-stage-* 目录与 _tools.json.*.bak 文件 -> LEFTOVER_TEMP_ARTIFACT WARN
        (self.app_dir / ".xinge-stage-999").mkdir()
        (self.app_dir / "_tools.json.20261231.bak").write_text("[]", encoding="utf-8")
        leftover_diags = [d for d in vf.validate_xinge_project(self.app_dir) if d.code == "LEFTOVER_TEMP_ARTIFACT"]
        self.assertEqual(len(leftover_diags), 2, leftover_diags)
        self.assertTrue(all(d.level == "WARN" for d in leftover_diags))

    def test_pack_import_from_module_name_and_framework_read_error_and_client_gate(self):
        # 1) from a8499646584401379328 import change_chrome 缺失子模块时，诊断只含规范模块名，绝不含 .:
        self._write_start_execute(
            "from a8499646584401379328 import change_chrome\n" + self._dispatch_code()
        )
        (self.app_dir / "_tools.json").write_text(
            '[{"id": "8509353705923231744"}, {"id": "8499646584401379328"}]', encoding="utf-8"
        )
        p1 = self.app_dir / "a8509353705923231744"
        for name in ("param_module", "tool/Tools", "create_folder", "excel_module", "message_module", "data_module"):
            fp = p1 / (name + ".py")
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text("x = 1\n", encoding="utf-8")
        p2 = self.app_dir / "a8499646584401379328"
        p2.mkdir()
        (p2 / "other_mod.py").write_text("y = 2\n", encoding="utf-8")
        ds_pack = vf.validate_xinge_project(self.app_dir)
        mod_diags = [d for d in ds_pack if d.code == "MISSING_LOCAL_PACK_MODULE"]
        self.assertEqual(len(mod_diags), 1, ds_pack)
        self.assertIn("a8499646584401379328.change_chrome", mod_diags[0].message)
        self.assertNotIn(".:", mod_diags[0].message)

        # 2) main.py / global_data.py READ_ERROR 或 NUL 字节 SYNTAX_ERROR 时不得伴生假 RP002_MAIN_CONTRACT
        (self.app_dir / "main.py").write_bytes("# 无编码声明中文\n".encode("gbk"))
        (self.app_dir / "global_data.py").write_bytes(b"def config():\n    x = 1\n\x00")
        fw_diags = vf._audit_rp002_framework_files(self.app_dir)
        self.assertIn("READ_ERROR", _codes(fw_diags, "ERROR"))
        self.assertIn("SYNTAX_ERROR", _codes(fw_diags, "ERROR"))
        self.assertNotIn("RP002_MAIN_CONTRACT", _codes(fw_diags))

        # 3) client_review_gate.predicted_pass 绝不可在存在任何阻断 [ERROR] 时倒挂返回 True
        for sample_diags in (
            vf.validate_single_flow_file(self.app_dir / "no_such_file.py"),
            vf.validate_xinge_project(self.app_dir / "no_such_dir"),
            fw_diags,
            [vf.Diagnostic("ERROR", "MISSING_START_EXECUTE", str(self.app_dir), 1, "missing")],
            [vf.Diagnostic("ERROR", "MISSING_START_FUNC", "a.py", 1, "missing")],
            [vf.Diagnostic("ERROR", "INVALID_START_SIGNATURE", "a.py", 1, "bad sig")],
            [vf.Diagnostic("ERROR", "CALL_SIGNATURE_MISMATCH", "a.py", 1, "bad call")],
            [vf.Diagnostic("ERROR", "MISSING_IMPORTED_MODULE", "a.py", 1, "missing mod")],
            [vf.Diagnostic("ERROR", "DAILY_EXEC_TAG_MISSING_DATE", "a.py", 1, "missing date")],
            [vf.Diagnostic("ERROR", "UNSAFE_GLV_DATE_OBJ_LOOP", "a.py", 1, "unsafe loop")],
            [vf.Diagnostic("ERROR", "MODEL_ACCENT_TYPE_ANNOTATIONS", "a.py", 1, "accent")],
        ):
            gate = vf._compute_client_gate_prediction(sample_diags)
            self.assertFalse(gate["predicted_pass"], f"存在 ERROR 时 predicted_pass 必须为 False：{sample_diags}")
            self.assertTrue(gate["blocking_error_codes"], sample_diags)

    def test_invalid_mime_header_and_httpsend_call_contract(self):
        # 1) Accept 头用逗号连接 charset= 必触发 HTTP 406 -> 拦截为 INVALID_MIME_HEADER_SYNTAX
        bad_mime = VALID_BASE_FLOW.replace(
            "    page = web.get_current_page()",
            "    page = web.get_current_page()\n"
            "    req_headers = {'Accept': 'application/json,charset=UTF-8', 'Content-Type': 'application/json'}\n"
            "    GLV_LOG.p().info(str(len(req_headers)))",
        )
        p_mime = self.app_dir / "p_mime.py"
        p_mime.write_text(bad_mime, encoding="utf-8")
        diags_mime = vf.validate_single_flow_file(p_mime)
        self.assertIn("INVALID_MIME_HEADER_SYNTAX", _codes(diags_mime, "ERROR"))
        self.assertFalse(vf._compute_client_gate_prediction(diags_mime)["predicted_pass"])

        # 分号 ;charset=UTF-8 与标准多 MIME 列表均合法
        good_mime = bad_mime.replace(
            "'application/json,charset=UTF-8'",
            "'application/json;charset=UTF-8'",
        ).replace(
            "'Content-Type': 'application/json'",
            "'Accept-Fallback': 'application/json, text/plain, */*'",
        )
        p_mime.write_text(good_mime, encoding="utf-8")
        self.assertNotIn("INVALID_MIME_HEADER_SYNTAX", _codes(vf.validate_single_flow_file(p_mime)))

        # 2) page.httpsend 误传 headers= 或未序列化 dict 作为 body= -> HTTPSEND_INVALID_CALL_CONTRACT
        bad_httpsend = VALID_BASE_FLOW.replace(
            "    page = web.get_current_page()",
            "    page = web.get_current_page()\n"
            "    payload = {'pageNum': 1}\n"
            "    try:\n"
            "        page.httpsend(method='POST', func='httpthissend', url='https://example.com/api', headers={}, body=payload)\n"
            "    finally:\n"
            "        page.web_data.pop('data', None)",
        )
        p_hs = self.app_dir / "p_hs.py"
        p_hs.write_text(bad_httpsend, encoding="utf-8")
        hs_diags = [d for d in vf.validate_single_flow_file(p_hs) if d.code == "HTTPSEND_INVALID_CALL_CONTRACT"]
        self.assertEqual(len(hs_diags), 2, hs_diags)


if __name__ == "__main__":
    unittest.main()
