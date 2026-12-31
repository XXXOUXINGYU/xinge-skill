#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""影刀 RPA 子流程定点定位与无损 AST 解包工具（v3.0）。

仅使用 Python 3.8+ 标准库，面向单子流程定点提取：
1. 支持 `--file <processN.py>` 或 `--project <影刀目录> --name "<中文子流程名>"` 定点切入，绝不全盘盲扫无关流程；
2. 深度解析 Python AST，提取出入参契约、全局变量读写、紧凑业务步骤摘要、语义陷阱与信鸽 v3.0 迁移映射提示；
3. 自动递归追踪同应用辅助子流程（`xbot_visual.process.run(process="processM")`，带防环保护与调用频次统计：单次调用提示按选项A直接拍平内联）；
4. 自动追踪同应用自定义 Python 模块与魔法指令（`invoke_module(module="moduleN" | "magic_activities.xxx", function=...)`），提取目标函数签名、注释与核心源码；
5. 定点反解 `xbot_extensions` 扩展指令（兼容缺失 `xbot_extensions/` 目录的导出工程，自动回退提取 `_block` 中文积木名并附带信鸽指令映射提示）；
6. 穿透 `lambda`、字符串拼接、f-string 与前文变量定义，无损提取并多层递归解码 100KB+ `rest_request` 报文与百列 `rpt_config`，识别 `send_by_web`、`execute_javascript` 与强风控加签特征，支持 `--dump-payloads` 独立落盘；
7. 按需从同目录 `selectorsV2.xml` 提取被引用的 UI 选择器定义。
"""

import argparse
import ast
import difflib
import html
import json
import os
import re
import sys
import urllib.parse
import warnings
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


# 抓包瞬态参数或租户硬编码正则模式（纯通用规则，不含任何业务样本常量）
_RE_HARDCODED_TS = re.compile(
    r"(?:^|[?&\s])(?P<key>ts___|ts|_t|_timestamp|timestamp)=(?P<val>\d{10,13})(?=$|[&\s\"'])"
)
_RE_HARDCODED_ID = re.compile(
    r"(?:^|[?&\s])(?P<key>owner_co_id|authorize_co_id|co_id|company_id|shop_id|seller_id|member_id|wms_co_id)=(?P<val>\d{4,})(?=$|[&\s\"'])"
)
_RE_HARDCODED_PAGE_CNT = re.compile(
    r"(?:^|[?&])(?P<key>dataPageCount)=(?P<val>\d{3,})(?=$|&)"
)
_RE_HARDCODED_VIEWSTATE = re.compile(
    r"(?:^|[?&])(?P<key>__VIEWSTATE)=(?P<val>(?:/wEP|%2FwEP)[A-Za-z0-9+/=%_-]{16,})(?=$|&)"
)
_RE_UNQUOTED_PLACEHOLDER_IN_JSON = re.compile(
    r'(?<=[:\[,])(\s*)(\{\{[^{}"]+\}\})(?=\s*[,\]\}])'
)
_RE_ANTIBOT_SIGN_TOKEN = re.compile(
    r"(?:a_bogus|a-bogus|x_bogus|x-bogus|h5st|mtopjsonp|h5apisign|__token|_lid)",
    re.IGNORECASE,
)

# 常见影刀扩展包标识与积木关键词到信鸽 v3.0 的全量实证映射（不含任何项目敏感数据）
_KNOWN_EXTENSION_PACKAGES: Dict[str, str] = {
    "activity_7d3d5b02": "纵道基础流程指令集",
    "activity_62d305bf": "纵道工具指令集",
    "activity_4911ed60": "工具指令集",
    "activity_228201ae": "纵道流程指令集",
    "activity_a6565154": "纵道工具流程指令集",
    "activity_d38b4d9c": "纵道登录扩展指令集",
    "activity_784ea274": "纵道其他登录指令集",
    "activity_4d679685": "纵道抖音流程指令集",
    "activity_1fb702bb": "纵道京东流程指令集",
    "activity_55c03fbd": "纵道淘宝流程指令集",
    "activity_19db8723": "纵道拼多多流程指令集",
    "activity_ae2d5c92": "纵道快手流程指令集",
    "activity_b8662e7e": "纵道小红书流程指令集",
    "activity_f2cebb1a": "纵道微盟流程指令集",
    "activity_212eef6d": "纵道TikTok流程指令集",
    "activity_c426e288": "纵道美团流程指令集",
    "activity_29a8b4df": "纵道微店流程指令集",
    "activity_e3c10cf5": "纵道虾皮流程指令集",
    "activity_17d70f33": "纵道唯品流程指令集",
    "activity_4106ba4e": "纵道有赞流程指令集",
    "activity_531848f2": "纵道云雀ERP指令集",
    "activity_efba473f": "纵道日期判断工具类",
    "activity_5bd49bc8": "纵道电子税局指令集",
    "activity_ee6183d4": "纵道其他流程指令集",
    "activity_f026eecc": "JSON 键值提取扩展包",
    "activity_9b69dc": "影刀 URL 编解码扩展包",
    "shadowbot_datatime": "影刀日期时间扩展包",
    "shadowbot_list": "影刀列表转换扩展包",
    "web_action": "影刀网页动作扩展包",
}


def _infer_xinge_extension_hint(
    activity_code: str,
    instruction_name: str,
    sub_target: str,
    has_local_source: bool = False,
) -> str:
    """根据扩展包代码与中文积木名推断信鸽侧等价指令集或标准写法提示。"""
    label = f"{instruction_name} {sub_target}".lower()
    # 1. 京东平台指令集 (activity_1fb702bb -> a8787762173989027840)
    if activity_code == "activity_1fb702bb" or any(k in label for k in ("h5st", "user_mnp", "x_req_sign", "京东商智uuid")):
        if sub_target == "process2" or "uuid" in label:
            return "京东商智 uuid 加签：已装 `a8787762173989027840` 时直接调用 `a8787762173989027840.opt_mnp_sign.get_uuid_sign(api_url, user_agent, href, type)`；否则按源端 `.js` 原样拷贝至 `resources/` 迁出"
        if sub_target == "process5" or "user_mnp" in label:
            return "京东商智 user_mnp 加签：已装 `a8787762173989027840` 时直接调用 `a8787762173989027840.opt_mnp_sign.get_user_mnp_sign(file_path, params)`；否则原样拷贝源端 `uuid&user_mnp.js` 迁出"
        if sub_target == "process6" or "x_req_sign" in label:
            return "京东商智 x_req_sign 加签：已装 `a8787762173989027840` 时直接调用 `a8787762173989027840.opt_mnp_sign.get_x_req_sign(file_path, data)`；否则原样拷贝源端 `js_x_req_sign.js` 迁出"
        if sub_target == "process8" or "sha256" in label:
            return "信鸽等价映射：Python 标准库 `hashlib.sha256(str(data).encode('utf-8')).hexdigest()`"
        return (
            "平台加签指令（H5ST）：1) 先查目标信鸽工程（已装 `a8787762173989027840` 时直接复用 `a8787762173989027840.opt_h5st_sign.get_h5st_sign(appid, code, body)` 或同目录既有 `*_sign.py`），有则直接复用绝不重复搬运；"
            "2) 仅目标工程缺失时首次无损迁出源影刀实现（`.js` 资源直接用文件命令原样拷贝至 `resources/`，严禁读取或改写 `.js` 内容）；3) 仅源端缺源码时留空 `# TODO`"
        )
    # 2. 拼多多平台指令集 (activity_19db8723 -> a8744590730164502528)
    if activity_code == "activity_19db8723" or "anti_content" in label or "anti_info" in label or "获取anti" in label:
        if sub_target == "process2" or "店铺名称" in instruction_name:
            return "信鸽等价映射：`mall_id, mall_name = a8744590730164502528.get_shop_info.shop_info()`（拼多多流程指令集）"
        if sub_target in ("process3", "process4") or "字体" in instruction_name:
            return "信鸽等价映射：`a8744590730164502528.get_font_info.{obtain_font_object, restore_font_data}`（依赖 `fonttools`）"
        if sub_target == "process7" or "营销" in instruction_name:
            return "信鸽等价映射：`a8744590730164502528.get_anti_info.anti_info_yx_v3()`（拼多多流程指令集）"
        if sub_target == "process9" or "v3" in label:
            return "信鸽等价映射：`a8744590730164502528.get_anti_info.anti_info_v3()`（拼多多流程指令集）"
        return "信鸽等价映射：`a8744590730164502528.get_anti_info.{anti_info, anti_info_v3, anti_info_yx_v3}`（拼多多流程指令集）"
    # 3. 淘宝平台指令集 (activity_55c03fbd -> a8536964372896784384)
    if activity_code == "activity_55c03fbd":
        if sub_target in ("process1", "process13") or "h5apisign" in label:
            return "信鸽等价映射：`sign, t_ms = a8536964372896784384.H5APISign.get_tb_H5APISign(page, app_key, data_json)`（或复用工程本地 `taobao_utils`）"
        if sub_target in ("process2", "process3") or "dynamictoken" in label:
            return "淘宝 dynamicToken 加签：优先查目标工程已有 `*_sign.py` / `resources/dynamicToken.js`；缺失且源影刀附带 `resources/dynamicToken.js` 时直接文件拷贝至 `resources/` 并迁出单份封装"
        if sub_target in ("process7", "process8", "process9") or "滑块" in instruction_name:
            return "信鸽等价映射：`a8509353705923231744.captcha_module.ali_captche_base_v1(page)` 或 `a8536964372896784384.tools.check_slider_info(resp_text)`"
    # 4. 抖音平台指令集 (activity_4d679685 -> a8728973842398773248 / dy_sign.py)
    if activity_code == "activity_4d679685" or any(
        k in label for k in ("a-bogus", "a_bogus", "x-bogus", "x_bogus", "_token", "_lid", "ttwid", "加签")
    ):
        if sub_target == "process6" or "_lid" in label:
            return "信鸽等价映射：已装 `a8728973842398773248` 时调 `a8728973842398773248.opt_by_auth.generate_auth_lid()`；未安装时直接内联 `f\"{str(int(time.time() * 1000))[5:]}{random.randint(1000, 9999)}\"`"
        if sub_target == "process14" or "罗盘店铺信息" in instruction_name:
            return "信鸽等价映射：`_, shop_id, shop_name = a8728973842398773248.opt_by_base.fxg_shop_info('电商罗盘')`"
        if has_local_source:
            return (
                "平台加签/令牌指令（源影刀含完整实现）：1) 先查目标信鸽工程顶层 `a*` 包或同目录本地模块（如 `generate_auth_lid`/`dy_sign.py`），**有则直接 `import` 复用，严禁重复搬运**；"
                "2) 仅当目标工程无现成封装时，首次按源影刀模块与资源（见 `source_file` 与 `local_assets`）无损迁出 1 份供全应用共享：Python 包装统一落为 `dy_sign.py`（其余平台 `<平台前缀>_sign.py`，函数内延迟 `import execjs` 并设 `execjs.get()._tempfile = True`），**`.js` 资源必须直接用系统文件复制命令原样拷贝至 `resources/<原文件名>`（严禁读取全文或改写 `.js` 内任何代码）**，绝不倒退为 `# TODO`！"
            )
        return (
            "平台加签/令牌指令：1) 先查目标信鸽工程顶层 `a*` 包或同目录本地模块是否有现成封装，有则直接复用；"
            "2) 若源影刀未附带 `xbot_extensions/` 源码且目标工程也无现成实现，严禁 AI 盲猜编造算法或退化为 UI 点击，留空变量标注 `# TODO: 请开发者补充加签逻辑` 并搭齐完整顺序框架"
        )
    # 5. 快手 / 小红书 / 微盟 / 微店 / 美团 / TikTok / 虾皮 / 唯品平台扩展
    if activity_code == "activity_ae2d5c92":
        if sub_target == "process6" or "sig" in label:
            return "快手 NS_sig3/ks_sig 加签：优先复用目标工程既有 `ks_*` 签名模块；缺失且源影刀自带 `resources/get_ks_NS_sig3.js`（或 `get_ks_sig.js`）时直接原样拷贝至 `resources/` 迁出"
        if sub_target in ("process3", "process4") or "切换" in instruction_name:
            return "信鸽等价映射：已装 `a8509782927837839360` 时核对 `ks_login.ks_switch_shop(...)` 或按当前工程 `main.py` 切店写法对齐"
    if activity_code == "activity_b8662e7e":
        if sub_target == "process3" or "xs" in label:
            return "小红书 XS 加签：优先复用目标工程同目录既有 `xhs_sign.py`；缺失且源影刀自带 `resources/sign_xs.js` / `xs.js` 时直接原样拷贝至 `resources/` 迁出"
        if sub_target == "process5" or "get请求" in label:
            return "信鸽等价映射：`page.httpsend(method='GET', func='httpthissend', url=..., header=...)` 或 `a8509353705923231744.http_module.opt_send_get(...)`"
    if activity_code == "activity_f2cebb1a":
        return "微盟平台授权/切店指令：动态提取 `bosId`/`key`/`merchantId`/`Authorization`（商户 ID 优先由 `start_execute.py` 透传，第一跳 `page.goto('https://master.weimob.com/')` 严禁写死商户路径段）"
    if activity_code == "activity_29a8b4df":
        return "微店加解密指令：目标工程缺失且源影刀自带 `resources/wx_v3.js` 时，直接原样拷贝至 `resources/` 并迁出单份 `vdian_sign.py`"
    if activity_code == "activity_212eef6d":
        if sub_target in ("process4", "process5") or "发起" in instruction_name:
            return "信鸽等价映射：`a8509353705923231744.http_module.{opt_send_get, opt_send_post}` 或 `page.httpsend(..., func='httpthissend')`（带 `finally: page.web_data.pop('data', None)`）"
        return "TikTok 店铺信息/切店指令：复用当前登录页会话 `page.httpsend(..., func='httpthissend')` 动态获取店铺与 `ms_token`/`seller_id`"
    if activity_code == "activity_c426e288":
        if sub_target == "process9" or "mtgsig" in label:
            return "美团 MTGSIG 加签：优先复用目标工程既有签名模块或验证页面主世界 `R6/R5` 自动挂签，无法直接取得时留空 `# TODO`"
        if sub_target == "process13" or "get请求" in label:
            return "信鸽等价映射：`page.httpsend(method='GET', func='httpthissend', url=..., header=...)`"
    if activity_code in ("activity_e3c10cf5", "activity_17d70f33"):
        return "平台店铺信息/切换子店指令：由 `main.py` 统一调度切店或子流程内通过 `page.httpsend(..., func='httpthissend')` 动态查询当前店铺元数据"
    # 6. 纵道基础流程指令集 (activity_7d3d5b02 -> a8509353705923231744)
    if "cookie" in label:
        return "信鸽等价映射：`ck = page.get_cookies()`（取 `ck.str` 字符串或 `ck.dic` 字典）"
    if "创建文件夹" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process8"):
        return "信鸽等价映射：`a8509353705923231744.create_folder.folder_create(...)`"
    if "获取文件名称" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process9"):
        return "信鸽等价映射：`a8509353705923231744.tool.Tools.get_file_name(...)`"
    if "表格新增列" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process10"):
        return "信鸽等价映射：`zd_row_count, zd_gauge_data = a8509353705923231744.excel_module.add_excel_col(...)`（严禁无守卫传 `flow_key=flow_name` 或 `end_excel=True`，`'RPA日期'` 单日值加前导 `\"'\"`）"
    if "数据存储" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target in ("process14", "process95")):
        return "信鸽等价映射：`a8509353705923231744.data_module.data_storage(glv=GLV_Z, ep_token='', file_path=..., file_ident=f'{flow_name}_unique', table_row_sum=zd_row_count, table_head_data=zd_gauge_data)`（无需读取 `glv['gvar_授权Token']`）"
    if "判断执行消息" in instruction_name or "判断子流程执行" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target in ("process2", "process24")):
        return "信鸽等价映射：`a8509353705923231744.message_module.deter_exe_msg(...)` / `dete_exec_msg_sub(...)`"
    if "保存执行消息" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process6"):
        return "信鸽等价映射：`a8509353705923231744.message_module.save_msg(..., store='是', sign=...)`"
    if "list转数组" in label or (activity_code == "activity_7d3d5b02" and sub_target == "process19"):
        return "信鸽等价映射：`a8509353705923231744.data_module.LIST_dic_list(lst=..., dic_arr=..., col_arr=..., defed='', append={}, def_str='否')` + `openpyxl.Workbook()` 全文本设 `cell.number_format = '@'` 防科学计数法（严禁调用有源码 Bug 的 `excel_module.ass_excel_data`）"
    if "判断数据范围" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process11"):
        return "信鸽等价映射：`a8509353705923231744.data_module.judge_data_range(data_range, data_value)`"
    if "判断筛选key" in label or (activity_code == "activity_7d3d5b02" and sub_target == "process15"):
        return "信鸽等价映射：`a8509353705923231744.data_module.judge_key(glv=GLV_Z, file_path=..., flow_key=...)`"
    if "获取网页内容" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process20"):
        return "信鸽等价映射：`page.goto(url)` + `page.get_text()`（遇淘系“被挤爆啦”调 `a8536964372896784384.tools.check_slider_info`）+ 按需剥离 JSONP 外壳"
    if "切分excel" in label or (activity_code == "activity_7d3d5b02" and sub_target == "process22"):
        return "信鸽等价映射：`a8509353705923231744.excel_module.cut_excel(table_path, sheet_list)`"
    if "表格另存为" in instruction_name or "转xlsx" in label or (activity_code == "activity_7d3d5b02" and sub_target in ("process23", "process120")):
        return "信鸽等价映射：`a8509353705923231744.excel_module.excel_save(s_file_path=..., suffix='xlsx', text=[])`"
    if "表格重复列" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process31"):
        return "信鸽等价映射：`a8509353705923231744.excel_module.excel_repeat_col(...)`"
    if "表格列拆分" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process36"):
        return "信鸽等价映射：请用原生 Python / `openpyxl` 顺序改写列拆分逻辑（**严禁调用 `a8509353705923231744.excel_module.split_excel_col`，源码漏 `enumerate` 且写死第 2 行必崩**）"
    if "百分比转为小数" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process49"):
        return "信鸽等价映射：请用原生 Python / `openpyxl` 顺序改写百分比转换（**严禁调用 `a8509353705923231744.data_module.tran_dict`，源码把 `=` 错写成 `==` 静默失效**）"
    if "当前小时判定" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process78"):
        return "信鸽等价映射：Python 标准库 `datetime.datetime.now().hour` 原生判断"
    if "昨日数据更新" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process79"):
        return "信鸽等价映射：`a8509353705923231744.tools_module.judg_yesterday_data_update(file_path=..., col_name=..., judg_date=..., end_date=...)`"
    if "日周月日期" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process89"):
        return "信鸽等价映射：`a8509353705923231744.tools_module.generate_date_data_dwm(day_type=..., stat_date=...)`（该函数没有 `'scope'` 分支，区间直接取 `(start_date, end_date)`）"
    if "当前是否补数" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process93"):
        return "信鸽等价映射：`a8509353705923231744.tools_module.judg_data_is_back(glv_c=GLV_Z, start_date=...)`"
    if "获取账号流程配置" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process107"):
        return "信鸽等价映射：`a8509353705923231744.param_module.get_flow_cfg(glvc=GLV_Z, account=account, flow_key=flow_name, default={}) or {}`"
    if "文件弹框下载" in instruction_name or (activity_code == "activity_7d3d5b02" and sub_target == "process112"):
        return "信鸽等价映射：优先改用 `page.downlaod` / `page.httpsend(..., filename=file_path)`；仅纯 UI 触发系统另存为弹窗时调 `a8499646584401379328.change_chrome.handle_download_box`"
    if "useragent" in label or (activity_code == "activity_7d3d5b02" and sub_target == "process123"):
        return "信鸽等价映射：`page.get_user_agent()`"
    # 7. 纵道工具 / 日期工具 / 市场高频通用扩展
    if activity_code == "activity_efba473f":
        if sub_target == "process3" or "拆分" in instruction_name:
            return "信鸽等价映射：`a8499646584401379328.other.split_date_range(start_date, end_date, split_threshold)`"
        if sub_target == "process1" or "范围" in instruction_name:
            return "信鸽等价映射：`a8499646584401379328.other.judge_date_range(type='day', sdate=..., days=...)`"
        return "信鸽等价映射：Python `datetime` / 节假日判断逻辑内联"
    if activity_code == "activity_9b69dc" or "url 编码" in label or "url转码" in label:
        return "信鸽等价映射：Python 标准库 `urllib.parse.quote(str(val), safe='')` / `urllib.parse.unquote(...)`"
    if activity_code == "shadowbot_list" or "列表转" in instruction_name:
        return "信鸽等价映射：Python 原生列表推导式（扁平化/分组切块）"
    if "解压文件" in instruction_name or (activity_code == "activity_62d305bf" and sub_target == "process10"):
        return "信鸽等价映射：`zbot.file.unzip(zip_path, dst_dir)` 或 Python 标准库 `zipfile.ZipFile`"
    if "读取excel" in label:
        return "信鸽等价映射：`a8499646584401379328.excel.read_excel(...)` 或 `openpyxl.load_workbook(...)`"
    if activity_code == "activity_f026eecc" or "json" in label:
        return "信鸽等价映射：Python 标准库 `json.loads(...)` 字典取值"
    if activity_code in ("activity_d38b4d9c", "activity_228201ae", "activity_784ea274") or "登录" in instruction_name:
        return "信鸽等价映射：顶层 `a8509782927837839360` 登录扩展指令集（通常由 `main.py` 统一调度）"
    if activity_code == "shadowbot_datatime":
        return "信鸽等价映射：`zbot.date.get_current_datetime()` 或 Python 标准库 `datetime` / `timedelta`"
    return "请结合 `inspect_xinge_env.py` 输出的顶层 `a*` 指令集与本地工具模块映射等价函数"


@dataclass
class VarBinding:
    """记录函数内局部变量的符号来源与可选静态字符串模板。"""

    name: str
    origin_expr: str
    template_str: Optional[str] = None
    lineno: int = 0


def _read_export_text(path: Path) -> str:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("gb18030")


def _read_json_file(path: Path) -> Any:
    """兼容 UTF-8、BOM 与历史 Windows 导出。"""
    text = _read_export_text(path)
    return json.loads(text)


def _normalize_flow_name(text: str) -> str:
    """统一中英文括号与首尾空白，辅助名称近似比对。"""
    return (
        text.strip()
        .replace("（", "(")
        .replace("）", ")")
        .replace("—", "-")
        .replace("＿", "_")
    )


def _resolve_robot_and_project_dir(project_arg: Path) -> Tuple[Path, Path]:
    """兼容传入影刀工程根目录或 `xbot_robot` 子目录。"""
    p = project_arg.resolve()
    if (p / "xbot_robot" / "package.json").is_file():
        return p, p / "xbot_robot"
    if (p / "package.json").is_file():
        project_root = p.parent if p.name == "xbot_robot" else p
        return project_root, p
    raise FileNotFoundError(
        f"未找到影刀流程清单 package.json（已检查 '{p / 'xbot_robot' / 'package.json'}' 与 '{p / 'package.json'}'）"
    )


def _locate_flow_by_name(
    project_arg: Path, target_name: str
) -> Tuple[Path, Path, Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """仅读取 `xbot_robot/package.json` 定点查找目标中文流程名。

    返回: `(project_root, robot_dir, matched_flow_or_None, candidate_flows)`
    """
    project_root, robot_dir = _resolve_robot_and_project_dir(project_arg)
    pkg_data = _read_json_file(robot_dir / "package.json")
    flows: List[Dict[str, Any]] = pkg_data.get("flows", []) if isinstance(pkg_data, dict) else []

    query = target_name.strip()
    norm_query = _normalize_flow_name(query)

    # 显式文件名可用于消歧。同名中文流程必须返回所有候选，不能静默取首条。
    by_file = [
        f for f in flows if query and query in (f.get("filename"), f"{f.get('filename')}.py")
    ]
    exact = by_file or [f for f in flows if query and str(f.get("name", "")).strip() == query]
    if len(exact) == 1:
        return project_root, robot_dir, exact[0], []
    if exact:
        return project_root, robot_dir, None, exact

    # 2. 全半角括号归一化精确匹配（唯一命中时直接采用）
    norm_matches = [
        flow for flow in flows if _normalize_flow_name(str(flow.get("name", ""))) == norm_query
    ]
    if len(norm_matches) == 1:
        return project_root, robot_dir, norm_matches[0], []

    if norm_matches:
        return project_root, robot_dir, None, norm_matches

    # 3. 构造模糊候选列表（绝不扫描源码文件）
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for flow in flows:
        fname = str(flow.get("name", "")).strip()
        fcode = str(flow.get("filename", "")).strip()
        if not fname or fname == "main":
            continue
        norm_fname = _normalize_flow_name(fname)
        ratio = difflib.SequenceMatcher(None, norm_query.lower(), norm_fname.lower()).ratio()
        if norm_query.lower() in norm_fname.lower() or norm_fname.lower() in norm_query.lower():
            ratio += 0.5
        if ratio >= 0.35:
            scored.append((ratio, flow))

    scored.sort(key=lambda item: item[0], reverse=True)
    candidates = [item[1] for item in scored[:10]]
    if not candidates:
        candidates = [f for f in flows if f.get("filename") != "main"][:10]
    return project_root, robot_dir, None, candidates


def _get_dotted_name(node: ast.AST) -> str:
    """提取 AST 属性链或标识符的点分名称，如 `xbot_visual.web_service.rest_request`。"""
    parts: List[str] = []
    curr = node
    while isinstance(curr, ast.Attribute):
        parts.append(curr.attr)
        curr = curr.value
    if isinstance(curr, ast.Name):
        parts.append(curr.id)
        return ".".join(reversed(parts))
    return ""


def _short_unparse(node: Optional[ast.AST], max_len: int = 120) -> str:
    """安全将 AST 节点反解为简短可读表达式（兼容 Python 3.8+）。"""
    if node is None:
        return "None"
    if hasattr(ast, "unparse"):
        try:
            text = ast.unparse(node)
        except Exception:
            text = ast.dump(node)
    else:
        text = _fallback_unparse(node)
    text = " ".join(text.split())
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


def _parse_ast_quiet(source: str, filename: str) -> ast.Module:
    """静默解析 Python AST，屏蔽被检旧代码中的反斜杠转义 SyntaxWarning。"""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(source, filename=filename)


def _unwrap_slice(slice_node: ast.AST) -> ast.AST:
    """兼容 Python 3.8 `ast.Index` 与 Python 3.9+ 直接节点下标。"""
    index_cls = getattr(ast, "Index", None)
    if index_cls is not None and isinstance(slice_node, index_cls):
        return slice_node.value  # type: ignore[attr-defined]
    return slice_node


def _fallback_unparse(node: ast.AST) -> str:
    """Python 3.8 无 `ast.unparse` 时的轻量降级序列化。"""
    if isinstance(node, ast.Constant):
        return repr(node.value)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_fallback_unparse(node.value)}.{node.attr}"
    if isinstance(node, ast.Subscript):
        slc = _unwrap_slice(node.slice)
        return f"{_fallback_unparse(node.value)}[{_fallback_unparse(slc)}]"
    if isinstance(node, ast.Lambda):
        return _fallback_unparse(node.body)
    if isinstance(node, ast.Call):
        fn = _fallback_unparse(node.func)
        args = [_fallback_unparse(a) for a in node.args]
        kws = [f"{k.arg}={_fallback_unparse(k.value)}" for k in node.keywords if k.arg]
        return f"{fn}({', '.join(args + kws)})"
    return ast.dump(node)


def _get_kwarg(call: ast.Call, name: str) -> Optional[ast.AST]:
    """获取函数调用中的指定关键字参数 AST 节点。"""
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


def _extract_block_meta(call: ast.Call) -> Optional[Tuple[str, int, str]]:
    """提取影刀 `_block=("流程名", 行序号, "积木名称")` 元信息。"""
    blk = _get_kwarg(call, "_block")
    if isinstance(blk, ast.Tuple) and len(blk.elts) >= 3:
        vals = [e.value if isinstance(e, ast.Constant) else None for e in blk.elts[:3]]
        if isinstance(vals[0], str) and isinstance(vals[2], str):
            idx = int(vals[1]) if isinstance(vals[1], (int, float)) else 0
            return vals[0], idx, vals[2]
    return None


def _flatten_add_chain(node: ast.BinOp) -> List[ast.AST]:
    """迭代展开左递归 `a + b + c` 拼接链，避免超长表达式触发递归栈溢出。"""
    items: List[ast.AST] = []
    curr: ast.AST = node
    while isinstance(curr, ast.BinOp) and isinstance(curr.op, ast.Add):
        items.append(curr.right)
        curr = curr.left
    items.append(curr)
    items.reverse()
    return items


def _eval_template(
    node: Optional[ast.AST],
    sym_table: Dict[str, VarBinding],
    used_vars: Optional[Dict[str, str]] = None,
    strict_static: bool = False,
) -> Optional[str]:
    """将 AST 表达式求值为无损字符串模板，动态变量统一表示为 `{{变量名}}`。

    支持穿透：
    - `lambda: ...`
    - `xbot_visual.sh_str(...)` / `str(...)`
    - `+` 字符串拼接链
    - f-string (`ast.JoinedStr`)
    - 同函数前文已赋值的字符串模板变量
    """
    if node is None:
        return None
    while isinstance(node, ast.Lambda):
        node = node.body

    if isinstance(node, ast.Constant):
        if node.value is None:
            return "" if not strict_static else None
        if isinstance(node.value, str):
            return node.value
        if isinstance(node.value, (int, float, bool)):
            return None if strict_static else str(node.value)
        return None

    if isinstance(node, ast.Name):
        vname = node.id
        binding = sym_table.get(vname)
        if binding and binding.template_str is not None:
            return binding.template_str
        if strict_static:
            return None
        if used_vars is not None:
            used_vars[vname] = binding.origin_expr if binding else "外部/运行时变量"
        return f"{{{{{vname}}}}}"

    if isinstance(node, ast.JoinedStr):
        segs: List[str] = []
        for part in node.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                segs.append(part.value)
            elif isinstance(part, ast.FormattedValue):
                sub = _eval_template(part.value, sym_table, used_vars, strict_static=strict_static)
                if sub is None:
                    return None
                segs.append(sub)
            else:
                sub = _eval_template(part, sym_table, used_vars, strict_static=strict_static)
                if sub is None:
                    return None
                segs.append(sub)
        return "".join(segs)

    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        parts = _flatten_add_chain(node)
        rendered: List[str] = []
        has_str_hint = False
        for p in parts:
            if isinstance(p, (ast.JoinedStr,)) or (
                isinstance(p, ast.Constant) and isinstance(p.value, str)
            ):
                has_str_hint = True
            elif isinstance(p, ast.Call) and _get_dotted_name(p.func) in (
                "xbot_visual.sh_str",
                "str",
            ):
                has_str_hint = True
            elif isinstance(p, ast.Name) and sym_table.get(p.id) and sym_table[p.id].template_str is not None:
                has_str_hint = True

            sub = _eval_template(p, sym_table, used_vars, strict_static=False)
            if sub is None:
                if strict_static:
                    return None
                sub = f"{{{{{_short_unparse(p, 60)}}}}}"
            rendered.append(sub)
        if strict_static and not has_str_hint:
            return None
        return "".join(rendered) if has_str_hint or not strict_static else None

    if isinstance(node, ast.Call):
        fn_name = _get_dotted_name(node.func)
        if fn_name in ("xbot_visual.sh_str", "str") and node.args:
            inner = _eval_template(node.args[0], sym_table, used_vars, strict_static=False)
            return inner
        if strict_static:
            return None
        expr_txt = _short_unparse(node, 60)
        if used_vars is not None:
            used_vars[expr_txt] = "函数调用返回值"
        return f"{{{{{expr_txt}}}}}"

    if strict_static:
        return None
    expr_txt = _short_unparse(node, 60)
    if used_vars is not None:
        used_vars[expr_txt] = "表达式求值"
    return f"{{{{{expr_txt}}}}}"


def _parse_headers_text(headers_str: str) -> Dict[str, str]:
    """解析影刀 `rest_request` 中以 `\\r\\n` 或 `\\n` 分隔的 HTTP 请求头文本。"""
    headers: Dict[str, str] = {}
    if not headers_str:
        return headers
    for raw_line in headers_str.replace("\r\n", "\n").split("\n"):
        line = raw_line.strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        headers[k.strip()] = v.strip()
    return headers


def _split_top_level_form_pairs(body_str: str) -> List[Tuple[str, str]]:
    """在保护未转义 JSON `{...}` / `[...]` 与双引号的前提下拆分 `k=v&k2=v2` 表单串。"""
    pairs: List[Tuple[str, str]] = []
    if not body_str:
        return pairs

    buf: List[str] = []
    in_quotes = False
    escape = False
    brace_depth = 0
    bracket_depth = 0

    for ch in body_str:
        if escape:
            buf.append(ch)
            escape = False
            continue
        if ch == "\\":
            buf.append(ch)
            if in_quotes:
                escape = True
            continue
        if ch == '"':
            in_quotes = not in_quotes
            buf.append(ch)
            continue
        if not in_quotes:
            if ch == "{":
                brace_depth += 1
            elif ch == "}" and brace_depth > 0:
                brace_depth -= 1
            elif ch == "[":
                bracket_depth += 1
            elif ch == "]" and bracket_depth > 0:
                bracket_depth -= 1
            elif ch == "&" and brace_depth == 0 and bracket_depth == 0:
                seg = "".join(buf)
                buf = []
                if "=" in seg:
                    k, v = seg.split("=", 1)
                    pairs.append((urllib.parse.unquote(k), v))
                elif seg:
                    pairs.append((urllib.parse.unquote(seg), ""))
                continue
        buf.append(ch)

    tail = "".join(buf)
    if tail:
        if "=" in tail:
            k, v = tail.split("=", 1)
            pairs.append((urllib.parse.unquote(k), v))
        else:
            pairs.append((urllib.parse.unquote(tail), ""))
    return pairs


def _try_parse_json_str(text: str) -> Tuple[bool, Any]:
    """尝试把字符串解析为 JSON（支持 URL 编码还原与未加引号的 `{{变量}}` 占位容错）。"""
    s = text.strip()
    if not s:
        return False, text

    candidates = [s]
    if "%" in s:
        unq = urllib.parse.unquote(s).strip()
        if unq != s:
            candidates.append(unq)

    for cand in candidates:
        if not (
            (cand.startswith("{") and cand.endswith("}"))
            or (cand.startswith("[") and cand.endswith("]"))
        ):
            continue
        try:
            return True, json.loads(cand)
        except Exception:
            # 容错处理未加引号的动态变量占位，如 `"count":{{cnt}}`
            patched = _RE_UNQUOTED_PLACEHOLDER_IN_JSON.sub(r'\1"\2"', cand)
            if patched != cand:
                try:
                    return True, json.loads(patched)
                except Exception:
                    pass
    return False, text


def _deep_unpack_json(value: Any, depth: int = 0, max_depth: int = 6) -> Any:
    """递归解包多层转义的 JSON 字符串（例如 `__CALLBACKPARAM` -> `Args` -> `rpt_config`）。"""
    if depth >= max_depth:
        return value

    if isinstance(value, str):
        ok, parsed = _try_parse_json_str(value)
        if ok:
            return _deep_unpack_json(parsed, depth + 1, max_depth)
        if "%" in value:
            return urllib.parse.unquote(value)
        return value

    if isinstance(value, list):
        return [_deep_unpack_json(item, depth + 1, max_depth) for item in value]

    if isinstance(value, dict):
        return {k: _deep_unpack_json(v, depth + 1, max_depth) for k, v in value.items()}

    return value


def _looks_like_column_list(obj: Any) -> bool:
    """判断一个列表是否为报表导出列配置数组（如 `rpt_config` 或 `ExportExcelByCondition` 列定义）。"""
    if not isinstance(obj, list) or len(obj) < 2:
        return False
    if not all(isinstance(x, dict) for x in obj):
        return False
    col_like = 0
    for item in obj:
        keys = set(item.keys())
        if (
            ("id" in keys and ("text" in keys or "defaultText" in keys or "visible" in keys))
            or ("field" in keys and ("title" in keys or "name" in keys))
            or ("col" in keys and "name" in keys)
        ):
            col_like += 1
    return col_like >= max(2, int(len(obj) * 0.6))


def _extract_column_configs(unpacked_obj: Any, path_prefix: str = "body") -> List[Dict[str, Any]]:
    """从多层解包后的结构中递归搜集全部报表列配置清单。"""
    found: List[Dict[str, Any]] = []

    def _walk(curr: Any, curr_path: str) -> None:
        if _looks_like_column_list(curr):
            cols_summary: List[Dict[str, Any]] = []
            data_col_names: List[str] = []
            index_col_count = 0
            for idx, col in enumerate(curr):
                is_idx = bool(col.get("is_index", False))
                col_id = str(col.get("id", col.get("field", "")) or "")
                col_title = str(
                    col.get("text")
                    or col.get("defaultText")
                    or col.get("title")
                    or col.get("name")
                    or col_id
                    or ""
                )
                visible = col.get("visible", True)
                if is_idx:
                    index_col_count += 1
                else:
                    label = col_title if (not col_id or col_title == col_id) else f"{col_title}({col_id})"
                    data_col_names.append(label)
                cols_summary.append(
                    {
                        "pos": idx,
                        "index": col.get("index", idx),
                        "id": col_id,
                        "title": col_title,
                        "is_index": is_idx,
                        "visible": visible,
                    }
                )
            found.append(
                {
                    "json_path": curr_path,
                    "total_items": len(curr),
                    "index_col_count": index_col_count,
                    "data_col_count": len(curr) - index_col_count,
                    "data_col_labels": data_col_names,
                    "columns_brief": cols_summary,
                    "raw_columns": curr,
                }
            )
            return

        if isinstance(curr, dict):
            for k, v in curr.items():
                _walk(v, f"{curr_path}.{k}")
        elif isinstance(curr, list):
            for i, v in enumerate(curr):
                _walk(v, f"{curr_path}[{i}]")

    _walk(unpacked_obj, path_prefix)
    return found


def _scan_payload_hazards(
    url_str: str, headers_dict: Dict[str, str], raw_body: str, unpacked_body: Any
) -> List[str]:
    """自动扫描请求 URL、Headers、Body 中残留的抓包硬编码隐患。"""
    hazards: List[str] = []
    seen: Set[str] = set()

    def _add(msg: str) -> None:
        if msg not in seen:
            seen.add(msg)
            hazards.append(msg)

    # 1. URL / Referer / Body 中的硬编码时间戳与公司/店铺 ID
    sources = [("URL", url_str), ("Body", raw_body)]
    for hk, hv in headers_dict.items():
        if hk.lower() in ("referer", "origin", "cookie"):
            sources.append((f"Header[{hk}]", hv))

    for label, text in sources:
        if not text:
            continue
        for m in _RE_HARDCODED_TS.finditer(text):
            _add(
                f"{label} 存在写死的时间戳 `{m.group('key')}={m.group('val')}`，迁移时应改为动态时间戳"
            )
        for m in _RE_HARDCODED_ID.finditer(text):
            _add(
                f"{label} 存在写死的租户/店铺标识 `{m.group('key')}={m.group('val')}`，迁移时应改为动态提取或配置读取"
            )
        for m in _RE_HARDCODED_PAGE_CNT.finditer(text):
            _add(
                f"{label} 存在写死的分页条数 `{m.group('key')}={m.group('val')}`，建议确认是否应传入前序查询总条数"
            )
        for m in _RE_HARDCODED_VIEWSTATE.finditer(text):
            _add(
                f"{label} 存在写死的静态 `__VIEWSTATE` 令牌，建议确认是否需先通过 GET 页面动态提取"
            )

    # 2. 扫描解包后的 search 过滤条件中是否写死 shop_id / co_id 等纯数字串
    def _walk_filters(obj: Any, loc: str) -> None:
        if isinstance(obj, dict):
            k_field = obj.get("k")
            v_field = obj.get("v")
            if isinstance(k_field, str) and isinstance(v_field, (str, int)):
                v_str = str(v_field).strip()
                if (
                    any(tok in k_field.lower() for tok in ("shop_id", "co_id", "wms_co_id", "seller_id"))
                    and v_str
                    and "{{" not in v_str
                    and re.fullmatch(r"\d+(?:,\d+)*", v_str)
                ):
                    _add(
                        f"{loc} 筛选条件 `{k_field}` 写死了固定 ID 值 `{v_str}`，请核实是否为单客户硬编码残留"
                    )
            for dk, dv in obj.items():
                if (
                    isinstance(dk, str)
                    and any(tok in dk.lower() for tok in ("owner_co_id", "authorize_co_id", "shop_id"))
                    and isinstance(dv, (str, int))
                    and str(dv).strip()
                    and "{{" not in str(dv)
                    and re.fullmatch(r"\d{4,}(?:,\d{4,})*", str(dv).strip())
                ):
                    _add(f"{loc}.{dk} 写死了固定数值 `{dv}`，请核实是否需动态化")
                _walk_filters(dv, f"{loc}.{dk}")
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                _walk_filters(item, f"{loc}[{idx}]")

    _walk_filters(unpacked_body, "Body")
    return hazards


class ExtensionMetadataResolver:
    """按需读取并缓存 `<project>/xbot_extensions/<activity>/package.json`，缺失时自动回退至 `_block` 元信息。"""

    def __init__(self, project_root: Path) -> None:
        self.ext_root = project_root / "xbot_extensions"
        self.ext_dir_exists = self.ext_root.is_dir()
        self._pkg_cache: Dict[str, Optional[Dict[str, Any]]] = {}
        self._flow_io_cache: Dict[Tuple[str, str], Dict[str, Any]] = {}

    def resolve(
        self,
        activity_code: str,
        sub_target: str,
        block_label: Optional[str] = None,
    ) -> Dict[str, Any]:
        pkg_dir = self.ext_root / activity_code
        if activity_code not in self._pkg_cache:
            pkg_json_path = pkg_dir / "package.json"
            if pkg_json_path.is_file():
                try:
                    self._pkg_cache[activity_code] = _read_json_file(pkg_json_path)
                except Exception:
                    self._pkg_cache[activity_code] = None
            else:
                self._pkg_cache[activity_code] = None

        raw_pkg = self._pkg_cache[activity_code]
        pkg_data = raw_pkg or {}
        has_pkg_json = raw_pkg is not None

        pkg_cn_name = str(
            pkg_data.get("name")
            or _KNOWN_EXTENSION_PACKAGES.get(activity_code)
            or activity_code
        )
        pkg_desc = str(pkg_data.get("description") or "")
        ext_deps = list(pkg_data.get("external_dependencies") or [])

        flow_cn_name = ""
        flow_kind = "Unknown"
        for fitem in pkg_data.get("flows") or []:
            if str(fitem.get("filename")) == sub_target:
                raw_name = str(fitem.get("name") or sub_target)
                flow_cn_name = pkg_cn_name if raw_name == "main" and pkg_cn_name else raw_name
                flow_kind = str(fitem.get("kind") or "Visual")
                break

        # 优雅降级：工程未附带 xbot_extensions/ 目录时，直接采用调用处 _block[2] 的中文积木标题
        clean_blk = (block_label or "").strip()
        if not flow_cn_name:
            if clean_blk and not clean_blk.startswith("xbot_"):
                flow_cn_name = clean_blk
            else:
                flow_cn_name = sub_target

        cache_key = (activity_code, sub_target)
        if cache_key not in self._flow_io_cache:
            self._flow_io_cache[cache_key] = self._inspect_ext_source(pkg_dir / f"{sub_target}.py", pkg_dir)

        io_meta = self._flow_io_cache[cache_key]
        src_file = str(pkg_dir / f"{sub_target}.py") if (pkg_dir / f"{sub_target}.py").is_file() else None
        local_assets = {
            "invoked_modules": io_meta.get("invoked_modules", []),
            "resource_files": io_meta.get("resource_files", []),
        }
        has_local_source = bool(src_file or local_assets["invoked_modules"] or local_assets["resource_files"])
        migration_hint = _infer_xinge_extension_hint(
            activity_code, flow_cn_name, sub_target, has_local_source=has_local_source
        )
        return {
            "activity_code": activity_code,
            "package_name": pkg_cn_name,
            "package_description": pkg_desc,
            "target": sub_target,
            "instruction_name": flow_cn_name,
            "kind": flow_kind,
            "metadata_source": "xbot_extensions/package.json" if has_pkg_json else "_block_fallback",
            "source_file": src_file,
            "local_assets": local_assets,
            "declared_inputs": io_meta.get("inputs", []),
            "declared_outputs": io_meta.get("outputs", []),
            "external_dependencies": ext_deps,
            "xinge_migration_hint": migration_hint,
        }

    @staticmethod
    def _inspect_ext_source(py_path: Path, pkg_dir: Optional[Path] = None) -> Dict[str, Any]:
        """定点解析单个扩展子流程源码的出入参，以及内部引用的同包 Python 模块与 resources 资源文件。"""
        if not py_path.is_file():
            assets = _collect_app_resource_files(pkg_dir, pkg_dir) if pkg_dir else []
            return {"inputs": [], "outputs": [], "invoked_modules": [], "resource_files": assets}
        try:
            tree = _parse_ast_quiet(_read_export_text(py_path), filename=str(py_path))
        except Exception:
            return {"inputs": [], "outputs": [], "invoked_modules": [], "resource_files": []}

        base_dir = pkg_dir or py_path.parent
        inputs: List[str] = []
        outputs: List[str] = []
        invoked_modules: List[Dict[str, str]] = []
        resource_files: List[Dict[str, Any]] = []
        seen_mods: Set[Tuple[str, str]] = set()
        seen_res: Set[str] = set()

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                call_name = _get_dotted_name(node.func)
                if (
                    isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "args"
                    and node.func.attr == "get"
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                ):
                    k = node.args[0].value
                    if k not in inputs:
                        inputs.append(k)
                elif call_name == "xbot_visual.process.invoke_module":
                    kw_map = {kw.arg: kw.value for kw in node.keywords if kw.arg}
                    mod_node = kw_map.get("module")
                    fn_node = kw_map.get("function")
                    mod_name = _eval_template(mod_node, {}, strict_static=True) or ""
                    fn_name = _eval_template(fn_node, {}, strict_static=True) or ""
                    if mod_name and (mod_name, fn_name) not in seen_mods:
                        seen_mods.add((mod_name, fn_name))
                        rel_parts = [p for p in mod_name.strip().lstrip(".").split(".") if p]
                        if not rel_parts or not all(p.isidentifier() for p in rel_parts):
                            continue
                        cand = base_dir.joinpath(*rel_parts).with_suffix(".py")
                        if not cand.is_file():
                            cand_init = base_dir.joinpath(*rel_parts, "__init__.py")
                            if cand_init.is_file():
                                cand = cand_init
                        invoked_modules.append(
                            {
                                "module": mod_name,
                                "function": fn_name,
                                "file_path": str(cand) if cand.is_file() else "",
                            }
                        )
                elif call_name == "xbot_visual.resourcesfile.get_resourcesfile_path":
                    kw_map = {kw.arg: kw.value for kw in node.keywords if kw.arg}
                    fn_arg = kw_map.get("file_name") or (node.args[0] if node.args else None)
                    res_name = _eval_template(fn_arg, {}, strict_static=True) or ""
                    if res_name and (Path(res_name).is_absolute() or ".." in Path(res_name).parts):
                        continue
                    if res_name and res_name not in seen_res:
                        seen_res.add(res_name)
                        cand_res = base_dir / "resources" / res_name
                        if not cand_res.is_file():
                            cand_alt = base_dir / res_name
                            if cand_alt.is_file():
                                cand_res = cand_alt
                        resource_files.append(
                            {
                                "file_name": res_name,
                                "file_path": str(cand_res) if cand_res.is_file() else "",
                                "byte_size": cand_res.stat().st_size if cand_res.is_file() else 0,
                            }
                        )
            elif (
                isinstance(node, ast.Assign)
                and any(
                    isinstance(t, ast.Subscript)
                    and isinstance(t.value, ast.Name)
                    and t.value.id == "args"
                    for t in node.targets
                )
            ):
                for t in node.targets:
                    if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "args":
                        slc = _unwrap_slice(t.slice)
                        if isinstance(slc, ast.Constant) and isinstance(slc.value, str):
                            if slc.value not in outputs:
                                outputs.append(slc.value)
        # 一些扩展的资源名只在被调 Python 模块中拼出。只列同包路径，不执行脚本。
        for item in _collect_app_resource_files(base_dir, base_dir):
            if item["file_name"] not in seen_res:
                resource_files.append(item)
        return {
            "inputs": inputs,
            "outputs": outputs,
            "invoked_modules": invoked_modules,
            "resource_files": resource_files,
        }


def _format_py_func_signature(fn: ast.FunctionDef) -> str:
    """将 `ast.FunctionDef` 格式化为紧凑可读的函数签名字符串。"""
    pos_args = list(getattr(fn.args, "posonlyargs", [])) + list(fn.args.args)
    defaults = list(fn.args.defaults)
    num_no_default = len(pos_args) - len(defaults)

    parts: List[str] = []
    for idx, arg in enumerate(pos_args):
        if idx >= num_no_default:
            d_node = defaults[idx - num_no_default]
            parts.append(f"{arg.arg}={_short_unparse(d_node, 40)}")
        else:
            parts.append(arg.arg)
    if fn.args.vararg:
        parts.append(f"*{fn.args.vararg.arg}")
    for kw_arg, kw_def in zip(fn.args.kwonlyargs, fn.args.kw_defaults):
        if kw_def is not None:
            parts.append(f"{kw_arg.arg}={_short_unparse(kw_def, 40)}")
        else:
            parts.append(kw_arg.arg)
    if fn.args.kwarg:
        parts.append(f"**{fn.args.kwarg.arg}")
    return f"def {fn.name}({', '.join(parts)})"


class CustomModuleResolver:
    """按需解析 `xbot_robot/` 下的自定义 Python 模块（如 `module2.py`、`tool.py`）与魔法指令（`magic_activities/*.py`）。"""

    def __init__(self, robot_dir: Path) -> None:
        self.robot_dir = robot_dir
        self._module_cache: Dict[str, Dict[str, Any]] = {}

    def _load_module_meta(self, module_spec: str) -> Dict[str, Any]:
        norm_spec = module_spec.strip().lstrip(".")
        if norm_spec in self._module_cache:
            return self._module_cache[norm_spec]

        rel_parts = [p for p in norm_spec.split(".") if p]
        py_file = self.robot_dir.joinpath(*rel_parts).with_suffix(".py")
        if not py_file.is_file():
            init_candidate = self.robot_dir.joinpath(*rel_parts, "__init__.py")
            if init_candidate.is_file():
                py_file = init_candidate

        if not py_file.is_file():
            # 检查是否仅存在编译后的 __pycache__/*.pyc（部分导出魔法指令可能不含 .py 源码）
            parent_dir = self.robot_dir.joinpath(*rel_parts[:-1]) if len(rel_parts) > 1 else self.robot_dir
            mod_stem = rel_parts[-1] if rel_parts else norm_spec
            pycache_dir = parent_dir / "__pycache__"
            has_pyc = bool(pycache_dir.is_dir() and list(pycache_dir.glob(f"{mod_stem}.*.pyc")))
            meta = {
                "exists": False,
                "source_status": "only_pyc_no_py" if has_pyc else "missing",
                "file_path": None,
                "imports": [],
                "functions": {},
            }
            self._module_cache[norm_spec] = meta
            return meta

        try:
            source = _read_export_text(py_file)
            src_lines = source.splitlines()
            tree = _parse_ast_quiet(source, filename=str(py_file))
        except Exception as exc:
            meta = {
                "exists": True,
                "source_status": f"parse_error: {exc}",
                "file_path": str(py_file),
                "imports": [],
                "functions": {},
            }
            self._module_cache[norm_spec] = meta
            return meta

        non_xbot_imports: List[str] = []
        funcs: Dict[str, Dict[str, Any]] = {}
        prev_top_comment: str = ""

        for stmt in tree.body:
            if (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            ):
                prev_top_comment = stmt.value.value.strip()
                continue

            if isinstance(stmt, ast.Import):
                kept = [
                    (f"{a.name} as {a.asname}" if a.asname else a.name)
                    for a in stmt.names
                    if a.name.split(".")[0] not in ("xbot", "xbot_visual", "xbot_extensions")
                ]
                if kept:
                    non_xbot_imports.append(f"import {', '.join(kept)}")
                prev_top_comment = ""
                continue

            if isinstance(stmt, ast.ImportFrom):
                mod_name = stmt.module or ""
                root_mod = mod_name.split(".")[0] if mod_name else ""
                if stmt.level == 0 and root_mod not in ("xbot", "xbot_visual", "xbot_extensions"):
                    names_str = ", ".join(
                        (f"{a.name} as {a.asname}" if a.asname else a.name) for a in stmt.names
                    )
                    non_xbot_imports.append(f"from {mod_name} import {names_str}")
                prev_top_comment = ""
                continue

            if isinstance(stmt, ast.FunctionDef):
                doc = (ast.get_docstring(stmt) or "").strip() or prev_top_comment
                prev_top_comment = ""
                start_ln = stmt.lineno
                end_ln = getattr(stmt, "end_lineno", None) or start_ln
                total_fn_lines = max(1, end_ln - start_ln + 1)
                raw_snippet_lines = src_lines[start_ln - 1 : min(end_ln, start_ln - 1 + 45)]
                snippet = "\n".join(raw_snippet_lines)
                if total_fn_lines > 45:
                    snippet += f"\n    # ... 其余 {total_fn_lines - 45} 行已省略（详见源文件 L{start_ln}-L{end_ln}）"

                called_local_names: List[str] = []
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name):
                        if sub.func.id != stmt.name and sub.func.id not in called_local_names:
                            called_local_names.append(sub.func.id)

                funcs[stmt.name] = {
                    "signature": _format_py_func_signature(stmt),
                    "docstring": doc,
                    "lineno": start_ln,
                    "end_lineno": end_ln,
                    "line_count": total_fn_lines,
                    "source_snippet": snippet,
                    "called_names": called_local_names,
                }
                continue

            prev_top_comment = ""

        # 关联同模块内部被调辅助函数的签名
        for fmeta in funcs.values():
            fmeta["internal_helpers"] = [
                funcs[cname]["signature"]
                for cname in fmeta.pop("called_names", [])
                if cname in funcs and cname != "main"
            ]

        meta = {
            "exists": True,
            "source_status": "ok",
            "file_path": str(py_file),
            "imports": non_xbot_imports,
            "functions": funcs,
        }
        self._module_cache[norm_spec] = meta
        return meta

    def resolve(self, module_spec: str, func_name: str, block_label: Optional[str] = None) -> Dict[str, Any]:
        meta = self._load_module_meta(module_spec)
        kind = "magic_activity" if "magic_activities" in module_spec else "custom_python_module"
        fn_meta = meta["functions"].get(func_name)
        return {
            "module": module_spec,
            "function": func_name,
            "kind": kind,
            "block_label": block_label or "",
            "source_status": meta["source_status"],
            "source_file": meta["file_path"],
            "module_imports": meta["imports"],
            "signature": fn_meta["signature"] if fn_meta else f"def {func_name}(...)",
            "docstring": fn_meta["docstring"] if fn_meta else "",
            "func_lineno": fn_meta["lineno"] if fn_meta else None,
            "func_line_count": fn_meta["line_count"] if fn_meta else None,
            "source_snippet": fn_meta["source_snippet"] if fn_meta else None,
            "internal_helpers": fn_meta["internal_helpers"] if fn_meta else [],
        }


def _extract_selectors_from_xml(
    xml_path: Path, selector_names: Set[str]
) -> Dict[str, Dict[str, Any]]:
    """仅从 `selectorsV2.xml` 中按需提取被引用的选择器节点定义。"""
    result: Dict[str, Dict[str, Any]] = {}
    if not selector_names or not xml_path.is_file():
        return result

    try:
        raw_xml = _read_export_text(xml_path)
        root = ET.fromstring(raw_xml)
    except Exception as exc:
        return {"__parse_error__": {"error": str(exc), "xml_path": str(xml_path)}}

    def _strip_ns(tag: str) -> str:
        return tag.split("}", 1)[1] if "}" in tag else tag

    def _clean_attrs(attrib: Dict[str, str]) -> Dict[str, str]:
        cleaned: Dict[str, str] = {}
        for k, v in attrib.items():
            short_k = k.split("}", 1)[1] if "}" in k else k
            if short_k == "screenshot" or short_k == "icon":
                continue
            cleaned[short_k] = html.unescape(v)
        return cleaned

    for group in root.iter():
        if group is not root and _strip_ns(group.tag) != "group":
            continue
        group_tag = _strip_ns(group.tag)
        candidates = list(group)
        group_name = group.attrib.get("name", "") if group_tag == "group" else ""
        for sel in candidates:
            if _strip_ns(sel.tag) != "selector":
                continue
            sname = sel.attrib.get("name", "")
            if sname not in selector_names:
                continue
            layers: List[Dict[str, Any]] = []
            xpath_parts: List[str] = []
            for layer in list(sel):
                ltag = _strip_ns(layer.tag)
                lattrs = _clean_attrs(layer.attrib)
                opt_attrs: Dict[str, str] = {}
                for child in list(layer):
                    if _strip_ns(child.tag) == "optional":
                        opt_attrs.update(_clean_attrs(child.attrib))
                merged = {**opt_attrs, **lattrs}
                layers.append({"kind": ltag, "attributes": merged})

                if ltag == "web":
                    html_tag = merged.get("name", "*")
                    if merged.get("id"):
                        xpath_parts.append(f"//{html_tag}[@id='{merged['id']}']")
                    elif merged.get("innerText"):
                        xpath_parts.append(f"//{html_tag}[normalize-space()='{merged['innerText']}']")
                    elif merged.get("class"):
                        xpath_parts.append(f"{html_tag}[@class='{merged['class']}']")
                    else:
                        xpath_parts.append(html_tag)

            xpath_hint = sel.attrib.get("xpath") or sel.attrib.get("value") or ""
            if not xpath_hint and xpath_parts:
                raw_join = "/".join(xpath_parts).replace("///", "//")
                xpath_hint = raw_join if raw_join.startswith("//") else "//" + raw_join

            result[sname] = {
                "group": group_name,
                "type": sel.attrib.get("type", ""),
                "framework": sel.attrib.get("framework", ""),
                "winTitle": sel.attrib.get("winTitle", ""),
                "xpath_hint": xpath_hint,
                "layers": layers,
            }

    return result


def _find_upstream_flow_keys(
    xbot_robot_dir: Path, target_stem: str, flow_name_map: Dict[str, str]
) -> List[Dict[str, Any]]:
    """毫秒级反查同目录上游主控流程（如 `process8.py`）调用目标子流程时传入的真实后台流程 KEY。"""
    if not xbot_robot_dir.is_dir() or not target_stem:
        return []

    key_names = ("流程KEY", "流程key", "当前流程", "flow_name")
    quoted_double = f'"{target_stem}"'
    quoted_single = f"'{target_stem}'"

    def _unwrap_expr(expr: Optional[ast.AST]) -> Optional[ast.AST]:
        curr = expr
        while curr is not None:
            if isinstance(curr, ast.Lambda):
                curr = curr.body
            elif isinstance(curr, ast.Call) and _get_dotted_name(curr.func) in (
                "xbot_visual.sh_str",
                "str",
            ) and curr.args:
                curr = curr.args[0]
            else:
                break
        return curr

    def _dict_val_node(dict_node: Optional[ast.AST], keys: Tuple[str, ...]) -> Optional[ast.AST]:
        if not isinstance(dict_node, ast.Dict):
            return None
        for dk, dv in zip(dict_node.keys, dict_node.values):
            if isinstance(dk, ast.Constant) and isinstance(dk.value, str) and dk.value in keys:
                return dv
        return None

    def _extract_const_str(expr: Optional[ast.AST]) -> Optional[str]:
        unwrapped = _unwrap_expr(expr)
        if isinstance(unwrapped, ast.Constant) and isinstance(unwrapped.value, str):
            val = unwrapped.value.strip()
            return val if val else None
        return None

    results: List[Dict[str, Any]] = []
    seen_pairs: Set[Tuple[str, str]] = set()

    for py_path in [xbot_robot_dir / "main.py"] + sorted(xbot_robot_dir.glob("process*.py")):
        if py_path.stem == target_stem:
            continue
        try:
            text = _read_export_text(py_path)
        except Exception:
            continue
        # 原始文本快筛：绝大多数无关子流程直接 O(1) 跳过，通常仅命中 1 个主控调度文件
        if quoted_double not in text and quoted_single not in text:
            continue
        try:
            tree = _parse_ast_quiet(text, filename=str(py_path))
        except SyntaxError:
            continue

        caller_title = flow_name_map.get(py_path.stem, py_path.stem)
        var_flow_key: Dict[str, Tuple[str, int]] = {}

        def _check_target_call(call_node: ast.Call) -> None:
            if _get_dotted_name(call_node.func) != "xbot_visual.process.run":
                return
            package = _extract_const_str(_get_kwarg(call_node, "package"))
            if package and package not in ("__name__", "xbot_robot", "__main__"):
                return
            proc_val = _extract_const_str(_get_kwarg(call_node, "process"))
            if proc_val not in (target_stem, f"{target_stem}.py"):
                return
            inputs_node = _get_kwarg(call_node, "inputs")
            fk_node = _dict_val_node(inputs_node, key_names)
            if fk_node is None:
                return
            unwrapped = _unwrap_expr(fk_node)
            resolved_key: Optional[str] = None
            if isinstance(unwrapped, ast.Constant) and isinstance(unwrapped.value, str):
                resolved_key = unwrapped.value.strip() or None
            elif isinstance(unwrapped, ast.Name):
                bound = var_flow_key.get(unwrapped.id)
                if bound:
                    resolved_key = bound[0]
            if resolved_key:
                pair = (resolved_key, py_path.name)
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    results.append(
                        {
                            "flow_key": resolved_key,
                            "caller_file": py_path.name,
                            "caller_title": caller_title,
                            "line": getattr(call_node, "lineno", 1),
                        }
                    )

        def _record_assign(stmt: ast.Assign) -> None:
            val = stmt.value
            if isinstance(val, ast.Call):
                fn_name = _get_dotted_name(val.func)
                if fn_name == "xbot_visual.process.run":
                    _check_target_call(val)
                    inputs_node = _get_kwarg(val, "inputs")
                    curr_key = _extract_const_str(_dict_val_node(inputs_node, ("当前流程",) + key_names))
                    if curr_key:
                        outputs_node = _get_kwarg(val, "outputs")
                        out_names: List[str] = []
                        if isinstance(outputs_node, (ast.List, ast.Tuple)):
                            out_names = [
                                e.value if isinstance(e, ast.Constant) and isinstance(e.value, str) else ""
                                for e in outputs_node.elts
                            ]
                        for tgt in stmt.targets:
                            if isinstance(tgt, ast.Name):
                                var_flow_key[tgt.id] = (curr_key, stmt.lineno)
                            elif isinstance(tgt, (ast.Tuple, ast.List)):
                                matched_any = False
                                if len(out_names) == len(tgt.elts):
                                    for o_name, t_elt in zip(out_names, tgt.elts):
                                        if isinstance(t_elt, ast.Name) and any(
                                            tok in o_name.lower() for tok in ("key", "flow", "流程")
                                        ):
                                            var_flow_key[t_elt.id] = (curr_key, stmt.lineno)
                                            matched_any = True
                                if not matched_any:
                                    for t_elt in tgt.elts:
                                        if isinstance(t_elt, ast.Name):
                                            var_flow_key[t_elt.id] = (curr_key, stmt.lineno)
                    return
                if fn_name == "xbot_visual.programing.variable":
                    lit = _extract_const_str(_get_kwarg(val, "value"))
                    if lit:
                        for tgt in stmt.targets:
                            if isinstance(tgt, ast.Name):
                                var_flow_key[tgt.id] = (lit, stmt.lineno)
                    return
            lit_direct = _extract_const_str(val)
            if lit_direct:
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name):
                        var_flow_key[tgt.id] = (lit_direct, stmt.lineno)

        def _walk_ordered(stmts: List[ast.stmt]) -> None:
            for st in stmts:
                if isinstance(st, ast.Assign):
                    _record_assign(st)
                elif isinstance(st, ast.Expr) and isinstance(st.value, ast.Call):
                    _check_target_call(st.value)
                elif isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _walk_ordered(st.body)
                elif isinstance(st, (ast.For, ast.AsyncFor, ast.While)):
                    _walk_ordered(st.body)
                    _walk_ordered(st.orelse)
                elif isinstance(st, ast.If):
                    _walk_ordered(st.body)
                    _walk_ordered(st.orelse)
                elif isinstance(st, ast.Try):
                    _walk_ordered(st.body)
                    for h in st.handlers:
                        _walk_ordered(h.body)
                    _walk_ordered(st.orelse)
                    _walk_ordered(st.finalbody)
                elif isinstance(st, (ast.With, ast.AsyncWith)):
                    _walk_ordered(st.body)

        _walk_ordered(tree.body)

    return results


def _parse_yingdao_flow(
    file_path: Path,
    robot_dir: Path,
    project_root: Path,
    pkg_flows_by_filename: Dict[str, Dict[str, Any]],
    ext_resolver: ExtensionMetadataResolver,
    mod_resolver: CustomModuleResolver,
    call_stack: Set[Path],
    subflow_cache: Dict[Path, Dict[str, Any]],
    req_counter: List[int],
    dump_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """用 Python AST 深度解析单个影刀 `processN.py`，递归追踪被调同包辅助子流程与自定义 Python 模块。"""
    resolved_file = file_path.resolve()
    source = _read_export_text(resolved_file)
    line_count = source.count("\n") + 1
    byte_size = resolved_file.stat().st_size
    tree = _parse_ast_quiet(source, filename=str(resolved_file))
    call_stack.add(resolved_file)

    stem = resolved_file.stem
    pkg_entry = pkg_flows_by_filename.get(stem, {})
    flow_cn_name = str(pkg_entry.get("name") or stem)
    flow_group = pkg_entry.get("groupName")

    sym_table: Dict[str, VarBinding] = {}
    inputs: Dict[str, Dict[str, Any]] = {}
    outputs: List[Dict[str, str]] = []
    glv_reads: Set[str] = set()
    glv_writes: Set[str] = set()
    selectors_used: Set[str] = set()
    semantic_traps: List[str] = []
    steps: List[Dict[str, Any]] = []
    http_requests: List[Dict[str, Any]] = []
    extension_calls: List[Dict[str, Any]] = []
    subflow_calls: List[Dict[str, Any]] = []
    custom_module_calls: List[Dict[str, Any]] = []
    js_executions: List[Dict[str, Any]] = []

    # 记录通过 Python import 直接引入的同目录自定义模块/魔法指令别名
    direct_local_mod_aliases: Dict[str, str] = {}
    direct_local_func_aliases: Dict[str, Tuple[str, str]] = {}
    for top_node in ast.walk(tree):
        if isinstance(top_node, ast.ImportFrom):
            mod_raw = top_node.module or ""
            if top_node.level > 0:
                if mod_raw == "magic_activities":
                    for alias in top_node.names:
                        direct_local_mod_aliases[alias.asname or alias.name] = f"magic_activities.{alias.name}"
                elif mod_raw.startswith("magic_activities."):
                    for alias in top_node.names:
                        direct_local_func_aliases[alias.asname or alias.name] = (mod_raw, alias.name)
                elif not mod_raw:
                    for alias in top_node.names:
                        if alias.name != "package" and (robot_dir / f"{alias.name}.py").is_file():
                            direct_local_mod_aliases[alias.asname or alias.name] = alias.name
                elif mod_raw != "package" and (robot_dir / f"{mod_raw}.py").is_file():
                    for alias in top_node.names:
                        direct_local_func_aliases[alias.asname or alias.name] = (mod_raw, alias.name)
        elif isinstance(top_node, ast.Import):
            for alias in top_node.names:
                if alias.name.startswith("magic_activities."):
                    direct_local_mod_aliases[alias.asname or alias.name] = alias.name

    # 收集全树引用的 selector / glv 读写
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = _get_dotted_name(node.func)
            if fn in ("package.selector", "package.image_selector") and node.args:
                if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    selectors_used.add(node.args[0].value)
        elif isinstance(node, ast.Subscript):
            owner = _get_dotted_name(node.value)
            if owner in ("glv", "package.variables"):
                slc = _unwrap_slice(node.slice)
                if isinstance(slc, ast.Constant) and isinstance(slc.value, str):
                    if isinstance(node.ctx, ast.Store):
                        glv_writes.add(slc.value)
                    else:
                        glv_reads.add(slc.value)

    main_fn: Optional[ast.FunctionDef] = None
    for top in tree.body:
        if isinstance(top, ast.FunctionDef) and top.name == "main":
            main_fn = top
            break

    def _extract_assign_targets(stmt: ast.AST) -> List[str]:
        names: List[str] = []
        if isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                if isinstance(t, ast.Name) and t.id != "_":
                    names.append(t.id)
                elif isinstance(t, ast.Tuple):
                    for elt in t.elts:
                        if isinstance(elt, ast.Name) and elt.id != "_":
                            names.append(elt.id)
        return names

    def _record_step(lineno: int, depth: int, action: str, detail: str, target_vars: List[str]) -> None:
        lhs = f" -> {', '.join(target_vars)}" if target_vars else ""
        steps.append(
            {
                "line": lineno,
                "depth": depth,
                "action": action,
                "detail": f"{detail}{lhs}",
            }
        )

    def _handle_call(call: ast.Call, lineno: int, depth: int, target_vars: List[str]) -> None:
        fn_name = _get_dotted_name(call.func)
        blk = _extract_block_meta(call)
        blk_title = blk[2] if blk else fn_name

        # 1) 入参读取 args.get(...)
        if fn_name == "args.get" and call.args and isinstance(call.args[0], ast.Constant):
            param_key = str(call.args[0].value)
            default_type = (
                type(call.args[1].value).__name__
                if len(call.args) > 1 and isinstance(call.args[1], ast.Constant)
                else "expr"
            )
            var_name = target_vars[0] if target_vars else param_key
            inputs[param_key] = {"var_name": var_name, "default_type": default_type, "line": lineno}
            sym_table[var_name] = VarBinding(
                name=var_name, origin_expr=f'args.get("{param_key}")', template_str=None, lineno=lineno
            )
            return

        # 2) programing.variable 变量定义（穿透 lambda 与静态拼接模板）
        if fn_name == "xbot_visual.programing.variable":
            val_node = _get_kwarg(call, "value")
            static_tpl = _eval_template(val_node, sym_table, strict_static=True)
            origin = _short_unparse(val_node, 100)
            for tv in target_vars:
                sym_table[tv] = VarBinding(
                    name=tv, origin_expr=origin, template_str=static_tpl, lineno=lineno
                )
            _record_step(lineno, depth, blk_title, f"设置变量 `{', '.join(target_vars)}` = `{origin}`", [])
            return

        # 3) HTTP rest_request 深度解包
        if fn_name == "xbot_visual.web_service.rest_request":
            req_counter[0] += 1
            req_idx = req_counter[0]
            used_vars: Dict[str, str] = {}

            method_node = _get_kwarg(call, "method")
            method = (
                str(method_node.value).upper()
                if isinstance(method_node, ast.Constant) and method_node.value
                else (_eval_template(method_node, sym_table, used_vars) or "GET")
            )
            url_str = _eval_template(_get_kwarg(call, "url"), sym_table, used_vars) or ""
            headers_raw = _eval_template(_get_kwarg(call, "headers"), sym_table, used_vars) or ""
            body_raw = _eval_template(_get_kwarg(call, "body"), sym_table, used_vars) or ""
            send_by_web_node = _get_kwarg(call, "send_by_web")
            send_by_web = bool(
                isinstance(send_by_web_node, ast.Constant) and send_by_web_node.value is True
            )
            save_to_file_node = _get_kwarg(call, "save_to_file")
            save_to_file = bool(
                isinstance(save_to_file_node, ast.Constant) and save_to_file_node.value is True
            )
            save_folder_expr = _short_unparse(_get_kwarg(call, "save_folder"), 80) if save_to_file else None
            save_filename_expr = _short_unparse(_get_kwarg(call, "save_filename"), 80) if save_to_file else None
            timeout_str = _eval_template(_get_kwarg(call, "connect_timeout_seconds"), sym_table) or "30"

            if send_by_web and save_to_file:
                req_xinge_hint = (
                    "浏览器上下文下载文件 (`send_by_web=True, save_to_file=True`)：优先映射为信鸽 "
                    "`page.httpsend(..., func='httpthissend', filename=file_path)`（调用后 `page.web_data.pop('data', None)` 防字典污染）"
                    "或同域直链 `page.downlaod(url=..., path=..., file_name=...)`（拼写为 `downlaod` 且异步写盘需轮询文件存在且大小 > 0）"
                )
            elif send_by_web:
                req_xinge_hint = (
                    "浏览器上下文发包 (`send_by_web=True`)：优先映射为信鸽 "
                    "`page.httpsend(method=..., func='httpthissend', url=..., header=..., body=...)`，"
                    "自动复用当前网页登录态与同域上下文（如后续需 `executescriptV3` 请在 `finally` 中 `page.web_data.pop('data', None)`）"
                )
            else:
                req_xinge_hint = (
                    "独立 HTTP 请求：可映射为 `requests.request(..., timeout=30)` 或 `requests.Session()`（必须显式传 `timeout`）"
                )

            try:
                parsed_url = urllib.parse.urlsplit(url_str)
                base_url = (
                    f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path}"
                    if parsed_url.scheme
                    else url_str
                )
                raw_query_str = parsed_url.query
            except ValueError:
                # 兼容域名段含 `{{dict['key']}}` 方括号占位符时 urlsplit 误判为非法 IPv6 的场景
                q_pos = -1
                ph_depth = 0
                i_ch = 0
                while i_ch < len(url_str):
                    if url_str[i_ch : i_ch + 2] == "{{":
                        ph_depth += 1
                        i_ch += 2
                        continue
                    if url_str[i_ch : i_ch + 2] == "}}" and ph_depth > 0:
                        ph_depth -= 1
                        i_ch += 2
                        continue
                    if url_str[i_ch] == "?" and ph_depth == 0:
                        q_pos = i_ch
                        break
                    i_ch += 1
                if q_pos == -1:
                    base_url, raw_query_str = url_str, ""
                else:
                    base_url = url_str[:q_pos]
                    tail_q = url_str[q_pos + 1 :]
                    frag_idx = tail_q.find("#")
                    raw_query_str = tail_q[:frag_idx] if frag_idx != -1 else tail_q

            query_pairs = _split_top_level_form_pairs(raw_query_str)
            decoded_query = {k: _deep_unpack_json(v) for k, v in query_pairs}
            headers_dict = _parse_headers_text(headers_raw)

            unpacked_body: Any
            ok_whole_json, parsed_whole = _try_parse_json_str(body_raw)
            if ok_whole_json:
                unpacked_body = _deep_unpack_json(parsed_whole)
            elif body_raw.strip():
                form_pairs = _split_top_level_form_pairs(body_raw)
                body_map: Dict[str, Any] = {}
                for fk, fv in form_pairs:
                    unpacked_val = _deep_unpack_json(fv)
                    if fk in body_map:
                        if not isinstance(body_map[fk], list):
                            body_map[fk] = [body_map[fk]]
                        body_map[fk].append(unpacked_val)
                    else:
                        body_map[fk] = unpacked_val
                unpacked_body = body_map
            else:
                unpacked_body = ""

            col_configs = _extract_column_configs(unpacked_body, path_prefix="body")
            hazards = _scan_payload_hazards(url_str, headers_dict, body_raw, unpacked_body)

            dumped_files: List[str] = []
            if dump_dir is not None:
                dump_dir.mkdir(parents=True, exist_ok=True)
                safe_method = re.sub(r"[^\w.-]", "_", method)[:48]
                safe_stem = re.sub(r"[^\w.-]", "_", stem)[:80]
                req_file = dump_dir / f"req_{req_idx:02d}_{safe_stem}_L{lineno}_{safe_method}.json"
                dump_payload = {
                    "request_index": req_idx,
                    "flow_file": resolved_file.name,
                    "flow_name": flow_cn_name,
                    "line": lineno,
                    "method": method,
                    "send_by_web": send_by_web,
                    "save_to_file": save_to_file,
                    "save_folder": save_folder_expr,
                    "save_filename": save_filename_expr,
                    "xinge_migration_hint": req_xinge_hint,
                    "timeout_seconds": timeout_str,
                    "base_url": base_url,
                    "raw_url_template": url_str,
                    "decoded_query": decoded_query,
                    "headers": headers_dict,
                    "raw_body_template": body_raw,
                    "unpacked_body": unpacked_body,
                    "referenced_variables": used_vars,
                    "column_configs_summary": [
                        {
                            "json_path": c["json_path"],
                            "total_items": c["total_items"],
                            "index_col_count": c["index_col_count"],
                            "data_col_count": c["data_col_count"],
                            "data_col_labels": c["data_col_labels"],
                        }
                        for c in col_configs
                    ],
                    "hazards": hazards,
                }
                req_file.write_text(
                    json.dumps(dump_payload, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                dumped_files.append(str(req_file))

                for c_i, col_cfg in enumerate(col_configs, start=1):
                    suffix = f"_{c_i}" if len(col_configs) > 1 else ""
                    col_file = dump_dir / f"cols_{req_idx:02d}_{safe_stem}_L{lineno}{suffix}.json"
                    col_file.write_text(
                        json.dumps(col_cfg["raw_columns"], ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    dumped_files.append(str(col_file))

            # 报告展示用精简列信息（避免将百列原始字典塞爆终端）
            slim_cols = [
                {
                    "json_path": c["json_path"],
                    "total_items": c["total_items"],
                    "index_col_count": c["index_col_count"],
                    "data_col_count": c["data_col_count"],
                    "data_col_labels": c["data_col_labels"],
                }
                for c in col_configs
            ]

            http_requests.append(
                {
                    "request_index": req_idx,
                    "line": lineno,
                    "target_vars": target_vars,
                    "method": method,
                    "send_by_web": send_by_web,
                    "save_to_file": save_to_file,
                    "save_folder": save_folder_expr,
                    "save_filename": save_filename_expr,
                    "xinge_migration_hint": req_xinge_hint,
                    "timeout_seconds": timeout_str,
                    "base_url": base_url,
                    "url_template": url_str,
                    "decoded_query": decoded_query,
                    "headers_keys": list(headers_dict.keys()),
                    "content_type": headers_dict.get("Content-Type") or headers_dict.get("content-type", ""),
                    "body_keys": list(unpacked_body.keys()) if isinstance(unpacked_body, dict) else [],
                    "unpacked_body_preview": _summarize_body_for_report(unpacked_body),
                    "referenced_variables": used_vars,
                    "column_configs": slim_cols,
                    "hazards": hazards,
                    "dumped_files": dumped_files,
                }
            )

            for tv in target_vars:
                sym_table[tv] = VarBinding(
                    name=tv, origin_expr=f"rest_request({method} {base_url})", lineno=lineno
                )
            col_note = (
                f"（含导出列配置 {slim_cols[0]['total_items']} 项）" if slim_cols else ""
            )
            save_note = f" [直接落盘至 {save_folder_expr}/{save_filename_expr}]" if save_to_file else ""
            _record_step(
                lineno,
                depth,
                "HTTP 请求",
                f"`{method} {base_url}`{' [浏览器上下文发送 -> page.httpsend]' if send_by_web else ''}{save_note}{col_note}",
                target_vars,
            )
            return

        # 3b) 同应用自定义 Python 模块或魔法指令调用 `xbot_visual.process.invoke_module`
        if fn_name == "xbot_visual.process.invoke_module":
            mod_node = _get_kwarg(call, "module")
            func_node = _get_kwarg(call, "function")
            mod_val = str(mod_node.value) if isinstance(mod_node, ast.Constant) else _short_unparse(mod_node, 60)
            func_val = str(func_node.value) if isinstance(func_node, ast.Constant) else _short_unparse(func_node, 60)

            params_node = _get_kwarg(call, "params") or _get_kwarg(call, "inputs")
            call_params: Dict[str, str] = {}
            if isinstance(params_node, ast.Dict):
                for dk, dv in zip(params_node.keys, params_node.values):
                    k_str = str(dk.value) if isinstance(dk, ast.Constant) else _short_unparse(dk, 40)
                    call_params[k_str] = _short_unparse(dv, 100)

            mod_info = mod_resolver.resolve(mod_val, func_val, block_label=blk_title)
            custom_record = {
                **mod_info,
                "line": lineno,
                "call_params": call_params,
                "assigned_vars": target_vars,
            }
            custom_module_calls.append(custom_record)
            for tv in target_vars:
                sym_table[tv] = VarBinding(
                    name=tv,
                    origin_expr=f"{mod_val}.{func_val}(...)",
                    lineno=lineno,
                )
            kind_cn = "魔法指令" if mod_info["kind"] == "magic_activity" else "自定义 Python 模块"
            _record_step(
                lineno,
                depth,
                f"调用{kind_cn}",
                f"`{mod_val}.{func_val}`，入参 `{call_params}`",
                target_vars,
            )
            return

        # 4) 子流程或扩展指令调用 `xbot_visual.process.run`
        if fn_name == "xbot_visual.process.run":
            proc_node = _get_kwarg(call, "process") or _get_kwarg(call, "module")
            pkg_node = _get_kwarg(call, "package")
            proc_val = _eval_template(proc_node, sym_table, strict_static=True) or _short_unparse(proc_node)
            explicit_pkg = _eval_template(pkg_node, sym_table, strict_static=True)
            pkg_val = explicit_pkg or _short_unparse(pkg_node)

            inputs_node = _get_kwarg(call, "inputs") or _get_kwarg(call, "params")
            call_inputs: Dict[str, str] = {}
            if isinstance(inputs_node, ast.Dict):
                for dk, dv in zip(inputs_node.keys, inputs_node.values):
                    k_str = str(dk.value) if isinstance(dk, ast.Constant) else _short_unparse(dk, 40)
                    call_inputs[k_str] = _short_unparse(dv, 100)

            outputs_node = _get_kwarg(call, "outputs")
            call_outputs: List[str] = []
            if isinstance(outputs_node, ast.List):
                for elt in outputs_node.elts:
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                        call_outputs.append(elt.value)

            # 判断是否为扩展包调用
            ext_match: Optional[Tuple[str, str]] = None
            if proc_val.startswith("xbot_extensions."):
                segs = proc_val.split(".")
                if len(segs) >= 3:
                    ext_match = (segs[1], segs[2])
            elif pkg_val.startswith("xbot_extensions."):
                segs = pkg_val.split(".")
                if len(segs) >= 2:
                    ext_match = (segs[1], proc_val)
            elif pkg_val.startswith("activity_") or (
                explicit_pkg and pkg_val.isidentifier() and pkg_val not in ("__name__", "xbot_robot", "__main__")
            ):
                # 显式给出的包名不限于 activity_*，同应用调用一般传变量 __name__。
                ext_match = (pkg_val, proc_val)

            if ext_match is not None:
                act_code, sub_target = ext_match
                if not act_code.isidentifier() or not sub_target.isidentifier():
                    semantic_traps.append(f"行 {lineno}: 无法静态确定扩展包或流程名，请核实原始调用")
                    return
                ext_info = ext_resolver.resolve(act_code, sub_target, block_label=blk_title)
                ext_record = {
                    "line": lineno,
                    "block_label": blk_title,
                    "activity_code": act_code,
                    "target": sub_target,
                    "package_name": ext_info["package_name"],
                    "instruction_name": ext_info["instruction_name"],
                    "metadata_source": ext_info["metadata_source"],
                    "xinge_migration_hint": ext_info["xinge_migration_hint"],
                    "call_inputs": call_inputs,
                    "call_outputs": call_outputs,
                    "assigned_vars": target_vars,
                    "declared_inputs": ext_info["declared_inputs"],
                    "declared_outputs": ext_info["declared_outputs"],
                    "external_dependencies": ext_info["external_dependencies"],
                    "source_file": ext_info["source_file"],
                    "local_assets": ext_info.get("local_assets", {}),
                }
                extension_calls.append(ext_record)
                for tv in target_vars:
                    sym_table[tv] = VarBinding(
                        name=tv,
                        origin_expr=f"{act_code}.{sub_target}({ext_info['instruction_name']})",
                        lineno=lineno,
                    )
                _record_step(
                    lineno,
                    depth,
                    "扩展指令",
                    f"调用 `{act_code}.{sub_target}`（{ext_info['package_name']} · {ext_info['instruction_name']}）",
                    target_vars,
                )
                return

            # 同应用内部子流程调用（如 process10 / process90）
            if not proc_val.isidentifier():
                semantic_traps.append(f"行 {lineno}: 无法静态确定内部子流程名，请核实原始调用")
                return
            sub_py = robot_dir / f"{proc_val}.py"
            sub_parsed: Optional[Dict[str, Any]] = None
            sub_parse_err: Optional[str] = None
            is_cycle = False
            if sub_py.is_file():
                resolved_sub = sub_py.resolve()
                if resolved_sub in call_stack:
                    is_cycle = True
                elif resolved_sub in subflow_cache:
                    sub_parsed = subflow_cache[resolved_sub]
                    selectors_used.update(sub_parsed.get("selectors_referenced", []))
                else:
                    try:
                        sub_parsed = _parse_yingdao_flow(
                            file_path=sub_py,
                            robot_dir=robot_dir,
                            project_root=project_root,
                            pkg_flows_by_filename=pkg_flows_by_filename,
                            ext_resolver=ext_resolver,
                            mod_resolver=mod_resolver,
                            call_stack=call_stack,
                            subflow_cache=subflow_cache,
                            req_counter=req_counter,
                            dump_dir=dump_dir,
                        )
                        subflow_cache[resolved_sub] = sub_parsed
                        selectors_used.update(sub_parsed.get("selectors_referenced", []))
                    except SyntaxError as exc:
                        sub_parse_err = f"SyntaxError (line {exc.lineno}): {exc.msg}"

            sub_cn = (
                sub_parsed["flow_name"]
                if sub_parsed
                else str(pkg_flows_by_filename.get(proc_val, {}).get("name") or proc_val)
            )
            sub_record: Dict[str, Any] = {
                "line": lineno,
                "process": proc_val,
                "flow_name": sub_cn,
                "source_file": str(sub_py) if sub_py.is_file() else None,
                "call_inputs": call_inputs,
                "call_outputs": call_outputs,
                "assigned_vars": target_vars,
                "cycle_detected": is_cycle,
                "subflow_detail": sub_parsed,
            }
            if sub_parse_err:
                sub_record["parse_error"] = sub_parse_err
            subflow_calls.append(sub_record)
            for tv in target_vars:
                sym_table[tv] = VarBinding(
                    name=tv, origin_expr=f"子流程 {proc_val}({sub_cn})", lineno=lineno
                )
            _record_step(
                lineno,
                depth,
                "调用同应用子流程",
                f"`{proc_val}`（{sub_cn}），入参 `{call_inputs}`，出参 `{call_outputs}`",
                target_vars,
            )
            return

        # 5) 直接调用 `xbot_extensions.<activity>.<func>(...)`
        if fn_name.startswith("xbot_extensions."):
            segs = fn_name.split(".")
            act_code = segs[1] if len(segs) > 1 else fn_name
            sub_target = segs[2] if len(segs) > 2 else "main"
            ext_info = ext_resolver.resolve(act_code, sub_target, block_label=blk_title)
            call_inputs = {
                (kw.arg or f"arg{i}"): _short_unparse(kw.value, 100)
                for i, kw in enumerate(call.keywords)
            }
            extension_calls.append(
                {
                    "line": lineno,
                    "block_label": blk_title,
                    "activity_code": act_code,
                    "target": ".".join(segs[2:]) or sub_target,
                    "package_name": ext_info["package_name"],
                    "instruction_name": ext_info["instruction_name"],
                    "metadata_source": ext_info["metadata_source"],
                    "xinge_migration_hint": ext_info["xinge_migration_hint"],
                    "call_inputs": call_inputs,
                    "call_outputs": [],
                    "assigned_vars": target_vars,
                    "declared_inputs": ext_info["declared_inputs"],
                    "declared_outputs": ext_info["declared_outputs"],
                    "external_dependencies": ext_info["external_dependencies"],
                    "source_file": ext_info["source_file"],
                    "local_assets": ext_info.get("local_assets", {}),
                }
            )
            _record_step(
                lineno,
                depth,
                "扩展函数调用",
                f"`{fn_name}`（{ext_info['package_name']}）",
                target_vars,
            )
            return

        # 5b) 直接通过 Python import 调用同目录自定义模块或魔法指令函数
        direct_mod_func: Optional[Tuple[str, str]] = None
        if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
            recv_id = call.func.value.id
            if recv_id in direct_local_mod_aliases:
                direct_mod_func = (direct_local_mod_aliases[recv_id], call.func.attr)
        elif isinstance(call.func, ast.Name) and call.func.id in direct_local_func_aliases:
            direct_mod_func = direct_local_func_aliases[call.func.id]

        if direct_mod_func is not None:
            d_mod, d_func = direct_mod_func
            call_params = {f"arg{i}": _short_unparse(a, 100) for i, a in enumerate(call.args)}
            for i, kw in enumerate(call.keywords):
                call_params[kw.arg or f"kw{i}"] = _short_unparse(kw.value, 100)
            mod_info = mod_resolver.resolve(d_mod, d_func, block_label=blk_title)
            custom_module_calls.append(
                {
                    **mod_info,
                    "line": lineno,
                    "call_params": call_params,
                    "assigned_vars": target_vars,
                }
            )
            for tv in target_vars:
                sym_table[tv] = VarBinding(name=tv, origin_expr=f"{d_mod}.{d_func}(...)", lineno=lineno)
            _record_step(lineno, depth, "调用本地模块函数", f"`{d_mod}.{d_func}`，入参 `{call_params}`", target_vars)
            return

        # 5c) 浏览器执行 JS 脚本 `execute_javascript` -> `page.executescriptV3(...)`
        if fn_name in (
            "xbot_visual.web.browser.execute_javascript",
            "xbot_visual.web.element.execute_javascript",
        ):
            code_node = _get_kwarg(call, "code")
            js_code = (
                str(code_node.value)
                if isinstance(code_node, ast.Constant) and isinstance(code_node.value, str)
                else (_eval_template(code_node, sym_table) or _short_unparse(code_node, 160))
            )
            arg_expr = _short_unparse(_get_kwarg(call, "argument"), 80)
            needs_return = bool(target_vars) or ("return " in js_code)
            js_hint = (
                "需获取返回值时映射为信鸽 `page.executescriptV3(js_code)`（注意去掉影刀外层 `function (element, input) { ... }` 包装，改为直接表达式或立即执行函数 `(() => { ... })()`）；"
                "无需返回值时可用 `page.executescript(js_code)`"
            )
            js_executions.append(
                {
                    "line": lineno,
                    "target_vars": target_vars,
                    "argument": arg_expr,
                    "needs_return": needs_return,
                    "code": js_code.strip(),
                    "xinge_migration_hint": js_hint,
                }
            )
            for tv in target_vars:
                sym_table[tv] = VarBinding(
                    name=tv, origin_expr="execute_javascript(...)", template_str=None, lineno=lineno
                )
            compact_js = " ".join(js_code.strip().split())
            if len(compact_js) > 90:
                compact_js = compact_js[:87] + "..."
            _record_step(
                lineno,
                depth,
                "执行 JS 脚本",
                f"`{compact_js}` [信鸽映射: `{'page.executescriptV3' if needs_return else 'page.executescript'}`]",
                target_vars,
            )
            return

        # 6) 语义陷阱检测：`workflow.test(..., operator="in", ...)`
        if fn_name == "xbot_visual.workflow.test":
            op_node = _get_kwarg(call, "operator")
            if isinstance(op_node, ast.Constant) and op_node.value == "in":
                op1 = _short_unparse(_get_kwarg(call, "operand1"), 60)
                op2 = _short_unparse(_get_kwarg(call, "operand2"), 60)
                semantic_traps.append(
                    f"行 {lineno}: `workflow.test(operand1={op1}, operator='in', operand2={op2})` 影刀语义为包含关系，必须转写为 `{op2} in {op1}`（方向切勿写反）"
                )
            return

        # 7) 其它有业务意义的 xbot_visual 关键动作（跳过纯日志与短 sleep 噪音）
        if fn_name in ("xbot_visual.programing.log", "print"):
            return
        if fn_name == "xbot_visual.programing.sleep":
            sec = _short_unparse(_get_kwarg(call, "seconds"), 20)
            if sec.strip("\"'") not in ("1", "3", "5"):
                _record_step(lineno, depth, "等待", f"休眠 `{sec}` 秒", [])
            return

        for tv in target_vars:
            sym_table[tv] = VarBinding(
                name=tv, origin_expr=f"{fn_name}(...)", template_str=None, lineno=lineno
            )

        if fn_name.startswith("xbot_visual.web."):
            url_or_mode = (
                _short_unparse(_get_kwarg(call, "value") or _get_kwarg(call, "url") or _get_kwarg(call, "mode"), 80)
            )
            _record_step(lineno, depth, blk_title, f"`{fn_name}` ({url_or_mode})", target_vars)
        elif fn_name == "xbot_visual.web_service.download":
            dl_url = _short_unparse(_get_kwarg(call, "url"), 60)
            dl_file = _short_unparse(_get_kwarg(call, "save_filename"), 60)
            _record_step(lineno, depth, "HTTP 下载", f"下载 `{dl_url}` 保存为 `{dl_file}`", target_vars)
        elif fn_name.startswith("xbot_visual.text.extract_content"):
            pat = _short_unparse(_get_kwarg(call, "regular_pattern"), 80)
            _record_step(lineno, depth, "正则提取", f"模式 `{pat}`", target_vars)
        elif fn_name.startswith("xbot_visual.datetime."):
            _record_step(lineno, depth, blk_title, f"`{fn_name}`", target_vars)
        elif fn_name.startswith("xbot_visual.json."):
            src_txt = _short_unparse(_get_kwarg(call, "text"), 60)
            _record_step(lineno, depth, "JSON 解析", f"解析 `{src_txt}`", target_vars)

    def _walk_stmts(stmts: List[ast.stmt], depth: int, in_args_init: bool = False) -> None:
        for stmt in stmts:
            # 识别顶部 `if args is None: ... else: ...` 入参初始化块
            if (
                depth == 0
                and isinstance(stmt, ast.If)
                and isinstance(stmt.test, ast.Compare)
                and isinstance(stmt.test.left, ast.Name)
                and stmt.test.left.id == "args"
            ):
                _walk_stmts(stmt.body, depth, in_args_init=True)
                _walk_stmts(stmt.orelse, depth, in_args_init=True)
                continue

            if isinstance(stmt, ast.Assign):
                # 检查 `args["out"] = ...` 子流程出参写回
                wrote_args_out = False
                for t in stmt.targets:
                    if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "args":
                        slc = _unwrap_slice(t.slice)
                        out_key = str(slc.value) if isinstance(slc, ast.Constant) else _short_unparse(slc, 40)
                        outputs.append(
                            {
                                "output_key": out_key,
                                "value_expr": _short_unparse(stmt.value, 80),
                                "line": stmt.lineno,
                            }
                        )
                        wrote_args_out = True
                if wrote_args_out:
                    continue

                t_vars = _extract_assign_targets(stmt)
                if in_args_init:
                    if isinstance(stmt.value, ast.Call):
                        _handle_call(stmt.value, stmt.lineno, depth, t_vars)
                    else:
                        for tv in t_vars:
                            if tv not in inputs:
                                default_type = (
                                    type(stmt.value.value).__name__
                                    if isinstance(stmt.value, ast.Constant)
                                    else "expr"
                                )
                                inputs[tv] = {"var_name": tv, "default_type": default_type, "line": stmt.lineno}
                            sym_table[tv] = VarBinding(
                                name=tv, origin_expr=f'args.get("{tv}")', template_str=None, lineno=stmt.lineno
                            )
                    continue

                if isinstance(stmt.value, ast.Call):
                    _handle_call(stmt.value, stmt.lineno, depth, t_vars)
                else:
                    static_tpl = _eval_template(stmt.value, sym_table, strict_static=True)
                    origin = _short_unparse(stmt.value, 100)
                    for tv in t_vars:
                        sym_table[tv] = VarBinding(
                            name=tv, origin_expr=origin, template_str=static_tpl, lineno=stmt.lineno
                        )

            elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                _handle_call(stmt.value, stmt.lineno, depth, [])

            elif isinstance(stmt, ast.For):
                iter_desc = _short_unparse(stmt.iter, 90)
                if isinstance(stmt.iter, ast.Call):
                    iter_fn = _get_dotted_name(stmt.iter.func)
                    if iter_fn == "xbot_visual.workflow.range_iterator":
                        s_v = _short_unparse(_get_kwarg(stmt.iter, "start"), 30)
                        e_v = _short_unparse(_get_kwarg(stmt.iter, "stop"), 30)
                        step_v = _short_unparse(_get_kwarg(stmt.iter, "step"), 20)
                        iter_desc = f"闭区间次数循环 start={s_v}, stop={e_v}, step={step_v}"
                        semantic_traps.append(
                            f"行 {stmt.lineno}: `range_iterator(start={s_v}, stop={e_v}, step={step_v})` 为【闭区间（含 stop）】，迁移为 Python `range(...)` 时结束值必须 `+ 1`！"
                        )
                    elif iter_fn == "xbot_visual.workflow.list_iterator":
                        lst_v = _short_unparse(_get_kwarg(stmt.iter, "list"), 60)
                        iter_desc = f"遍历列表 {lst_v}"
                loop_var = _short_unparse(stmt.target, 30)
                _record_step(stmt.lineno, depth, "循环块", f"`for {loop_var}` ({iter_desc})", [])
                _walk_stmts(stmt.body, depth + 1)

            elif isinstance(stmt, ast.While):
                # 影刀自动生成的网页重试包装 `_xbot_retry_time <= 3` 直接穿透内部主体
                test_str = _short_unparse(stmt.test, 60)
                if "_xbot_retry_time" in test_str:
                    _walk_stmts(stmt.body, depth)
                else:
                    _record_step(stmt.lineno, depth, "条件循环", f"`while {test_str}`", [])
                    _walk_stmts(stmt.body, depth + 1)

            elif isinstance(stmt, ast.If):
                for cond in ast.walk(stmt.test):
                    if isinstance(cond, ast.Call) and (
                        cond is stmt.test or _get_dotted_name(cond.func) == "xbot_visual.workflow.test"
                    ):
                        _handle_call(cond, stmt.lineno, depth, [])
                _walk_stmts(stmt.body, depth + 1)
                if stmt.orelse:
                    _walk_stmts(stmt.orelse, depth + 1)

            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                _walk_stmts(stmt.body, depth)

            elif isinstance(stmt, ast.Try):
                _walk_stmts(stmt.body, depth)
                for h in stmt.handlers:
                    _walk_stmts(h.body, depth)
                _walk_stmts(stmt.orelse, depth)
                if stmt.finalbody:
                    _walk_stmts(stmt.finalbody, depth)

    if main_fn is not None:
        _walk_stmts(main_fn.body, 0)

    call_stack.discard(resolved_file)

    plan_summary = _build_plan_summary(
        flow_cn_name=flow_cn_name,
        steps=steps,
        http_requests=http_requests,
        extension_calls=extension_calls,
        subflow_calls=subflow_calls,
        custom_module_calls=custom_module_calls,
        selectors_used=selectors_used,
    )

    call_stack.discard(resolved_file)
    return {
        "flow_name": flow_cn_name,
        "group_name": flow_group,
        "filename": resolved_file.name,
        "file_path": str(resolved_file),
        "line_count": line_count,
        "byte_size": byte_size,
        "inputs": inputs,
        "outputs": outputs,
        "glv_reads": sorted(glv_reads),
        "glv_writes": sorted(glv_writes),
        "plan_summary": plan_summary,
        "semantic_traps": semantic_traps,
        "migration_hints": [],
        "steps": steps,
        "subflow_calls": subflow_calls,
        "custom_module_calls": custom_module_calls,
        "js_executions": js_executions,
        "extension_calls": extension_calls,
        "http_requests": http_requests,
        "selectors_referenced": sorted(selectors_used),
    }


def _collect_app_resource_files(project_root: Path, robot_dir: Path) -> List[Dict[str, Any]]:
    """定向扫描影刀主应用目录的 `resources/` 下 `.js` 等签名脚本资产（仅扫 2 层，绝不读 `.js` 内容）。"""
    seen_paths: Set[str] = set()
    found: List[Dict[str, Any]] = []
    cand_dirs: List[Path] = []
    for base in (project_root, robot_dir):
        rdir = base / "resources"
        if rdir.is_dir() and str(rdir.resolve()) not in seen_paths:
            seen_paths.add(str(rdir.resolve()))
            cand_dirs.append(rdir)
    for rdir in cand_dirs:
        try:
            for item in sorted(rdir.iterdir(), key=lambda p: p.name):
                if item.is_file() and item.suffix.lower() == ".js":
                    found.append(
                        {
                            "file_name": item.name,
                            "file_path": str(item.resolve()),
                            "byte_size": item.stat().st_size,
                        }
                    )
                elif item.is_dir():
                    for sub in sorted(item.iterdir(), key=lambda p: p.name):
                        if sub.is_file() and sub.suffix.lower() == ".js":
                            found.append(
                                {
                                    "file_name": f"{item.name}/{sub.name}",
                                    "file_path": str(sub.resolve()),
                                    "byte_size": sub.stat().st_size,
                                }
                            )
        except OSError:
            continue
    return found


def _annotate_subflow_counts_and_hints(
    root_flow: Dict[str, Any],
    ext_dir_exists: bool,
    app_resource_files: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """统计整棵流程树中同应用子流程调用频次并汇总信鸽 v3.0 迁移架构提示。"""
    proc_counts: Dict[str, int] = {}
    has_send_by_web = False
    has_save_to_file_web = False
    has_js_exec = False
    has_fallback_ext = False
    antibot_signals: List[str] = []
    custom_mod_labels: List[str] = []

    antibot_source_assets: List[str] = []
    for arf in app_resource_files or []:
        ap = arf.get("file_path") or arf.get("file_name")
        if ap and str(ap) not in antibot_source_assets:
            antibot_source_assets.append(str(ap))

    def _collect(flow_obj: Dict[str, Any], active_names: Set[str]) -> None:
        nonlocal has_send_by_web, has_save_to_file_web, has_js_exec, has_fallback_ext
        if flow_obj.get("js_executions"):
            has_js_exec = True
        for req in flow_obj.get("http_requests", []):
            if req.get("send_by_web"):
                has_send_by_web = True
            if req.get("send_by_web") and req.get("save_to_file"):
                has_save_to_file_web = True
            m = _RE_ANTIBOT_SIGN_TOKEN.search(req.get("url_template", ""))
            if m:
                tok = m.group(0)
                if tok not in antibot_signals:
                    antibot_signals.append(tok)
        for ec in flow_obj.get("extension_calls", []):
            if ec.get("metadata_source") == "_block_fallback":
                has_fallback_ext = True
            if ec.get("activity_code") == "activity_4d679685" or _RE_ANTIBOT_SIGN_TOKEN.search(
                ec.get("instruction_name", "")
            ):
                sig_lbl = f"{ec['activity_code']}.{ec['target']}({ec['instruction_name']})"
                if sig_lbl not in antibot_signals:
                    antibot_signals.append(sig_lbl)
                la = ec.get("local_assets") or {}
                for im in la.get("invoked_modules") or []:
                    fp = im.get("file_path") or im.get("module")
                    desc = f"{fp}:{im.get('function')}" if im.get("function") else str(fp)
                    if desc and desc not in antibot_source_assets:
                        antibot_source_assets.append(desc)
                for rf in la.get("resource_files") or []:
                    rp = rf.get("file_path") or rf.get("file_name")
                    if rp and rp not in antibot_source_assets:
                        antibot_source_assets.append(str(rp))
        for cm in flow_obj.get("custom_module_calls", []):
            lbl = f"{cm['module']}.{cm['function']}"
            if lbl not in custom_mod_labels:
                custom_mod_labels.append(lbl)
        for sc in flow_obj.get("subflow_calls", []):
            pname = sc["process"]
            proc_counts[pname] = proc_counts.get(pname, 0) + 1
            sub = sc.get("subflow_detail")
            if sub and not sc.get("cycle_detected") and pname not in active_names:
                _collect(sub, active_names | {pname})

    _collect(root_flow, {Path(root_flow["filename"]).stem})

    def _apply_counts(flow_obj: Dict[str, Any], active_names: Set[str]) -> None:
        for sc in flow_obj.get("subflow_calls", []):
            pname = sc["process"]
            cnt = proc_counts.get(pname, 1)
            sc["total_call_count"] = cnt
            if cnt == 1:
                sc["inline_strategy"] = (
                    "[v3.0 选项A] 全流程仅调用 1 次：迁移时请按执行顺序将该子流程逻辑直接拍平内联至 `start()` 对应步骤，"
                    "切勿拆分为单次调用的独立 `_私有函数`"
                )
            else:
                sc["inline_strategy"] = (
                    f"全流程共调用 {cnt} 次：多处复用的公共逻辑可提取为模块内局部辅助函数"
                )
            sub = sc.get("subflow_detail")
            if sub and not sc.get("cycle_detected") and pname not in active_names:
                _apply_counts(sub, active_names | {pname})

    _apply_counts(root_flow, {Path(root_flow["filename"]).stem})

    hints: List[str] = []
    if not ext_dir_exists and has_fallback_ext:
        hints.append(
            "扩展包目录缺省降级：当前影刀导出目录未包含 `xbot_extensions/`，工具已自动从调用点 `_block` 提取中文积木名及完整出入参映射。"
        )
    if antibot_signals or (app_resource_files and len(app_resource_files) > 0):
        asset_note = (
            f"（已定位源影刀加签实现/资源：{', '.join(f'`{a}`' for a in antibot_source_assets[:6])}）"
            if antibot_source_assets
            else ""
        )
        sig_desc = (
            ", ".join(f"`{s}`" for s in antibot_signals[:5])
            if antibot_signals
            else f"应用根目录 resources/*.js ({len(app_resource_files or [])} 个)"
        )
        hints.append(
            f"检测到接口加签特征（{sig_desc}）{asset_note}："
            "1) **先查信鸽目标工程**：优先用 `inspect_xinge_env.py` 复用目标工程顶层企业 `a*` 包或同目录本地模块（如 `dy_sign.py`），**已有则直接 `import` 复用，严禁重复搬运**；"
            "2) **仅目标工程确实缺失时首次无损迁出 1 份**（见上方路径或 `extension_calls[].local_assets` / `custom_module_calls`）：Python 包装统一落为 `<平台前缀>_sign.py`（抖店/罗盘用 `dy_sign.py`，延迟 `import execjs` 且设 `execjs.get()._tempfile = True`，仅清理 Python 包装内调试样例），**`.js` 资源文件必须直接用文件拷贝命令原样复制到 `resources/<原文件名>`（严禁读取或改写大体积/混淆 `.js` 内容）**，确保原影刀能跑通的加签迁移后继续可运行，严禁倒退为 `# TODO`；"
            "3) 仅当目标工程无封装且源影刀缺失源码/资源或闭源不可得时，才严禁盲猜编造或退化 UI，留空签名参数标注 `# TODO` 并搭齐 100% 顺序框架！"
        )
    if has_send_by_web:
        dl_extra = "；其中 `save_to_file=True` 的浏览器上下文文件下载可映射为 `page.httpsend(..., filename=file_path)` 或 `page.downlaod(...)`（拼写为 `downlaod`，异步写盘需轮询文件大小 > 0）" if has_save_to_file_web else ""
        hints.append(
            f"浏览器上下文 HTTP 发包 (`send_by_web=True`)：请优先映射为信鸽 `page.httpsend(method=..., func='httpthissend', url=..., header=..., body=...)` 复用页面登录态（调后注意 `page.web_data.pop('data', None)` 防字典污染）{dl_extra}。"
        )
    if has_js_exec:
        hints.append(
            "网页 JS 执行 (`execute_javascript`)：需获取返回值时映射为 `page.executescriptV3(code)`（注意剥离影刀 `function(element, input){...}` 外壳），无需返回值可用 `page.executescript(code)`。"
        )
    single_subs = [p for p, c in proc_counts.items() if c == 1]
    if single_subs:
        hints.append(
            f"单次辅助子流程拍平（{', '.join(f'`{p}`' for p in single_subs)} 均仅调用 1 次）：遵循信鸽 v3.0 单函数顺序式规范，按业务步骤直接拍平内联进 `def start(...)`，勿拆多个单次 `_xxx` 私有函数。"
        )
    if custom_mod_labels:
        hints.append(
            f"自定义模块/魔法指令（{', '.join(f'`{m}`' for m in custom_mod_labels[:6])}）：工具已提取其 Python 源码与依赖，请优先复用目标信鸽工程已有工具模块，或将纯数据处理逻辑简洁内联。"
        )
    root_flow["migration_hints"] = hints


def _summarize_body_for_report(unpacked_body: Any) -> Any:
    """生成适合报告展示的紧凑 Body 预览（长字符串截断、百列配置仅保留元信息摘要）。"""
    if isinstance(unpacked_body, str):
        return unpacked_body if len(unpacked_body) <= 240 else unpacked_body[:237] + "..."
    if _looks_like_column_list(unpacked_body):
        return f"<列配置数组: 共 {len(unpacked_body)} 项>"
    if isinstance(unpacked_body, list):
        if len(unpacked_body) > 15:
            return [_summarize_body_for_report(x) for x in unpacked_body[:5]] + [
                f"... 其余 {len(unpacked_body) - 5} 项已省略"
            ]
        return [_summarize_body_for_report(x) for x in unpacked_body]
    if isinstance(unpacked_body, dict):
        out: Dict[str, Any] = {}
        for k, v in unpacked_body.items():
            if k == "__VIEWSTATE" and isinstance(v, str) and len(v) > 40:
                out[k] = v[:32] + "...<截断>"
            else:
                out[k] = _summarize_body_for_report(v)
        return out
    return unpacked_body


def _build_plan_summary(
    flow_cn_name: str,
    steps: List[Dict[str, Any]],
    http_requests: List[Dict[str, Any]],
    extension_calls: List[Dict[str, Any]],
    subflow_calls: List[Dict[str, Any]],
    custom_module_calls: List[Dict[str, Any]],
    selectors_used: Set[str],
) -> List[str]:
    """将底层 AST 积木轨迹归纳为 3~5 行高信噪比业务步骤概要（辅助直出代码）。"""
    bullets: List[str] = []

    # 1. 上下文准备与幂等/分日策略
    has_web_open = any("web.create" in s["detail"] for s in steps)
    has_web_get = any("web.get" in s["detail"] for s in steps)
    has_cookie = any("cookie" in e["instruction_name"].lower() for e in extension_calls)
    has_idempotency = any("判断执行消息" in e["instruction_name"] for e in extension_calls)
    has_day_loop = any("闭区间次数循环" in s["detail"] and "days" in s["detail"] for s in steps)
    has_antibot = any(
        e.get("activity_code") == "activity_4d679685" or _RE_ANTIBOT_SIGN_TOKEN.search(e["instruction_name"])
        for e in extension_calls
    )

    prep_parts: List[str] = []
    if has_day_loop:
        prep_parts.append("按起止日期逐日循环")
    if has_idempotency:
        prep_parts.append("执行 `deter_exe_msg` 幂等跳过检查")
    if has_web_open:
        prep_parts.append("打开目标报表页面")
    elif has_web_get:
        prep_parts.append("复用当前已登录浏览器页签")
    if has_cookie:
        prep_parts.append("提取登录态 Cookie")
    if has_antibot:
        prep_parts.append("采集动态令牌与请求签名参数")
    if prep_parts:
        bullets.append("上下文与前置准备：" + "，".join(prep_parts) + "。")

    # 2. HTTP 查询与导出 / UI 交互
    if http_requests:
        max_cols = 0
        for req in http_requests:
            for col in req.get("column_configs", []):
                max_cols = max(max_cols, int(col["total_items"]))
        endpoints = []
        for req in http_requests:
            ep = f"{req['method']} {req['base_url']}"
            if ep not in endpoints:
                endpoints.append(ep)
        col_desc = f"（含 {max_cols} 项列配置无损提交）" if max_cols else ""
        web_desc = "（浏览器上下文发包映射为 `page.httpsend`）" if any(r.get("send_by_web") for r in http_requests) else ""
        bullets.append(
            f"接口查询与导出下载：依次调用 {len(http_requests)} 次 HTTP 请求（涉及 {', '.join(endpoints[:3])}）{web_desc}{col_desc}。"
        )
    elif selectors_used:
        bullets.append(
            f"页面 UI 自动化交互：基于 {len(selectors_used)} 个元素选择器完成页面筛选、查询与导出触发。"
        )

    # 3. 同应用子流程与自定义 Python 模块/魔法指令逻辑融合
    all_mod_calls = list(custom_module_calls)
    for sc in subflow_calls:
        sub = sc.get("subflow_detail")
        if sub:
            all_mod_calls.extend(sub.get("custom_module_calls", []))
    mod_desc = ""
    if all_mod_calls:
        mod_names = []
        for cm in all_mod_calls:
            lbl = f"{cm['module']}.{cm['function']}"
            if lbl not in mod_names:
                mod_names.append(lbl)
        mod_desc = f"（并移植自定义模块 {', '.join(mod_names[:3])} 数据处理逻辑）"

    if subflow_calls:
        sub_names = [f"{s['process']}({s['flow_name']})" for s in subflow_calls]
        bullets.append(
            f"子流程与文件后处理：按调用顺序拍平内联同应用子流程 {', '.join(sub_names)}{mod_desc}。"
        )
    elif all_mod_calls:
        bullets.append(f"自定义数据处理：移植同目录模块 {', '.join(f'`{m}`' for m in mod_names[:4])} 完成数据清洗转换。")
    elif any(s["action"] == "HTTP 下载" for s in steps):
        bullets.append("异步任务轮询与文件落盘：循环轮询导出任务列表匹配目标任务 ID，生成完成后下载 Excel 文件至本地标准目录。")

    # 4. 补列、入库与消息保存
    has_add_col = any("表格新增列" in e["instruction_name"] for e in extension_calls)
    has_storage = any("数据存储" in e["instruction_name"] for e in extension_calls)
    has_save_msg = any("保存执行消息" in e["instruction_name"] for e in extension_calls)
    post_parts: List[str] = []
    if has_add_col:
        post_parts.append("追加 `'RPA日期'` 等标准审计列")
    if has_storage:
        post_parts.append("调用 `data_storage` 推送入库")
    if has_save_msg:
        post_parts.append("调用 `save_msg` 记录成功状态")
    if post_parts:
        bullets.append("表格补列与数据入库：" + "，".join(post_parts) + "。")

    if not bullets:
        bullets.append(f"执行 `{flow_cn_name}` 共 {len(steps)} 个核心步骤并回传结果。")
    return bullets[:5]


def _render_custom_module_item(cm: Dict[str, Any], indent_prefix: str = "") -> List[str]:
    """渲染单条自定义 Python 模块或魔法指令调用信息。"""
    out_lines: List[str] = []
    kind_tag = "魔法指令" if cm["kind"] == "magic_activity" else "自定义 Python 模块"
    out_lines.append(
        f"{indent_prefix}- **[L{cm['line']}] `{cm['module']}.{cm['function']}`**（{kind_tag}，积木名: `{cm['block_label'] or '-'}`）"
    )
    out_lines.append(
        f"{indent_prefix}  - 调用入参：`{json.dumps(cm['call_params'], ensure_ascii=False)}` → 赋值给 `{cm['assigned_vars']}`"
    )
    if cm["source_file"]:
        out_lines.append(f"{indent_prefix}  - 模块源码路径：`{cm['source_file']}`（签名: `{cm['signature']}`）")
        if cm["module_imports"]:
            out_lines.append(f"{indent_prefix}  - 模块外部依赖导入：{', '.join(f'`{imp}`' for imp in cm['module_imports'])}")
        if cm["docstring"]:
            doc_one_line = " / ".join(ln.strip() for ln in cm["docstring"].splitlines() if ln.strip())
            out_lines.append(f"{indent_prefix}  - 函数说明：{doc_one_line}")
        if cm["internal_helpers"]:
            out_lines.append(
                f"{indent_prefix}  - 同模块被调辅助函数：{', '.join(f'`{h}`' for h in cm['internal_helpers'])}"
            )
        if cm["source_snippet"]:
            out_lines.append(f"{indent_prefix}  - 核心源码提取：")
            out_lines.append(f"{indent_prefix}    ```python")
            for sln in cm["source_snippet"].splitlines():
                out_lines.append(f"{indent_prefix}    {sln}")
            out_lines.append(f"{indent_prefix}    ```")
    else:
        status_note = (
            "当前工程仅保留编译态 `__pycache__/*.pyc`（无 `.py` 源码），请根据函数名、积木标题及入参语义用纯 Python 等价重写"
            if cm["source_status"] == "only_pyc_no_py"
            else f"未找到对应源码文件（状态: `{cm['source_status']}`）"
        )
        out_lines.append(f"{indent_prefix}  - [降级提示] {status_note}")
    return out_lines


def _render_markdown_report(report: Dict[str, Any]) -> str:
    """将提取结果格式化为清晰易扫读的中文 Markdown 结构化报告。"""
    flow = report["target_flow"]
    lines: List[str] = []
    lines.append(f"# 影刀子流程定点解包报告：{flow['flow_name']} (`{flow['filename']}`)")
    lines.append("")
    lines.append("## 1. 流程定位与元信息")
    upstream_keys = report.get("upstream_flow_keys") or flow.get("upstream_flow_keys") or []
    for uk in upstream_keys:
        lines.append(
            f"- **上游主控传入的真实流程 KEY（挂载 start_execute.py curr_process 首选）**：`{uk['flow_key']}`（来源：`{uk['caller_file']}:L{uk['line']}`「{uk['caller_title']}」）"
        )
    lines.append(f"- **流程中文名**：`{flow['flow_name']}`")
    lines.append(f"- **所属分组**：`{flow['group_name'] or '未分组'}`")
    lines.append(f"- **源文件路径**：`{flow['file_path']}`（{flow['line_count']} 行，{flow['byte_size']:,} 字节）")
    lines.append(
        f"- **全局变量读取 (`glv`)**：{', '.join(f'`{k}`' for k in flow['glv_reads']) if flow['glv_reads'] else '无'}"
    )
    lines.append(
        f"- **全局变量写入 (`glv`)**：{', '.join(f'`{k}`' for k in flow['glv_writes']) if flow['glv_writes'] else '无'}"
    )
    app_res = report.get("app_resource_files") or flow.get("app_resource_files") or []
    if app_res:
        res_desc = ", ".join(f"`{r['file_path']}` ({r.get('byte_size', 0):,} bytes)" for r in app_res[:8])
        lines.append(
            f"- **主应用 `resources/*.js` 资源资产**：{res_desc}（目标工程缺失时直接用文件拷贝命令原样复制到 `resources/`，严禁读取或改写 `.js` 内容）"
        )
    lines.append("")

    lines.append("## 2. 出入参契约 (`args`)")
    if flow["inputs"]:
        lines.append("- **输入参数**：")
        for pk, pmeta in flow["inputs"].items():
            lines.append(f"  - `{pk}` → 局部变量 `{pmeta['var_name']}`（默认类型: `{pmeta['default_type']}`，行 {pmeta['line']}）")
    else:
        lines.append("- **输入参数**：无显式 `args` 读取")

    if flow["outputs"]:
        lines.append("- **输出回传 (`finally: args[...] = ...`)**：")
        for out in flow["outputs"]:
            lines.append(f"  - `args[\"{out['output_key']}\"] = {out['value_expr']}`（行 {out['line']}）")
    else:
        lines.append("- **输出回传**：无 `args[...]` 写回")
    lines.append("")

    lines.append("## 3. 核心业务步骤摘要（3~5 行辅助）")
    for idx, item in enumerate(flow["plan_summary"], start=1):
        lines.append(f"{idx}. {item}")
    lines.append("")

    if flow.get("migration_hints") or flow["semantic_traps"]:
        lines.append("## 4. 信鸽 v3.0 迁移架构指引与高危语义提醒")
        for mh in flow.get("migration_hints", []):
            lines.append(f"- **[迁移指引]** {mh}")
        for trap in flow["semantic_traps"]:
            lines.append(f"- **[语义陷阱]** {trap}")
        lines.append("")

    lines.append("## 5. 核心执行步骤轨迹")
    for st in flow["steps"]:
        indent = "  " * st["depth"]
        lines.append(f"- {indent}[L{st['line']}] **{st['action']}**：{st['detail']}")
    lines.append("")

    if flow.get("js_executions"):
        lines.append("## 5b. 浏览器 JS 脚本执行清单 (`execute_javascript` → `page.executescriptV3`)")
        for jse in flow["js_executions"]:
            lines.append(
                f"- **[L{jse['line']}] 返回至 `{jse['target_vars']}`**（传入参数: `{jse['argument']}`）：`{jse['code']}`"
            )
            lines.append(f"  - 迁移提示：{jse['xinge_migration_hint']}")
        lines.append("")

    lines.append("## 6. 同应用辅助子流程追踪（内联策略与源码拆解）")
    if not flow["subflow_calls"]:
        lines.append("- 未调用其他同应用 `processM` 辅助子流程。")
    else:
        def _nested_calls(parent, caller):
            for item in parent["subflow_calls"]:
                yield item, caller
                if item.get("subflow_detail"):
                    yield from _nested_calls(item["subflow_detail"], item["process"])

        for sc, caller in _nested_calls(flow, "主流程"):
            cnt = sc.get("total_call_count", 1)
            lines.append(
                f"### 6.1 `{sc['process']}` —— {sc['flow_name']}（{caller} L{sc['line']} 调用 | 全流程调用频次：{cnt} 次）"
            )
            if sc.get("inline_strategy"):
                lines.append(f"- **内联策略建议**：{sc['inline_strategy']}")
            lines.append(f"- **源码路径**：`{sc['source_file']}`")
            lines.append(f"- **调用入参映射**：`{json.dumps(sc['call_inputs'], ensure_ascii=False)}`")
            lines.append(f"- **期望出参接收**：`{sc['call_outputs']}` → 赋值给 `{sc['assigned_vars']}`")
            sub = sc.get("subflow_detail")
            if sub:
                if sub["outputs"]:
                    out_desc = ", ".join(
                        f"`args['{o['output_key']}'] = {o['value_expr']}` (L{o['line']})"
                        for o in sub["outputs"]
                    )
                    lines.append(f"- **子流程内部出参写回**：{out_desc}")
                if sub["semantic_traps"]:
                    for t in sub["semantic_traps"]:
                        lines.append(f"- **子流程语义提醒**：{t}")
                lines.append("- **子流程内部步骤**：")
                for sst in sub["steps"]:
                    s_indent = "  " * (sst["depth"] + 1)
                    lines.append(f"{s_indent}- [L{sst['line']}] **{sst['action']}**：{sst['detail']}")
                if sub.get("custom_module_calls"):
                    lines.append("- **子流程调用的自定义 Python 模块 / 魔法指令**：")
                    for scm in sub["custom_module_calls"]:
                        lines.extend(_render_custom_module_item(scm, indent_prefix="  "))
                if sub["extension_calls"]:
                    lines.append("- **子流程调用的扩展指令**：")
                    for ec in sub["extension_calls"]:
                        lines.append(
                            f"  - [L{ec['line']}] `{ec['activity_code']}.{ec['target']}`（{ec['package_name']} · `{ec['instruction_name']}`）→ {ec.get('xinge_migration_hint', '')}"
                        )
                if sub["http_requests"]:
                    lines.append("- **子流程内部 HTTP 请求**：")
                    for sreq in sub["http_requests"]:
                        lines.append(
                            f"  - [请求 #{sreq['request_index']} / L{sreq['line']}] `{sreq['method']} {sreq['url_template']}`"
                        )
                        if sreq.get("xinge_migration_hint"):
                            lines.append(f"    - [信鸽映射] {sreq['xinge_migration_hint']}")
                        for hz in sreq["hazards"]:
                            lines.append(f"    - [隐患] {hz}")
                        for df in sreq["dumped_files"]:
                            lines.append(f"    - [已导出报文] `{df}`")
    lines.append("")

    lines.append("## 7. 同应用自定义 Python 模块与魔法指令 (`module*.py` / `magic_activities`)")
    if not flow.get("custom_module_calls"):
        has_sub_cm = any(
            bool((sc.get("subflow_detail") or {}).get("custom_module_calls"))
            for sc, _ in _nested_calls(flow, "主流程")
        ) if flow["subflow_calls"] else False
        if has_sub_cm:
            lines.append("- 主流程未直接调用自定义模块（被调子流程中的自定义模块源码已在上方第 6 节展开）。")
        else:
            lines.append("- 未调用自定义 Python 模块或 `magic_activities` 魔法指令。")
    else:
        for cm in flow["custom_module_calls"]:
            lines.extend(_render_custom_module_item(cm))
    lines.append("")

    lines.append("## 8. `xbot_extensions` 扩展指令反解清单")
    if not flow["extension_calls"]:
        lines.append("- 未调用 `xbot_extensions` 扩展指令。")
    else:
        for ec in flow["extension_calls"]:
            src_tag = " [无 xbot_extensions 目录，已从 _block 无损提取]" if ec.get("metadata_source") == "_block_fallback" else ""
            lines.append(
                f"- **[L{ec['line']}] `{ec['activity_code']}.{ec['target']}`** → **{ec['package_name']} / `{ec['instruction_name']}`**{src_tag}"
            )
            lines.append(f"  - 调用入参：`{json.dumps(ec['call_inputs'], ensure_ascii=False)}`")
            lines.append(f"  - 调用出参：`{ec['call_outputs']}` → `{ec['assigned_vars']}`")
            if ec.get("source_file"):
                lines.append(f"  - 扩展子流程源码：`{ec['source_file']}`")
            la = ec.get("local_assets") or {}
            if la.get("invoked_modules"):
                mod_parts = [
                    f"`{m['file_path'] or m['module']}` (`{m['function']}`)"
                    for m in la["invoked_modules"]
                ]
                lines.append(f"  - 扩展内部调用模块：{', '.join(mod_parts)}")
            if la.get("resource_files"):
                res_parts = [
                    f"`{r['file_path'] or r['file_name']}` ({r.get('byte_size', 0):,} bytes)"
                    for r in la["resource_files"]
                ]
                lines.append(f"  - 扩展同包资源文件：{', '.join(res_parts)}（仅目标工程缺失时直接用文件命令原样复制到 `resources/`，严禁读取或改写 `.js` 内容）")
            if ec.get("xinge_migration_hint"):
                lines.append(f"  - 信鸽映射指引：{ec['xinge_migration_hint']}")
            if ec["external_dependencies"]:
                lines.append(f"  - 扩展包声明第三方依赖：`{', '.join(ec['external_dependencies'])}`")
    lines.append("")

    lines.append("## 9. HTTP `rest_request` 无损解包与列配置摘要")
    if not flow["http_requests"]:
        lines.append("- 当前主流程无直接 `rest_request` 调用。")
    else:
        for req in flow["http_requests"]:
            lines.append(
                f"### 请求 #{req['request_index']}（L{req['line']}）：`{req['method']} {req['base_url']}`"
            )
            lines.append(f"- **完整 URL 模板**：`{req['url_template']}`")
            save_desc = (
                f"，直接落盘文件 `{req.get('save_folder')}/{req.get('save_filename')}`"
                if req.get("save_to_file")
                else ""
            )
            lines.append(
                f"- **发送方式**：`{'浏览器上下文 (send_by_web=True)' if req['send_by_web'] else '独立 HTTP 请求'}`，超时 `{req['timeout_seconds']}s`{save_desc}"
            )
            if req.get("xinge_migration_hint"):
                lines.append(f"- **信鸽迁移映射**：{req['xinge_migration_hint']}")
            if req["decoded_query"]:
                lines.append(
                    f"- **Query 参数解码**：`{json.dumps(req['decoded_query'], ensure_ascii=False)}`"
                )
            lines.append(f"- **Headers 键清单**：`{', '.join(req['headers_keys'])}`")
            if req["body_keys"]:
                lines.append(f"- **Body 顶层字段**：`{', '.join(req['body_keys'])}`")
                lines.append(
                    f"- **Body 解包结构预览**：`{json.dumps(req['unpacked_body_preview'], ensure_ascii=False)}`"
                )
            elif req["unpacked_body_preview"]:
                lines.append(
                    f"- **Body 内容预览**：`{json.dumps(req['unpacked_body_preview'], ensure_ascii=False)}`"
                )
            if req["column_configs"]:
                for ccfg in req["column_configs"]:
                    lines.append(
                        f"- **无损提取导出列配置 (`{ccfg['json_path']}`)**：共 **{ccfg['total_items']}** 项（含序号列 {ccfg['index_col_count']} 项，业务数据列 **{ccfg['data_col_count']}** 列）"
                    )
                    lines.append(f"  - 列清单：{', '.join(f'`{c}`' for c in ccfg['data_col_labels'])}")
            if req["hazards"]:
                lines.append("- **抓包硬编码隐患告警**：")
                for hz in req["hazards"]:
                    lines.append(f"  - [WARN] {hz}")
            if req["dumped_files"]:
                lines.append("- **独立 UTF-8 JSON 落盘路径**：")
                for df in req["dumped_files"]:
                    lines.append(f"  - `{df}`")
    lines.append("")

    lines.append("## 10. 按需提取的 `selectorsV2.xml` 选择器")
    sel_map = report["selectors"]
    if not flow["selectors_referenced"] and not sel_map:
        lines.append("- 未引用任何 `package.selector(...)` 元素选择器（纯接口/扩展驱动流程）。")
    else:
        for sname in sorted(set(flow["selectors_referenced"]) | set(sel_map.keys())):
            sinfo = sel_map.get(sname)
            if not sinfo:
                lines.append(f"- `{sname}`：`selectorsV2.xml` 中未找到同名节点")
            else:
                lines.append(
                    f"- **`{sname}`**（分组: `{sinfo.get('group') or '-'}`, 框架: `{sinfo.get('framework') or '-'}`, XPath 参考: `{sinfo.get('xpath_hint') or '-'}`）"
                )
    return "\n".join(lines)


def _resolve_yingdao_apps_dirs(root_arg: Optional[str]) -> Tuple[Path, List[Path]]:
    """定向解析影刀 `apps/` 目录列表（最多 2 层 scandir，严禁全盘 rglob）。"""
    if root_arg and root_arg.strip():
        base = Path(root_arg).expanduser().resolve()
    else:
        local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        base = (Path(local_app) / "ShadowBot" / "users").resolve()

    if not base.exists() or not base.is_dir():
        raise FileNotFoundError(f"未找到影刀根目录：{base}（请通过 --root 显式传入 ShadowBot 或 apps 目录）")

    # 1. 传入的就是单个影刀应用目录
    if (base / "xbot_robot" / "package.json").is_file() or (base / "package.json").is_file():
        return base, []  # 空集合专指 base 本身，绝不枚举其同级应用。

    apps_dirs: List[Path] = []
    # 2. 传入的是 apps 目录本身（下级直接是 <uuid>/xbot_robot/package.json）
    if base.name.lower() == "apps":
        return base, [base]
    # 3. 传入的是 users/<uid> 目录（含子目录 apps）
    if (base / "apps").is_dir():
        apps_dirs.append(base / "apps")
    # 4. 传入的是 ShadowBot 根目录（含 users/<uid>/apps）
    users_dir = base / "users" if (base / "users").is_dir() else base
    if users_dir.is_dir():
        try:
            with os.scandir(users_dir) as it:
                for ent in sorted(it, key=lambda e: e.name):
                    if ent.is_dir(follow_symlinks=False):
                        cand = Path(ent.path) / "apps"
                        if cand.is_dir() and cand not in apps_dirs:
                            apps_dirs.append(cand)
        except OSError:
            pass
    # 5. 若仍为空，检查 base 直接子目录（平铺全库）或二级分类目录（如 `<归档根>/应用/<应用名>/package.json`，排除指令集目录）
    if not apps_dirs:
        skip_cat_names = {"指令集", "extensions", "xbot_extensions", ".git", "__pycache__", "node_modules"}
        try:
            sub_dirs = [
                Path(ent.path)
                for ent in sorted(os.scandir(base), key=lambda e: e.name)
                if ent.is_dir(follow_symlinks=False) and not ent.name.startswith(".")
            ]
            if any(
                (sd / "xbot_robot" / "package.json").is_file() or (sd / "package.json").is_file()
                for sd in sub_dirs
            ):
                apps_dirs.append(base)
            else:
                for cat_dir in sub_dirs:
                    if cat_dir.name.lower() in skip_cat_names or "指令集" in cat_dir.name:
                        continue
                    try:
                        with os.scandir(cat_dir) as cat_it:
                            if any(
                                ce.is_dir(follow_symlinks=False)
                                and (
                                    (Path(ce.path) / "xbot_robot" / "package.json").is_file()
                                    or (Path(ce.path) / "package.json").is_file()
                                )
                                for ce in cat_it
                            ):
                                apps_dirs.append(cat_dir)
                    except OSError:
                        continue
        except OSError:
            pass

    if not apps_dirs:
        raise FileNotFoundError(
            f"在 `{base}` 下未检测到任何影刀 `apps/<UUID>/xbot_robot/package.json` 或平铺 `<应用目录>/package.json`"
        )
    return base, apps_dirs


def _find_yingdao_apps_and_flows(
    query: str, root_arg: Optional[str] = None, limit: int = 8
) -> Dict[str, Any]:
    """跨影刀多应用 O(1) 轻量检索：仅读 `xbot_robot/package.json` 清单，零 `.py` 源码读取。"""
    base, apps_dirs = _resolve_yingdao_apps_dirs(root_arg)
    raw_terms = [t.strip() for t in re.split(r"[\s,，/、]+", query.strip()) if t.strip()]
    if not raw_terms:
        raise ValueError("`--find` 关键词不能为空")
    norm_terms = [_normalize_flow_name(t).lower() for t in raw_terms]
    full_norm = _normalize_flow_name(query).lower()

    scanned_apps = 0
    matched_apps: List[Dict[str, Any]] = []

    for apps_dir in apps_dirs or [base]:
        if not apps_dirs:
            app_paths = [base]
        else:
            try:
                with os.scandir(apps_dir) as it:
                    app_paths = sorted(Path(ent.path) for ent in it if ent.is_dir(follow_symlinks=False))
            except OSError:
                continue
        for app_dir in app_paths:
            if (app_dir / "xbot_robot" / "package.json").is_file():
                robot_dir = app_dir / "xbot_robot"
                pkg_path = robot_dir / "package.json"
            elif (app_dir / "package.json").is_file():
                robot_dir = app_dir
                pkg_path = app_dir / "package.json"
            else:
                continue
            scanned_apps += 1
            try:
                pkg = _read_json_file(pkg_path)
            except Exception:
                continue
            if not isinstance(pkg, dict):
                continue

            app_name = str(pkg.get("name", "") or "").strip()
            norm_app = _normalize_flow_name(app_name).lower()
            flows = pkg.get("flows", []) if isinstance(pkg.get("flows"), list) else []

            app_term_hits = sum(1 for t in norm_terms if t and t in norm_app)
            app_exact = full_norm == norm_app or (full_norm and full_norm in norm_app)

            flow_hits: List[Tuple[float, Dict[str, Any]]] = []
            for fl in flows:
                if not isinstance(fl, dict):
                    continue
                fname = str(fl.get("name", "") or "").strip()
                fcode = str(fl.get("filename", "") or "").strip()
                gname = str(fl.get("groupName", "") or "").strip()
                if not fcode:
                    continue
                norm_fl = _normalize_flow_name(f"{fname} {gname} {fcode}").lower()
                combined_norm = f"{norm_app} {norm_fl}"
                fl_term_hits = sum(1 for t in norm_terms if t and t in norm_fl)
                all_terms_hit = all(t in combined_norm for t in norm_terms)

                fscore = 0.0
                if full_norm and full_norm == _normalize_flow_name(fname).lower():
                    fscore += 10.0
                elif full_norm and full_norm in norm_fl:
                    fscore += 6.0
                if fl_term_hits > 0:
                    fscore += fl_term_hits * 2.5
                if all_terms_hit and fl_term_hits > 0:
                    fscore += 3.0
                if fscore > 0:
                    py_path = robot_dir / f"{fcode}.py"
                    flow_hits.append(
                        (
                            fscore,
                            {
                                "name": fname or fcode,
                                "groupName": gname,
                                "filename": f"{fcode}.py",
                                "file_path": str(py_path),
                                "exists": py_path.is_file(),
                            },
                        )
                    )

            flow_hits.sort(key=lambda item: (-item[0], item[1]["name"]))

            total_score = 0.0
            if app_exact:
                total_score += 8.0
            total_score += app_term_hits * 3.0
            if flow_hits:
                total_score += flow_hits[0][0] + min(len(flow_hits), 5) * 0.3
            if len(norm_terms) > 1 and app_term_hits > 0 and flow_hits:
                total_score += 4.0

            if total_score > 0:
                matched_apps.append(
                    {
                        "score": round(total_score, 2),
                        "app_name": app_name or app_dir.name,
                        "app_dir": str(app_dir),
                        "robot_dir": str(robot_dir),
                        "total_flows": len(flows),
                        "matched_flow_count": len(flow_hits),
                        "matched_flows": [fh[1] for fh in flow_hits[:8]],
                    }
                )

    matched_apps.sort(key=lambda x: (-x["score"], -x["matched_flow_count"], x["app_name"]))
    return {
        "mode": "find",
        "query": query,
        "search_root": str(base),
        "scanned_apps": scanned_apps,
        "matched_count": len(matched_apps),
        "results": matched_apps[: max(1, limit)],
    }


def _render_find_markdown(res: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append(f"# 影刀跨应用秒查结果（关键词：`{res['query']}`）")
    lines.append(
        f"- 扫描根：`{res['search_root']}`（仅读 `package.json`，零 `.py` 源码读取，共扫 {res['scanned_apps']} 个应用，命中 {res['matched_count']} 个）"
    )
    if not res["results"]:
        lines.append("- 未找到匹配应用或子流程，请换用更短关键词或通过 `--root` 指定影刀目录。")
        return "\n".join(lines)
    for idx, item in enumerate(res["results"], start=1):
        lines.append(
            f"\n## {idx}. {item['app_name']}（共 {item['total_flows']} 个子流程，命中 {item['matched_flow_count']} 个）"
        )
        lines.append(f"- **应用目录**：`{item['app_dir']}`")
        if item["matched_flows"]:
            for fl in item["matched_flows"]:
                grp = f" [{fl['groupName']}]" if fl["groupName"] else ""
                lines.append(f"  - `{fl['name']}`{grp} → `{fl['file_path']}`")
        else:
            lines.append("  - *（应用名命中；确定子流程名后请直接传 `--project <应用目录> --name <中文子流程名>`）*")
    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="定点定位并无损解包指定影刀 RPA 子流程（纯 Python 标准库 AST 工具，支持 --find 跨应用秒查）。"
    )
    parser.add_argument(
        "--find",
        type=str,
        default=None,
        help="跨应用秒查关键词（如 \"小红书 优惠券\"；仅读 package.json，绝不扫 .py 源码）",
    )
    parser.add_argument(
        "--root",
        type=str,
        default=None,
        help="配合 --find 使用：影刀根目录 / users 目录 / apps 目录（省略时自动探测默认 ShadowBot 路径）",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=8,
        help="配合 --find 使用：最多返回的应用条数（默认 8）",
    )
    parser.add_argument(
        "--file",
        type=str,
        default=None,
        help="目标影刀子流程源码路径（如 .../xbot_robot/process2.py）",
    )
    parser.add_argument(
        "--project",
        type=str,
        default=None,
        help="影刀工程根目录或 xbot_robot 目录路径（须配合 --name 使用）",
    )
    parser.add_argument(
        "--name",
        type=str,
        default=None,
        help="目标影刀中文子流程名称（配合 --project 定点查询 package.json）",
    )
    parser.add_argument(
        "--dump-payloads",
        type=str,
        default=None,
        help="可选：将无损解码后的 HTTP 请求与百列配置导出为独立 UTF-8 JSON 文件的目录",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="以完整 JSON 格式输出提取报告（默认输出结构化 Markdown）",
    )
    return parser


def main() -> int:
    parser = build_arg_parser()
    args = parser.parse_args()

    # 快捷模式：跨应用秒查（仅读 package.json 清单）
    if args.find and args.find.strip():
        try:
            find_res = _find_yingdao_apps_and_flows(args.find, root_arg=args.root, limit=args.limit)
            if args.json:
                print(json.dumps(find_res, ensure_ascii=False, indent=2))
            else:
                print(_render_find_markdown(find_res))
            return 0
        except Exception as exc:
            sys.stderr.write(f"影刀跨应用秒查失败：{exc}\n")
            return 1

    # 严格门禁：必须提供 `--file` 或 (`--project` + `--name`) 或 `--find`，绝不无参全盘扫目录
    has_file = bool(args.file and args.file.strip())
    has_proj_name = bool(args.project and args.project.strip() and args.name and args.name.strip())
    if not has_file and not has_proj_name:
        if args.project and not args.name:
            sys.stderr.write("错误：使用 `--project` 时必须同时提供 `--name \"<中文子流程名>\"`，禁止无目标全盘扫描。\n")
        elif args.name and not args.project:
            sys.stderr.write("错误：使用 `--name` 时必须同时提供 `--project \"<影刀工程目录>\"`。\n")
        else:
            sys.stderr.write(
                "错误：必须指定 `--file <processN.py>`、`--project <影刀工程目录> --name \"<中文子流程名>\"` 或 `--find \"<关键词>\"`。\n"
            )
        return 1

    dump_dir = Path(args.dump_payloads).resolve() if args.dump_payloads else None

    try:
        if has_file:
            target_py = Path(args.file).resolve()
            if not target_py.is_file():
                sys.stderr.write(f"错误：指定的影刀源码文件不存在：{target_py}\n")
                return 1
            robot_dir = target_py.parent
            project_root = robot_dir.parent if robot_dir.name == "xbot_robot" else robot_dir
            pkg_flows_by_filename: Dict[str, Dict[str, Any]] = {}
            pkg_json_path = robot_dir / "package.json"
            if pkg_json_path.is_file():
                pkg_data = _read_json_file(pkg_json_path)
                for f in pkg_data.get("flows", []) if isinstance(pkg_data, dict) else []:
                    if f.get("filename"):
                        pkg_flows_by_filename[str(f["filename"])] = f
        else:
            project_root, robot_dir, matched_flow, candidates = _locate_flow_by_name(
                Path(args.project), args.name
            )
            if matched_flow is None:
                cand_payload = [
                    {
                        "name": c.get("name"),
                        "groupName": c.get("groupName"),
                        "filename": f"{c.get('filename')}.py",
                    }
                    for c in candidates
                ]
                if args.json:
                    print(
                        json.dumps(
                            {
                                "matched": False,
                                "query_name": args.name,
                                "robot_dir": str(robot_dir),
                                "candidates": cand_payload,
                            },
                            ensure_ascii=False,
                            indent=2,
                        )
                    )
                else:
                    sys.stderr.write(
                        f"未在 `{robot_dir / 'package.json'}` 中精确命中子流程名 `{args.name}`。\n"
                        "以下为近似候选流程（请确认准确名称或直接传入 `--file`）：\n"
                    )
                    for c in cand_payload:
                        sys.stderr.write(
                            f"  - `{c['name']}`（分组: {c['groupName'] or '无'}，文件: `{c['filename']}`）\n"
                        )
                return 1

            pkg_data = _read_json_file(robot_dir / "package.json")
            pkg_flows_by_filename = {
                str(f["filename"]): f
                for f in (pkg_data.get("flows", []) if isinstance(pkg_data, dict) else [])
                if f.get("filename")
            }
            target_py = robot_dir / f"{matched_flow['filename']}.py"
            if target_py.resolve().parent != robot_dir.resolve():
                raise ValueError("package.json 的流程路径越出目标应用")
            if not target_py.is_file():
                sys.stderr.write(f"错误：package.json 指向的源码文件不存在：{target_py}\n")
                return 1

        ext_resolver = ExtensionMetadataResolver(project_root)
        mod_resolver = CustomModuleResolver(robot_dir)
        call_stack: Set[Path] = set()
        subflow_cache: Dict[Path, Dict[str, Any]] = {}
        req_counter = [0]

        flow_report = _parse_yingdao_flow(
            file_path=target_py,
            robot_dir=robot_dir,
            project_root=project_root,
            pkg_flows_by_filename=pkg_flows_by_filename,
            ext_resolver=ext_resolver,
            mod_resolver=mod_resolver,
            call_stack=call_stack,
            subflow_cache=subflow_cache,
            req_counter=req_counter,
            dump_dir=dump_dir,
        )
        app_resource_files = _collect_app_resource_files(project_root, robot_dir)
        flow_report["app_resource_files"] = app_resource_files
        _annotate_subflow_counts_and_hints(flow_report, ext_resolver.ext_dir_exists, app_resource_files)

        flow_name_map = {
            k: str(v.get("name") or k) for k, v in pkg_flows_by_filename.items()
        }
        upstream_flow_keys = _find_upstream_flow_keys(
            robot_dir, target_py.stem, flow_name_map
        )
        flow_report["upstream_flow_keys"] = upstream_flow_keys

        all_selectors = set(flow_report["selectors_referenced"])
        selectors_detail = _extract_selectors_from_xml(
            robot_dir / "selectorsV2.xml", all_selectors
        )

        full_report = {
            "matched": True,
            "project_root": str(project_root),
            "robot_dir": str(robot_dir),
            "xbot_extensions_dir_present": ext_resolver.ext_dir_exists,
            "app_resource_files": app_resource_files,
            "dump_payloads_dir": str(dump_dir) if dump_dir else None,
            "upstream_flow_keys": upstream_flow_keys,
            "target_flow": flow_report,
            "selectors": selectors_detail,
        }

        if args.json:
            print(json.dumps(full_report, ensure_ascii=False, indent=2))
        else:
            print(_render_markdown_report(full_report))
        return 0

    except Exception as exc:
        sys.stderr.write(f"解析影刀流程失败：{exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
