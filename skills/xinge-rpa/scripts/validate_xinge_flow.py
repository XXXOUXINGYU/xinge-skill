#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""信鸽 RPA 双模式静态合规校验器（v3.0：`file` 单文件强门禁 + `project` 投产前全链路审计）。

仅使用 Python 3.8+ 标准库，坚持“新严老宽”双档分级：
- `--mode file`（新建或迁移的正式 `.py` 强门禁）：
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
import functools
import io
import tokenize
import json
import os
import re
import sys
import warnings
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

if __package__:
    from ._xinge_contracts import (
        _arg,
        _unwrap_slice,
        _get_dotted_name,
        _is_main_guard,
        _scope_nodes,
        _ordered,
        _extract_add_col_calls_keys,
        _installed_pack,
        _load_tool_entries,
        _missing_pack_module,
        _pack_imports,
        _pack_has_module,
        _pack_root_name,
    )
else:
    from _xinge_contracts import (
        _arg,
        _unwrap_slice,
        _get_dotted_name,
        _is_main_guard,
        _scope_nodes,
        _ordered,
        _extract_add_col_calls_keys,
        _installed_pack,
        _load_tool_entries,
        _missing_pack_module,
        _pack_imports,
        _pack_has_module,
        _pack_root_name,
    )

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
_HELPER_MOD_SUFFIXES = (
    "_utils",
    "_util",
    "_stat_record",
    "_http",
    "_sign",
    "_signer",
    "_helper",
    "_helpers",
    "_common",
    "_client",
    "_api",
)
_RE_NESTED_PACK = re.compile(r"(?:^|\.)a\d+\.a\d+(?:\.|$)")
_RE_PACK_ROOT = re.compile(r"^a\d+$")
_RE_REAL_BASE65 = re.compile(r"BASE65:[A-Za-z0-9+/=_-]{24,}")
_RE_HARDCODED_TS = re.compile(r"(?:^|[?&])ts___=(\d{10,13})(?=$|&)")
_RE_HARDCODED_CO_ID = re.compile(r"(?:^|[?&])(?:owner_co_id|authorize_co_id)=(\d{5,})(?=$|&)")
_RE_HARDCODED_CHROME_UA = re.compile(r"Chrome/\d{2,3}\.\d+\.\d+\.\d+")
_RE_HARDCODED_SEC_CH_UA = re.compile(r'(?i)(?:Google Chrome|Chromium)"\s*;\s*v="\d+')
_RE_INVALID_MIME_PARAM = re.compile(
    r"(?i)\b(?:application|text|multipart|image|audio|video|\*)/[a-z0-9.*+-]+\s*,\s*(?:charset|boundary|q)\s*="
)
_RE_HARDCODED_JWT = re.compile(r"(?:Bearer\s+)?eyJ[A-Za-z0-9_-]{20,}\.eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}")
_RE_HARDCODED_CLOUD_AK = re.compile(r"\b(?:LTAI[A-Za-z0-9]{12,24}|AKID[A-Za-z0-9]{20,40}|AKIA[0-9A-Z]{16})\b")
_RE_HARDCODED_BIZ_DATE = re.compile(
    r"^20[2-3]\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?:\s+\d{2}:\d{2}:\d{2})?$"
)
_RE_LEFTOVER_TEMP_DIR = re.compile(r"(?i)^(?:tmp[a-z0-9_]{4,}|temp_test.*|[._]?pytest_cache)$")
_RP004A_REQUIRED_PARAMS = ("start_date", "end_date", "account", "shop_name", "flow_name")
_SENSITIVE_CRED_KEYS = {
    "password",
    "passwd",
    "pwd",
    "api_secret",
    "app_secret",
    "access_key_secret",
    "secret_key",
    "private_key",
    "secret_access_key",
    "access_token",
    "auth_token",
    "api_token",
}
_CRED_PLACEHOLDER_MARKERS = (
    "<",
    ">",
    "{",
    "}",
    "todo",
    "替换",
    "占位",
    "示例",
    "demo",
    "example",
    "your_",
    "xxx",
    "***",
    "123456",
    "password",
    "token",
    "secret",
)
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
    "FILE_NOT_FOUND",
    "DIR_NOT_FOUND",
    "READ_ERROR",
    "SYNTAX_ERROR",
    "MISSING_START_EXECUTE",
    "MISSING_START_FUNC",
    "INVALID_START_SIGNATURE",
    "CALL_SIGNATURE_MISMATCH",
    "MISSING_IMPORTED_MODULE",
    "MISSING_TARGET_FUNC",
    "RP002_MAIN_CONTRACT",
    "RP003_SHOP_UNIQUE_TAG",
    "UNGUARDED_FLOW_DISPATCH",
    "IDEMPOTENCY_MISSING_FLOW_CALL",
    "IDEMPOTENCY_MISSING_SAVE_MSG",
    "IDEMPOTENCY_SIGN_MISMATCH",
    "DUPLICATE_CURR_PROCESS_KEY",
    "FLOW_KEY_ARG_MISMATCH",
    "SAVE_MSG_MISSING_SIGN",
    "SAVE_MSG_STORE_DISABLED",
    "RP004_ENTRY_PARAM_NAMES",
    "RP004_FILE_NAME_ORDER",
    "RP004_ADD_COL_AND_STORAGE_PAIR",
    "RP004_ADD_COL_REQUIRED_KEYS",
    "RP004_EXEC_TAG_ORDER",
    "RP004_DAILY_LOOP_CONTRACT",
    "DAILY_EXEC_TAG_MISSING_DATE",
    "UNSAFE_GLV_DATE_OBJ_LOOP",
    "END_DATE_MIDNIGHT_TRUNCATION",
    "DATE_DOUBLE_NEGATIVE_MINUS",
    "RPA_DATE_MISSING_QUOTE",
    "PY001_BAD_EXCEPT_NAME",
    "PY001_UNIMPORTED_SYMBOL",
    "PY002_SILENT_EXCEPT",
    "PY008_DUP_FUNC_DEF",
    "UNGUARDED_TOPLEVEL_CALL",
    "YINGDAO_IMPORT_RESIDUE",
    "YINGDAO_SYMBOL_RESIDUE",
    "NESTED_PACK_IMPORT",
    "CALLED_TEMP_MODULE",
    "MOUNTED_TEMP_MODULE",
    "SC001_HARDCODED_CREDENTIAL",
    "HARDCODED_PRIVATE_KEY",
    "UNCOMMENTED_BASE65_PARAM",
    "ADD_EXCEL_COL_FLOW_KEY_RISK",
    "ADD_EXCEL_COL_END_EXCEL_BUG",
    "ADD_EXCEL_COL_STR_COL_BUG",
    "BYPASS_OFFICIAL_ADD_EXCEL_COL",
    "BASE_PACK_BUGGY_API",
    "ZBOT_WAIT_ELEMENT_BUG",
    "ZWEB_DOWNLOAD_TYPO",
    "HTTPSEND_INVALID_CALL_CONTRACT",
    "INVALID_MIME_HEADER_SYNTAX",
    "FLOW_IMPLICIT_NONE_RETURN",
    "MISSING_LOCAL_PACK_DIR",
    "UNREGISTERED_PACK_IN_TOOLS_JSON",
    "INVALID_TOOLS_JSON",
    "MISSING_LOCAL_PACK_MODULE",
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
    "generate_date_data_dwm",
    "get_flow_cfg",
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
        try:
            return ast.parse(source, filename=filename)
        except ValueError as exc:
            # Python 3.8~3.11 遇到含 NUL 字节（\x00）的源码时 ast.parse 抛 ValueError 而非 SyntaxError
            syn = SyntaxError(str(exc))
            syn.filename = filename
            syn.lineno = 1
            raise syn from exc


def _read_module(path: Path) -> Tuple[str, ast.Module]:
    """遵循 Python 编码声明，未声明且不是 UTF-8 的源码给出可定位的 READ_ERROR。"""
    data = path.read_bytes()
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    except (SyntaxError, ValueError) as exc:
        raise UnicodeError("无法识别 Python 文件编码，请检查编码声明或另存为 UTF-8") from exc
    try:
        text = data.decode(encoding)
    except LookupError as exc:
        raise UnicodeError("不支持的 Python 文件编码") from exc
    return text, _parse_ast_quiet(text, filename=str(path))


def _failure_alert(call: ast.Call) -> bool:
    state = _arg(call, "state", 4)
    return isinstance(state, ast.Constant) and state.value == "失败"


def _name_order(expr: ast.AST) -> List[str]:
    """直接读表达式中的名称顺序，避免字符串常量、截断或缺少 ast.unparse 改变判定。"""
    return [n.id for n in sorted(
        (n for n in ast.walk(expr) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)),
        key=lambda n: (n.lineno, n.col_offset),
    )]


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
    if isinstance(node, ast.JoinedStr):
        parts = [
            "{" + _short_expr(v.value, max_len) + "}" if isinstance(v, ast.FormattedValue)
            else str(getattr(v, "value", "")) for v in node.values
        ]
        return ("f" + repr("".join(parts)))[:max_len]
    return ast.dump(node)[:max_len]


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
    """按作用域检查已知外部符号。导入一个 SDK 子模块不等于导入全部兄弟模块。"""
    diagnostics: List[Diagnostic] = []
    known_star_exports = {
        "zbot.by": {"GLV_Z", "GLV_LOG", "PathType", "ClickType", "ClickMode", "InputMode",
                    "DateOptType", "DateOptMode", "ExcelDrive", "VerificationType"},
        "zbot.zweb": {"zweb"}, "openpyxl": {"Workbook", "load_workbook"}, "datetime": {"datetime", "time"},
        "message_module": {"save_msg", "deter_exe_msg", "dete_exec_msg_sub"},
        "excel_module": {"add_excel_col"}, "data_module": {"data_storage", "LIST_dic_list"},
        "param_module": {"paramItal", "get_flow_cfg"}, "tools_module": {"generate_date_data_dwm"},
        "create_folder": {"folder_create"}, "Tools": {"get_file_name"},
    }
    comp_types = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)

    def _walk_scope(scope: ast.AST):
        if isinstance(scope, comp_types):
            # 推导式子作用域：首个 generator.iter 已在父作用域求值，此处只遍历目标与内层表达式
            stack: List[ast.AST] = []
            for idx, gen in enumerate(scope.generators):
                stack.append(gen.target)
                if idx > 0:
                    stack.append(gen.iter)
                stack.extend(gen.ifs)
            if isinstance(scope, ast.DictComp):
                stack.append(scope.key)
                stack.append(scope.value)
            else:
                stack.append(scope.elt)
        else:
            stack = list(ast.iter_child_nodes(scope))
        while stack:
            cur = stack.pop()
            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)) or _is_main_guard(cur):
                yield cur
                continue
            if isinstance(cur, comp_types):
                if cur.generators:
                    stack.append(cur.generators[0].iter)
                yield cur
                continue
            yield cur
            stack.extend(ast.iter_child_nodes(cur))

    def check(scope, inherited, imported):
        bound = set(inherited)
        modules = set(imported)
        children = []
        loads = []
        for node in _walk_scope(scope):
            if isinstance(node, ast.Import):
                for a in node.names:
                    bound.add(a.asname or a.name.split(".")[0])
                    modules.add(a.name)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                modules.add(mod)
                for a in node.names:
                    if a.name == "*":
                        bound.update(known_star_exports.get(mod, known_star_exports.get(mod.split(".")[-1], ())))
                    else:
                        bound.add(a.asname or a.name)
                        modules.add(f"{mod}.{a.name}")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                bound.add(node.name)
                children.append(node)
            elif isinstance(node, (ast.Lambda,) + comp_types) or _is_main_guard(node):
                children.append(node)
            elif isinstance(node, ast.arg):
                bound.add(node.arg)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                bound.add(node.id)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                bound.add(node.name)
            elif type(node).__name__ in ("MatchAs", "MatchStar") and getattr(node, "name", None):
                bound.add(node.name)
            elif type(node).__name__ == "MatchMapping" and getattr(node, "rest", None):
                bound.add(node.rest)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in _KNOWN_EXTERNAL_SYMBOLS:
                loads.append((node.lineno, node.id))
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "zbot":
                if node.attr in ("log", "date", "zweb", "by", "text", "logging", "win"):
                    loads.append((node.lineno, "zbot." + node.attr))
        seen = set()
        for line, key in sorted(loads):
            if "." in key:
                if "zbot" not in bound or key in modules or any(m.startswith(key + ".") for m in modules):
                    continue
            elif key in bound:
                continue
            if key not in seen:
                seen.add(key)
                diagnostics.append(Diagnostic("ERROR", "PY001_UNIMPORTED_SYMBOL", f_label, line,
                                              f"[客户端 PY001] 使用了未导入或未绑定的符号 `{key}`，请核对当前作用域的导入"))
        for child in children:
            check(child, bound, modules)

    check(tree, set(), set())
    return diagnostics


_NON_RECOVERY_CALL_NAMES = {
    "info",
    "warn",
    "warning",
    "error",
    "debug",
    "exception",
    "critical",
    "log",
    "print",
    "sleep",
    "print_exc",
    "format_exc",
    "print_exception",
    "format_exception",
}

_PURE_DIAG_RHS_CALLS = _NON_RECOVERY_CALL_NAMES | {
    "str",
    "repr",
    "type",
    "len",
    "getattr",
    "format",
    "dumps",
    "strip",
    "lstrip",
    "rstrip",
    "replace",
    "join",
    "split",
    "get",
    "lower",
    "upper",
    "encode",
    "decode",
    "p",
    "exc_info",
}


def _expr_has_side_effect_call(expr: Optional[ast.AST]) -> bool:
    if expr is None:
        return False
    for sub in ast.walk(expr):
        if isinstance(sub, ast.Call):
            fn = sub.func
            tail = fn.attr if isinstance(fn, ast.Attribute) else _get_dotted_name(fn).split(".")[-1]
            if tail not in _PURE_DIAG_RHS_CALLS:
                return True
    return False


def _collect_except_context_map(tree: ast.AST) -> Dict[int, Tuple[ast.Try, Set[str]]]:
    """为每个 ExceptHandler 计算所属 Try 节点以及异常块外部后续路径（含所在循环体）读取的活跃变量集。"""
    result: Dict[int, Tuple[ast.Try, Set[str]]] = {}

    def _loads_in_node(node: ast.AST, exclude_id: int) -> Set[str]:
        found: Set[str] = set()
        stack: List[ast.AST] = [node]
        while stack:
            cur = stack.pop()
            if id(cur) == exclude_id:
                continue
            if isinstance(cur, ast.Name) and isinstance(cur.ctx, ast.Load):
                found.add(cur.id)
            stack.extend(ast.iter_child_nodes(cur))
        return found

    def _walk_stmts(
        stmts: List[ast.stmt],
        after_nodes: List[ast.AST],
        outermost_loop: Optional[ast.AST],
        shared_globals: Set[str],
    ) -> None:
        for idx, stmt in enumerate(stmts):
            next_after = list(stmts[idx + 1:]) + after_nodes
            if isinstance(stmt, ast.Try):
                handler_after = list(stmt.finalbody) + next_after
                for h in stmt.handlers:
                    live_loads: Set[str] = set(shared_globals)
                    h_id = id(h)
                    for an in handler_after:
                        live_loads |= _loads_in_node(an, h_id)
                    if outermost_loop is not None:
                        live_loads |= _loads_in_node(outermost_loop, h_id)
                    result[h_id] = (stmt, live_loads)
                _walk_stmts(
                    stmt.body,
                    list(stmt.handlers) + list(stmt.orelse) + list(stmt.finalbody) + next_after,
                    outermost_loop,
                    shared_globals,
                )
                for h in stmt.handlers:
                    _walk_stmts(h.body, handler_after, outermost_loop, shared_globals)
                if stmt.orelse:
                    _walk_stmts(stmt.orelse, handler_after, outermost_loop, shared_globals)
                if stmt.finalbody:
                    _walk_stmts(stmt.finalbody, next_after, outermost_loop, shared_globals)
            elif isinstance(stmt, ast.If):
                _walk_stmts(stmt.body, next_after, outermost_loop, shared_globals)
                if stmt.orelse:
                    _walk_stmts(stmt.orelse, next_after, outermost_loop, shared_globals)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                _walk_stmts(stmt.body, next_after, outermost_loop, shared_globals)
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                _walk_stmts(stmt.body, list(stmt.orelse) + next_after, outermost_loop or stmt, shared_globals)
                if stmt.orelse:
                    _walk_stmts(stmt.orelse, next_after, outermost_loop, shared_globals)
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                fn_shared: Set[str] = set()
                for sub in _scope_nodes(stmt):
                    if isinstance(sub, (ast.Global, ast.Nonlocal)):
                        fn_shared.update(sub.names)
                _walk_stmts(stmt.body, [], None, fn_shared)

    _walk_stmts(getattr(tree, "body", []), [], None, set())
    return result


def _assign_target_has_external_effect(target: ast.AST, live_outside_loads: Optional[Set[str]]) -> bool:
    if isinstance(target, (ast.Attribute, ast.Subscript)):
        return True
    if isinstance(target, ast.Name):
        if live_outside_loads is None:
            return True
        return target.id in live_outside_loads
    if isinstance(target, (ast.Tuple, ast.List)):
        return any(_assign_target_has_external_effect(elt, live_outside_loads) for elt in target.elts)
    if isinstance(target, ast.Starred):
        return _assign_target_has_external_effect(target.value, live_outside_loads)
    return False


def _except_has_recovery(stmts: List[ast.stmt], live_outside_loads: Optional[Set[str]] = None) -> bool:
    # 仅判断语句的实际恢复效果：纯日志/traceback 与仅在 except 块内消费的死局部变量不构成恢复。
    for stmt in stmts:
        if isinstance(stmt, (ast.Raise, ast.Return)):
            return True
        if isinstance(stmt, ast.Assign):
            if any(_assign_target_has_external_effect(t, live_outside_loads) for t in stmt.targets):
                return True
            if _expr_has_side_effect_call(stmt.value):
                return True
            continue
        if isinstance(stmt, ast.AnnAssign):
            if stmt.value is not None:
                if _assign_target_has_external_effect(stmt.target, live_outside_loads):
                    return True
                if _expr_has_side_effect_call(stmt.value):
                    return True
            continue
        if isinstance(stmt, ast.AugAssign):
            if _assign_target_has_external_effect(stmt.target, live_outside_loads):
                return True
            if _expr_has_side_effect_call(stmt.value):
                return True
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            fn = stmt.value.func
            tail = fn.attr if isinstance(fn, ast.Attribute) else _get_dotted_name(fn).split(".")[-1]
            if tail not in _NON_RECOVERY_CALL_NAMES:
                return True
        for attr in ("body", "orelse", "finalbody"):
            block = getattr(stmt, attr, None)
            if isinstance(block, list) and _except_has_recovery(block, live_outside_loads):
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


def _fn_param_count(fn: ast.AST) -> int:
    if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return 0
    return (
        len(getattr(fn.args, "posonlyargs", []))
        + len(fn.args.args)
        + len(fn.args.kwonlyargs)
    )


def _is_standard_flow_entry_def(fn: ast.AST, min_params: int = 4) -> bool:
    if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    if not _is_flow_entry_func_name(fn.name):
        return False
    return _fn_param_count(fn) >= min_params or fn.args.vararg is not None or fn.args.kwarg is not None


def _module_has_standard_flow_entry(tree: ast.AST, min_params: int = 4) -> bool:
    return any(_is_standard_flow_entry_def(s, min_params=min_params) for s in getattr(tree, "body", []))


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
    start_exec_path: Path, read_module=_read_module,
) -> Tuple[Dict[str, List[Tuple[str, ast.Call]]], List[Tuple[str, ast.Call]], bool]:
    """读取同目录 `start_execute.py` 中的业务子流程调度调用（支持幂等块动态反推任意入口名与三态 `is None` 检测）。"""
    by_mod: Dict[str, List[Tuple[str, ast.Call]]] = {}
    all_calls: List[Tuple[str, ast.Call]] = []
    has_tristate_none = False
    if not start_exec_path.is_file():
        return by_mod, all_calls, has_tristate_none
    try:
        tree = read_module(start_exec_path)[1]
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
            if (p_mod, p_fn) in idem_dispatched:
                by_mod.setdefault(p_mod, []).append((p_fn, node))
                all_calls.append((p_fn, node))
            elif _is_flow_entry_func_name(p_fn):
                has_star = any(isinstance(a, ast.Starred) for a in node.args) or any(kw.arg is None for kw in node.keywords)
                arg_cnt = len(node.args) + len(node.keywords)
                if p_mod.endswith(_HELPER_MOD_SUFFIXES) and not has_star and arg_cnt < 4:
                    continue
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


def _entry_fn_compatible_with_start_execute_context(start_exec_path: Path, fn: ast.FunctionDef, read_module=_read_module) -> bool:
    """当新子流程尚未挂载进 `start_execute.py` 时，检查其必填形参是否均可由 `start_execute.py` 调度作用域提供。"""
    if not start_exec_path.is_file():
        return False
    try:
        tree = read_module(start_exec_path)[1]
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


def _workbook_diagnostics(fn, f_label, add_cols):
    """按工作簿、保存路径、实际入库调用关联页签与静态表头，不合并独立文件。"""
    result = []
    books, sheets, saved, arrays = {}, {}, {}, {}
    path_aliases: Dict[str, str] = {}
    cut_paths: Set[str] = set()
    loop_depth = {}
    # 较深的循环中 create_sheet 可能执行多次，即使已删除默认页签。
    def depths(node, depth):
        if isinstance(node, (ast.Assign, ast.Call)):
            loop_depth[node] = depth
        child_depth = depth + int(isinstance(node, (ast.For, ast.While, ast.ListComp)))
        for child in ast.iter_child_nodes(node):
            if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                depths(child, child_depth)

    def strings(expr):
        if isinstance(expr, ast.Name):
            return list(arrays.get(expr.id, []))
        if isinstance(expr, (ast.List, ast.Tuple)):
            return [v.value for v in expr.elts if isinstance(v, ast.Constant) and isinstance(v.value, str)]
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
            left_s = strings(expr.left)
            right_s = strings(expr.right)
            if left_s or right_s:
                return left_s + right_s
        return []

    def path(expr):
        return ast.dump(expr) if expr is not None else ""

    def book_for(expr):
        p = path(expr)
        if p in cut_paths:
            return None
        if p in saved:
            return saved[p]
        if isinstance(expr, ast.Name):
            aliased = path_aliases.get(expr.id)
            if aliased and aliased in cut_paths:
                return None
            if aliased and aliased in saved:
                return saved[aliased]
        unique_books = list({id(b): b for b in books.values()}.values())
        if len(unique_books) == 1:
            if len(saved) == 1:
                return next(iter(saved.values()))
            if not saved:
                return unique_books[0]
        return None

    def new_sheet_ref(book):
        return {"book": book, "header_locked": False, "row1_seen": False}

    depths(fn, 0)
    # LIST_dic_list 的 col_arr 和循环写入的首行同源。
    table_headers = {}
    creation_targets = {}
    warned = set()
    for node in _ordered(fn, (ast.Assign, ast.Call, ast.Delete, ast.For)):
        if isinstance(node, ast.Assign):
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                continue
            name = node.targets[0].id
            val = node.value
            arrays[name] = strings(val)
            if isinstance(val, ast.Name) and val.id not in books and val.id not in sheets:
                path_aliases[name] = path_aliases.get(val.id, path(val))
            elif isinstance(val, ast.Call):
                dot = _get_dotted_name(val.func)
                if dot in ("Workbook", "openpyxl.Workbook"):
                    write_only = _arg(val, "write_only", 0)
                    no_default = isinstance(write_only, ast.Constant) and write_only.value is True
                    books[name] = {"count": int(not no_default), "depth": loop_depth[node], "first": None,
                                   "headers": set(), "repeated": False}
                elif dot.endswith(".create_sheet") or dot.endswith(".add_sheet"):
                    owner = dot.rpartition(".")[0]
                    if owner in books:
                        sheets[name] = new_sheet_ref(books[owner])
                    creation_targets[val] = name
                elif dot.split(".")[-1] == "LIST_dic_list":
                    table_headers[name] = strings(_arg(val, "col_arr", 2))
                else:
                    path_aliases[name] = path(val)
            elif isinstance(val, ast.Attribute) and val.attr == "active":
                owner = _get_dotted_name(val.value)
                if owner in books:
                    sheets[name] = new_sheet_ref(books[owner])
            elif isinstance(val, ast.Subscript):
                owner = _get_dotted_name(val.value)
                if owner in books:
                    sheets[name] = new_sheet_ref(books[owner])
                elif isinstance(val.value, ast.Attribute) and val.value.attr == "worksheets":
                    w_owner = _get_dotted_name(val.value.value)
                    if w_owner in books:
                        sheets[name] = new_sheet_ref(books[w_owner])
            elif isinstance(val, ast.Name) and val.id in books:
                books[name] = books[val.id]
            elif isinstance(val, ast.Name) and val.id in sheets:
                sheets[name] = sheets[val.id]
        elif isinstance(node, ast.Delete):
            for t in node.targets:
                if isinstance(t, ast.Subscript) and _get_dotted_name(t.value) in books:
                    books[_get_dotted_name(t.value)]["count"] -= 1
        elif isinstance(node, ast.For):
            src = node.iter
            if isinstance(src, ast.Call) and _get_dotted_name(src.func) == "enumerate" and src.args:
                src = src.args[0]
            row_header = table_headers.get(_get_dotted_name(src))
            if not row_header and isinstance(src, (ast.Tuple, ast.List)) and src.elts:
                row_header = strings(src.elts[0])
            col_header = strings(src) if not row_header else []
            for op in ast.walk(node):
                if not (isinstance(op, ast.Call) and isinstance(op.func, ast.Attribute) and op.func.attr in ("append", "cell")):
                    continue
                owner = _get_dotted_name(op.func.value)
                sref = sheets.get(owner)
                if sref is None:
                    continue
                if row_header:
                    if not sref["header_locked"] and not sref["row1_seen"]:
                        sref["book"]["headers"].update(row_header)
                        sref["header_locked"] = True
                elif col_header:
                    if op.func.attr == "cell":
                        row_arg = _arg(op, "row", 0)
                        if isinstance(row_arg, ast.Constant) and row_arg.value == 1 and not sref["header_locked"]:
                            sref["book"]["headers"].update(col_header)
                            sref["row1_seen"] = True
                    elif op.func.attr == "append" and isinstance(src, ast.Name) and "head" in src.id.lower():
                        if not sref["header_locked"] and not sref["row1_seen"]:
                            sref["book"]["headers"].update(col_header)
                            sref["header_locked"] = True
        elif isinstance(node, ast.Call):
            dot = _get_dotted_name(node.func)
            owner, _, op = dot.rpartition(".")
            book = books.get(owner)
            if book is not None:
                if op in ("create_sheet", "add_sheet"):
                    book["count"] += 1
                    book["first"] = book["first"] or node.lineno
                    book["repeated"] |= loop_depth[node] > book["depth"]
                    if node in creation_targets:
                        sheets[creation_targets[node]] = new_sheet_ref(book)
                elif op in ("remove", "remove_sheet", "delete_sheet"):
                    victim = _arg(node, "worksheet", 0)
                    v_ref = sheets.get(_get_dotted_name(victim))
                    is_worksheets_sub = (
                        isinstance(victim, ast.Subscript)
                        and isinstance(victim.value, ast.Attribute)
                        and victim.value.attr == "worksheets"
                        and _get_dotted_name(victim.value.value) == owner
                    )
                    if (_get_dotted_name(victim) == owner + ".active" or
                            (v_ref is not None and v_ref["book"] is book) or
                            (isinstance(victim, ast.Subscript) and _get_dotted_name(victim.value) == owner) or
                            is_worksheets_sub):
                        book["count"] -= 1
                elif op == "save":
                    snap = dict(book)
                    snap["headers"] = set(book["headers"])
                    saved[path(_arg(node, "filename", 0))] = snap
            elif owner in sheets:
                sref = sheets[owner]
                b = sref["book"]
                if op == "append":
                    if not sref["header_locked"] and not sref["row1_seen"] and node.args:
                        b["headers"].update(strings(node.args[0]))
                    sref["header_locked"] = True
                elif op == "cell":
                    row, value = _arg(node, "row", 0), _arg(node, "value", 2)
                    if isinstance(row, ast.Constant) and row.value == 1:
                        if not sref["header_locked"] and isinstance(value, ast.Constant) and isinstance(value.value, str):
                            b["headers"].add(value.value)
                        sref["row1_seen"] = True
            if op == "cut_excel":
                for arg in node.args + [kw.value for kw in node.keywords]:
                    p_arg = path(arg)
                    saved.pop(p_arg, None)
                    cut_paths.add(p_arg)
            elif op == "add_excel_col":
                b = book_for(_arg(node, "file_path", 0))
                if b is not None:
                    duplicate = sorted(b["headers"].intersection(add_cols.get(node.lineno, [])))
                    if duplicate:
                        result.append(Diagnostic("WARN", "ADD_COL_DUPLICATE_HEADER", f_label, node.lineno,
                                                 f"表头与 add_col 存在同名列 {duplicate}，每列只保留一个来源"))
            elif op == "data_storage":
                split = _arg(node, "split_table", 5)
                if isinstance(split, ast.Constant) and split.value == "是":
                    continue
                b = book_for(_arg(node, "file_path", 2))
                if b and b["first"] and b["first"] not in warned and (b["count"] > 1 or b["repeated"]):
                    warned.add(b["first"])
                    result.append(Diagnostic("WARN", "MULTI_SHEET_SILENT_DROP", f_label, b["first"],
                                             "工作簿可能保留多个页签，默认仅处理首个 Sheet。请核对默认空页与实际入库表头，"
                                             "同一文件的数据放在首个 Sheet，或分文件独立入库"))
    return result


def _collect_name_ids(node: ast.AST) -> Set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _direct_loop_nodes(loop):
    """不把内层分页、轮询或其他独立循环的证据算到外层。"""
    stack = list(reversed(loop.body))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.For, ast.While, ast.AsyncFor, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        yield node
        stack.extend(reversed(list(ast.iter_child_nodes(node))))


def _assignments(target: ast.AST, value: ast.AST):
    """按位置拆开字面量解包。函数返回值解包的各项均依赖该调用。"""
    if isinstance(target, ast.Name):
        yield target.id, value
    elif isinstance(target, (ast.Tuple, ast.List)):
        if isinstance(value, (ast.Tuple, ast.List)) and len(target.elts) == len(value.elts):
            for t, v in zip(target.elts, value.elts):
                yield from _assignments(t, v)
        else:
            for t in target.elts:
                yield from _assignments(t, value)


_DAILY_MISSING_DATE_MSG = (
    "分天循环内的幂等标识 `execute_tag` / `deter_exe_msg(..., sign=...)` 漏拼当次循环日期变量"
    "（跑多天区间时第 1 天成功后其余天将被全部静默跳过）"
)
_DWM_MISSING_RANGE_MSG = (
    "调用 `generate_date_data_dwm` 计算多周期区间时，幂等标识 `execute_tag` / `deter_exe_msg(..., sign=...)` "
    "必须拼入周期起止区间（如 `{p_start}_{p_end}`），不可仅拼锚点日或周期类型（否则跨周期或同周期重跑去重失效）"
)


def _subscript_root_name(node: ast.AST) -> Optional[str]:
    if not isinstance(node, ast.Subscript):
        return None
    curr = node.value
    while isinstance(curr, ast.Subscript):
        curr = curr.value
    return curr.id if isinstance(curr, ast.Name) else None


def _is_day_timedelta_call(call: ast.Call) -> bool:
    if _get_dotted_name(call.func).split(".")[-1] != "timedelta":
        return False
    kw_names = {kw.arg for kw in call.keywords if kw.arg}
    if "days" in kw_names:
        return True
    if call.args and not (kw_names and kw_names <= {"seconds", "minutes", "hours", "milliseconds", "microseconds"}):
        return True
    return False


def _expr_has_daily_step(expr: ast.AST, loop_targets: Set[str], is_while: bool, has_lhs: bool) -> bool:
    for call in ast.walk(expr):
        if not isinstance(call, ast.Call):
            continue
        tail = _get_dotted_name(call.func).split(".")[-1]
        if tail == "opt_increment_datetime":
            return True
        if _is_day_timedelta_call(call):
            if (loop_targets and (loop_targets & _collect_name_ids(call))) or is_while or has_lhs:
                return True
    return False


def _analyze_daily_and_dwm_tags(fn: ast.AST) -> Tuple[Dict[int, str], Set[int]]:
    """统一追踪分天循环（含循环底更新、while、+=、字典下标传播）与 DWM 多周期起止区间依赖及锚点日混拼。"""
    daily_errors: Dict[int, str] = {}
    dwm_anchor_warns: Set[int] = set()

    def _clone_state(st: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "dates": set(st["dates"]),
            "dwm_vars": set(st["dwm_vars"]),
            "anchor_vars": set(st["anchor_vars"]),
            "dwm_active": bool(st["dwm_active"]),
            "saw_deter": bool(st["saw_deter"]),
            "last_tag_line": st["last_tag_line"],
        }

    def _merge_states(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "dates": a["dates"] | b["dates"],
            "dwm_vars": a["dwm_vars"] | b["dwm_vars"],
            "anchor_vars": a["anchor_vars"] | b["anchor_vars"],
            "dwm_active": a["dwm_active"] or b["dwm_active"],
            "saw_deter": a["saw_deter"] or b["saw_deter"],
            "last_tag_line": b["last_tag_line"] if b["last_tag_line"] is not None else a["last_tag_line"],
        }

    def _stmt_assigns_dwm(stmt: ast.stmt) -> bool:
        val = None
        if isinstance(stmt, ast.Assign):
            val = stmt.value
        elif isinstance(stmt, ast.AnnAssign):
            val = stmt.value
        return (
            isinstance(val, ast.Call)
            and _get_dotted_name(val.func).split(".")[-1] == "generate_date_data_dwm"
        )

    def _inspect_deter_in_expr(
        expr: Optional[ast.AST],
        st: Dict[str, Any],
        in_daily: bool,
        daily_targets: Set[str],
        block_has_dwm: bool,
        record: bool,
    ) -> None:
        if expr is None:
            return
        for sub in ast.walk(expr):
            if isinstance(sub, ast.Call) and _get_dotted_name(sub.func).split(".")[-1] == "deter_exe_msg":
                st["saw_deter"] = True
                if not record:
                    continue
                sign = _arg(sub, "sign", 1)
                if sign is None:
                    continue
                sign_ids = _collect_name_ids(sign)
                sign_has_dwm = bool(sign_ids & st["dwm_vars"])
                sign_has_anchor = bool(sign_ids & st["anchor_vars"])
                sign_has_date = bool(sign_ids & st["dates"]) or _expr_has_daily_step(
                    sign, daily_targets, is_while=False, has_lhs=False
                )
                if st["dwm_active"] or block_has_dwm:
                    if not sign_has_dwm:
                        daily_errors[sub.lineno] = _DWM_MISSING_RANGE_MSG
                    elif sign_has_anchor:
                        dwm_anchor_warns.add(sub.lineno)
                elif in_daily:
                    if not sign_has_date:
                        daily_errors.setdefault(sub.lineno, _DAILY_MISSING_DATE_MSG)

    def _inspect_loop_seeds(loop: ast.AST) -> Tuple[bool, Set[str], Set[str]]:
        my_targets = _collect_name_ids(loop.target) if isinstance(loop, (ast.For, ast.AsyncFor)) else set()
        is_while = isinstance(loop, ast.While)
        day_inputs: Set[str] = set()
        step_seeds: Set[str] = set()
        is_daily = False
        for step in _direct_loop_nodes(loop):
            if isinstance(step, ast.Assign):
                lhs_names: Set[str] = set()
                for t in step.targets:
                    root = _subscript_root_name(t)
                    if root:
                        lhs_names.add(root)
                    else:
                        lhs_names.update(k for k, _ in _assignments(t, step.value))
                if _expr_has_daily_step(step.value, my_targets, is_while=is_while, has_lhs=bool(lhs_names)):
                    is_daily = True
                    step_seeds |= lhs_names
            elif isinstance(step, ast.AnnAssign) and step.value is not None:
                lhs_names = set()
                root = _subscript_root_name(step.target)
                if root:
                    lhs_names.add(root)
                elif isinstance(step.target, ast.Name):
                    lhs_names.add(step.target.id)
                if _expr_has_daily_step(step.value, my_targets, is_while=is_while, has_lhs=bool(lhs_names)):
                    is_daily = True
                    step_seeds |= lhs_names
            elif isinstance(step, ast.AugAssign):
                lhs_names = set()
                root = _subscript_root_name(step.target)
                if root:
                    lhs_names.add(root)
                elif isinstance(step.target, ast.Name):
                    lhs_names.add(step.target.id)
                if _expr_has_daily_step(step.value, my_targets, is_while=is_while, has_lhs=bool(lhs_names)):
                    is_daily = True
                    step_seeds |= lhs_names
            elif isinstance(step, ast.Call):
                tail = _get_dotted_name(step.func).split(".")[-1]
                if tail == "opt_increment_datetime" or (
                    _is_day_timedelta_call(step) and bool(my_targets & _collect_name_ids(step))
                ):
                    is_daily = True
                elif tail in ("get_file_name", "generate_date_data_dwm"):
                    dargs = (
                        [_arg(step, "stat_date", 1)]
                        if tail == "generate_date_data_dwm"
                        else [_arg(step, "start_date", 0), _arg(step, "end_date", 1)]
                    )
                    for arg in dargs:
                        if arg is not None:
                            day_inputs |= my_targets & _collect_name_ids(arg)
            elif isinstance(step, ast.Dict):
                for key, val in zip(step.keys, step.values):
                    if isinstance(key, ast.Constant) and key.value == "RPA日期":
                        day_inputs |= my_targets & _collect_name_ids(val)
        return (is_daily or bool(day_inputs)), day_inputs, step_seeds

    def _walk_stmts(
        stmts: List[ast.stmt],
        st: Dict[str, Any],
        in_daily: bool,
        in_while: bool,
        daily_targets: Set[str],
        enclosing_targets: Set[str],
        record: bool,
    ) -> Dict[str, Any]:
        block_has_dwm = any(_stmt_assigns_dwm(s) for s in stmts)
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                val = stmt.value
                if val is None:
                    continue
                _inspect_deter_in_expr(val, st, in_daily, daily_targets, block_has_dwm, record)
                targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                if isinstance(val, ast.Call) and _get_dotted_name(val.func).split(".")[-1] == "generate_date_data_dwm":
                    dwm_lhs: Set[str] = set()
                    for t in targets:
                        root = _subscript_root_name(t)
                        if root:
                            dwm_lhs.add(root)
                        else:
                            dwm_lhs.update(k for k, _ in _assignments(t, val))
                    st["dwm_active"] = True
                    st["dwm_vars"].update(dwm_lhs)
                    st["dates"].update(dwm_lhs)
                    st["anchor_vars"].difference_update(dwm_lhs)
                    kind = _arg(val, "day_type", 0)
                    stat = _arg(val, "stat_date", 1)
                    is_explicit_day_only = isinstance(kind, ast.Constant) and str(kind.value).lower() in ("day", "日")
                    if isinstance(stat, ast.Name) and not is_explicit_day_only:
                        kind_ids = _collect_name_ids(kind) if kind is not None else set()
                        if (
                            (kind_ids & enclosing_targets)
                            or in_daily
                            or (stat.id in st["dates"])
                            or (isinstance(kind, ast.Constant) and str(kind.value).lower() in ("week", "month", "周", "月"))
                        ):
                            st["anchor_vars"].add(stat.id)
                    continue

                name_updates: Dict[str, Tuple[bool, bool, bool]] = {}
                for t in targets:
                    root = _subscript_root_name(t)
                    if root is not None:
                        rhs_ids = _collect_name_ids(val)
                        if (rhs_ids & st["dates"]) or _expr_has_daily_step(val, daily_targets, in_while, True):
                            st["dates"].add(root)
                        if rhs_ids & st["dwm_vars"]:
                            st["dwm_vars"].add(root)
                        if (rhs_ids & st["anchor_vars"]) and not (rhs_ids & st["dwm_vars"]):
                            st["anchor_vars"].add(root)
                        continue
                    for key, rhs in _assignments(t, val):
                        rhs_ids = _collect_name_ids(rhs)
                        d_date = bool(rhs_ids & st["dates"]) or _expr_has_daily_step(rhs, daily_targets, in_while, True)
                        d_dwm = bool(rhs_ids & st["dwm_vars"])
                        d_anchor = bool(rhs_ids & st["anchor_vars"])
                        name_updates[key] = (d_date, d_dwm, d_anchor)
                        if key == "execute_tag":
                            st["last_tag_line"] = stmt.lineno
                for key, (d_date, d_dwm, d_anchor) in name_updates.items():
                    if d_date:
                        st["dates"].add(key)
                    else:
                        st["dates"].discard(key)
                    if d_dwm:
                        st["dwm_vars"].add(key)
                    else:
                        st["dwm_vars"].discard(key)
                    if d_anchor:
                        st["anchor_vars"].add(key)
                    else:
                        st["anchor_vars"].discard(key)
            elif isinstance(stmt, ast.AugAssign):
                _inspect_deter_in_expr(stmt.value, st, in_daily, daily_targets, block_has_dwm, record)
                rhs_ids = _collect_name_ids(stmt.value)
                rhs_step = _expr_has_daily_step(stmt.value, daily_targets, in_while, True)
                if isinstance(stmt.target, ast.Name):
                    key = stmt.target.id
                    if (rhs_ids & st["dates"]) or rhs_step:
                        st["dates"].add(key)
                    if rhs_ids & st["dwm_vars"]:
                        st["dwm_vars"].add(key)
                    if rhs_ids & st["anchor_vars"]:
                        st["anchor_vars"].add(key)
                    if key == "execute_tag":
                        st["last_tag_line"] = stmt.lineno
                else:
                    root = _subscript_root_name(stmt.target)
                    if root is not None:
                        if (rhs_ids & st["dates"]) or rhs_step:
                            st["dates"].add(root)
                        if rhs_ids & st["dwm_vars"]:
                            st["dwm_vars"].add(root)
                        if (rhs_ids & st["anchor_vars"]) and not (rhs_ids & st["dwm_vars"]):
                            st["anchor_vars"].add(root)
            elif isinstance(stmt, ast.If):
                _inspect_deter_in_expr(stmt.test, st, in_daily, daily_targets, block_has_dwm, record)
                body_st = _walk_stmts(
                    stmt.body, _clone_state(st), in_daily, in_while, daily_targets, enclosing_targets, record
                )
                else_st = (
                    _walk_stmts(
                        stmt.orelse, _clone_state(st), in_daily, in_while, daily_targets, enclosing_targets, record
                    )
                    if stmt.orelse
                    else _clone_state(st)
                )
                b_exit = _stmt_always_terminates(stmt.body) or any(
                    isinstance(x, (ast.Break, ast.Continue)) for x in stmt.body
                )
                e_exit = bool(stmt.orelse) and (
                    _stmt_always_terminates(stmt.orelse)
                    or any(isinstance(x, (ast.Break, ast.Continue)) for x in stmt.orelse)
                )
                if b_exit and not e_exit:
                    else_st["saw_deter"] = else_st["saw_deter"] or body_st["saw_deter"]
                    st = else_st
                elif e_exit and not b_exit:
                    body_st["saw_deter"] = body_st["saw_deter"] or else_st["saw_deter"]
                    st = body_st
                else:
                    st = _merge_states(body_st, else_st)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                for item in stmt.items:
                    _inspect_deter_in_expr(item.context_expr, st, in_daily, daily_targets, block_has_dwm, record)
                st = _walk_stmts(stmt.body, st, in_daily, in_while, daily_targets, enclosing_targets, record)
            elif isinstance(stmt, ast.Try):
                try_st = _walk_stmts(
                    stmt.body, _clone_state(st), in_daily, in_while, daily_targets, enclosing_targets, record
                )
                merged = try_st
                for h in stmt.handlers:
                    h_st = _walk_stmts(
                        h.body, _clone_state(try_st), in_daily, in_while, daily_targets, enclosing_targets, record
                    )
                    merged = _merge_states(merged, h_st)
                if stmt.orelse:
                    merged = _walk_stmts(
                        stmt.orelse, merged, in_daily, in_while, daily_targets, enclosing_targets, record
                    )
                if stmt.finalbody:
                    merged = _walk_stmts(
                        stmt.finalbody, merged, in_daily, in_while, daily_targets, enclosing_targets, record
                    )
                st = merged
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                if isinstance(stmt, ast.While):
                    _inspect_deter_in_expr(stmt.test, st, in_daily, daily_targets, block_has_dwm, record)
                else:
                    _inspect_deter_in_expr(stmt.iter, st, in_daily, daily_targets, block_has_dwm, record)
                my_targets = _collect_name_ids(stmt.target) if isinstance(stmt, (ast.For, ast.AsyncFor)) else set()
                child_enclosing = enclosing_targets | my_targets
                this_is_daily, day_inputs, step_seeds = _inspect_loop_seeds(stmt)
                child_in_daily = in_daily or this_is_daily
                child_daily_targets = daily_targets | (my_targets if this_is_daily else set())
                child_in_while = in_while or isinstance(stmt, ast.While)

                loop_st = _clone_state(st)
                loop_st["saw_deter"] = False
                loop_st["last_tag_line"] = None
                if this_is_daily:
                    loop_st["dates"] = set(st["dates"]) | day_inputs | step_seeds
                    # 第一轮干跑收集循环底更新传递出的日期变量（排除 execute_tag 防倒灌）
                    pass1_st = _walk_stmts(
                        stmt.body,
                        _clone_state(loop_st),
                        child_in_daily,
                        child_in_while,
                        child_daily_targets,
                        child_enclosing,
                        record=False,
                    )
                    carried = (pass1_st["dates"] - {"execute_tag"}) | day_inputs | step_seeds
                    loop_st["dates"] = set(st["dates"]) | carried

                end_st = _walk_stmts(
                    stmt.body,
                    loop_st,
                    child_in_daily,
                    child_in_while,
                    child_daily_targets,
                    child_enclosing,
                    record=record,
                )
                if record and not end_st["saw_deter"] and end_st["last_tag_line"] is not None:
                    if end_st["dwm_active"]:
                        if "execute_tag" not in end_st["dwm_vars"]:
                            daily_errors[end_st["last_tag_line"]] = _DWM_MISSING_RANGE_MSG
                        elif "execute_tag" in end_st["anchor_vars"]:
                            dwm_anchor_warns.add(end_st["last_tag_line"])
                    elif child_in_daily and "execute_tag" not in end_st["dates"]:
                        daily_errors.setdefault(end_st["last_tag_line"], _DAILY_MISSING_DATE_MSG)
                st["saw_deter"] = st["saw_deter"] or end_st["saw_deter"]
                if stmt.orelse:
                    _walk_stmts(
                        stmt.orelse, _clone_state(st), in_daily, in_while, daily_targets, enclosing_targets, record
                    )
            else:
                if (
                    isinstance(stmt, ast.Expr)
                    and isinstance(stmt.value, ast.Call)
                    and isinstance(stmt.value.func, ast.Attribute)
                    and stmt.value.func.attr == "update"
                    and isinstance(stmt.value.func.value, ast.Name)
                ):
                    upd_name = stmt.value.func.value.id
                    upd_ids: Set[str] = set()
                    for a in stmt.value.args:
                        upd_ids |= _collect_name_ids(a)
                    for kw in stmt.value.keywords:
                        upd_ids |= _collect_name_ids(kw.value)
                    if upd_ids & st["dates"]:
                        st["dates"].add(upd_name)
                    if upd_ids & st["dwm_vars"]:
                        st["dwm_vars"].add(upd_name)
                _inspect_deter_in_expr(stmt, st, in_daily, daily_targets, block_has_dwm, record)
        return st

    init_state: Dict[str, Any] = {
        "dates": set(),
        "dwm_vars": set(),
        "anchor_vars": set(),
        "dwm_active": False,
        "saw_deter": False,
        "last_tag_line": None,
    }
    _walk_stmts(getattr(fn, "body", []), init_state, False, False, set(), set(), record=True)
    return daily_errors, dwm_anchor_warns


def _daily_tag_errors(fn: ast.FunctionDef) -> Set[int]:
    """从统计日追踪到幂等键。"""
    return set(_analyze_daily_and_dwm_tags(fn)[0].keys())


def _dwm_anchor_lines(fn: ast.FunctionDef) -> Set[int]:
    """同一周期键已含计算出的区间，又直接拼入遍历日时，跨日补数会产生不同的键。"""
    return _analyze_daily_and_dwm_tags(fn)[1]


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
    role: str = "auto",
    expected_calls: Optional[List[Tuple[str, ast.Call]]] = None,
    enforce_rpa_date_error: bool = True,
    check_helper_bloat: bool = True,
    has_tristate_none: Optional[bool] = None,
    *, strict_new_flow: Optional[bool] = None, read_module=_read_module,
    result_checks: Optional[Set[ast.Call]] = None,
) -> List[Diagnostic]:
    """对单个信鸽 `.py` 文件执行静态合规检查（支持 `role='auto'/'flow'` 业务子流程与 `role='utility'` 本地工具模块）。"""
    diags: List[Diagnostic] = []
    f_label = str(file_path)
    # 保持现有 Python 调用兼容，项目模式显式指定本次新流。
    if strict_new_flow is None:
        strict_new_flow = bool(check_helper_bloat)

    if not file_path.is_file():
        diags.append(
            Diagnostic("ERROR", "FILE_NOT_FOUND", f_label, 1, f"目标文件不存在：{file_path}")
        )
        return diags

    if file_path.name == "_lib.py":
        # _lib.py 为信鸽 pip 依赖声明清单文本，不按 Python 源码校验
        return diags

    if role in ("auto", "flow") and file_path.name in ("main.py", "global_data.py", "start_execute.py"):
        # 官方审查清单明确 main.py / global_data.py / start_execute.py 跳过通用业务流规则，仅走 RP002 / RP003 专项审查
        return _validate_framework_file_standalone(file_path)

    try:
        source, tree = read_module(file_path)
    except (OSError, UnicodeError) as exc:
        diags.append(
            Diagnostic("ERROR", "READ_ERROR", f_label, 1, f"文件读取失败：{exc}")
        )
        return diags
    except (SyntaxError, ValueError) as exc:
        diags.append(
            Diagnostic(
                "ERROR",
                "SYNTAX_ERROR",
                f_label,
                getattr(exc, "lineno", None) or 1,
                f"Python 语法错误：{getattr(exc, 'msg', str(exc))}",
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
    mod_calls = expected_calls
    sibling_calls: List[Tuple[str, ast.Call]] = []
    se_tristate = has_tristate_none
    if role in ("auto", "flow") and (mod_calls is None or se_tristate is None):
        se_candidate = file_path.parent / "start_execute.py"
        if se_candidate.is_file():
            by_mod, sibling_calls, det_tristate = _extract_project_dispatch_calls(se_candidate, read_module)
            if mod_calls is None:
                mod_calls = by_mod.get(file_path.stem)
            if se_tristate is None:
                se_tristate = det_tristate

    if role == "auto":
        if (
            not is_framework_file
            and file_path.stem.endswith(_HELPER_MOD_SUFFIXES)
            and not mod_calls
            and not _module_has_standard_flow_entry(tree, min_params=4)
        ):
            role = "utility"
        else:
            role = "flow"

    has_flow_entry_in_body = any(
        isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_flow_entry_func_name(s.name)
        for s in tree.body
    )
    # 显式业务入口和实际挂载优先于文件后缀，例如名为 report_http.py 的业务流。
    is_business_flow = (
        role == "flow" and not is_framework_file and (has_flow_entry_in_body or bool(mod_calls))
    )
    is_helper_mod_name = file_path.stem.endswith(_HELPER_MOD_SUFFIXES) and not is_business_flow

    # 2. 导入检查：禁留 xbot / 嵌套 a*.a*，收集 Session / zweb 变量，并在新代码模式拦截 typing / __future__ 口音
    session_vars: Set[str] = set()
    session_ctor_names: Set[str] = {"requests.Session", "requests.session"}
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
                if mod == "requests":
                    req_alias = alias.asname or "requests"
                    session_ctor_names.add(f"{req_alias}.Session")
                    session_ctor_names.add(f"{req_alias}.session")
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
            if mod in ("requests", "requests.sessions"):
                for al in node.names:
                    if al.name in ("Session", "session"):
                        session_ctor_names.add(al.asname or al.name)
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
            if rhs_fn in ("zweb", "zbot.zweb.zweb"):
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

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            if _get_dotted_name(node.value.func) in session_ctor_names:
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        session_vars.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.value, ast.Call):
            if _get_dotted_name(node.value.func) in session_ctor_names and isinstance(node.target, ast.Name):
                session_vars.add(node.target.id)
        elif isinstance(node, ast.withitem) and isinstance(node.context_expr, ast.Call):
            if _get_dotted_name(node.context_expr.func) in session_ctor_names and isinstance(node.optional_vars, ast.Name):
                session_vars.add(node.optional_vars.id)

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
                        file_path.parent / "start_execute.py", entry_fn, read_module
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

        # RP004-A（新业务流严格档）：未受既有工程异构关键字签名约束时，校验必填 5 参数官方标准命名
        if strict_new_flow and is_business_flow and active_entry_fns:
            has_legacy_custom_kw = bool(
                mod_calls
                and any(
                    kw.arg and kw.arg not in _RP004A_REQUIRED_PARAMS
                    for _, cnode in mod_calls
                    for kw in cnode.keywords
                )
            )
            if not has_legacy_custom_kw and sibling_calls:
                # 若同目录既有兄弟流程已统一采用非标位置参数名（如老项目 s_date/e_date），自动豁免防冲突
                for sib_py in sorted(file_path.parent.glob("*.py")):
                    if (
                        sib_py.name in _FRAMEWORK_PY_FILES
                        or sib_py == file_path
                        or _is_temp_module_name(sib_py.stem)
                        or sib_py.stem.endswith(_HELPER_MOD_SUFFIXES)
                    ):
                        continue
                    try:
                        sib_tree = read_module(sib_py)[1]
                        for sn in sib_tree.body:
                            if isinstance(sn, ast.FunctionDef) and _is_flow_entry_func_name(sn.name):
                                sib_pnames = {a.arg for a in sn.args.args}
                                if len(sib_pnames) >= 5 and not set(_RP004A_REQUIRED_PARAMS).issubset(sib_pnames):
                                    has_legacy_custom_kw = True
                                break
                    except Exception:
                        continue
                    if has_legacy_custom_kw:
                        break

            if not has_legacy_custom_kw:
                for ef_node in active_entry_fns.values():
                    declared_pnames = {
                        a.arg
                        for a in (
                            list(getattr(ef_node.args, "posonlyargs", []))
                            + list(ef_node.args.args)
                            + list(ef_node.args.kwonlyargs)
                        )
                    }
                    has_var_or_kw = ef_node.args.vararg is not None or ef_node.args.kwarg is not None
                    if len(declared_pnames) >= 5 and not has_var_or_kw:
                        missing_std = [p for p in _RP004A_REQUIRED_PARAMS if p not in declared_pnames]
                        if missing_std:
                            diags.append(
                                Diagnostic(
                                    "ERROR",
                                    "RP004_ENTRY_PARAM_NAMES",
                                    f_label,
                                    ef_node.lineno,
                                    f"[客户端 RP004-A critical] 业务子流程入口 `def {ef_node.name}(...)` 缺少官方标准必填参数名 `{missing_std}`（须至少包含 `start_date, end_date, account, shop_name, flow_name`）",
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
                    checked = any(fn == ef_name and call in (result_checks or set()) for fn, call in mod_calls or [])
                    if strict_new_flow or direct_rets or checked:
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
    quoted_at = {}
    for owner in [tree] + list(top_func_defs.values()):
        quoted_vars: Set[str] = set()
        for item in _ordered(owner, (ast.Assign, ast.Dict)):
            if isinstance(item, ast.Assign):
                quoted_at[item.value] = quoted_vars.copy()
                for target in item.targets:
                    if isinstance(target, ast.Name):
                        if _expr_starts_with_single_quote(item.value, quoted_vars):
                            quoted_vars.add(target.id)
                        else:
                            quoted_vars.discard(target.id)
            else:
                for value in item.values:
                    quoted_at[value] = quoted_vars.copy()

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
    except_ctx_map = _collect_except_context_map(tree)
    _CRITICAL_TRY_CALLS = {"data_storage", "save_msg", "add_excel_col"}
    _DEGRADE_LOG_KWS = ("跳过", "忽略", "降级", "不影响", "可选", "非关键")
    _LEGACY_DIAG_LOG_KWS = _DEGRADE_LOG_KWS + ("平台统计", "诊断")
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
            exc_types = node.type.elts if isinstance(node.type, ast.Tuple) else [node.type]
            if any(exc is None or _get_dotted_name(exc) in ("Exception", "BaseException") for exc in exc_types):
                ctx_pair = except_ctx_map.get(id(node))
                parent_try = ctx_pair[0] if ctx_pair is not None else None
                live_loads = ctx_pair[1] if ctx_pair is not None else None
                if not _except_has_recovery(node.body, live_loads):
                    # 豁免明确标注了统计降级或显式注释“可选/忽略/清理”的 except 块
                    ctx_start = max(0, node.lineno - 4)
                    ctx_end = min(len(source_lines), getattr(node, "end_lineno", node.lineno + 3))
                    ctx_txt = "\n".join(line.partition("#")[2] for line in source_lines[ctx_start:ctx_end])
                    is_optional_cleanup = any(
                        kw in ctx_txt
                        for kw in ("stat", "统计", "可选", "清理", "关闭", "close", "quit", "ignore", "忽略", "兜底")
                    )
                    if not is_optional_cleanup and parent_try is not None and parent_try.body:
                        try_start = parent_try.body[0].lineno
                        try_end = max(getattr(s, "end_lineno", s.lineno) for s in parent_try.body)
                        try_lines = try_end - try_start + 1
                        has_critical_call = any(
                            isinstance(sub, ast.Call)
                            and _get_dotted_name(sub.func).split(".")[-1] in _CRITICAL_TRY_CALLS
                            for st in parent_try.body
                            for sub in ast.walk(st)
                        )
                        handler_str_txt = "".join(
                            c.value
                            for st in node.body
                            for c in ast.walk(st)
                            if isinstance(c, ast.Constant) and isinstance(c.value, str)
                        )
                        if not has_critical_call:
                            if try_lines <= 8 and any(kw in handler_str_txt for kw in _DEGRADE_LOG_KWS):
                                is_optional_cleanup = True
                            elif (
                                not strict_new_flow
                                and len(parent_try.body) <= 5
                                and any(kw in handler_str_txt for kw in _LEGACY_DIAG_LOG_KWS)
                            ):
                                is_optional_cleanup = True
                    if not is_optional_cleanup and (role == "flow" or (role == "utility" and strict_new_flow)):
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
        elif (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and node.value.func.attr == "replace"
            and _get_dotted_name(node.value.func) != "os.replace"
            and not any(kw.arg == "inplace" for kw in node.value.keywords)
            and 2 <= len(node.value.args) <= 3
            and any(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in node.value.args[:2])
        ):
            diags.append(
                Diagnostic(
                    "ERROR" if strict_new_flow else "WARN",
                    "DQ005_DISCARDED_STR_REPLACE",
                    f_label,
                    node.lineno,
                    f"[客户端 DQ005] 字符串 `.replace(...)` 调用 `{_short_expr(node.value, 60)}` 返回新字符串且不会原地修改原变量，未接收返回值将导致转义/替换失效",
                )
            )

    # 收集 main guard 内部节点 ID（调试块内允许临时测试日期，不触发业务正文 SC002 日期告警）与简单字符串变量表达式（供 get_file_name 追踪）
    main_guard_node_ids: Set[int] = set()
    for top_s in tree.body:
        if isinstance(top_s, ast.If) and _is_main_guard(top_s):
            for sub_m in ast.walk(top_s):
                main_guard_node_ids.add(id(sub_m))
    file_name_values = {}
    file_name_aliases = {}
    for owner in [tree] + list(top_func_defs.values()):
        shops = set(_PARAM_ALIAS_GROUPS[3]) | {"safe_shop", "safe_shop_name"}
        flows = set(_PARAM_ALIAS_GROUPS[5]) | {"FLOW_NAME", "safe_flow", "safe_flow_name"}
        values = {}
        for step in _ordered(owner, (ast.Assign, ast.Call)):
            if isinstance(step, ast.Assign):
                for target in step.targets:
                    if not isinstance(target, ast.Name):
                        continue
                    values[target.id] = step.value
                    used = _collect_name_ids(step.value)
                    if used & shops and not used & flows:
                        shops.add(target.id)
                    if used & flows and not used & shops:
                        flows.add(target.id)
            elif _get_dotted_name(step.func).split(".")[-1] == "get_file_name":
                arg = _arg(step, "file_name", 2)
                if isinstance(arg, ast.Name):
                    file_name_values[step] = values.get(arg.id, arg)
                file_name_aliases[step] = (shops.copy(), flows.copy())

    # 5. 检查 `'RPA日期'`、SDK 必崩地雷（`page.download`/`add_excel_col`/`wait_element`）、`RP004` 联动、timeout、open/close、SC001/SC002/MT001
    open_lines: List[int] = []
    has_close_call = False
    workbook_names = {
        t.id for st in ast.walk(tree) if isinstance(st, ast.Assign) and isinstance(st.value, ast.Call)
        and _get_dotted_name(st.value.func).split(".")[-1] in ("Workbook", "load_workbook")
        for t in st.targets if isinstance(t, ast.Name)
    }
    container_assigned_vars: Set[str] = set()
    non_container_assigned_vars: Set[str] = set()
    for st in ast.walk(tree):
        if isinstance(st, (ast.Assign, ast.AnnAssign)):
            val = st.value
            if val is None:
                continue
            tgts = st.targets if isinstance(st, ast.Assign) else [st.target]
            is_nonempty_container = (
                (isinstance(val, ast.Dict) and bool(val.keys or val.values))
                or isinstance(val, (ast.List, ast.Tuple))
                or (
                    isinstance(val, ast.Call)
                    and _get_dotted_name(val.func) == "dict"
                    and bool(val.args or val.keywords)
                )
            )
            for t in tgts:
                if isinstance(t, ast.Name):
                    if is_nonempty_container:
                        container_assigned_vars.add(t.id)
                    else:
                        non_container_assigned_vars.add(t.id)
    nonempty_container_only_vars = container_assigned_vars - non_container_assigned_vars
    reported_sensitive_lines: Set[Tuple[int, str]] = set()
    rpa_date_level = "ERROR" if enforce_rpa_date_error else "WARN"
    check_rpa_date = strict_new_flow or enforce_rpa_date_error

    # RP004 联动追踪状态
    add_excel_col_calls: List[Tuple[int, bool]] = []  # (lineno, is_two_tuple_unpacked)
    data_storage_calls: List[Tuple[int, bool, bool]] = []  # (lineno, has_row_sum, has_head_data)
    exec_tag_order_candidates: List[Tuple[int, str]] = []  # (lineno, expr_txt)
    has_opt_diff_date = False
    has_opt_inc_date = False
    has_deter_exe_msg_call = False
    has_save_msg_call = False
    has_generate_dwm = False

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
                        if not _expr_starts_with_single_quote(dv, quoted_at.get(dv, set())) and not _expr_is_exempt_rpa_date(dv):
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
                            if not _expr_starts_with_single_quote(node.value, quoted_at.get(node.value, set())) and not _expr_is_exempt_rpa_date(node.value):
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
                    refs = _name_order(node.value)
                    if all(key in refs for key in ("account", "shop_name", "flow_name")) and not (
                        refs.index("account") < refs.index("shop_name") < refs.index("flow_name")
                    ):
                        exec_tag_order_candidates.append((node.lineno, _short_expr(node.value, 140)))

        # 5c) 函数调用检查：SDK 必崩雷、RP004、timeout、zweb .open/.close
        elif isinstance(node, ast.Call):
            fn_dotted = _get_dotted_name(node.func)
            fn_tail = node.func.attr if isinstance(node.func, ast.Attribute) else fn_dotted

            if fn_tail == "opt_difference_date":
                has_opt_diff_date = True
            elif fn_tail == "opt_increment_datetime":
                has_opt_inc_date = True
            elif fn_tail == "deter_exe_msg":
                has_deter_exe_msg_call = True
            elif fn_tail == "generate_date_data_dwm":
                has_generate_dwm = True
            elif fn_tail == "save_msg":
                if not _failure_alert(node):
                    has_save_msg_call = True
                if strict_new_flow and is_business_flow:
                    kw_sm = {kw.arg: kw.value for kw in node.keywords if kw.arg}
                    store_n = kw_sm.get("store") if "store" in kw_sm else (node.args[3] if len(node.args) >= 4 else None)
                    if not _failure_alert(node) and (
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
                has_rsum = "table_row_sum" in kw_set or len(node.args) >= 8
                has_hdata = "table_head_data" in kw_set or len(node.args) >= 9
                data_storage_calls.append((node.lineno, has_rsum, has_hdata))

            # RP004-I：get_file_name 含 flow_name 在前、shop_name 在后
            elif fn_tail == "get_file_name" and role == "flow":
                fname_node = _arg(node, "file_name", 2)
                if fname_node is not None:
                    if isinstance(fname_node, ast.Name):
                        fname_node = file_name_values.get(node, fname_node)
                    fexpr = _short_expr(fname_node, 160)
                    is_static_or_tpl_expr = isinstance(fname_node, (ast.Constant, ast.JoinedStr, ast.BinOp))
                    ordered_names = _name_order(fname_node)
                    shops, flows = file_name_aliases.get(node, (set(), set()))
                    p_shop = next((i for i, k in enumerate(ordered_names) if k in shops), -1)
                    p_flow = next((i for i, k in enumerate(ordered_names) if k in flows), -1)
                    has_shop, has_flow = p_shop >= 0, p_flow >= 0
                    if has_shop and has_flow:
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
                    elif strict_new_flow and is_static_or_tpl_expr and not (has_shop and has_flow):
                        diags.append(
                            Diagnostic(
                                "ERROR",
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
                                f"调用 `{_short_expr(node.func)}(...)` 方法名拼写错误：信鸽 `zweb` 原生下载接口必须写为 `page.downlaod(url=..., path=..., file_name=...)`（注意原生方法名中 `laod` 的字母顺序）",
                            )
                        )
                elif node.func.attr in ("httpsend", "downlaod"):
                    recv_name = _get_dotted_name(node.func.value)
                    kw_arg_names = {kw.arg for kw in node.keywords if kw.arg}
                    is_zweb_receiver = (
                        recv_name in zweb_page_vars
                        or recv_name.endswith("_page")
                        or "func" in kw_arg_names
                        or "header" in kw_arg_names
                        or "file_name" in kw_arg_names
                    )
                    if is_zweb_receiver and recv_name not in session_vars:
                        allowed_kws = (
                            {"method", "func", "url", "header", "body", "filename", "timeout", "wait"}
                            if node.func.attr == "httpsend"
                            else {"path", "file_name", "method", "func", "url", "header", "body", "wait"}
                        )
                        bad_kws = sorted(k for k in kw_arg_names if k not in allowed_kws)
                        if bad_kws:
                            diags.append(
                                Diagnostic(
                                    "ERROR",
                                    "HTTPSEND_INVALID_CALL_CONTRACT",
                                    f_label,
                                    node.lineno,
                                    f"`{_short_expr(node.func)}(...)` 传入了不支持的关键字参数 `{bad_kws}`（运行时必抛 `TypeError`；信鸽 `zweb` 请求头形参为单数 `header=`，请求体形参为 `body=`，且 `downlaod` 不接受 `timeout=`）",
                                )
                            )
                        body_arg = _arg(node, "body", 4 if node.func.attr == "httpsend" else 6)
                        is_bad_body_container = False
                        if isinstance(body_arg, ast.Dict) and (body_arg.keys or body_arg.values):
                            is_bad_body_container = True
                        elif isinstance(body_arg, (ast.List, ast.Tuple)):
                            is_bad_body_container = True
                        elif isinstance(body_arg, ast.Call) and _get_dotted_name(body_arg.func) == "dict" and (
                            body_arg.args or body_arg.keywords
                        ):
                            is_bad_body_container = True
                        elif isinstance(body_arg, ast.Name) and body_arg.id in nonempty_container_only_vars:
                            is_bad_body_container = True
                        if is_bad_body_container:
                            diags.append(
                                Diagnostic(
                                    "ERROR",
                                    "HTTPSEND_INVALID_CALL_CONTRACT",
                                    f_label,
                                    node.lineno,
                                    f"`{_short_expr(node.func)}(..., body=...)` 不可直接传入未序列化的 `dict`/`list`（信鸽浏览器扩展用 `dt.body.length > 0` 判定，传 `dict` 会因 `.length` 为 `undefined` 被静默丢弃请求体；请传入 `json.dumps(payload, ensure_ascii=False)` 或表单字符串）",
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
                elif node.func.attr == "close" and _get_dotted_name(node.func.value) not in workbook_names:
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
    if strict_new_flow and role in ("flow", "utility"):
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

    def _is_suspicious_static_secret(raw_val: str) -> bool:
        val = raw_val.strip()
        if len(val) < 8 or " " in val and not val.lower().startswith(("bearer ", "basic ")):
            return False
        low = val.lower()
        if any(mk in low for mk in _CRED_PLACEHOLDER_MARKERS):
            return False
        if low.startswith(("http://", "https://", "//", "/", "./", "../", "#")):
            return False
        if re.fullmatch(r"(?:input|textarea|button|div|form)?\[[\w-]+[~|^$*]?=[^\]]+\]", val, re.I):
            return False
        # 排除含中文的自然语言提示词或字段说明
        if any("\u4e00" <= ch <= "\u9fff" for ch in val):
            return False
        return True

    for node in ast.walk(tree):
        # 5e-0) 键值/变量硬编码明文凭据（SC001）与 __VIEWSTATE（SC002）检查
        if role in ("flow", "utility") and id(node) not in main_guard_node_ids:
            cred_pairs: List[Tuple[int, str, str]] = []
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        cred_pairs.append((node.lineno, tgt.id, node.value.value))
                    elif isinstance(tgt, ast.Subscript):
                        slc = _unwrap_slice(tgt.slice)
                        if isinstance(slc, ast.Constant) and isinstance(slc.value, str):
                            cred_pairs.append((node.lineno, slc.value, node.value.value))
            elif isinstance(node, ast.Dict):
                for dk, dv in zip(node.keys, node.values):
                    if (
                        isinstance(dk, ast.Constant)
                        and isinstance(dk.value, str)
                        and isinstance(dv, ast.Constant)
                        and isinstance(dv.value, str)
                    ):
                        cred_pairs.append((getattr(dv, "lineno", getattr(node, "lineno", 1)), dk.value, dv.value))

            for c_ln, c_key, c_val in cred_pairs:
                norm_k = c_key.strip().lower().replace("-", "_")
                is_auth_header = norm_k == "authorization" and c_val.strip().lower().startswith(("bearer ", "basic "))
                if (norm_k in _SENSITIVE_CRED_KEYS or is_auth_header) and _is_suspicious_static_secret(c_val):
                    key = (c_ln, "SC001_CRED")
                    if key not in reported_sensitive_lines:
                        reported_sensitive_lines.add(key)
                        diags.append(
                            Diagnostic(
                                "ERROR" if strict_new_flow else "WARN",
                                "SC001_HARDCODED_CREDENTIAL",
                                f_label,
                                c_ln,
                                f"[客户端 SC001 critical] 检测到疑似硬编码明文凭据 `{c_key}`（请改由运行时 `GLV_Z` 配置、浏览器会话或前置鉴权接口动态获取，严禁在源码写死密码/Token/Secret）",
                            )
                        )
                elif (
                    strict_new_flow
                    and is_business_flow
                    and c_key.strip().upper() in ("__VIEWSTATE", "__VIEWSTATEGENERATOR")
                    and len(c_val.strip()) >= 16
                ):
                    key = (c_ln, "SC002_VOLATILE")
                    if key not in reported_sensitive_lines:
                        reported_sensitive_lines.add(key)
                        diags.append(
                            Diagnostic(
                                "WARN",
                                "SC002_HARDCODED_VOLATILE_CONST",
                                f_label,
                                c_ln,
                                f"[客户端 SC002 major] 检测到硬编码 `{c_key}` 会话状态常量，站点会话变更即失效，请在运行时从页面动态提取",
                            )
                        )

        # 5e) 字符串常量敏感词（SC001）、硬编码 Chrome UA / 业务日期（SC002）与抓包硬编码检查
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            sval = node.value
            lineno = getattr(node, "lineno", 1)
            if "PRIVATE KEY" in sval:
                key = (lineno, "PRIVATE_KEY")
                if key not in reported_sensitive_lines:
                    reported_sensitive_lines.add(key)
                    diags.append(
                        Diagnostic(
                            "ERROR" if strict_new_flow else "WARN",
                            "HARDCODED_PRIVATE_KEY",
                            f_label,
                            lineno,
                            "[客户端 SC001 critical] 检测到疑似硬编码私钥（`PRIVATE KEY`），请改用公共指令集 `rsa_util` 或外部安全配置",
                        )
                    )
            if id(node) not in doc_const_ids and role in ("flow", "utility") and (
                _RE_HARDCODED_JWT.search(sval) or _RE_HARDCODED_CLOUD_AK.search(sval)
            ):
                key = (lineno, "SC001_CRED")
                if key not in reported_sensitive_lines:
                    reported_sensitive_lines.add(key)
                    diags.append(
                        Diagnostic(
                            "ERROR" if strict_new_flow else "WARN",
                            "SC001_HARDCODED_CREDENTIAL",
                            f_label,
                            lineno,
                            "[客户端 SC001 critical] 检测到源码中硬编码 JWT / Bearer Token 或云 AccessKey，请改为运行时从浏览器 Cookie/Storage 或 `GLV_Z` 动态读取",
                        )
                    )
            if (
                strict_new_flow
                and is_business_flow
                and id(node) not in doc_const_ids
                and id(node) not in main_guard_node_ids
                and _RE_HARDCODED_BIZ_DATE.match(sval.strip())
            ):
                key = (lineno, "SC002_BIZ_DATE")
                if key not in reported_sensitive_lines:
                    reported_sensitive_lines.add(key)
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "SC002_HARDCODED_VOLATILE_CONST",
                            f_label,
                            lineno,
                            f"[客户端 SC002 major] 业务代码中存在硬编码具体日期 `{sval.strip()}`，请绑定入口参数 `start_date`/`end_date`、`tem_date` 或动态昨日快照日期",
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
                if m_ua and (role == "flow" or (role == "utility" and strict_new_flow)):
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
                if strict_new_flow and role in ("flow", "utility") and _RE_HARDCODED_SEC_CH_UA.search(sval):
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
                m_mime = _RE_INVALID_MIME_PARAM.search(sval)
                if m_mime and role in ("flow", "utility"):
                    key = (lineno, "INVALID_MIME")
                    if key not in reported_sensitive_lines:
                        reported_sensitive_lines.add(key)
                        diags.append(
                            Diagnostic(
                                "ERROR" if strict_new_flow else "WARN",
                                "INVALID_MIME_HEADER_SYNTAX",
                                f_label,
                                lineno,
                                f"请求头 MIME 语法错误：检测到 `{m_mime.group(0)}` 用逗号 `,` 连接参数（Spring/Tomcat 等服务端会因非法媒体类型返回 HTTP 406/415，导致信鸽 `httpsend` 报 `HTTP出现异常，请检查参数后再试`；请改用分号 `;` 如 `'application/json;charset=UTF-8'` 或标准列表 `'application/json, text/plain, */*'`）",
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

    # 5f) 仅新代码严格档：拦截 GLV_Z['_glv_日期对象'] 遍历缺陷（业务流）与 page.httpsend 未配对 web_data.pop('data', None)（业务流与工具模块）
    if strict_new_flow and (is_business_flow or role == "utility"):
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
        browser_calls = []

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
                        if sub.func.attr in ("httpsend", "downlaod"):
                            browser_calls.append(sub)
                elif isinstance(sub, ast.Try) and sub.finalbody:
                    cleaned = set()
                    for f_stmt in sub.finalbody:
                        for op in ast.walk(f_stmt):
                            if _is_webdata_pop_data_call(op):
                                recv = op.func.value
                                page = recv.args[0] if isinstance(recv, ast.Call) else getattr(recv, "value", None)
                                cleaned.add(_get_dotted_name(page))
                    for b_stmt in sub.body:
                        for bn in ast.walk(b_stmt):
                            if (isinstance(bn, ast.Call) and isinstance(bn.func, ast.Attribute)
                                    and bn.func.attr in ("httpsend", "downlaod")
                                    and _get_dotted_name(bn.func.value) in cleaned):
                                covered_httpsend_ids.add(id(bn))

        if is_business_flow:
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
        uncovered = [c for c in browser_calls if c.func.attr in tracked_attrs and id(c) not in covered_httpsend_ids]
        if uncovered:
            report_ln = min(c.lineno for c in uncovered)
            webdata_pops = required_pops - len(uncovered)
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

    column_calls = _extract_add_col_calls_keys(tree) if strict_new_flow and role == "flow" else []
    # 5g) 仅新业务子流程严格档：右边界 00:00:00 截断丢数、分天循环 execute_tag 漏拼日期、add_col 异常自创列
    if strict_new_flow and role == "flow":
        midnight_bad_lines: Set[int] = set()
        daily_tag_bad_lines: Dict[int, str] = {}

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

            # (2) DAILY_EXEC_TAG_MISSING_DATE & DWM_KEY_INCLUDES_ANCHOR_DAY
            fn_daily_errs, fn_dwm_anchors = _analyze_daily_and_dwm_tags(top_fn)
            for err_ln, err_msg in fn_daily_errs.items():
                daily_tag_bad_lines[err_ln] = err_msg
            for bad_ln in sorted(fn_dwm_anchors):
                diags.append(Diagnostic(
                    "WARN", "DWM_KEY_INCLUDES_ANCHOR_DAY", f_label, bad_ln,
                    "周期幂等键同时引用了计算后的区间和遍历日，同一周或月可能重复处理。请使用周期类型和实际起止日。",
                ))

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
                    daily_tag_bad_lines[bad_ln],
                )
            )

        # (3) ADD_COL_SCHEMA_DRIFT（单文件严格档）
        for ac_ln, ac_keys in column_calls:
            bad_suffix_keys = [k for k in ac_keys if k.endswith(_ADD_COL_FILTER_SUFFIXES)]
            period_keys = [k for k in ac_keys if k in ("日期类型", "日期粒度")]
            if period_keys or bad_suffix_keys or len(ac_keys) >= 5:
                detail = (
                    f"命中页面筛选维度自创列 {bad_suffix_keys}"
                    if bad_suffix_keys
                    else f"静态键数量达 {len(ac_keys)} 个（{ac_keys}）"
                )
                if period_keys:
                    detail = f"{period_keys} 应写在表体业务列，不能放在 add_col"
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
                    "检测到使用 `openpyxl.Workbook()` 自建 Excel，但未设置单元格文本格式 `cell.number_format = '@'`（建议数据单元格统一转定点文本并设 `cell.number_format = '@'`，防止长数字/金额转为科学计数法污染 `varchar` 入库）",
                )
            )

        # (5b) UI_API_RAW_RATIO_UNFORMATTED：请求 UI JSON 接口用 openpyxl 自建表且含占比/比率列，却未做 '%' 展示态还原预警
        _RATIO_COL_SUFFIXES = (
            "占比",
            "转化率",
            "点击率",
            "支付率",
            "会销比",
            "会员比",
            "完成率",
            "达成率",
            "退货率",
            "退款率",
            "好评率",
            "复购率",
            "留存率",
            "渗透率",
            "毛利率",
            "净利率",
            "跳失率",
            "签收率",
            "动销率",
            "核销率",
            "使用率",
            "覆盖率",
            "增长率",
            "扣点率",
            "费率",
        )
        _RATIO_EXEMPT_COMMENTS = ("接口已返回%", "已带%", "已含%", "原样百分比", "无需乘100")
        if openpyxl_wb_line is not None and not any(ek in source for ek in _RATIO_EXEMPT_COMMENTS):
            ratio_headers: List[str] = []
            has_pct_fmt = False
            for top_fn in tree.body:
                if not isinstance(top_fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for sub in ast.walk(top_fn):
                    if (
                        isinstance(sub, ast.Constant)
                        and isinstance(sub.value, str)
                        and id(sub) not in doc_const_ids
                    ):
                        sv = sub.value.strip()
                        if (
                            2 <= len(sv) <= 18
                            and not any(ch in sv for ch in (" ", "\n", "：", ":", "，", "。", "/", "{", "}"))
                            and sv.endswith(_RATIO_COL_SUFFIXES)
                            and sv not in ratio_headers
                        ):
                            ratio_headers.append(sv)
                        if "%%" in sv or "%}" in sv or "}%" in sv:
                            has_pct_fmt = True
                    elif isinstance(sub, ast.JoinedStr):
                        vals = sub.values
                        for idx_v, v_node in enumerate(vals):
                            if isinstance(v_node, ast.FormattedValue):
                                if v_node.format_spec is not None and "%" in _short_expr(v_node.format_spec, 40):
                                    has_pct_fmt = True
                                if (
                                    idx_v + 1 < len(vals)
                                    and isinstance(vals[idx_v + 1], ast.Constant)
                                    and isinstance(vals[idx_v + 1].value, str)
                                    and vals[idx_v + 1].value.startswith("%")
                                ):
                                    has_pct_fmt = True
                    elif isinstance(sub, ast.BinOp):
                        if isinstance(sub.op, ast.Add) and (
                            (isinstance(sub.right, ast.Constant) and sub.right.value == "%")
                            or (isinstance(sub.left, ast.Constant) and sub.left.value == "%")
                        ):
                            has_pct_fmt = True
                    elif isinstance(sub, ast.Call) and _get_dotted_name(sub.func) == "format":
                        if len(sub.args) > 1 and isinstance(sub.args[1], ast.Constant) and str(sub.args[1].value).endswith("%"):
                            has_pct_fmt = True
            if ratio_headers and not has_pct_fmt:
                diags.append(
                    Diagnostic(
                        "WARN",
                        "UI_API_RAW_RATIO_UNFORMATTED",
                        f_label,
                        openpyxl_wb_line,
                        f"检测到 `openpyxl` 自建表含比率/占比列 `{ratio_headers[:5]}`，但代码未做 `%` 展示态还原（UI 数据接口通常返回 `0~1` 原始小数且 `<1e-4` 裸 `str(float)` 会变成 `'4.47e-05'`！请对照页面展示将比率转如 `f'{{float(v)*100:.2f}}%'`、金额补齐固定小数位 `.00` 且不加千分位 `,`；若接口本身已返回带 `%` 字符串，可在注释注明 `# 接口已返回%`）",
                    )
                )

        # (5c) MULTI_SHEET_SILENT_DROP：openpyxl 自建多 Sheet 却直接单次 data_storage 导致副页签漏补列与静默丢数预警
        if openpyxl_wb_line is not None:
            for top_fn in tree.body:
                if not isinstance(top_fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                diags.extend(_workbook_diagnostics(top_fn, f_label, dict(column_calls)))

        # (6) RP001（无退出上限/超大次数轮询）& DQ002（异步导出轮询盲取首项 datas[0]）
        _POLL_LIST_KEYS = {"datas", "data", "list", "records", "rows", "items", "tasks", "task_list", "result"}
        _BOUND_COUNTER_HINTS = (
            "page",
            "offset",
            "cursor",
            "idx",
            "index",
            "num",
            "round",
            "retry",
            "attempt",
            "count",
            "cnt",
            "step",
            "try",
        )
        _EXPORT_CTX_HINTS = ("export", "download", "task", "down_url", "file_url", "导出任务", "下载任务")
        _TASK_MATCH_HINTS = ("task_id", "export_id", "job_id", "record_id", "batch_id", "file_name", "filename", "report_name")

        for top_fn in tree.body:
            if not isinstance(top_fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            session_names = {
                a.targets[0].id for a in _scope_nodes(top_fn)
                if isinstance(a, ast.Assign) and len(a.targets) == 1 and isinstance(a.targets[0], ast.Name)
                and isinstance(a.value, ast.Call) and _get_dotted_name(a.value.func) in ("requests.Session", "Session", "requests.session")
            }
            for ctx in _scope_nodes(top_fn):
                if isinstance(ctx, ast.withitem) and isinstance(ctx.optional_vars, ast.Name) and isinstance(ctx.context_expr, ast.Call):
                    if _get_dotted_name(ctx.context_expr.func) in ("Session", "requests.Session", "requests.session"):
                        session_names.add(ctx.optional_vars.id)

            for lp in ast.walk(top_fn):
                if not isinstance(lp, (ast.For, ast.While)):
                    continue
                has_sleep = False
                has_net_poll = False
                has_bound_progress = False
                has_task_match_cmp = False
                blind_zero_lines: List[int] = []

                has_export_ctx = False
                filtered_list_vars: Set[str] = set()
                # 预扫循环体内经由过滤推导式 / filter() / 条件 append 产出的已过滤列表变量
                for inner_n in ast.walk(lp):
                    if isinstance(inner_n, ast.Assign) and len(inner_n.targets) == 1 and isinstance(inner_n.targets[0], ast.Name):
                        rhs_f = inner_n.value
                        if isinstance(rhs_f, ast.ListComp) and any(g.ifs for g in rhs_f.generators):
                            filtered_list_vars.add(inner_n.targets[0].id)
                        elif isinstance(rhs_f, ast.Call):
                            f_dn = _get_dotted_name(rhs_f.func)
                            if f_dn == "filter":
                                filtered_list_vars.add(inner_n.targets[0].id)
                            elif f_dn in ("list", "tuple") and rhs_f.args and isinstance(rhs_f.args[0], ast.Call) and _get_dotted_name(rhs_f.args[0].func) == "filter":
                                filtered_list_vars.add(inner_n.targets[0].id)
                    elif isinstance(inner_n, ast.If):
                        for app_c in ast.walk(inner_n):
                            if (
                                isinstance(app_c, ast.Call)
                                and isinstance(app_c.func, ast.Attribute)
                                and app_c.func.attr == "append"
                                and isinstance(app_c.func.value, ast.Name)
                            ):
                                filtered_list_vars.add(app_c.func.value.id)

                for sub in _direct_loop_nodes(lp):
                    if isinstance(sub, ast.Call):
                        dn_s = _get_dotted_name(sub.func)
                        tail_s = dn_s.split(".")[-1] if dn_s else ""
                        if dn_s == "time.sleep" or tail_s == "sleep":
                            has_sleep = True
                        if (
                            dn_s.startswith("requests.")
                            or (dn_s.split(".")[0] in session_names and tail_s in ("get", "post", "request", "put"))
                            or tail_s in ("httpsend", "executescriptV3", "executescript")
                        ):
                            has_net_poll = True
                            if any(h in _short_expr(sub, 500).lower() for h in _EXPORT_CTX_HINTS):
                                has_export_ctx = True
                        if isinstance(sub.func, ast.Attribute) and sub.func.attr == "startswith":
                            recv_txt = _short_expr(sub.func.value, 160).lower()
                            arg0_txt = _short_expr(sub.args[0], 80).lower() if sub.args else ""
                            is_url_scheme_chk = arg0_txt.strip("'\"") in ("http", "https", "http://", "https://", "/")
                            if not is_url_scheme_chk and any(
                                kh in recv_txt for kh in _TASK_MATCH_HINTS + ("name", "title", "file", "task", "report")
                            ):
                                has_task_match_cmp = True
                    elif isinstance(sub, ast.AugAssign) and isinstance(sub.target, ast.Name):
                        if any(k in sub.target.id.lower() for k in ("page", "cursor", "offset")):
                            has_bound_progress = True
                    elif isinstance(sub, ast.Assign):
                        for t_n in sub.targets:
                            if isinstance(t_n, ast.Name) and any(k in t_n.id.lower() for k in ("page", "cursor", "offset")):
                                if t_n.id in _collect_name_ids(sub.value):
                                    has_bound_progress = True
                    elif isinstance(sub, ast.If) and any(
                        isinstance(c, (ast.Break, ast.Return, ast.Raise)) for c in (sub.body + sub.orelse)
                    ):
                        for condition in ast.walk(sub.test):
                            if isinstance(condition, ast.Compare) and any(
                                isinstance(op, (ast.Gt, ast.GtE, ast.Lt, ast.LtE)) for op in condition.ops
                            ):
                                names = {name.lower() for name in _collect_name_ids(condition)}
                                if any(k in name for name in names for k in _BOUND_COUNTER_HINTS + ("deadline", "timeout")):
                                    has_bound_progress = True
                                if any(isinstance(c, ast.Call) and _get_dotted_name(c.func) in
                                       ("time.time", "time.monotonic", "monotonic", "time") for c in ast.walk(condition)):
                                    has_bound_progress = True
                    elif isinstance(sub, ast.Compare):
                        cmp_ids = {cid.lower() for cid in _collect_name_ids(sub)}
                        if any(any(th in cid for th in _TASK_MATCH_HINTS) for cid in cmp_ids):
                            has_task_match_cmp = True
                        for c_const in ast.walk(sub):
                            if isinstance(c_const, ast.Constant) and isinstance(c_const.value, str):
                                if c_const.value.lower() in ("id", "task_id", "taskid", "job_id", "file_name", "filename"):
                                    has_task_match_cmp = True
                    elif isinstance(sub, ast.Subscript):
                        slc_z = _unwrap_slice(sub.slice)
                        if isinstance(slc_z, ast.Constant) and slc_z.value == 0 and type(slc_z.value) is int:
                            recv_z = sub.value
                            if isinstance(recv_z, ast.Name) and recv_z.id in filtered_list_vars:
                                continue
                            hit_list_zero = False
                            if isinstance(recv_z, ast.Name) and any(
                                k in recv_z.id.lower() for k in ("data", "list", "record", "task", "row", "item")
                            ):
                                hit_list_zero = True
                            elif isinstance(recv_z, ast.Subscript):
                                inner_s = _unwrap_slice(recv_z.slice)
                                if isinstance(inner_s, ast.Constant) and isinstance(inner_s.value, str):
                                    if inner_s.value.lower() in _POLL_LIST_KEYS:
                                        hit_list_zero = True
                            elif (
                                isinstance(recv_z, ast.Call)
                                and isinstance(recv_z.func, ast.Attribute)
                                and recv_z.func.attr == "get"
                                and recv_z.args
                                and isinstance(recv_z.args[0], ast.Constant)
                                and isinstance(recv_z.args[0].value, str)
                                and recv_z.args[0].value.lower() in _POLL_LIST_KEYS
                            ):
                                hit_list_zero = True
                            if hit_list_zero:
                                if any(h in _short_expr(recv_z, 150).lower() for h in _EXPORT_CTX_HINTS):
                                    has_export_ctx = True
                                blind_zero_lines.append(getattr(sub, "lineno", lp.lineno))

                if not (has_sleep and has_net_poll):
                    continue

                # RP001: while True 无计数器/超时退出，或 range(>100) 超大盲轮询
                if isinstance(lp, ast.While) and isinstance(lp.test, ast.Constant) and lp.test.value is True:
                    if not has_bound_progress:
                        diags.append(
                            Diagnostic(
                                "WARN",
                                "RP001_UNBOUNDED_POLL_LOOP",
                                f_label,
                                lp.lineno,
                                "[客户端 RP001 major] 检测到 `while True:` 网络轮询循环缺少明确的最大轮次计数器或超时上限（建议改用有界 `for round_idx in range(1, 31):` 并在超时后显式 `raise TimeoutError`）",
                            )
                        )
                elif (
                    isinstance(lp, ast.For)
                    and isinstance(lp.iter, ast.Call)
                    and _get_dotted_name(lp.iter.func) == "range"
                    and lp.iter.args
                ):
                    try:
                        args = [ast.literal_eval(a) for a in lp.iter.args]
                        iters_cnt = len(range(*args)) if all(type(v) is int for v in args) else None
                    except (ValueError, TypeError, OverflowError):
                        iters_cnt = None
                    if iters_cnt is not None and iters_cnt > 100:
                        diags.append(
                            Diagnostic(
                                "WARN",
                                "RP001_UNBOUNDED_POLL_LOOP",
                                f_label,
                                lp.lineno,
                                f"[客户端 RP001 major] 轮询上限设置为 {iters_cnt} 次（>100 次）过大，建议设置合理轮询上限（如 30~60 次）与超时退出条件",
                            )
                        )

                # DQ002: 导出轮询直接盲取列表首项 [0] 且未校验 task_id / 文件名归属
                if has_export_ctx and blind_zero_lines and not has_task_match_cmp:
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "DQ002_BLIND_FIRST_TASK_MATCH",
                            f_label,
                            blind_zero_lines[0],
                            "[客户端 DQ002 major] 异步导出轮询疑似直接取列表首项 `[0]` 而未校验 `task_id` 或文件名归属，并发导出时可能误下载其他任务文件",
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
            for ac_ln, ac_keys in column_calls:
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

    # DWM 的日期构造与键序可不同，分日幂等判定和成功落库仍须检查。
    if role == "flow" and is_business_flow and has_opt_diff_date:
        for et_ln, et_txt in (exec_tag_order_candidates if not has_generate_dwm else []):
            diags.append(
                Diagnostic(
                    "ERROR" if strict_new_flow else "WARN",
                    "RP004_EXEC_TAG_ORDER",
                    f_label,
                    et_ln,
                    f"[客户端 RP004-F critical] 分日执行时 `execute_tag` 拼接顺序应严格为 `账号 -> 店铺 -> 流程KEY`（如 `f'{{account}}-{{shop_name}}-{{flow_name}}-{{tem_date}}'`），当前为 `{et_txt}`",
                )
            )
        if not (has_opt_inc_date or has_generate_dwm or any(
            isinstance(c, ast.Call) and _get_dotted_name(c.func).split(".")[-1] == "timedelta"
            for c in ast.walk(tree)
        )):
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

    # DQ004（仅新业务子流程严格档）：入口声明了 start_date/end_date 却完全未使用（或仅用 end_date 硬编码近N天/周/月滑窗而忽略 start_date）且无口径注释说明时提醒
    if strict_new_flow and is_business_flow and active_entry_fns:
        raw_hash_comments = "\n".join(ln.partition("#")[2] for ln in source_lines)
        mod_docstring = ast.get_docstring(tree) or ""
        _DQ004_EXPLAIN_KWS = ("累计", "快照", "无时间", "无周期", "无日期", "实时", "忽略", "全量", "当前库存")
        _DQ004_SLIDING_EXPLAIN_KWS = ("固定滑窗", "忽略start_date", "忽略 start_date", "仅支持按结束日期")
        for ef_node in active_entry_fns.values():
            fn_docstring = ast.get_docstring(ef_node) or ""
            date_comments = f"{raw_hash_comments}\n{mod_docstring}\n{fn_docstring}".replace("`", "")
            ep_names = {
                a.arg
                for a in (
                    list(getattr(ef_node.args, "posonlyargs", []))
                    + list(ef_node.args.args)
                    + list(ef_node.args.kwonlyargs)
                )
            }
            start_params = ep_names & {"start_date", "date_start"}
            end_params = ep_names & {"end_date", "date_end"}
            date_pair = start_params | end_params
            if len(date_pair) >= 2:
                loaded_in_fn = {
                    n.id for n in ast.walk(ef_node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
                }
                if not (date_pair & loaded_in_fn) and not any(kw in date_comments for kw in _DQ004_EXPLAIN_KWS):
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "DQ004_IGNORED_DATE_PARAMS",
                            f_label,
                            ef_node.lineno,
                            "[客户端 DQ004 major] 入口声明了起止日期参数但函数体内完全未使用，且未在注释中说明无周期/累计快照口径（请在注释写明如“页面无时间筛选，忽略 start_date/end_date 固定取昨日累计快照”防扣分）",
                        )
                    )
                elif (
                    start_params
                    and end_params
                    and (end_params & loaded_in_fn)
                    and not (start_params & loaded_in_fn)
                    and not any(kw in date_comments for kw in _DQ004_SLIDING_EXPLAIN_KWS)
                ):
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "DQ004_IGNORED_START_DATE",
                            f_label,
                            ef_node.lineno,
                            "[客户端 DQ004 major] 入口声明了起止日期参数但仅使用了 `end_date` 而完全忽略了 `start_date`（严禁照搬网页默认“近7天/近4周/近3个月”滑窗导致无日期列汇总 KPI 串数与历史补数失效；请用 `opt_difference_date(start_date, end_date)` 遍历统计日，多周期日/周/月请配合 `a8509353705923231744.tools_module.generate_date_data_dwm` 按单日/单周/单月各自独立落盘）",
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


def _tested_call_results(tree: ast.AST) -> Set[ast.Call]:
    """只给明确以 True 作为成功条件的旧调度提示零返回值。"""
    tested: Set[ast.Call] = set()
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        assigned = {}
        for node in _ordered(fn, (ast.Assign, ast.Compare)):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        assigned[t.id] = node.value
            elif len(node.ops) == 1 and isinstance(node.ops[0], (ast.Is, ast.Eq)):
                for lhs, rhs in ((node.left, node.comparators[0]), (node.comparators[0], node.left)):
                    if isinstance(rhs, ast.Constant) and rhs.value is True:
                        call = assigned.get(lhs.id) if isinstance(lhs, ast.Name) else lhs
                        if isinstance(call, ast.Call):
                            tested.add(call)
    return tested


def _audit_start_execute(
    start_exec_path: Path, app_dir: Path, read_module=_read_module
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
        source, tree = read_module(start_exec_path)
    except (OSError, UnicodeError) as exc:
        diags.append(Diagnostic("ERROR", "READ_ERROR", f_label, 1, f"调度文件读取失败：{exc}"))
        return diags, dispatched_calls_by_mod, imported_local_roots, has_tristate_none
    except (SyntaxError, ValueError) as exc:
        diags.append(
            Diagnostic(
                "ERROR",
                "SYNTAX_ERROR",
                f_label,
                getattr(exc, "lineno", None) or 1,
                f"`start_execute.py` 语法错误：{getattr(exc, 'msg', str(exc))}",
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
    module_confirmed_utility: Set[str] = set()
    _HELPER_EXACT_NAMES = {
        "utils", "util", "helper", "helpers", "common", "tools", "tool",
        "http_client", "sign", "signer", "client", "api",
    }
    _FLOW_SDK_CALL_TAILS = {
        "add_excel_col", "data_storage", "folder_create", "get_file_name",
        "deter_exe_msg", "dete_exec_msg_sub",
    }

    for dmod in referenced_dotted_mods:
        mod_py = _resolve_local_module_file(app_dir, dmod)
        if mod_py is None:
            continue
        try:
            _, mtree = read_module(mod_py)
            # 分日业务流里的 deter_exe_msg 不能替代调度层的整流幂等。
            if any(isinstance(n, ast.Call) and _get_dotted_name(n.func).split(".")[-1] == "dete_exec_msg_sub"
                   for n in ast.walk(mtree)):
                module_has_internal_idem.add(dmod.split(".")[0])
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
            root_m = dmod.split(".")[0]
            leaf_m = dmod.split(".")[-1]
            has_std_entry = any(_is_standard_flow_entry_def(f, min_params=4) for f in fmap.values())
            has_flow_sdk = any(
                isinstance(n, ast.Call) and _get_dotted_name(n.func).split(".")[-1] in _FLOW_SDK_CALL_TAILS
                for n in ast.walk(mtree)
            )
            matches_helper_name = (
                root_m.endswith(_HELPER_MOD_SUFFIXES)
                or leaf_m.endswith(_HELPER_MOD_SUFFIXES)
                or root_m.lower() in _HELPER_EXACT_NAMES
                or leaf_m.lower() in _HELPER_EXACT_NAMES
            )
            if not has_std_entry and not has_flow_sdk and (
                matches_helper_name or (bool(fmap) and all(_fn_param_count(f) < 4 for f in fmap.values()))
            ):
                module_confirmed_utility.add(dmod)
        except (OSError, UnicodeError, SyntaxError, ValueError):
            # 目标文件自己的读盘/语法诊断更准确，避免追加 MISSING_TARGET_FUNC。
            continue

    def _identify_local_call(call: ast.Call) -> Optional[Tuple[str, str]]:
        if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
            recv = call.func.value.id
            if recv in mod_aliases:
                return mod_aliases[recv], call.func.attr
        elif isinstance(call.func, ast.Name) and call.func.id in direct_func_aliases:
            return direct_func_aliases[call.func.id]
        return None

    # 精确关联解包位置，区分 (key, 模块) 与 (key, 模块.函数)，也支持内联列表。
    tables = {
        n.targets[0].id: n.value for n in ast.walk(tree)
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
        and isinstance(n.value, (ast.List, ast.Tuple))
    }
    loop_targets = {}
    for loop in ast.walk(tree):
        if not isinstance(loop, ast.For) or not isinstance(loop.target, (ast.Tuple, ast.List)):
            continue
        table = tables.get(loop.iter.id) if isinstance(loop.iter, ast.Name) else loop.iter
        if not isinstance(table, (ast.List, ast.Tuple)):
            continue
        bindings = collections.defaultdict(list)
        for row in table.elts:
            if not isinstance(row, (ast.List, ast.Tuple)):
                continue
            for target, ref in zip(loop.target.elts, row.elts):
                if not isinstance(target, ast.Name):
                    continue
                if isinstance(ref, ast.Name) and ref.id in mod_aliases:
                    bindings[target.id].append((mod_aliases[ref.id], None))
                elif isinstance(ref, ast.Name) and ref.id in direct_func_aliases:
                    bindings[target.id].append(direct_func_aliases[ref.id])
                elif isinstance(ref, ast.Attribute) and _get_dotted_name(ref.value) in mod_aliases:
                    bindings[target.id].append((mod_aliases[_get_dotted_name(ref.value)], ref.attr))
        if bindings:
            for call in ast.walk(loop):
                if isinstance(call, ast.Call):
                    if isinstance(call.func, ast.Name) and call.func.id in bindings:
                        loop_targets[call] = [(m, f) for m, f in bindings[call.func.id] if f]
                    elif isinstance(call.func, ast.Attribute):
                        receiver = _get_dotted_name(call.func.value)
                        if receiver in bindings:
                            loop_targets[call] = [(m, call.func.attr) for m, f in bindings[receiver] if f is None]

    def _identify_all_local_targets(call: ast.Call) -> List[Tuple[str, str]]:
        direct = _identify_local_call(call)
        if direct is not None:
            return [direct]
        return loop_targets.get(call, [])

    def _is_dete_sub_call(call: ast.Call) -> bool:
        fn = _get_dotted_name(call.func)
        return fn == "dete_exec_msg_sub" or fn.endswith(".dete_exec_msg_sub")

    def _is_deter_exe_call(call: ast.Call) -> bool:
        fn = _get_dotted_name(call.func)
        return fn == "deter_exe_msg" or fn.endswith(".deter_exe_msg")

    def _is_save_msg_call(call: ast.Call, local_save_wrappers: Optional[Set[str]] = None) -> bool:
        fn = _get_dotted_name(call.func)
        if fn == "save_msg" or fn.endswith(".save_msg"):
            return not _failure_alert(call)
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
            shop_tag_assigns: List[Tuple[int, ast.AST]] = [
                (n.lineno, n.value)
                for n in ast.walk(se_start_fn)
                if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "shop_unique_tag" for t in n.targets)
            ]
            if not shop_tag_assigns:
                diags.append(
                    Diagnostic(
                        "WARN",
                        "RP003_SHOP_UNIQUE_TAG",
                        f_label,
                        se_start_fn.lineno,
                        "[客户端 RP003-B critical 门禁预判] `start_execute.py` 未按官方命名定义 `shop_unique_tag = f'{account}-{shop_name}'`（命名成 `shop_tag` 等其他名称会触发客户端审查一票否决）",
                    )
                )
            else:
                st_ln, st_rhs = shop_tag_assigns[0]
                st_txt = _short_expr(st_rhs, 140)
                refs = _name_order(st_rhs)
                if "account" not in refs or "shop_name" not in refs or refs.index("account") > refs.index("shop_name"):
                    diags.append(
                        Diagnostic(
                            "WARN",
                            "RP003_SHOP_UNIQUE_TAG",
                            f_label,
                            st_ln,
                            f"[客户端 RP003-B critical 门禁预判] `shop_unique_tag` 必须固定为 `{{account}}-{{shop_name}}` 顺序拼接，当前为 `{st_txt}`",
                        )
                    )

    def _is_business_flow_call_in_idem(call: ast.Call) -> List[Tuple[str, str]]:
        """在活跃幂等块内，凡被调用的非辅助工具本地模块函数（或元组拆包业务函数）均识别为业务子流程调用。"""
        out: List[Tuple[str, str]] = []
        for dmod_n, fn_n in _identify_all_local_targets(call):
            if dmod_n in module_confirmed_utility:
                continue
            root_m = dmod_n.split(".")[0]
            if _is_flow_entry_func_name(fn_n):
                target_fn = module_func_defs.get(dmod_n, {}).get(fn_n)
                if (
                    target_fn is not None
                    and not _is_standard_flow_entry_def(target_fn, min_params=4)
                    and root_m.endswith(_HELPER_MOD_SUFFIXES)
                ):
                    continue
                out.append((dmod_n, fn_n))
            elif not root_m.endswith(_HELPER_MOD_SUFFIXES):
                out.append((dmod_n, fn_n))
        return out

    def _identify_strict_flow_dispatch_call(call: ast.Call) -> Optional[Tuple[str, str]]:
        pair = _identify_local_call(call)
        if pair and pair[0] not in module_confirmed_utility and _is_flow_entry_func_name(pair[1]):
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
        if _is_flow_entry_func_name(fn_name) and dmod_name not in module_confirmed_utility:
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
                    tp_chk = _identify_local_call(fcall)
                    if tp_chk and tp_chk[0] in module_confirmed_utility:
                        continue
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

        def _track_local_assign(assign_stmt: ast.stmt, env_map: Dict[str, str], clear_dete_res: bool = False) -> None:
            lhs_name: Optional[str] = None
            rhs: Optional[ast.AST] = None
            if (
                isinstance(assign_stmt, ast.Assign)
                and len(assign_stmt.targets) == 1
                and isinstance(assign_stmt.targets[0], ast.Name)
            ):
                lhs_name = assign_stmt.targets[0].id
                rhs = assign_stmt.value
            elif (
                isinstance(assign_stmt, ast.AnnAssign)
                and isinstance(assign_stmt.target, ast.Name)
                and assign_stmt.value is not None
            ):
                lhs_name = assign_stmt.target.id
                rhs = assign_stmt.value
            if lhs_name is None or rhs is None:
                return
            if clear_dete_res and lhs_name in dete_res_to_proc:
                del dete_res_to_proc[lhs_name]

            extracted_opt_key = False
            if isinstance(rhs, ast.Subscript) and isinstance(rhs.value, ast.Name):
                slc = _unwrap_slice(rhs.slice)
                if (
                    rhs.value.id in dete_res_to_proc
                    and isinstance(slc, ast.Constant)
                    and slc.value == "zd_opt_key"
                ):
                    env_map[lhs_name] = dete_res_to_proc[rhs.value.id]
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
                env_map[lhs_name] = dete_res_to_proc[rhs.func.value.id]
                extracted_opt_key = True

            if not extracted_opt_key:
                if isinstance(rhs, ast.Name):
                    if rhs.id in env_map:
                        env_map[lhs_name] = env_map[rhs.id]
                elif isinstance(rhs, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.Attribute)):
                    if not _find_unsafe_calls_in_expr(rhs):
                        env_map[lhs_name] = _canon(rhs, env_map)

        def _collect_calls_in_expr(expr: Optional[ast.AST], env_map: Dict[str, str]) -> None:
            if expr is None or active_unit is None:
                return
            for sub in ast.walk(expr):
                if not isinstance(sub, ast.Call):
                    continue
                idem_targets = _is_business_flow_call_in_idem(sub)
                if idem_targets:
                    active_unit["flow_calls"].append((sub, dict(env_map)))
                    for dm, fn_n in idem_targets:
                        rm = dm.split(".")[0]
                        existing = dispatched_calls_by_mod.setdefault(rm, [])
                        if not any(ef == fn_n and ec is sub for ef, ec in existing):
                            existing.append((fn_n, sub))
                elif _is_save_msg_call(sub, local_save_wrappers):
                    active_unit["save_calls"].append((sub, dict(env_map)))

        def _collect_unit_calls_in_branch(branch_stmts: List[ast.stmt], env_snap: Dict[str, str]) -> Dict[str, str]:
            local_env = dict(env_snap)
            for bstmt in branch_stmts:
                if isinstance(bstmt, (ast.Assign, ast.AnnAssign)):
                    _collect_calls_in_expr(bstmt.value, local_env)
                    _track_local_assign(bstmt, local_env)
                elif isinstance(bstmt, ast.If):
                    _collect_calls_in_expr(bstmt.test, local_env)
                    _collect_unit_calls_in_branch(bstmt.body, dict(local_env))
                    if bstmt.orelse:
                        _collect_unit_calls_in_branch(bstmt.orelse, dict(local_env))
                elif isinstance(bstmt, (ast.With, ast.AsyncWith)):
                    for item in bstmt.items:
                        _collect_calls_in_expr(item.context_expr, local_env)
                    local_env = _collect_unit_calls_in_branch(bstmt.body, local_env)
                elif isinstance(bstmt, ast.Try):
                    try_env = _collect_unit_calls_in_branch(bstmt.body, dict(local_env))
                    for h in bstmt.handlers:
                        _collect_unit_calls_in_branch(h.body, dict(try_env))
                    if bstmt.orelse:
                        try_env = _collect_unit_calls_in_branch(bstmt.orelse, try_env)
                    if bstmt.finalbody:
                        try_env = _collect_unit_calls_in_branch(bstmt.finalbody, try_env)
                    local_env = try_env
                elif isinstance(bstmt, (ast.For, ast.AsyncFor)):
                    _collect_calls_in_expr(bstmt.iter, local_env)
                    _collect_unit_calls_in_branch(bstmt.body, dict(local_env))
                    if bstmt.orelse:
                        _collect_unit_calls_in_branch(bstmt.orelse, dict(local_env))
                elif isinstance(bstmt, ast.While):
                    _collect_calls_in_expr(bstmt.test, local_env)
                    _collect_unit_calls_in_branch(bstmt.body, dict(local_env))
                    if bstmt.orelse:
                        _collect_unit_calls_in_branch(bstmt.orelse, dict(local_env))
                else:
                    _collect_calls_in_expr(bstmt, local_env)
            return local_env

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
                # 识别 `if deter_exe_msg(GLV_Z, sign, ...): continue` 与内联 `if not dete_exec_msg_sub(...)['zd_opt_result']:`
                named_cls = getattr(ast, "NamedExpr", None)
                for sub_t in ast.walk(stmt.test):
                    if (
                        named_cls is not None
                        and isinstance(sub_t, named_cls)
                        and isinstance(sub_t.value, ast.Call)
                        and _is_dete_sub_call(sub_t.value)
                        and isinstance(sub_t.target, ast.Name)
                    ):
                        dete_call = sub_t.value
                        assigned_var = sub_t.target.id
                        break
                    if isinstance(sub_t, ast.Call):
                        if _is_dete_sub_call(sub_t):
                            dete_call = sub_t
                            break
                        if _is_deter_exe_call(sub_t):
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
                if isinstance(stmt, ast.If):
                    _collect_unit_calls_in_branch(stmt.body, sym_env)
                    if stmt.orelse:
                        _collect_unit_calls_in_branch(stmt.orelse, sym_env)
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
            if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                _track_local_assign(stmt, sym_env, clear_dete_res=True)

            # 若当前处于活跃的幂等调度单元内，收集该单元后续语句/分支中的调用
            if active_unit is not None:
                nested_guard = isinstance(stmt, (ast.If, ast.Try, ast.With)) and any(
                    isinstance(n, ast.Call) and (_is_dete_sub_call(n) or _is_deter_exe_call(n))
                    for n in ast.walk(stmt)
                )
                complete = active_unit["flow_calls"] and active_unit["save_calls"]
                if complete or nested_guard or isinstance(stmt, (ast.For, ast.While, ast.FunctionDef)):
                    _finalize_unit(active_unit)
                    active_unit = None
                else:
                    _collect_unit_calls_in_branch([stmt], sym_env)
                    continue

            # 只检查当前层实际求值的表达式。分支体交给递归处理，避免重复报警或漏掉 if flow.start(...):。
            if has_any_idem_in_file and not in_stat_only_branch:
                if isinstance(stmt, (ast.If, ast.While)):
                    expressions = [stmt.test]
                elif isinstance(stmt, ast.For):
                    expressions = [stmt.iter]
                elif isinstance(stmt, ast.With):
                    expressions = [item.context_expr for item in stmt.items]
                elif isinstance(stmt, (ast.Try, ast.FunctionDef)):
                    expressions = []
                else:
                    expressions = [stmt]
                for expr in expressions:
                    for sub in ast.walk(expr):
                        pair = _identify_strict_flow_dispatch_call(sub) if isinstance(sub, ast.Call) else None
                        if pair is None:
                            continue
                        root_t = pair[0].split(".")[0]
                        if ("start_execute" in root_t or root_t in module_has_internal_idem
                                or any(k in root_t for k in ("account", "login", "switch"))):
                            continue
                        diags.append(Diagnostic(
                            "ERROR", "UNGUARDED_FLOW_DISPATCH", f_label, sub.lineno,
                            f"调用业务子流程 `{pair[0]}.{pair[1]}(...)` 前未执行 `dete_exec_msg_sub` 或 `deter_exe_msg` 幂等判断",
                        ))

            if isinstance(stmt, ast.FunctionDef):
                _audit_stmt_list(stmt.body, sym_env, local_save_wrappers, in_stat_only_branch)
            elif isinstance(stmt, (ast.For, ast.While, ast.With)):
                _audit_stmt_list(stmt.body, sym_env, local_save_wrappers, in_stat_only_branch)
                if getattr(stmt, "orelse", None):
                    _audit_stmt_list(stmt.orelse, sym_env, local_save_wrappers, in_stat_only_branch)
            elif isinstance(stmt, ast.Try):
                _audit_stmt_list(stmt.body, sym_env, local_save_wrappers, in_stat_only_branch)
                for h in stmt.handlers:
                    _audit_stmt_list(h.body, sym_env, local_save_wrappers, in_stat_only_branch)
                if stmt.orelse:
                    _audit_stmt_list(stmt.orelse, sym_env, local_save_wrappers, in_stat_only_branch)
                if stmt.finalbody:
                    _audit_stmt_list(stmt.finalbody, sym_env, local_save_wrappers, in_stat_only_branch)
            elif isinstance(stmt, ast.If):
                if not _is_main_guard(stmt):
                    test_txt = _short_expr(stmt.test, 120)
                    is_stat_branch = in_stat_only_branch or ("仅统计数量" in test_txt) or ("stat_only" in test_txt)
                    _audit_stmt_list(stmt.body, sym_env, local_save_wrappers, is_stat_branch)
                    if stmt.orelse:
                        _audit_stmt_list(stmt.orelse, sym_env, local_save_wrappers, in_stat_only_branch)

        _finalize_unit(active_unit)

    _audit_stmt_list(tree.body, {})
    return diags, dispatched_calls_by_mod, imported_local_roots, has_tristate_none


def _audit_rp002_framework_files(
    app_dir: Path, target_names: Tuple[str, ...] = ("main.py", "global_data.py"), read_module=_read_module
) -> List[Diagnostic]:
    """专项检查 `main.py` 与 `global_data.py` 的语法、导入安全与官方 `RP002-A/B` 契约（跳过通用业务流规则）。"""
    diags: List[Diagnostic] = []
    main_has_global_cfg = False
    main_has_param_ital = False
    main_param_ital_has_glv = False
    main_param_ital_line = 1
    global_data_log_kind = "missing"
    parsed_fw_names: Set[str] = set()

    for fw_name in target_names:
        fw_path = app_dir / fw_name
        if not fw_path.is_file():
            continue
        try:
            _, fw_tree = read_module(fw_path)
            parsed_fw_names.add(fw_name)
            log_initializers = {
                a.asname or a.name for stmt in ast.walk(fw_tree)
                if isinstance(stmt, ast.ImportFrom) and stmt.module == "zbot.log"
                for a in stmt.names if a.name == "init_log"
            }
            diags.extend(_check_unimported_known_symbols(fw_tree, str(fw_path)))
            if fw_name == "main.py":
                # 只认骨架中的固定失败占位。初始化后另行调用登录的老工程不受影响。
                writes = [n for n in ast.walk(fw_tree) if isinstance(n, ast.Name)
                          and n.id == "zd_login_result" and isinstance(n.ctx, ast.Store)]
                if len(writes) == 1:
                    stub = ast.dump(ast.parse("zd_login_result, login_page = False, None").body[0])
                    for n in ast.walk(fw_tree):
                        if isinstance(n, ast.Assign) and n.lineno == writes[0].lineno and ast.dump(n) == stub:
                            diags.append(Diagnostic(
                                "WARN", "SCAFFOLD_LOGIN_PLACEHOLDER", str(fw_path), n.lineno,
                                "主控仍保留骨架的失败占位，实际登录不会成功。投产前按当前版本接入登录并核对返回值。",
                            ))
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
                            main_param_ital_line = getattr(n, "lineno", 1)
                            call_ids = _collect_name_ids(n)
                            if "GLV_Z" in call_ids:
                                main_param_ital_has_glv = True
                    elif fw_name == "global_data.py":
                        if dn in log_initializers or dn.endswith("log.init_log"):
                            global_data_log_kind = "init_log"
                        elif dn.endswith("init_logging") and global_data_log_kind != "init_log":
                            global_data_log_kind = "init_logging"
        except (OSError, UnicodeError) as exc:
            diags.append(Diagnostic("ERROR", "READ_ERROR", str(fw_path), 1, f"框架文件读取失败：{exc}"))
        except (SyntaxError, ValueError) as exc:
            diags.append(
                Diagnostic(
                    "ERROR",
                    "SYNTAX_ERROR",
                    str(fw_path),
                    getattr(exc, "lineno", None) or 1,
                    f"`{fw_name}` 语法错误：{getattr(exc, 'msg', str(exc))}",
                )
            )

    if "main.py" in parsed_fw_names:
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
        elif not main_param_ital_has_glv:
            diags.append(
                Diagnostic(
                    "WARN",
                    "RP002_MAIN_CONTRACT",
                    str(app_dir / "main.py"),
                    main_param_ital_line,
                    "[客户端 RP002-B critical 门禁预判] `main.py` 调用 `paramItal(...)` 的 `glv` 入参必须传入全局变量 `GLV_Z`",
                )
            )
    if "global_data.py" in parsed_fw_names and global_data_log_kind == "missing":
        diags.append(
            Diagnostic(
                "WARN",
                "RP002_MAIN_CONTRACT",
                str(app_dir / "global_data.py"),
                1,
                "[客户端 RP002-A critical 门禁预判] `global_data.py` 未检测到 `zbot.log.init_log(pm)` 日志初始化",
            )
        )
    return diags


def _validate_framework_file_standalone(file_path: Path) -> List[Diagnostic]:
    """当 `--mode file` 直接传入 `main.py` / `global_data.py` / `start_execute.py` 时，严格遵守官方跳过范围路由专项审查。"""
    if file_path.name == "start_execute.py":
        return _audit_start_execute(file_path, file_path.parent)[0]
    if file_path.name in ("main.py", "global_data.py"):
        return _audit_rp002_framework_files(file_path.parent, (file_path.name,))
    return []


def validate_xinge_project(raw_target: Path, strict_files: Optional[List[str]] = None) -> List[Diagnostic]:
    """对整个信鸽工程目录执行投产前全链路静态合规检查（`--mode project`）。"""
    app_dir = raw_target.parent if (raw_target.suffix.lower() == ".py" or raw_target.is_file()) else raw_target
    app_dir = app_dir.resolve()

    if not app_dir.exists() or not app_dir.is_dir():
        return [
            Diagnostic("ERROR", "DIR_NOT_FOUND", str(app_dir), 1, f"目标信鸽目录不存在：{app_dir}")
        ]

    diags: List[Diagnostic] = []

    # 每次调用单独缓存，所有规则看到同一版源码。下次调用重新读取，不跨工程或复检复用。
    read_module = functools.lru_cache(maxsize=None)(_read_module)
    strict_paths: Set[Path] = set()
    if isinstance(strict_files, (str, Path)):
        strict_files = [str(strict_files)]
    for item in strict_files or []:
        for raw in str(item).split(","):
            value = raw.strip()
            if not value:
                diags.append(Diagnostic("ERROR", "INVALID_STRICT_FILE", str(app_dir), 1,
                                        "--strict-files 仅接受工程根目录内已存在的业务 .py 文件"))
                continue
            raw_path = Path(value)
            if raw_path.is_absolute():
                path = raw_path
            else:
                path = app_dir / raw_path
                if not path.exists() and raw_path.exists():
                    path = raw_path
            cand = path.resolve()
            if (cand.parent != app_dir or cand.suffix.lower() != ".py"
                    or path.name.lower() in _FRAMEWORK_PY_FILES or path.is_symlink() or not cand.is_file()):
                diags.append(Diagnostic("ERROR", "INVALID_STRICT_FILE", str(path), 1,
                                        "--strict-files 仅接受工程根目录内已存在的业务 .py 文件"))
            else:
                strict_paths.add(cand)

    # 1. 专项审计 start_execute.py
    se_diags, dispatched_calls_by_mod, _, has_tristate_none = _audit_start_execute(app_dir / "start_execute.py", app_dir, read_module)
    diags.extend(se_diags)
    dispatched_modules = set(dispatched_calls_by_mod.keys())
    result_checks = _tested_call_results(read_module(app_dir / "start_execute.py")[1]) if dispatched_modules else set()

    # 2. 检查框架文件语法、嵌套包导入与客户端官方 RP002-A/B 契约（跳过 _lib.py 与通用业务流规则）
    diags.extend(_audit_rp002_framework_files(app_dir, ("main.py", "global_data.py"), read_module))

    # 3. 扫描顶层 `.py` 文件与本地 1 层工具包目录（显式跳过 _lib.py 与 a* 公共指令包目录）
    top_py_files: List[Path] = []
    local_pkg_py_files: List[Path] = []
    with os.scandir(app_dir) as it:
        for entry in sorted(it, key=lambda e: e.name):
            if entry.is_file() and entry.name.lower().endswith(".py") and entry.name.lower() not in _FRAMEWORK_PY_FILES:
                top_py_files.append(Path(entry.path))
            elif entry.is_file(follow_symlinks=False) and re.fullmatch(r"_tools\.json\..*\.bak", entry.name):
                diags.append(
                    Diagnostic(
                        "WARN",
                        "LEFTOVER_TEMP_ARTIFACT",
                        str(Path(entry.path)),
                        1,
                        f"信鸽应用根目录存在残留备份文件 `{entry.name}`（疑似依赖补齐中断遗留），发布前请清理",
                    )
                )
            elif entry.is_dir(follow_symlinks=False) and entry.name.startswith(".xinge-stage-"):
                diags.append(
                    Diagnostic(
                        "WARN",
                        "LEFTOVER_TEMP_ARTIFACT",
                        str(Path(entry.path)),
                        1,
                        f"信鸽应用根目录存在残留临时暂存目录 `{entry.name}/`（疑似依赖补齐中断遗留），发布前请清理",
                    )
                )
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
                            if sub_e.is_file() and sub_e.name.lower().endswith(".py") and sub_e.name.lower() != "_lib.py":
                                local_pkg_py_files.append(Path(sub_e.path))
                except Exception:
                    pass

    for py_file in top_py_files:
        stem = py_file.stem
        is_dispatched = stem in dispatched_modules
        is_temp = _is_temp_module_name(stem)
        strict = is_temp or py_file.resolve() in strict_paths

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
        if is_temp or is_dispatched:
            diags.extend(validate_single_flow_file(
                py_file, role="flow", expected_calls=dispatched_calls_by_mod.get(stem),
                enforce_rpa_date_error=strict, check_helper_bloat=strict, strict_new_flow=strict,
                has_tristate_none=has_tristate_none, read_module=read_module, result_checks=result_checks,
            ))
            continue

        # 未在 start_execute.py 作为子流程调度的顶层 .py：区分 1) 待挂载业务子流程、2) 本地调试脚本、3) 本地可复用工具/加签模块
        is_test_name = stem.lower().startswith("test") or stem.lower().endswith("_test")
        is_helper_suffix = stem.endswith(_HELPER_MOD_SUFFIXES)
        has_flow_entry = False
        try:
            t_ast = read_module(py_file)[1]
            if is_helper_suffix:
                has_flow_entry = _module_has_standard_flow_entry(t_ast, min_params=4)
            else:
                has_flow_entry = any(
                    isinstance(n, ast.FunctionDef) and _is_flow_entry_func_name(n.name)
                    for n in t_ast.body
                )
        except (OSError, UnicodeError, SyntaxError, ValueError):
            diags.extend(validate_single_flow_file(py_file, role="utility", read_module=read_module))
            continue

        if is_helper_suffix and not has_flow_entry:
            diags.extend(
                validate_single_flow_file(
                    py_file,
                    role="utility", read_module=read_module,
                    enforce_rpa_date_error=False,
                    check_helper_bloat=False,
                    strict_new_flow=strict,
                )
            )
            continue

        if strict and not has_flow_entry:
            diags.append(Diagnostic("ERROR", "INVALID_STRICT_FILE", str(py_file), 1,
                                    "指定文件没有可识别的业务入口，未能启用严格校验"))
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
                    role="flow", enforce_rpa_date_error=strict, check_helper_bloat=strict,
                    strict_new_flow=strict, read_module=read_module,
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
                    role="utility", read_module=read_module,
                    enforce_rpa_date_error=False,
                    check_helper_bloat=False,
                )
            )

    # 4. 对本地 1 层工具包模块（如 taobao_utils/*.py）做工具级静态校验
    for pkg_py in local_pkg_py_files:
        diags.extend(
            validate_single_flow_file(
                pkg_py,
                role="utility", read_module=read_module,
                enforce_rpa_date_error=False,
                check_helper_bloat=False,
            )
        )

    # 5. 项目级跨文件 add_col 审计列漂移检测（ADD_COL_SCHEMA_DRIFT）
    proj_add_col_counter: collections.Counter = collections.Counter()
    baseline_ordered_map: Dict[FrozenSet[str], List[str]] = {}
    flow_add_col_records: List[Tuple[Path, int, List[str]]] = []
    period_keys = {"日期类型", "日期粒度", "统计周期", "时间粒度"}
    def _norm_audit_col_key(k: str) -> str:
        return "RPA日期" if k == "日期" else k

    for py_file in top_py_files:
        stem = py_file.stem
        is_temp = _is_temp_module_name(stem)
        is_dispatched = stem in dispatched_modules
        try:
            f_tree = read_module(py_file)[1]
        except Exception:
            continue
        if is_dispatched or is_temp:
            has_entry = True
        elif stem.endswith(_HELPER_MOD_SUFFIXES):
            has_entry = _module_has_standard_flow_entry(f_tree, min_params=4)
        else:
            has_entry = any(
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
            base_cols = [k for k in calls_keys[0][1] if k not in period_keys]
            key_set = frozenset(_norm_audit_col_key(k) for k in base_cols)
            proj_add_col_counter[key_set] += 1
            if key_set not in baseline_ordered_map:
                baseline_ordered_map[key_set] = base_cols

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

    # 5b) 若工程内至少 >= 2 个既有非 temp 子流程共享同一主流审计列键集（`'日期'` 与 `'RPA日期'` 等价，兼容多周期列），对偏离该基线的额外列预警
    if proj_add_col_counter:
        top_key_set, top_count = proj_add_col_counter.most_common(1)[0]
        if top_count >= 2:
            baseline_ordered = baseline_ordered_map[top_key_set]
            for py_file, ac_ln, ac_keys in flow_add_col_records:
                extra_keys = [
                    k for k in ac_keys
                    if k not in period_keys and _norm_audit_col_key(k) not in top_key_set
                ]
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
    imported_modules: Set[str] = set()
    scan_pack_files: List[Path] = []
    for fw_name in ("main.py", "global_data.py", "start_execute.py"):
        fp = app_dir / fw_name
        if fp.is_file():
            scan_pack_files.append(fp)
    scan_pack_files.extend(top_py_files)
    scan_pack_files.extend(local_pkg_py_files)
    for pf in scan_pack_files:
        try:
            p_tree = read_module(pf)[1]
        except Exception:
            continue
        imported_modules.update(_pack_imports(p_tree))
    imported_packs = {_pack_root_name(spec) for spec in imported_modules}

    _KNOWN_PACK_NAMES = {
        "a8509353705923231744": "纵道基础流程指令集",
        "a8499646584401379328": "纵道基础工具指令集",
        "a8509782927837839360": "纵道登录扩展指令集",
        "a8728973842398773248": "纵道抖音流程指令集",
        "a8744590730164502528": "纵道拼多多流程指令集",
        "a8536964372896784384": "纵道淘宝流程指令集",
        "a8787762173989027840": "纵道京东流程指令集",
    }
    missing_pack_dirs = sorted(pk for pk in imported_packs if not _installed_pack(app_dir / pk))
    tools_json_file = app_dir / "_tools.json"
    has_tools_json = tools_json_file.is_file()
    if missing_pack_dirs:
        desc = "、".join(
            f"`{pk}`（{_KNOWN_PACK_NAMES[pk]}）" if pk in _KNOWN_PACK_NAMES else f"`{pk}`"
            for pk in missing_pack_dirs
        )
        # 真实信鸽客户端应用目录均自带 _tools.json（含空白新应用的 []）：缺物理包或仅剩空壳目录点运行必炸 ModuleNotFoundError，直接 ERROR 硬阻断！
        # 纯离线无 _tools.json 的裸源码/Git 备份目录则保持 WARN 不误伤离线代码检查。
        diags.append(
            Diagnostic(
                "ERROR" if has_tools_json else "WARN",
                "MISSING_LOCAL_PACK_DIR",
                str(app_dir),
                1,
                f"本地缺少已导入的有效指令集 {desc}（缺失或仅残存空壳目录），运行时可能出现 ModuleNotFoundError。"
                "只读检查请记录缺口。开发时按限定范围用 inspect_xinge_env.py --ensure-packs 或由客户端引入。",
            )
        )

    missing_pack_set = set(missing_pack_dirs)
    missing_modules: Set[str] = set()
    for spec in imported_modules:
        pid = _pack_root_name(spec)
        if pid in missing_pack_set:
            continue
        miss = _missing_pack_module(app_dir / pid, spec)
        if miss:
            missing_modules.add(miss)
    if missing_modules:
        diags.append(Diagnostic("ERROR" if has_tools_json else "WARN", "MISSING_LOCAL_PACK_MODULE",
                                str(app_dir), 1, f"指令集目录存在，但未找到导入的模块 {sorted(missing_modules)}，请核对版本或重新引入"))
    if has_tools_json:
        registered_pack_ids: Set[str] = set()
        try:
            registered_pack_ids = {"a" + pid for pid in _load_tool_entries(tools_json_file.read_bytes())}
        except (ValueError, OSError) as exc:
            diags.append(Diagnostic("ERROR", "INVALID_TOOLS_JSON", str(tools_json_file), 1,
                                    f"无法确认 _tools.json 依赖清单，请先修复清单：{exc}"))
            # 清单不可读时不能断言其中缺少某个包。
            registered_pack_ids = imported_packs.copy()
        unregistered_packs = sorted(
            pk for pk in imported_packs if _installed_pack(app_dir / pk) and pk not in registered_pack_ids
        )
        if unregistered_packs:
            u_desc = "、".join(
                f"`{pk}`（{_KNOWN_PACK_NAMES[pk]}）" if pk in _KNOWN_PACK_NAMES else f"`{pk}`"
                for pk in unregistered_packs
            )
            diags.append(
                Diagnostic(
                    "ERROR",
                    "UNREGISTERED_PACK_IN_TOOLS_JSON",
                    str(tools_json_file),
                    1,
                    f"物理包目录 {u_desc} 尚未登记到 _tools.json，云端可能缺依赖。"
                    "只读检查请记录缺口。开发时可用 inspect_xinge_env.py --ensure-packs 核对来源与版本后补登记。",
                )
            )

    diags.sort(key=lambda d: (0 if d.level == "ERROR" else 1, d.file, d.line))
    return diags


def _compute_client_gate_prediction(diags: List[Diagnostic]) -> Dict[str, Any]:
    """根据已检出的官方 v1.0.30 critical 映射项及所有阻断级 [ERROR]，预判信鸽客户端“审查代码”门禁是否通过。"""
    gate_hits = [d for d in diags if d.code in _CLIENT_GATE_CRITICAL_CODES]
    blocking_errors = [d for d in diags if d.level == "ERROR"]
    return {
        "predicted_pass": len(gate_hits) == 0 and len(blocking_errors) == 0,
        "critical_gate_hit_count": len(gate_hits),
        "critical_gate_codes": sorted({d.code for d in gate_hits}),
        "blocking_error_count": len(blocking_errors),
        "blocking_error_codes": sorted({d.code for d in blocking_errors}),
        "review_warning_codes": sorted({d.code for d in diags if d.level == "WARN" and d.code in _CLIENT_GATE_CRITICAL_CODES}),
    }


def _render_text_report(mode: str, target: str, diags: List[Diagnostic]) -> str:
    errors = [d for d in diags if d.level == "ERROR"]
    warns = [d for d in diags if d.level == "WARN"]
    status = "PASS" if not errors else "FAIL"
    gate = _compute_client_gate_prediction(diags)
    if gate["predicted_pass"]:
        gate_str = "预计 PASS（未命中官方 v1.0.30 critical 门禁红线）"
    elif gate["critical_gate_hit_count"] > 0:
        gate_str = f"预计 FAIL（命中 {gate['critical_gate_hit_count']} 项官方门禁高危项：{', '.join(gate['critical_gate_codes'])}）"
    else:
        gate_str = f"预计 FAIL（存在 {gate['blocking_error_count']} 项本地阻断错误：{', '.join(gate['blocking_error_codes'])}）"

    lines: List[str] = []
    lines.append(
        f"# 信鸽静态合规检查报告（模式：`{mode}` | 结论：**{status}** | ERROR: {len(errors)}, WARN: {len(warns)}）"
    )
    lines.append(f"- **检查目标**：`{target}`")
    if not errors and not gate["predicted_pass"]:
        lines.append("- 本地只有警告，退出码为 0。下列客户端高危项仍需核实，不能据此判定可投产。")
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
        "--strict-files", action="append", metavar="A.py,B.py",
        help="project 模式下对指定的新建/迁移业务文件启用 file 严格档，可逗号分隔或重复传入",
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
        if args.strict_files:
            parser.error("--strict-files 仅适用于 --mode project")
        if target_path.is_dir():
            sys.stderr.write(
                f"错误：`--mode file` 需要传入具体的 `.py` 子流程文件，当前传入为目录：{target_path}\n"
            )
            return 1
        diags = validate_single_flow_file(target_path)
    else:
        diags = validate_xinge_project(target_path, strict_files=args.strict_files)

    errors = [d for d in diags if d.level == "ERROR"]
    warns = [d for d in diags if d.level == "WARN"]

    if args.json:
        payload = {
            "mode": mode,
            "target": str(target_path),
            "requested_strict_files": [s.strip() for item in args.strict_files or [] for s in item.split(",")],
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
