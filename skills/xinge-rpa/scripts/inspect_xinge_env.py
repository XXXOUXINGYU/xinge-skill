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

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

_FRAMEWORK_PY_FILES = {"main.py", "global_data.py", "start_execute.py", "__init__.py", "_lib.py"}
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
_SIGN_SUBSTR_KWS = ("sign", "bogus", "encrypt", "token", "signature", "h5st")


def _is_sign_symbol(name: str) -> bool:
    """判断文件名、函数名或类名是否与接口加签/令牌加密相关。"""
    low = name.lower()
    if any(kw in low for kw in _SIGN_SUBSTR_KWS):
        return True
    # 将下划线与驼峰拆分后再匹配短词元 `xs`，避免误命中 extra / exists 等普通词
    tokens = [t.lower() for t in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\b)|[A-Z]?[a-z]+|\d+", name)]
    return "xs" in tokens


def _check_local_debug_preflight(app_dir: Path, inspected_modules: List[Dict[str, Any]]) -> List[Dict[str, str]]:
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
                        "summary": "本机未注册 WPS 表格 COM 组件（`ket.Application`），`zbot.excel` / `add_excel_col` 默认依赖 WPS COM，本机单测走到补列步会报 `(-2147221005, '无效的类字符串')`（安装/修复 WPS Office 即可）。",
                    }
                )
        except Exception:
            pass

    # 2. 仅当工程顶层或 resources/(含直接子目录) 存在 .js 文件，或本地模块导入了 execjs 时，检查默认 Node 版本兼容性
    try:
        has_js_or_execjs = any(m.get("uses_execjs") for m in inspected_modules)
        if not has_js_or_execjs:
            scan_dirs = [app_dir]
            for sub_name in ("resources", "resource"):
                sub_dir = app_dir / sub_name
                if sub_dir.is_dir():
                    scan_dirs.append(sub_dir)
                    try:
                        for child in sub_dir.iterdir():
                            if child.is_dir() and not child.name.startswith("."):
                                scan_dirs.append(child)
                    except Exception:
                        pass
            for sdir in scan_dirs:
                try:
                    with os.scandir(sdir) as it:
                        for ent in it:
                            if ent.is_file() and ent.name.lower().endswith(".js"):
                                has_js_or_execjs = True
                                break
                except Exception:
                    pass
                if has_js_or_execjs:
                    break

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


def _detect_current_mcp_host() -> str:
    """毫秒级识别当前调用脚本的宿主客户端（优先匹配具体 CLI 子宿主，防止嵌套调用被父宿主环境变量遮蔽）。"""
    env_keys = set(os.environ.keys())
    if any(k.startswith("CODEX_") for k in env_keys):
        return "codex"
    if any(k.startswith("CODEBUDDY_") for k in env_keys):
        return "codebuddy"
    if any(k.startswith("WORKBUDDY_") for k in env_keys):
        return "workbuddy"
    if any(k.startswith("ZCODE_") for k in env_keys):
        return "zcode"
    if "CLAUDE_CODE" in env_keys or any(k.startswith("CLAUDE_") for k in env_keys):
        return "claude"
    if any(k.startswith("CURSOR_") for k in env_keys):
        return "cursor"
    if "GEMINI_CLI" in env_keys or any(k.startswith("ANTIGRAVITY_") for k in env_keys):
        return "antigravity"
    return "unknown"


def _probe_json_mcp_file(path: Path, servers_key_path: Tuple[str, ...] = ("mcpServers",)) -> Tuple[bool, Optional[str]]:
    """只读检查 JSON MCP 配置文件是否启用了 `chrome-devtools`。"""
    if not path.is_file():
        return False, None
    try:
        data = _read_json(path)
    except Exception:
        return False, str(path)
    if not isinstance(data, dict):
        return False, str(path)
    disabled = data.get("disabledMcpServers")
    if isinstance(disabled, list) and "chrome-devtools" in disabled:
        return False, str(path)
    curr: Any = data
    for k in servers_key_path:
        if isinstance(curr, dict) and k in curr:
            curr = curr[k]
        else:
            curr = None
            break
    if isinstance(curr, dict) and "chrome-devtools" in curr:
        srv = curr["chrome-devtools"]
        if isinstance(srv, dict) and srv.get("disabled") is True:
            return False, str(path)
        if isinstance(srv, dict) and srv.get("enabled") is False:
            return False, str(path)
        return True, str(path)
    return False, str(path)


def _probe_codex_toml(path: Path) -> Dict[str, Any]:
    """只读检查 `~/.codex/config.toml` 中 `chrome-devtools` MCP 配置与审批模式。"""
    res: Dict[str, Any] = {
        "configured": False,
        "source": str(path) if path.is_file() else None,
        "approval_mode_approved": False,
    }
    if not path.is_file():
        return res
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return res

    in_target_section = False
    found_section = False
    disabled = False
    approved = False
    sec_re = re.compile(r"^\s*\[([^\]]+)\]\s*(?:#.*)?$")
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("#"):
            continue
        m = sec_re.match(ln)
        if m:
            sec_name = m.group(1).strip()
            norm = sec_name.replace('"', "").replace("'", "").strip()
            if norm == "mcp_servers.chrome-devtools":
                in_target_section = True
                found_section = True
            else:
                in_target_section = False
            continue
        if in_target_section:
            if re.match(r"^enabled\s*=\s*false\b", ln, flags=re.IGNORECASE):
                disabled = True
            if re.match(r'^default_tools_approval_mode\s*=\s*["\']approve["\']', ln):
                approved = True

    res["configured"] = found_section and not disabled
    res["approval_mode_approved"] = approved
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
    """只读核查单个指定宿主的 `chrome-devtools` MCP 配置状态。"""
    if host == "codex":
        p = home / ".codex" / "config.toml"
        r = _probe_codex_toml(p)
        return {
            "host": host,
            "configured": r["configured"],
            "source": r["source"],
            "checked_paths": [str(p)],
            "approval_mode_approved": r["approval_mode_approved"],
        }
    if host == "codebuddy":
        paths = [home / ".codebuddy" / ".mcp.json", home / ".codebuddy" / "mcp.json"]
        for p in paths:
            ok, src = _probe_json_mcp_file(p, ("mcpServers",))
            if ok:
                return {"host": host, "configured": True, "source": src, "checked_paths": [str(x) for x in paths]}
        return {"host": host, "configured": False, "source": None, "checked_paths": [str(x) for x in paths]}
    if host == "workbuddy":
        paths = [home / ".workbuddy" / ".mcp.json", home / ".workbuddy" / "mcp.json"]
        for p in paths:
            ok, src = _probe_json_mcp_file(p, ("mcpServers",))
            if ok:
                return {"host": host, "configured": True, "source": src, "checked_paths": [str(x) for x in paths]}
        return {"host": host, "configured": False, "source": None, "checked_paths": [str(x) for x in paths]}
    if host == "claude":
        p = home / ".claude.json"
        ok, src = _probe_json_mcp_file(p, ("mcpServers",))
        return {"host": host, "configured": ok, "source": src, "checked_paths": [str(p)]}
    if host == "antigravity":
        plug_dir = home / ".gemini" / "config" / "plugins" / "chrome-devtools-plugin"
        paths = [
            plug_dir,
            home / ".gemini" / "config" / "mcp_config.json",
            home / ".gemini" / "antigravity" / "mcp_config.json",
        ]
        if plug_dir.is_dir():
            return {"host": host, "configured": True, "source": str(plug_dir), "checked_paths": [str(x) for x in paths]}
        for p in paths[1:]:
            ok, src = _probe_json_mcp_file(p, ("mcpServers",))
            if ok:
                return {"host": host, "configured": True, "source": src, "checked_paths": [str(x) for x in paths]}
        return {"host": host, "configured": False, "source": None, "checked_paths": [str(x) for x in paths]}
    if host == "zcode":
        p = home / ".zcode" / "cli" / "config.json"
        ok, src = _probe_json_mcp_file(p, ("mcp", "servers"))
        if not ok:
            ok, src = _probe_json_mcp_file(p, ("mcpServers",))
        return {"host": host, "configured": ok, "source": src, "checked_paths": [str(p)]}
    if host == "cursor":
        p = home / ".cursor" / "mcp.json"
        ok, src = _probe_json_mcp_file(p, ("mcpServers",))
        return {"host": host, "configured": ok, "source": src, "checked_paths": [str(p)]}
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
        return {
            "detected_host": detected_host,
            "status": "MCP_CONFIGURED" if configured else "MCP_MISSING",
            "configured": configured,
            "source": host_probe.get("source"),
            "checked_paths": host_probe.get("checked_paths", []),
            "approval_mode_approved": host_probe.get("approval_mode_approved"),
            "install_command": None if configured else _get_mcp_install_hint(detected_host),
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
    """静态提取业务子流程传给 `add_excel_col(...)` 的 `add_col` 字典静态字符串键列表（按原顺序）。"""
    for fn in tree.body:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        local_dicts: Dict[str, List[str]] = {}
        for sub in ast.walk(fn):
            if (
                isinstance(sub, ast.Assign)
                and len(sub.targets) == 1
                and isinstance(sub.targets[0], ast.Name)
                and isinstance(sub.value, ast.Dict)
            ):
                keys = [
                    k.value
                    for k in sub.value.keys
                    if isinstance(k, ast.Constant) and isinstance(k.value, str)
                ]
                if keys:
                    local_dicts[sub.targets[0].id] = keys
            elif (
                isinstance(sub, ast.Assign)
                and len(sub.targets) == 1
                and isinstance(sub.targets[0], ast.Subscript)
                and isinstance(sub.targets[0].value, ast.Name)
            ):
                var_n = sub.targets[0].value.id
                slc = sub.targets[0].slice
                if isinstance(slc, ast.Constant) and isinstance(slc.value, str) and var_n in local_dicts:
                    if slc.value not in local_dicts[var_n]:
                        local_dicts[var_n].append(slc.value)

        for sub in ast.walk(fn):
            if not isinstance(sub, ast.Call):
                continue
            fn_name = ""
            if isinstance(sub.func, ast.Name):
                fn_name = sub.func.id
            elif isinstance(sub.func, ast.Attribute):
                fn_name = sub.func.attr
            if fn_name != "add_excel_col":
                continue

            arg_node: Optional[ast.AST] = None
            for kw in sub.keywords:
                if kw.arg == "add_col":
                    arg_node = kw.value
                    break
            if arg_node is None and len(sub.args) >= 2:
                arg_node = sub.args[1]
            if arg_node is None:
                continue

            if isinstance(arg_node, ast.Dict):
                keys = [
                    k.value
                    for k in arg_node.keys
                    if isinstance(k, ast.Constant) and isinstance(k.value, str)
                ]
                if keys:
                    return keys
            elif isinstance(arg_node, ast.Name) and arg_node.id in local_dicts:
                return list(local_dicts[arg_node.id])
    return []


def _inspect_python_module(
    py_path: Path,
    module_import: str,
    log_counter: Optional[collections.Counter] = None,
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
        "add_col_keys": [],
        "uses_execjs": False,
        "syntax_ok": True,
    }
    try:
        tree = _parse_ast_quiet(py_path.read_text(encoding="utf-8-sig"), filename=str(py_path))
    except Exception as exc:
        info["syntax_ok"] = False
        info["parse_error"] = str(exc)
        return info

    if log_counter is not None:
        _count_logging_calls(tree, log_counter)

    info["docstring_title"] = _first_doc_line(ast.get_docstring(tree))

    pack_imps: Set[str] = set()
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
            if _is_flow_entry_name(node.name):
                info["entry_functions"].append(sig)
                info["has_flow_entry"] = True
                if node.name == "start":
                    info["has_standard_start"] = True
            if not node.name.startswith("_"):
                top_pub_funcs.append(
                    {
                        "name": node.name,
                        "signature": sig,
                        "doc": fn_doc,
                        "kind": "function",
                        "is_sign_entry": _is_sign_symbol(node.name),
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
                if _RE_PACK_DIR.match(root_m):
                    pack_imps.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            root_m = node.module.split(".")[0]
            if root_m == "execjs":
                info["uses_execjs"] = True
            if _RE_PACK_DIR.match(root_m):
                for alias in node.names:
                    pack_imps.add(f"{node.module}.{alias.name}")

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
    if not is_temp:
        info["add_col_keys"] = _extract_add_col_keys(tree)
    return info


def _inspect_start_execute(
    start_exec_path: Path,
    module_constants: Optional[Dict[Tuple[str, str], str]] = None,
    log_counter: Optional[collections.Counter] = None,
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
            start_exec_path.read_text(encoding="utf-8-sig"), filename=str(start_exec_path)
        )
    except Exception as exc:
        result["parse_error"] = str(exc)
        return result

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
    static_str_vars: Dict[str, str] = {}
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
            if isinstance(rhs, ast.Constant) and isinstance(rhs.value, str):
                static_str_vars[vname] = rhs.value
            elif isinstance(rhs, (ast.List, ast.Tuple)):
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
                    val_s = static_str_vars[curr_node.id]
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
            call_item = {
                "line": node.lineno,
                "module": mod_name,
                "function": fn_attr,
                "positional_count": len(node.args),
                "keyword_names": kw_names,
                "arg_count": len(node.args) + len(node.keywords),
                "call_signature": f"{mod_name}.{fn_attr}({', '.join(pos_strs + kw_strs)})",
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

    # 归纳当前工程的子流程入口签名契约（动态兼容 5/6/7/9/11 参及关键字调用）
    entry_convention: Dict[str, Any] = {}
    if flow_calls:
        fn_counts = collections.Counter(fc["function"] for fc in flow_calls)
        arg_counts = collections.Counter(fc["arg_count"] for fc in flow_calls)
        dominant_fn = fn_counts.most_common(1)[0][0]
        dominant_argc = arg_counts.most_common(1)[0][0]
        uses_kwargs = any(bool(fc["keyword_names"]) for fc in flow_calls)
        sample_call = next(
            (fc["call_signature"] for fc in flow_calls if fc["function"] == dominant_fn and fc["arg_count"] == dominant_argc),
            flow_calls[0]["call_signature"],
        )
        entry_convention = {
            "dominant_entry_function": dominant_fn,
            "dominant_arg_count": dominant_argc,
            "arg_count_distribution": dict(arg_counts),
            "call_style": "keyword" if uses_kwargs else "positional",
            "sample_dispatch_call": sample_call,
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
            tree = _parse_ast_quiet(py_file.read_text(encoding="utf-8-sig"), filename=str(py_file))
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


def probe_xinge_environment(raw_xinge_arg: str) -> Dict[str, Any]:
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

    for py_path in top_py_files:
        m_info = _inspect_python_module(py_path, py_path.stem, log_counter=log_counter)
        for ck, cv in m_info.get("exported_constants", {}).items():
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
            sub_info = _inspect_python_module(sub_py, mod_imp, log_counter=log_counter)
            sub_info["filename"] = f"{pkg_dir.name}/{sub_py.name}"
            inspected_pkg_modules.append(sub_info)

    start_exec_info = _inspect_start_execute(
        app_dir / "start_execute.py",
        module_constants=module_constants,
        log_counter=log_counter,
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

    # 读取 _tools.json
    tools_meta: Dict[str, Dict[str, Any]] = {}
    tools_json_path = app_dir / "_tools.json"
    if tools_json_path.is_file():
        try:
            raw_tools = _read_json(tools_json_path)
            if isinstance(raw_tools, list):
                for item in raw_tools:
                    if isinstance(item, dict) and item.get("id"):
                        pack_key = f"a{item['id']}" if not str(item["id"]).startswith("a") else str(item["id"])
                        tools_meta[pack_key] = item
        except Exception:
            pass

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
                "local_dir_present": True,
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
    has_base_flow_pack = any(p["pack_id"] == "a8509353705923231744" for p in packs_report)
    local_debug_preflight = _check_local_debug_preflight(app_dir, inspected_top_modules + inspected_pkg_modules)
    mcp_preflight = _check_chrome_devtools_mcp_preflight()
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

    return {
        "app_dir": str(app_dir),
        "target_py_file": str(target_py) if target_py else None,
        "target_py_exists": target_py.exists() if target_py else None,
        "elapsed_ms": elapsed_ms,
        "is_blank_new_app": is_blank_new_app,
        "has_base_flow_pack": has_base_flow_pack,
        "framework_files_present": framework_files_present,
        "pip_requirements": pip_requirements,
        "scaffold_initialized": all(
            f in framework_files_present for f in ("main.py", "global_data.py", "start_execute.py")
        ),
        "logging_convention": logging_convention,
        "conventions": {
            "dominant_add_col_keys": dominant_add_col_keys,
        },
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


def _render_markdown(data: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append(f"# 信鸽目标环境探查报告 (`{Path(data['app_dir']).name}`)")
    lines.append("")
    lines.append("## 1. 目录、骨架与工程日志规范")
    lines.append(f"- **应用根目录**：`{data['app_dir']}`（探查耗时：`{data['elapsed_ms']} ms`）")
    if data["target_py_file"]:
        status_str = "已存在（将直接覆写/更新该文件）" if data["target_py_exists"] else "尚未创建（将按该指定路径新建）"
        lines.append(f"- **指定目标 `.py` 文件**：`{data['target_py_file']}`（{status_str}）")
    lines.append(
        f"- **框架入口文件**：`{', '.join(data['framework_files_present']) or '无'}`"
        f"（骨架完整度：`{'已初始化' if data['scaffold_initialized'] else '未完整初始化'}`）"
    )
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
            lines.append(
                "- **硬指令**：若新建流程需浏览器抓包且用户未明确指定其他工具，**必须立即停在只读阶段，仅用 1 句话简洁询问用户是否代为安装配置，严禁改用任何其他浏览器工具或退化编写 UI 点击流！**"
            )
        elif status == "MCP_CONFIGURED":
            lines.append(
                f"- **[MCP_CONFIGURED]** 当前客户端 (`{host}`) 已配置 `chrome-devtools` MCP"
                f"（配置源：`{mp.get('source')}`）| Chrome 调试状态：{dt_str}"
            )
            if host == "codex" and not mp.get("approval_mode_approved"):
                lines.append(
                    '- **[Codex 审批提示]** 当前 `[mcp_servers.chrome-devtools]` 未设置 `default_tools_approval_mode = "approve"`；'
                    '若无头/自动会话报 `MCP tool call requires approval`，请立即停在只读阶段提示用户在 `~/.codex/config.toml` 的 `[mcp_servers.chrome-devtools]` 下添加 `default_tools_approval_mode = "approve"`，严禁改用其他工具或退化 UI 点击流。'
                )
        else:
            summary_items = mp.get("all_hosts_summary") or []
            if summary_items:
                parts = [
                    f"`{it['host']}`: {'已配置' if it['configured'] else '未配置'}"
                    for it in summary_items
                ]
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
        lines.append(
            f"- **当前工程子流程入口契约（动态适配，切勿盲目写死 5 参数）**：主流入口函数 `{ec['dominant_entry_function']}`，"
            f"传参方式 `{ec['call_style']}`，主流实参数 `{ec['dominant_arg_count']}` 个（分布: `{ec['arg_count_distribution']}`），"
            f"调度示例：`{ec['sample_dispatch_call']}`"
        )
    dom_add_col = (data.get("conventions") or {}).get("dominant_add_col_keys") or []
    if dom_add_col:
        lines.append(
            f"- **主流 Excel 审计列键集 (`add_col`)**：`{dom_add_col}`"
            "（新增流程须保持同构，严禁擅自把页面筛选条件塞进 `add_col` 污染下游表结构）"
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
            sigs = ", ".join(f"`{s}`" for s in bf["entry_functions"]) or "无标准入口"
            title_part = f" — {bf['docstring_title']}" if bf["docstring_title"] else ""
            lines.append(f"  - `{bf['filename']}` [{', '.join(tags)}]{title_part} | 入口: {sigs}")
    else:
        lines.append("- **业务子流程清单**：当前目录暂无既有业务子流程 `.py`（全新空白应用）。")
        lines.append(
            "- **[空白新应用强制风格引导]**：当前工程无任何既有兄弟子流程代码可参考！生成代码前**必须强制读取** "
            "`<CORE_DIR>/templates/flow_http_export.py.tpl`（或 `flow_ui_automation.py.tpl`）并严格复刻 `SKILL.md` 内嵌的"
            "「信鸽标准单函数黄金代码骨架」（默认 5 参数 `def start(start_date, end_date, account, shop_name, flow_name):`，"
            "顶层仅 `web = zweb()`，地道变量名 `_zd_flow_result`/`zd_directory`/`execute_tag`/`zd_file_name`），"
            "严禁按通用 Python 习惯拆分 `_xxx` 私有函数或抽离顶层全局常量！"
        )
        missing_fw = [f for f in ("main.py", "global_data.py", "start_execute.py") if f not in data["framework_files_present"]]
        if missing_fw or not data.get("has_base_flow_pack"):
            fw_hint = f"缺少框架文件 `{', '.join(missing_fw)}`" if missing_fw else "框架入口已就绪"
            pack_hint = (
                "未检测到纵道基础流程指令集 `a8509353705923231744`"
                if not data.get("has_base_flow_pack")
                else "已检测到基础流程指令集"
            )
            lines.append(
                f"- **[空白新应用骨架与指令集提醒]**：检测到当前目录{fw_hint}，且{pack_hint}。"
                "请触发条件确认单询问用户：是否需要基于 `<CORE_DIR>/templates/app_scaffold/` 一并初始化四层应用入口骨架，并提醒在信鸽 IDE 引入基础流程指令集。"
            )
    lines.append("")

    lines.append("## 3. 本地可复用工具与加签模块（优先直接 `import` 复用，严禁重复造 `*_utils.py`）")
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
            for fc in se["flow_calls"]:
                lines.append(f"  - [L{fc['line']}] `{fc['call_signature']}`（共 {fc['arg_count']} 个实参）")
            last_line = max(fc["line"] for fc in se["flow_calls"])
            ref_start = max(1, last_line - 10)
            ref_end = last_line + 14
            lines.append(
                f"- **安全增量挂载锚点提示**：接通 `start_execute.py` 前，只需定点读取顶部 `import` 区（L1~L25）与末尾调度块（`L{ref_start}~L{ref_end}`），"
                "100% 沿用该工程真实的局部变量名、分隔线与实参写法在末尾追加新块，严禁改动存量调度块。"
            )
    lines.append("")

    lines.append("## 5. 已安装的公共指令集 (`_tools.json` & 顶层 `a*`)")
    if not data["public_packs"]:
        lines.append("- 未检测到 `_tools.json` 或顶层 `a<数字>` 公共指令集目录。")
    else:
        for pk in data["public_packs"]:
            ver = f"v{pk['current_version']}" if pk["current_version"] else "版本未知"
            loc_tag = "本地源码就绪" if pk["local_dir_present"] else "仅 _tools.json 声明（当前沙箱未拷贝包目录）"
            lines.append(f"### `{pk['pack_id']}` —— {pk['name']}（{ver}，{loc_tag}）")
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
    ("抖音", "抖店", "飞鸽", "罗盘", "千川", "dy", "douyin", "fxg", "compass"),
    ("淘宝", "天猫", "淘系", "生意参谋", "万相台", "品销宝", "tb", "taobao", "tmall", "sycm", "wxt"),
    ("快手", "快手小店", "磁力", "ks", "kuaishou"),
    ("拼多多", "多多", "pdd", "pinduoduo"),
    ("京东", "京准通", "商智", "jd", "jzt"),
    ("聚水潭", "jst", "jushuitan"),
    ("得物", "dw", "dewu"),
    ("唯品会", "vip", "vph"),
    ("有赞", "yz", "youzan"),
    ("微信", "视频号", "微信小店", "wx", "sph"),
    ("天猫超市", "天超", "tmcs"),
]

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
    if root_arg and root_arg.strip():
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
        lines = se_path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return []
    skip_mods = {
        "GLV_LOG", "GLV_Z", "zbot", "time", "os", "sys", "re", "json", "logging",
        "datetime", "result", "web", "page", "traceback", "global_data",
    }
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
            if cm and cm.group(1) not in skip_mods:
                mod_name = cm.group(1)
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


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="轻量探查目标信鸽 RPA 工程目录结构、命名前缀、已挂载流程与顶层 a* 指令集签名（支持 --find 跨应用秒查）。"
    )
    parser.add_argument(
        "--xinge",
        type=str,
        default=None,
        help="目标信鸽应用目录路径，或目标子流程 .py 文件路径",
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
        help="配合 --find 使用：信鸽根目录或 Xinge/project 目录（省略时自动探测默认路径）",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=8,
        help="配合 --find 使用：最多返回的信鸽应用条数（默认 8）",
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
        report = probe_xinge_environment(args.xinge)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(_render_markdown(report))
        return 0
    except Exception as exc:
        sys.stderr.write(f"信鸽环境探查失败：{exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
