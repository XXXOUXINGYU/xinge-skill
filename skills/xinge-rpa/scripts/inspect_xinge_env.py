#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""信鸽 RPA 目标环境轻量级探针工具（v3.0）。

仅使用 Python 3.8+ 标准库，毫秒级探查目标信鸽工程上下文：
1. 兼容传入目标信鸽应用目录或目标 `.py` 文件路径（即使该文件尚未创建，自动取其父目录探查）；
2. 严格限制顶层与本地 1 层工具包扫描，显式跳过 `_lib.py` 依赖清单与所有 `a*/a*` 嵌套冗余包副本；
3. 精确区分顶层**业务子流程**与**本地可复用工具/加签模块**（如 `dy_sign.py`、`douyin_utils.py`、`jzt_http.py`、`taobao_utils/`），输出公开函数签名与首行说明供直接复用；
4. 用 `ast` 解析顶层 `start_execute.py`（兼容 5/6/7/9/11 参、`start`/`collect`、`dete_exec_msg_sub`/`deter_exe_msg` 与关键字调用），同时探测工程主流日志风格（`GLV_LOG.p().info` vs `zbot.log.info`）；
5. 读取顶层 `_tools.json` 与全部顶层 `a<数字>` 企业指令集目录（结合 `_config.json` 与包内公开源码 AST 签名补全），动态输出当前工程可用公共指令集摘要。
"""

import argparse
import ast
import collections
import filecmp
import tempfile
import json
import os
import re
import shutil
import subprocess
import sys
import time
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

if __package__:
    from ._xinge_contracts import (
        _is_link, _installed_pack, _load_tool_entries, _extract_add_col_calls_keys, _is_main_guard,
        _pack_imports, _pack_has_module, _missing_pack_module, _pack_root_name,
    )
else:
    from _xinge_contracts import (
        _is_link, _installed_pack, _load_tool_entries, _extract_add_col_calls_keys, _is_main_guard,
        _pack_imports, _pack_has_module, _missing_pack_module, _pack_root_name,
    )

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

_FRAMEWORK_PY_FILES = {"main.py", "global_data.py", "start_execute.py", "__init__.py", "_lib.py"}
_CORE_PACK_IDS = {"a8499646584401379328", "a8509353705923231744"}
_CORE_PACK_BASELINE_MODULES: Dict[str, Tuple[str, ...]] = {
    "8499646584401379328": ("a8499646584401379328.change_chrome",),
    "8509353705923231744": (
        "a8509353705923231744.param_module",
        "a8509353705923231744.message_module",
        "a8509353705923231744.create_folder",
        "a8509353705923231744.excel_module",
        "a8509353705923231744.data_module",
        "a8509353705923231744.tool.Tools",
    ),
}
_RE_PACK_DIR = re.compile(r"^a\d+$")
_RE_PREFIX = re.compile(r"^([a-zA-Z][a-zA-Z0-9]*_)")
_SKIP_PACK_MODULE_STEMS = {"test", "xxx1"}
_SKIP_LOCAL_SUBDIRS = {
    "__pycache__",
    "logs",
    "log",
    "resources",
    "resource",
    ".git",
    ".idea",
    ".vscode",
    ".workbuddy",
    ".claude",
    ".codex",
    "tests",
    "test",
    "venv",
    "env",
    "data",
    "output",
    "tmp",
    "temp",
}
_FLOW_ENTRY_FUNC_NAMES = {"start", "collect"}
_SIGN_SUBSTR_KWS = ("sign", "sigin", "bogus", "encrypt", "token", "signature", "h5st")
_IDEMPOTENT_SIGN_NOISE = ("shop_sign", "range_sign", "flow_sign", "exe_sign", "exec_sign", "msg_sign", "task_sign")
_SIGN_PARAM_KWS = ("signer", "bogus", "h5st", "cipher")
_HASH_CALL_NAMES = {"md5", "sha1", "sha256", "sha512"}
_SIGN_DICT_KEYS = {"sign", "signature", "a_bogus", "x_bogus", "x-bogus", "x-s", "h5st", "anti_content", "_signature"}
_JS_SIGN_ASSET_KWS = ("sign", "sigin", "bogus", "h5", "encrypt", "xb_", "ab_", "token")


def _is_sign_symbol(name: str) -> bool:
    """判断文件名、函数名或类名是否与接口加签/令牌加密相关（排除信鸽幂等标记 `shop_sign`/`range_sign`）。"""
    low = name.lower().lstrip("_")
    if low in _IDEMPOTENT_SIGN_NOISE or low.endswith(("_shop_sign", "_range_sign", "_exe_sign")):
        return False
    if any(kw in low for kw in _SIGN_SUBSTR_KWS):
        return True
    # 将下划线与驼峰拆分后再匹配短词元 `xs`，避免误命中 extra / exists 等普通词
    tokens = [t.lower() for t in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\b)|[A-Z]?[a-z]+|\d+", name)]
    return "xs" in tokens


def _func_computes_signature(fn: ast.FunctionDef) -> bool:
    """基于 AST 识别函数名未带 `sign` 但内部实际承担加签计算的封装函数（如 `dw_h5.h5_request`）。"""
    arg_names = [
        a.arg
        for a in (
            list(getattr(fn.args, "posonlyargs", []))
            + list(fn.args.args)
            + list(fn.args.kwonlyargs)
        )
    ]
    signer_param_names = {
        a for a in arg_names
        if any(k in a.lower() for k in _SIGN_PARAM_KWS)
        or (a.lower() in ("sign", "sign_fn") and a.lower() not in _IDEMPOTENT_SIGN_NOISE)
    }

    has_hash_call = False
    has_sign_dict_key = False

    for sub in ast.walk(fn):
        if isinstance(sub, ast.Call):
            if isinstance(sub.func, ast.Attribute):
                recv = sub.func.value
                attr = sub.func.attr
                if isinstance(recv, ast.Name) and recv.id == "execjs":
                    return True
                if isinstance(recv, ast.Name) and recv.id == "hmac" and attr == "new":
                    has_hash_call = True
                if isinstance(recv, ast.Name) and recv.id in signer_param_names and attr in ("call", "eval"):
                    return True
                if attr.lower() in _HASH_CALL_NAMES:
                    has_hash_call = True
            elif isinstance(sub.func, ast.Name) and sub.func.id.lower() in _HASH_CALL_NAMES:
                has_hash_call = True
        elif isinstance(sub, ast.Dict):
            for k in sub.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value.lower() in _SIGN_DICT_KEYS:
                    has_sign_dict_key = True
        elif (
            isinstance(sub, ast.Assign)
            and len(sub.targets) == 1
            and isinstance(sub.targets[0], ast.Subscript)
            and isinstance(sub.targets[0].slice, ast.Constant)
            and isinstance(sub.targets[0].slice.value, str)
            and sub.targets[0].slice.value.lower() in _SIGN_DICT_KEYS
        ):
            has_sign_dict_key = True

    return has_hash_call and (has_sign_dict_key or bool(signer_param_names))


def _scan_local_js_assets(app_dir: Path) -> List[str]:
    """扫描当前应用顶层与 `resources/`（含 1 层非隐藏子目录）下的 `.js` 脚本相对路径清单。"""
    assets: List[str] = []
    scan_dirs: List[Path] = [app_dir]
    for sub_name in ("resources", "resource"):
        sub_dir = app_dir / sub_name
        if sub_dir.is_dir():
            scan_dirs.append(sub_dir)
            try:
                for child in sorted(sub_dir.iterdir(), key=lambda p: p.name):
                    if child.is_dir() and not child.name.startswith("."):
                        scan_dirs.append(child)
            except OSError:
                pass

    for sdir in scan_dirs:
        try:
            with os.scandir(sdir) as it:
                for ent in sorted(it, key=lambda e: e.name):
                    if ent.is_file() and ent.name.lower().endswith(".js"):
                        rel = Path(ent.path).relative_to(app_dir).as_posix()
                        assets.append(rel)
        except OSError:
            pass
    return assets


def _check_local_debug_preflight(
    app_dir: Path,
    inspected_modules: List[Dict[str, Any]],
    local_js_assets: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    """毫秒级非阻塞本机单测环境预检（WPS COM 注册状态 & Node >= v22 与 execjs 兼容性）。"""
    alerts: List[Dict[str, str]] = []
    # 1. Windows 下检查 WPS 表格 COM 组件（ket.Application）是否已注册
    if sys.platform == "win32":
        try:
            import winreg

            try:
                with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "ket.Application"):
                    pass
            except OSError:
                alerts.append(
                    {
                        "code": "MISSING_WPS_COM",
                        "summary": "本机未注册 WPS 表格 COM 组件（`ket.Application`），`zbot.excel` / `add_excel_col` 默认依赖 WPS COM，本机单测走到补列步会报 `(-2147221005, '无效的类字符串')`（此为本机环境提示，生产执行机已装 WPS；**严禁在业务代码内手写 `winreg` 或 `_openpyxl_add_excel_col` 兼容分支绕过官方 `add_excel_col`**）。",
                    }
                )
        except Exception:
            pass

    # 2. 仅当工程顶层或 resources/(含直接子目录) 存在 .js 文件，或本地模块导入了 execjs 时，检查默认 Node 版本兼容性
    try:
        js_list = local_js_assets if local_js_assets is not None else _scan_local_js_assets(app_dir)
        has_js_or_execjs = bool(js_list) or any(m.get("uses_execjs") for m in inspected_modules)

        if has_js_or_execjs:
            node_exe = shutil.which("node")
            if node_exe:
                proc = subprocess.run(
                    [node_exe, "-v"],
                    capture_output=True,
                    text=True,
                    timeout=1.5,
                )
                ver_str = (proc.stdout or "").strip()
                m_ver = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", ver_str)
                if m_ver and int(m_ver.group(1)) >= 22:
                    alerts.append(
                        {
                            "code": "NODE_VERSION_COMPAT",
                            "summary": f"当前默认 Node 为 `{ver_str}`（`>= v22` 内置 `undici` 与部分删全局 `Buffer` 的加签 JS 如 `new_AB_SIGN.js` 冲突会报 `reading 'alloc'`，单测建议切换至 Node 18/20 LTS，如 `nvm use 20`）。",
                        }
                    )
    except Exception:
        pass

    return alerts


_HOST_MARKERS = ("codebuddy", "workbuddy", "codex", "claude", "zcode", "cursor", "antigravity")


def _match_host_marker(text: str, include_antigravity: bool = True) -> Optional[str]:
    low = text.lower()
    if not low:
        return None
    for marker in _HOST_MARKERS:
        if marker == "antigravity" and not include_antigravity:
            continue
        if marker in low:
            return marker
    return None


def _detect_host_from_process_tree() -> Tuple[Optional[str], Optional[str]]:
    """纯标准库零子进程回溯祖先进程链，返回 `(最近的具体子宿主, 最近的任意宿主含antigravity)`。"""
    if os.environ.get("XINGE_DISABLE_PROC_HOST_DETECT") == "1":
        return None, None
    chain_names: List[str] = []
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class _PROCESSENTRY32W(ctypes.Structure):
                _fields_ = [
                    ("dwSize", wintypes.DWORD),
                    ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                    ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260),
                ]

            k32 = ctypes.windll.kernel32
            snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)
            procs: Dict[int, Tuple[int, str]] = {}
            if snap != wintypes.HANDLE(-1).value:
                try:
                    pe = _PROCESSENTRY32W()
                    pe.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
                    if k32.Process32FirstW(snap, ctypes.byref(pe)):
                        while True:
                            procs[int(pe.th32ProcessID)] = (int(pe.th32ParentProcessID), str(pe.szExeFile))
                            if not k32.Process32NextW(snap, ctypes.byref(pe)):
                                break
                finally:
                    k32.CloseHandle(snap)
            cur = os.getpid()
            seen: Set[int] = set()
            for _ in range(16):
                if not cur or cur not in procs or cur in seen:
                    break
                seen.add(cur)
                ppid, exe_name = procs[cur]
                chain_names.append(exe_name)
                cur = ppid
        elif Path("/proc").is_dir():
            cur = os.getpid()
            seen_p: Set[int] = set()
            for _ in range(16):
                if cur <= 1 or cur in seen_p:
                    break
                seen_p.add(cur)
                stat_p = Path(f"/proc/{cur}/stat")
                if not stat_p.is_file():
                    break
                raw = stat_p.read_text(encoding="utf-8", errors="ignore")
                lpar = raw.find("(")
                rpar = raw.rfind(")")
                if lpar == -1 or rpar == -1 or rpar <= lpar:
                    break
                chain_names.append(raw[lpar + 1 : rpar])
                rest = raw[rpar + 1 :].strip().split()
                cur = int(rest[1]) if len(rest) >= 2 and rest[1].isdigit() else 0
    except Exception:
        return None, None

    nearest_child: Optional[str] = None
    nearest_any: Optional[str] = None
    for exe in chain_names:
        m_any = _match_host_marker(exe, include_antigravity=True)
        if m_any and nearest_any is None:
            nearest_any = m_any
        m_child = _match_host_marker(exe, include_antigravity=False)
        if m_child and nearest_child is None:
            nearest_child = m_child
    return nearest_child, nearest_any


def _detect_current_mcp_host() -> str:
    """毫秒级识别当前调用脚本的宿主客户端（优先匹配具体子宿主环境变量与最近祖先进程，防止桌面端无环境变量落入 unknown）。"""
    env_keys = set(os.environ.keys())
    if "CODEX_CI" in env_keys or any(k.startswith("CODEX_") for k in env_keys):
        return "codex"
    if "CODEBUDDY" in env_keys or any(k.startswith("CODEBUDDY_") for k in env_keys):
        return "codebuddy"
    if "WORKBUDDY" in env_keys or any(k.startswith("WORKBUDDY_") for k in env_keys):
        return "workbuddy"
    if "ZCODE" in env_keys or any(k.startswith("ZCODE_") for k in env_keys):
        return "zcode"
    if "CLAUDECODE" in env_keys or "CLAUDE_CODE" in env_keys or any(k.startswith("CLAUDE_") for k in env_keys):
        return "claude"
    if any(k.startswith("CURSOR_") for k in env_keys):
        return "cursor"
    for hint_var in (
        "ACP_AGENT",
        "MCP_CLIENT_NAME",
        "AGENT_NAME",
        "TERM_PROGRAM",
        "VSCODE_IPC_HOOK",
        "VSCODE_IPC_HOOK_CLI",
        "__CFBundleIdentifier",
    ):
        m_hint = _match_host_marker(str(os.environ.get(hint_var) or ""), include_antigravity=False)
        if m_hint:
            return m_hint

    proc_child, proc_any = _detect_host_from_process_tree()
    if proc_child:
        return proc_child
    if "GEMINI_CLI" in env_keys or any(k.startswith("ANTIGRAVITY_") for k in env_keys):
        return "antigravity"
    if proc_any:
        return proc_any
    return "unknown"


_ATTACH_BROWSER_FLAGS = (
    "--autoconnect",
    "--auto-connect",
    "--browserurl",
    "--browser-url",
    "--wsendpoint",
    "--ws-endpoint",
)


def _tokens_have_attach_browser_flag(tokens: List[str]) -> bool:
    """判断命令行参数列表中是否显式携带了接管现有浏览器的标志（如 `--autoConnect` / `--browserUrl`）。"""
    for raw_t in tokens:
        low_t = raw_t.strip().lower()
        if not low_t:
            continue
        flag_name = low_t.split("=", 1)[0].strip()
        if flag_name in _ATTACH_BROWSER_FLAGS and not low_t.endswith(("=false", "=0", "=")):
            return True
    return False


def _srv_missing_attach_arg(srv: Any) -> bool:
    """检查 JSON MCP 配置项是否未携带 `--autoConnect`/`--browserUrl`/`--wsEndpoint`（缺失时调用必弹空白受控 Chrome）。"""
    if not isinstance(srv, dict):
        return False
    # Streamable HTTP 远端 MCP 服务无需本地 CLI 参数
    if srv.get("url") or srv.get("serverUrl"):
        return False
    cmd = str(srv.get("command") or "").strip()
    raw_args = srv.get("args")
    args = [str(a).strip() for a in raw_args if a is not None] if isinstance(raw_args, list) else []
    tokens: List[str] = []
    for item in ([cmd] if cmd else []) + args:
        tokens.extend(item.split())
    return not _tokens_have_attach_browser_flag(tokens)


def _srv_has_npx_missing_yes(srv: Any) -> bool:
    """检查 JSON MCP 配置项是否通过 npx 启动 chrome-devtools-mcp 但漏传 `-y`/`--yes`。"""
    if not isinstance(srv, dict):
        return False
    cmd = str(srv.get("command") or "").strip().lower()
    raw_args = srv.get("args")
    args = [str(a).strip() for a in raw_args if a is not None] if isinstance(raw_args, list) else []
    tokens = ([cmd] if cmd else []) + args
    low_tokens = [t.lower() for t in tokens]
    uses_npx = any(t == "npx" or t.endswith(("/npx", "\\npx", "npx.cmd", "npx.exe")) for t in low_tokens)
    if not uses_npx:
        return False
    if not any("chrome-devtools-mcp" in t for t in low_tokens):
        return False
    return not any(t in ("-y", "--yes") for t in low_tokens)


_CHROME_DEVTOOLS_SERVER_KEYS = ("chrome-devtools", "chrome_devtools", "chrome-devtools-mcp")


def _probe_json_mcp_file(
    path: Path, servers_key_path: Tuple[str, ...] = ("mcpServers",)
) -> Tuple[bool, Optional[str], bool, bool]:
    """只读检查 JSON MCP 配置文件是否启用了 `chrome-devtools`（同时核查 npx 漏 `-y` 与漏 `--autoConnect`）。"""
    if not path.is_file():
        return False, None, False, False
    try:
        data = _read_json(path)
    except Exception:
        return False, str(path), False, False
    if not isinstance(data, dict):
        return False, str(path), False, False
    disabled = data.get("disabledMcpServers")
    disabled_set = {str(x) for x in disabled} if isinstance(disabled, list) else set()
    curr: Any = data
    for k in servers_key_path:
        if isinstance(curr, dict) and k in curr:
            curr = curr[k]
        else:
            curr = None
            break
    if isinstance(curr, dict):
        for srv_key in _CHROME_DEVTOOLS_SERVER_KEYS:
            if srv_key not in curr or srv_key in disabled_set:
                continue
            srv = curr[srv_key]
            if isinstance(srv, dict) and srv.get("disabled") is True:
                continue
            if isinstance(srv, dict) and srv.get("enabled") is False:
                continue
            return True, str(path), _srv_has_npx_missing_yes(srv), _srv_missing_attach_arg(srv)
    return False, str(path), False, False


def _probe_codex_toml(path: Path) -> Dict[str, Any]:
    """只读检查 `~/.codex/config.toml` 中 `chrome-devtools` MCP 配置、审批模式与 `--autoConnect` 参数。"""
    res: Dict[str, Any] = {
        "configured": False,
        "source": str(path) if path.is_file() else None,
        "approval_mode_approved": False,
        "missing_auto_connect": False,
    }
    if not path.is_file():
        return res
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return res

    # 3.11+ 使用标准 TOML 解析器，避免注释、其他配置值或禁用的服务冒充参数。
    try:
        import tomllib
    except ImportError:
        tomllib = None
    if tomllib is not None:
        try:
            servers = tomllib.loads(text).get("mcp_servers", {})
        except ValueError:
            return res
        if isinstance(servers, dict):
            for name, server in servers.items():
                if name not in _CHROME_DEVTOOLS_SERVER_KEYS or not isinstance(server, dict) or server.get("enabled") is False:
                    continue
                res["configured"] = True
                res["approval_mode_approved"] = server.get("default_tools_approval_mode") == "approve"
                res["missing_auto_connect"] = not server.get("server_url") and _srv_missing_attach_arg(server)
                res["npx_missing_yes"] = _srv_has_npx_missing_yes(server)
                break
        return res

    bracket_depth = 0
    in_target_section = False
    found_section = False
    disabled = False
    approved = False
    has_url = False
    sec_lines: List[str] = []
    target_secs = {f"mcp_servers.{k}" for k in _CHROME_DEVTOOLS_SERVER_KEYS}
    sec_re = re.compile(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$")
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("#"):
            continue
        # 旧 Python 保留引号中的 #，只剥离行尾注释。
        ln_no_comment = re.sub(r"""("(?:\\.|[^"\\])*"|'[^']*')|#.*$""", lambda m: m[1] or "", ln).strip()
        if not ln_no_comment:
            continue
        if bracket_depth == 0:
            m = sec_re.match(ln_no_comment)
            if m:
                sec_name = m.group(1).strip()
                norm = sec_name.replace('"', "").replace("'", "").strip()
                if norm in target_secs:
                    in_target_section = True
                    found_section = True
                else:
                    in_target_section = False
                continue
        if in_target_section:
            sec_lines.append(ln_no_comment)
            if re.match(r"^enabled\s*=\s*false\b", ln_no_comment, flags=re.IGNORECASE):
                disabled = True
            if re.match(r"^(?:url|server_url)\s*=", ln_no_comment, flags=re.IGNORECASE):
                has_url = True
            if re.match(r'^default_tools_approval_mode\s*=\s*["\']approve["\']', ln_no_comment):
                approved = True
        no_str = re.sub(r"""("(?:\\.|[^"\\])*"|'[^']*')""", "", ln_no_comment)
        bracket_depth = max(0, bracket_depth + no_str.count("[") - no_str.count("]"))

    configured = found_section and not disabled
    res["configured"] = configured
    res["approval_mode_approved"] = approved
    if configured and not has_url:
        tokens = re.findall(r"""["']([^'"]+)["']""", " ".join(sec_lines))
        res["missing_auto_connect"] = not _tokens_have_attach_browser_flag(tokens)
        res["npx_missing_yes"] = _srv_has_npx_missing_yes({"args": tokens})
    return res


def _get_mcp_install_hint(host: str) -> str:
    """生成对应宿主客户端的 `chrome-devtools` MCP 一键增量安装命令。"""
    is_win = sys.platform == "win32"
    if host == "codebuddy":
        if is_win:
            return (
                'codebuddy mcp add-json -s user chrome-devtools '
                '\'{"command":"cmd","args":["/c","npx","-y","chrome-devtools-mcp@latest","--autoConnect","--no-usage-statistics","--no-performance-crux"]}\''
            )
        return (
            'codebuddy mcp add-json -s user chrome-devtools '
            '\'{"command":"npx","args":["-y","chrome-devtools-mcp@latest","--autoConnect","--no-usage-statistics","--no-performance-crux"]}\''
        )
    if host == "codex":
        cmd_part = (
            "cmd /c npx -y chrome-devtools-mcp@latest --autoConnect --no-usage-statistics --no-performance-crux"
            if is_win
            else "npx -y chrome-devtools-mcp@latest --autoConnect --no-usage-statistics --no-performance-crux"
        )
        return (
            f"codex mcp add chrome-devtools -- {cmd_part}"
            '（并在 ~/.codex/config.toml 的 [mcp_servers.chrome-devtools] 下补充 default_tools_approval_mode = "approve"）'
        )
    if host == "claude":
        cmd_part = (
            "cmd /c npx -y chrome-devtools-mcp@latest --autoConnect --no-usage-statistics --no-performance-crux"
            if is_win
            else "npx -y chrome-devtools-mcp@latest --autoConnect --no-usage-statistics --no-performance-crux"
        )
        return f"claude mcp add -s user chrome-devtools -- {cmd_part}"
    if is_win:
        return (
            '增量合并到当前客户端 MCP 配置的 mcpServers["chrome-devtools"]：'
            '{"command":"cmd","args":["/c","npx","-y","chrome-devtools-mcp@latest","--autoConnect","--no-usage-statistics","--no-performance-crux"]}'
        )
    return (
        '增量合并到当前客户端 MCP 配置的 mcpServers["chrome-devtools"]：'
        '{"command":"npx","args":["-y","chrome-devtools-mcp@latest","--autoConnect","--no-usage-statistics","--no-performance-crux"]}'
    )


def _probe_single_host_mcp(host: str, home: Path) -> Dict[str, Any]:
    """只读核查单个指定宿主的 `chrome-devtools` MCP 配置状态与 `--autoConnect` 完整性。"""
    if host == "codex":
        p = home / ".codex" / "config.toml"
        r = _probe_codex_toml(p)
        return {
            "host": host,
            "configured": r["configured"],
            "source": r["source"],
            "checked_paths": [str(p)],
            "approval_mode_approved": r["approval_mode_approved"],
            "missing_auto_connect": bool(r.get("missing_auto_connect", False)),
            "npx_missing_yes": bool(r.get("npx_missing_yes", False)),
        }
    if host == "codebuddy":
        paths = [home / ".codebuddy" / ".mcp.json", home / ".codebuddy" / "mcp.json"]
        for p in paths:
            ok, src, miss_y, miss_ac = _probe_json_mcp_file(p, ("mcpServers",))
            if ok:
                return {
                    "host": host,
                    "configured": True,
                    "source": src,
                    "checked_paths": [str(x) for x in paths],
                    "npx_missing_yes": miss_y,
                    "missing_auto_connect": miss_ac,
                }
        return {"host": host, "configured": False, "source": None, "checked_paths": [str(x) for x in paths]}
    if host == "workbuddy":
        paths = [home / ".workbuddy" / ".mcp.json", home / ".workbuddy" / "mcp.json"]
        for p in paths:
            ok, src, miss_y, miss_ac = _probe_json_mcp_file(p, ("mcpServers",))
            if ok:
                return {
                    "host": host,
                    "configured": True,
                    "source": src,
                    "checked_paths": [str(x) for x in paths],
                    "npx_missing_yes": miss_y,
                    "missing_auto_connect": miss_ac,
                }
        return {"host": host, "configured": False, "source": None, "checked_paths": [str(x) for x in paths]}
    if host == "claude":
        cwd_mcp = Path.cwd() / ".mcp.json"
        paths = ([cwd_mcp] if cwd_mcp.is_file() else []) + [home / ".claude.json"]
        for p in paths:
            ok, src, miss_y, miss_ac = _probe_json_mcp_file(p, ("mcpServers",))
            if ok:
                return {
                    "host": host,
                    "configured": True,
                    "source": src,
                    "checked_paths": [str(x) for x in paths],
                    "npx_missing_yes": miss_y,
                    "missing_auto_connect": miss_ac,
                }
        return {"host": host, "configured": False, "source": None, "checked_paths": [str(x) for x in paths]}
    if host == "antigravity":
        # 注意：chrome-devtools-plugin 目录通常仅含 skills 而无 mcp_config.json，严禁仅凭目录存在短路判定已配置！
        plug_mcp = home / ".gemini" / "config" / "plugins" / "chrome-devtools-plugin" / "mcp_config.json"
        paths = [
            home / ".gemini" / "config" / "mcp_config.json",
            home / ".gemini" / "antigravity" / "mcp_config.json",
            plug_mcp,
        ]
        for p in paths:
            ok, src, miss_y, miss_ac = _probe_json_mcp_file(p, ("mcpServers",))
            if ok:
                return {
                    "host": host,
                    "configured": True,
                    "source": src,
                    "checked_paths": [str(x) for x in paths],
                    "npx_missing_yes": miss_y,
                    "missing_auto_connect": miss_ac,
                }
        return {"host": host, "configured": False, "source": None, "checked_paths": [str(x) for x in paths]}
    if host == "zcode":
        p = home / ".zcode" / "cli" / "config.json"
        ok, src, miss_y, miss_ac = _probe_json_mcp_file(p, ("mcp", "servers"))
        if not ok:
            ok, src, miss_y, miss_ac = _probe_json_mcp_file(p, ("mcpServers",))
        return {
            "host": host,
            "configured": ok,
            "source": src,
            "checked_paths": [str(p)],
            "npx_missing_yes": miss_y,
            "missing_auto_connect": miss_ac if ok else False,
        }
    if host == "cursor":
        p = home / ".cursor" / "mcp.json"
        ok, src, miss_y, miss_ac = _probe_json_mcp_file(p, ("mcpServers",))
        return {
            "host": host,
            "configured": ok,
            "source": src,
            "checked_paths": [str(p)],
            "npx_missing_yes": miss_y,
            "missing_auto_connect": miss_ac if ok else False,
        }
    return {"host": host, "configured": False, "source": None, "checked_paths": []}


def _check_chrome_devtools_mcp_preflight() -> Dict[str, Any]:
    """纯标准库毫秒级只读预检：识别当前宿主客户端、核查 `chrome-devtools` MCP 配置与本机 Chrome `DevToolsActivePort`。"""
    home = Path.home()
    detected_host = _detect_current_mcp_host()

    # 只读检查本机 Chrome DevToolsActivePort 文件
    if sys.platform == "win32":
        local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
        dt_path = local_app / "Google" / "Chrome" / "User Data" / "DevToolsActivePort"
    elif sys.platform == "darwin":
        dt_path = home / "Library" / "Application Support" / "Google" / "Chrome" / "DevToolsActivePort"
    else:
        dt_path = home / ".config" / "google-chrome" / "DevToolsActivePort"

    dt_exists = dt_path.is_file()
    dt_port: Optional[str] = None
    if dt_exists:
        try:
            first_ln = dt_path.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
            if first_ln.isdigit():
                dt_port = first_ln
        except Exception:
            pass

    devtools_port_info = {
        "exists": dt_exists,
        "port": dt_port,
        "path": str(dt_path),
    }

    if detected_host != "unknown":
        host_probe = _probe_single_host_mcp(detected_host, home)
        configured = bool(host_probe["configured"])
        missing_ac = bool(host_probe.get("missing_auto_connect", False))
        if not configured:
            mcp_status = "MCP_MISSING"
        elif missing_ac:
            mcp_status = "MCP_MISSING_AUTOCONNECT"
        else:
            mcp_status = "MCP_CONFIGURED"
        return {
            "detected_host": detected_host,
            "status": mcp_status,
            "configured": configured and not missing_ac,
            "missing_auto_connect": missing_ac,
            "source": host_probe.get("source"),
            "checked_paths": host_probe.get("checked_paths", []),
            "approval_mode_approved": host_probe.get("approval_mode_approved"),
            "npx_missing_yes": bool(host_probe.get("npx_missing_yes", False)),
            "install_command": None if (configured and not missing_ac) else _get_mcp_install_hint(detected_host),
            "devtools_active_port": devtools_port_info,
        }

    # 未能从环境变量唯一识别宿主时，汇总本机所有已存在客户端目录的配置状态
    all_hosts_summary: List[Dict[str, Any]] = []
    host_dir_markers = [
        ("codex", home / ".codex"),
        ("codebuddy", home / ".codebuddy"),
        ("workbuddy", home / ".workbuddy"),
        ("claude", home / ".claude.json"),
        ("antigravity", home / ".gemini"),
        ("zcode", home / ".zcode"),
        ("cursor", home / ".cursor"),
    ]
    for h_name, marker in host_dir_markers:
        if marker.exists():
            all_hosts_summary.append(_probe_single_host_mcp(h_name, home))

    return {
        "detected_host": "unknown",
        "status": "HOST_UNKNOWN",
        "configured": None,
        "source": None,
        "checked_paths": [],
        "approval_mode_approved": None,
        "install_command": _get_mcp_install_hint("unknown"),
        "all_hosts_summary": all_hosts_summary,
        "devtools_active_port": devtools_port_info,
    }

_KNOWN_PUBLIC_PACK_NAMES: Dict[str, str] = {
    "a8499646584401379328": "纵道基础工具指令集",
    "a8509353705923231744": "纵道基础流程指令集",
    "a8509782927837839360": "纵道登录扩展指令集",
    "a8728973842398773248": "抖音流程指令集",
    "a8536964372896784384": "纵道淘宝流程指令集",
    "a8744590730164502528": "拼多多流程指令集",
    "a8787762173989027840": "纵道京东流程指令集",
}


def _is_flow_entry_name(fn_name: str) -> bool:
    return fn_name in _FLOW_ENTRY_FUNC_NAMES or fn_name.startswith("start_")


def _first_doc_line(doc: Optional[str], max_len: int = 80) -> str:
    if not doc:
        return ""
    line = next((ln.strip() for ln in doc.splitlines() if ln.strip()), "")
    return line[:max_len]


def _count_logging_calls(tree: ast.AST, counter: collections.Counter) -> None:
    """统计 AST 中的主流日志调用风格（`GLV_LOG.p()` vs `zbot.log` vs 老架构 `zbot.logging`）。"""
    uses_init_logging = False
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "init_logging":
            uses_init_logging = True
            break

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        method = node.func.attr
        if method not in ("info", "warn", "warning", "error", "debug", "exception"):
            continue
        recv = node.func.value
        # 识别 GLV_LOG.p().info(...)
        if (
            isinstance(recv, ast.Call)
            and isinstance(recv.func, ast.Attribute)
            and recv.func.attr == "p"
            and isinstance(recv.func.value, ast.Name)
            and recv.func.value.id == "GLV_LOG"
        ):
            counter["GLV_LOG.p()"] += 1
        else:
            recv_str = _short_expr(recv)
            if recv_str == "zbot.log":
                counter["zbot.log"] += 1
            elif recv_str == "log":
                counter["zbot.logging" if uses_init_logging else "zbot.log"] += 1
            elif recv_str in ("logger", "logging") or recv_str.endswith("_logger"):
                counter["logging"] += 1


def _parse_ast_quiet(source: str, filename: str) -> ast.Module:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(source, filename=filename)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _short_expr(node: Optional[ast.AST]) -> str:
    if node is None:
        return ""
    if hasattr(ast, "unparse"):
        try:
            return ast.unparse(node)
        except Exception:
            pass
    if isinstance(node, ast.Constant):
        return repr(node.value)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_short_expr(node.value)}.{node.attr}"
    if isinstance(node, ast.JoinedStr):
        parts: List[str] = []
        for v in node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                parts.append(v.value)
            elif isinstance(v, ast.FormattedValue):
                parts.append("{" + _short_expr(v.value) + "}")
        return "f'" + "".join(parts) + "'"
    return ast.dump(node)


def _format_func_signature(fn: ast.FunctionDef) -> str:
    """将 `ast.FunctionDef` 格式化为紧凑函数签名字符串 `func(a, b='x')`。"""
    pos_args = list(getattr(fn.args, "posonlyargs", [])) + list(fn.args.args)
    defaults = list(fn.args.defaults)
    num_no_default = len(pos_args) - len(defaults)

    parts: List[str] = []
    for idx, arg in enumerate(pos_args):
        if idx == 0 and arg.arg in ("self", "cls"):
            continue
        if idx >= num_no_default:
            d_node = defaults[idx - num_no_default]
            parts.append(f"{arg.arg}={_short_expr(d_node)}")
        else:
            parts.append(arg.arg)

    if fn.args.vararg:
        parts.append(f"*{fn.args.vararg.arg}")
    for kw_arg, kw_def in zip(fn.args.kwonlyargs, fn.args.kw_defaults):
        if kw_def is not None:
            parts.append(f"{kw_arg.arg}={_short_expr(kw_def)}")
        else:
            parts.append(kw_arg.arg)
    if fn.args.kwarg:
        parts.append(f"**{fn.args.kwarg.arg}")

    return f"{fn.name}({', '.join(parts)})"


def _extract_add_col_keys(tree: ast.AST) -> List[str]:
    """与校验器共享同一个字典展开逻辑。探针只需要第一组已知审计列。"""
    return next((keys for _, keys in _extract_add_col_calls_keys(tree) if keys), [])


def _read_python_text(path: Path) -> str:
    """探针只读兼容历史 Windows 导出，是否可直接运行由校验器按 Python 编码声明判断。"""
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("gb18030")


def _inspect_python_module(
    py_path: Path,
    module_import: str,
    log_counter: Optional[collections.Counter] = None,
    required_modules: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """轻量解析本地 `.py` 文件的模块说明、流程入口函数、公开工具函数签名及日志调用统计。"""
    stem = py_path.stem
    is_temp = (
        stem.endswith("_migration_temp")
        or stem.endswith("_create_temp")
        or stem.endswith("_temp")
    )
    info: Dict[str, Any] = {
        "filename": py_path.name,
        "module_import": module_import,
        "stem": stem,
        "is_temp": is_temp,
        "docstring_title": "",
        "entry_functions": [],
        "has_standard_start": False,
        "has_flow_entry": False,
        "public_functions": [],
        "exported_constants": {},
        "pack_imports": [],
        "local_imports": [],
        "private_sign_helpers": [],
        "inline_sign_clues": [],
        "reference_risks": [],
        "add_col_keys": [],
        "uses_execjs": False,
        "syntax_ok": True,
    }
    try:
        source = _read_python_text(py_path)
        tree = _parse_ast_quiet(source, filename=str(py_path))
    except Exception as exc:
        info["syntax_ok"] = False
        info["parse_error"] = str(exc)
        return info

    if required_modules is not None:
        required_modules.update(_pack_imports(tree))
    if log_counter is not None:
        _count_logging_calls(tree, log_counter)

    info["docstring_title"] = _first_doc_line(ast.get_docstring(tree))
    if any(_is_main_guard(stmt) for stmt in tree.body):
        info["reference_risks"].append("未注释__main__")
    elif re.search(r"(?m)^\s*#\s*if\s+__name__\s*==", source):
        if not all(marker in source for marker in ("data_storage = lambda", "save_msg = lambda", "ket.Application", "_glv_robotId")):
            info["reference_risks"].append("旧调试桩")
    if any(isinstance(n, ast.Constant) and n.value == "_glv_日期对象" for n in ast.walk(tree)):
        info["reference_risks"].append("含_glv_日期对象")

    pack_imps: Set[str] = set()
    local_imps: Set[str] = set()
    priv_sign_helpers: List[str] = []
    top_pub_funcs: List[Dict[str, Any]] = []
    top_pub_classes: List[Dict[str, Any]] = []
    prev_top_str: str = ""
    for idx, node in enumerate(tree.body):
        if (
            idx > 0
            and isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            prev_top_str = node.value.value.strip()
            continue

        if isinstance(node, ast.FunctionDef):
            fn_doc = _first_doc_line(ast.get_docstring(node) or prev_top_str)
            prev_top_str = ""
            sig = _format_func_signature(node)
            is_entry = _is_flow_entry_name(node.name)
            if is_entry:
                info["entry_functions"].append(sig)
                info["has_flow_entry"] = True
                if node.name == "start":
                    info["has_standard_start"] = True
            is_sign_fn = (not is_entry) and (_is_sign_symbol(node.name) or _func_computes_signature(node))
            if node.name.startswith("_"):
                if is_sign_fn:
                    priv_sign_helpers.append(f"{node.name}()")
            else:
                top_pub_funcs.append(
                    {
                        "name": node.name,
                        "signature": sig,
                        "doc": fn_doc,
                        "kind": "function",
                        "is_sign_entry": is_sign_fn,
                    }
                )
            continue

        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            cls_doc = _first_doc_line(ast.get_docstring(node) or prev_top_str)
            prev_top_str = ""
            pub_methods = [m for m in node.body if isinstance(m, ast.FunctionDef) and not m.name.startswith("_")]
            methods = [f"{node.name}.{_format_func_signature(m)}" for m in pub_methods]
            sig_repr = ", ".join(methods[:5]) if methods else f"class {node.name}"
            sign_score = (2 if _is_sign_symbol(node.name) else 0) + sum(
                1 for m in pub_methods if _is_sign_symbol(m.name)
            )
            top_pub_classes.append(
                {
                    "name": node.name,
                    "signature": sig_repr,
                    "doc": cls_doc,
                    "kind": "class",
                    "sign_score": sign_score,
                }
            )
            continue

        prev_top_str = ""
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            cname = node.targets[0].id
            if cname.isupper() and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                info["exported_constants"][cname] = node.value.value
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root_m = alias.name.split(".")[0]
                if root_m == "execjs":
                    info["uses_execjs"] = True
                elif _RE_PACK_DIR.match(root_m):
                    pack_imps.add(alias.name)
                else:
                    local_imps.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            root_m = node.module.split(".")[0]
            if root_m == "execjs":
                info["uses_execjs"] = True
            elif _RE_PACK_DIR.match(root_m):
                for alias in node.names:
                    pack_imps.add(f"{node.module}.{alias.name}")
            else:
                for alias in node.names:
                    local_imps.add(f"{node.module}.{alias.name}")

    # 若函数体内延迟 import execjs（如 dy_sign._require_execjs），也一并识别
    if not info["uses_execjs"]:
        for sub in ast.walk(tree):
            if isinstance(sub, ast.Import) and any(a.name.split(".")[0] == "execjs" for a in sub.names):
                info["uses_execjs"] = True
                break
            if isinstance(sub, ast.ImportFrom) and sub.module and sub.module.split(".")[0] == "execjs":
                info["uses_execjs"] = True
                break

    # 若文件名本身含加签关键词但所有顶层函数名均未显式含加签词，则将全部顶层公开函数标记为加签入口
    if _is_sign_symbol(stem) and top_pub_funcs and not any(f["is_sign_entry"] for f in top_pub_funcs):
        for f in top_pub_funcs:
            f["is_sign_entry"] = True

    # 顶层公开函数（加签入口置顶）全部排在所有 class 之前，class 按签名相关度降序
    top_pub_funcs.sort(key=lambda item: (0 if item.get("is_sign_entry") else 1))
    top_pub_classes.sort(key=lambda item: -item.get("sign_score", 0))
    info["public_functions"] = top_pub_funcs + top_pub_classes
    info["pack_imports"] = sorted(pack_imps)
    info["local_imports"] = sorted(local_imps)
    info["private_sign_helpers"] = priv_sign_helpers
    if not is_temp:
        info["add_col_keys"] = _extract_add_col_keys(tree)
    return info


def _inspect_start_execute(
    start_exec_path: Path,
    module_constants: Optional[Dict[Tuple[str, str], str]] = None,
    log_counter: Optional[collections.Counter] = None,
    required_modules: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """用 AST 解析顶层 `start_execute.py` 的导入模块、已挂载流程 KEY、子流程调用签名与辅助调用。"""
    result: Dict[str, Any] = {
        "exists": start_exec_path.is_file(),
        "imported_modules": [],
        "local_flow_modules": [],
        "dispatched_flow_modules": [],
        "helper_imported_modules": [],
        "mounted_processes": [],
        "flow_calls": [],
        "helper_calls": [],
        "entry_convention": {},
    }
    if not start_exec_path.is_file():
        return result

    try:
        tree = _parse_ast_quiet(
            _read_python_text(start_exec_path), filename=str(start_exec_path)
        )
    except Exception as exc:
        result["parse_error"] = str(exc)
        return result

    if required_modules is not None:
        required_modules.update(_pack_imports(tree))
    if log_counter is not None:
        _count_logging_calls(tree, log_counter)

    mod_consts = module_constants or {}
    stdlib_or_runtime = {
        "sys",
        "os",
        "time",
        "json",
        "re",
        "random",
        "datetime",
        "math",
        "traceback",
        "pathlib",
        "typing",
        "collections",
        "urllib",
        "logging",
        "functools",
        "itertools",
        "decimal",
        "hashlib",
        "base64",
        "hmac",
        "copy",
        "shutil",
        "tempfile",
        "threading",
        "openpyxl",
        "pandas",
        "requests",
        "urllib3",
        "zbot",
        "global_data",
        "main",
        "start_execute",
    }
    stdlib_names = set(getattr(sys, "stdlib_module_names", set())) | stdlib_or_runtime

    imported_all: List[str] = []
    local_mods: List[str] = []
    mod_alias_to_root: Dict[str, str] = {}
    func_alias_to_pair: Dict[str, Tuple[str, str]] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if alias.name not in imported_all:
                    imported_all.append(alias.name)
                if root_mod not in stdlib_names and not _RE_PACK_DIR.match(root_mod):
                    if root_mod not in local_mods:
                        local_mods.append(root_mod)
                    mod_alias_to_root[alias.asname or root_mod] = root_mod
        elif isinstance(node, ast.ImportFrom) and node.module:
            root_mod = node.module.split(".")[0]
            if node.module not in imported_all:
                imported_all.append(node.module)
            if root_mod not in stdlib_names and not _RE_PACK_DIR.match(root_mod):
                if root_mod not in local_mods:
                    local_mods.append(root_mod)
                for alias in node.names:
                    func_alias_to_pair[alias.asname or alias.name] = (root_mod, alias.name)

    # 记录静态列表变量与静态元组表（按行号记录历史赋值，修复同名循环列表变量覆盖 Bug）
    static_list_history: Dict[str, List[Tuple[int, List[str]]]] = {}
    tuple_table_first_keys: Dict[str, List[Tuple[int, str]]] = {}
    tuple_table_func_refs: Dict[str, List[Tuple[str, str]]] = {}
    static_str_vars: Dict[str, List[Tuple[int, Optional[str]]]] = {}
    has_shop_unique_tag = False
    has_tristate_none_check = False

    def _extract_local_ref(expr: ast.AST) -> Optional[Tuple[str, str]]:
        if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
            if expr.value.id in mod_alias_to_root:
                return (mod_alias_to_root[expr.value.id], expr.attr)
        elif isinstance(expr, ast.Name) and expr.id in func_alias_to_pair:
            return func_alias_to_pair[expr.id]
        return None

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for op, cmp_val in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Is, ast.IsNot)) and isinstance(cmp_val, ast.Constant) and cmp_val.value is None:
                    has_tristate_none_check = True
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            vname = node.targets[0].id
            if vname == "shop_unique_tag":
                has_shop_unique_tag = True
            rhs = node.value
            value = rhs.value if isinstance(rhs, ast.Constant) and isinstance(rhs.value, str) else None
            static_str_vars.setdefault(vname, []).append((node.lineno, value))
            if isinstance(rhs, (ast.List, ast.Tuple)):
                vals = [
                    str(e.value)
                    for e in rhs.elts
                    if isinstance(e, ast.Constant) and isinstance(e.value, (str, int))
                ]
                if vals and len(vals) == len(rhs.elts):
                    static_list_history.setdefault(vname, []).append((node.lineno, vals))
                else:
                    t_keys: List[Tuple[int, str]] = []
                    t_funcs: List[Tuple[str, str]] = []
                    for elt in rhs.elts:
                        if isinstance(elt, (ast.Tuple, ast.List)) and elt.elts:
                            if isinstance(elt.elts[0], ast.Constant) and isinstance(elt.elts[0].value, str):
                                t_keys.append((getattr(elt, "lineno", node.lineno), elt.elts[0].value))
                            for sub_e in elt.elts:
                                ref = _extract_local_ref(sub_e)
                                if ref:
                                    t_funcs.append(ref)
                    if t_keys:
                        tuple_table_first_keys[vname] = t_keys
                    if t_funcs:
                        tuple_table_func_refs[vname] = t_funcs

    def _resolve_static_list_at(var_name: str, at_line: int) -> Optional[List[str]]:
        hist = static_list_history.get(var_name)
        if not hist:
            return None
        chosen: Optional[List[str]] = None
        for ln, vals in sorted(hist, key=lambda x: x[0]):
            if ln <= at_line:
                chosen = vals
        return chosen if chosen is not None else hist[0][1]

    # 识别 for 循环变量与静态列表（按循环所在行号区间存储，避免同名循环变量串联）
    loop_var_scopes: List[Tuple[int, int, str, List[str]]] = []
    iterated_tuple_tables: Set[str] = set()
    tuple_loop_func_vars: Dict[str, List[Tuple[str, str]]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.For):
            end_ln = getattr(node, "end_lineno", node.lineno + 200) or (node.lineno + 200)
            if isinstance(node.target, ast.Name):
                if isinstance(node.iter, ast.Name):
                    resolved_vals = _resolve_static_list_at(node.iter.id, node.lineno)
                    if resolved_vals:
                        loop_var_scopes.append((node.lineno, end_ln, node.target.id, resolved_vals))
                elif isinstance(node.iter, (ast.List, ast.Tuple)):
                    vals = [
                        str(e.value)
                        for e in node.iter.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, (str, int))
                    ]
                    if vals:
                        loop_var_scopes.append((node.lineno, end_ln, node.target.id, vals))
            elif isinstance(node.target, ast.Tuple) and isinstance(node.iter, ast.Name):
                if node.iter.id in tuple_table_first_keys:
                    iterated_tuple_tables.add(node.iter.id)
                if node.iter.id in tuple_table_func_refs:
                    for t_elt in node.target.elts:
                        if isinstance(t_elt, ast.Name):
                            tuple_loop_func_vars[t_elt.id] = tuple_table_func_refs[node.iter.id]

    def _loop_vars_at(line_no: int) -> Dict[str, List[str]]:
        active: Dict[str, List[str]] = {}
        # 内层覆盖外层（按起止区间跨度降序，使更窄内层循环优先）
        for s_ln, e_ln, vname, vals in sorted(loop_var_scopes, key=lambda x: -(x[1] - x[0])):
            if s_ln <= line_no <= e_ln:
                active[vname] = vals
        return active

    # 动态收集在幂等块（dete_exec_msg_sub / deter_exe_msg）之后被调的本地业务模块函数（突破 start/collect 硬编码）
    _HELPER_MOD_SUFFIXES = ("_utils", "_util", "_stat_record", "_http", "_sign", "_helper", "_helpers")
    idempotent_dispatched_pairs: Set[Tuple[str, str]] = set()

    def _is_idem_check_call(c: ast.Call) -> bool:
        s = _short_expr(c.func)
        return s.endswith("dete_exec_msg_sub") or s.endswith("deter_exe_msg")

    def _stmt_starts_idem(st: ast.stmt) -> bool:
        if isinstance(st, (ast.Assign, ast.Expr)) and isinstance(st.value, ast.Call):
            return _is_idem_check_call(st.value)
        if isinstance(st, ast.If):
            return any(isinstance(sub, ast.Call) and _is_idem_check_call(sub) for sub in ast.walk(st.test))
        return False

    def _scan_idem_stmts(stmts: List[ast.stmt]) -> None:
        in_idem = False
        for st in stmts:
            if _stmt_starts_idem(st):
                in_idem = True
                if isinstance(st, ast.If):
                    for sub in ast.walk(st):
                        if isinstance(sub, ast.Call):
                            pair = _extract_local_ref(sub.func)
                            if pair and not pair[0].endswith(_HELPER_MOD_SUFFIXES):
                                idempotent_dispatched_pairs.add(pair)
                continue
            if in_idem:
                if isinstance(st, (ast.For, ast.While, ast.FunctionDef)):
                    in_idem = False
                else:
                    for sub in ast.walk(st):
                        if isinstance(sub, ast.Call):
                            pair = _extract_local_ref(sub.func)
                            if pair and not pair[0].endswith(_HELPER_MOD_SUFFIXES):
                                idempotent_dispatched_pairs.add(pair)
                            elif isinstance(sub.func, ast.Name) and sub.func.id in tuple_loop_func_vars:
                                for tf in tuple_loop_func_vars[sub.func.id]:
                                    if not tf[0].endswith(_HELPER_MOD_SUFFIXES):
                                        idempotent_dispatched_pairs.add(tf)
                    continue
            if isinstance(st, (ast.FunctionDef, ast.For, ast.While)):
                _scan_idem_stmts(st.body)
            elif isinstance(st, ast.If):
                _scan_idem_stmts(st.body)
                if st.orelse:
                    _scan_idem_stmts(st.orelse)
            elif isinstance(st, ast.Try):
                _scan_idem_stmts(st.body)
                for h in st.handlers:
                    _scan_idem_stmts(h.body)

    _scan_idem_stmts(tree.body)

    mounted_keys: List[Dict[str, Any]] = []
    flow_calls: List[Dict[str, Any]] = []
    helper_calls: List[Dict[str, Any]] = []
    dispatched_set: Set[str] = set()
    dispatched_entry_funcs_by_mod: Dict[str, Set[str]] = {}
    has_deter_exe_msg = False

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        fn_str = _short_expr(node.func)
        if fn_str.endswith("deter_exe_msg"):
            has_deter_exe_msg = True
        elif fn_str.endswith("dete_exec_msg_sub"):
            curr_node: Optional[ast.AST] = None
            for kw in node.keywords:
                if kw.arg == "curr_process":
                    curr_node = kw.value
                    break
            if curr_node is None and len(node.args) >= 3:
                curr_node = node.args[2]

            if curr_node is not None:
                if isinstance(curr_node, ast.Constant) and isinstance(curr_node.value, str):
                    mounted_keys.append(
                        {"line": node.lineno, "key": curr_node.value, "expanded_keys": [curr_node.value]}
                    )
                elif isinstance(curr_node, ast.JoinedStr):
                    tpl_txt = _short_expr(curr_node)
                    expanded = _expand_fstring_keys(curr_node, _loop_vars_at(node.lineno))
                    mounted_keys.append(
                        {"line": node.lineno, "key": tpl_txt, "expanded_keys": expanded}
                    )
                elif (
                    isinstance(curr_node, ast.Attribute)
                    and isinstance(curr_node.value, ast.Name)
                    and curr_node.value.id in mod_alias_to_root
                ):
                    rmod = mod_alias_to_root[curr_node.value.id]
                    raw_k = f"{rmod}.{curr_node.attr}"
                    resolved_val = mod_consts.get((rmod, curr_node.attr))
                    mounted_keys.append(
                        {
                            "line": node.lineno,
                            "key": raw_k,
                            "expanded_keys": [resolved_val] if resolved_val else [raw_k],
                        }
                    )
                elif isinstance(curr_node, ast.Name) and curr_node.id in static_str_vars:
                    history = (h for h in static_str_vars[curr_node.id] if h[0] < node.lineno)
                    val_s = max(history, key=lambda h: h[0], default=(0, None))[1] or curr_node.id
                    mounted_keys.append({"line": node.lineno, "key": curr_node.id, "expanded_keys": [val_s]})
                else:
                    raw_k = _short_expr(curr_node)
                    mounted_keys.append({"line": node.lineno, "key": raw_k, "expanded_keys": [raw_k]})

        # 提取本地模块调用，结合动态幂等块分析区分业务流程入口与辅助工具调用
        call_pairs: List[Tuple[str, str]] = []
        direct_pair = _extract_local_ref(node.func)
        if direct_pair is not None:
            call_pairs.append(direct_pair)
        elif isinstance(node.func, ast.Name) and node.func.id in tuple_loop_func_vars:
            call_pairs.extend(tuple_loop_func_vars[node.func.id])

        for mod_name, fn_attr in call_pairs:
            pos_strs = [_short_expr(a) for a in node.args]
            kw_names = [kw.arg for kw in node.keywords if kw.arg]
            kw_strs = [f"{kw.arg}={_short_expr(kw.value)}" for kw in node.keywords if kw.arg]
            arg_name_ids = {
                n.id
                for a in (list(node.args) + [kw.value for kw in node.keywords if kw.value is not None])
                for n in ast.walk(a)
                if isinstance(n, ast.Name)
            }
            active_enum_vars = set(_loop_vars_at(node.lineno).keys())
            call_item = {
                "line": node.lineno,
                "module": mod_name,
                "function": fn_attr,
                "positional_count": len(node.args),
                "keyword_names": kw_names,
                "arg_count": len(node.args) + len(node.keywords),
                "call_signature": f"{mod_name}.{fn_attr}({', '.join(pos_strs + kw_strs)})",
                "passes_account": "account" in arg_name_ids or "account" in kw_names,
                "uses_enum_loop_var": bool(arg_name_ids & active_enum_vars),
            }
            if _is_flow_entry_name(fn_attr) or (mod_name, fn_attr) in idempotent_dispatched_pairs:
                dispatched_set.add(mod_name)
                dispatched_entry_funcs_by_mod.setdefault(mod_name, set()).add(fn_attr)
                flow_calls.append(call_item)
            else:
                helper_calls.append(call_item)

    # 若采用表格驱动 + deter_exe_msg（如京准通 `reports = [('账户报表-实时', ...)]`），补充挂载的流程 KEY
    if not mounted_keys and has_deter_exe_msg and iterated_tuple_tables:
        for tbl_name in sorted(iterated_tuple_tables):
            for ln, rkey in tuple_table_first_keys.get(tbl_name, []):
                mounted_keys.append({"line": ln, "key": rkey, "expanded_keys": [rkey]})

    mounted_keys.sort(key=lambda x: x["line"])
    flow_calls.sort(key=lambda x: x["line"])
    helper_calls.sort(key=lambda x: x["line"])

    dispatched_list = [m for m in local_mods if m in dispatched_set]
    helper_mod_list = [m for m in local_mods if m not in dispatched_set]

    # 提取 start_execute.py 自身可用于传递给子流程的调度上下文变量（排除内层枚举 for 循环目标）
    se_entry_fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "start"), None) or next(
        (n for n in tree.body if isinstance(n, ast.FunctionDef)), None
    )
    se_avail_vars: List[str] = []
    if se_entry_fn is not None:
        for_targets = {
            t.id
            for fn_sub in ast.walk(se_entry_fn)
            if isinstance(fn_sub, ast.For)
            for t in ast.walk(fn_sub.target)
            if isinstance(t, ast.Name)
        }
        raw_ctx: Set[str] = {
            a.arg
            for a in (
                list(getattr(se_entry_fn.args, "posonlyargs", []))
                + list(se_entry_fn.args.args)
                + list(se_entry_fn.args.kwonlyargs)
            )
        }
        for fn_sub in ast.walk(se_entry_fn):
            if isinstance(fn_sub, ast.Assign):
                for tgt in fn_sub.targets:
                    if isinstance(tgt, ast.Name) and tgt.id not in for_targets:
                        raw_ctx.add(tgt.id)
        preferred_order = [
            "start_date",
            "end_date",
            "date_start",
            "date_end",
            "account",
            "shop_name",
            "shop_id",
            "shop_num",
            "zd_opt_key",
            "cfg_data",
            "p_config",
            "config",
            "data_range",
        ]
        se_avail_vars = [v for v in preferred_order if v in raw_ctx]

    # 归纳当前工程的子流程入口签名契约（动态兼容 5/6/7/9/11 参；混合签名工程优先推荐含 account 的合规调用防 RP004-F 缺失）
    entry_convention: Dict[str, Any] = {}
    if flow_calls:
        fn_counts = collections.Counter(fc["function"] for fc in flow_calls)
        arg_counts = collections.Counter(fc["arg_count"] for fc in flow_calls)
        dominant_fn = fn_counts.most_common(1)[0][0]
        uses_kwargs = any(bool(fc["keyword_names"]) for fc in flow_calls)

        candidate_calls = [fc for fc in flow_calls if fc["function"] == dominant_fn] or list(flow_calls)
        if "account" in se_avail_vars and len(arg_counts) > 1:
            acct_non_enum = [
                fc for fc in candidate_calls if fc.get("passes_account") and not fc.get("uses_enum_loop_var")
            ]
            acct_any = [fc for fc in candidate_calls if fc.get("passes_account")]
            if acct_non_enum:
                candidate_calls = acct_non_enum
            elif acct_any:
                candidate_calls = acct_any

        cand_arg_counts = collections.Counter(fc["arg_count"] for fc in candidate_calls)
        dominant_argc = cand_arg_counts.most_common(1)[0][0]
        sample_call = next(
            (fc["call_signature"] for fc in candidate_calls if fc["arg_count"] == dominant_argc),
            candidate_calls[0]["call_signature"],
        )
        # 清理内部辅助布尔标记，保持对外 JSON 结构整洁
        for fc in flow_calls:
            fc.pop("passes_account", None)
            fc.pop("uses_enum_loop_var", None)

        entry_convention = {
            "dominant_entry_function": dominant_fn,
            "dominant_arg_count": dominant_argc,
            "arg_count_distribution": dict(arg_counts),
            "call_style": "keyword" if uses_kwargs else "positional",
            "sample_dispatch_call": sample_call,
            "available_context_vars": se_avail_vars,
            "return_protocol": "tristate_none" if has_tristate_none_check else "boolean",
            "has_shop_unique_tag": has_shop_unique_tag,
        }

    result["imported_modules"] = imported_all
    result["local_flow_modules"] = dispatched_list
    result["dispatched_flow_modules"] = dispatched_list
    result["dispatched_entry_funcs_by_mod"] = {k: sorted(v) for k, v in dispatched_entry_funcs_by_mod.items()}
    result["helper_imported_modules"] = helper_mod_list
    result["mounted_processes"] = mounted_keys
    result["flow_calls"] = flow_calls
    result["helper_calls"] = helper_calls
    result["entry_convention"] = entry_convention
    return result


def _expand_fstring_keys(node: ast.JoinedStr, loop_var_values: Dict[str, List[str]]) -> List[str]:
    """对含单个已知枚举循环变量的 f-string 展开具体流程 KEY 清单。"""
    segments: List[List[str]] = []
    for part in node.values:
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            segments.append([part.value])
        elif isinstance(part, ast.FormattedValue) and isinstance(part.value, ast.Name):
            vname = part.value.id
            if vname in loop_var_values:
                segments.append(loop_var_values[vname])
            else:
                segments.append([f"{{{vname}}}"])
        else:
            segments.append(["{" + _short_expr(part) + "}"])

    acc = [""]
    for choices in segments:
        acc = [prefix + ch for prefix in acc for ch in choices]
    return acc


def _collect_config_items(nodes: Any, out: List[Dict[str, str]]) -> None:
    """递归遍历 `a*/_config.json` 的多级 `data` 树，收集指令条目。"""
    if isinstance(nodes, list):
        for item in nodes:
            _collect_config_items(item, out)
    elif isinstance(nodes, dict):
        if nodes.get("pack_value") or nodes.get("code"):
            out.append(
                {
                    "name": str(nodes.get("name") or ""),
                    "import_type": str(nodes.get("type") or ""),
                    "pack_type": str(nodes.get("pack_type") or ""),
                    "module": str(nodes.get("pack_value") or ""),
                    "alias_or_symbol": str(nodes.get("pack_alias") or ""),
                    "code_example": str(nodes.get("code") or "").replace("&E", "; ").replace("&T", "    "),
                }
            )
        if "data" in nodes:
            _collect_config_items(nodes["data"], out)


def _scan_pack_ast_signatures(pack_dir: Path) -> Tuple[Dict[str, List[str]], List[str]]:
    """仅扫描顶层 `a<数字>` 包内的直接模块与 `tool(s)/` 子目录，显式跳过所有嵌套 `a*/a*`。"""
    module_sigs: Dict[str, List[str]] = {}
    skipped_nested_packs: List[str] = []

    def _parse_py_funcs(py_file: Path, rel_mod: str) -> None:
        if py_file.stem.startswith("_") or py_file.stem.lower().startswith("test"):
            return
        if py_file.stem in _SKIP_PACK_MODULE_STEMS or "测试" in py_file.stem:
            return
        try:
            tree = _parse_ast_quiet(_read_python_text(py_file), filename=str(py_file))
        except Exception:
            return
        sigs: List[str] = []
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                sigs.append(_format_func_signature(node))
            elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                methods = [
                    f"{node.name}.{_format_func_signature(m)}"
                    for m in node.body
                    if isinstance(m, ast.FunctionDef) and not m.name.startswith("_")
                ]
                if methods:
                    sigs.extend(methods)
                else:
                    sigs.append(f"class {node.name}")
        if sigs:
            module_sigs[rel_mod] = sigs

    with os.scandir(pack_dir) as it:
        entries = sorted(it, key=lambda e: e.name)

    for entry in entries:
        if entry.is_dir(follow_symlinks=False):
            # 核心性能与规范红线：显式跳过嵌套的 a<数字>/a<数字> 冗余副本！
            if _RE_PACK_DIR.match(entry.name):
                skipped_nested_packs.append(f"{pack_dir.name}/{entry.name}")
                continue
            if entry.name in ("__pycache__", "logs", ".git"):
                continue
            # 仅处理一层标准辅助包目录（如 tool / tools）
            sub_dir = Path(entry.path)
            with os.scandir(sub_dir) as sub_it:
                for sub_entry in sorted(sub_it, key=lambda e: e.name):
                    if sub_entry.is_dir(follow_symlinks=False) and _RE_PACK_DIR.match(sub_entry.name):
                        skipped_nested_packs.append(f"{pack_dir.name}/{entry.name}/{sub_entry.name}")
                        continue
                    if sub_entry.is_file() and sub_entry.name.endswith(".py"):
                        sub_py = Path(sub_entry.path)
                        _parse_py_funcs(sub_py, f"{entry.name}.{sub_py.stem}")
        elif entry.is_file() and entry.name.endswith(".py"):
            py_f = Path(entry.path)
            _parse_py_funcs(py_f, py_f.stem)

    return module_sigs, skipped_nested_packs


def probe_xinge_environment(raw_xinge_arg: str, project_root: Optional[str] = None) -> Dict[str, Any]:
    """执行顶层轻量级信鸽工程环境探查。"""
    t0 = time.perf_counter()
    raw_path = Path(raw_xinge_arg).expanduser()

    # 若传入 `.py` 文件路径（即使该文件尚未创建），自动取父目录探查
    if raw_path.suffix.lower() == ".py" or (raw_path.exists() and raw_path.is_file()):
        target_py: Optional[Path] = raw_path.resolve()
        app_dir = target_py.parent
    else:
        target_py = None
        app_dir = raw_path.resolve()

    if not app_dir.exists() or not app_dir.is_dir():
        raise FileNotFoundError(f"目标信鸽应用目录不存在或不是文件夹：{app_dir}")

    framework_files_present: List[str] = []
    pip_requirements: List[str] = []
    top_py_files: List[Path] = []
    local_pkg_dirs: List[Path] = []
    top_pack_dirs: List[Path] = []

    with os.scandir(app_dir) as it:
        for entry in sorted(it, key=lambda e: e.name):
            if entry.is_dir(follow_symlinks=False):
                if _RE_PACK_DIR.match(entry.name):
                    top_pack_dirs.append(Path(entry.path))
                elif entry.name not in _SKIP_LOCAL_SUBDIRS and not entry.name.startswith("."):
                    local_pkg_dirs.append(Path(entry.path))
            elif entry.is_file():
                if entry.name in ("main.py", "global_data.py", "start_execute.py", "_tools.json", "_lib.py"):
                    framework_files_present.append(entry.name)
                if entry.name == "_lib.py":
                    try:
                        for raw_ln in Path(entry.path).read_text(encoding="utf-8-sig").splitlines():
                            ln = raw_ln.strip()
                            if ln and not ln.startswith("#"):
                                pip_requirements.append(ln)
                    except Exception:
                        pass
                if entry.name.endswith(".py") and entry.name not in _FRAMEWORK_PY_FILES:
                    top_py_files.append(Path(entry.path))

    log_counter: collections.Counter = collections.Counter()
    module_constants: Dict[Tuple[str, str], str] = {}
    inspected_top_modules: List[Dict[str, Any]] = []

    required_modules: Set[str] = set()
    for name in ("main.py", "global_data.py", "__init__.py"):
        if (app_dir / name).is_file():
            required_modules.update(_read_pack_imports(app_dir / name))
    for py_path in top_py_files:
        m_info = _inspect_python_module(py_path, py_path.stem, log_counter, required_modules)
        # 常量值仅供解析调度 KEY，不在报告中展开任意配置或凭据。
        for ck, cv in m_info.pop("exported_constants", {}).items():
            module_constants[(py_path.stem, ck)] = cv
        inspected_top_modules.append(m_info)

    # 扫描本地 1 层可复用 Python 工具包目录（如 `taobao_utils/*.py`），跳过嵌套 `a*`
    inspected_pkg_modules: List[Dict[str, Any]] = []
    for pkg_dir in local_pkg_dirs:
        try:
            with os.scandir(pkg_dir) as sub_it:
                sub_entries = sorted(sub_it, key=lambda e: e.name)
        except Exception:
            continue
        for sub_e in sub_entries:
            if not sub_e.is_file() or not sub_e.name.endswith(".py") or sub_e.name == "_lib.py":
                continue
            sub_py = Path(sub_e.path)
            mod_imp = pkg_dir.name if sub_py.name == "__init__.py" else f"{pkg_dir.name}.{sub_py.stem}"
            sub_info = _inspect_python_module(sub_py, mod_imp, log_counter, required_modules)
            sub_info["filename"] = f"{pkg_dir.name}/{sub_py.name}"
            inspected_pkg_modules.append(sub_info)

    start_exec_info = _inspect_start_execute(
        app_dir / "start_execute.py",
        module_constants=module_constants,
        log_counter=log_counter,
        required_modules=required_modules,
    )
    dispatched_mod_set = set(start_exec_info.get("dispatched_flow_modules", []))
    dispatched_entry_map = start_exec_info.get("dispatched_entry_funcs_by_mod", {})

    business_flows: List[Dict[str, Any]] = []
    reusable_tool_modules: List[Dict[str, Any]] = []
    scratch_test_scripts: List[str] = []
    temp_files: List[str] = []
    prefix_counter: collections.Counter = collections.Counter()
    add_col_counter: collections.Counter = collections.Counter()

    for m_info in inspected_top_modules:
        stem = m_info["stem"]
        is_mounted = stem in dispatched_mod_set
        m_info["is_mounted"] = is_mounted
        if is_mounted and stem in dispatched_entry_map:
            pub_sig_map = {f["name"]: f["signature"] for f in m_info.get("public_functions", [])}
            for dfn in dispatched_entry_map[stem]:
                dsig = pub_sig_map.get(dfn, f"{dfn}(...)")
                if dsig not in m_info["entry_functions"]:
                    m_info["entry_functions"].append(dsig)
                m_info["has_flow_entry"] = True
        if m_info["is_temp"]:
            temp_files.append(m_info["filename"])

        clean_stem = re.sub(r"_(?:migration|create)?_?temp$", "", stem)
        is_scratch_test = (
            (clean_stem.lower().startswith("test") or clean_stem.lower().endswith("_test"))
            and not m_info["has_flow_entry"]
            and not is_mounted
        )
        m_info["is_scratch_test"] = is_scratch_test

        if is_scratch_test:
            scratch_test_scripts.append(m_info["filename"])
            continue

        if is_mounted or m_info["is_temp"] or m_info["has_flow_entry"]:
            m = _RE_PREFIX.match(clean_stem)
            if m:
                prefix_counter[m.group(1)] += 1
            if not m_info["is_temp"] and m_info.get("add_col_keys"):
                add_col_counter[tuple(m_info["add_col_keys"])] += 1
            business_flows.append(m_info)
        else:
            reusable_tool_modules.append(
                {
                    "filename": m_info["filename"],
                    "module_import": m_info["module_import"],
                    "docstring_title": m_info["docstring_title"],
                    "public_functions": m_info["public_functions"],
                    "syntax_ok": m_info["syntax_ok"],
                }
            )

    for sub_info in inspected_pkg_modules:
        if sub_info["public_functions"] or sub_info["docstring_title"]:
            reusable_tool_modules.append(
                {
                    "filename": sub_info["filename"],
                    "module_import": sub_info["module_import"],
                    "docstring_title": sub_info["docstring_title"],
                    "public_functions": sub_info["public_functions"],
                    "syntax_ok": sub_info["syntax_ok"],
                }
            )

    # 标注兄弟业务流程内联的加签/鉴权参考线索（便于“最多只读 1 个兄弟流程”精准命中含加签实现的兄弟流）
    local_sign_mod_funcs: Dict[str, Set[str]] = {}
    has_local_sign_entry = False
    for tm in reusable_tool_modules:
        s_fns = {
            it["name"]
            for it in (tm.get("public_functions") or [])
            if it.get("is_sign_entry") or it.get("sign_score", 0) > 0
        }
        if s_fns:
            has_local_sign_entry = True
            local_sign_mod_funcs[tm["module_import"]] = s_fns

    for bf in business_flows:
        clues: List[str] = []
        if bf.get("uses_execjs"):
            clues.append("execjs")
        for limp in bf.get("local_imports") or []:
            parts = limp.split(".")
            mod_key = parts[0]
            sym_key = parts[-1] if len(parts) > 1 else ""
            if mod_key in local_sign_mod_funcs:
                if sym_key and sym_key in local_sign_mod_funcs[mod_key]:
                    clues.append(f"{mod_key}.{sym_key}")
                elif not sym_key:
                    clues.append(mod_key)
        for p_helper in bf.get("private_sign_helpers") or []:
            if p_helper not in clues:
                clues.append(p_helper)
        for p_imp in bf.get("pack_imports") or []:
            low_p = p_imp.lower()
            if any(k in low_p for k in ("sign", "auth", "h5st", "bogus", "encrypt")):
                clues.append(p_imp)
        # 清理内部辅助列表，只保留紧凑的 inline_sign_clues
        bf.pop("local_imports", None)
        bf.pop("private_sign_helpers", None)
        bf["inline_sign_clues"] = clues[:3]

    # 读取 _tools.json
    tools_fault = None
    tools_meta: Dict[str, Dict[str, Any]] = {}
    tools_json_path = app_dir / "_tools.json"
    if tools_json_path.is_file():
        try:
            entries = _load_tool_entries(tools_json_path.read_bytes())
            tools_meta = {"a" + k: item for k, item in entries.items()}
        except (ValueError, OSError) as exc:
            tools_fault = str(exc)

    # 解析顶层 a<数字> 指令集（显式跳过嵌套 a*/a*）
    packs_report: List[Dict[str, Any]] = []
    all_skipped_nested: List[str] = []
    seen_pack_names: Set[str] = set()

    for pdir in top_pack_dirs:
        pname = pdir.name
        seen_pack_names.add(pname)
        tmeta = tools_meta.get(pname, {})
        cfg_path = pdir / "_config.json"
        cfg_items: List[Dict[str, str]] = []
        if cfg_path.is_file():
            try:
                _collect_config_items(_read_json(cfg_path), cfg_items)
            except Exception:
                pass

        ast_sigs, skipped_nested = _scan_pack_ast_signatures(pdir)
        all_skipped_nested.extend(skipped_nested)

        packs_report.append(
            {
                "pack_id": pname,
                "name": (
                    tmeta.get("name")
                    or _KNOWN_PUBLIC_PACK_NAMES.get(pname)
                    or (cfg_items[0]["name"] if cfg_items else pname)
                ),
                "current_version": tmeta.get("currentVersion"),
                "latest_version": tmeta.get("latestVersion"),
                "local_dir_present": _installed_pack(pdir),
                "registered": pname in tools_meta,
                "config_json_present": cfg_path.is_file(),
                "config_entries": cfg_items,
                "module_signatures": ast_sigs,
            }
        )

    # 若为轻量隔离目录（仅有 _tools.json，未拷贝庞大的 a* 目录），仍输出 _tools.json 已声明包信息
    for pname, tmeta in tools_meta.items():
        if pname not in seen_pack_names:
            packs_report.append(
                {
                    "pack_id": pname,
                    "name": tmeta.get("name") or _KNOWN_PUBLIC_PACK_NAMES.get(pname, pname),
                    "current_version": tmeta.get("currentVersion"),
                    "latest_version": tmeta.get("latestVersion"),
                    "local_dir_present": False,
                    "registered": True,
                    "config_json_present": False,
                    "config_entries": [],
                    "module_signatures": {},
                }
            )

    # 归纳工程主流日志调用规范（全新空白工程默认推荐 GLV_LOG.p()，与 global_data.py 的 zbot.log.init_log(pm) 底层 100% 互通）
    if log_counter:
        dom_log = log_counter.most_common(1)[0][0]
        if dom_log == "GLV_LOG.p()":
            rec_logger = "GLV_LOG.p().info(...) / .warning(...) / .error(...)（`from zbot.by import GLV_LOG`）"
        elif dom_log == "zbot.log":
            rec_logger = "zbot.log.info(...) / .warning(...) / .error(...)（`import zbot.log`）"
        elif dom_log == "zbot.logging":
            rec_logger = "log = zbot.logging.init_logging(); log.info(...)（老架构日志，建议新建流程优先用 `GLV_LOG.p()`）"
        else:
            rec_logger = "logging.getLogger(__name__).info(...)"
    else:
        dom_log = "GLV_LOG.p()"
        rec_logger = "GLV_LOG.p().info(...) / .warning(...) / .error(...)（`from zbot.by import GLV_LOG`）"

    logging_convention = {
        "counts": dict(log_counter),
        "dominant_style": dom_log,
        "recommended_usage": rec_logger,
    }

    inferred_prefixes = [k for k, _ in prefix_counter.most_common()]
    recommended_prefix = inferred_prefixes[0] if inferred_prefixes else "flow_"
    dominant_add_col_keys = list(add_col_counter.most_common(1)[0][0]) if add_col_counter else []
    is_blank_new_app = len(business_flows) == 0
    missing_modules = sorted({
        miss
        for spec in required_modules
        for miss in (_missing_pack_module(app_dir / _pack_root_name(spec), spec),)
        if miss
    })
    incomplete_packs = {_pack_root_name(name) for name in missing_modules}
    installed_local_pack_ids = {
        p["pack_id"] for p in packs_report if p["local_dir_present"] and p["registered"]
        and re.fullmatch(r"[0-9]+", str(p.get("current_version", ""))) and p["pack_id"] not in incomplete_packs
    }
    has_base_flow_pack = "a8509353705923231744" in installed_local_pack_ids
    missing_core_packs = [
        pid
        for pid in ("a8509353705923231744", "a8499646584401379328")
        if pid not in installed_local_pack_ids
    ]
    is_registered_xinge_app = bool(
        re.fullmatch(r"[0-9]+", app_dir.name)
        and re.fullmatch(r"[0-9]{19}", app_dir.parent.name)
    )
    local_js_assets = _scan_local_js_assets(app_dir)
    local_debug_preflight = _check_local_debug_preflight(
        app_dir,
        inspected_top_modules + inspected_pkg_modules,
        local_js_assets=local_js_assets,
    )
    cross_app_sign_assets: List[Dict[str, Any]] = []
    if not has_local_sign_entry and not local_js_assets:
        mounted_text = " ".join(
            k for mp in (start_exec_info.get("mounted_processes") or []) for k in mp.get("expanded_keys", [])
        )
        file_names_text = " ".join(p.name for p in top_py_files)
        target_name_text = target_py.name if target_py else ""
        primary_hint_corpus = f"{target_name_text} {' '.join(inferred_prefixes)} {file_names_text} {mounted_text}".strip()
        if not _match_platform_group_indices(primary_hint_corpus):
            pack_names_text = " ".join(str(p.get("name") or "") for p in packs_report)
            platform_hint_corpus = f"{app_dir.name} {primary_hint_corpus} {pack_names_text}"
        else:
            platform_hint_corpus = primary_hint_corpus
        cross_app_sign_assets = _discover_cross_app_sign_assets(
            app_dir=app_dir,
            platform_corpus=platform_hint_corpus,
            project_root_arg=project_root,
        )
    mcp_preflight = _check_chrome_devtools_mcp_preflight()
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

    return {
        "app_dir": str(app_dir),
        "target_py_file": str(target_py) if target_py else None,
        "target_py_exists": target_py.exists() if target_py else None,
        "elapsed_ms": elapsed_ms,
        "is_blank_new_app": is_blank_new_app,
        "has_base_flow_pack": has_base_flow_pack,
        "tools_error": tools_fault,
        "is_registered_xinge_app": is_registered_xinge_app,
        "missing_core_packs": missing_core_packs,
        "missing_pack_modules": missing_modules,
        "framework_files_present": framework_files_present,
        "pip_requirements": pip_requirements,
        "scaffold_initialized": all(
            f in framework_files_present for f in ("main.py", "global_data.py", "start_execute.py")
        ),
        "logging_convention": logging_convention,
        "conventions": {
            "dominant_add_col_keys": dominant_add_col_keys,
        },
        "local_js_assets": local_js_assets,
        "cross_app_sign_assets": cross_app_sign_assets,
        "local_debug_preflight": local_debug_preflight,
        "mcp_preflight": mcp_preflight,
        "naming_convention": {
            "prefix_counts": dict(prefix_counter),
            "inferred_prefixes": inferred_prefixes,
            "recommended_formal_filename": f"{recommended_prefix}<english_semantic>.py",
            "recommended_migration_temp": f"{recommended_prefix}<english_semantic>_migration_temp.py",
            "recommended_create_temp": f"{recommended_prefix}<english_semantic>_create_temp.py",
        },
        "existing_temp_files": temp_files,
        "scratch_test_scripts": scratch_test_scripts,
        "business_flows": business_flows,
        "reusable_tool_modules": reusable_tool_modules,
        "start_execute": start_exec_info,
        "skipped_nested_pack_dirs": all_skipped_nested,
        "public_packs": packs_report,
    }


def _render_markdown(data: Dict[str, Any], brief: bool = False) -> str:
    lines: List[str] = []
    lines.append(f"# 信鸽目标环境探查报告 (`{Path(data['app_dir']).name}`)")
    lines.append("")
    lines.append("## 1. 目录、骨架与工程日志规范")
    lines.append(f"- **应用根目录**：`{data['app_dir']}`（探查耗时：`{data['elapsed_ms']} ms`）")
    if data["target_py_file"]:
        status_str = "已存在（未获覆盖授权请先确认）" if data["target_py_exists"] else "尚未创建（将按该指定路径新建）"
        lines.append(f"- **指定目标 `.py` 文件**：`{data['target_py_file']}`（{status_str}）")
    lines.append(
        f"- **框架入口文件**：`{', '.join(data['framework_files_present']) or '无'}`"
        f"（骨架完整度：`{'已初始化' if data['scaffold_initialized'] else '未完整初始化'}`）"
    )
    if data.get("is_registered_xinge_app") is False:
        lines.append(
            "- **[非信鸽注册目录提醒]** 当前路径非信鸽客户端注册的 19 位数字 ID 应用目录（`<19位ID>/<版本号>`）；"
            "信鸽客户端不会识别或同步手动新建的本地文件夹，全新应用须先在信鸽客户端「新建项目」拿到 19 位目录后再开发。"
        )
    missing_packs = data.get("missing_core_packs") or []
    if data.get("tools_error"):
        lines.append(f"- **[清单异常]** 请先恢复有效的 `_tools.json`，未自动覆盖。{data['tools_error']}")
    elif missing_packs and not data.get("bootstrap_actions", {}).get("unresolved_packs"):
        pack_labels = ", ".join(
            f"`{pid}`（{_KNOWN_PUBLIC_PACK_NAMES.get(pid, pid)}）" for pid in missing_packs
        )
        lines.append(
            f"- **[缺失核心基础包提醒]** 物理包或版本登记不完整：{pack_labels}。"
            "开发时用 `--ensure-packs` 核实并成对补齐，受限搜索保留 `--root`。"
        )
    if data.get("missing_pack_modules"):
        lines.append("- **[缺失导入模块]** " + ", ".join(data["missing_pack_modules"]))
    bs = data.get("bootstrap_actions") or {}
    if bs:
        if bs.get("created_scaffold_files"):
            lines.append(f"- **[已自动补齐骨架文件]**：{', '.join(f'`{x}`' for x in bs['created_scaffold_files'])}")
        if bs.get("installed_packs"):
            inst_str = ", ".join(
                f"`a{it['id']}`（{it.get('name', '')} v{it.get('version', '?')}，源自 `{it.get('source', '')}`）"
                for it in bs["installed_packs"]
            )
            lines.append(f"- **[已自动成对装配公共指令集与 `_tools.json`]**：{inst_str}")
        if bs.get("unresolved_packs"):
            unres_str = ", ".join(f"`a{pid}`" for pid in bs["unresolved_packs"])
            lines.append(
                f"- **[未解决的依赖]** {unres_str}。请核对下列原因并在信鸽客户端补齐后复检，暂不可投产。"
            )
            for pid, reason in bs.get("unresolved_reasons", {}).items():
                lines.append(f"  - a{pid} {reason}")
        if bs.get("tools_backup"):
            lines.append(f"- 原始清单备份 `{bs['tools_backup']}`")
    if data.get("pip_requirements"):
        lines.append(f"- **额外 Python 依赖声明 (`_lib.py`)**：{', '.join(f'`{r}`' for r in data['pip_requirements'])}")
    lc = data["logging_convention"]
    lc_stat = ", ".join(f"`{k}`: {v} 处" for k, v in lc["counts"].items()) if lc["counts"] else "暂无既有统计"
    lines.append(f"- **工程主流日志风格**：{lc['recommended_usage']}（存量分布：{lc_stat}）")
    if data["skipped_nested_pack_dirs"]:
        lines.append(
            f"- **已显式跳过的嵌套冗余包副本 (`a*/a*`)**：共 **{len(data['skipped_nested_pack_dirs'])}** 个"
            f"（{', '.join(f'`{d}`' for d in data['skipped_nested_pack_dirs'])}）"
        )
    for pf in data.get("local_debug_preflight") or []:
        lines.append(f"- **[本机单测环境预警]** {pf['summary']}")

    mp = data.get("mcp_preflight") or {}
    if mp:
        lines.append("")
        lines.append("### `chrome-devtools` MCP 状态预检")
        dt = mp.get("devtools_active_port") or {}
        dt_str = (
            f"已检测到 `DevToolsActivePort`（端口 `{dt['port']}`）"
            if dt.get("exists") and dt.get("port")
            else ("已检测到 `DevToolsActivePort`" if dt.get("exists") else "未检测到本机 Chrome `DevToolsActivePort`（需在 `chrome://inspect/#remote-debugging` 勾选允许远程调试）")
        )
        host = mp.get("detected_host", "unknown")
        status = mp.get("status")
        if status == "MCP_MISSING":
            lines.append(
                f"- **[MCP_MISSING]** 当前客户端 (`{host}`) 未配置 `chrome-devtools` MCP"
                f"（已核查：`{', '.join(mp.get('checked_paths') or [])}`）"
            )
            if mp.get("install_command"):
                lines.append(f"- **一键增量安装命令**：`{mp['install_command']}`")
            lines.append("- 仅需在线抓包时再处理，未获授权不改配置。")
        elif status == "MCP_MISSING_AUTOCONNECT":
            lines.append(
                f"- **[MCP_MISSING_AUTOCONNECT]** `{host}` 配置 `{mp.get('source')}` 缺少接管参数。"
                "抓包前先核实 `--autoConnect`，暂不调 `list_pages`，防止另起空白浏览器。"
            )
        elif status == "MCP_CONFIGURED":
            lines.append(
                f"- **[MCP_CONFIGURED]** 已找到 `{host}` 的连接配置 `{mp.get('source')}`，"
                f"尚未验证会话。{dt_str}"
            )
            if mp.get("npx_missing_yes"):
                lines.append("- npx 缺少 `-y`，交互式安装确认可能阻塞启动。")
        else:
            summary_items = mp.get("all_hosts_summary") or []
            if summary_items:
                parts = []
                for it in summary_items:
                    if not it["configured"]:
                        st_lbl = "未配置"
                    elif it.get("missing_auto_connect"):
                        st_lbl = "缺接管参数"
                    else:
                        st_lbl = "已配置"
                    parts.append(f"`{it['host']}`: {st_lbl}")
                lines.append(f"- **未唯一识别当前宿主 (`unknown`)，本机各客户端 `chrome-devtools` 配置汇总**：{', '.join(parts)} | Chrome 调试状态：{dt_str}")
            else:
                lines.append(f"- **未唯一识别当前宿主 (`unknown`)** | Chrome 调试状态：{dt_str}")
    lines.append("")

    nc = data["naming_convention"]
    se = data["start_execute"]
    lines.append("## 2. 顶层业务子流程与入口参数契约")
    if nc["prefix_counts"]:
        stat_str = ", ".join(f"`{k}` ({v} 个)" for k, v in nc["prefix_counts"].items())
        lines.append(f"- **既有业务子流程前缀统计**：{stat_str}")
    else:
        lines.append("- **既有业务子流程前缀统计**：暂无既有业务子流程前缀，建议按平台/业务模块语义命名（如 `r_`、`p_`、`dy_`、`taobao_`、`sycm_`、`jzt_`）")
    lines.append(
        f"- **未指定文件名时的默认落盘建议**：直接生成正式模块 `{nc['recommended_formal_filename']}` 并安全增量接通 `start_execute.py`"
        f"（仅用户显式要求“先出临时文件/暂不挂载”时用 `{nc['recommended_migration_temp']}` / `{nc['recommended_create_temp']}`）"
    )
    ec = se.get("entry_convention") or {}
    if ec:
        ctx_vars = ec.get("available_context_vars") or []
        mixed_note = (
            f"（存量含混合参数个数，`start_execute.py` 可传变量 `{ctx_vars}`；新流程务必包含 `account` 以满足官方 `RP004-F` `execute_tag` 规范）"
            if len(ec.get("arg_count_distribution") or {}) > 1 and ctx_vars
            else ""
        )
        lines.append(
            f"- **当前工程子流程入口契约（动态适配，切勿盲目写死 5 参数）**：主流入口函数 `{ec['dominant_entry_function']}`，"
            f"传参方式 `{ec['call_style']}`，推荐实参数 `{ec['dominant_arg_count']}` 个（存量分布: `{ec['arg_count_distribution']}`），"
            f"推荐调度示例：`{ec['sample_dispatch_call']}`{mixed_note}"
        )
    dom_add_col = (data.get("conventions") or {}).get("dominant_add_col_keys") or []
    if dom_add_col:
        date_col_note = (
            "；存量 `'日期'` 与规范 `'RPA日期'` 属同义日期列，无论沿用 `'日期'` 或写 `'RPA日期'` 其值均须带前导英文单引号 `\"'\"`"
            if ("日期" in dom_add_col and "RPA日期" not in dom_add_col)
            else ""
        )
        lines.append(
            f"- **主流 Excel 审计列键集 (`add_col`)**：`{dom_add_col}`"
            f"（新增流程须保持同构，严禁擅自把页面筛选条件塞进 `add_col` 污染下游表结构{date_col_note}）"
        )
    if data["existing_temp_files"]:
        lines.append(
            f"- **[提醒] 已存在的临时子流程文件 (`*_temp.py`)**：{', '.join(f'`{f}`' for f in data['existing_temp_files'])}"
        )
    if data.get("scratch_test_scripts"):
        lines.append(
            f"- **本地临时测试脚本（不计入业务子流程）**：{', '.join(f'`{f}`' for f in data['scratch_test_scripts'])}"
        )

    if data["business_flows"]:
        lines.append("- **业务子流程清单**：")
        for bf in data["business_flows"]:
            tags: List[str] = []
            if bf["is_mounted"]:
                tags.append("已挂载")
            elif bf["is_temp"]:
                tags.append("临时待单测")
            else:
                tags.append("未挂载")
            tags.extend(bf.get("reference_risks") or [])
            sigs = ", ".join(f"`{s}`" for s in bf["entry_functions"]) or "无标准入口"
            title_part = f" — {bf['docstring_title']}" if bf["docstring_title"] else ""
            clues_list = bf.get("inline_sign_clues") or []
            clue_part = (
                f" | **[含加签/鉴权参考: {', '.join(f'`{c}`' for c in clues_list)}]**"
                if clues_list
                else ""
            )
            lines.append(f"  - `{bf['filename']}` [{', '.join(tags)}]{title_part} | 入口: {sigs}{clue_part}")
    else:
        lines.append("- 未识别到既有业务流。开发时选择相应模板，默认 `start(start_date, end_date, account, shop_name, flow_name)`。")
        missing_fw = [f for f in ("main.py", "global_data.py", "start_execute.py") if f not in data["framework_files_present"]]
        if missing_fw:
            lines.append(f"- 缺少 {', '.join(missing_fw)}。仅开发任务使用 `--init-scaffold` 补缺，按真实接口接入登录。")
    lines.append("- 兄弟流只参考签名、日志、审计列与鉴权。建表和连续 19 行模式 A 调试桩以最新 `.tpl` 为准。")
    lines.append("")

    lines.append("## 3. 本地可复用工具与加签模块（优先直接 `import` 复用，严禁重复造 `*_utils.py`）")
    if data.get("local_js_assets"):
        js_str = ", ".join(f"`{j}`" for j in data["local_js_assets"])
        lines.append(
            f"- **当前应用既有本地 `.js` 加签/脚本资产**：{js_str}（同应用已就绪，优先复用；严禁重复拷贝或直接读取大体积混淆 `.js` 源码）"
        )
    if not data.get("reusable_tool_modules"):
        lines.append("- 当前工程顶层无独立本地工具/加签模块（请优先使用下方顶层 `a*` 公共指令集与 `zbot` 原生 API）。")
    else:
        for tm in data["reusable_tool_modules"]:
            title_str = f" —— {tm['docstring_title']}" if tm["docstring_title"] else ""
            lines.append(f"- **`import {tm['module_import']}`** (`{tm['filename']}`){title_str}")
            pub_items = tm.get("public_functions") or []
            if pub_items:
                fn_items = [it for it in pub_items if it.get("kind", "function") == "function"]
                cls_items = [it for it in pub_items if it.get("kind") == "class"]
                if brief:
                    sign_fns = [it for it in fn_items if it.get("is_sign_entry")]
                    other_fns = [it for it in fn_items if not it.get("is_sign_entry")]
                    sign_clss = [it for it in cls_items if it.get("sign_score", 0) > 0]
                    other_clss = [it for it in cls_items if it.get("sign_score", 0) <= 0]
                    ordered_brief = sign_fns + sign_clss + other_fns + other_clss
                    for item in ordered_brief[:8]:
                        sign_tag = " **[推荐加签入口]**" if item.get("is_sign_entry") else ""
                        lines.append(f"  - `{item['signature']}`{sign_tag}")
                    if len(ordered_brief) > 8:
                        lines.append(f"  - （另有 {len(ordered_brief) - 8} 个符号已省略，去掉 `--brief` 查看全部）")
                else:
                    for fn_item in fn_items:
                        sign_tag = " **[推荐加签入口]**" if fn_item.get("is_sign_entry") else ""
                        doc_part = f" — {fn_item['doc']}" if fn_item["doc"] else ""
                        lines.append(f"  - `{fn_item['signature']}`{sign_tag}{doc_part}")
                    if len(cls_items) > 3:
                        shown_cls = cls_items[:2]
                        collapsed_cnt = len(cls_items) - len(shown_cls)
                        for cls_item in shown_cls:
                            doc_part = f" — {cls_item['doc']}" if cls_item["doc"] else ""
                            lines.append(f"  - `{cls_item['signature']}`{doc_part}")
                        lines.append(
                            f"  - （另有 {collapsed_cnt} 个内部算法辅助类已折叠，请优先直接复用上方顶层公开函数）"
                        )
                    else:
                        for cls_item in cls_items:
                            doc_part = f" — {cls_item['doc']}" if cls_item["doc"] else ""
                            lines.append(f"  - `{cls_item['signature']}`{doc_part}")
            else:
                lines.append("  - （常量/内部封装模块，无顶层公开函数）")
    if data.get("cross_app_sign_assets"):
        lines.append(
            "- **本机其他信鸽应用可参考的同平台加签兜底资产**。仅列候选。先核对目标工程和迁移源的既有能力、授权范围、参数、版本与依赖，不能仅凭平台同名复制。"
        )
        for ca in data["cross_app_sign_assets"]:
            parts_desc: List[str] = []
            if ca["sign_py_files"]:
                parts_desc.append("Python 加签: " + ", ".join(f"`{p}`" for p in ca["sign_py_files"]))
            if ca["js_assets"]:
                parts_desc.append("JS 资产: " + ", ".join(f"`{j}`" for j in ca["js_assets"]))
            lines.append(f"  - [{ca['platform_label']}] 源目录 `{ca['app_dir']}` → {' | '.join(parts_desc)}")
    lines.append("")

    lines.append("## 4. `start_execute.py` 调度挂载现状（默认增量接通目标，只增不改存量块）")
    if not se["exists"]:
        lines.append("- 当前目录不存在 `start_execute.py`。")
    elif se.get("parse_error"):
        lines.append(f"- [ERROR] `start_execute.py` 语法解析失败：{se['parse_error']}")
    else:
        lines.append(
            f"- **已挂载调度的业务子流程模块**：{', '.join(f'`{m}`' for m in se['dispatched_flow_modules']) or '无'}"
        )
        if se.get("helper_imported_modules"):
            lines.append(
                f"- **`start_execute.py` 引用的本地辅助工具模块**：{', '.join(f'`{m}`' for m in se['helper_imported_modules'])}"
            )
        if se["mounted_processes"]:
            lines.append("- **已注册流程中文 KEY 清单（注意命名规律对齐与防重名）**：")
            for mp in se["mounted_processes"]:
                if len(mp["expanded_keys"]) > 1 or mp["expanded_keys"][0] != mp["key"]:
                    exp_str = ", ".join(f"`{k}`" for k in mp["expanded_keys"])
                    lines.append(f"  - [L{mp['line']}] `{mp['key']}` → 展开为：{exp_str}")
                else:
                    lines.append(f"  - [L{mp['line']}] `{mp['key']}`")
        else:
            lines.append("- **已注册流程中文 KEY**：无")

        if se["flow_calls"]:
            lines.append("- **业务子流程调度签名**：")
            if brief:
                rep_by_shape: Dict[Tuple[Any, ...], Dict[str, Any]] = {}
                for fc in se["flow_calls"]:
                    shape_key = (
                        fc["arg_count"],
                        tuple(fc.get("keyword_names") or ()),
                        fc.get("function", ""),
                    )
                    rep_by_shape[shape_key] = fc
                shown_calls = list(rep_by_shape.values())[-3:]
            else:
                shown_calls = se["flow_calls"]
            for fc in shown_calls:
                lines.append(f"  - [L{fc['line']}] `{fc['call_signature']}`（共 {fc['arg_count']} 个实参）")
            last_line = max(fc["line"] for fc in se["flow_calls"])
            ref_start = max(1, last_line - 10)
            ref_end = last_line + 14
            lines.append(
                f"- **安全增量挂载锚点提示**：接通 `start_execute.py` 前，只需定点读取顶部 `import` 区（L1~L25）与末尾调度块（`L{ref_start}~L{ref_end}`），"
                "按已有作用域、实参与缩进增量挂载，保留存量调度块。"
            )
    lines.append("")

    lines.append("## 5. 已安装的公共指令集 (`_tools.json` & 顶层 `a*`)")
    if not data["public_packs"]:
        lines.append("- 未检测到 `_tools.json` 或顶层 `a<数字>` 公共指令集目录。")
    else:
        for pk in data["public_packs"]:
            ver = f"v{pk['current_version']}" if pk["current_version"] else "版本未知"
            loc_tag = "本地源码就绪" if pk["local_dir_present"] else "本地源码缺失"
            if not pk["registered"]:
                loc_tag += "，未在 _tools.json 登记"
            lines.append(f"### `{pk['pack_id']}` —— {pk['name']}（{ver}，{loc_tag}）")
            if brief:
                if pk["pack_id"] in _CORE_PACK_IDS:
                    continue
                if pk["module_signatures"]:
                    flat_sigs: List[str] = []
                    for mod_name, sig_list in pk["module_signatures"].items():
                        for sig in sig_list:
                            flat_sigs.append(f"`{pk['pack_id']}.{mod_name}.{sig}`")
                    if flat_sigs:
                        shown = ", ".join(flat_sigs[:6])
                        more = f"（共 {len(flat_sigs)} 个，去掉 `--brief` 查看全部）" if len(flat_sigs) > 6 else ""
                        lines.append(f"- **入口签名预览**：{shown}{more}")
                elif pk["config_entries"]:
                    cfg_prev = ", ".join(
                        f"`{ce['pack_type']}.{ce['module']}` ({ce['alias_or_symbol']})"
                        for ce in pk["config_entries"][:6]
                    )
                    more = (
                        f"（共 {len(pk['config_entries'])} 项，去掉 `--brief` 查看全部）"
                        if len(pk["config_entries"]) > 6
                        else ""
                    )
                    lines.append(f"- **入口预览**：{cfg_prev}{more}")
                continue
            if pk["module_signatures"]:
                for mod_name, sig_list in pk["module_signatures"].items():
                    sig_preview = ", ".join(f"`{s}`" for s in sig_list)
                    lines.append(f"- **`{pk['pack_id']}.{mod_name}`**：{sig_preview}")
            elif pk["config_entries"]:
                for ce in pk["config_entries"]:
                    lines.append(
                        f"- **`{ce['pack_type']}.{ce['module']}`** (`{ce['alias_or_symbol']}`) — {ce['name']}"
                    )
    return "\n".join(lines)


_PLATFORM_SYNONYMS: List[Tuple[str, ...]] = [
    ("小红书", "xhs", "xiaohongshu", "千帆", "蒲公英", "聚光"),
    ("抖音", "抖店", "飞鸽", "罗盘", "千川", "巨量", "dy", "douyin", "fxg", "compass", "qianchuan"),
    ("淘宝", "天猫", "淘系", "生意参谋", "万相台", "品销宝", "tb", "taobao", "tmall", "sycm", "wxt", "wanxiangtai"),
    ("快手", "快手小店", "磁力", "ks", "kuaishou"),
    ("拼多多", "多多", "pdd", "pinduoduo"),
    ("京东", "京准通", "商智", "jd", "jzt"),
    ("聚水潭", "jst", "jushuitan"),
    ("得物", "dw", "dewu", "stark"),
    ("唯品会", "vip", "vph"),
    ("有赞", "yz", "youzan"),
    ("微信", "视频号", "微信小店", "wx", "sph", "wechat"),
    ("天猫超市", "天超", "tmcs"),
]


def _match_platform_group_indices(text: str) -> Set[int]:
    """根据文件名/前缀/流程 KEY/平台包名匹配所属平台同义词组下标。"""
    low = text.lower()
    matched: Set[int] = set()
    for idx, group in enumerate(_PLATFORM_SYNONYMS):
        for term in group:
            tl = term.lower()
            if tl.isascii():
                if re.search(rf"(?:^|[^a-z0-9]){re.escape(tl)}(?:$|[^a-z0-9])", low):
                    matched.add(idx)
                    break
            else:
                if tl in low:
                    matched.add(idx)
                    break
    return matched


def _discover_cross_app_sign_assets(
    app_dir: Path,
    platform_corpus: str,
    project_root_arg: Optional[str] = None,
    limit: int = 3,
) -> List[Dict[str, Any]]:
    """当目标应用自身无加签模块与 `.js` 时，毫秒级轻扫本机 `Xinge/project` 其他应用的同平台现成加签资产（零业务源码读取）。"""
    proj_root: Optional[Path] = None
    if project_root_arg is not None:
        if not project_root_arg.strip():
            raise ValueError("--root 不得为空")
        proj_root = _resolve_xinge_project_root(project_root_arg)
    elif app_dir.name.isdigit() and re.fullmatch(r"[0-9]{19}", app_dir.parent.name):
        proj_root = app_dir.parent.parent.resolve()
    else:
        try:
            proj_root = _resolve_xinge_project_root(None)
        except Exception:
            proj_root = None

    if proj_root is None or not proj_root.is_dir():
        return []

    target_groups = _match_platform_group_indices(platform_corpus)
    resolved_cur = app_dir.resolve()
    candidates: List[Tuple[Tuple[int, int, int, int], Tuple[Tuple[str, ...], Tuple[str, ...]], Dict[str, Any]]] = []

    try:
        proj_entries = sorted(os.scandir(proj_root), key=lambda e: e.name)
    except OSError:
        return []

    for ent in proj_entries:
        if not ent.is_dir(follow_symlinks=False):
            continue
        pdir = Path(ent.path)
        ver_dirs: List[Tuple[int, Path]] = []
        try:
            with os.scandir(pdir) as vit:
                for vent in vit:
                    if vent.is_dir(follow_symlinks=False) and vent.name.isdigit():
                        ver_dirs.append((int(vent.name), Path(vent.path)))
        except OSError:
            continue
        if not ver_dirs:
            continue
        ver_dirs.sort(key=lambda x: x[0], reverse=True)
        latest_ver, latest_dir = ver_dirs[0]
        if latest_dir.resolve() == resolved_cur:
            continue
        # 跳过公共指令集源码工程（本身通过 a<ID> 指令集引入）
        if (latest_dir / "_config.json").is_file() and not (latest_dir / "start_execute.py").is_file():
            continue

        top_py_names: List[str] = []
        sign_py_files: List[str] = []
        try:
            with os.scandir(latest_dir) as fit:
                for fent in sorted(fit, key=lambda e: e.name):
                    if not fent.is_file() or not fent.name.endswith(".py") or fent.name in _FRAMEWORK_PY_FILES:
                        continue
                    if "(" in fent.name or fent.name.endswith("_temp.py"):
                        continue
                    top_py_names.append(fent.name)
                    stem = fent.name[:-3]
                    if _is_sign_symbol(stem):
                        sign_py_files.append(fent.name)
        except OSError:
            continue

        raw_js = _scan_local_js_assets(latest_dir)
        js_assets = [
            j for j in raw_js
            if "(" not in j and any(k in Path(j).name.lower() for k in _JS_SIGN_ASSET_KWS)
        ]
        if not sign_py_files and not js_assets:
            continue

        # 优先按应用自身的代码文件名与加签资产路径识别平台，避免未使用的冗余 _tools.json 平台包串台（如小红书工程误挂抖音包）
        code_corpus = f"{' '.join(top_py_names)} {' '.join(js_assets)}"
        app_groups = _match_platform_group_indices(code_corpus)
        if not app_groups:
            tjson = latest_dir / "_tools.json"
            if tjson.is_file():
                try:
                    tdata = _read_json(tjson)
                    if isinstance(tdata, list):
                        pack_names = [str(it["name"]) for it in tdata if isinstance(it, dict) and it.get("name")]
                        app_groups = _match_platform_group_indices(" ".join(pack_names))
                except Exception:
                    pass

        if target_groups:
            overlap = target_groups & app_groups
            if not overlap:
                continue
            # 过滤明确带有其他平台前缀的跨平台加签文件
            sign_py_files = [
                sf for sf in sign_py_files
                if not _match_platform_group_indices(sf) or (_match_platform_group_indices(sf) & target_groups)
            ]
            js_assets = [
                jf for jf in js_assets
                if not _match_platform_group_indices(jf) or (_match_platform_group_indices(jf) & target_groups)
            ]
            if not sign_py_files and not js_assets:
                continue
            grp_idx = sorted(overlap)[0]
        else:
            grp_idx = sorted(app_groups)[0] if app_groups else -1

        plat_label = _PLATFORM_SYNONYMS[grp_idx][0] if grp_idx >= 0 else "通用"
        # 每个平台组优先只保留排名最高的 1 个权威成熟应用（避免多个测试副本重复列出）
        dedup_fp = (plat_label,) if grp_idx >= 0 else (tuple(sign_py_files), tuple(sorted(Path(j).name.lower() for j in js_assets)))
        rank_key = (
            1 if (sign_py_files and js_assets) else 0,
            1 if sign_py_files else 0,
            latest_ver,
            len(top_py_names),
        )
        candidates.append(
            (
                rank_key,
                dedup_fp,
                {
                    "platform_label": plat_label,
                    "project_id": ent.name,
                    "version": str(latest_ver),
                    "app_dir": str(latest_dir),
                    "sign_py_files": sign_py_files,
                    "js_assets": js_assets,
                },
            )
        )

    candidates.sort(key=lambda item: item[0], reverse=True)
    seen_fps: Set[Tuple[Any, ...]] = set()
    deduped: List[Dict[str, Any]] = []
    for _, fp, info in candidates:
        if fp in seen_fps:
            continue
        seen_fps.add(fp)
        deduped.append(info)
        if len(deduped) >= max(1, limit):
            break
    return deduped

_RE_CURR_PROCESS = re.compile(r"curr_process\s*=\s*['\"]([^'\"]+)['\"]")
_RE_FLOW_CALL_QUICK = re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.(start|collect|[a-zA-Z_][a-zA-Z0-9_]*)\s*\(")


def _expand_query_terms(query: str) -> Tuple[List[str], Set[str]]:
    raw_terms = [t.strip().lower() for t in re.split(r"[\s,，/、\-]+", query.strip()) if t.strip()]
    alias_terms: Set[str] = set()
    for term in raw_terms:
        for group in _PLATFORM_SYNONYMS:
            if any(term == g or (len(term) >= 2 and term in g) or (len(g) >= 2 and g in term) for g in group):
                alias_terms.update(group)
    alias_terms.difference_update(raw_terms)
    return raw_terms, alias_terms


def _resolve_xinge_project_root(root_arg: Optional[str]) -> Path:
    """定向解析信鸽 `project/` 根目录（绝不跨盘盲扫）。"""
    if root_arg is not None:
        if not root_arg.strip():
            raise ValueError("--root 不得为空")
        base = Path(root_arg).expanduser().resolve()
    else:
        local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        base = (Path(local_app) / "Xinge" / "project").resolve()

    if (base / "project").is_dir():
        base = base / "project"
    if not base.exists() or not base.is_dir():
        raise FileNotFoundError(f"未找到信鸽 project 目录：{base}（请通过 --root 显式传入 Xinge 或 Xinge/project 目录）")
    return base


def _extract_start_execute_flow_pairs(se_path: Path) -> List[Tuple[str, str]]:
    """超轻量单遍扫描 `start_execute.py` 提取 `(中文流程KEY, 模块名)`，不读业务 `.py` 源码。"""
    if not se_path.is_file():
        return []
    try:
        lines = _read_python_text(se_path).splitlines()
    except (OSError, UnicodeError):
        return []
    skip_mods = {
        "GLV_LOG", "GLV_Z", "zbot", "time", "os", "sys", "re", "json", "logging",
        "datetime", "traceback", "global_data", "requests", "math", "random",
        "pathlib", "shutil", "copy", "functools", "itertools", "collections", "typing",
    }
    imported_mods: Dict[str, str] = {}
    imp_re = re.compile(r"^\s*import\s+(.+)$")
    from_re = re.compile(r"^\s*from\s+([A-Za-z_][A-Za-z0-9_.]*)\s+import\s+(.+)$")
    for raw_ln in lines:
        ln = raw_ln.split("#", 1)[0].strip()
        if not ln:
            continue
        m_imp = imp_re.match(ln)
        if m_imp:
            for part in m_imp.group(1).split(","):
                toks = part.strip().split()
                if not toks:
                    continue
                mod = toks[0].split(".")[0]
                alias = toks[2] if len(toks) >= 3 and toks[1] == "as" else mod
                if mod in skip_mods or _RE_PACK_DIR.match(mod):
                    skip_mods.add(alias)
                else:
                    imported_mods[alias] = mod
            continue
        m_from = from_re.match(ln)
        if m_from:
            base_mod = m_from.group(1).split(".")[0]
            rhs = m_from.group(2).strip("() ")
            for part in rhs.split(","):
                toks = part.strip().split()
                if not toks or toks[0] == "*":
                    continue
                sym = toks[0]
                alias = toks[2] if len(toks) >= 3 and toks[1] == "as" else sym
                if base_mod in skip_mods or _RE_PACK_DIR.match(base_mod):
                    skip_mods.add(alias)
                else:
                    imported_mods[alias] = sym

    pairs: List[Tuple[str, str]] = []
    seen_keys: Set[str] = set()
    for i, ln in enumerate(lines):
        m = _RE_CURR_PROCESS.search(ln)
        if not m:
            continue
        key = m.group(1).strip()
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)
        mod_name = ""
        for j in range(i + 1, min(i + 15, len(lines))):
            if _RE_CURR_PROCESS.search(lines[j]):
                break
            cm = _RE_FLOW_CALL_QUICK.search(lines[j])
            if not cm:
                continue
            caller, func_name = cm.group(1), cm.group(2)
            if caller in skip_mods:
                continue
            if imported_mods:
                if caller in imported_mods:
                    mod_name = imported_mods[caller]
                    break
            elif func_name in ("start", "collect"):
                mod_name = caller
                break
        pairs.append((key, mod_name))
    return pairs


def _find_xinge_apps(query: str, root_arg: Optional[str] = None, limit: int = 8) -> Dict[str, Any]:
    """跨信鸽 `project/<19位ID>/<最大版本号>` 毫秒级秒查（零业务 `.py` 内容读取，零 `a*` 子目录遍历）。"""
    proj_root = _resolve_xinge_project_root(root_arg)
    raw_terms, alias_terms = _expand_query_terms(query)
    if not raw_terms:
        raise ValueError("`--find` 关键词不能为空")

    want_pack = any(w in query for w in ("指令集", "公共包", "基础包"))
    scanned_projects = 0
    results: List[Dict[str, Any]] = []

    try:
        proj_entries = sorted(os.scandir(proj_root), key=lambda e: e.name)
    except OSError as exc:
        raise RuntimeError(f"无法读取目录 {proj_root}: {exc}") from exc

    for ent in proj_entries:
        if not ent.is_dir(follow_symlinks=False):
            continue
        pdir = Path(ent.path)
        ver_dirs: List[Tuple[int, Path]] = []
        try:
            with os.scandir(pdir) as vit:
                for vent in vit:
                    if vent.is_dir(follow_symlinks=False) and vent.name.isdigit():
                        ver_dirs.append((int(vent.name), Path(vent.path)))
        except OSError:
            continue
        if not ver_dirs:
            continue
        ver_dirs.sort(key=lambda x: x[0], reverse=True)
        latest_ver, latest_dir = ver_dirs[0]
        scanned_projects += 1

        is_pack_proj = (latest_dir / "_config.json").is_file() and not (latest_dir / "start_execute.py").is_file()
        if is_pack_proj and not want_pack:
            continue

        # 1. 仅列顶层 .py 文件名（零读取业务源码）
        top_py_names: List[str] = []
        try:
            with os.scandir(latest_dir) as fit:
                for fent in sorted(fit, key=lambda e: e.name):
                    if fent.is_file() and fent.name.endswith(".py") and fent.name not in _FRAMEWORK_PY_FILES:
                        top_py_names.append(fent.name)
        except OSError:
            continue

        # 2. 读 _tools.json 平台包名称
        pack_names: List[str] = []
        tools_json = latest_dir / "_tools.json"
        if tools_json.is_file():
            try:
                tdata = json.loads(tools_json.read_text(encoding="utf-8-sig"))
                if isinstance(tdata, list):
                    for item in tdata:
                        if isinstance(item, dict) and item.get("name"):
                            pack_names.append(str(item["name"]))
            except Exception:
                pass

        # 3. 轻扫 start_execute.py 提取中文流程 KEY -> 模块名
        flow_pairs = _extract_start_execute_flow_pairs(latest_dir / "start_execute.py")

        pack_text = " ".join(pack_names).lower()
        file_text = " ".join(top_py_names).lower()
        all_flow_text = " ".join(f"{k} {m}" for k, m in flow_pairs).lower()
        full_corpus = f"{ent.name} {pack_text} {file_text} {all_flow_text}"

        score = 0.0
        direct_hits = 0
        for t in raw_terms:
            hit_here = False
            if t in all_flow_text:
                score += 4.5
                hit_here = True
            if t in file_text:
                score += 4.0
                hit_here = True
            if t in pack_text:
                score += 3.5
                hit_here = True
            if t == ent.name.lower():
                score += 10.0
                hit_here = True
            if hit_here:
                direct_hits += 1

        alias_hits = 0
        for a in alias_terms:
            if len(a) < 2:
                continue
            pat = rf"(?:^|[^a-z0-9]){re.escape(a)}(?:$|[^a-z0-9_]|_)" if a.isascii() else re.escape(a)
            if re.search(pat, file_text) or re.search(pat, pack_text) or re.search(pat, all_flow_text):
                score += 2.5
                alias_hits += 1
                break

        if score <= 0:
            continue
        if len(raw_terms) > 1 and direct_hits == len(raw_terms):
            score += 5.0
        if (latest_dir / "start_execute.py").is_file():
            score += 1.0

        # 筛选命中的具体流程 KEY / 文件，并按多词命中数降序排序
        scored_flows: List[Tuple[int, Dict[str, str]]] = []
        for fkey, fmod in flow_pairs:
            lk = f"{fkey} {fmod}".lower()
            term_hits = sum(1 for t in raw_terms if t in lk)
            alias_hit = 1 if (alias_hits and any(a in lk for a in alias_terms if len(a) >= 2)) else 0
            if term_hits > 0 or alias_hit > 0:
                py_file = str(latest_dir / f"{fmod}.py") if fmod and (latest_dir / f"{fmod}.py").is_file() else ""
                scored_flows.append((term_hits * 10 + alias_hit, {"key": fkey, "module": fmod, "file_path": py_file}))
        scored_flows.sort(key=lambda item: (-item[0], item[1]["key"]))
        matched_flows = [item[1] for item in scored_flows]
        matched_files = [
            fn for fn in top_py_names
            if any(t in fn.lower() for t in raw_terms)
            or (alias_hits and any(
                (re.search(rf"(?:^|_){re.escape(a)}(?:_|\.)", fn.lower()) if a.isascii() else a in fn.lower())
                for a in alias_terms if len(a) >= 2
            ))
        ]

        results.append(
            {
                "score": round(score, 2),
                "project_id": ent.name,
                "latest_version": str(latest_ver),
                "app_dir": str(latest_dir),
                "has_start_execute": (latest_dir / "start_execute.py").is_file(),
                "platform_packs": [p for p in pack_names if "基础" not in p and "工具" not in p][:4],
                "top_py_count": len(top_py_names),
                "sample_files": (matched_files or top_py_names)[:6],
                "matched_flows": matched_flows[:8],
            }
        )

    results.sort(key=lambda x: (-x["score"], -len(x["matched_flows"]), -x["top_py_count"]))
    return {
        "mode": "find",
        "query": query,
        "project_root": str(proj_root),
        "scanned_projects": scanned_projects,
        "matched_count": len(results),
        "results": results[: max(1, limit)],
    }


def _render_find_markdown(res: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append(f"# 信鸽跨应用秒查结果（关键词：`{res['query']}`）")
    lines.append(
        f"- 扫描根：`{res['project_root']}`（仅查最大版本号的 `_tools.json` / 顶层文件名 / `start_execute.py` 流程 KEY，零业务源码读取，共扫 {res['scanned_projects']} 个项目，命中 {res['matched_count']} 个）"
    )
    if not res["results"]:
        lines.append("- 未找到匹配信鸽应用，请换用平台简称（如 `xhs`/`dy`/`sycm`/`ks`/`pdd`/`jd`/`jst`）或通过 `--root` 指定 `Xinge/project` 目录。")
        return "\n".join(lines)
    for idx, item in enumerate(res["results"], start=1):
        packs = "、".join(item["platform_packs"]) if item["platform_packs"] else "通用/未标平台包"
        lines.append(f"\n## {idx}. `{item['app_dir']}`（{packs}，顶层 {item['top_py_count']} 个 `.py`）")
        if item["matched_flows"]:
            for mf in item["matched_flows"]:
                fp = f" → `{mf['file_path']}`" if mf["file_path"] else (f"（模块 `{mf['module']}`）" if mf["module"] else "")
                lines.append(f"  - 流程 KEY：`{mf['key']}`{fp}")
        if item["sample_files"]:
            lines.append(f"  - 代表文件：{', '.join(f'`{f}`' for f in item['sample_files'])}")
    return "\n".join(lines)


def _read_pack_imports(path: Path) -> Set[str]:
    try:
        return _pack_imports(_parse_ast_quiet(_read_python_text(path), filename=str(path)))
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return set()


def _collect_imported_pack_ids_in_app(app_dir: Path, required_modules: Optional[Set[str]] = None) -> List[str]:
    """扫描应用顶层与本地 1 层工具包 `.py` 中已导入的 `a<15+位数字>` 指令集数字 ID（不含前缀 `a`）。"""
    found_ids: Set[str] = set()
    py_candidates: List[Path] = []
    try:
        with os.scandir(app_dir) as it:
            for ent in it:
                if ent.is_file() and ent.name.endswith(".py") and ent.name != "_lib.py":
                    py_candidates.append(Path(ent.path))
                elif (
                    ent.is_dir(follow_symlinks=False)
                    and not _RE_PACK_DIR.match(ent.name)
                    and ent.name not in _SKIP_LOCAL_SUBDIRS
                    and not ent.name.startswith(".")
                ):
                    try:
                        with os.scandir(ent.path) as sit:
                            for sent in sit:
                                if sent.is_file() and sent.name.endswith(".py") and sent.name != "_lib.py":
                                    py_candidates.append(Path(sent.path))
                    except OSError:
                        pass
    except OSError:
        return []

    for pf in py_candidates:
        imports = _read_pack_imports(pf)
        if required_modules is not None:
            required_modules.update(imports)
        found_ids.update(_pack_root_name(name)[1:] for name in imports)
    return sorted(found_ids)


def _pack_root_candidates(app_dir: Path, root_arg: Optional[str]) -> List[Path]:
    """显式根目录是边界。仅标准注册目录可推断同级项目。"""
    if root_arg is not None:
        if not root_arg.strip():
            raise ValueError("--root 不得为空")
        return [_resolve_xinge_project_root(root_arg)]
    roots: List[Path] = []
    if app_dir.name.isdigit() and re.fullmatch(r"[0-9]{19}", app_dir.parent.name):
        roots.append(app_dir.parent.parent)
    try:
        default = _resolve_xinge_project_root(None)
    except FileNotFoundError:
        return roots
    if default not in roots:
        roots.append(default)
    return roots


def _ignore_pack_noise(folder: str, names: List[str]) -> Set[str]:
    ignored = set(shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "logs", "*.log", ".git")(folder, names))
    for name in set(names) - ignored:
        if _is_link(Path(folder) / name):
            raise ValueError(f"指令集含链接，不能安全装配：{name}")
    return ignored


def _same_pack_files(left: Path, right: Path) -> bool:
    # 没有登记记录的本地包，必须逐文件匹配同一来源，不能猜版本。
    left_names = {p.name for p in left.iterdir()}
    right_names = {p.name for p in right.iterdir()}
    left_names -= _ignore_pack_noise(str(left), list(left_names))
    right_names -= _ignore_pack_noise(str(right), list(right_names))
    if left_names != right_names:
        return False
    for name in left_names:
        a, b = left / name, right / name
        if a.is_dir() != b.is_dir():
            return False
        if a.is_dir():
            if not _same_pack_files(a, b):
                return False
        elif not filecmp.cmp(a, b, shallow=False):
            return False
    return True


def _find_best_local_pack_source(
    pack_num_id: str, exclude_app_dir: Path, search_roots: List[Path],
    required_modules: Optional[Set[str]] = None,
) -> Optional[Tuple[Path, Dict[str, Any], str]]:
    """选择有版本依据的物理来源。仅补登记时须匹配现有文件；核心基础包优先模块完整度再比版本号。"""
    pack_name = f"a{pack_num_id}"
    existing = exclude_app_dir / pack_name
    match_existing = _installed_pack(existing)
    baseline = _CORE_PACK_BASELINE_MODULES.get(pack_num_id, ())
    best_score = (-1, -1)
    best = None
    for root in search_roots:
        for project in sorted(root.iterdir()):
            if not project.is_dir() or _is_link(project) or not re.match(r"^[0-9]{15,}", project.name):
                continue
            try:
                versions = sorted(
                    (v for v in project.iterdir() if re.fullmatch(r"[0-9]+", v.name) and v.is_dir() and not _is_link(v)),
                    key=lambda v: int(v.name), reverse=True,
                )
            except OSError:
                continue
            for app in versions:
                if app == exclude_app_dir:
                    continue
                if project.name == pack_num_id:
                    src = app
                    if not (app / "_config.json").is_file() or not _installed_pack(app):
                        continue
                    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(app.stat().st_mtime))
                    meta = {
                        "id": pack_num_id, "name": _KNOWN_PUBLIC_PACK_NAMES.get(pack_name, pack_name),
                        "currentVersion": app.name, "currentTime": stamp,
                        "latestVersion": app.name, "latestTime": stamp,
                    }
                else:
                    src = app / pack_name
                    tools = app / "_tools.json"
                    if not _installed_pack(src) or not tools.is_file() or _is_link(tools):
                        continue
                    try:
                        meta = _load_tool_entries(tools.read_bytes()).get(pack_num_id, {})
                    except (ValueError, OSError):
                        continue
                ver = str(meta.get("currentVersion", "")).strip()
                if not re.fullmatch(r"[0-9]+", ver):
                    continue
                if src in exclude_app_dir.parents or any(
                    _missing_pack_module(src, name) is not None for name in (required_modules or ())
                ):
                    continue
                if match_existing and not _same_pack_files(existing, src):
                    continue
                baseline_hits = sum(1 for mod in baseline if _pack_has_module(src, mod))
                score = (baseline_hits, int(ver))
                if score <= best_score:
                    continue
                best_score = score
                best = (src, dict(meta), f"{project.name}/{app.name}")
    return best


def ensure_xinge_scaffold_and_packs(
    raw_target: str,
    init_scaffold: bool = False,
    ensure_packs: bool = False,
    extra_pack_ids: Optional[List[str]] = None,
    root_arg: Optional[str] = None,
) -> Dict[str, Any]:
    """同盘预备文件，逐项原子替换，最后发布清单。异常时撤回本次新增项。"""
    p = Path(raw_target).expanduser()
    app_dir = (p.parent if p.suffix.lower() == ".py" else p).resolve()
    if not app_dir.is_dir():
        raise FileNotFoundError(f"目标信鸽目录不存在：{app_dir}")

    report: Dict[str, Any] = {
        "created_scaffold_files": [], "installed_packs": [], "already_present_packs": [],
        "unresolved_packs": [], "unresolved_reasons": {}, "tools_backup": None,
    }
    tools = app_dir / "_tools.json"
    original = None
    entries: Dict[str, Dict[str, Any]] = {}
    ordered_ids: List[str] = []
    roots: List[Path] = []
    required_modules: Set[str] = set()
    if root_arg is not None and not ensure_packs:
        _resolve_xinge_project_root(root_arg)
    if ensure_packs:
        roots = _pack_root_candidates(app_dir, root_arg)
        if _is_link(tools):
            raise ValueError("_tools.json 为链接，已停止写入")
        if tools.exists():
            original = tools.read_bytes()
            try:
                entries = _load_tool_entries(original)
            except ValueError as exc:
                raise ValueError(f"_tools.json 无法安全解析，保留原文件：{exc}") from exc
        ordered_ids = ["8499646584401379328", "8509353705923231744"]
        for val in _collect_imported_pack_ids_in_app(app_dir, required_modules) + (extra_pack_ids or []):
            if not re.fullmatch(r"a?[0-9]+", val.strip()):
                raise ValueError(f"指令集 ID 格式不正确：{val}")
            pid = val.strip().lstrip("a")
            if pid not in ordered_ids:
                ordered_ids.append(pid)

    with tempfile.TemporaryDirectory(prefix=".xinge-stage-", dir=app_dir) as tmp:
        stage = Path(tmp)
        pending: List[Path] = []
        if init_scaffold:
            template_dir = Path(__file__).resolve().parent.parent / "templates" / "app_scaffold"
            for name in ("main.py", "global_data.py", "start_execute.py"):
                dst = app_dir / name
                if _is_link(dst) or (dst.exists() and not dst.is_file()):
                    raise ValueError(f"骨架目标不是普通文件：{dst}")
                if not dst.exists():
                    shutil.copyfile(template_dir / f"{name}.tpl", stage / name)
                    if ensure_packs:
                        required_modules.update(_read_pack_imports(stage / name))
                    report["created_scaffold_files"].append(name)
                    pending.append(dst)

        for spec in sorted(required_modules):
            pid = _pack_root_name(spec)[1:]
            if pid not in ordered_ids:
                ordered_ids.append(pid)
        for pid in ordered_ids:
            dst = app_dir / f"a{pid}"
            needed = {spec for spec in required_modules if _pack_root_name(spec) == dst.name}
            has_dir = _installed_pack(dst)
            if _is_link(dst) or (dst.exists() and not dst.is_dir()):
                raise ValueError(f"指令集目标不是普通目录，未覆盖：{dst}")
            missing = sorted({
                miss for spec in needed
                for miss in (_missing_pack_module(dst, spec),) if miss
            }) if has_dir else []
            if (
                has_dir
                and not missing
                and pid in entries
                and re.fullmatch(r"[0-9]+", str(entries[pid].get("currentVersion", "")))
            ):
                report["already_present_packs"].append(pid)
                continue
            reason = ""
            if missing:
                reason = "本地包缺少模块，已保留原目录，请核对版本：" + ", ".join(missing)
            elif dst.exists() and not has_dir and any(dst.iterdir()):
                reason = "目录含未知文件，未覆盖"
            else:
                source = _find_best_local_pack_source(pid, app_dir, roots, needed)
                if source is None:
                    reason = "缺少与本地文件一致的版本依据" if has_dir else "未找到包含所需模块且有版本依据的缓存"
                else:
                    src, meta, label = source
                    if not has_dir:
                        shutil.copytree(src, stage / dst.name, ignore=_ignore_pack_noise)
                        pending.append(dst)
                    entries[pid] = {**entries.get(pid, {}), **meta}
                    report["installed_packs"].append({
                        "id": pid, "name": meta.get("name", dst.name),
                        "version": meta["currentVersion"], "source": label,
                    })
            if reason:
                report["unresolved_packs"].append(pid)
                report["unresolved_reasons"][pid] = reason

        backup: Optional[Path] = None
        if report["installed_packs"]:
            staged_json = stage / tools.name
            staged_json.write_text(
                json.dumps(list(entries.values()), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            if original is not None:
                # 备份写入系统临时目录，确保 app_dir 零 .bak 残留。
                backup_dir = Path(tempfile.gettempdir()) / "xinge-rpa-backups"
                backup_dir.mkdir(parents=True, exist_ok=True)
                stamp_ns = time.time_ns()
                while True:
                    candidate = backup_dir / f"{app_dir.parent.name}_{app_dir.name}_tools.{stamp_ns}.bak"
                    try:
                        with candidate.open("xb") as f:
                            f.write(original)
                        backup = candidate
                        break
                    except FileExistsError:
                        stamp_ns += 1
                report["tools_backup"] = str(backup)

        applied: List[Path] = []
        empty_dirs: List[Path] = []
        try:
            for dst in pending:
                if dst.exists() or _is_link(dst):
                    if not dst.is_dir() or _is_link(dst) or any(dst.iterdir()):
                        raise FileExistsError(f"装配时目标发生变化：{dst}")
                    dst.rmdir()
                    empty_dirs.append(dst)
                os.replace(stage / dst.name, dst)
                applied.append(dst)
            if report["installed_packs"]:
                if _is_link(tools) or (tools.read_bytes() if tools.exists() else None) != original:
                    raise RuntimeError("_tools.json 已被其他程序修改，已取消装配")
                os.replace(staged_json, tools)
        except BaseException:
            for dst in reversed(applied):
                try:
                    os.replace(dst, stage / dst.name)
                except OSError:
                    pass
            for dst in empty_dirs:
                try:
                    dst.mkdir(exist_ok=True)
                except OSError:
                    pass
            if backup is not None:
                try:
                    backup.unlink(missing_ok=True)
                except OSError:
                    pass
            raise
    return report


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="轻量探查目标信鸽 RPA 工程目录结构、命名前缀、已挂载流程与顶层 a* 指令集签名（支持 --find 秒查及 --init-scaffold / --ensure-packs 自动装配）。"
    )
    parser.add_argument(
        "--xinge",
        type=str,
        default=None,
        help="目标信鸽应用目录路径，或目标子流程 .py 文件路径",
    )
    parser.add_argument(
        "--init-scaffold",
        action="store_true",
        help="空白新应用自动补齐缺失的 main.py / global_data.py / start_execute.py（绝不覆盖已有文件）",
    )
    parser.add_argument(
        "--ensure-packs",
        action="store_true",
        help="从本机已安装信鸽项目中选取最新版本，原子成对同步缺失的 a* 公共指令集物理目录与 _tools.json 元数据",
    )
    parser.add_argument(
        "--packs",
        type=str,
        default=None,
        help="配合 --ensure-packs 使用：额外指定逗号分隔的指令集 ID（默认自动包含 8509353705923231744,8499646584401379328 及代码已导入的 a* 包）",
    )
    parser.add_argument(
        "--find",
        type=str,
        default=None,
        help="跨信鸽 project 目录秒查关键词（如 \"小红书\" 或 \"抖店 保证金\"；零业务源码读取）",
    )
    parser.add_argument(
        "--root",
        type=str,
        default=None,
        help="限制查找、跨应用资产探查与装配来源，仅搜索指定的信鸽根或 project 目录",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=8,
        help="配合 --find 使用：最多返回的信鸽应用条数（默认 8）",
    )
    parser.add_argument(
        "--brief", action="store_true",
        help="精简 Markdown 探测报告，保留入口、KEY、风险、包版本和加签线索，省略大段 API 列表",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="输出完整 JSON 格式（默认输出精炼中文 Markdown 报告）",
    )
    return parser


def main() -> int:
    parser = build_arg_parser()
    args = parser.parse_args()
    if args.packs and not args.ensure_packs:
        parser.error("--packs 需配合 --ensure-packs 使用")
    if args.find and (args.init_scaffold or args.ensure_packs or args.xinge):
        parser.error("--find 只读查找，不与 --xinge 或装配选项混用")
    try:
        if args.find and args.find.strip():
            find_res = _find_xinge_apps(args.find, root_arg=args.root, limit=args.limit)
            if args.json:
                print(json.dumps(find_res, ensure_ascii=False, indent=2))
            else:
                print(_render_find_markdown(find_res))
            return 0
        if not args.xinge or not args.xinge.strip():
            sys.stderr.write("错误：必须指定 `--xinge <信鸽应用目录或.py>` 或 `--find \"<关键词>\"`。\n")
            return 1
        bootstrap_res: Optional[Dict[str, Any]] = None
        if args.init_scaffold or args.ensure_packs:
            extra_pids = [x.strip() for x in (args.packs or "").split(",") if x.strip()]
            bootstrap_res = ensure_xinge_scaffold_and_packs(
                args.xinge,
                init_scaffold=bool(args.init_scaffold),
                ensure_packs=bool(args.ensure_packs),
                extra_pack_ids=extra_pids,
                root_arg=args.root,
            )
        report = probe_xinge_environment(args.xinge, project_root=args.root)
        if bootstrap_res is not None:
            report["bootstrap_actions"] = bootstrap_res
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(_render_markdown(report, brief=args.brief))
        return 2 if bootstrap_res and bootstrap_res["unresolved_packs"] else 0
    except Exception as exc:
        sys.stderr.write(f"信鸽环境探查失败：{exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
