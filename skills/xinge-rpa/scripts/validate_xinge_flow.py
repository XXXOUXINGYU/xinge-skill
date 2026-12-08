#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""信鸽 RPA 双模式静态合规校验器（v2.0：`file` 单文件自检 + `project` 投产前全链路审计）。

仅使用 Python 3.8+ 标准库：
- `--mode file`：供 AI 生成或迁移单个子流程 `.py` 后静默自检语法、禁留 `xbot` 与嵌套 `a*.a*` 导入、
  动态适配目标工程 `start_execute.py` 的多参入口契约（5/6/7/9/11 参及 `start`/`collect`）、模块顶层未保护执行调用、
  `page.download` 拼写错误拦截（信鸽原生为 `page.downlaod`）、单次调用 `_私有函数` 过度拆分告警、`'RPA日期'` 前导单引号、
  HTTP `timeout`、网页 `.open()`/`.close()` 配对、敏感凭证/写死时间戳残留及 `if __name__ == '__main__':` 保护块。
- `--mode project`：供 `xinge-check` 投产前审计整个信鸽应用目录，自动跳过 `_lib.py`，精确区分业务子流程与本地可复用工具模块
  （如 `dy_sign.py`、`douyin_utils.py`、`jzt_http.py`、`taobao_utils/`），并专项审计 `start_execute.py` 的本地模块存在性、
  `_temp` 误挂载、子流程实参与形参精确绑定匹配、`dete_exec_msg_sub`/`deter_exe_msg` 与 `save_msg` 幂等闭环及未清理临时文件提醒。

退出码约定：存在任何 `[ERROR]` 时返回 `1`；仅存在 `[WARN]` 或全部通过时返回 `0`。
"""

import argparse
import ast
import json
import os
import re
import sys
import warnings
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

_FRAMEWORK_PY_FILES = {"main.py", "global_data.py", "start_execute.py", "__init__.py", "_lib.py"}
_SKIP_LOCAL_SUBDIRS = {"__pycache__", "logs", "log", "resources", "resource", ".git", ".idea", ".vscode", "data", "output", "tmp", "temp"}
_FLOW_ENTRY_NAMES = {"start", "collect"}
_RE_NESTED_PACK = re.compile(r"(?:^|\.)a\d+\.a\d+(?:\.|$)")
_RE_PACK_ROOT = re.compile(r"^a\d+$")
_RE_REAL_BASE65 = re.compile(r"BASE65:[A-Za-z0-9+/=_-]{24,}")
_RE_HARDCODED_TS = re.compile(r"(?:^|[?&])ts___=(\d{10,13})(?=$|&)")
_RE_HARDCODED_CO_ID = re.compile(r"(?:^|[?&])(?:owner_co_id|authorize_co_id)=(\d{5,})(?=$|&)")

# 允许出现在模块顶层赋值语句右侧的纯包装器/常量值构造调用（无业务执行副作用）
_SAFE_TOPLEVEL_INIT_CALLS = {
    "zweb",
    "zbot.zweb.zweb",
    "zwin",
    "zbot.win.zwin",
    "re.compile",
    "compile",
    "logging.getLogger",
    "getLogger",
    "Path",
    "pathlib.Path",
    "PurePath",
    "PurePosixPath",
    "PureWindowsPath",
    "json.dumps",
    "json.loads",
    "namedtuple",
    "collections.namedtuple",
    "defaultdict",
    "collections.defaultdict",
    "OrderedDict",
    "collections.OrderedDict",
    "Counter",
    "collections.Counter",
    "deque",
    "collections.deque",
    "dataclass",
    "dataclasses.dataclass",
    "field",
    "dataclasses.field",
    "timezone",
    "datetime.timezone",
    "timedelta",
    "datetime.timedelta",
    "date",
    "datetime.date",
    "time",
    "datetime.time",
    "datetime",
    "datetime.datetime",
    "Decimal",
    "decimal.Decimal",
    "Lock",
    "RLock",
    "Semaphore",
    "Event",
    "threading.Lock",
    "threading.RLock",
    "threading.Semaphore",
    "threading.Event",
    "frozenset",
    "set",
    "tuple",
    "dict",
    "list",
    "str",
    "int",
    "float",
    "bool",
    "bytes",
    "os.path.dirname",
    "os.path.abspath",
    "os.path.join",
    "os.path.realpath",
    "os.path.expanduser",
    "os.getenv",
    "os.environ.get",
}

_SAFE_CHAINED_VALUE_METHODS = {
    "resolve",
    "expanduser",
    "absolute",
    "with_name",
    "with_suffix",
    "joinpath",
    "strip",
    "lstrip",
    "rstrip",
    "split",
    "replace",
    "lower",
    "upper",
    "format",
    "encode",
    "decode",
    "copy",
    "get",
}

# 非浏览器对象的 `.open(...)` 接收者白名单，避免把文件/压缩包打开误判为网页打开
_NON_BROWSER_OPEN_RECEIVERS = {
    "io",
    "os",
    "codecs",
    "gzip",
    "bz2",
    "lzma",
    "zipfile",
    "tarfile",
    "Path",
    "pathlib",
    "urllib",
    "urllib.request",
}

_REQUESTS_HTTP_METHODS = {"get", "post", "put", "delete", "head", "patch", "request"}

_STDLIB_AND_COMMON_DEPS = {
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
    "functools",
    "itertools",
    "copy",
    "hashlib",
    "base64",
    "hmac",
    "uuid",
    "csv",
    "io",
    "shutil",
    "tempfile",
    "logging",
    "decimal",
    "html",
    "xml",
    "dataclasses",
    "enum",
    "abc",
    "contextlib",
    "threading",
    "multiprocessing",
    "subprocess",
    "socket",
    "ssl",
    "http",
    "email",
    "imaplib",
    "poplib",
    "smtplib",
    "zipfile",
    "tarfile",
    "gzip",
    "zlib",
    "sqlite3",
    "unittest",
    "argparse",
    "difflib",
    # 常见第三方与信鸽运行时包
    "requests",
    "urllib3",
    "openpyxl",
    "pandas",
    "numpy",
    "xlrd",
    "xlwt",
    "pymysql",
    "mysql",
    "psycopg2",
    "oracledb",
    "cx_Oracle",
    "Crypto",
    "Cryptodome",
    "cryptography",
    "PIL",
    "cv2",
    "bs4",
    "lxml",
    "httpx",
    "aiohttp",
    "zbot",
    "global_data",
    "main",
    "start_execute",
}


@dataclass
class Diagnostic:
    """单条静态检查结果。"""

    level: str  # "ERROR" | "WARN"
    code: str
    file: str
    line: int
    message: str


def _parse_ast_quiet(source: str, filename: str) -> ast.Module:
    """静默解析 Python AST，屏蔽历史样本代码中的反斜杠 SyntaxWarning 控制台噪音。"""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(source, filename=filename)


def _unwrap_slice(slice_node: ast.AST) -> ast.AST:
    """兼容 Python 3.8 `ast.Index` 与 Python 3.9+ 直接节点下标。"""
    index_cls = getattr(ast, "Index", None)
    if index_cls is not None and isinstance(slice_node, index_cls):
        return slice_node.value  # type: ignore[attr-defined]
    return slice_node


def _get_dotted_name(node: ast.AST) -> str:
    parts: List[str] = []
    curr = node
    while isinstance(curr, ast.Attribute):
        parts.append(curr.attr)
        curr = curr.value
    if isinstance(curr, ast.Name):
        parts.append(curr.id)
        return ".".join(reversed(parts))
    return ""


def _short_expr(node: Optional[ast.AST], max_len: int = 100) -> str:
    if node is None:
        return ""
    if hasattr(ast, "unparse"):
        try:
            s = " ".join(ast.unparse(node).split())
            return s if len(s) <= max_len else s[: max_len - 3] + "..."
        except Exception:
            pass
    if isinstance(node, ast.Constant):
        return repr(node.value)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_short_expr(node.value)}.{node.attr}"
    return ast.dump(node)[:max_len]


def _is_main_guard(stmt: ast.AST) -> bool:
    """判断 `if` 语句是否为标准 `if __name__ == '__main__':` 保护块。"""
    if not isinstance(stmt, ast.If):
        return False
    test = stmt.test
    if not isinstance(test, ast.Compare) or len(test.ops) != 1 or len(test.comparators) != 1:
        return False
    if not isinstance(test.ops[0], ast.Eq):
        return False
    left, right = test.left, test.comparators[0]
    if (
        isinstance(left, ast.Name)
        and left.id == "__name__"
        and isinstance(right, ast.Constant)
        and right.value == "__main__"
    ):
        return True
    if (
        isinstance(right, ast.Name)
        and right.id == "__name__"
        and isinstance(left, ast.Constant)
        and left.value == "__main__"
    ):
        return True
    return False


def _collect_docstring_const_ids(tree: ast.AST) -> Set[int]:
    """收集模块、类、函数首条 docstring 字符串常量的对象 `id`，避免把文档说明误报为硬编码。"""
    doc_ids: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.body and isinstance(node.body[0], ast.Expr):
                val = node.body[0].value
                if isinstance(val, ast.Constant) and isinstance(val.value, str):
                    doc_ids.add(id(val))
    return doc_ids


def _is_flow_entry_func_name(name: str) -> bool:
    return name in _FLOW_ENTRY_NAMES or name.startswith("start_")


def _expr_starts_with_single_quote(node: ast.AST, quoted_vars: Set[str]) -> bool:
    """检查 `'RPA日期'` 的值表达式是否以英文单引号 `'` 开头。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.startswith("'")

    if isinstance(node, ast.JoinedStr):
        if not node.values:
            return False
        first = node.values[0]
        return isinstance(first, ast.Constant) and isinstance(first.value, str) and first.value.startswith("'")

    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        curr: ast.AST = node
        while isinstance(curr, ast.BinOp) and isinstance(curr.op, ast.Add):
            curr = curr.left
        return _expr_starts_with_single_quote(curr, quoted_vars)

    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return _expr_starts_with_single_quote(node.left, quoted_vars)

    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        return _expr_starts_with_single_quote(node.func.value, quoted_vars)

    if isinstance(node, ast.IfExp):
        return _expr_starts_with_single_quote(node.body, quoted_vars) and _expr_starts_with_single_quote(
            node.orelse, quoted_vars
        )

    if isinstance(node, ast.Name):
        return node.id in quoted_vars

    return False


def _expr_is_exempt_rpa_date(node: ast.AST) -> bool:
    """判断 `'RPA日期'` 是否为空字符串 `''` 或含区间分隔符 `~` / `至` 的非单日期文本（此类值不会被 Excel 误转为日期序列值）。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value == "" or ("~" in node.value) or ("至" in node.value)
    if isinstance(node, ast.JoinedStr):
        for part in node.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                if "~" in part.value or "至" in part.value:
                    return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        for sub in ast.walk(node):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                if "~" in sub.value or "至" in sub.value:
                    return True
    if isinstance(node, ast.IfExp):
        return _expr_is_exempt_rpa_date(node.body) and _expr_is_exempt_rpa_date(node.orelse)
    return False


def _find_unsafe_calls_in_expr(expr: ast.AST) -> List[ast.Call]:
    """检查顶层赋值表达式中是否包含非白名单的执行性函数调用。"""
    unsafe: List[ast.Call] = []

    def _walk(n: ast.AST) -> None:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return
        if isinstance(n, ast.Call):
            fn_name = _get_dotted_name(n.func)
            if fn_name in _SAFE_TOPLEVEL_INIT_CALLS:
                for arg in n.args:
                    _walk(arg)
                for kw in n.keywords:
                    _walk(kw.value)
                return
            if isinstance(n.func, ast.Attribute) and n.func.attr in _SAFE_CHAINED_VALUE_METHODS:
                recv_unsafe = _find_unsafe_calls_in_expr(n.func.value)
                if not recv_unsafe:
                    for arg in n.args:
                        _walk(arg)
                    for kw in n.keywords:
                        _walk(kw.value)
                    return
            unsafe.append(n)
            return
        for child in ast.iter_child_nodes(n):
            _walk(child)

    _walk(expr)
    return unsafe


def _check_min_flow_entry_params(fn: ast.FunctionDef, min_params: int = 5) -> Tuple[bool, str]:
    """无 `start_execute.py` 上下文时的保底入口参数校验：至少能够接收 5 个核心业务参数（兼容 5/6/7/9/11 多参形态）。"""
    posonly = list(getattr(fn.args, "posonlyargs", []))
    normal = list(fn.args.args)
    kwonly = list(fn.args.kwonlyargs)
    total_declared = len(posonly) + len(normal) + len(kwonly)
    has_vararg = fn.args.vararg is not None
    has_kwarg = fn.args.kwarg is not None

    if total_declared < min_params and not has_vararg and not has_kwarg:
        return (
            False,
            f"`def {fn.name}(...)` 仅声明了 {total_declared} 个参数（信鸽子流程至少需接收 5 个基础调度参数，如 `start_date, end_date, account, shop_name, flow_name` 等）",
        )
    return True, ""


def _extract_project_dispatch_calls(start_exec_path: Path) -> Tuple[Dict[str, List[Tuple[str, ast.Call]]], List[Tuple[str, ast.Call]]]:
    """轻量读取同目录 `start_execute.py` 中的业务子流程调度调用，供动态校验入口函数契约使用。"""
    by_mod: Dict[str, List[Tuple[str, ast.Call]]] = {}
    all_calls: List[Tuple[str, ast.Call]] = []
    if not start_exec_path.is_file():
        return by_mod, all_calls
    try:
        tree = _parse_ast_quiet(start_exec_path.read_text(encoding="utf-8-sig"), filename=str(start_exec_path))
    except Exception:
        return by_mod, all_calls

    stdlib_set = set(getattr(sys, "stdlib_module_names", set())) | _STDLIB_AND_COMMON_DEPS
    mod_aliases: Dict[str, str] = {}
    func_aliases: Dict[str, Tuple[str, str]] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                rmod = alias.name.split(".")[0]
                if rmod not in stdlib_set and not _RE_PACK_ROOT.match(rmod):
                    mod_aliases[alias.asname or rmod] = rmod
        elif isinstance(node, ast.ImportFrom) and node.module:
            rmod = node.module.split(".")[0]
            if rmod not in stdlib_set and not _RE_PACK_ROOT.match(rmod):
                for alias in node.names:
                    func_aliases[alias.asname or alias.name] = (rmod, alias.name)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        pair: Optional[Tuple[str, str]] = None
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            recv = node.func.value.id
            if recv in mod_aliases:
                pair = (mod_aliases[recv], node.func.attr)
        elif isinstance(node.func, ast.Name) and node.func.id in func_aliases:
            pair = func_aliases[node.func.id]

        if pair and _is_flow_entry_func_name(pair[1]):
            by_mod.setdefault(pair[0], []).append((pair[1], node))
            all_calls.append((pair[1], node))

    return by_mod, all_calls


def _validate_call_against_funcdef(
    call: ast.Call, fn: ast.FunctionDef
) -> Tuple[bool, str]:
    """精确模拟 Python 参数绑定，检查 `start_execute.py` 调用实参与目标 `def` 签名是否对齐。"""
    posonly = [a.arg for a in getattr(fn.args, "posonlyargs", [])]
    normal = [a.arg for a in fn.args.args]
    all_pos = posonly + normal
    defaults = list(fn.args.defaults)
    num_req_pos = len(all_pos) - len(defaults)
    has_vararg = fn.args.vararg is not None
    has_kwarg = fn.args.kwarg is not None
    kwonly = [a.arg for a in fn.args.kwonlyargs]
    kwonly_req = {
        a.arg for a, d in zip(fn.args.kwonlyargs, fn.args.kw_defaults) if d is None
    }

    has_star_args = any( isinstance(a, ast.Starred) for a in call.args )
    has_dstar_kwargs = any( kw.arg is None for kw in call.keywords )
    if has_star_args or has_dstar_kwargs:
        return True, ""

    num_call_pos = len(call.args)
    if num_call_pos > len(all_pos) and not has_vararg:
        return (
            False,
            f"传入了 {num_call_pos} 个位置参数，但目标函数 `{fn.name}` 最多接受 {len(all_pos)} 个",
        )

    bound_params: Set[str] = set(all_pos[: min(num_call_pos, len(all_pos))])

    for kw in call.keywords:
        kname = kw.arg or ""
        if kname in posonly and not has_kwarg:
            return False, f"参数 `{kname}` 为仅位置参数，不能按关键字传入"
        if kname in bound_params:
            return False, f"参数 `{kname}` 被重复传值"
        if kname in normal or kname in kwonly:
            bound_params.add(kname)
        elif not has_kwarg:
            return False, f"传入了目标函数 `{fn.name}` 未定义的关键字参数 `{kname}`"

    missing_pos = [p for p in all_pos[:num_req_pos] if p not in bound_params]
    missing_kw = [p for p in kwonly_req if p not in bound_params]
    missing_all = missing_pos + missing_kw
    if missing_all:
        return (
            False,
            f"缺少必填参数 {missing_all}（实参共 {num_call_pos + len(call.keywords)} 个）",
        )
    return True, ""


def validate_single_flow_file(
    file_path: Path,
    role: str = "flow",
    expected_calls: Optional[List[Tuple[str, ast.Call]]] = None,
    enforce_rpa_date_error: bool = True,
    check_helper_bloat: bool = True,
) -> List[Diagnostic]:
    """对单个信鸽 `.py` 文件执行静态合规检查（支持 `role='flow'` 业务子流程与 `role='utility'` 本地工具模块）。"""
    diags: List[Diagnostic] = []
    f_label = str(file_path)

    if not file_path.is_file():
        diags.append(
            Diagnostic("ERROR", "FILE_NOT_FOUND", f_label, 1, f"目标文件不存在：{file_path}")
        )
        return diags

    if file_path.name == "_lib.py":
        # _lib.py 为信鸽 pip 依赖声明清单文本，不按 Python 源码校验
        return diags

    try:
        source = file_path.read_text(encoding="utf-8-sig")
    except Exception as exc:
        diags.append(
            Diagnostic("ERROR", "READ_ERROR", f_label, 1, f"文件读取失败：{exc}")
        )
        return diags

    # 1. AST 语法检查
    try:
        tree = _parse_ast_quiet(source, filename=f_label)
    except SyntaxError as exc:
        diags.append(
            Diagnostic(
                "ERROR",
                "SYNTAX_ERROR",
                f_label,
                exc.lineno or 1,
                f"Python 语法错误：{exc.msg}",
            )
        )
        return diags

    doc_const_ids = _collect_docstring_const_ids(tree)

    # 2. 导入检查：禁留 xbot / xbot_visual / xbot_extensions 与嵌套 a*.a*，同时收集 Session / zweb page 变量
    session_vars: Set[str] = set()
    zweb_vars: Set[str] = {"web"}
    zweb_page_vars: Set[str] = {"page", "web_page", "webpage", "browser_page"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name
                root_mod = mod.split(".")[0]
                if root_mod in ("xbot", "xbot_visual", "xbot_extensions"):
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "YINGDAO_IMPORT_RESIDUE",
                            f_label,
                            node.lineno,
                            f"残留影刀专属模块导入 `import {mod}`，请替换为 `zbot` 或标准库/公共指令集",
                        )
                    )
                if _RE_NESTED_PACK.search(mod):
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "NESTED_PACK_IMPORT",
                            f_label,
                            node.lineno,
                            f"禁止导入嵌套冗余指令包路径 `{mod}`，请直接从顶层 `a<数字>` 包导入",
                        )
                    )
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root_mod = mod.split(".")[0] if mod else ""
            imported_names = [a.name for a in node.names]
            if (
                root_mod in ("xbot", "xbot_visual", "xbot_extensions")
                or (node.level > 0 and (mod == "package" or "package" in imported_names))
            ):
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "YINGDAO_IMPORT_RESIDUE",
                        f_label,
                        node.lineno,
                        f"残留影刀专属导入 `from {'.' * node.level}{mod} import {', '.join(imported_names)}`",
                    )
                )
            if _RE_NESTED_PACK.search(mod):
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "NESTED_PACK_IMPORT",
                        f_label,
                        node.lineno,
                        f"禁止导入嵌套冗余指令包路径 `from {mod} import ...`，请直接从顶层 `a<数字>` 包导入",
                    )
                )
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            rhs_fn = _get_dotted_name(node.value.func)
            if rhs_fn == "requests.Session":
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        session_vars.add(t.id)
            elif rhs_fn in ("zweb", "zbot.zweb.zweb"):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        zweb_vars.add(t.id)
            elif isinstance(node.value.func, ast.Attribute) and node.value.func.attr in (
                "get_current_page",
                "open",
                "get_page",
            ):
                recv_n = _get_dotted_name(node.value.func.value)
                if recv_n in zweb_vars or (
                    isinstance(node.value.func.value, ast.Call)
                    and _get_dotted_name(node.value.func.value.func) in ("zweb", "zbot.zweb.zweb")
                ):
                    for t in node.targets:
                        if isinstance(t, ast.Name):
                            zweb_page_vars.add(t.id)

    # 检查未导入但残留的 xbot_visual 引用
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in ("xbot_visual", "xbot_extensions"):
            diags.append(
                Diagnostic(
                    "ERROR",
                    "YINGDAO_SYMBOL_RESIDUE",
                    f_label,
                    node.lineno,
                    f"代码中残留未清理的影刀标识符 `{node.id}`",
                )
            )

    # 3. 顶层结构、入口函数动态契约、私有函数/顶层常量过度拆分、返回值与未保护顶层调用检查
    top_func_defs: Dict[str, ast.FunctionDef] = {}
    flow_entry_defs: Dict[str, ast.FunctionDef] = {}
    private_helper_defs: Dict[str, ast.FunctionDef] = {}
    top_scalar_consts: Dict[str, int] = {}
    has_main_guard = False

    for idx, stmt in enumerate(tree.body):
        if idx == 0 and isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        # 允许顶层多行字符串注释块（部分历史源码用三引号写函数前置注释）
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        if isinstance(stmt, (ast.Import, ast.ImportFrom, ast.Pass)):
            continue
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if isinstance(stmt, ast.FunctionDef):
                top_func_defs[stmt.name] = stmt
                if _is_flow_entry_func_name(stmt.name):
                    flow_entry_defs[stmt.name] = stmt
                elif stmt.name.startswith("_") and not stmt.name.startswith("__"):
                    private_helper_defs[stmt.name] = stmt
            continue
        if isinstance(stmt, ast.ClassDef):
            continue
        if _is_main_guard(stmt):
            has_main_guard = True
            continue
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            val = stmt.value
            if val is None:
                continue
            # 收集模块顶层短标量全大写常量（豁免超长 schema 字典/百列配置）
            assign_targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if len(assign_targets) == 1 and isinstance(assign_targets[0], ast.Name):
                cname = assign_targets[0].id
                if cname.isupper() and len(cname) >= 3 and not cname.startswith("__"):
                    is_short_scalar = (
                        isinstance(val, ast.Constant)
                        and isinstance(val.value, (str, int, float, bool))
                        and (not isinstance(val.value, str) or len(val.value) <= 300)
                    ) or (
                        isinstance(val, ast.UnaryOp)
                        and isinstance(val.operand, ast.Constant)
                        and isinstance(val.operand.value, (int, float))
                    )
                    if is_short_scalar:
                        top_scalar_consts[cname] = stmt.lineno
            unsafe_calls = _find_unsafe_calls_in_expr(val)
            for uc in unsafe_calls:
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "UNGUARDED_TOPLEVEL_CALL",
                        f_label,
                        uc.lineno,
                        f"模块顶层存在未受 `if __name__ == '__main__':` 保护的执行性调用 `{_short_expr(uc, 80)}`（被 import 时将直接触发执行）",
                    )
                )
            continue

        # 其余顶层语句（裸 Expr 函数调用、For/While/With/If 等）扫描全部调用
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            diags.append(
                Diagnostic(
                    "ERROR",
                    "UNGUARDED_TOPLEVEL_CALL",
                    f_label,
                    stmt.lineno,
                    f"模块顶层存在未受 `if __name__ == '__main__':` 保护的直接函数调用 `{_short_expr(stmt.value, 80)}`",
                )
            )
        else:
            calls_inside = [n for n in ast.walk(stmt) if isinstance(n, ast.Call)]
            if calls_inside:
                first_c = calls_inside[0]
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "UNGUARDED_TOPLEVEL_CALL",
                        f_label,
                        first_c.lineno,
                        f"模块顶层控制块内存在未受 `if __name__ == '__main__':` 保护的调用 `{_short_expr(first_c, 80)}`",
                    )
                )

    if role == "flow":
        # 动态适配目标工程 `start_execute.py` 的实际调度签名（兼容 5/6/7/9/11 参及 start/collect）
        mod_calls = expected_calls
        sibling_calls: List[Tuple[str, ast.Call]] = []
        if mod_calls is None:
            se_candidate = file_path.parent / "start_execute.py"
            if se_candidate.is_file():
                by_mod, sibling_calls = _extract_project_dispatch_calls(se_candidate)
                mod_calls = by_mod.get(file_path.stem)

        if mod_calls:
            for req_fn_name, call_node in mod_calls:
                target_fn = top_func_defs.get(req_fn_name)
                if target_fn is None:
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "MISSING_START_FUNC",
                            f_label,
                            1,
                            f"`start_execute.py` 第 {call_node.lineno} 行调用了 `{file_path.stem}.{req_fn_name}(...)`，但当前文件未定义 `def {req_fn_name}(...)`",
                        )
                    )
                else:
                    ok_bind, bind_err = _validate_call_against_funcdef(call_node, target_fn)
                    if not ok_bind:
                        diags.append(
                            Diagnostic(
                                "ERROR",
                                "INVALID_START_SIGNATURE",
                                f_label,
                                target_fn.lineno,
                                f"`def {req_fn_name}(...)` 与同目录 `start_execute.py` (L{call_node.lineno}) 调度实参不匹配：{bind_err}",
                            )
                        )
        else:
            entry_fn = flow_entry_defs.get("start") or (
                next(iter(flow_entry_defs.values())) if flow_entry_defs else None
            )
            if entry_fn is None:
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "MISSING_START_FUNC",
                        f_label,
                        1,
                        "缺少业务子流程入口函数（如 `def start(...)`，参数须与目标工程 `start_execute.py` 调度契约一致）",
                    )
                )
            else:
                ok_min, min_err = _check_min_flow_entry_params(entry_fn, min_params=5)
                if not ok_min:
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "INVALID_START_SIGNATURE",
                            f_label,
                            entry_fn.lineno,
                            min_err,
                        )
                    )
                elif sibling_calls:
                    # 若同目录存在 start_execute.py，检验新建子流程入口是否兼容同工程至少一种既有调度签名
                    compat_any = any(
                        _validate_call_against_funcdef(sc_node, entry_fn)[0]
                        for _, sc_node in sibling_calls
                    )
                    if not compat_any:
                        sample_fn, sample_call = sibling_calls[0]
                        diags.append(
                            Diagnostic(
                                "WARN",
                                "ENTRY_SIGNATURE_DIFFERS_FROM_PROJECT",
                                f_label,
                                entry_fn.lineno,
                                f"当前 `def {entry_fn.name}(...)` 参数列表与同目录 `start_execute.py` 既有调度模式（如 `{sample_fn}({_short_expr(sample_call, 70)})`）不一致，挂载前请核对参数契约",
                            )
                        )

        if not has_main_guard:
            diags.append(
                Diagnostic(
                    "WARN",
                    "MISSING_MAIN_GUARD",
                    f_label,
                    max(1, len(source.splitlines())),
                    "缺少底部 `if __name__ == '__main__':` 独立单测保护块",
                )
            )

        # v2.0 反过度工程化检查 1：检测模块内是否存在 >=2 个仅单次调用（或未调用）的顶层 `_xxx` 私有辅助函数
        if check_helper_bloat and len(private_helper_defs) >= 2:
            helper_call_counts: Dict[str, int] = {hname: 0 for hname in private_helper_defs}
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in helper_call_counts:
                    helper_call_counts[n.func.id] += 1
            single_use_helpers = [h for h, cnt in helper_call_counts.items() if cnt <= 1]
            if len(single_use_helpers) >= 2:
                first_h_line = private_helper_defs[single_use_helpers[0]].lineno
                diags.append(
                    Diagnostic(
                        "WARN",
                        "EXCESSIVE_SINGLE_USE_HELPERS",
                        f_label,
                        first_h_line,
                        f"检测到 {len(single_use_helpers)} 个仅单次调用（或未调用）的顶层 `_` 私有函数（{', '.join(f'`{h}`' for h in single_use_helpers[:6])}）："
                        "信鸽子流程推荐在单个 `def start(...)` 内自顶向下按步骤顺序编写，建议将单次步骤直接拍平内联，避免过度拆分",
                    )
                )

        # v2.0 反过度工程化检查 2：检测模块顶层是否抽离了 >=3 个仅单次使用的短标量全局常量
        if check_helper_bloat and len(top_scalar_consts) >= 3:
            const_load_counts: Dict[str, int] = {c: 0 for c in top_scalar_consts}
            for n in ast.walk(tree):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in const_load_counts:
                    const_load_counts[n.id] += 1
            single_use_consts = [c for c, cnt in const_load_counts.items() if cnt <= 1]
            if len(single_use_consts) >= 3:
                first_c_line = top_scalar_consts[single_use_consts[0]]
                diags.append(
                    Diagnostic(
                        "WARN",
                        "EXCESSIVE_TOPLEVEL_CONSTANTS",
                        f_label,
                        first_c_line,
                        f"检测到 {len(single_use_consts)} 个仅单次使用（或未使用）的顶层全局常量（{', '.join(f'`{c}`' for c in single_use_consts[:6])}）："
                        "信鸽子流程推荐模块顶层保持极简（仅保留 `web = zweb()`），URL/请求头/常量请就近定义在 `start()` 对应步骤内",
                    )
                )

        # v2.0 运行契约防呆：检查业务主入口是否显式返回 None（含 `return None` 或三元 `else None`）
        if check_helper_bloat and flow_entry_defs:
            def _iter_direct_returns(fn_node: ast.FunctionDef):
                stack = list(fn_node.body)
                while stack:
                    cur = stack.pop()
                    if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        continue
                    if isinstance(cur, ast.Return):
                        yield cur
                        continue
                    stack.extend(ast.iter_child_nodes(cur))

            for ef_name, ef_node in flow_entry_defs.items():
                for ret_node in _iter_direct_returns(ef_node):
                    rv = ret_node.value
                    returns_none = (
                        (isinstance(rv, ast.Constant) and rv.value is None)
                        or (
                            isinstance(rv, ast.IfExp)
                            and (
                                (isinstance(rv.body, ast.Constant) and rv.body.value is None)
                                or (isinstance(rv.orelse, ast.Constant) and rv.orelse.value is None)
                            )
                        )
                    )
                    if returns_none:
                        diags.append(
                            Diagnostic(
                                "WARN",
                                "FLOW_RETURNS_NONE",
                                f_label,
                                ret_node.lineno,
                                f"业务入口 `def {ef_name}(...)` 存在返回 `None` 的分支（`{_short_expr(ret_node, 60)}`）："
                                "请统一返回明确布尔值 `True` 或 `False`，避免与 `start_execute.py` 的 `result == True` 判定语义混淆",
                            )
                        )
                        break

    # 4. 收集带前导单引号的字符串变量名，辅助 `'RPA日期'` 检查
    quoted_vars: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and node.value is not None:
            if _expr_starts_with_single_quote(node.value, quoted_vars):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        quoted_vars.add(t.id)

    # 5. 检查 `'RPA日期'` 前导单引号、`page.download` 拼写错误、`requests` timeout、网页 `.open`/`.close`、敏感硬编码
    open_lines: List[int] = []
    has_close_call = False
    reported_sensitive_lines: Set[Tuple[int, str]] = set()
    rpa_date_level = "ERROR" if enforce_rpa_date_error else "WARN"

    for node in ast.walk(tree):
        # 5a) 字典字面量 {'RPA日期': val}
        if isinstance(node, ast.Dict):
            for dk, dv in zip(node.keys, node.values):
                if isinstance(dk, ast.Constant) and dk.value == "RPA日期" and dv is not None:
                    if not _expr_starts_with_single_quote(dv, quoted_vars) and not _expr_is_exempt_rpa_date(dv):
                        diags.append(
                            Diagnostic(
                                rpa_date_level,
                                "RPA_DATE_MISSING_QUOTE",
                                f_label,
                                dv.lineno,
                                f"构造 `'RPA日期'` 单日期列值 `{_short_expr(dv, 60)}` 缺少前导英文单引号 `\"'\"`（应写为 `\"'\" + date_var` 或 `f\"'{{date_var}}\"`，防止 Excel 自动转数字日期序列）",
                            )
                        )

        # 5b) 下标赋值 d['RPA日期'] = val
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Subscript):
                    slc = _unwrap_slice(t.slice)
                    if isinstance(slc, ast.Constant) and slc.value == "RPA日期":
                        if not _expr_starts_with_single_quote(node.value, quoted_vars) and not _expr_is_exempt_rpa_date(node.value):
                            diags.append(
                                Diagnostic(
                                    rpa_date_level,
                                    "RPA_DATE_MISSING_QUOTE",
                                    f_label,
                                    node.lineno,
                                    f"赋值 `['RPA日期'] = {_short_expr(node.value, 60)}` 缺少前导英文单引号 `\"'\"`",
                                )
                            )

        # 5c) 函数调用检查：`page.download` 拼写拦截、requests timeout 与 .open / .close
        elif isinstance(node, ast.Call):
            fn_dotted = _get_dotted_name(node.func)
            is_req_call = False
            if fn_dotted.startswith("requests.") and fn_dotted.split(".", 1)[1] in _REQUESTS_HTTP_METHODS:
                is_req_call = True
            elif (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in session_vars
                and node.func.attr in _REQUESTS_HTTP_METHODS
            ):
                is_req_call = True

            if is_req_call:
                has_timeout = any(
                    kw.arg == "timeout" and not (isinstance(kw.value, ast.Constant) and kw.value.value is None)
                    for kw in node.keywords
                ) or any(kw.arg is None for kw in node.keywords)
                if not has_timeout:
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "REQUESTS_MISSING_TIMEOUT",
                            f_label,
                            node.lineno,
                            f"`{fn_dotted or _short_expr(node.func)}(...)` 未显式传入 `timeout` 参数，存在网络挂死风险",
                        )
                    )

            if isinstance(node.func, ast.Attribute):
                if node.func.attr == "download":
                    recv_name = _get_dotted_name(node.func.value)
                    kw_arg_names = {kw.arg for kw in node.keywords if kw.arg}
                    is_zweb_receiver = (
                        recv_name in zweb_page_vars
                        or recv_name in zweb_vars
                        or recv_name.endswith("_page")
                        or "file_name" in kw_arg_names
                        or ("url" in kw_arg_names and "path" in kw_arg_names)
                    )
                    if is_zweb_receiver and recv_name not in session_vars:
                        diags.append(
                            Diagnostic(
                                "ERROR",
                                "ZWEB_DOWNLOAD_TYPO",
                                f_label,
                                node.lineno,
                                f"调用 `{_short_expr(node.func)}(...)` 方法名拼写错误：信鸽 `zweb` 原生下载接口必须写为 `page.downlaod(url=..., path=..., file_name=...)`（框架固有拼写为 `oa` 而非 `ao`）",
                            )
                        )
                elif node.func.attr == "open":
                    recv_name = _get_dotted_name(node.func.value)
                    if recv_name not in _NON_BROWSER_OPEN_RECEIVERS:
                        open_lines.append(node.lineno)
                elif node.func.attr == "close":
                    has_close_call = True

        # 5d) 字符串常量敏感词与抓包硬编码检查
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            sval = node.value
            lineno = getattr(node, "lineno", 1)
            if "PRIVATE KEY" in sval:
                key = (lineno, "PRIVATE_KEY")
                if key not in reported_sensitive_lines:
                    reported_sensitive_lines.add(key)
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "HARDCODED_PRIVATE_KEY",
                            f_label,
                            lineno,
                            "检测到疑似硬编码私钥（`PRIVATE KEY`），请改用公共指令集 `rsa_util` 或外部安全配置",
                        )
                    )
            if _RE_REAL_BASE65.search(sval):
                key = (lineno, "BASE65")
                if key not in reported_sensitive_lines:
                    reported_sensitive_lines.add(key)
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "UNCOMMENTED_BASE65_PARAM",
                            f_label,
                            lineno,
                            "检测到未注释的真实 `BASE65:` 调试参数长串（含明文账密风险），请注释并使用脱敏占位符",
                        )
                    )
            if id(node) not in doc_const_ids:
                m_ts = _RE_HARDCODED_TS.search(sval)
                if m_ts:
                    key = (lineno, "HARDCODED_TS")
                    if key not in reported_sensitive_lines:
                        reported_sensitive_lines.add(key)
                        diags.append(
                            Diagnostic(
                                "WARN",
                                "HARDCODED_TIMESTAMP",
                                f_label,
                                lineno,
                                f"请求 URL/参数中存在写死的时间戳 `ts___={m_ts.group(1)}`，请改为动态时间戳",
                            )
                        )
                m_co = _RE_HARDCODED_CO_ID.search(sval)
                if m_co:
                    key = (lineno, "HARDCODED_CO_ID")
                    if key not in reported_sensitive_lines:
                        reported_sensitive_lines.add(key)
                        diags.append(
                            Diagnostic(
                                "WARN",
                                "HARDCODED_TENANT_ID",
                                f_label,
                                lineno,
                                f"请求 URL/Header 中存在写死的客户/公司 ID `{m_co.group(0).lstrip('?&')}`，请改为动态获取",
                            )
                        )

    if open_lines and not has_close_call:
        diags.append(
            Diagnostic(
                "WARN",
                "WEB_OPEN_WITHOUT_CLOSE",
                f_label,
                open_lines[0],
                f"文件在行 {open_lines} 调用了 `.open(...)` 打开新标签页，但全文件未见 `.close()` 清理（建议置于 `try...finally: page.close()`）",
            )
        )

    diags.sort(key=lambda d: (0 if d.level == "ERROR" else 1, d.line))
    return diags


def _canonicalize_sign_expr(
    node: Optional[ast.AST],
    sym_env: Dict[str, str],
    mod_consts: Optional[Dict[Tuple[str, str], str]] = None,
    mod_aliases: Optional[Dict[str, str]] = None,
) -> str:
    """将 `start_execute.py` 中的流程名与 `sign` 表达式归一化为统一符号串，用于精确比对幂等闭环。"""
    if node is None:
        return ""
    if isinstance(node, ast.Constant):
        return str(node.value)
    if isinstance(node, ast.Name):
        return sym_env.get(node.id, f"{{{node.id}}}")
    if (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and mod_aliases
        and node.value.id in mod_aliases
    ):
        rmod = mod_aliases[node.value.id]
        if mod_consts and (rmod, node.attr) in mod_consts:
            return mod_consts[(rmod, node.attr)]
        return "{" + f"{rmod}.{node.attr}" + "}"
    if isinstance(node, ast.JoinedStr):
        parts: List[str] = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                parts.append(str(v.value))
            elif isinstance(v, ast.FormattedValue):
                parts.append(_canonicalize_sign_expr(v.value, sym_env, mod_consts, mod_aliases))
            else:
                parts.append(_canonicalize_sign_expr(v, sym_env, mod_consts, mod_aliases))
        return "".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _canonicalize_sign_expr(node.left, sym_env, mod_consts, mod_aliases) + _canonicalize_sign_expr(
            node.right, sym_env, mod_consts, mod_aliases
        )
    if isinstance(node, ast.Call) and _get_dotted_name(node.func) == "str" and node.args:
        return _canonicalize_sign_expr(node.args[0], sym_env, mod_consts, mod_aliases)
    return "{" + _short_expr(node, 60) + "}"


def _is_temp_module_name(mod_name: str) -> bool:
    return (
        mod_name.endswith("_migration_temp")
        or mod_name.endswith("_create_temp")
        or mod_name.endswith("_temp")
    )


def _resolve_local_module_file(app_dir: Path, dotted_mod: str) -> Optional[Path]:
    """将本地模块名（如 `dy_deposit`、`taobao_utils`、`taobao_utils.sold_reports`）解析为具体 `.py` 路径。"""
    parts = [p for p in dotted_mod.split(".") if p]
    if not parts:
        return None
    py_cand = app_dir.joinpath(*parts).with_suffix(".py")
    if py_cand.is_file():
        return py_cand
    init_cand = app_dir.joinpath(*parts, "__init__.py")
    if init_cand.is_file():
        return init_cand
    return None


def _audit_start_execute(
    start_exec_path: Path, app_dir: Path
) -> Tuple[List[Diagnostic], Dict[str, List[Tuple[str, ast.Call]]], Set[str]]:
    """专项审计 `start_execute.py` 的导入存在性、临时模块误挂载、调用参数对齐与幂等闭环。"""
    diags: List[Diagnostic] = []
    f_label = str(start_exec_path)
    dispatched_calls_by_mod: Dict[str, List[Tuple[str, ast.Call]]] = {}
    imported_local_roots: Set[str] = set()

    if not start_exec_path.is_file():
        diags.append(
            Diagnostic(
                "ERROR",
                "MISSING_START_EXECUTE",
                str(app_dir),
                1,
                f"信鸽工程根目录缺少调度入口文件 `{start_exec_path.name}`",
            )
        )
        return diags, dispatched_calls_by_mod, imported_local_roots

    try:
        source = start_exec_path.read_text(encoding="utf-8-sig")
        tree = _parse_ast_quiet(source, filename=f_label)
    except SyntaxError as exc:
        diags.append(
            Diagnostic(
                "ERROR",
                "SYNTAX_ERROR",
                f_label,
                exc.lineno or 1,
                f"`start_execute.py` 语法错误：{exc.msg}",
            )
        )
        return diags, dispatched_calls_by_mod, imported_local_roots

    stdlib_set = set(getattr(sys, "stdlib_module_names", set())) | _STDLIB_AND_COMMON_DEPS

    # alias -> dotted_module_name (针对 `import r_foo as rf`)
    mod_aliases: Dict[str, str] = {}
    # func_alias -> (dotted_module_name, symbol_name) (针对 `from taobao_utils import mtop_request`)
    direct_func_aliases: Dict[str, Tuple[str, str]] = {}
    referenced_dotted_mods: Set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                full_mod = alias.name
                root_mod = full_mod.split(".")[0]
                if _RE_NESTED_PACK.search(full_mod):
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "NESTED_PACK_IMPORT",
                            f_label,
                            node.lineno,
                            f"`start_execute.py` 禁止导入嵌套包路径 `{full_mod}`",
                        )
                    )
                    continue
                if root_mod in ("xbot", "xbot_visual", "xbot_extensions"):
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "YINGDAO_IMPORT_RESIDUE",
                            f_label,
                            node.lineno,
                            f"`start_execute.py` 残留影刀模块导入 `{full_mod}`",
                        )
                    )
                    continue
                if root_mod in stdlib_set or _RE_PACK_ROOT.match(root_mod):
                    continue

                imported_local_roots.add(root_mod)
                referenced_dotted_mods.add(full_mod)
                mod_aliases[alias.asname or root_mod] = full_mod
                if _is_temp_module_name(root_mod):
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "MOUNTED_TEMP_MODULE",
                            f_label,
                            node.lineno,
                            f"`start_execute.py` 导入了尚未转正的临时模块 `{root_mod}`（请先完成单测并移除 `_temp` 后缀）",
                        )
                    )
                if _resolve_local_module_file(app_dir, full_mod) is None:
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "MISSING_IMPORTED_MODULE",
                            f_label,
                            node.lineno,
                            f"`start_execute.py` 导入的本地模块 `{full_mod}` 对应文件不存在",
                        )
                    )

        elif isinstance(node, ast.ImportFrom) and node.module:
            full_mod = node.module
            root_mod = full_mod.split(".")[0]
            if _RE_NESTED_PACK.search(full_mod):
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "NESTED_PACK_IMPORT",
                        f_label,
                        node.lineno,
                        f"`start_execute.py` 禁止导入嵌套包路径 `{full_mod}`",
                    )
                )
                continue
            if root_mod in stdlib_set or _RE_PACK_ROOT.match(root_mod):
                continue

            imported_local_roots.add(root_mod)
            referenced_dotted_mods.add(full_mod)
            if _is_temp_module_name(root_mod):
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "MOUNTED_TEMP_MODULE",
                        f_label,
                        node.lineno,
                        f"`start_execute.py` 导入了尚未转正的临时模块 `{root_mod}`（请移除 `_temp` 后缀）",
                    )
                )
            if _resolve_local_module_file(app_dir, full_mod) is None:
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "MISSING_IMPORTED_MODULE",
                        f_label,
                        node.lineno,
                        f"`start_execute.py` 导入的本地模块 `{full_mod}` 对应文件不存在",
                    )
                )
            for alias in node.names:
                direct_func_aliases[alias.asname or alias.name] = (full_mod, alias.name)

    # 预加载已存在本地模块中的函数定义、类定义与大写字符串常量（如 FLOW_NAME）
    module_func_defs: Dict[str, Dict[str, ast.FunctionDef]] = {}
    module_class_names: Dict[str, Set[str]] = {}
    module_str_consts: Dict[Tuple[str, str], str] = {}

    for dmod in referenced_dotted_mods:
        mod_py = _resolve_local_module_file(app_dir, dmod)
        if mod_py is None:
            continue
        try:
            mtree = _parse_ast_quiet(mod_py.read_text(encoding="utf-8-sig"), filename=str(mod_py))
            fmap: Dict[str, ast.FunctionDef] = {}
            cset: Set[str] = set()
            for n in mtree.body:
                if isinstance(n, ast.FunctionDef):
                    fmap[n.name] = n
                elif isinstance(n, ast.ClassDef):
                    cset.add(n.name)
                elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                    if isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                        module_str_consts[(dmod, n.targets[0].id)] = n.value.value
            module_func_defs[dmod] = fmap
            module_class_names[dmod] = cset
        except Exception:
            module_func_defs[dmod] = {}
            module_class_names[dmod] = set()

    def _identify_local_call(call: ast.Call) -> Optional[Tuple[str, str]]:
        if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
            recv = call.func.value.id
            if recv in mod_aliases:
                return mod_aliases[recv], call.func.attr
        elif isinstance(call.func, ast.Name) and call.func.id in direct_func_aliases:
            return direct_func_aliases[call.func.id]
        return None

    def _identify_flow_dispatch_call(call: ast.Call) -> Optional[Tuple[str, str]]:
        pair = _identify_local_call(call)
        if pair and _is_flow_entry_func_name(pair[1]):
            return pair
        return None

    def _is_dete_sub_call(call: ast.Call) -> bool:
        fn = _get_dotted_name(call.func)
        return fn == "dete_exec_msg_sub" or fn.endswith(".dete_exec_msg_sub")

    def _is_deter_exe_call(call: ast.Call) -> bool:
        fn = _get_dotted_name(call.func)
        return fn == "deter_exe_msg" or fn.endswith(".deter_exe_msg")

    def _is_save_msg_call(call: ast.Call) -> bool:
        fn = _get_dotted_name(call.func)
        return fn == "save_msg" or fn.endswith(".save_msg")

    # 扫描所有本地模块调用（含业务子流程入口与本地工具函数）的签名匹配性
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        target_pair = _identify_local_call(node)
        if target_pair is None:
            continue
        dmod_name, fn_name = target_pair
        root_m = dmod_name.split(".")[0]
        if _is_flow_entry_func_name(fn_name):
            dispatched_calls_by_mod.setdefault(root_m, []).append((fn_name, node))
        if _is_temp_module_name(root_m):
            diags.append(
                Diagnostic(
                    "ERROR",
                    "CALLED_TEMP_MODULE",
                    f_label,
                    node.lineno,
                    f"禁止在 `start_execute.py` 中调用临时模块 `{dmod_name}.{fn_name}(...)`",
                )
            )
        if dmod_name in module_func_defs:
            fn_map = module_func_defs[dmod_name]
            cls_set = module_class_names.get(dmod_name, set())
            if fn_name in fn_map:
                ok_call, err_reason = _validate_call_against_funcdef(node, fn_map[fn_name])
                if not ok_call:
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "CALL_SIGNATURE_MISMATCH",
                            f_label,
                            node.lineno,
                            f"`{dmod_name}.{fn_name}(...)` 调用参数不匹配：{err_reason}",
                        )
                    )
            elif fn_name not in cls_set and _is_flow_entry_func_name(fn_name):
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "MISSING_TARGET_FUNC",
                        f_label,
                        node.lineno,
                        f"`start_execute.py` 调用了 `{dmod_name}.{fn_name}(...)`，但对应模块中未定义 `def {fn_name}(...)`",
                    )
                )

    # 专项审计每个语句序列中的 `dete_exec_msg_sub` / `deter_exe_msg` ↔ 子流程调度 ↔ `save_msg` 幂等闭环
    def _audit_stmt_list(stmts: List[ast.stmt], parent_env: Dict[str, str]) -> None:
        sym_env = dict(parent_env)
        dete_res_to_proc: Dict[str, str] = {}
        active_unit: Optional[Dict[str, Any]] = None

        def _canon(expr_node: Optional[ast.AST], env_map: Dict[str, str]) -> str:
            return _canonicalize_sign_expr(expr_node, env_map, module_str_consts, mod_aliases)

        def _finalize_unit(unit: Optional[Dict[str, Any]]) -> None:
            if unit is None:
                return
            if not unit["flow_calls"]:
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "IDEMPOTENCY_MISSING_FLOW_CALL",
                        f_label,
                        unit["line"],
                        f"调度块 `{unit['proc_raw']}` 执行了幂等检查，但后续未调用任何业务子流程入口函数",
                    )
                )
                return
            if not unit["save_calls"]:
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "IDEMPOTENCY_MISSING_SAVE_MSG",
                        f_label,
                        unit["line"],
                        f"调度块 `{unit['proc_raw']}` 缺少执行成功后的 `save_msg(...)` 状态保存调用，将导致每次重复重跑",
                    )
                )
                return

            expected_sign = unit["expected_sign"]
            if unit["kind"] == "dete_exec_msg_sub":
                for fcall, fcall_env in unit["flow_calls"]:
                    # 仅当显式按关键字传 `flow_name=` 或严格经典 5 位置参调用时校验流程名一致性（兼容 7/9 参及复合子维度 KEY）
                    flow_arg_node: Optional[ast.AST] = None
                    for kw in fcall.keywords:
                        if kw.arg == "flow_name":
                            flow_arg_node = kw.value
                            break
                    if flow_arg_node is None and len(fcall.args) == 5 and not fcall.keywords:
                        flow_arg_node = fcall.args[4]
                    if flow_arg_node is not None:
                        actual_proc = _canon(flow_arg_node, fcall_env)
                        exp_p = unit["expected_proc"]
                        if actual_proc != exp_p and not exp_p.startswith(f"{actual_proc}-"):
                            diags.append(
                                Diagnostic(
                                    "ERROR",
                                    "FLOW_KEY_ARG_MISMATCH",
                                    f_label,
                                    fcall.lineno,
                                    f"子流程调用传入的 `flow_name` (`{actual_proc}`) 与 `dete_exec_msg_sub` 的 `curr_process` (`{exp_p}`) 不一致",
                                )
                            )

            for scall, scall_env in unit["save_calls"]:
                sign_node: Optional[ast.AST] = None
                store_node: Optional[ast.AST] = None
                for kw in scall.keywords:
                    if kw.arg == "sign":
                        sign_node = kw.value
                    elif kw.arg == "store":
                        store_node = kw.value
                if sign_node is None and len(scall.args) >= 6:
                    sign_node = scall.args[5]
                if store_node is None and len(scall.args) >= 4:
                    store_node = scall.args[3]

                if sign_node is None:
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "SAVE_MSG_MISSING_SIGN",
                            f_label,
                            scall.lineno,
                            f"调度块 `{unit['proc_raw']}` 的 `save_msg(...)` 未传入 `sign` 幂等标识",
                        )
                    )
                else:
                    actual_sign = _canon(sign_node, scall_env)
                    if actual_sign != expected_sign:
                        diags.append(
                            Diagnostic(
                                "ERROR",
                                "IDEMPOTENCY_SIGN_MISMATCH",
                                f_label,
                                scall.lineno,
                                f"`save_msg` 的 `sign` (`{actual_sign}`) 与幂等检查预期的键 (`{expected_sign}`) 不一致",
                            )
                        )

                if store_node is None or (
                    isinstance(store_node, ast.Constant) and store_node.value != "是"
                ):
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "SAVE_MSG_STORE_DISABLED",
                            f_label,
                            scall.lineno,
                            f"`save_msg(...)` 未设置 `store='是'`（默认 `store='否'` 不会写入幂等记录表）",
                        )
                    )

        def _collect_unit_calls_in_branch(branch_stmts: List[ast.stmt], env_snap: Dict[str, str]) -> None:
            local_env = dict(env_snap)
            for bstmt in branch_stmts:
                if (
                    isinstance(bstmt, ast.Assign)
                    and len(bstmt.targets) == 1
                    and isinstance(bstmt.targets[0], ast.Name)
                ):
                    tname = bstmt.targets[0].id
                    if isinstance(bstmt.value, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.Attribute)):
                        local_env[tname] = _canon(bstmt.value, local_env)
                for sub in ast.walk(bstmt):
                    if not isinstance(sub, ast.Call):
                        continue
                    if _identify_flow_dispatch_call(sub) is not None and active_unit is not None:
                        active_unit["flow_calls"].append((sub, dict(local_env)))
                    elif _is_save_msg_call(sub) and active_unit is not None:
                        active_unit["save_calls"].append((sub, dict(local_env)))

        for stmt in stmts:
            # 1) 检查当前语句是否是 dete_exec_msg_sub 赋值或调用
            dete_call: Optional[ast.Call] = None
            deter_call: Optional[ast.Call] = None
            assigned_var: Optional[str] = None
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                if _is_dete_sub_call(stmt.value):
                    dete_call = stmt.value
                    if len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                        assigned_var = stmt.targets[0].id
                elif _is_deter_exe_call(stmt.value):
                    deter_call = stmt.value
            elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                if _is_dete_sub_call(stmt.value):
                    dete_call = stmt.value
                elif _is_deter_exe_call(stmt.value):
                    deter_call = stmt.value
            elif isinstance(stmt, ast.If):
                # 识别 `if deter_exe_msg(GLV_Z, sign, ...): continue` 幂等跳过模式（如京准通）
                for sub_t in ast.walk(stmt.test):
                    if isinstance(sub_t, ast.Call) and _is_deter_exe_call(sub_t):
                        deter_call = sub_t
                        break

            if dete_call is not None:
                _finalize_unit(active_unit)
                shop_node: Optional[ast.AST] = None
                proc_node: Optional[ast.AST] = None
                for kw in dete_call.keywords:
                    if kw.arg == "shop_sign":
                        shop_node = kw.value
                    elif kw.arg == "curr_process":
                        proc_node = kw.value
                if shop_node is None and len(dete_call.args) >= 2:
                    shop_node = dete_call.args[1]
                if proc_node is None and len(dete_call.args) >= 3:
                    proc_node = dete_call.args[2]

                exp_shop = _canon(shop_node, sym_env)
                exp_proc = _canon(proc_node, sym_env)
                active_unit = {
                    "kind": "dete_exec_msg_sub",
                    "line": dete_call.lineno,
                    "proc_raw": f"curr_process='{_short_expr(proc_node, 60)}'",
                    "expected_shop": exp_shop,
                    "expected_proc": exp_proc,
                    "expected_sign": f"{exp_shop}-{exp_proc}",
                    "flow_calls": [],
                    "save_calls": [],
                }
                if assigned_var:
                    dete_res_to_proc[assigned_var] = exp_proc
                continue

            if deter_call is not None:
                _finalize_unit(active_unit)
                d_sign_node: Optional[ast.AST] = None
                for kw in deter_call.keywords:
                    if kw.arg == "sign":
                        d_sign_node = kw.value
                        break
                if d_sign_node is None:
                    if len(deter_call.args) >= 2:
                        d_sign_node = deter_call.args[1]
                    elif deter_call.args:
                        d_sign_node = deter_call.args[0]
                exp_sign = _canon(d_sign_node, sym_env)
                active_unit = {
                    "kind": "deter_exe_msg",
                    "line": deter_call.lineno,
                    "proc_raw": f"sign='{_short_expr(d_sign_node, 60)}'",
                    "expected_shop": "",
                    "expected_proc": exp_sign,
                    "expected_sign": exp_sign,
                    "flow_calls": [],
                    "save_calls": [],
                }
                # 若 deter_call 位于 `if not deter_exe_msg(...):` 条件体内，同时收集该 If 分支内的子流程与 save_msg 调用
                if isinstance(stmt, ast.If):
                    _collect_unit_calls_in_branch([stmt], sym_env)
                continue

            # 追踪普通符号变量绑定与 `zd_opt_key = result['zd_opt_key']`
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
            ):
                lhs_name = stmt.targets[0].id
                rhs = stmt.value
                if lhs_name in dete_res_to_proc:
                    del dete_res_to_proc[lhs_name]

                extracted_opt_key = False
                if isinstance(rhs, ast.Subscript) and isinstance(rhs.value, ast.Name):
                    slc = _unwrap_slice(rhs.slice)
                    if (
                        rhs.value.id in dete_res_to_proc
                        and isinstance(slc, ast.Constant)
                        and slc.value == "zd_opt_key"
                    ):
                        sym_env[lhs_name] = dete_res_to_proc[rhs.value.id]
                        extracted_opt_key = True
                elif (
                    isinstance(rhs, ast.Call)
                    and isinstance(rhs.func, ast.Attribute)
                    and rhs.func.attr == "get"
                    and isinstance(rhs.func.value, ast.Name)
                    and rhs.func.value.id in dete_res_to_proc
                    and rhs.args
                    and isinstance(rhs.args[0], ast.Constant)
                    and rhs.args[0].value == "zd_opt_key"
                ):
                    sym_env[lhs_name] = dete_res_to_proc[rhs.func.value.id]
                    extracted_opt_key = True

                if not extracted_opt_key and isinstance(rhs, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.Attribute)):
                    if not _find_unsafe_calls_in_expr(rhs):
                        sym_env[lhs_name] = _canon(rhs, sym_env)

            # 若当前处于活跃的幂等调度单元内，收集该单元后续语句/分支中的调用
            if active_unit is not None:
                if isinstance(stmt, (ast.For, ast.While, ast.FunctionDef)):
                    _finalize_unit(active_unit)
                    active_unit = None
                else:
                    _collect_unit_calls_in_branch([stmt], sym_env)
                    continue

            # 当前不在活跃调度单元内：仅检查是否存在裸调业务子流程入口（start/start_*/collect），工具函数调用放行
            if isinstance(stmt, ast.FunctionDef):
                _audit_stmt_list(stmt.body, sym_env)
            elif isinstance(stmt, (ast.For, ast.While)):
                _audit_stmt_list(stmt.body, sym_env)
            elif isinstance(stmt, ast.Try):
                _audit_stmt_list(stmt.body, sym_env)
                for h in stmt.handlers:
                    _audit_stmt_list(h.body, sym_env)
                if stmt.finalbody:
                    _audit_stmt_list(stmt.finalbody, sym_env)
            elif isinstance(stmt, ast.If):
                if not _is_main_guard(stmt):
                    _audit_stmt_list(stmt.body, sym_env)
                    if stmt.orelse:
                        _audit_stmt_list(stmt.orelse, sym_env)
            else:
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.Call):
                        tpair = _identify_flow_dispatch_call(sub)
                        if tpair is not None:
                            diags.append(
                                Diagnostic(
                                    "ERROR",
                                    "UNGUARDED_FLOW_DISPATCH",
                                    f_label,
                                    sub.lineno,
                                    f"调用业务子流程 `{tpair[0]}.{tpair[1]}(...)` 前未执行 `dete_exec_msg_sub` 或 `deter_exe_msg` 幂等判断",
                                )
                            )

        _finalize_unit(active_unit)

    _audit_stmt_list(tree.body, {})
    return diags, dispatched_calls_by_mod, imported_local_roots


def validate_xinge_project(raw_target: Path) -> List[Diagnostic]:
    """对整个信鸽工程目录执行投产前全链路静态合规检查（`--mode project`）。"""
    app_dir = raw_target.parent if (raw_target.suffix.lower() == ".py" or raw_target.is_file()) else raw_target
    app_dir = app_dir.resolve()

    if not app_dir.exists() or not app_dir.is_dir():
        return [
            Diagnostic("ERROR", "DIR_NOT_FOUND", str(app_dir), 1, f"目标信鸽目录不存在：{app_dir}")
        ]

    diags: List[Diagnostic] = []

    # 1. 专项审计 start_execute.py
    se_diags, dispatched_calls_by_mod, _ = _audit_start_execute(app_dir / "start_execute.py", app_dir)
    diags.extend(se_diags)
    dispatched_modules = set(dispatched_calls_by_mod.keys())

    # 2. 检查框架文件语法与嵌套包导入（跳过 _lib.py，不套用子流程 def start 规则）
    for fw_name in ("main.py", "global_data.py"):
        fw_path = app_dir / fw_name
        if not fw_path.is_file():
            continue
        try:
            fw_tree = _parse_ast_quiet(fw_path.read_text(encoding="utf-8-sig"), filename=str(fw_path))
            for n in ast.walk(fw_tree):
                if isinstance(n, ast.Import):
                    for a in n.names:
                        if _RE_NESTED_PACK.search(a.name):
                            diags.append(
                                Diagnostic(
                                    "ERROR",
                                    "NESTED_PACK_IMPORT",
                                    str(fw_path),
                                    n.lineno,
                                    f"`{fw_name}` 导入了嵌套冗余包路径 `{a.name}`",
                                )
                            )
                elif isinstance(n, ast.ImportFrom) and n.module and _RE_NESTED_PACK.search(n.module):
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "NESTED_PACK_IMPORT",
                            str(fw_path),
                            n.lineno,
                            f"`{fw_name}` 导入了嵌套冗余包路径 `{n.module}`",
                        )
                    )
        except SyntaxError as exc:
            diags.append(
                Diagnostic(
                    "ERROR",
                    "SYNTAX_ERROR",
                    str(fw_path),
                    exc.lineno or 1,
                    f"`{fw_name}` 语法错误：{exc.msg}",
                )
            )

    # 3. 扫描顶层 `.py` 文件与本地 1 层工具包目录（显式跳过 _lib.py 与 a* 公共指令包目录）
    top_py_files: List[Path] = []
    local_pkg_py_files: List[Path] = []
    with os.scandir(app_dir) as it:
        for entry in sorted(it, key=lambda e: e.name):
            if entry.is_file() and entry.name.endswith(".py") and entry.name not in _FRAMEWORK_PY_FILES:
                top_py_files.append(Path(entry.path))
            elif (
                entry.is_dir(follow_symlinks=False)
                and not _RE_PACK_ROOT.match(entry.name)
                and entry.name not in _SKIP_LOCAL_SUBDIRS
                and not entry.name.startswith(".")
            ):
                try:
                    with os.scandir(entry.path) as sub_it:
                        for sub_e in sorted(sub_it, key=lambda x: x.name):
                            if sub_e.is_file() and sub_e.name.endswith(".py") and sub_e.name != "_lib.py":
                                local_pkg_py_files.append(Path(sub_e.path))
                except Exception:
                    pass

    for py_file in top_py_files:
        stem = py_file.stem
        is_dispatched = stem in dispatched_modules
        is_temp = _is_temp_module_name(stem)

        if is_temp:
            if not is_dispatched:
                diags.append(
                    Diagnostic(
                        "WARN",
                        "UNCLEANED_TEMP_FLOW",
                        str(py_file),
                        1,
                        f"目录内仍存在未转正/未清理的临时子流程文件 `{py_file.name}`（单测完成后请重命名去除 `_temp` 并挂载到 `start_execute.py`）",
                    )
                )
            diags.extend(
                validate_single_flow_file(
                    py_file,
                    role="flow",
                    expected_calls=dispatched_calls_by_mod.get(stem),
                    enforce_rpa_date_error=True,
                    check_helper_bloat=True,
                )
            )
            continue

        if is_dispatched:
            diags.extend(
                validate_single_flow_file(
                    py_file,
                    role="flow",
                    expected_calls=dispatched_calls_by_mod[stem],
                    enforce_rpa_date_error=False,
                    check_helper_bloat=False,
                )
            )
            continue

        # 未在 start_execute.py 作为子流程调度的顶层 .py：区分 1) 待挂载业务子流程、2) 本地调试脚本、3) 本地可复用工具/加签模块
        is_test_name = stem.lower().startswith("test") or stem.lower().endswith("_test")
        has_flow_entry = False
        try:
            t_ast = _parse_ast_quiet(py_file.read_text(encoding="utf-8-sig"), filename=str(py_file))
            has_flow_entry = any(
                isinstance(n, ast.FunctionDef) and _is_flow_entry_func_name(n.name)
                for n in t_ast.body
            )
        except SyntaxError:
            diags.extend(validate_single_flow_file(py_file, role="utility"))
            continue

        if has_flow_entry:
            diags.append(
                Diagnostic(
                    "WARN",
                    "UNMOUNTED_BUSINESS_FLOW",
                    str(py_file),
                    1,
                    f"顶层业务子流程 `{py_file.name}` 尚未在 `start_execute.py` 中挂载调度",
                )
            )
            diags.extend(
                validate_single_flow_file(
                    py_file,
                    role="flow",
                    enforce_rpa_date_error=False,
                    check_helper_bloat=False,
                )
            )
        elif is_test_name:
            diags.append(
                Diagnostic(
                    "WARN",
                    "UNMOUNTED_TEST_SCRIPT",
                    str(py_file),
                    1,
                    f"目录内存在未挂载的本地调试脚本 `{py_file.name}`，投产前建议清理或移出应用根目录",
                )
            )
        else:
            # 本地可复用工具/加签模块（如 dy_sign.py、douyin_utils.py、jzt_http.py、z99_font_data.py）
            diags.extend(
                validate_single_flow_file(
                    py_file,
                    role="utility",
                    enforce_rpa_date_error=False,
                    check_helper_bloat=False,
                )
            )

    # 4. 对本地 1 层工具包模块（如 taobao_utils/*.py）做工具级静态校验
    for pkg_py in local_pkg_py_files:
        diags.extend(
            validate_single_flow_file(
                pkg_py,
                role="utility",
                enforce_rpa_date_error=False,
                check_helper_bloat=False,
            )
        )

    diags.sort(key=lambda d: (0 if d.level == "ERROR" else 1, d.file, d.line))
    return diags


def _render_text_report(mode: str, target: str, diags: List[Diagnostic]) -> str:
    errors = [d for d in diags if d.level == "ERROR"]
    warns = [d for d in diags if d.level == "WARN"]
    status = "PASS" if not errors else "FAIL"

    lines: List[str] = []
    lines.append(
        f"# 信鸽静态合规检查报告（模式：`{mode}` | 结论：**{status}** | ERROR: {len(errors)}, WARN: {len(warns)}）"
    )
    lines.append(f"- **检查目标**：`{target}`")
    lines.append("")

    if not diags:
        lines.append("全部合规项检查通过（0 ERROR, 0 WARN）。")
        return "\n".join(lines)

    if errors:
        lines.append("## 阻断项 (`[ERROR]`，必须修复)")
        for d in errors:
            fname = Path(d.file).name
            lines.append(f"- `[ERROR]` `{fname}:{d.line}` (`{d.code}`) — {d.message}")
        lines.append("")

    if warns:
        lines.append("## 风险提醒 (`[WARN]`，建议核查)")
        for d in warns:
            fname = Path(d.file).name
            lines.append(f"- `[WARN]` `{fname}:{d.line}` (`{d.code}`) — {d.message}")

    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="信鸽 RPA 双模式静态合规校验器（file 单文件自检 / project 全链路投产审计）。"
    )
    parser.add_argument(
        "--mode",
        choices=["file", "project"],
        default=None,
        help="校验模式：file（单子流程自检）或 project（信鸽应用目录全链路审计）",
    )
    parser.add_argument(
        "--path",
        type=str,
        default=None,
        help="待检查的子流程 .py 文件路径（与 --xinge 互相兼容）",
    )
    parser.add_argument(
        "--xinge",
        type=str,
        default=None,
        help="待检查的信鸽应用目录或 .py 路径（与 --path 互相兼容）",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="输出完整 JSON 格式检查报告",
    )
    return parser


def main() -> int:
    parser = build_arg_parser()
    args = parser.parse_args()

    raw_target_str = args.path or args.xinge
    if not raw_target_str:
        sys.stderr.write("错误：请通过 `--path` 或 `--xinge` 指定待检查的文件或信鸽应用目录。\n")
        return 1

    target_path = Path(raw_target_str).expanduser().resolve()
    mode = args.mode
    if mode is None:
        mode = "file" if (target_path.suffix.lower() == ".py" or target_path.is_file()) else "project"

    if mode == "file":
        if target_path.is_dir():
            sys.stderr.write(
                f"错误：`--mode file` 需要传入具体的 `.py` 子流程文件，当前传入为目录：{target_path}\n"
            )
            return 1
        diags = validate_single_flow_file(target_path)
    else:
        diags = validate_xinge_project(target_path)

    errors = [d for d in diags if d.level == "ERROR"]
    warns = [d for d in diags if d.level == "WARN"]

    if args.json:
        payload = {
            "mode": mode,
            "target": str(target_path),
            "passed": len(errors) == 0,
            "error_count": len(errors),
            "warn_count": len(warns),
            "diagnostics": [asdict(d) for d in diags],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(_render_text_report(mode, str(target_path), diags))

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
