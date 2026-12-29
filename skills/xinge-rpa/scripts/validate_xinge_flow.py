#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""信鸽 RPA 双模式静态合规校验器（v3.0：`file` 单文件强门禁 + `project` 投产前全链路审计）。

仅使用 Python 3.8+ 标准库，坚持“新严老宽”双档分级：
- `--mode file`（AI 新生成/迁移的 `*_temp.py` 强门禁）：
  1. 跨模型去口音硬锁（`MODEL_ACCENT_*`）：拦截类型注解/`typing`/`from __future__ import annotations`、`zipfile` 验 `.xlsx`/`NamedTemporaryFile`/密集 `isinstance(..., bool)`/冗余 `class`、函数内嵌套 `def` 闭包、开头网关式入参校验体操、过度 `try...except`、以及 `<250` 行流拆碎 `_xxx` 函数与顶层常量堆砌（未注释 `if __name__ == '__main__':` 调试块报 `UNCOMMENTED_MAIN_DEBUG_BLOCK` `[WARN]`）；
  2. 客户端官方审查（`v1.0.30`）`critical`/`major` 规则前置：`RP004`（`execute_tag` 顺序、`get_file_name` 顺序、`add_excel_col` + `data_storage` 双返透传）、`PY001/002/006/008`、隐式漏 `return`（`FLOW_IMPLICIT_NONE_RETURN`）、`SC002` 硬编码 Chrome UA、`MT001` 单反斜杠路径拼接、`MT002` 顶层未使用导入、`MT003` 日志直打未截断 `.text` 响应体；
  3. 公共包与 `zbot` SDK 必崩地雷拦截：`page.download` 拼写错、`add_excel_col(flow_key=非空无守卫)`、`add_excel_col(end_excel=True)`、`add_excel_col(str_col=非空)`、`wait_element(wait=1)` 漏传 `waitType=1`、手写 `winreg`/`_openpyxl_add_excel_col` 绕过官方 `add_excel_col`；
  4. 遵循贵司原生习惯与官方 `PY007` 规范：业务子流程底部统一使用 `#if __name__ == '__main__':` 包裹的紧贴 `#` 无空格全注释 `### 测试` 调试块（测时取消注释防导入期爆炸，上线前保持全注释防 `PY008`），且严禁模块顶层裸露未保护的执行调用。
- `--mode project`（投产前全链路审计）：
  动态从 `start_execute.py` 幂等块反推任意合法入口名与嵌套 `save_msg` 包装函数，消除存量历史风格噪音，同时输出「信鸽客户端官方审查（`v1.0.30`）门禁预判」（含 `RP002` `main.py`/`global_data.py` 与 `RP003` `shop_unique_tag` 校验）。

退出码约定：存在任何 `[ERROR]` 时返回 `1`；仅存在 `[WARN]` 或全部通过时返回 `0`。
"""

import argparse
import ast
import collections
import json
import os
import re
import sys
import warnings
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

_FRAMEWORK_PY_FILES = {"main.py", "global_data.py", "start_execute.py", "__init__.py", "_lib.py"}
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
_FLOW_ENTRY_NAMES = {"start", "collect"}
_HELPER_MOD_SUFFIXES = ("_utils", "_util", "_stat_record", "_http", "_sign", "_helper", "_helpers")
_RE_NESTED_PACK = re.compile(r"(?:^|\.)a\d+\.a\d+(?:\.|$)")
_RE_PACK_ROOT = re.compile(r"^a\d+$")
_RE_REAL_BASE65 = re.compile(r"BASE65:[A-Za-z0-9+/=_-]{24,}")
_RE_HARDCODED_TS = re.compile(r"(?:^|[?&])ts___=(\d{10,13})(?=$|&)")
_RE_HARDCODED_CO_ID = re.compile(r"(?:^|[?&])(?:owner_co_id|authorize_co_id)=(\d{5,})(?=$|&)")
_RE_HARDCODED_CHROME_UA = re.compile(r"Chrome/\d{2,3}\.\d+\.\d+\.\d+")
_RE_HARDCODED_SEC_CH_UA = re.compile(r'(?i)(?:Google Chrome|Chromium)"\s*;\s*v="\d+')
_RE_LEFTOVER_TEMP_DIR = re.compile(r"(?i)^(?:tmp[a-z0-9_]{4,}|temp_test.*|[._]?pytest_cache)$")
_BAD_EXCEPT_TYPOS = {
    "exception": "Exception",
    "valueerroe": "ValueError",
    "keyerroe": "KeyError",
    "typeerroe": "TypeError",
    "indexerroe": "IndexError",
    "runtimeerroe": "RuntimeError",
    "attributeerroe": "AttributeError",
    "baseexception": "BaseException",
}

# 对应信鸽客户端官方 code-review_v1.0.30.md 的 critical 门禁或必崩高危规则码
_CLIENT_GATE_CRITICAL_CODES = {
    "RP002_MAIN_CONTRACT",
    "RP003_SHOP_UNIQUE_TAG",
    "UNGUARDED_FLOW_DISPATCH",
    "IDEMPOTENCY_MISSING_FLOW_CALL",
    "IDEMPOTENCY_MISSING_SAVE_MSG",
    "IDEMPOTENCY_SIGN_MISMATCH",
    "SAVE_MSG_MISSING_SIGN",
    "SAVE_MSG_STORE_DISABLED",
    "RP004_FILE_NAME_ORDER",
    "RP004_ADD_COL_AND_STORAGE_PAIR",
    "RP004_ADD_COL_REQUIRED_KEYS",
    "RP004_EXEC_TAG_ORDER",
    "RP004_DAILY_LOOP_CONTRACT",
    "PY001_BAD_EXCEPT_NAME",
    "PY001_UNIMPORTED_SYMBOL",
    "PY002_SILENT_EXCEPT",
    "HARDCODED_PRIVATE_KEY",
    "UNCOMMENTED_BASE65_PARAM",
    "ADD_EXCEL_COL_FLOW_KEY_RISK",
    "ADD_EXCEL_COL_END_EXCEL_BUG",
    "ADD_EXCEL_COL_STR_COL_BUG",
    "BYPASS_OFFICIAL_ADD_EXCEL_COL",
    "BASE_PACK_BUGGY_API",
    "ZBOT_WAIT_ELEMENT_BUG",
    "ZWEB_DOWNLOAD_TYPO",
    "FLOW_IMPLICIT_NONE_RETURN",
}

# 高置信度已知外部模块/SDK/公共包符号：若在 AST 中以 Load 读取却未导入/未绑定，运行必抛 NameError（客户端 PY001）
_KNOWN_EXTERNAL_SYMBOLS = {
    "zbot",
    "GLV_Z",
    "GLV_LOG",
    "zweb",
    "PathType",
    "ClickType",
    "ClickMode",
    "InputMode",
    "DateOptType",
    "DateOptMode",
    "ExcelDrive",
    "VerificationType",
    "os",
    "sys",
    "time",
    "datetime",
    "json",
    "re",
    "random",
    "requests",
    "urllib",
    "hashlib",
    "hmac",
    "base64",
    "csv",
    "shutil",
    "openpyxl",
    "Workbook",
    "load_workbook",
    "execjs",
    "folder_create",
    "get_file_name",
    "add_excel_col",
    "data_storage",
    "LIST_dic_list",
    "deter_exe_msg",
    "dete_exec_msg_sub",
    "save_msg",
    "paramItal",
}

# 允许出现在模块顶层赋值语句右侧的纯包装器/常量值构造调用（无业务执行副作用）
_SAFE_TOPLEVEL_INIT_CALLS = {
    "zweb",
    "zbot.zweb.zweb",
    "zwin",
    "zbot.win.zwin",
    "logging.init_logging",
    "zbot.logging.init_logging",
    "init_logging",
    "count",
    "itertools.count",
    "ContextVar",
    "contextvars.ContextVar",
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

# 历史老工程顶层只读时间获取调用：降级为 WARN 而不按 ERROR 阻断
_WARN_ONLY_TOPLEVEL_CALLS = {
    "zbot.date.get_current_datetime",
    "date.get_current_datetime",
    "get_current_datetime",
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


def _ast_sets_openpyxl_text_format(tree: ast.AST) -> bool:
    """用 AST 精确检查是否真实对 `*.number_format` 属性赋值为 `'@'`（防止被注释里的 `number_format = '@'` 骗过）。"""
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            is_at = isinstance(node.value, ast.Constant) and node.value.value == "@"
            if is_at and any(isinstance(t, ast.Attribute) and t.attr == "number_format" for t in node.targets):
                return True
        elif isinstance(node, ast.AnnAssign):
            is_at = isinstance(node.value, ast.Constant) and node.value.value == "@"
            if is_at and isinstance(node.target, ast.Attribute) and node.target.attr == "number_format":
                return True
    return False


def _check_unimported_known_symbols(tree: ast.AST, f_label: str) -> List[Diagnostic]:
    """零误报检测已知标准库 / `zbot` SDK / 公共包符号未导入直用（防 `zbot.log.info` 漏 `import zbot.log` 等必炸 NameError）。"""
    bound_names: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for al in node.names:
                if al.name == "*":
                    return []
                bound_names.add(al.asname or al.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for al in node.names:
                if al.name == "*":
                    return []
                bound_names.add(al.asname or al.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            bound_names.add(node.name)
            for arg in (
                list(getattr(node.args, "posonlyargs", []))
                + list(node.args.args)
                + list(node.args.kwonlyargs)
            ):
                bound_names.add(arg.arg)
            if node.args.vararg:
                bound_names.add(node.args.vararg.arg)
            if node.args.kwarg:
                bound_names.add(node.args.kwarg.arg)
        elif isinstance(node, ast.Lambda):
            for arg in (
                list(getattr(node.args, "posonlyargs", []))
                + list(node.args.args)
                + list(node.args.kwonlyargs)
            ):
                bound_names.add(arg.arg)
            if node.args.vararg:
                bound_names.add(node.args.vararg.arg)
            if node.args.kwarg:
                bound_names.add(node.args.kwarg.arg)
        elif isinstance(node, ast.ClassDef):
            bound_names.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound_names.add(node.id)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound_names.add(node.name if isinstance(node.name, str) else getattr(node.name, "id", ""))
        elif type(node).__name__ in ("MatchAs", "MatchStar") and getattr(node, "name", None):
            bound_names.add(str(getattr(node, "name")))
        elif type(node).__name__ == "MatchMapping" and getattr(node, "rest", None):
            bound_names.add(str(getattr(node, "rest")))

    out: List[Diagnostic] = []
    seen_missing: Set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Load)
            and node.id in _KNOWN_EXTERNAL_SYMBOLS
            and node.id not in bound_names
            and node.id not in seen_missing
        ):
            seen_missing.add(node.id)
            out.append(
                Diagnostic(
                    "ERROR",
                    "PY001_UNIMPORTED_SYMBOL",
                    f_label,
                    getattr(node, "lineno", 1),
                    f"[客户端 PY001] 使用了未导入/未定义的标识符 `{node.id}`（运行必抛 `NameError: name '{node.id}' is not defined`，请补齐对应 `import` 或改用当前文件已导入符号）",
                )
            )
    return out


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
    """判断 `'RPA日期'` 是否为空字符串 `''`（日期区间拼串同样须带前导英文单引号，不再豁免）。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value == ""
    if isinstance(node, ast.IfExp):
        return _expr_is_exempt_rpa_date(node.body) and _expr_is_exempt_rpa_date(node.orelse)
    return False


def _find_unsafe_calls_in_expr(expr: ast.AST) -> List[ast.Call]:
    """检查顶层赋值表达式中是否包含非白名单的执行性函数调用（放行单层装饰器函数引用包装）。"""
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
            # 放行顶层纯函数包装 `fn = _logged_stage('阶段')(fn)`（无外部副作用）
            if (
                isinstance(n.func, ast.Call)
                and len(n.args) == 1
                and not n.keywords
                and isinstance(n.args[0], (ast.Name, ast.Attribute))
                and all(isinstance(a, ast.Constant) for a in n.func.args)
                and all(isinstance(kw.value, ast.Constant) for kw in n.func.keywords)
            ):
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


def _stmt_always_terminates(stmts: List[ast.stmt]) -> bool:
    """保守判断语句序列是否必然以 `return` 或 `raise` 终止（用于精准捕获隐式 fall-off 返回 None）。"""
    for stmt in reversed(stmts):
        if isinstance(stmt, (ast.Return, ast.Raise)):
            return True
        if isinstance(stmt, ast.If):
            if stmt.orelse and _stmt_always_terminates(stmt.body) and _stmt_always_terminates(stmt.orelse):
                return True
            return False
        if isinstance(stmt, ast.Try):
            body_ok = _stmt_always_terminates(stmt.body)
            handlers_ok = all(_stmt_always_terminates(h.body) for h in stmt.handlers) if stmt.handlers else True
            if body_ok and handlers_ok:
                return True
            if stmt.finalbody and _stmt_always_terminates(stmt.finalbody):
                return True
            return False
        if isinstance(stmt, ast.With):
            return _stmt_always_terminates(stmt.body)
        return False
    return False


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


def _extract_project_dispatch_calls(
    start_exec_path: Path,
) -> Tuple[Dict[str, List[Tuple[str, ast.Call]]], List[Tuple[str, ast.Call]], bool]:
    """读取同目录 `start_execute.py` 中的业务子流程调度调用（支持幂等块动态反推任意入口名与三态 `is None` 检测）。"""
    by_mod: Dict[str, List[Tuple[str, ast.Call]]] = {}
    all_calls: List[Tuple[str, ast.Call]] = []
    has_tristate_none = False
    if not start_exec_path.is_file():
        return by_mod, all_calls, has_tristate_none
    try:
        tree = _parse_ast_quiet(start_exec_path.read_text(encoding="utf-8-sig"), filename=str(start_exec_path))
    except Exception:
        return by_mod, all_calls, has_tristate_none

    stdlib_set = set(getattr(sys, "stdlib_module_names", set())) | _STDLIB_AND_COMMON_DEPS
    mod_aliases: Dict[str, str] = {}
    func_aliases: Dict[str, Tuple[str, str]] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for op, cmp_v in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Is, ast.IsNot)) and isinstance(cmp_v, ast.Constant) and cmp_v.value is None:
                    has_tristate_none = True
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

    def _local_ref(expr: ast.AST) -> Optional[Tuple[str, str]]:
        if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
            if expr.value.id in mod_aliases:
                return (mod_aliases[expr.value.id], expr.attr)
        elif isinstance(expr, ast.Name) and expr.id in func_aliases:
            return func_aliases[expr.id]
        return None

    # 追踪静态元组表中携带的本地业务函数引用（如 `for key, fn in [('...', mod.export_fn)]: fn(...)`）
    tuple_table_funcs: Dict[str, List[Tuple[str, str]]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if isinstance(node.value, (ast.List, ast.Tuple)):
                refs: List[Tuple[str, str]] = []
                for elt in node.value.elts:
                    if isinstance(elt, (ast.Tuple, ast.List)):
                        for sub_e in elt.elts:
                            r = _local_ref(sub_e)
                            if r:
                                refs.append(r)
                if refs:
                    tuple_table_funcs[node.targets[0].id] = refs

    loop_fn_vars: Dict[str, List[Tuple[str, str]]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.For) and isinstance(node.target, ast.Tuple) and isinstance(node.iter, ast.Name):
            if node.iter.id in tuple_table_funcs:
                for t_elt in node.target.elts:
                    if isinstance(t_elt, ast.Name):
                        loop_fn_vars[t_elt.id] = tuple_table_funcs[node.iter.id]

    idem_dispatched: Set[Tuple[str, str]] = set()

    def _is_idem(c: ast.Call) -> bool:
        dn = _get_dotted_name(c.func)
        return dn.endswith("dete_exec_msg_sub") or dn.endswith("deter_exe_msg")

    def _stmt_starts_idem(st: ast.stmt) -> bool:
        if isinstance(st, (ast.Assign, ast.Expr)) and isinstance(st.value, ast.Call):
            return _is_idem(st.value)
        if isinstance(st, ast.If):
            return any(isinstance(s, ast.Call) and _is_idem(s) for s in ast.walk(st.test))
        return False

    def _scan_stmts(stmts: List[ast.stmt]) -> None:
        in_idem = False
        for st in stmts:
            if _stmt_starts_idem(st):
                in_idem = True
                if isinstance(st, ast.If):
                    for s in ast.walk(st):
                        if isinstance(s, ast.Call):
                            r = _local_ref(s.func)
                            if r and not r[0].endswith(_HELPER_MOD_SUFFIXES):
                                idem_dispatched.add(r)
                continue
            if in_idem:
                if isinstance(st, (ast.For, ast.While, ast.FunctionDef)):
                    in_idem = False
                else:
                    for s in ast.walk(st):
                        if isinstance(s, ast.Call):
                            r = _local_ref(s.func)
                            if r and not r[0].endswith(_HELPER_MOD_SUFFIXES):
                                idem_dispatched.add(r)
                            elif isinstance(s.func, ast.Name) and s.func.id in loop_fn_vars:
                                for tf in loop_fn_vars[s.func.id]:
                                    if not tf[0].endswith(_HELPER_MOD_SUFFIXES):
                                        idem_dispatched.add(tf)
                    continue
            if isinstance(st, (ast.FunctionDef, ast.For, ast.While)):
                _scan_stmts(st.body)
            elif isinstance(st, ast.If):
                _scan_stmts(st.body)
                if st.orelse:
                    _scan_stmts(st.orelse)
            elif isinstance(st, ast.Try):
                _scan_stmts(st.body)
                for h in st.handlers:
                    _scan_stmts(h.body)

    _scan_stmts(tree.body)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        pairs: List[Tuple[str, str]] = []
        r = _local_ref(node.func)
        if r is not None:
            pairs.append(r)
        elif isinstance(node.func, ast.Name) and node.func.id in loop_fn_vars:
            pairs.extend(loop_fn_vars[node.func.id])

        for p_mod, p_fn in pairs:
            if _is_flow_entry_func_name(p_fn) or (p_mod, p_fn) in idem_dispatched:
                by_mod.setdefault(p_mod, []).append((p_fn, node))
                all_calls.append((p_fn, node))

    return by_mod, all_calls, has_tristate_none


_PARAM_ALIAS_GROUPS: Tuple[FrozenSet[str], ...] = (
    frozenset({"start_date", "date_start", "s_date", "begin_date"}),
    frozenset({"end_date", "date_end", "e_date"}),
    frozenset({"account", "p_account", "act"}),
    frozenset({"shop_name", "p_shop_name"}),
    frozenset({"shop_id", "shop_num", "p_shop_id", "p_shop_num"}),
    frozenset({"flow_name", "flow_key", "curr_process", "zd_opt_key", "process_name"}),
    frozenset({"cfg_data", "p_config", "config", "flow_cfg"}),
    frozenset({"data_range", "p_data_range"}),
)


def _entry_fn_compatible_with_start_execute_context(start_exec_path: Path, fn: ast.FunctionDef) -> bool:
    """当新子流程尚未挂载进 `start_execute.py` 时，检查其必填形参是否均可由 `start_execute.py` 调度作用域提供。"""
    if not start_exec_path.is_file():
        return False
    try:
        tree = _parse_ast_quiet(start_exec_path.read_text(encoding="utf-8-sig"), filename=str(start_exec_path))
    except Exception:
        return False

    se_fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "start"), None) or next(
        (n for n in tree.body if isinstance(n, ast.FunctionDef)), None
    )
    if se_fn is None:
        return False

    for_targets = {
        t.id
        for sub in ast.walk(se_fn)
        if isinstance(sub, ast.For)
        for t in ast.walk(sub.target)
        if isinstance(t, ast.Name)
    }
    se_vars: Set[str] = {
        a.arg
        for a in (
            list(getattr(se_fn.args, "posonlyargs", []))
            + list(se_fn.args.args)
            + list(se_fn.args.kwonlyargs)
        )
    }
    for sub in ast.walk(se_fn):
        if isinstance(sub, ast.Assign):
            for tgt in sub.targets:
                if isinstance(tgt, ast.Name) and tgt.id not in for_targets:
                    se_vars.add(tgt.id)

    expanded_se_vars = set(se_vars)
    for grp in _PARAM_ALIAS_GROUPS:
        if se_vars & grp:
            expanded_se_vars |= grp

    posonly = [a.arg for a in getattr(fn.args, "posonlyargs", [])]
    normal = [a.arg for a in fn.args.args]
    all_pos = posonly + normal
    num_req_pos = len(all_pos) - len(fn.args.defaults)
    req_kw = [a.arg for a, d in zip(fn.args.kwonlyargs, fn.args.kw_defaults) if d is None]
    required_params = all_pos[:num_req_pos] + req_kw
    return bool(required_params) and all(p in expanded_se_vars for p in required_params)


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


_END_DATE_VAR_NAMES = {"end_date", "end_day", "edate", "last_date", "stop_date"}
_ADD_COL_FILTER_SUFFIXES = ("筛选", "条件", "过滤")


def _extract_add_col_calls_keys(tree: ast.AST) -> List[Tuple[int, List[str]]]:
    """静态提取文件中每次 `add_excel_col(...)` 调用的行号与 `add_col` 字典静态字符串键列表。"""
    results: List[Tuple[int, List[str]]] = []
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
                slc = _unwrap_slice(sub.targets[0].slice)
                if isinstance(slc, ast.Constant) and isinstance(slc.value, str) and var_n in local_dicts:
                    if slc.value not in local_dicts[var_n]:
                        local_dicts[var_n].append(slc.value)

        for sub in ast.walk(fn):
            if not isinstance(sub, ast.Call):
                continue
            dn = _get_dotted_name(sub.func)
            if dn != "add_excel_col" and not dn.endswith(".add_excel_col"):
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
                    results.append((getattr(sub, "lineno", fn.lineno), keys))
            elif isinstance(arg_node, ast.Name) and arg_node.id in local_dicts:
                results.append((getattr(sub, "lineno", fn.lineno), list(local_dicts[arg_node.id])))
    return results


def _collect_name_ids(node: ast.AST) -> Set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _expr_has_next_day_offset(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and sub.id in ("timedelta", "opt_increment_datetime"):
            return True
        if isinstance(sub, ast.Attribute) and sub.attr in ("timedelta", "opt_increment_datetime"):
            return True
    return False


def _flatten_add_operands(node: ast.AST) -> List[ast.AST]:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _flatten_add_operands(node.left) + _flatten_add_operands(node.right)
    return [node]


def validate_single_flow_file(
    file_path: Path,
    role: str = "flow",
    expected_calls: Optional[List[Tuple[str, ast.Call]]] = None,
    enforce_rpa_date_error: bool = True,
    check_helper_bloat: bool = True,
    has_tristate_none: Optional[bool] = None,
) -> List[Diagnostic]:
    """对单个信鸽 `.py` 文件执行静态合规检查（支持 `role='flow'` 业务子流程与 `role='utility'` 本地工具模块）。"""
    diags: List[Diagnostic] = []
    f_label = str(file_path)
    strict_new_flow = bool(check_helper_bloat)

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

    source_lines = source.splitlines()
    effective_code_lines = sum(1 for ln in source_lines if ln.strip() and not ln.lstrip().startswith("#"))
    doc_const_ids = _collect_docstring_const_ids(tree)
    has_mte_replace_guard = "mteReplace" in source
    has_openpyxl_text_format = _ast_sets_openpyxl_text_format(tree)
    diags.extend(_check_unimported_known_symbols(tree, f_label))

    is_framework_file = file_path.name in _FRAMEWORK_PY_FILES
    is_helper_mod_name = any(file_path.stem.endswith(suf) for suf in _HELPER_MOD_SUFFIXES)
    has_flow_entry_in_body = any(
        isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_flow_entry_func_name(s.name)
        for s in tree.body
    )
    is_business_flow = (
        role == "flow"
        and not is_framework_file
        and not is_helper_mod_name
        and (has_flow_entry_in_body or bool(expected_calls))
    )

    # 2. 导入检查：禁留 xbot / 嵌套 a*.a*，收集 Session / zweb 变量，并在新代码模式拦截 typing / __future__ 口音
    session_vars: Set[str] = set()
    zweb_vars: Set[str] = {"web"}
    zweb_page_vars: Set[str] = {"page", "web_page", "webpage", "browser_page"}
    reported_type_accent = False
    has_zipfile_import = False
    # 记录从 a8509353705923231744 导入的源码必崩/静默失效函数别名及模块别名
    _BUGGY_BASE_PACK_APIS = {
        ("a8509353705923231744.data_module", "tran_dict"): (
            "`a8509353705923231744.data_module.tran_dict` 源码存在赋值写反 Bug（把 `=` 错写成 `==` 导致完全静默失效），请改用原生 Python 字典转换"
        ),
        ("a8509353705923231744.excel_module", "ass_excel_data"): (
            "`a8509353705923231744.excel_module.ass_excel_data` 源码漏初始化 `zd_excel_list_data` 必抛 `NameError`，请改用 `data_module.LIST_dic_list` 或 `openpyxl`"
        ),
        ("a8509353705923231744.excel_module", "split_excel_col"): (
            "`a8509353705923231744.excel_module.split_excel_col` 源码漏 `enumerate` 且写死 `last_row=2` 必崩，请改用原生 Python / `openpyxl` 实现"
        ),
    }
    buggy_func_aliases: Dict[str, str] = {}
    buggy_mod_aliases: Dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name
                root_mod = mod.split(".")[0]
                if mod in ("a8509353705923231744.data_module", "a8509353705923231744.excel_module"):
                    buggy_mod_aliases[alias.asname or mod] = mod
                if root_mod == "zipfile":
                    has_zipfile_import = True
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
                if strict_new_flow and role == "flow" and root_mod == "typing" and not reported_type_accent:
                    reported_type_accent = True
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "MODEL_ACCENT_TYPE_ANNOTATIONS",
                            f_label,
                            node.lineno,
                            "新生成业务子流程禁止引入 `typing` 或类型注解（去模型口音硬锁：保持贵司原生直白 Python 写法，不写 `: str` / `-> bool`）",
                        )
                    )
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root_mod = mod.split(".")[0] if mod else ""
            imported_names = [a.name for a in node.names]
            if mod in ("a8509353705923231744.data_module", "a8509353705923231744.excel_module"):
                for al in node.names:
                    reason = _BUGGY_BASE_PACK_APIS.get((mod, al.name))
                    if reason:
                        buggy_func_aliases[al.asname or al.name] = reason
                        diags.append(
                            Diagnostic(
                                "ERROR" if strict_new_flow else "WARN",
                                "BASE_PACK_BUGGY_API",
                                f_label,
                                node.lineno,
                                f"禁止导入公共包故障函数：{reason}",
                            )
                        )
            elif mod == "a8509353705923231744":
                for al in node.names:
                    if al.name in ("data_module", "excel_module"):
                        buggy_mod_aliases[al.asname or al.name] = f"a8509353705923231744.{al.name}"
            if root_mod == "zipfile":
                has_zipfile_import = True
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
            if strict_new_flow and role == "flow":
                if (mod == "__future__" and "annotations" in imported_names) or root_mod == "typing":
                    if not reported_type_accent:
                        reported_type_accent = True
                        diags.append(
                            Diagnostic(
                                "ERROR",
                                "MODEL_ACCENT_TYPE_ANNOTATIONS",
                                f_label,
                                node.lineno,
                                f"禁止导入 `from {mod} import ...`（去模型口音硬锁：信鸽业务子流程不写 `from __future__ import annotations`、`typing` 或类型注解）",
                            )
                        )
                if root_mod == "tempfile" and any(n in ("NamedTemporaryFile", "TemporaryDirectory") for n in imported_names):
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "MODEL_ACCENT_DEFENSIVE_BLOAT",
                            f_label,
                            node.lineno,
                            "禁止在业务子流程中引入 `NamedTemporaryFile` / `TemporaryDirectory` 做过度原子落盘包装，请直接写入 `folder_create` 目录并校验文件存在且大小 > 0",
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

    # 3. 顶层结构、重复定义（PY008）、入口动态契约、模型口音硬锁与未保护顶层调用检查
    top_func_defs: Dict[str, ast.FunctionDef] = {}
    flow_entry_defs: Dict[str, ast.FunctionDef] = {}
    private_helper_defs: Dict[str, ast.FunctionDef] = {}
    top_scalar_consts: Dict[str, int] = {}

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
                if stmt.name in top_func_defs:
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "PY008_DUP_FUNC_DEF",
                            f_label,
                            stmt.lineno,
                            f"[客户端 PY008] 同一文件内重复定义了同名函数 `def {stmt.name}`（首次定义于 L{top_func_defs[stmt.name].lineno}），后者将静默覆盖前者",
                        )
                    )
                top_func_defs[stmt.name] = stmt
                if _is_flow_entry_func_name(stmt.name):
                    flow_entry_defs[stmt.name] = stmt
                elif stmt.name.startswith("_") and not stmt.name.startswith("__"):
                    private_helper_defs[stmt.name] = stmt
                if is_business_flow:
                    lname_fn = stmt.name.lower()
                    if "wps_com" in lname_fn or ("add_excel_col" in lname_fn and stmt.name != "add_excel_col"):
                        diags.append(
                            Diagnostic(
                                "ERROR" if strict_new_flow else "WARN",
                                "BYPASS_OFFICIAL_ADD_EXCEL_COL",
                                f_label,
                                stmt.lineno,
                                f"禁止在业务子流程内手写私有兼容函数 `{stmt.name}()` 绕过官方 `add_excel_col`（官方函数内置 `mteReplace`/`mteChange` 入库清洗且属客户端 `RP004-J` critical 必审项；开发机无 WPS 仅影响本机单测，正式代码必须直接调用 `add_excel_col`）",
                            )
                        )
            if strict_new_flow and is_business_flow:
                nested_stack = list(stmt.body)
                while nested_stack:
                    cur_n = nested_stack.pop(0)
                    if isinstance(cur_n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        diags.append(
                            Diagnostic(
                                "ERROR",
                                "MODEL_ACCENT_NESTED_DEF",
                                f_label,
                                cur_n.lineno,
                                f"禁止在业务主函数内套娃定义嵌套闭包函数 `{cur_n.name}()`（去模型口音硬锁：请直接按顺序就近编写请求头/参数，或直接导入调用同目录既有加签/工具模块）",
                            )
                        )
                        continue
                    if isinstance(cur_n, ast.ClassDef):
                        continue
                    nested_stack.extend(ast.iter_child_nodes(cur_n))
            continue
        if isinstance(stmt, ast.ClassDef):
            if strict_new_flow and role == "flow":
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "MODEL_ACCENT_DEFENSIVE_BLOAT",
                        f_label,
                        stmt.lineno,
                        f"业务子流程禁止定义冗余类 `class {stmt.name}`（去模型口音硬锁：请直接按顺序在入口函数内编写流程逻辑）",
                    )
                )
            continue
        if _is_main_guard(stmt):
            if is_business_flow:
                has_lambda_patch = any(
                    isinstance(sub, ast.Assign)
                    and isinstance(sub.value, ast.Lambda)
                    and any(isinstance(t, ast.Name) and t.id in ("save_msg", "data_storage", "deter_exe_msg") for t in sub.targets)
                    for sub in ast.walk(stmt)
                )
                if strict_new_flow or has_lambda_patch:
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "UNCOMMENTED_MAIN_DEBUG_BLOCK",
                            f_label,
                            stmt.lineno,
                            "底部 `if __name__ == '__main__':` 单测调试块尚未 `#` 注释（单测时外层 `__main__` 可防 `main.py` 导入误执行，但交付/上线前请整块保持紧贴 `#` 注释，避免 `save_msg = lambda` 触发客户端审查 `PY008` 同名覆盖扣分）",
                        )
                    )
            continue
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            val = stmt.value
            if val is None:
                continue
            # 收集模块顶层短标量全大写常量（豁免 FLOW_NAME 及超长 schema 字典/百列配置）
            assign_targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if len(assign_targets) == 1 and isinstance(assign_targets[0], ast.Name):
                cname = assign_targets[0].id
                if (
                    file_path.name != "main.py"
                    and isinstance(val, ast.Lambda)
                    and cname in ("save_msg", "data_storage", "deter_exe_msg")
                ):
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "UNGUARDED_TOPLEVEL_CALL",
                            f_label,
                            stmt.lineno,
                            f"模块顶层存在未注释的调试桩覆写 `{cname} = lambda ...`（发布或被 `start_execute.py` 导入前，请将底部 `### 测试` 块全部重新 `#` 注释，否则 `import` 时会破坏公共入库/消息函数）",
                        )
                    )
                    continue
                if cname.isupper() and len(cname) >= 3 and not cname.startswith("__") and cname != "FLOW_NAME":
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
                uc_name = _get_dotted_name(uc.func)
                if uc_name in _WARN_ONLY_TOPLEVEL_CALLS:
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "UNGUARDED_TOPLEVEL_CALL",
                            f_label,
                            uc.lineno,
                            f"模块顶层存在时间获取调用 `{_short_expr(uc, 80)}`（建议移入函数内，避免跨天运行日期固化）",
                        )
                    )
                elif file_path.name != "main.py":
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "UNGUARDED_TOPLEVEL_CALL",
                            f_label,
                            uc.lineno,
                            f"模块顶层存在未注释的调试/执行调用 `{_short_expr(uc, 80)}`（发布或被 `start_execute.py` 导入前，请将底部 `### 测试` 块全部重新 `#` 注释，否则 `import` 时会在导入期误执行）",
                        )
                    )
            continue

        # 其余顶层语句（裸 Expr 函数调用、For/While/With/If 等）扫描全部调用
        if file_path.name != "main.py":
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "UNGUARDED_TOPLEVEL_CALL",
                        f_label,
                        stmt.lineno,
                        f"模块顶层存在未注释的调试/执行调用 `{_short_expr(stmt.value, 80)}`（发布或被 `start_execute.py` 导入前，请将底部 `### 测试` 块全部重新 `#` 注释，否则 `import` 时会在导入期误执行）",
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
                            f"模块顶层控制块内存在未注释的调试/执行调用 `{_short_expr(first_c, 80)}`（发布或被 `start_execute.py` 导入前，请将底部 `### 测试` 块全部重新 `#` 注释，否则 `import` 时会在导入期误执行）",
                        )
                    )

    # 去模型口音硬锁：检查函数/变量类型注解（仅 --mode file / 新生成 *_temp.py）
    if strict_new_flow and role == "flow" and not reported_type_accent:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                all_args = (
                    list(getattr(node.args, "posonlyargs", []))
                    + list(node.args.args)
                    + list(node.args.kwonlyargs)
                )
                if node.args.vararg:
                    all_args.append(node.args.vararg)
                if node.args.kwarg:
                    all_args.append(node.args.kwarg)
                if node.returns is not None or any(a.annotation is not None for a in all_args):
                    reported_type_accent = True
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "MODEL_ACCENT_TYPE_ANNOTATIONS",
                            f_label,
                            node.lineno,
                            f"函数 `def {node.name}(...)` 包含类型注解（去模型口音硬锁：请移除所有 `: str` / `-> bool` 等类型标注，保持贵司原生直白签名）",
                        )
                    )
                    break
            elif isinstance(node, ast.AnnAssign):
                reported_type_accent = True
                diags.append(
                    Diagnostic(
                        "ERROR",
                        "MODEL_ACCENT_TYPE_ANNOTATIONS",
                        f_label,
                        node.lineno,
                        "检测到变量类型注解（如 `x: str = ...`）（去模型口音硬锁：请直接写普通赋值 `x = ...`）",
                    )
                )
                break

    if role == "flow":
        # 动态适配目标工程 `start_execute.py` 的实际调度签名（兼容 5/6/7/9/11 参及自定义入口名）
        mod_calls = expected_calls
        sibling_calls: List[Tuple[str, ast.Call]] = []
        se_tristate = has_tristate_none
        if mod_calls is None or se_tristate is None:
            se_candidate = file_path.parent / "start_execute.py"
            if se_candidate.is_file():
                by_mod, sibling_calls, det_tristate = _extract_project_dispatch_calls(se_candidate)
                if mod_calls is None:
                    mod_calls = by_mod.get(file_path.stem)
                if se_tristate is None:
                    se_tristate = det_tristate
        se_tristate = bool(se_tristate)

        active_entry_fns: Dict[str, ast.FunctionDef] = {}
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
                    active_entry_fns[req_fn_name] = target_fn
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
                active_entry_fns[entry_fn.name] = entry_fn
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
                    compat_any = any(
                        _validate_call_against_funcdef(sc_node, entry_fn)[0]
                        for _, sc_node in sibling_calls
                    )
                    if not compat_any and not _entry_fn_compatible_with_start_execute_context(
                        file_path.parent / "start_execute.py", entry_fn
                    ):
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

        # 去模型口音检查 1：常规流（<250 行）或主入口空壳（<30 行）禁拆 >=2 个单次 `_xxx` 私有函数
        if strict_new_flow and len(private_helper_defs) >= 2:
            main_entry = next(iter(active_entry_fns.values()), None)
            entry_span = (
                (getattr(main_entry, "end_lineno", main_entry.lineno) - main_entry.lineno + 1)
                if main_entry is not None
                else 0
            )
            if effective_code_lines < 250 or (main_entry is not None and entry_span < 30):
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
                            "常规信鸽子流程（<250 行）必须在单个 `def start(...)` 内按步骤顺序直写，请拍平内联",
                        )
                    )

        # 去模型口音检查 2：顶层禁止堆砌 >=3 个仅单次使用的短标量全局常量（已豁免 FLOW_NAME）
        if strict_new_flow and len(top_scalar_consts) >= 3:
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
                        "模块顶层保持极简（仅保留 `web = zweb()` 及可选 `FLOW_NAME`），URL/常量请就近定义在 `start()` 对应步骤内",
                    )
                )

        # 返回值契约双检：① 抓漏写 return 的隐式 fall-off（PY003 / 第7节第2条）；② 上下文感知显式 return None
        if active_entry_fns:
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

            for ef_name, ef_node in active_entry_fns.items():
                direct_rets = list(_iter_direct_returns(ef_node))
                # 1) 隐式漏 return（无 return 语句，或主干末尾 fall-off 未以 return/raise 终止）
                if not _stmt_always_terminates(ef_node.body):
                    if strict_new_flow or len(direct_rets) > 0:
                        diags.append(
                            Diagnostic(
                                "ERROR" if strict_new_flow else "WARN",
                                "FLOW_IMPLICIT_NONE_RETURN",
                                f_label,
                                getattr(ef_node, "end_lineno", ef_node.lineno),
                                f"[客户端 PY003] 业务入口 `def {ef_name}(...)` 缺少兜底 `return True/False`（存在隐式 fall-off 返回 `None` 路径），将导致 `start_execute.py` 的 `result == True` 永假",
                            )
                        )
                # 2) 显式 return None：仅在未采用三态 is None 协议的新代码模式下告警
                if strict_new_flow and not se_tristate:
                    for ret_node in direct_rets:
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
                                    f"业务入口 `def {ef_name}(...)` 显式返回了 `None`（`{_short_expr(ret_node, 60)}`），但当前工程未检测到 `is None` 三态承接：请默认返回 `True` 或 `False`",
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

    # 4.5 预扫 `with ...open(...)`、返回 `page` 的辅助函数、过度防御体操与官方客户端规则（PY001/002/006、RP004）
    with_open_call_ids: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.With):
            for item in node.items:
                for sub in ast.walk(item.context_expr):
                    if isinstance(sub, ast.Call):
                        with_open_call_ids.add(id(sub))

    # 找出返回页面对象的登录/切店辅助函数，其内部 web.open() 属于交由调用方关闭的正常模式
    page_factory_open_lines: Set[int] = set()
    for fn_node in top_func_defs.values():
        opened_vars: Dict[str, int] = {}
        for sub in ast.walk(fn_node):
            if isinstance(sub, ast.Assign) and isinstance(sub.value, ast.Call):
                if isinstance(sub.value.func, ast.Attribute) and sub.value.func.attr == "open":
                    recv_n = _get_dotted_name(sub.value.func.value)
                    if recv_n in zweb_vars:
                        for t in sub.targets:
                            if isinstance(t, ast.Name):
                                opened_vars[t.id] = sub.value.lineno
        if opened_vars:
            for sub in ast.walk(fn_node):
                if isinstance(sub, ast.Return) and isinstance(sub.value, ast.Name) and sub.value.id in opened_vars:
                    page_factory_open_lines.add(opened_vars[sub.value.id])

    # 去模型口音：主入口前 25 行网关式入参格式/非空校验体操预警（仅 --mode file / 新业务子流程严格档）
    if strict_new_flow and is_business_flow and active_entry_fns:
        _TRUSTED_PARAM_KWS = ("account", "shop_name", "start_date", "end_date", "date_start", "date_end")
        for ef_node in active_entry_fns.values():
            head_limit_line = ef_node.lineno + 25
            entry_params = {
                a.arg
                for a in (
                    list(getattr(ef_node.args, "posonlyargs", []))
                    + list(ef_node.args.args)
                    + list(ef_node.args.kwonlyargs)
                )
            }
            strptime_vars: Set[str] = set()
            for st in ef_node.body:
                if st.lineno > head_limit_line:
                    break
                if isinstance(st, ast.Assign) and st.value is not None:
                    val_s = _short_expr(st.value, 100)
                    if "strptime" in val_s:
                        for t in st.targets:
                            if isinstance(t, ast.Name):
                                strptime_vars.add(t.id)
                    continue
                if not isinstance(st, ast.If):
                    continue
                has_raise = any(isinstance(sub, ast.Raise) for sub in ast.walk(ast.Module(body=st.body, type_ignores=[])))
                if not has_raise:
                    continue
                test_s = _short_expr(st.test, 160)
                is_input_guard = False
                # 1) .isoformat() != 日期格式反验
                if ".isoformat()" in test_s and ("!=" in test_s or "==" in test_s):
                    is_input_guard = True
                # 2) strptime 派生的起止日期倒挂/跨度校验，或直接对入口日期做 > / < 校验
                elif any(isinstance(n, ast.Compare) for n in ast.walk(st.test)):
                    date_vars = strptime_vars | {p for p in entry_params if "date" in p.lower()}
                    for n in ast.walk(st.test):
                        if isinstance(n, ast.Compare) and any(isinstance(op, (ast.Gt, ast.Lt)) for op in n.ops):
                            used_ids = {x.id for x in ast.walk(n) if isinstance(x, ast.Name)}
                            if len(used_ids & date_vars) >= 2:
                                is_input_guard = True
                                break
                # 3) 对可信入口形参（account/shop_name/start_date/end_date）做 not <param> 或 isinstance 校验
                if not is_input_guard:
                    for sub in ast.walk(st.test):
                        if (
                            isinstance(sub, ast.UnaryOp)
                            and isinstance(sub.op, ast.Not)
                            and isinstance(sub.operand, ast.Name)
                            and sub.operand.id in entry_params
                            and any(kw in sub.operand.id.lower() for kw in _TRUSTED_PARAM_KWS)
                        ):
                            is_input_guard = True
                            break
                        if (
                            isinstance(sub, ast.Call)
                            and _get_dotted_name(sub.func) == "isinstance"
                            and sub.args
                            and isinstance(sub.args[0], ast.Name)
                            and sub.args[0].id in entry_params
                        ):
                            is_input_guard = True
                            break
                if is_input_guard:
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "MODEL_ACCENT_INPUT_VALIDATION",
                            f_label,
                            st.lineno,
                            "入口参数由上游 `main.py` + `paramItal` 可信传入，无需在子流程开头编写网关式入参格式/非空校验体操",
                        )
                    )
                    break

    # 去模型口音：检测密集 isinstance(..., bool)、手写 zipfile 验 .xlsx、过度 try...except
    if strict_new_flow and role == "flow" and not is_framework_file and not is_helper_mod_name:
        bool_isinstance_lines: List[int] = []
        xlsx_zipfile_line: Optional[int] = None
        over_try_lines: List[int] = []
        has_real_zip_literal = False

        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_const_ids:
                s_low = node.value.strip().lower()
                if s_low.endswith(".zip") or ".zip?" in s_low:
                    has_real_zip_literal = True
            elif isinstance(node, ast.Call) and _get_dotted_name(node.func) == "isinstance" and len(node.args) >= 2:
                arg2_s = _short_expr(node.args[1], 40)
                if "bool" in arg2_s:
                    bool_isinstance_lines.append(node.lineno)
            elif has_zipfile_import and isinstance(node, ast.Call) and _get_dotted_name(node.func) in ("zipfile.ZipFile", "ZipFile"):
                if xlsx_zipfile_line is None:
                    xlsx_zipfile_line = node.lineno
            elif isinstance(node, ast.Try) and not node.finalbody:
                over_try_lines.append(node.lineno)

        if len(bool_isinstance_lines) >= 3:
            diags.append(
                Diagnostic(
                    "ERROR",
                    "MODEL_ACCENT_DEFENSIVE_BLOAT",
                    f_label,
                    bool_isinstance_lines[0],
                    f"检测到 {len(bool_isinstance_lines)} 处密集 `isinstance(..., bool)` 防御性类型体操（去模型口音硬锁：请直接按信鸽简洁风格使用参数与字典值）",
                )
            )
        if xlsx_zipfile_line is not None and not has_real_zip_literal:
            diags.append(
                Diagnostic(
                    "ERROR",
                    "MODEL_ACCENT_DEFENSIVE_BLOAT",
                    f_label,
                    xlsx_zipfile_line,
                    "禁止用 `zipfile.ZipFile` 手工拆包校验 `.xlsx` 内部 XML（去模型口音硬锁：确认下载文件存在且 `os.path.getsize(file_path) > 0` 即可）",
                )
            )
        if len(over_try_lines) >= 4:
            diags.append(
                Diagnostic(
                    "WARN",
                    "MODEL_ACCENT_OVER_TRY_EXCEPT",
                    f_label,
                    over_try_lines[0],
                    f"业务子流程包含 {len(over_try_lines)} 个非 `finally` 清理用途的 `try...except` 块（贵司原生风格：子流程主干直接执行并 `raise ValueError(...)`，由外层 `start_execute.py` 统一重试）",
                )
            )

    # PY001 / PY002 / PY006：异常类名拼错、静默吞错、裸比较语句
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            # PY001: except exception: / ValueErroe
            if node.type is not None:
                exc_name = _get_dotted_name(node.type)
                if exc_name.lower() in _BAD_EXCEPT_TYPOS and exc_name != _BAD_EXCEPT_TYPOS[exc_name.lower()]:
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "PY001_BAD_EXCEPT_NAME",
                            f_label,
                            node.lineno,
                            f"[客户端 PY001] 异常类名 `{exc_name}` 拼写错误，应为 `{_BAD_EXCEPT_TYPOS[exc_name.lower()]}`（进入异常分支必报 NameError）",
                        )
                    )
            # PY002: 裸 except / except Exception 仅 pass/break/打日志静默吞错
            is_broad_exc = node.type is None or _get_dotted_name(node.type) in ("Exception", "BaseException")
            if is_broad_exc and node.body:
                has_control_or_state = False
                for st in ast.walk(ast.Module(body=node.body, type_ignores=[])):
                    if isinstance(st, (ast.Raise, ast.Return, ast.Assign, ast.AugAssign)):
                        has_control_or_state = True
                        break
                    if isinstance(st, ast.Call):
                        fn_s = _get_dotted_name(st.func)
                        # 非纯日志/打印/睡眠调用视为有实质恢复动作
                        if not any(
                            fn_s.endswith(suf)
                            for suf in (".info", ".warn", ".warning", ".error", ".debug", ".exception", "print", "sleep")
                        ):
                            has_control_or_state = True
                            break
                if not has_control_or_state:
                    # 豁免明确标注了统计降级或显式注释“可选/忽略/清理”的 except 块
                    ctx_start = max(0, node.lineno - 4)
                    ctx_end = min(len(source_lines), getattr(node, "end_lineno", node.lineno + 3))
                    ctx_txt = "\n".join(source_lines[ctx_start:ctx_end])
                    is_optional_cleanup = any(
                        kw in ctx_txt
                        for kw in ("stat", "统计", "可选", "清理", "关闭", "close", "quit", "ignore", "忽略", "兜底")
                    )
                    if not is_optional_cleanup and role == "flow":
                        diags.append(
                            Diagnostic(
                                "ERROR" if strict_new_flow else "WARN",
                                "PY002_SILENT_EXCEPT",
                                f_label,
                                node.lineno,
                                "[客户端 PY002 critical] 宽泛 `except` 块内仅 `pass`/`break`/打日志且未抛错或返回失败，存在静默吞噬异常风险",
                            )
                        )
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Compare):
            diags.append(
                Diagnostic(
                    "ERROR" if strict_new_flow else "WARN",
                    "PY006_COMPARE_STMT",
                    f_label,
                    node.lineno,
                    f"[客户端 PY006] 独立比较语句 `{_short_expr(node.value, 60)}` 无任何副作用，疑似将赋值 `=` 误写为 `==`",
                )
            )

    # 5. 检查 `'RPA日期'`、SDK 必崩地雷（`page.download`/`add_excel_col`/`wait_element`）、`RP004` 联动、timeout、open/close、SC002/MT001
    open_lines: List[int] = []
    has_close_call = False
    reported_sensitive_lines: Set[Tuple[int, str]] = set()
    rpa_date_level = "ERROR" if enforce_rpa_date_error else "WARN"
    check_rpa_date = strict_new_flow or enforce_rpa_date_error

    # RP004 联动追踪状态
    add_excel_col_calls: List[Tuple[int, bool]] = []  # (lineno, is_two_tuple_unpacked)
    data_storage_calls: List[Tuple[int, bool, bool]] = []  # (lineno, has_row_sum, has_head_data)
    has_opt_diff_date = False
    has_opt_inc_date = False
    has_deter_exe_msg_call = False
    has_save_msg_call = False

    # 建立 Call -> 父 Assign 映射以便检查 `zd_row_count, zd_gauge_data = add_excel_col(...)`，并收集 `add_col` 字典与变量以覆盖老工程 `'日期'` 键单引号检查
    call_assign_target_len: Dict[int, int] = {}
    add_col_var_names: Set[str] = set()
    add_col_dict_ids: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            if len(node.targets) == 1 and isinstance(node.targets[0], (ast.Tuple, ast.List)):
                call_assign_target_len[id(node.value)] = len(node.targets[0].elts)
            else:
                call_assign_target_len[id(node.value)] = 1
        if isinstance(node, ast.Call):
            dn_c = _get_dotted_name(node.func)
            if dn_c == "add_excel_col" or dn_c.endswith(".add_excel_col"):
                ac_arg: Optional[ast.AST] = None
                for kw in node.keywords:
                    if kw.arg == "add_col":
                        ac_arg = kw.value
                        break
                if ac_arg is None and len(node.args) >= 2:
                    ac_arg = node.args[1]
                if isinstance(ac_arg, ast.Dict):
                    add_col_dict_ids.add(id(ac_arg))
                elif isinstance(ac_arg, ast.Name):
                    add_col_var_names.add(ac_arg.id)
    if add_col_var_names:
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Dict)
                and any(isinstance(t, ast.Name) and t.id in add_col_var_names for t in node.targets)
            ):
                add_col_dict_ids.add(id(node.value))

    for node in ast.walk(tree):
        # 5a) 字典字面量 {'RPA日期': val}（及传给 add_excel_col 的 {'日期': val}）
        if check_rpa_date and isinstance(node, ast.Dict):
            is_add_col_dict = id(node) in add_col_dict_ids
            if is_add_col_dict or not has_openpyxl_text_format:
                for dk, dv in zip(node.keys, node.values):
                    if (
                        isinstance(dk, ast.Constant)
                        and (dk.value == "RPA日期" or (dk.value == "日期" and is_add_col_dict))
                        and dv is not None
                    ):
                        if not _expr_starts_with_single_quote(dv, quoted_vars) and not _expr_is_exempt_rpa_date(dv):
                            diags.append(
                                Diagnostic(
                                    rpa_date_level,
                                    "RPA_DATE_MISSING_QUOTE",
                                    f_label,
                                    dv.lineno,
                                    f"构造 `'{dk.value}'` 列值 `{_short_expr(dv, 60)}` 缺少前导英文单引号 `\"'\"`（分天单日/累计快照写 `\"'\" + date_var`，区间范围写 `f\"'{{start_date}}~{{end_date}}\"`，防止 Excel/WPS 自动转换格式）",
                                )
                            )

        # 5b) 下标赋值 d['RPA日期'] = val & RP004-F execute_tag 顺序检查
        elif isinstance(node, ast.Assign):
            if check_rpa_date:
                for t in node.targets:
                    if isinstance(t, ast.Subscript):
                        slc = _unwrap_slice(t.slice)
                        is_add_col_sub = isinstance(t.value, ast.Name) and t.value.id in add_col_var_names
                        if not (is_add_col_sub or not has_openpyxl_text_format):
                            continue
                        if isinstance(slc, ast.Constant) and (
                            slc.value == "RPA日期" or (slc.value == "日期" and is_add_col_sub)
                        ):
                            if not _expr_starts_with_single_quote(node.value, quoted_vars) and not _expr_is_exempt_rpa_date(node.value):
                                diags.append(
                                    Diagnostic(
                                        rpa_date_level,
                                        "RPA_DATE_MISSING_QUOTE",
                                        f_label,
                                        node.lineno,
                                        f"赋值 `['{slc.value}'] = {_short_expr(node.value, 60)}` 缺少前导英文单引号 `\"'\"`（分天单日/累计快照写 `f\"'{{date_var}}\"`，区间范围写 `f\"'{{start_date}}~{{end_date}}\"`）",
                                    )
                                )
            if role == "flow" and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                if node.targets[0].id == "execute_tag":
                    expr_txt = _short_expr(node.value, 140)
                    p_acc = expr_txt.find("account")
                    p_shop = expr_txt.find("shop_name")
                    p_flow = expr_txt.find("flow_name")
                    if p_acc != -1 and p_shop != -1 and p_flow != -1 and not (p_acc < p_shop < p_flow):
                        diags.append(
                            Diagnostic(
                                "ERROR" if strict_new_flow else "WARN",
                                "RP004_EXEC_TAG_ORDER",
                                f_label,
                                node.lineno,
                                f"[客户端 RP004-F critical] `execute_tag` 拼接顺序应严格为 `账号 -> 店铺 -> 流程KEY`（如 `f'{{account}}-{{shop_name}}-{{flow_name}}-{{tem_date}}'`），当前为 `{expr_txt}`",
                            )
                        )

        # 5c) 函数调用检查：SDK 必崩雷、RP004、timeout、zweb .open/.close
        elif isinstance(node, ast.Call):
            fn_dotted = _get_dotted_name(node.func)
            fn_tail = fn_dotted.split(".")[-1] if fn_dotted else ""

            if fn_tail == "opt_difference_date":
                has_opt_diff_date = True
            elif fn_tail == "opt_increment_datetime":
                has_opt_inc_date = True
            elif fn_tail == "deter_exe_msg":
                has_deter_exe_msg_call = True
            elif fn_tail == "save_msg":
                has_save_msg_call = True
                if strict_new_flow and is_business_flow:
                    kw_sm = {kw.arg: kw.value for kw in node.keywords if kw.arg}
                    store_n = kw_sm.get("store") if "store" in kw_sm else (node.args[3] if len(node.args) >= 4 else None)
                    state_n = kw_sm.get("state") if "state" in kw_sm else (node.args[4] if len(node.args) >= 5 else None)
                    is_fail_alert = isinstance(state_n, ast.Constant) and state_n.value == "失败"
                    if not is_fail_alert and (
                        store_n is None or (isinstance(store_n, ast.Constant) and store_n.value != "是")
                    ):
                        diags.append(
                            Diagnostic(
                                "ERROR",
                                "SAVE_MSG_STORE_DISABLED",
                                f_label,
                                node.lineno,
                                "业务子流程调用 `save_msg(...)` 回写成功记录时必须显式传 `store='是'`（源码默认 `store='否'` 不会写入幂等表，会导致每次重复重跑）",
                            )
                        )

            # 公共包故障函数调用拦截（覆盖 import a8509353705923231744.xxx as m; m.buggy_fn(...) 等间接调用）
            if fn_dotted:
                buggy_reason: Optional[str] = None
                if fn_dotted in buggy_func_aliases:
                    buggy_reason = buggy_func_aliases[fn_dotted]
                else:
                    for mod_alias, full_mod in buggy_mod_aliases.items():
                        if fn_dotted.startswith(f"{mod_alias}."):
                            attr_name = fn_dotted[len(mod_alias) + 1 :]
                            buggy_reason = _BUGGY_BASE_PACK_APIS.get((full_mod, attr_name))
                            if buggy_reason:
                                break
                if buggy_reason and not (fn_dotted in buggy_func_aliases):
                    diags.append(
                        Diagnostic(
                            "ERROR" if strict_new_flow else "WARN",
                            "BASE_PACK_BUGGY_API",
                            f_label,
                            node.lineno,
                            f"禁止调用公共包故障函数：{buggy_reason}",
                        )
                    )

            # 公共包必崩雷 1 & 2 & 3：add_excel_col(flow_key=非空) / end_excel=True / str_col=非空 + RP004-J 解包
            if fn_tail == "add_excel_col":
                unpacked_two = call_assign_target_len.get(id(node), 0) == 2
                add_excel_col_calls.append((node.lineno, unpacked_two))
                flow_key_node: Optional[ast.AST] = None
                end_excel_node: Optional[ast.AST] = None
                str_col_node: Optional[ast.AST] = None
                for kw in node.keywords:
                    if kw.arg == "flow_key":
                        flow_key_node = kw.value
                    elif kw.arg == "end_excel":
                        end_excel_node = kw.value
                    elif kw.arg == "str_col":
                        str_col_node = kw.value
                if flow_key_node is None and len(node.args) >= 4:
                    flow_key_node = node.args[3]
                if str_col_node is None and len(node.args) >= 5:
                    str_col_node = node.args[4]
                if flow_key_node is not None and not has_mte_replace_guard:
                    is_empty_fk = isinstance(flow_key_node, ast.Constant) and flow_key_node.value in ("", None)
                    if not is_empty_fk:
                        diags.append(
                            Diagnostic(
                                "ERROR" if strict_new_flow else "WARN",
                                "ADD_EXCEL_COL_FLOW_KEY_RISK",
                                f_label,
                                node.lineno,
                                f"调用 `add_excel_col` 传入了非空 `flow_key={_short_expr(flow_key_node, 40)}`：底层 `excel_module.py` 在后台未配 `mteReplace` 时会直接抛 `AttributeError: 'NoneType' object has no attribute 'items'`！请省略 `flow_key` 或显式传 `flow_key=''`",
                            )
                        )
                if isinstance(end_excel_node, ast.Constant) and end_excel_node.value is True:
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "ADD_EXCEL_COL_END_EXCEL_BUG",
                            f_label,
                            node.lineno,
                            "严禁传 `add_excel_col(..., end_excel=True)`：公共包源码形参 `end_excel` 遮蔽了全局函数名，传 `True` 必抛 `TypeError: 'bool' object is not callable`",
                        )
                    )
                if str_col_node is not None:
                    is_empty_sc = (
                        (isinstance(str_col_node, (ast.List, ast.Tuple)) and len(str_col_node.elts) == 0)
                        or (isinstance(str_col_node, ast.Constant) and str_col_node.value in ("", None))
                    )
                    if not is_empty_sc:
                        diags.append(
                            Diagnostic(
                                "ERROR" if strict_new_flow else "WARN",
                                "ADD_EXCEL_COL_STR_COL_BUG",
                                f_label,
                                node.lineno,
                                f"禁止向 `add_excel_col` 传入非空 `str_col={_short_expr(str_col_node, 40)}`：底层 `excel_module.py` 第 186 行 `'\"'\" + loop_excel[idx-1]'` 遇数值（`int`/`float`）或空单元格必抛 `TypeError`！若 `.csv`/`.xlsx` 需防科学计数法，请先用 `csv` + `openpyxl` 全文本（`str(val)` + `cell.number_format = '@'`）写盘后再调 `add_excel_col`",
                            )
                        )

            # RP004-K：data_storage 必须传 table_row_sum & table_head_data
            elif fn_tail == "data_storage":
                kw_set = {kw.arg for kw in node.keywords if kw.arg}
                has_rsum = "table_row_sum" in kw_set or len(node.args) >= 6
                has_hdata = "table_head_data" in kw_set or len(node.args) >= 7
                data_storage_calls.append((node.lineno, has_rsum, has_hdata))

            # RP004-I：get_file_name 含 flow_name 在前、shop_name 在后
            elif fn_tail == "get_file_name" and role == "flow":
                fname_node: Optional[ast.AST] = None
                for kw in node.keywords:
                    if kw.arg == "file_name":
                        fname_node = kw.value
                        break
                if fname_node is None and node.args:
                    fname_node = node.args[0]
                if fname_node is not None:
                    fexpr = _short_expr(fname_node, 140)
                    has_shop = "shop_name" in fexpr
                    has_flow = "flow_name" in fexpr or "FLOW_NAME" in fexpr
                    if has_shop and has_flow:
                        p_flow = fexpr.find("flow_name") if "flow_name" in fexpr else fexpr.find("FLOW_NAME")
                        p_shop = fexpr.find("shop_name")
                        if p_flow > p_shop:
                            diags.append(
                                Diagnostic(
                                    "ERROR" if strict_new_flow else "WARN",
                                    "RP004_FILE_NAME_ORDER",
                                    f_label,
                                    node.lineno,
                                    f"[客户端 RP004-I critical] `get_file_name` 的 `file_name` 必须满足 `{{flow_name}}` 在前、`{{shop_name}}` 在后，当前为 `{fexpr}`",
                                )
                            )
                    elif strict_new_flow and not (has_shop and has_flow):
                        diags.append(
                            Diagnostic(
                                "WARN",
                                "RP004_FILE_NAME_ORDER",
                                f_label,
                                node.lineno,
                                f"[客户端 RP004-I critical] `get_file_name` 的 `file_name` 必须同时包含 `{{flow_name}}`（在前）与 `{{shop_name}}`（在后），当前为 `{fexpr}`",
                            )
                        )

            # SDK 必崩雷 3：page.wait_element(wait=1) 漏传 waitType=1
            elif fn_tail == "wait_element":
                wait_val = None
                has_wait_type = False
                for kw in node.keywords:
                    if kw.arg == "wait" and isinstance(kw.value, ast.Constant):
                        wait_val = kw.value.value
                    elif kw.arg == "waitType":
                        has_wait_type = True
                if wait_val == 1 and not has_wait_type:
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "ZBOT_WAIT_ELEMENT_BUG",
                            f_label,
                            node.lineno,
                            "SDK 陷阱：`zbot/zweb.py` 中 `wait_element` 首行硬写了 `wait = waitType`，单传 `wait=1` 无效！等待元素消失必须显式传 `waitType=1`",
                        )
                    )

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
                # MT003（仅新业务子流程严格档）：禁止日志直接打印未截断的完整响应体 .text
                if (
                    strict_new_flow
                    and is_business_flow
                    and node.func.attr in ("info", "debug", "warning", "warn", "error")
                ):
                    recv_node = node.func.value
                    is_log_call = (
                        isinstance(recv_node, ast.Call)
                        and isinstance(recv_node.func, ast.Attribute)
                        and recv_node.func.attr == "p"
                        and isinstance(recv_node.func.value, ast.Name)
                        and recv_node.func.value.id == "GLV_LOG"
                    ) or _get_dotted_name(recv_node) in ("zbot.log", "log", "logger", "logging")
                    if is_log_call:
                        def _has_unsliced_text_attr(expr: ast.AST) -> bool:
                            if isinstance(expr, ast.Subscript):
                                if isinstance(expr.slice, ast.Slice):
                                    return False
                                return _has_unsliced_text_attr(expr.slice)
                            if isinstance(expr, ast.Call):
                                call_n = _get_dotted_name(expr.func)
                                if call_n in ("len", "re.search", "re.findall", "re.match") or call_n.endswith("extract_content"):
                                    return False
                                return any(_has_unsliced_text_attr(a) for a in expr.args) or any(
                                    _has_unsliced_text_attr(kw.value) for kw in expr.keywords
                                )
                            if isinstance(expr, ast.Attribute) and expr.attr == "text":
                                if isinstance(expr.value, ast.Name) and expr.value.id == "zbot":
                                    return False
                                return True
                            if isinstance(expr, ast.JoinedStr):
                                return any(
                                    isinstance(v, ast.FormattedValue) and _has_unsliced_text_attr(v.value)
                                    for v in expr.values
                                )
                            return any(_has_unsliced_text_attr(ch) for ch in ast.iter_child_nodes(expr))

                        all_log_args = list(node.args) + [kw.value for kw in node.keywords]
                        if any(_has_unsliced_text_attr(a) for a in all_log_args):
                            diags.append(
                                Diagnostic(
                                    "WARN",
                                    "MT003_VERBOSE_RESPONSE_LOG",
                                    f_label,
                                    node.lineno,
                                    "禁止在日志中直接打印未截断的完整响应体 `.text`（防刷屏与客户端 `MT003` 扣分，请仅打印关键状态字段或切片 `[:200~300]`）",
                                )
                            )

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
                    # 修复 100% 误报：仅追踪 zweb 实例且不在 with 块内、非页面工厂函数的 .open()
                    recv_name = _get_dotted_name(node.func.value)
                    is_zweb_open = recv_name in zweb_vars or (
                        isinstance(node.func.value, ast.Call)
                        and _get_dotted_name(node.func.value.func) in ("zweb", "zbot.zweb.zweb")
                    )
                    if is_zweb_open and id(node) not in with_open_call_ids and node.lineno not in page_factory_open_lines:
                        open_lines.append(node.lineno)
                elif node.func.attr == "close":
                    has_close_call = True
                elif (
                    strict_new_flow
                    and is_business_flow
                    and node.func.attr == "executescript"
                    and id(node) in call_assign_target_len
                ):
                    recv_name = _get_dotted_name(node.func.value)
                    if recv_name in zweb_page_vars or recv_name.endswith("_page") or recv_name in ("page", "web_page"):
                        diags.append(
                            Diagnostic(
                                "WARN",
                                "ZWEB_EXECUTESCRIPT_RETURN_V3",
                                f_label,
                                node.lineno,
                                f"需要接收浏览器 JS 返回值时请统一使用 `{recv_name}.executescriptV3(...)` 而非 `executescript(...)`（保持各模型与 SDK 契约一致）",
                            )
                        )

            # 5c-1b) 日期双负反转拦截：opt_increment_datetime(duration=<负数>, type=DateOptType.MINUS) 会反而往未来加日期
            inc_dn = _get_dotted_name(node.func)
            if inc_dn == "opt_increment_datetime" or inc_dn.endswith(".opt_increment_datetime"):
                kw_inc = {kw.arg: kw.value for kw in node.keywords if kw.arg}
                dur_node = kw_inc.get("duration") if "duration" in kw_inc else (node.args[1] if len(node.args) >= 2 else None)
                type_node = kw_inc.get("type") if "type" in kw_inc else (node.args[2] if len(node.args) >= 3 else None)
                is_neg_dur = False
                if (
                    isinstance(dur_node, ast.UnaryOp)
                    and isinstance(dur_node.op, ast.USub)
                    and isinstance(dur_node.operand, ast.Constant)
                    and isinstance(dur_node.operand.value, (int, float))
                    and dur_node.operand.value > 0
                ):
                    is_neg_dur = True
                elif isinstance(dur_node, ast.Constant) and isinstance(dur_node.value, (int, float)) and dur_node.value < 0:
                    is_neg_dur = True
                is_minus_type = False
                if isinstance(type_node, ast.Attribute) and type_node.attr == "MINUS":
                    is_minus_type = True
                elif isinstance(type_node, ast.Constant) and isinstance(type_node.value, str) and type_node.value.upper() == "MINUS":
                    is_minus_type = True
                if is_neg_dur and is_minus_type:
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "DATE_DOUBLE_NEGATIVE_MINUS",
                            f_label,
                            node.lineno,
                            "`opt_increment_datetime` 同时传入负数 `duration` 与 `DateOptType.MINUS` 会发生双负反转（反而向未来加日期），回推日期时 `duration` 必须传正整数",
                        )
                    )

        # 5d) MT001：f-string 单反斜杠路径拼接
        elif strict_new_flow and role == "flow" and isinstance(node, ast.JoinedStr):
            has_fmt = any(isinstance(v, ast.FormattedValue) for v in node.values)
            if has_fmt:
                for part in node.values:
                    if isinstance(part, ast.Constant) and isinstance(part.value, str) and "\\" in part.value:
                        if part.value.strip() in ("\\", "\\\\") or part.value.startswith("\\"):
                            diags.append(
                                Diagnostic(
                                    "WARN",
                                    "MT001_BACKSLASH_PATH_JOIN",
                                    f_label,
                                    node.lineno,
                                    f"[客户端 MT001] 检测到 f-string 反斜杠路径拼接 `{_short_expr(node, 70)}`，请改用 `os.path.join(...)`",
                                )
                            )
                            break

    # 5d-2) MT002（仅新代码严格档）：顶层未使用的 import（常见于为底部注释测试块多写的 GLV_Z / global_data / paramItal）
    if strict_new_flow and role == "flow":
        top_imported_bindings: List[Tuple[str, int, str]] = []  # (local_name, lineno, import_desc)
        for st in tree.body:
            if isinstance(st, ast.Import):
                for al in st.names:
                    if al.name == "*":
                        continue
                    local_name = al.asname or al.name.split(".")[0]
                    top_imported_bindings.append((local_name, st.lineno, f"import {al.name}" + (f" as {al.asname}" if al.asname else "")))
            elif isinstance(st, ast.ImportFrom):
                if st.module == "__future__":
                    continue
                for al in st.names:
                    if al.name == "*":
                        continue
                    local_name = al.asname or al.name
                    top_imported_bindings.append((local_name, st.lineno, f"from {st.module or ''} import {al.name}" + (f" as {al.asname}" if al.asname else "")))
        if top_imported_bindings:
            used_names: Set[str] = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                    used_names.add(n.id)
            seen_unused: Set[Tuple[str, int]] = set()
            for local_name, lineno, imp_desc in top_imported_bindings:
                if local_name not in used_names and (local_name, lineno) not in seen_unused:
                    seen_unused.add((local_name, lineno))
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "MT002_UNUSED_TOP_IMPORT",
                            f_label,
                            lineno,
                            f"[客户端 MT002] 顶层导入 `{local_name}`（`{imp_desc}`）在正文未被使用；若仅用于底部注释调试块，请移入注释块内",
                        )
                    )

    for node in ast.walk(tree):
        # 5e) 字符串常量敏感词、硬编码 Chrome UA（SC002）与抓包硬编码检查
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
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
                m_ua = _RE_HARDCODED_CHROME_UA.search(sval)
                if m_ua and role == "flow":
                    key = (lineno, "CHROME_UA")
                    if key not in reported_sensitive_lines:
                        reported_sensitive_lines.add(key)
                        diags.append(
                            Diagnostic(
                                "ERROR" if strict_new_flow else "WARN",
                                "SC002_HARDCODED_CHROME_UA",
                                f_label,
                                lineno,
                                f"[客户端 SC002] 禁止硬编码 `{m_ua.group(0)}` User-Agent 版本号，请改用 `page.get_user_agent()` 动态获取当前浏览器 UA",
                            )
                        )
                if strict_new_flow and is_business_flow and _RE_HARDCODED_SEC_CH_UA.search(sval):
                    key = (lineno, "SEC_CH_UA")
                    if key not in reported_sensitive_lines:
                        reported_sensitive_lines.add(key)
                        diags.append(
                            Diagnostic(
                                "WARN",
                                "SC002_HARDCODED_SEC_CH_UA",
                                f_label,
                                lineno,
                                "检测到硬编码浏览器版本号的 `sec-ch-ua` 请求头（与动态 `page.get_user_agent()` 版本可能不一致；建议直接移除非必需的 `sec-ch-ua*` 抓包头，仅保留动态 `user-agent`）",
                            )
                        )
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

    # 5f) 仅新业务子流程严格档：拦截 GLV_Z['_glv_日期对象'] 遍历缺陷与 page.httpsend 未配对 web_data.pop('data', None)
    if strict_new_flow and is_business_flow:
        def _is_webdata_pop_data_call(call_n: ast.AST) -> bool:
            if not (
                isinstance(call_n, ast.Call)
                and isinstance(call_n.func, ast.Attribute)
                and call_n.func.attr == "pop"
            ):
                return False
            recv = call_n.func.value
            recv_has_webdata = (
                "web_data" in _get_dotted_name(recv)
                or (isinstance(recv, ast.Attribute) and recv.attr == "web_data")
                or (
                    isinstance(recv, ast.Call)
                    and _get_dotted_name(recv.func) == "getattr"
                    and len(recv.args) >= 2
                    and isinstance(recv.args[1], ast.Constant)
                    and recv.args[1].value == "web_data"
                )
            )
            if not recv_has_webdata:
                return False
            if call_n.args and isinstance(call_n.args[0], ast.Constant) and call_n.args[0].value == "data":
                return True
            return any(
                kw.arg in ("key", "k") and isinstance(kw.value, ast.Constant) and kw.value.value == "data"
                for kw in call_n.keywords
            )

        unsafe_date_obj_lines: Set[int] = set()
        httpsend_call_lines: List[int] = []
        downlaod_call_lines: List[int] = []
        has_executescript_call = False
        covered_httpsend_ids: Set[int] = set()
        webdata_pops = 0

        for top_fn in tree.body:
            if not isinstance(top_fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for sub in ast.walk(top_fn):
                if isinstance(sub, ast.Subscript):
                    slc = _unwrap_slice(sub.slice)
                    if isinstance(slc, ast.Constant) and slc.value == "_glv_日期对象":
                        unsafe_date_obj_lines.add(getattr(sub, "lineno", top_fn.lineno))
                elif isinstance(sub, ast.Call):
                    if isinstance(sub.func, ast.Attribute):
                        if sub.func.attr in ("get", "pop", "setdefault"):
                            first_is_date_obj = (
                                bool(sub.args)
                                and isinstance(sub.args[0], ast.Constant)
                                and sub.args[0].value == "_glv_日期对象"
                            )
                            kw_is_date_obj = any(
                                kw.arg in ("key", "k")
                                and isinstance(kw.value, ast.Constant)
                                and kw.value.value == "_glv_日期对象"
                                for kw in sub.keywords
                            )
                            if first_is_date_obj or kw_is_date_obj:
                                unsafe_date_obj_lines.add(getattr(sub, "lineno", top_fn.lineno))
                        if sub.func.attr == "httpsend":
                            httpsend_call_lines.append(getattr(sub, "lineno", top_fn.lineno))
                        elif sub.func.attr == "downlaod":
                            downlaod_call_lines.append(getattr(sub, "lineno", top_fn.lineno))
                        elif sub.func.attr in ("executescript", "executescriptV3"):
                            has_executescript_call = True
                        if _is_webdata_pop_data_call(sub):
                            webdata_pops += 1
                elif isinstance(sub, ast.Try) and sub.finalbody:
                    final_has_pop = any(
                        _is_webdata_pop_data_call(fn_n)
                        for f_stmt in sub.finalbody
                        for fn_n in ast.walk(f_stmt)
                    )
                    if final_has_pop:
                        for b_stmt in sub.body:
                            for bn in ast.walk(b_stmt):
                                if (
                                    isinstance(bn, ast.Call)
                                    and isinstance(bn.func, ast.Attribute)
                                    and bn.func.attr in ("httpsend", "downlaod")
                                ):
                                    covered_httpsend_ids.add(id(bn))

        for bad_ln in sorted(unsafe_date_obj_lines):
            diags.append(
                Diagnostic(
                    "ERROR",
                    "UNSAFE_GLV_DATE_OBJ_LOOP",
                    f_label,
                    bad_ln,
                    "禁止在业务子流程内读取/遍历 `GLV_Z['_glv_日期对象']`（公共包 `param_module` 在 `back` 补数模式下 `_glv_日期对象` 存在漏首尾日/空列表缺陷；请统一使用入口参数 `start_date, end_date` 配合 `zbot.date.opt_difference_date` + `opt_increment_datetime` 正序分天循环，同时满足客户端 `RP004-C`）",
                )
            )

        tracked_attrs = ("httpsend", "downlaod") if has_executescript_call else ("httpsend",)
        tracked_lines = httpsend_call_lines + (downlaod_call_lines if has_executescript_call else [])
        required_pops = len(tracked_lines)
        if required_pops > 0 and webdata_pops < required_pops:
            first_uncovered_ln: Optional[int] = None
            for top_fn in tree.body:
                if not isinstance(top_fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for sub in ast.walk(top_fn):
                    if (
                        isinstance(sub, ast.Call)
                        and isinstance(sub.func, ast.Attribute)
                        and sub.func.attr in tracked_attrs
                        and id(sub) not in covered_httpsend_ids
                    ):
                        ln = getattr(sub, "lineno", top_fn.lineno)
                        if first_uncovered_ln is None or ln < first_uncovered_ln:
                            first_uncovered_ln = ln
            report_ln = first_uncovered_ln if first_uncovered_ln is not None else min(tracked_lines)
            call_desc = (
                "`page.httpsend(...)` / `page.downlaod(...)`（底层同调 `httpsend`）"
                if (has_executescript_call and downlaod_call_lines)
                else "`page.httpsend(...)`"
            )
            diags.append(
                Diagnostic(
                    "WARN",
                    "HTTPSEND_MISSING_WEBDATA_POP",
                    f_label,
                    report_ln,
                    f"检测到 {required_pops} 处 {call_desc} 调用，但仅配对了 {webdata_pops} 处 `page.web_data.pop('data', None)`（请在 `finally` 中清理 `web_data`，防止字典残留污染后续 `executescriptV3` 等调用）",
                )
            )

    # 5g) 仅新业务子流程严格档：右边界 00:00:00 截断丢数、分天循环 execute_tag 漏拼日期、add_col 异常自创列
    if strict_new_flow and role == "flow":
        midnight_bad_lines: Set[int] = set()
        daily_tag_bad_lines: Set[int] = set()

        for top_fn in tree.body:
            if not isinstance(top_fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue

            # (1) END_DATE_MIDNIGHT_TRUNCATION
            for sub in ast.walk(top_fn):
                if isinstance(sub, ast.JoinedStr):
                    if _expr_has_next_day_offset(sub):
                        continue
                    str_parts = [
                        v.value
                        for v in sub.values
                        if isinstance(v, ast.Constant) and isinstance(v.value, str)
                    ]
                    if any("23:59:59" in s for s in str_parts):
                        continue
                    if not any("00:00:00" in s for s in str_parts):
                        continue
                    if _collect_name_ids(sub) & _END_DATE_VAR_NAMES:
                        midnight_bad_lines.add(getattr(sub, "lineno", top_fn.lineno))
                elif isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.Add):
                    if _expr_has_next_day_offset(sub):
                        continue
                    ops = _flatten_add_operands(sub)
                    str_parts = [
                        o.value
                        for o in ops
                        if isinstance(o, ast.Constant) and isinstance(o.value, str)
                    ]
                    if any("23:59:59" in s for s in str_parts):
                        continue
                    if not any("00:00:00" in s for s in str_parts):
                        continue
                    if _collect_name_ids(sub) & _END_DATE_VAR_NAMES:
                        midnight_bad_lines.add(getattr(sub, "lineno", top_fn.lineno))
                elif (
                    isinstance(sub, ast.Call)
                    and isinstance(sub.func, ast.Attribute)
                    and sub.func.attr == "format"
                    and isinstance(sub.func.value, ast.Constant)
                    and isinstance(sub.func.value.value, str)
                ):
                    fmt_str = sub.func.value.value
                    if "00:00:00" in fmt_str and "23:59:59" not in fmt_str and not _expr_has_next_day_offset(sub):
                        arg_names: Set[str] = set()
                        for a in sub.args:
                            arg_names |= _collect_name_ids(a)
                        for kw in sub.keywords:
                            arg_names |= _collect_name_ids(kw.value)
                        if arg_names & _END_DATE_VAR_NAMES:
                            midnight_bad_lines.add(getattr(sub, "lineno", top_fn.lineno))

            # (2) DAILY_EXEC_TAG_MISSING_DATE
            for loop_node in ast.walk(top_fn):
                if not isinstance(loop_node, ast.For):
                    continue
                loop_target_vars = _collect_name_ids(loop_node.target)
                loop_date_vars: Set[str] = set()

                for sub in ast.walk(loop_node):
                    # 特征 A：循环体内调用 opt_increment_datetime 并赋值给局部变量
                    if isinstance(sub, ast.Assign) and isinstance(sub.value, ast.Call):
                        dn = _get_dotted_name(sub.value.func)
                        if dn == "opt_increment_datetime" or dn.endswith(".opt_increment_datetime"):
                            for tgt in sub.targets:
                                if isinstance(tgt, ast.Name):
                                    loop_date_vars.add(tgt.id)
                    # 特征 B：for d_var in ... 且循环体内将 d_var 传给 get_file_name 或 'RPA日期'
                    if isinstance(sub, ast.Call):
                        dn = _get_dotted_name(sub.func)
                        if dn == "get_file_name" or dn.endswith(".get_file_name"):
                            used = set()
                            for a in sub.args:
                                used |= _collect_name_ids(a)
                            for kw in sub.keywords:
                                used |= _collect_name_ids(kw.value)
                            loop_date_vars |= (used & loop_target_vars)
                    elif isinstance(sub, ast.Dict):
                        for dk, dv in zip(sub.keys, sub.values):
                            if isinstance(dk, ast.Constant) and dk.value == "RPA日期" and dv is not None:
                                loop_date_vars |= (_collect_name_ids(dv) & loop_target_vars)

                if not loop_date_vars:
                    continue

                allowed_loop_vars = set(loop_date_vars) | set(loop_target_vars)
                # 1 轮衍生日期变量传播（如 day_str = tem_date.replace('-', '')）
                for sub in ast.walk(loop_node):
                    if isinstance(sub, ast.Assign) and len(sub.targets) == 1 and isinstance(sub.targets[0], ast.Name):
                        t_id = sub.targets[0].id
                        if t_id != "execute_tag" and (_collect_name_ids(sub.value) & allowed_loop_vars):
                            allowed_loop_vars.add(t_id)

                exec_tag_ok_in_loop = False
                for sub in ast.walk(loop_node):
                    if isinstance(sub, ast.Assign):
                        is_exec_tag = any(isinstance(t, ast.Name) and t.id == "execute_tag" for t in sub.targets)
                        if is_exec_tag:
                            rhs_names = _collect_name_ids(sub.value)
                            if rhs_names & allowed_loop_vars:
                                exec_tag_ok_in_loop = True
                            else:
                                daily_tag_bad_lines.add(getattr(sub, "lineno", loop_node.lineno))
                    elif isinstance(sub, ast.Call):
                        dn = _get_dotted_name(sub.func)
                        if dn == "deter_exe_msg" or dn.endswith(".deter_exe_msg"):
                            sign_arg: Optional[ast.AST] = None
                            for kw in sub.keywords:
                                if kw.arg == "sign":
                                    sign_arg = kw.value
                                    break
                            if sign_arg is None and len(sub.args) >= 2:
                                sign_arg = sub.args[1]
                            if sign_arg is not None:
                                if isinstance(sign_arg, ast.Name) and sign_arg.id == "execute_tag":
                                    # 若循环内已对 execute_tag 赋值，已在上方检查；若循环外赋值，未含循环变量则报警
                                    if not exec_tag_ok_in_loop and not any(
                                        isinstance(s, ast.Assign)
                                        and any(isinstance(t, ast.Name) and t.id == "execute_tag" for t in s.targets)
                                        for s in ast.walk(loop_node)
                                    ):
                                        daily_tag_bad_lines.add(getattr(sub, "lineno", loop_node.lineno))
                                elif not (_collect_name_ids(sign_arg) & allowed_loop_vars):
                                    daily_tag_bad_lines.add(getattr(sub, "lineno", loop_node.lineno))

        for bad_ln in sorted(midnight_bad_lines):
            diags.append(
                Diagnostic(
                    "ERROR",
                    "END_DATE_MIDNIGHT_TRUNCATION",
                    f_label,
                    bad_ln,
                    "右边界日期变量疑似直接拼接了 `00:00:00`（单日查询时区间将退化为 `00:00:00 ~ 00:00:00` 丢失全天数据；日末应使用 `23:59:59`，或明确加一天逻辑）",
                )
            )
        for bad_ln in sorted(daily_tag_bad_lines):
            diags.append(
                Diagnostic(
                    "ERROR",
                    "DAILY_EXEC_TAG_MISSING_DATE",
                    f_label,
                    bad_ln,
                    "分天循环内的幂等标识 `execute_tag` / `deter_exe_msg(..., sign=...)` 漏拼当次循环日期变量（跑多天区间时第 1 天成功后其余天将被全部静默跳过）",
                )
            )

        # (3) ADD_COL_SCHEMA_DRIFT（单文件严格档）
        for ac_ln, ac_keys in _extract_add_col_calls_keys(tree):
            bad_suffix_keys = [k for k in ac_keys if k.endswith(_ADD_COL_FILTER_SUFFIXES)]
            if bad_suffix_keys or len(ac_keys) >= 5:
                detail = (
                    f"命中页面筛选维度自创列 {bad_suffix_keys}"
                    if bad_suffix_keys
                    else f"静态键数量达 {len(ac_keys)} 个（{ac_keys}）"
                )
                diags.append(
                    Diagnostic(
                        "WARN",
                        "ADD_COL_SCHEMA_DRIFT",
                        f_label,
                        ac_ln,
                        f"`add_excel_col` 的 `add_col` 存在表结构漂移风险（{detail}；`add_col` 仅用于追加同工程标准审计列，勿混入页面筛选条件污染下游入库表结构）",
                    )
                )

        # (4) HARDCODED_TENANT_GOTO_URL：第一跳 page.goto 写死单商户/租户路径段预警
        re_tenant_url = re.compile(
            r"https?://[^/]+/(?:[^?#]*/\d{10,}/[A-Za-z0-9_-]{12,}/|[^?#]*(?:tenant|merchant|shop|org|company|store|corp|bos|sente)/\d{8,}(?:/|$))",
            re.IGNORECASE,
        )
        str_const_vars: Dict[str, Tuple[int, str]] = {}
        for sub in ast.walk(tree):
            if (
                isinstance(sub, ast.Assign)
                and len(sub.targets) == 1
                and isinstance(sub.targets[0], ast.Name)
                and isinstance(sub.value, ast.Constant)
                and isinstance(sub.value.value, str)
            ):
                str_const_vars[sub.targets[0].id] = (sub.lineno, sub.value.value)
        reported_goto_lines: Set[int] = set()
        for sub in ast.walk(tree):
            if (
                isinstance(sub, ast.Call)
                and isinstance(sub.func, ast.Attribute)
                and sub.func.attr == "goto"
            ):
                url_arg: Optional[ast.AST] = sub.args[0] if sub.args else None
                if url_arg is None:
                    for kw in sub.keywords:
                        if kw.arg == "url":
                            url_arg = kw.value
                            break
                url_str = ""
                report_ln = getattr(sub, "lineno", 1)
                if isinstance(url_arg, ast.Constant) and isinstance(url_arg.value, str):
                    url_str = url_arg.value
                elif isinstance(url_arg, ast.Name) and url_arg.id in str_const_vars:
                    report_ln, url_str = str_const_vars[url_arg.id]
                if url_str and re_tenant_url.search(url_str) and report_ln not in reported_goto_lines:
                    reported_goto_lines.add(report_ln)
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "HARDCODED_TENANT_GOTO_URL",
                            f_label,
                            report_ln,
                            "`page.goto(...)` 疑似写死了单商户/租户专属 URL 路径段；第一跳请优先跳转不含商户 ID 的通用入口/主域名，或优先接收 `start_execute.py` 透传参数 / 从当前页 `str(page.executescriptV3(...) or '')` 动态提取再拼接",
                        )
                    )

        # (5) OPENPYXL_MISSING_TEXT_FORMAT：纯 JSON 使用 openpyxl.Workbook() 自建表时防科学计数法提醒
        openpyxl_wb_line: Optional[int] = None
        for sub in ast.walk(tree):
            if isinstance(sub, ast.Call):
                dn_wb = _get_dotted_name(sub.func)
                if dn_wb in ("openpyxl.Workbook", "Workbook"):
                    openpyxl_wb_line = getattr(sub, "lineno", 1)
                    break
        if openpyxl_wb_line is not None and not has_openpyxl_text_format:
            diags.append(
                Diagnostic(
                    "WARN",
                    "OPENPYXL_MISSING_TEXT_FORMAT",
                    f_label,
                    openpyxl_wb_line,
                    "检测到使用 `openpyxl.Workbook()` 自建 Excel，但未设置单元格文本格式 `cell.number_format = '@'`（建议数据单元格统一转 `str(val)` 并设 `cell.number_format = '@'`，防止长数字/金额转为科学计数法污染 `varchar` 入库）",
                )
            )

    # RP004-J / RP004-K 联动核查（拆开各自独立校验，并在新代码严格档核查 add_col 必含日期列与店铺列）
    if role == "flow":
        if add_excel_col_calls and (strict_new_flow or data_storage_calls):
            for ln, unpacked_two in add_excel_col_calls:
                if not unpacked_two:
                    diags.append(
                        Diagnostic(
                            "ERROR" if strict_new_flow else "WARN",
                            "RP004_ADD_COL_AND_STORAGE_PAIR",
                            f_label,
                            ln,
                            "[客户端 RP004-J critical] 调用 `add_excel_col(...)` 必须解包接收双返回值 `zd_row_count, zd_gauge_data = add_excel_col(...)`",
                        )
                    )
        if data_storage_calls and (strict_new_flow or add_excel_col_calls):
            for ln, has_rsum, has_hdata in data_storage_calls:
                if not (has_rsum and has_hdata):
                    diags.append(
                        Diagnostic(
                            "ERROR" if strict_new_flow else "WARN",
                            "RP004_ADD_COL_AND_STORAGE_PAIR",
                            f_label,
                            ln,
                            "[客户端 RP004-K critical] 调用 `data_storage(...)` 必须透传 `table_row_sum=zd_row_count` 与 `table_head_data=zd_gauge_data`",
                        )
                    )
        if strict_new_flow and is_business_flow:
            for ac_ln, ac_keys in _extract_add_col_calls_keys(tree):
                has_date_col = any(k in ("RPA日期", "日期") for k in ac_keys)
                has_shop_col = any(("店铺" in k) or ("shop" in k.lower()) for k in ac_keys)
                if not (has_date_col and has_shop_col):
                    diags.append(
                        Diagnostic(
                            "ERROR",
                            "RP004_ADD_COL_REQUIRED_KEYS",
                            f_label,
                            ac_ln,
                            f"[客户端 RP004-J critical] `add_excel_col` 的 `add_col`（当前 `{ac_keys}`）必须同时包含 `RPA日期` 列与店铺相关列（如 `店铺名`）",
                        )
                    )

    # RP004-D / RP004-E / RP004-G：分日循环契约完整性（opt_increment_datetime + deter_exe_msg + save_msg）
    if role == "flow" and is_business_flow and has_opt_diff_date:
        if not has_opt_inc_date:
            diags.append(
                Diagnostic(
                    "ERROR" if strict_new_flow else "WARN",
                    "RP004_DAILY_LOOP_CONTRACT",
                    f_label,
                    1,
                    "[客户端 RP004-D critical] 分日循环（检测到 `opt_difference_date`）必须使用 `zbot.date.opt_increment_datetime` 定义当次统计日期",
                )
            )
        if not has_deter_exe_msg_call:
            diags.append(
                Diagnostic(
                    "ERROR" if strict_new_flow else "WARN",
                    "RP004_DAILY_LOOP_CONTRACT",
                    f_label,
                    1,
                    "[客户端 RP004-E critical] 检测到分日循环 `opt_difference_date`，但文件内未见 `deter_exe_msg` 分日幂等判定",
                )
            )
        if strict_new_flow and not has_save_msg_call:
            diags.append(
                Diagnostic(
                    "ERROR",
                    "RP004_DAILY_LOOP_CONTRACT",
                    f_label,
                    1,
                    "[客户端 RP004-G critical] 分日循环执行结束后必须调用 `save_msg(..., store='是', sign=execute_tag)` 保存成功记录",
                )
            )

    # DQ004（仅新业务子流程严格档）：入口声明了 start_date/end_date 却完全未使用且无口径注释说明时提醒
    if strict_new_flow and is_business_flow and active_entry_fns:
        _DQ004_EXPLAIN_KWS = ("累计", "快照", "无时间", "无周期", "无日期", "实时", "忽略", "全量", "当前库存")
        for ef_node in active_entry_fns.values():
            ep_names = {
                a.arg
                for a in (
                    list(getattr(ef_node.args, "posonlyargs", []))
                    + list(ef_node.args.args)
                    + list(ef_node.args.kwonlyargs)
                )
            }
            date_pair = ep_names & {"start_date", "end_date", "date_start", "date_end"}
            if len(date_pair) >= 2:
                loaded_in_fn = {
                    n.id for n in ast.walk(ef_node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
                }
                if not (date_pair & loaded_in_fn) and not any(kw in source for kw in _DQ004_EXPLAIN_KWS):
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "DQ004_IGNORED_DATE_PARAMS",
                            f_label,
                            ef_node.lineno,
                            "[客户端 DQ004 major] 入口声明了起止日期参数但函数体内完全未使用，且未在注释中说明无周期/累计快照口径（请在注释写明如“页面无时间筛选，忽略 start_date/end_date 固定取昨日累计快照”防扣分）",
                        )
                    )

    if open_lines and not has_close_call:
        diags.append(
            Diagnostic(
                "WARN",
                "WEB_OPEN_WITHOUT_CLOSE",
                f_label,
                open_lines[0],
                f"文件在行 {open_lines} 调用了 `web.open(...)` 打开新标签页，但全文件未见 `.close()` 清理（建议置于 `try...finally: page.close()`）",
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
) -> Tuple[List[Diagnostic], Dict[str, List[Tuple[str, ast.Call]]], Set[str], bool]:
    """专项审计 `start_execute.py` 的导入存在性、动态入口挂载、调用参数对齐、幂等闭环与官方 RP003 约定。"""
    diags: List[Diagnostic] = []
    f_label = str(start_exec_path)
    dispatched_calls_by_mod: Dict[str, List[Tuple[str, ast.Call]]] = {}
    imported_local_roots: Set[str] = set()
    has_tristate_none = False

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
        return diags, dispatched_calls_by_mod, imported_local_roots, has_tristate_none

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
        return diags, dispatched_calls_by_mod, imported_local_roots, has_tristate_none

    diags.extend(_check_unimported_known_symbols(tree, f_label))

    for n_cmp in ast.walk(tree):
        if isinstance(n_cmp, ast.Compare):
            for op, cmp_v in zip(n_cmp.ops, n_cmp.comparators):
                if isinstance(op, (ast.Is, ast.IsNot)) and isinstance(cmp_v, ast.Constant) and cmp_v.value is None:
                    has_tristate_none = True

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

    # 预加载已存在本地模块中的函数定义、类定义、大写常量与是否含二层幂等调度
    module_func_defs: Dict[str, Dict[str, ast.FunctionDef]] = {}
    module_class_names: Dict[str, Set[str]] = {}
    module_str_consts: Dict[Tuple[str, str], str] = {}
    module_has_internal_idem: Set[str] = set()

    for dmod in referenced_dotted_mods:
        mod_py = _resolve_local_module_file(app_dir, dmod)
        if mod_py is None:
            continue
        try:
            msrc = mod_py.read_text(encoding="utf-8-sig")
            if "dete_exec_msg_sub" in msrc or "deter_exe_msg" in msrc:
                module_has_internal_idem.add(dmod.split(".")[0])
            mtree = _parse_ast_quiet(msrc, filename=str(mod_py))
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

    # 追踪元组表循环变量函数引用（如得物 `for key, fn in [(..., mod.export_fn)]: fn(...)`）
    tuple_table_fn_refs: Dict[str, List[Tuple[str, str]]] = {}
    for n_asg in ast.walk(tree):
        if isinstance(n_asg, ast.Assign) and len(n_asg.targets) == 1 and isinstance(n_asg.targets[0], ast.Name):
            if isinstance(n_asg.value, (ast.List, ast.Tuple)):
                refs: List[Tuple[str, str]] = []
                for elt in n_asg.value.elts:
                    if isinstance(elt, (ast.Tuple, ast.List)):
                        for sub_e in elt.elts:
                            if isinstance(sub_e, ast.Attribute) and isinstance(sub_e.value, ast.Name) and sub_e.value.id in mod_aliases:
                                refs.append((mod_aliases[sub_e.value.id], sub_e.attr))
                            elif isinstance(sub_e, ast.Name) and sub_e.id in direct_func_aliases:
                                refs.append(direct_func_aliases[sub_e.id])
                if refs:
                    tuple_table_fn_refs[n_asg.targets[0].id] = refs

    loop_fn_var_targets: Dict[str, List[Tuple[str, str]]] = {}
    for n_for in ast.walk(tree):
        if isinstance(n_for, ast.For) and isinstance(n_for.target, ast.Tuple) and isinstance(n_for.iter, ast.Name):
            if n_for.iter.id in tuple_table_fn_refs:
                for t_elt in n_for.target.elts:
                    if isinstance(t_elt, ast.Name):
                        loop_fn_var_targets[t_elt.id] = tuple_table_fn_refs[n_for.iter.id]

    def _identify_all_local_targets(call: ast.Call) -> List[Tuple[str, str]]:
        direct = _identify_local_call(call)
        if direct is not None:
            return [direct]
        if isinstance(call.func, ast.Name) and call.func.id in loop_fn_var_targets:
            return loop_fn_var_targets[call.func.id]
        return []

    def _is_dete_sub_call(call: ast.Call) -> bool:
        fn = _get_dotted_name(call.func)
        return fn == "dete_exec_msg_sub" or fn.endswith(".dete_exec_msg_sub")

    def _is_deter_exe_call(call: ast.Call) -> bool:
        fn = _get_dotted_name(call.func)
        return fn == "deter_exe_msg" or fn.endswith(".deter_exe_msg")

    def _is_save_msg_call(call: ast.Call, local_save_wrappers: Optional[Set[str]] = None) -> bool:
        fn = _get_dotted_name(call.func)
        if fn == "save_msg" or fn.endswith(".save_msg"):
            return True
        if local_save_wrappers and isinstance(call.func, ast.Name) and call.func.id in local_save_wrappers:
            return True
        return False

    # 检测 start_execute.py 整体是否使用了幂等框架 & 检查官方 RP003-A/B（shop_unique_tag）
    has_any_dete_sub = any(isinstance(n, ast.Call) and _is_dete_sub_call(n) for n in ast.walk(tree))
    has_any_idem_in_file = has_any_dete_sub or any(isinstance(n, ast.Call) and _is_deter_exe_call(n) for n in ast.walk(tree))

    if has_any_dete_sub:
        se_start_fn = next(
            (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "start"),
            None,
        )
        if se_start_fn is not None:
            se_params = {a.arg for a in se_start_fn.args.args}
            req_rp003a = {"account", "shop_name", "data_range", "app_process"}
            missing_p = sorted(req_rp003a - se_params)
            if missing_p:
                diags.append(
                    Diagnostic(
                        "WARN",
                        "RP003_SHOP_UNIQUE_TAG",
                        f_label,
                        se_start_fn.lineno,
                        f"[客户端 RP003-A critical 门禁预判] `start_execute.py` 的 `def start(...)` 缺少标准必填参数 {missing_p}",
                    )
                )
            defines_shop_unique_tag = any(
                isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "shop_unique_tag" for t in n.targets)
                for n in ast.walk(se_start_fn)
            )
            if not defines_shop_unique_tag:
                diags.append(
                    Diagnostic(
                        "WARN",
                        "RP003_SHOP_UNIQUE_TAG",
                        f_label,
                        se_start_fn.lineno,
                        "[客户端 RP003-B critical 门禁预判] `start_execute.py` 未按官方命名定义 `shop_unique_tag = f'{account}-{shop_name}'`（命名成 `shop_tag` 等其他名称会触发客户端审查一票否决）",
                    )
                )

    def _is_business_flow_call_in_idem(call: ast.Call) -> List[Tuple[str, str]]:
        """在活跃幂等块内，凡被调用的非辅助工具本地模块函数（或元组拆包业务函数）均识别为业务子流程调用。"""
        out: List[Tuple[str, str]] = []
        for dmod_n, fn_n in _identify_all_local_targets(call):
            root_m = dmod_n.split(".")[0]
            if not root_m.endswith(_HELPER_MOD_SUFFIXES):
                out.append((dmod_n, fn_n))
        return out

    def _identify_strict_flow_dispatch_call(call: ast.Call) -> Optional[Tuple[str, str]]:
        pair = _identify_local_call(call)
        if pair and _is_flow_entry_func_name(pair[1]):
            return pair
        return None

    # 扫描所有本地模块调用（签名校验；dispatched_calls_by_mod 在后续幂等审计时补齐自定义入口名）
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
    def _audit_stmt_list(
        stmts: List[ast.stmt],
        parent_env: Dict[str, str],
        inherited_save_wrappers: Optional[Set[str]] = None,
        in_stat_only_branch: bool = False,
    ) -> None:
        sym_env = dict(parent_env)
        dete_res_to_proc: Dict[str, str] = {}
        active_unit: Optional[Dict[str, Any]] = None
        seen_proc_keys: Dict[str, int] = {}

        def _is_static_proc_key(val: str) -> bool:
            return bool(val) and not any(ch in val for ch in ("<", ">", "{", "}"))

        # 追踪当前作用域嵌套 def 内部调用了 save_msg 的局部包装函数（如 save_completed_flow）
        local_save_wrappers: Set[str] = set(inherited_save_wrappers or set())
        for st_def in stmts:
            if isinstance(st_def, ast.FunctionDef):
                if any(isinstance(sub, ast.Call) and _is_save_msg_call(sub) for sub in ast.walk(st_def)):
                    local_save_wrappers.add(st_def.name)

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
                    # 修复 5 参盲抓 Bug：仅当显式 `flow_name=` 或目标函数第 5 形参名确为流程名语义时才比对
                    flow_arg_node: Optional[ast.AST] = None
                    for kw in fcall.keywords:
                        if kw.arg == "flow_name":
                            flow_arg_node = kw.value
                            break
                    if flow_arg_node is None and len(fcall.args) == 5 and not fcall.keywords:
                        tp = _identify_local_call(fcall)
                        if tp and tp[0] in module_func_defs and tp[1] in module_func_defs[tp[0]]:
                            t_args = [a.arg for a in module_func_defs[tp[0]][tp[1]].args.args]
                            if len(t_args) >= 5 and any(k in t_args[4].lower() for k in ("flow", "key", "process")):
                                flow_arg_node = fcall.args[4]
                        else:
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
                # 局部封装函数（如 save_completed_flow(zd_opt_key)）内部已拼好 sign 与 store='是'
                if isinstance(scall.func, ast.Name) and scall.func.id in local_save_wrappers:
                    continue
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
                    idem_targets = _is_business_flow_call_in_idem(sub)
                    if idem_targets and active_unit is not None:
                        active_unit["flow_calls"].append((sub, dict(local_env)))
                        for dm, fn_n in idem_targets:
                            rm = dm.split(".")[0]
                            existing = dispatched_calls_by_mod.setdefault(rm, [])
                            if not any(ef == fn_n and ec is sub for ef, ec in existing):
                                existing.append((fn_n, sub))
                    elif _is_save_msg_call(sub, local_save_wrappers) and active_unit is not None:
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
                if _is_static_proc_key(exp_proc):
                    if exp_proc in seen_proc_keys:
                        diags.append(
                            Diagnostic(
                                "ERROR",
                                "DUPLICATE_CURR_PROCESS_KEY",
                                f_label,
                                dete_call.lineno,
                                f"同层并列调度块的流程 KEY `{exp_proc}` 与前序第 {seen_proc_keys[exp_proc]} 行重复，会导致后一个模块命中幂等被永久静默跳过",
                            )
                        )
                    else:
                        seen_proc_keys[exp_proc] = dete_call.lineno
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
                if _is_static_proc_key(exp_sign):
                    if exp_sign in seen_proc_keys:
                        diags.append(
                            Diagnostic(
                                "ERROR",
                                "DUPLICATE_CURR_PROCESS_KEY",
                                f_label,
                                deter_call.lineno,
                                f"同层并列调度块的流程 KEY `{exp_sign}` 与前序第 {seen_proc_keys[exp_sign]} 行重复，会导致后一个模块命中幂等被永久静默跳过",
                            )
                        )
                    else:
                        seen_proc_keys[exp_sign] = deter_call.lineno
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

            # 当前不在活跃调度单元内：仅检查是否存在裸调业务子流程入口，豁免纯运维工程、仅统计分支与二层分发器
            if isinstance(stmt, ast.FunctionDef):
                _audit_stmt_list(stmt.body, sym_env, local_save_wrappers, in_stat_only_branch)
            elif isinstance(stmt, (ast.For, ast.While)):
                _audit_stmt_list(stmt.body, sym_env, local_save_wrappers, in_stat_only_branch)
            elif isinstance(stmt, ast.Try):
                _audit_stmt_list(stmt.body, sym_env, local_save_wrappers, in_stat_only_branch)
                for h in stmt.handlers:
                    _audit_stmt_list(h.body, sym_env, local_save_wrappers, in_stat_only_branch)
                if stmt.finalbody:
                    _audit_stmt_list(stmt.finalbody, sym_env, local_save_wrappers, in_stat_only_branch)
            elif isinstance(stmt, ast.If):
                if not _is_main_guard(stmt):
                    test_txt = _short_expr(stmt.test, 120)
                    is_stat_branch = in_stat_only_branch or ("仅统计数量" in test_txt) or ("stat_only" in test_txt)
                    _audit_stmt_list(stmt.body, sym_env, local_save_wrappers, is_stat_branch)
                    if stmt.orelse:
                        _audit_stmt_list(stmt.orelse, sym_env, local_save_wrappers, in_stat_only_branch)
            else:
                if has_any_idem_in_file and not in_stat_only_branch:
                    for sub in ast.walk(stmt):
                        if isinstance(sub, ast.Call):
                            tpair = _identify_strict_flow_dispatch_call(sub)
                            if tpair is not None:
                                root_t = tpair[0].split(".")[0]
                                # 豁免内部自带幂等校验的二层分发器/切号工具
                                is_sub_dispatcher = (
                                    "start_execute" in root_t
                                    or root_t in module_has_internal_idem
                                    or any(k in root_t for k in ("account", "login", "switch"))
                                )
                                if not is_sub_dispatcher:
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
    return diags, dispatched_calls_by_mod, imported_local_roots, has_tristate_none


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
    se_diags, dispatched_calls_by_mod, _, has_tristate_none = _audit_start_execute(app_dir / "start_execute.py", app_dir)
    diags.extend(se_diags)
    dispatched_modules = set(dispatched_calls_by_mod.keys())

    # 2. 检查框架文件语法、嵌套包导入与客户端官方 RP002-A/B 契约（跳过 _lib.py）
    main_has_global_cfg = False
    main_has_param_ital = False
    global_data_log_kind = "missing"
    for fw_name in ("main.py", "global_data.py"):
        fw_path = app_dir / fw_name
        if not fw_path.is_file():
            continue
        try:
            fw_src = fw_path.read_text(encoding="utf-8-sig")
            fw_tree = _parse_ast_quiet(fw_src, filename=str(fw_path))
            diags.extend(_check_unimported_known_symbols(fw_tree, str(fw_path)))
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
                elif isinstance(n, ast.Call):
                    dn = _get_dotted_name(n.func)
                    if fw_name == "main.py":
                        if dn.endswith("global_data.config") or dn == "config":
                            main_has_global_cfg = True
                        if dn == "paramItal" or dn.endswith(".paramItal"):
                            main_has_param_ital = True
                    elif fw_name == "global_data.py":
                        if dn.endswith("zbot.log.init_log") or dn.endswith("log.init_log"):
                            global_data_log_kind = "init_log"
                        elif dn.endswith("init_logging") and global_data_log_kind != "init_log":
                            global_data_log_kind = "init_logging"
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

    if (app_dir / "main.py").is_file():
        if not main_has_global_cfg and (app_dir / "global_data.py").is_file():
            diags.append(
                Diagnostic(
                    "WARN",
                    "RP002_MAIN_CONTRACT",
                    str(app_dir / "main.py"),
                    1,
                    "[客户端 RP002-A critical 门禁预判] `main.py` 未调用 `global_data.config(pm)`",
                )
            )
        if not main_has_param_ital:
            diags.append(
                Diagnostic(
                    "WARN",
                    "RP002_MAIN_CONTRACT",
                    str(app_dir / "main.py"),
                    1,
                    "[客户端 RP002-B critical 门禁预判] `main.py` 未调用 `paramItal(glv=GLV_Z, ...)` 完成参数初始化",
                )
            )
    if (app_dir / "global_data.py").is_file() and global_data_log_kind == "missing":
        diags.append(
            Diagnostic(
                "WARN",
                "RP002_MAIN_CONTRACT",
                str(app_dir / "global_data.py"),
                1,
                "[客户端 RP002-A critical 门禁预判] `global_data.py` 未检测到 `zbot.log.init_log(pm)` 日志初始化",
            )
        )

    # 3. 扫描顶层 `.py` 文件与本地 1 层工具包目录（显式跳过 _lib.py 与 a* 公共指令包目录）
    top_py_files: List[Path] = []
    local_pkg_py_files: List[Path] = []
    with os.scandir(app_dir) as it:
        for entry in sorted(it, key=lambda e: e.name):
            if entry.is_file() and entry.name.endswith(".py") and entry.name not in _FRAMEWORK_PY_FILES:
                top_py_files.append(Path(entry.path))
            elif entry.is_dir(follow_symlinks=False) and _RE_LEFTOVER_TEMP_DIR.match(entry.name):
                diags.append(
                    Diagnostic(
                        "WARN",
                        "LEFTOVER_TEMP_DIR",
                        str(Path(entry.path)),
                        1,
                        f"信鸽应用根目录存在疑似临时测试残留文件夹 `{entry.name}/`，发布前请清理以免随项目同步上传云端",
                    )
                )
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
                    has_tristate_none=has_tristate_none,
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
                    has_tristate_none=has_tristate_none,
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

    # 5. 项目级跨文件 add_col 审计列漂移检测（ADD_COL_SCHEMA_DRIFT）
    proj_add_col_counter: collections.Counter = collections.Counter()
    baseline_ordered_map: Dict[FrozenSet[str], List[str]] = {}
    flow_add_col_records: List[Tuple[Path, int, List[str]]] = []
    def _norm_audit_col_key(k: str) -> str:
        return "RPA日期" if k == "日期" else k

    for py_file in top_py_files:
        stem = py_file.stem
        is_temp = _is_temp_module_name(stem)
        is_dispatched = stem in dispatched_modules
        try:
            f_tree = _parse_ast_quiet(py_file.read_text(encoding="utf-8-sig"), filename=str(py_file))
        except Exception:
            continue
        has_entry = is_dispatched or is_temp or any(
            isinstance(n, ast.FunctionDef) and _is_flow_entry_func_name(n.name)
            for n in f_tree.body
        )
        if not has_entry:
            continue
        calls_keys = _extract_add_col_calls_keys(f_tree)
        if not calls_keys:
            continue
        for ac_ln, ac_keys in calls_keys:
            flow_add_col_records.append((py_file, ac_ln, ac_keys))
        if not is_temp:
            key_set = frozenset(_norm_audit_col_key(k) for k in calls_keys[0][1])
            proj_add_col_counter[key_set] += 1
            if key_set not in baseline_ordered_map:
                baseline_ordered_map[key_set] = list(calls_keys[0][1])

    existing_drift_keys = {
        (d.file, d.line) for d in diags if d.code == "ADD_COL_SCHEMA_DRIFT"
    }
    # 5a) 工程内任意业务子流程若在 add_col 中命中明显页面筛选维度自创后缀，一律预警
    for py_file, ac_ln, ac_keys in flow_add_col_records:
        bad_suffix_keys = [k for k in ac_keys if k.endswith(_ADD_COL_FILTER_SUFFIXES)]
        if bad_suffix_keys and (str(py_file), ac_ln) not in existing_drift_keys:
            diags.append(
                Diagnostic(
                    "WARN",
                    "ADD_COL_SCHEMA_DRIFT",
                    str(py_file),
                    ac_ln,
                    f"`add_excel_col` 的 `add_col` 命中页面筛选维度自创列 {bad_suffix_keys}，请核对下游 MySQL/观远 BI 表结构",
                )
            )
            existing_drift_keys.add((str(py_file), ac_ln))

    # 5b) 若工程内至少 >= 2 个既有非 temp 子流程共享同一主流审计列键集（`'日期'` 与 `'RPA日期'` 等价），对偏离该基线的额外列预警
    if proj_add_col_counter:
        top_key_set, top_count = proj_add_col_counter.most_common(1)[0]
        if top_count >= 2:
            baseline_ordered = baseline_ordered_map[top_key_set]
            for py_file, ac_ln, ac_keys in flow_add_col_records:
                extra_keys = [k for k in ac_keys if _norm_audit_col_key(k) not in top_key_set]
                if extra_keys and (str(py_file), ac_ln) not in existing_drift_keys:
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "ADD_COL_SCHEMA_DRIFT",
                            str(py_file),
                            ac_ln,
                            f"`add_col` 多出同工程主流审计列 {baseline_ordered} 之外的额外列 {extra_keys}，请核对下游 MySQL/观远 BI 表结构",
                        )
                    )
                    existing_drift_keys.add((str(py_file), ac_ln))

    # 6. 检测项目内导入的顶层 a<15+位数字> 公共包物理目录是否缺失（防“_tools.json 假安装”导致运行炸 ModuleNotFoundError）
    imported_packs: Set[str] = set()
    scan_pack_files: List[Path] = []
    for fw_name in ("main.py", "global_data.py", "start_execute.py"):
        fp = app_dir / fw_name
        if fp.is_file():
            scan_pack_files.append(fp)
    scan_pack_files.extend(top_py_files)
    scan_pack_files.extend(local_pkg_py_files)
    for pf in scan_pack_files:
        try:
            p_tree = _parse_ast_quiet(pf.read_text(encoding="utf-8-sig"), filename=str(pf))
        except Exception:
            continue
        for nd in ast.walk(p_tree):
            if isinstance(nd, ast.Import):
                for al in nd.names:
                    root_seg = (al.name or "").split(".")[0]
                    if re.match(r"^a\d{15,}$", root_seg):
                        imported_packs.add(root_seg)
            elif isinstance(nd, ast.ImportFrom) and nd.module:
                root_seg = nd.module.split(".")[0]
                if re.match(r"^a\d{15,}$", root_seg):
                    imported_packs.add(root_seg)

    _KNOWN_PACK_NAMES = {
        "a8509353705923231744": "纵道基础流程指令集",
        "a8499646584401379328": "纵道基础工具指令集",
        "a8509782927837839360": "纵道登录扩展指令集",
        "a8728973842398773248": "纵道抖音流程指令集",
        "a8744590730164502528": "纵道拼多多流程指令集",
        "a8536964372896784384": "纵道淘宝流程指令集",
        "a8787762173989027840": "纵道京东流程指令集",
    }
    missing_pack_dirs = sorted(pk for pk in imported_packs if not (app_dir / pk).is_dir())
    if missing_pack_dirs:
        desc = "、".join(
            f"`{pk}`（{_KNOWN_PACK_NAMES[pk]}）" if pk in _KNOWN_PACK_NAMES else f"`{pk}`"
            for pk in missing_pack_dirs
        )
        diags.append(
            Diagnostic(
                "WARN",
                "MISSING_LOCAL_PACK_DIR",
                str(app_dir),
                1,
                f"代码导入了公共指令集 {desc}，但当前目录缺失对应物理包目录（直接运行将报 `ModuleNotFoundError`）：请在信鸽客户端内引入上述指令集（严禁手动改写 `_tools.json` 或跨项目硬拷 `a*` 目录）",
            )
        )

    diags.sort(key=lambda d: (0 if d.level == "ERROR" else 1, d.file, d.line))
    return diags


def _compute_client_gate_prediction(diags: List[Diagnostic]) -> Dict[str, Any]:
    """根据已检出的官方 v1.0.30 critical 映射项，预判信鸽客户端“审查代码”门禁是否通过。"""
    gate_hits = [d for d in diags if d.code in _CLIENT_GATE_CRITICAL_CODES]
    return {
        "predicted_pass": len(gate_hits) == 0,
        "critical_gate_hit_count": len(gate_hits),
        "critical_gate_codes": sorted({d.code for d in gate_hits}),
    }


def _render_text_report(mode: str, target: str, diags: List[Diagnostic]) -> str:
    errors = [d for d in diags if d.level == "ERROR"]
    warns = [d for d in diags if d.level == "WARN"]
    status = "PASS" if not errors else "FAIL"
    gate = _compute_client_gate_prediction(diags)
    gate_str = (
        "预计 PASS（未命中官方 v1.0.30 critical 门禁红线）"
        if gate["predicted_pass"]
        else f"预计 FAIL（命中 {gate['critical_gate_hit_count']} 项官方门禁高危项：{', '.join(gate['critical_gate_codes'])}）"
    )

    lines: List[str] = []
    lines.append(
        f"# 信鸽静态合规检查报告（模式：`{mode}` | 结论：**{status}** | ERROR: {len(errors)}, WARN: {len(warns)}）"
    )
    lines.append(f"- **检查目标**：`{target}`")
    lines.append(f"- **信鸽客户端官方审查（`v1.0.30`）门禁预判**：{gate_str}")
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
            "client_review_gate": _compute_client_gate_prediction(diags),
            "diagnostics": [asdict(d) for d in diags],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(_render_text_report(mode, str(target_path), diags))

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
