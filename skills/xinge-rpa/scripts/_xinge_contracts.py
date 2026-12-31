"""探测与校验共用的静态规则。仅依赖标准库，不导入用户应用或信鸽 SDK。"""

import ast
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

_PACK_NAME_RE = re.compile(r"^a[0-9]{15,}(?:\.|$)")
_EMPTY_PACK_SHELL_FILES = {"__init__.py", "_lib.py"}
_MAX_DICT_VARIANTS = 4


def _arg(call: ast.Call, name: str, index: int) -> Optional[ast.AST]:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return call.args[index] if len(call.args) > index else None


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


def _is_isolated_subscope(node: ast.AST) -> bool:
    return isinstance(
        node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    ) or _is_main_guard(node)


def _iter_eval_nodes(node: ast.AST, is_root: bool = False) -> Iterator[ast.AST]:
    """按 Python 实际求值顺序产出本作用域节点（右值与内层调用先于外层调用与左值绑定）。"""
    if not is_root and _is_isolated_subscope(node):
        yield node
        return

    if isinstance(node, ast.Assign):
        yield from _iter_eval_nodes(node.value)
        for tgt in node.targets:
            yield from _iter_eval_nodes(tgt)
        if not is_root:
            yield node
        return

    if isinstance(node, ast.AnnAssign):
        if node.value is not None:
            yield from _iter_eval_nodes(node.value)
        yield from _iter_eval_nodes(node.target)
        if not is_root:
            yield node
        return

    if isinstance(node, ast.AugAssign):
        yield from _iter_eval_nodes(node.value)
        yield from _iter_eval_nodes(node.target)
        if not is_root:
            yield node
        return

    if isinstance(node, ast.Call):
        yield from _iter_eval_nodes(node.func)
        for arg in node.args:
            yield from _iter_eval_nodes(arg)
        for kw in node.keywords:
            yield from _iter_eval_nodes(kw.value)
        if not is_root:
            yield node
        return

    if isinstance(node, (ast.For, ast.AsyncFor)):
        yield from _iter_eval_nodes(node.iter)
        yield from _iter_eval_nodes(node.target)
        if not is_root:
            yield node
        for child in node.body:
            yield from _iter_eval_nodes(child)
        for child in node.orelse:
            yield from _iter_eval_nodes(child)
        return

    if isinstance(node, (ast.While, ast.If)):
        yield from _iter_eval_nodes(node.test)
        if not is_root:
            yield node
        for child in node.body:
            yield from _iter_eval_nodes(child)
        for child in node.orelse:
            yield from _iter_eval_nodes(child)
        return

    if isinstance(node, (ast.With, ast.AsyncWith)):
        for item in node.items:
            yield from _iter_eval_nodes(item.context_expr)
            if item.optional_vars is not None:
                yield from _iter_eval_nodes(item.optional_vars)
        if not is_root:
            yield node
        for child in node.body:
            yield from _iter_eval_nodes(child)
        return

    if isinstance(node, ast.Try):
        if not is_root:
            yield node
        for child in node.body:
            yield from _iter_eval_nodes(child)
        for handler in node.handlers:
            yield from _iter_eval_nodes(handler)
        for child in node.orelse:
            yield from _iter_eval_nodes(child)
        for child in node.finalbody:
            yield from _iter_eval_nodes(child)
        return

    if not is_root:
        yield node
    for child in ast.iter_child_nodes(node):
        yield from _iter_eval_nodes(child)


def _scope_nodes(scope: ast.AST):
    """遍历本层语句，嵌套函数、类和仅直接执行的调试块拥有单独的绑定。"""
    yield from _iter_eval_nodes(scope, is_root=True)


def _ordered(scope: ast.AST, kinds: tuple) -> List[ast.AST]:
    return [n for n in _iter_eval_nodes(scope, is_root=True) if isinstance(n, kinds)]


def _block_always_exits(stmts: List[ast.stmt]) -> bool:
    """判断语句块末尾是否必定通过 return/raise/break/continue 退出当前路径。"""
    for stmt in reversed(stmts):
        if isinstance(stmt, ast.Pass) or (
            isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
        ):
            continue
        if isinstance(stmt, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
            return True
        if isinstance(stmt, ast.If):
            return bool(stmt.orelse) and _block_always_exits(stmt.body) and _block_always_exits(stmt.orelse)
        return False
    return False


def _dedup_variants(variants: List[List[str]]) -> List[List[str]]:
    seen: Set[Tuple[str, ...]] = set()
    out: List[List[str]] = []
    for item in variants:
        sig = tuple(item)
        if sig not in seen:
            seen.add(sig)
            out.append(list(item))
            if len(out) >= _MAX_DICT_VARIANTS:
                break
    return out


def _extract_add_col_calls_keys(tree: ast.AST) -> List[Tuple[int, List[str]]]:
    """逐调用取字典快照。支持顶层常量、.copy()、AnnAssign 与 If/Else 分支路径，遇到动态来源不臆断缺列。"""
    results: List[Tuple[int, List[str]]] = []

    def eval_keys(expr: Optional[ast.AST], env: Dict[str, Optional[List[List[str]]]]) -> Optional[List[List[str]]]:
        if expr is None:
            return None
        if isinstance(expr, ast.Name):
            val = env.get(expr.id)
            return [list(v) for v in val] if val else None
        if isinstance(expr, ast.Call):
            dotted = _get_dotted_name(expr.func)
            if isinstance(expr.func, ast.Attribute) and expr.func.attr == "copy" and not expr.args and not expr.keywords:
                return eval_keys(expr.func.value, env)
            if dotted in ("copy.copy", "copy.deepcopy") and len(expr.args) == 1 and not expr.keywords:
                return eval_keys(expr.args[0], env)
            if dotted == "dict":
                items = [(None, arg) for arg in expr.args]
                items.extend((ast.Constant(kw.arg) if kw.arg else None, kw.value) for kw in expr.keywords)
            else:
                return None
        elif isinstance(expr, ast.Dict):
            items = list(zip(expr.keys, expr.values))
        elif isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.BitOr):
            left_v = eval_keys(expr.left, env)
            right_v = eval_keys(expr.right, env)
            if not left_v or not right_v:
                return None
            merged: List[List[str]] = []
            for lv in left_v:
                for rv in right_v:
                    merged.append(list(dict.fromkeys([*lv, *rv])))
            return _dedup_variants(merged)
        else:
            return None

        acc: List[List[str]] = [[]]
        for key, value in items:
            if key is None:
                expanded = eval_keys(value, env)
                if not expanded:
                    return None
                acc = _dedup_variants([list(dict.fromkeys([*base, *ext])) for base in acc for ext in expanded])
            elif isinstance(key, ast.Constant) and isinstance(key.value, str):
                k_str = key.value
                acc = [list(dict.fromkeys([*base, k_str])) for base in acc]
            else:
                return None
        return _dedup_variants(acc)

    def clone_env(env: Dict[str, Optional[List[List[str]]]]) -> Dict[str, Optional[List[List[str]]]]:
        return {k: ([list(x) for x in v] if v is not None else None) for k, v in env.items()}

    def merge_envs(
        left: Dict[str, Optional[List[List[str]]]],
        right: Dict[str, Optional[List[List[str]]]],
    ) -> Dict[str, Optional[List[List[str]]]]:
        merged: Dict[str, Optional[List[List[str]]]] = {}
        for k in set(left) | set(right):
            lv = left.get(k)
            rv = right.get(k)
            if k in left and lv is None or k in right and rv is None:
                merged[k] = None
            else:
                combined = [*(lv or []), *(rv or [])]
                if combined:
                    merged[k] = _dedup_variants(combined)
        return merged

    def inspect_expr_calls(expr: Optional[ast.AST], env: Dict[str, Optional[List[List[str]]]]) -> None:
        if expr is None:
            return
        for sub in _iter_eval_nodes(expr, is_root=False):
            if not isinstance(sub, ast.Call):
                continue
            if isinstance(sub.func, ast.Attribute) and sub.func.attr == "update" and isinstance(sub.func.value, ast.Name):
                name = sub.func.value.id
                if name in env and env[name] is not None:
                    added = eval_keys(
                        ast.Call(func=ast.Name(id="dict", ctx=ast.Load()), args=sub.args, keywords=sub.keywords),
                        env,
                    )
                    if not added:
                        env[name] = None
                    else:
                        env[name] = _dedup_variants(
                            [list(dict.fromkeys([*base, *ext])) for base in (env[name] or []) for ext in added]
                        )
            elif _get_dotted_name(sub.func).split(".")[-1] == "add_excel_col":
                snapshots = eval_keys(_arg(sub, "add_col", 1), env)
                if snapshots:
                    for snap in snapshots:
                        results.append((sub.lineno, list(snap)))

    def bind_target(target: ast.AST, value_node: Optional[ast.AST], env: Dict[str, Optional[List[List[str]]]]) -> None:
        if isinstance(target, ast.Name):
            evaluated = eval_keys(value_node, env)
            env[target.id] = evaluated
        elif isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
            name = target.value.id
            key = _unwrap_slice(target.slice)
            if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                env[name] = None
            elif name in env and env[name] is not None:
                k_str = key.value
                env[name] = [list(dict.fromkeys([*v, k_str])) for v in (env[name] or [])]

    def walk_stmts(stmts: List[ast.stmt], env: Dict[str, Optional[List[List[str]]]]) -> Dict[str, Optional[List[List[str]]]]:
        curr = env
        for stmt in stmts:
            if _is_isolated_subscope(stmt):
                continue
            if isinstance(stmt, ast.Assign):
                inspect_expr_calls(stmt.value, curr)
                for tgt in stmt.targets:
                    inspect_expr_calls(tgt, curr)
                    bind_target(tgt, stmt.value, curr)
            elif isinstance(stmt, ast.AnnAssign):
                inspect_expr_calls(stmt.value, curr)
                if stmt.value is not None:
                    bind_target(stmt.target, stmt.value, curr)
            elif isinstance(stmt, ast.AugAssign):
                inspect_expr_calls(stmt.value, curr)
                if isinstance(stmt.target, ast.Name) and isinstance(stmt.op, ast.BitOr):
                    curr[stmt.target.id] = eval_keys(
                        ast.BinOp(left=ast.Name(id=stmt.target.id, ctx=ast.Load()), op=ast.BitOr(), right=stmt.value),
                        curr,
                    )
                elif isinstance(stmt.target, ast.Name):
                    curr[stmt.target.id] = None
            elif isinstance(stmt, ast.If):
                inspect_expr_calls(stmt.test, curr)
                body_env = walk_stmts(stmt.body, clone_env(curr))
                else_env = walk_stmts(stmt.orelse, clone_env(curr)) if stmt.orelse else clone_env(curr)
                body_exits = _block_always_exits(stmt.body)
                else_exits = _block_always_exits(stmt.orelse) if stmt.orelse else False
                if body_exits and not else_exits:
                    curr = else_env
                elif else_exits and not body_exits:
                    curr = body_env
                elif not body_exits and not else_exits:
                    curr = merge_envs(body_env, else_env)
            elif isinstance(stmt, (ast.For, ast.AsyncFor)):
                inspect_expr_calls(stmt.iter, curr)
                loop_env = walk_stmts(stmt.body, clone_env(curr))
                if not _block_always_exits(stmt.body):
                    curr = merge_envs(curr, loop_env)
                if stmt.orelse:
                    curr = merge_envs(curr, walk_stmts(stmt.orelse, clone_env(curr)))
            elif isinstance(stmt, ast.While):
                inspect_expr_calls(stmt.test, curr)
                loop_env = walk_stmts(stmt.body, clone_env(curr))
                if not _block_always_exits(stmt.body):
                    curr = merge_envs(curr, loop_env)
                if stmt.orelse:
                    curr = merge_envs(curr, walk_stmts(stmt.orelse, clone_env(curr)))
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                for item in stmt.items:
                    inspect_expr_calls(item.context_expr, curr)
                curr = walk_stmts(stmt.body, curr)
            elif isinstance(stmt, ast.Try):
                try_env = walk_stmts(stmt.body, clone_env(curr))
                merged_try = try_env if not _block_always_exits(stmt.body) else clone_env(curr)
                for handler in stmt.handlers:
                    h_env = walk_stmts(handler.body, clone_env(try_env))
                    if not _block_always_exits(handler.body):
                        merged_try = merge_envs(merged_try, h_env)
                if stmt.orelse:
                    merged_try = walk_stmts(stmt.orelse, merged_try)
                if stmt.finalbody:
                    merged_try = walk_stmts(stmt.finalbody, merged_try)
                curr = merged_try
            else:
                for child in ast.iter_child_nodes(stmt):
                    inspect_expr_calls(child, curr)
        return curr

    module_env: Dict[str, Optional[List[List[str]]]] = {}
    for top_stmt in tree.body:
        if isinstance(top_stmt, ast.Assign):
            val = eval_keys(top_stmt.value, module_env)
            if val:
                for tgt in top_stmt.targets:
                    if isinstance(tgt, ast.Name):
                        module_env[tgt.id] = val
        elif isinstance(top_stmt, ast.AnnAssign) and top_stmt.value is not None and isinstance(top_stmt.target, ast.Name):
            val = eval_keys(top_stmt.value, module_env)
            if val:
                module_env[top_stmt.target.id] = val

    for fn in tree.body:
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            walk_stmts(fn.body, clone_env(module_env))
    return results


def _is_link(path: Path) -> bool:
    # Windows 3.8+ 的 junction 未必被 is_symlink 识别。
    return path.is_symlink() or (
        os.name == "nt" and path.exists()
        and bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)
    )


def _init_has_substantive_code(init_py: Path) -> bool:
    """判断 `__init__.py` 是否包含实质代码（排除 0 字节或纯注释/pass 空壳）。"""
    try:
        if not init_py.is_file() or _is_link(init_py) or init_py.stat().st_size == 0:
            return False
        text = init_py.read_text(encoding="utf-8-sig", errors="ignore").strip()
        if not text:
            return False
        tree = ast.parse(text)
    except (OSError, SyntaxError, ValueError):
        return False
    for stmt in tree.body:
        if isinstance(stmt, ast.Pass) or (
            isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
        ):
            continue
        return True
    return False


def _init_exports_symbol(init_py: Path, symbol: str) -> bool:
    """检查包 `__init__.py` 是否定义或重导出了目标符号（或含通配重导出/动态 __getattr__）。"""
    try:
        if not init_py.is_file() or _is_link(init_py) or init_py.stat().st_size == 0:
            return False
        tree = ast.parse(init_py.read_text(encoding="utf-8-sig", errors="ignore"))
    except (OSError, SyntaxError, ValueError):
        return False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in (symbol, "__getattr__"):
                return True
        elif isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == symbol:
                    return True
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == symbol:
            return True
        elif isinstance(node, ast.Import):
            if any((a.asname or a.name.split(".")[0]) == symbol for a in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            if any(a.name == "*" or (a.asname or a.name) == symbol for a in node.names):
                return True
    return False


def _installed_pack(path: Path) -> bool:
    """判断目录是否为已落盘的有效指令集包（排除仅含空 `__init__.py` / `_lib.py` 的残缺空壳）。"""
    if not path.is_dir() or _is_link(path):
        return False
    try:
        for p in path.rglob("*.py"):
            if _is_link(p) or not p.is_file():
                continue
            rel_parts = p.relative_to(path).parts
            if any(_is_link(path.joinpath(*rel_parts[:idx])) for idx in range(1, len(rel_parts))):
                continue
            if p.name not in _EMPTY_PACK_SHELL_FILES:
                return True
            if p.name == "__init__.py" and _init_has_substantive_code(p):
                return True
    except OSError:
        return False
    return False


def _pack_root_name(spec: str) -> str:
    """从导入规格（`a123.mod` 或 `a123.:Mod`）提取顶层 `a<digits>` 包目录名。"""
    return spec.partition(".:")[0].partition(".")[0]


def _pack_imports(tree: ast.AST) -> Set[str]:
    """提取所有 `a<digits>` 绝对导入规格（区分 `import pkg.mod` 与 `from pkg import sym`）。"""
    specs: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _PACK_NAME_RE.match(alias.name):
                    specs.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            if not _PACK_NAME_RE.match(node.module):
                continue
            specs.add(node.module)
            for alias in node.names:
                if alias.name and alias.name != "*":
                    specs.add(f"{node.module}.:{alias.name}")
    return specs


def _missing_pack_module(pack: Path, spec: str) -> Optional[str]:
    """校验导入规格在本地 `pack` 中是否就绪；若缺失则返回规范化的缺失模块名，就绪返回 `None`。"""
    if ".:" not in spec:
        parts = spec.split(".")[1:]
        if not parts:
            return None if _installed_pack(pack) else spec
        target = pack.joinpath(*parts)
        py_file = target.with_suffix(".py")
        if (py_file.is_file() and not _is_link(py_file)) or _installed_pack(target):
            return None
        return spec

    base, _, sym = spec.partition(".:")
    parts = base.split(".")[1:]
    if not _installed_pack(pack):
        return base if parts else f"{base}.{sym}"
    if parts:
        base_py = pack.joinpath(*parts).with_suffix(".py")
        if base_py.is_file() and not _is_link(base_py):
            # `from pkg.mod_file import func_or_var`：父级已是存在的 .py 模块文件
            return None
    base_dir = pack.joinpath(*parts) if parts else pack
    if not base_dir.is_dir() or _is_link(base_dir):
        return base if parts else f"{base}.{sym}"
    sub_py = base_dir / f"{sym}.py"
    sub_dir = base_dir / sym
    if (sub_py.is_file() and not _is_link(sub_py)) or _installed_pack(sub_dir):
        return None
    if _init_exports_symbol(base_dir / "__init__.py", sym):
        return None
    return f"{base}.{sym}"


def _pack_has_module(pack: Path, dotted: str) -> bool:
    return _missing_pack_module(pack, dotted) is None


def _load_tool_entries(raw: bytes) -> Dict[str, Dict[str, Any]]:
    items = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(items, list):
        raise ValueError("_tools.json 须为数组")
    entries: Dict[str, Dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict) or not re.fullmatch(r"a?[0-9]+", str(item.get("id", ""))):
            raise ValueError("_tools.json 含无效指令集记录，已停止写入")
        pid = str(item["id"]).lstrip("a")
        if pid in entries:
            raise ValueError(f"_tools.json 重复登记 a{pid}，已停止写入")
        normalized = dict(item)
        normalized["id"] = pid
        entries[pid] = normalized
    return entries
