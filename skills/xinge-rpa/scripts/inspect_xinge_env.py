#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""信鸽 RPA 目标环境轻量级探针工具。

仅使用 Python 3.8+ 标准库，毫秒级探查目标信鸽工程上下文：
1. 兼容传入目标信鸽应用目录或目标 `.py` 文件路径（即使该文件尚未创建，自动取其父目录探查）；
2. 严格限制顶层扫描，显式跳过所有 `a*/a*` 嵌套冗余包副本；
3. 识别顶层既有业务子流程 `.py`，统计推断文件命名前缀规范（如 `p_` / `r_`、`sycm_`），标记已有 `*_temp.py`；
4. 用 `ast` 解析顶层 `start_execute.py`（若存在），提取已导入模块、已挂载 `curr_process` 流程中文 KEY 清单及 `.start(...)` 调用签名；
5. 读取顶层 `_tools.json` 与顶层 `a<数字>/_config.json`（结合顶层包源码公开函数 AST 签名补全），输出可用公共指令集摘要。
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

_FRAMEWORK_PY_FILES = {"main.py", "global_data.py", "start_execute.py", "__init__.py"}
_RE_PACK_DIR = re.compile(r"^a\d+$")
_RE_PREFIX = re.compile(r"^([a-zA-Z][a-zA-Z0-9]*_)")
_SKIP_PACK_MODULE_STEMS = {"test", "xxx1"}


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


def _inspect_business_py(py_path: Path) -> Dict[str, Any]:
    """轻量解析顶层业务子流程 `.py` 的模块说明与入口函数签名。"""
    stem = py_path.stem
    is_temp = stem.endswith("_migration_temp") or stem.endswith("_create_temp") or stem.endswith("_temp")
    info: Dict[str, Any] = {
        "filename": py_path.name,
        "stem": stem,
        "is_temp": is_temp,
        "docstring_title": "",
        "entry_functions": [],
        "has_standard_start": False,
        "pack_imports": [],
        "syntax_ok": True,
    }
    try:
        tree = _parse_ast_quiet(py_path.read_text(encoding="utf-8-sig"), filename=str(py_path))
    except Exception as exc:
        info["syntax_ok"] = False
        info["parse_error"] = str(exc)
        return info

    raw_doc = ast.get_docstring(tree) or ""
    if raw_doc:
        first_line = next((ln.strip() for ln in raw_doc.splitlines() if ln.strip()), "")
        info["docstring_title"] = first_line[:80]

    pack_imps: Set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and (
            node.name == "start" or node.name.startswith("start_")
        ):
            sig = _format_func_signature(node)
            info["entry_functions"].append(sig)
            if node.name == "start":
                info["has_standard_start"] = True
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


def _inspect_start_execute(start_exec_path: Path) -> Dict[str, Any]:
    """用 AST 解析顶层 `start_execute.py` 的导入模块、已挂载 `curr_process` 与 `.start(...)` 调用。"""
    result: Dict[str, Any] = {
        "exists": start_exec_path.is_file(),
        "imported_modules": [],
        "local_flow_modules": [],
        "mounted_processes": [],
        "flow_calls": [],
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
        "requests",
        "zbot",
        "global_data",
        "main",
        "start_execute",
    }
    stdlib_names = set(getattr(sys, "stdlib_module_names", set())) | stdlib_or_runtime

    imported_all: List[str] = []
    local_mods: List[str] = []
    local_alias_to_mod: Dict[str, str] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if alias.name not in imported_all:
                    imported_all.append(alias.name)
                if root_mod not in stdlib_names and not _RE_PACK_DIR.match(root_mod):
                    if root_mod not in local_mods:
                        local_mods.append(root_mod)
                    local_alias_to_mod[alias.asname or root_mod] = root_mod
        elif isinstance(node, ast.ImportFrom) and node.module:
            root_mod = node.module.split(".")[0]
            if node.module not in imported_all:
                imported_all.append(node.module)
            if root_mod not in stdlib_names and not _RE_PACK_DIR.match(root_mod):
                if root_mod not in local_mods:
                    local_mods.append(root_mod)
                for alias in node.names:
                    local_alias_to_mod[alias.asname or alias.name] = f"{root_mod}.{alias.name}"

    # 记录简单的静态列表变量（如 `flow_date_types = ["发货时间", "付款时间"]`），用于展开 f-string 流程 KEY
    static_lists: Dict[str, List[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if isinstance(node.value, (ast.List, ast.Tuple)):
                vals = [
                    str(e.value)
                    for e in node.value.elts
                    if isinstance(e, ast.Constant) and isinstance(e.value, (str, int))
                ]
                if vals and len(vals) == len(node.value.elts):
                    static_lists[node.targets[0].id] = vals

    # 识别 for 循环变量与静态列表的对应关系
    loop_var_values: Dict[str, List[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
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

    mounted_keys: List[Dict[str, Any]] = []
    flow_calls: List[Dict[str, Any]] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        # 提取 dete_exec_msg_sub(..., curr_process=...)
        fn_str = _short_expr(node.func)
        if fn_str.endswith("dete_exec_msg_sub"):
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
                else:
                    raw_k = _short_expr(curr_node)
                    mounted_keys.append({"line": node.lineno, "key": raw_k, "expanded_keys": [raw_k]})

        # 提取本地业务模块 `.start(...)` / `.start_*(...)` 调用
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            recv = node.func.value.id
            if recv in local_alias_to_mod:
                mod_name = local_alias_to_mod[recv]
                arg_strs = [_short_expr(a) for a in node.args] + [
                    f"{kw.arg}={_short_expr(kw.value)}" for kw in node.keywords if kw.arg
                ]
                flow_calls.append(
                    {
                        "line": node.lineno,
                        "module": mod_name,
                        "function": node.func.attr,
                        "arg_count": len(node.args) + len(node.keywords),
                        "call_signature": f"{mod_name}.{node.func.attr}({', '.join(arg_strs)})",
                    }
                )

    mounted_keys.sort(key=lambda x: x["line"])
    flow_calls.sort(key=lambda x: x["line"])
    result["imported_modules"] = imported_all
    result["local_flow_modules"] = local_mods
    result["mounted_processes"] = mounted_keys
    result["flow_calls"] = flow_calls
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
    top_py_files: List[Path] = []
    top_pack_dirs: List[Path] = []

    with os.scandir(app_dir) as it:
        for entry in sorted(it, key=lambda e: e.name):
            if entry.is_dir(follow_symlinks=False):
                if _RE_PACK_DIR.match(entry.name):
                    top_pack_dirs.append(Path(entry.path))
            elif entry.is_file():
                if entry.name in ("main.py", "global_data.py", "start_execute.py", "_tools.json"):
                    framework_files_present.append(entry.name)
                if entry.name.endswith(".py") and entry.name not in _FRAMEWORK_PY_FILES:
                    top_py_files.append(Path(entry.path))

    start_exec_info = _inspect_start_execute(app_dir / "start_execute.py")
    mounted_mod_set = set(start_exec_info.get("local_flow_modules", []))

    business_flows: List[Dict[str, Any]] = []
    temp_files: List[str] = []
    prefix_counter: collections.Counter = collections.Counter()

    for py_path in top_py_files:
        f_info = _inspect_business_py(py_path)
        f_info["is_mounted"] = f_info["stem"] in mounted_mod_set
        if f_info["is_temp"]:
            temp_files.append(py_path.name)

        # 统计业务文件命名前缀（排除无 start 函数的 test* 临时脚本）
        clean_stem = re.sub(r"_(?:migration|create)?_?temp$", "", f_info["stem"])
        is_scratch_test = clean_stem.lower().startswith("test") and not f_info["has_standard_start"]
        f_info["is_scratch_test"] = is_scratch_test

        if not is_scratch_test and (f_info["has_standard_start"] or f_info["is_mounted"] or f_info["is_temp"]):
            m = _RE_PREFIX.match(clean_stem)
            if m:
                prefix_counter[m.group(1)] += 1

        business_flows.append(f_info)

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
                "name": tmeta.get("name") or (cfg_items[0]["name"] if cfg_items else pname),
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
                    "name": tmeta.get("name", pname),
                    "current_version": tmeta.get("currentVersion"),
                    "latest_version": tmeta.get("latestVersion"),
                    "local_dir_present": False,
                    "config_json_present": False,
                    "config_entries": [],
                    "module_signatures": {},
                }
            )

    inferred_prefixes = [k for k, _ in prefix_counter.most_common()]
    recommended_prefix = inferred_prefixes[0] if inferred_prefixes else "flow_"
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

    return {
        "app_dir": str(app_dir),
        "target_py_file": str(target_py) if target_py else None,
        "target_py_exists": target_py.exists() if target_py else None,
        "elapsed_ms": elapsed_ms,
        "framework_files_present": framework_files_present,
        "scaffold_initialized": all(
            f in framework_files_present for f in ("main.py", "global_data.py", "start_execute.py")
        ),
        "naming_convention": {
            "prefix_counts": dict(prefix_counter),
            "inferred_prefixes": inferred_prefixes,
            "recommended_migration_temp": f"{recommended_prefix}<english_semantic>_migration_temp.py",
            "recommended_create_temp": f"{recommended_prefix}<english_semantic>_create_temp.py",
        },
        "existing_temp_files": temp_files,
        "business_flows": business_flows,
        "start_execute": start_exec_info,
        "skipped_nested_pack_dirs": all_skipped_nested,
        "public_packs": packs_report,
    }


def _render_markdown(data: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append(f"# 信鸽目标环境探查报告 (`{Path(data['app_dir']).name}`)")
    lines.append("")
    lines.append("## 1. 目录与入口骨架状态")
    lines.append(f"- **应用根目录**：`{data['app_dir']}`（探查耗时：`{data['elapsed_ms']} ms`）")
    if data["target_py_file"]:
        status_str = "已存在（将直接覆写/更新该文件）" if data["target_py_exists"] else "尚未创建（将按该指定路径新建）"
        lines.append(f"- **指定目标 `.py` 文件**：`{data['target_py_file']}`（{status_str}）")
    lines.append(
        f"- **框架入口文件**：`{', '.join(data['framework_files_present']) or '无'}`"
        f"（骨架完整度：`{'已初始化' if data['scaffold_initialized'] else '未完整初始化'}`）"
    )
    if data["skipped_nested_pack_dirs"]:
        lines.append(
            f"- **已显式跳过的嵌套冗余包副本 (`a*/a*`)**：共 **{len(data['skipped_nested_pack_dirs'])}** 个"
            f"（{', '.join(f'`{d}`' for d in data['skipped_nested_pack_dirs'])}）"
        )
    lines.append("")

    nc = data["naming_convention"]
    lines.append("## 2. 顶层业务子流程与命名前缀规范")
    if nc["prefix_counts"]:
        stat_str = ", ".join(f"`{k}` ({v} 个)" for k, v in nc["prefix_counts"].items())
        lines.append(f"- **既有命名前缀统计**：{stat_str}")
    else:
        lines.append("- **既有命名前缀统计**：暂无既有业务子流程前缀，建议按平台/业务模块语义命名（如 `r_` 报表、`p_` 单据、`sycm_` 生意参谋）")
    lines.append(
        f"- **未指定文件名时的默认落盘建议**：迁移用 `{nc['recommended_migration_temp']}`，新建用 `{nc['recommended_create_temp']}`"
    )
    if data["existing_temp_files"]:
        lines.append(
            f"- **[提醒] 已存在的临时子流程文件 (`*_temp.py`)**：{', '.join(f'`{f}`' for f in data['existing_temp_files'])}"
        )

    if data["business_flows"]:
        lines.append("- **顶层子流程/脚本清单**：")
        for bf in data["business_flows"]:
            tags: List[str] = []
            if bf["is_mounted"]:
                tags.append("已挂载")
            elif bf["is_temp"]:
                tags.append("临时待单测")
            elif bf["is_scratch_test"]:
                tags.append("本地测试脚本")
            else:
                tags.append("未挂载")
            sigs = ", ".join(f"`{s}`" for s in bf["entry_functions"]) or "无 `start` 入口"
            title_part = f" — {bf['docstring_title']}" if bf["docstring_title"] else ""
            lines.append(f"  - `{bf['filename']}` [{', '.join(tags)}]{title_part} | 入口: {sigs}")
    else:
        lines.append("- **顶层子流程/脚本清单**：当前目录暂无业务子流程 `.py`。")
    lines.append("")

    se = data["start_execute"]
    lines.append("## 3. `start_execute.py` 调度挂载现状（只读参考，严禁自动修改）")
    if not se["exists"]:
        lines.append("- 当前目录不存在 `start_execute.py`。")
    elif se.get("parse_error"):
        lines.append(f"- [ERROR] `start_execute.py` 语法解析失败：{se['parse_error']}")
    else:
        lines.append(
            f"- **已导入本地业务模块**：{', '.join(f'`{m}`' for m in se['local_flow_modules']) or '无'}"
        )
        if se["mounted_processes"]:
            lines.append("- **已注册 `curr_process` 流程中文 KEY 清单（注意防重名）**：")
            for mp in se["mounted_processes"]:
                if len(mp["expanded_keys"]) > 1 or mp["expanded_keys"][0] != mp["key"]:
                    exp_str = ", ".join(f"`{k}`" for k in mp["expanded_keys"])
                    lines.append(f"  - [L{mp['line']}] `{mp['key']}` → 展开为：{exp_str}")
                else:
                    lines.append(f"  - [L{mp['line']}] `{mp['key']}`")
        else:
            lines.append("- **已注册 `curr_process` 流程中文 KEY**：无")

        if se["flow_calls"]:
            lines.append("- **子流程调用签名**：")
            for fc in se["flow_calls"]:
                lines.append(f"  - [L{fc['line']}] `{fc['call_signature']}`（共 {fc['arg_count']} 个实参）")
    lines.append("")

    lines.append("## 4. 已安装的公共指令集 (`_tools.json` & 顶层 `a*`)")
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
