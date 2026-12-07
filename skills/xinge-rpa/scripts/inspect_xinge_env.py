#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""信鸽 RPA 目标环境轻量级探针工具（v2.0）。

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
_SKIP_LOCAL_SUBDIRS = {"__pycache__", "logs", "log", "resources", "resource", ".git", ".idea", ".vscode", "data", "output", "tmp", "temp"}
_FLOW_ENTRY_FUNC_NAMES = {"start", "collect"}

_KNOWN_PUBLIC_PACK_NAMES: Dict[str, str] = {
    "a8499646584401379328": "纵道基础工具指令集",
    "a8509353705923231744": "纵道基础流程指令集",
    "a8509782927837839360": "纵道登录扩展指令集",
    "a8728973842398773248": "抖音流程指令集",
    "a8536964372896784384": "纵道淘宝流程指令集",
    "a8744590730164502528": "拼多多流程指令集",
}


def _is_flow_entry_name(fn_name: str) -> bool:
    return fn_name in _FLOW_ENTRY_FUNC_NAMES or fn_name.startswith("start_")


def _first_doc_line(doc: Optional[str], max_len: int = 80) -> str:
    if not doc:
        return ""
    line = next((ln.strip() for ln in doc.splitlines() if ln.strip()), "")
    return line[:max_len]


def _count_logging_calls(tree: ast.AST, counter: collections.Counter) -> None:
    """统计 AST 中的主流日志调用风格（`GLV_LOG.p().info` vs `zbot.log.info` vs `logger`）。"""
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
            if recv_str in ("zbot.log", "log"):
                counter["zbot.log"] += 1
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
                info["public_functions"].append({"name": node.name, "signature": sig, "doc": fn_doc})
            continue

        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            cls_doc = _first_doc_line(ast.get_docstring(node) or prev_top_str)
            prev_top_str = ""
            methods = [
                f"{node.name}.{_format_func_signature(m)}"
                for m in node.body
                if isinstance(m, ast.FunctionDef) and not m.name.startswith("_")
            ]
            sig_repr = ", ".join(methods[:5]) if methods else f"class {node.name}"
            info["public_functions"].append({"name": node.name, "signature": sig_repr, "doc": cls_doc})
            continue

        prev_top_str = ""
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            cname = node.targets[0].id
            if cname.isupper() and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                info["exported_constants"][cname] = node.value.value
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if _RE_PACK_DIR.match(alias.name.split(".")[0]):
                    pack_imps.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            if _RE_PACK_DIR.match(node.module.split(".")[0]):
                for alias in node.names:
                    pack_imps.add(f"{node.module}.{alias.name}")

    info["pack_imports"] = sorted(pack_imps)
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

    # 记录简单的静态列表变量与静态元组表（兼容 f-string 展开及 `reports = [('账户报表-实时', ...)]` 表格驱动调度）
    static_lists: Dict[str, List[str]] = {}
    tuple_table_first_keys: Dict[str, List[Tuple[int, str]]] = {}
    static_str_vars: Dict[str, str] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            vname = node.targets[0].id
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
                    static_lists[vname] = vals
                else:
                    t_keys: List[Tuple[int, str]] = []
                    for elt in rhs.elts:
                        if (
                            isinstance(elt, (ast.Tuple, ast.List))
                            and elt.elts
                            and isinstance(elt.elts[0], ast.Constant)
                            and isinstance(elt.elts[0].value, str)
                        ):
                            t_keys.append((getattr(elt, "lineno", node.lineno), elt.elts[0].value))
                    if t_keys:
                        tuple_table_first_keys[vname] = t_keys

    # 识别 for 循环变量与静态列表的对应关系
    loop_var_values: Dict[str, List[str]] = {}
    iterated_tuple_tables: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.For):
            if isinstance(node.target, ast.Name):
                if isinstance(node.iter, ast.Name) and node.iter.id in static_lists:
                    loop_var_values[node.target.id] = static_lists[node.iter.id]
                elif isinstance(node.iter, (ast.List, ast.Tuple)):
                    vals = [
                        str(e.value)
                        for e in node.iter.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, (str, int))
                    ]
                    if vals:
                        loop_var_values[node.target.id] = vals
            elif isinstance(node.target, ast.Tuple) and isinstance(node.iter, ast.Name):
                if node.iter.id in tuple_table_first_keys:
                    iterated_tuple_tables.add(node.iter.id)

    mounted_keys: List[Dict[str, Any]] = []
    flow_calls: List[Dict[str, Any]] = []
    helper_calls: List[Dict[str, Any]] = []
    dispatched_set: Set[str] = set()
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
                    expanded = _expand_fstring_keys(curr_node, loop_var_values)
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

        # 提取本地模块调用，区分业务流程入口（start / start_* / collect）与辅助工具调用
        call_pair: Optional[Tuple[str, str]] = None
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            recv = node.func.value.id
            if recv in mod_alias_to_root:
                call_pair = (mod_alias_to_root[recv], node.func.attr)
        elif isinstance(node.func, ast.Name) and node.func.id in func_alias_to_pair:
            call_pair = func_alias_to_pair[node.func.id]

        if call_pair is not None:
            mod_name, fn_attr = call_pair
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
            if _is_flow_entry_name(fn_attr):
                dispatched_set.add(mod_name)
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
        }

    result["imported_modules"] = imported_all
    result["local_flow_modules"] = dispatched_list
    result["dispatched_flow_modules"] = dispatched_list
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

    business_flows: List[Dict[str, Any]] = []
    reusable_tool_modules: List[Dict[str, Any]] = []
    scratch_test_scripts: List[str] = []
    temp_files: List[str] = []
    prefix_counter: collections.Counter = collections.Counter()

    for m_info in inspected_top_modules:
        stem = m_info["stem"]
        is_mounted = stem in dispatched_mod_set
        m_info["is_mounted"] = is_mounted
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

    # 归纳工程主流日志调用规范
    if log_counter:
        dom_log = log_counter.most_common(1)[0][0]
        if dom_log == "GLV_LOG.p()":
            rec_logger = "GLV_LOG.p().info(...) / .warn(...) / .error(...)（`from zbot.by import GLV_LOG` 或 `from global_data import GLV_LOG`）"
        elif dom_log == "zbot.log":
            rec_logger = "zbot.log.info(...) / .warning(...) / .error(...)（`import zbot.log`）"
        else:
            rec_logger = "logging.getLogger(__name__).info(...)"
    else:
        dom_log = "GLV_LOG.p()"
        rec_logger = "GLV_LOG.p().info(...) 或 zbot.log.info(...)"

    logging_convention = {
        "counts": dict(log_counter),
        "dominant_style": dom_log,
        "recommended_usage": rec_logger,
    }

    inferred_prefixes = [k for k, _ in prefix_counter.most_common()]
    recommended_prefix = inferred_prefixes[0] if inferred_prefixes else "flow_"
    is_blank_new_app = len(business_flows) == 0
    has_base_flow_pack = any(p["pack_id"] == "a8509353705923231744" for p in packs_report)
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
        "naming_convention": {
            "prefix_counts": dict(prefix_counter),
            "inferred_prefixes": inferred_prefixes,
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
        f"- **未指定文件名时的默认落盘建议**：迁移用 `{nc['recommended_migration_temp']}`，新建用 `{nc['recommended_create_temp']}`"
    )
    ec = se.get("entry_convention") or {}
    if ec:
        lines.append(
            f"- **当前工程子流程入口契约（动态适配，切勿盲目写死 5 参数）**：主流入口函数 `{ec['dominant_entry_function']}`，"
            f"传参方式 `{ec['call_style']}`，主流实参数 `{ec['dominant_arg_count']}` 个（分布: `{ec['arg_count_distribution']}`），"
            f"调度示例：`{ec['sample_dispatch_call']}`"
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
                "请在输出 Plan 确认单时主动附带一行询问用户：是否需要基于 `<CORE_DIR>/templates/app_scaffold/` 一并初始化四层应用入口骨架，并提醒在信鸽 IDE 引入基础流程指令集。"
            )
    lines.append("")

    lines.append("## 3. 本地可复用工具与加签模块（优先直接 `import` 复用，严禁重复造 `*_utils.py`）")
    if not data.get("reusable_tool_modules"):
        lines.append("- 当前工程顶层无独立本地工具/加签模块（请优先使用下方顶层 `a*` 公共指令集与 `zbot` 原生 API）。")
    else:
        for tm in data["reusable_tool_modules"]:
            title_str = f" —— {tm['docstring_title']}" if tm["docstring_title"] else ""
            lines.append(f"- **`import {tm['module_import']}`** (`{tm['filename']}`){title_str}")
            if tm["public_functions"]:
                for fn_item in tm["public_functions"]:
                    doc_part = f" — {fn_item['doc']}" if fn_item["doc"] else ""
                    lines.append(f"  - `{fn_item['signature']}`{doc_part}")
            else:
                lines.append("  - （常量/内部封装模块，无顶层公开函数）")
    lines.append("")

    lines.append("## 4. `start_execute.py` 调度挂载现状（只读参考，严禁自动修改）")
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
            lines.append("- **已注册流程中文 KEY 清单（注意防重名）**：")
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


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="轻量探查目标信鸽 RPA 工程目录结构、命名前缀、已挂载流程与顶层 a* 指令集签名。"
    )
    parser.add_argument(
        "--xinge",
        type=str,
        required=True,
        help="目标信鸽应用目录路径，或目标子流程 .py 文件路径",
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
