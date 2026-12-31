"""探测与校验共用的静态规则。仅依赖标准库，不导入用户应用或信鸽 SDK。"""

import ast
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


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


def _scope_nodes(scope: ast.AST):
    """遍历本层语句，嵌套函数、类和仅直接执行的调试块拥有单独的绑定。"""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)) and not _is_main_guard(node):
            stack.extend(ast.iter_child_nodes(node))


def _ordered(scope: ast.AST, kinds: tuple) -> List[ast.AST]:
    return sorted((n for n in _scope_nodes(scope) if isinstance(n, kinds)), key=lambda n: (n.lineno, n.col_offset))


def _extract_add_col_calls_keys(tree: ast.AST) -> List[Tuple[int, List[str]]]:
    """逐调用取字典快照。遇到无法静态展开的动态来源时，不据此推断缺列。"""
    results: List[Tuple[int, List[str]]] = []
    for fn in tree.body:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        known: Dict[str, List[str]] = {}

        def keys(expr):
            if isinstance(expr, ast.Name):
                return known.get(expr.id)
            if isinstance(expr, ast.Call) and _get_dotted_name(expr.func) == "dict":
                items = [(None, arg) for arg in expr.args]
                items.extend((ast.Constant(kw.arg) if kw.arg else None, kw.value) for kw in expr.keywords)
            elif isinstance(expr, ast.Dict):
                items = zip(expr.keys, expr.values)
            else:
                return None
            found = []
            for key, value in items:
                if key is None:
                    expanded = keys(value)
                    if expanded is None:
                        return None
                    found.extend(expanded)
                elif isinstance(key, ast.Constant) and isinstance(key.value, str):
                    found.append(key.value)
                else:
                    return None
            return list(dict.fromkeys(found))

        for step in _ordered(fn, (ast.Assign, ast.Call)):
            if isinstance(step, ast.Assign):
                for target in step.targets:
                    if isinstance(target, ast.Name):
                        value = keys(step.value)
                        if value is None:
                            known.pop(target.id, None)
                        else:
                            known[target.id] = value
                    elif isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
                        name = target.value.id
                        key = _unwrap_slice(target.slice)
                        if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                            known.pop(name, None)
                        elif name in known and key.value not in known[name]:
                            known[name].append(key.value)
            elif isinstance(step.func, ast.Attribute) and step.func.attr == "update":
                name = _get_dotted_name(step.func.value)
                if name in known:
                    added = keys(ast.Call(func=ast.Name(id="dict", ctx=ast.Load()), args=step.args, keywords=step.keywords))
                    if added is None:
                        known.pop(name)
                    else:
                        known[name].extend(k for k in added if k not in known[name])
            elif _get_dotted_name(step.func).split(".")[-1] == "add_excel_col":
                snapshot = keys(_arg(step, "add_col", 1))
                if snapshot is not None:
                    results.append((step.lineno, list(snapshot)))
    return results


def _is_link(path: Path) -> bool:
    # Windows 3.8+ 的 junction 未必被 is_symlink 识别。
    return path.is_symlink() or (
        os.name == "nt" and path.exists()
        and bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)
    )


def _installed_pack(path: Path) -> bool:
    return path.is_dir() and not _is_link(path) and any(
        p.is_file() and not _is_link(p) for p in path.glob("*.py")
    )


def _pack_imports(tree: ast.AST) -> Set[str]:
    """只考虑绝对导入。包内函数、变量名不当成独立模块。"""
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names = [node.module]
        else:
            continue
        modules.update(name for name in names if re.match(r"^a[0-9]{15,}(?:\.|$)", name))
    return modules


def _pack_has_module(pack: Path, dotted: str) -> bool:
    parts = dotted.split(".")[1:]
    if not parts:
        return _installed_pack(pack)
    target = pack.joinpath(*parts)
    return target.with_suffix(".py").is_file() or _installed_pack(target)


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
        entries[pid] = item
    return entries
