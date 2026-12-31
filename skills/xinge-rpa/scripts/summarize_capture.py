#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量对照已保存的报文体。只读本地文件，不访问网络，不输出原始参数值或响应行。"""

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# 仅跳过明确敏感的键，不把业务字段名中的普通 date、id 等词吞掉。
_SENSITIVE = re.compile(
    r"(?i)cookie|authorization|token|password|passwd|secret|signature|session|csrf|"
    r"api[_-]?key|private[_-]?key|^sign$|密钥|密码|凭据|令牌"
)
_FIELD = re.compile(r"^[\w .-]{1,64}$")
_KINDS = {".network-request": "request", ".network-response": "response", ".json": "json"}
_MAX_PATHS = 20000


def _key(key):
    if _SENSITIVE.search(key):
        return "[redacted]"
    if not _FIELD.fullmatch(key) or re.search(r"\d{7,}|[0-9a-fA-F]{24,}", key):
        return "[key]"
    return key


def _read_body(path):
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("超过 32 MiB，请缩小样本")
    text = path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError("空响应或无请求体")
    if text.startswith(("{", "[")):
        return json.loads(text)
    if path.suffix == ".network-request" and re.match(r"^[^&=\s]+=", text):
        body = {}
        for k, v in parse_qsl(text, keep_blank_values=True, strict_parsing=True, max_num_fields=10000):
            if v.startswith(("{", "[")):
                try:
                    v = json.loads(v)
                except ValueError:
                    pass
            body.setdefault(k, []).append(v)
        return {k: vs[0] if len(vs) == 1 else vs for k, vs in body.items()}
    raise ValueError("仅处理 UTF-8 JSON 对象、数组或表单请求，未解析其他格式")


def _kind(value):
    if value is None:
        return "null"
    return {str: "str", bool: "bool", float: "number", int: "number", dict: "object", list: "array"}[type(value)]


def _summarize(body, is_response, limit):
    """请求按完整数组下标比对，响应只抽取前两行结构，绝不将值放进摘要。"""
    shape, values, arrays = {}, {}, {}
    clipped = False
    masked = False

    def walk(value, path, depth):
        nonlocal clipped, masked
        if len(values) >= _MAX_PATHS or depth > 32:
            clipped = True
            return
        kind = _kind(value)
        if len(shape) < limit:
            shape[path] = kind
        values[path] = (kind, len(value) if isinstance(value, (dict, list)) else value)
        if isinstance(value, dict):
            for k, v in value.items():
                name = _key(k)
                if name in ("[redacted]", "[key]"):
                    masked = True
                    continue
                # 带点或空格的实际字段用括号表示，避免与同名嵌套路径相互覆盖。
                segment = "." + name if name.isidentifier() else "[" + json.dumps(name, ensure_ascii=False) + "]"
                walk(v, path + segment, depth + 1)
        elif isinstance(value, list):
            if len(arrays) < limit:
                arrays[path] = {"count": len(value), "sample_rows": [
                    {_key(k): _kind(v) for k, v in list(row.items())[:limit] if not _key(k).startswith("[")}
                    if isinstance(row, dict) else _kind(row) for row in value[:2]
                ]}
            for i, item in enumerate(value[:2] if is_response else value):
                if len(values) >= _MAX_PATHS:
                    clipped = True
                    break
                walk(item, f"{path}[{i}]", depth + 1)

    walk(body, "$", 0)
    result = {"shape": shape, "arrays": arrays, "display_truncated": len(shape) < len(values),
              "analysis_truncated": clipped, "masked_keys": masked, "response_sample_only": is_response}
    return result, values


def _diff(baseline, now, limit):
    changed = sorted(p for p in set(baseline) | set(now) if baseline.get(p) != now.get(p))
    return {"changed_count": len(changed), "changed_paths": changed[:limit], "truncated": len(changed) > limit}


def summarize(directory, limit=32):
    """相同组件的多个周期以首份请求为基准，文件名为 组件__周期.network-request。"""
    folder = Path(directory).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError("找不到指定报文目录")
    groups, baselines, problems = {}, {}, []
    for file in sorted(folder.iterdir(), key=lambda f: f.name):
        if file.suffix not in _KINDS or not file.is_file() or file.is_symlink() or file.resolve().parent != folder:
            continue
        kind = _KINDS[file.suffix]
        name, _, period = file.stem.partition("__")
        period = period or "default"
        if not name or _key(name) != name or _key(period) != period:
            problems.append({"file": "[未显示文件名]", "reason": "请使用不含敏感信息的简短组件和周期名"})
            continue
        try:
            body = _read_body(file)
            summary, values = _summarize(body, kind == "response", limit)
        except (ValueError, OSError, RecursionError) as exc:
            reason = "非 UTF-8 文本或无效 JSON/表单，需核实原文件"
            if type(exc) is ValueError and str(exc).startswith(("超过", "仅处理", "空响应")):
                reason = str(exc)
            problems.append({"file": file.name, "reason": reason})
            continue
        record = groups.setdefault(name, {}).setdefault(period, {})
        if kind in record:
            problems.append({"file": file.name, "reason": "组件和周期别名重复"})
            continue
        record[kind] = summary
        if kind != "response":
            ref_period, ref_values = baselines.setdefault((name, kind), (period, values))
            if ref_period != period:
                summary["compared_with"] = ref_period
                summary["diff"] = _diff(ref_values, values, limit)
        if summary["analysis_truncated"]:
            problems.append({"file": file.name, "reason": "结构过深或过长，差异仅覆盖已分析的部分"})
    if not groups and not problems:
        raise ValueError("目录顶层没有可读的 .network-request、.network-response 或 .json 文件")
    # GET、文件下载可能只有单侧报文体。提示未配对项，不武断判为抓取失败。
    unpaired = [
        {"component": name, "period": period, "missing": "response" if "request" in pair else "request"}
        for name, periods in groups.items() for period, pair in periods.items()
        if ("request" in pair) != ("response" in pair)
    ]
    return {"components": groups, "unpaired": unpaired, "issues": problems}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, help="本次临时报文体目录，仅查看顶层。按 组件__周期.network-request 命名")
    parser.add_argument("--limit", type=int, default=32, help="每组摘要的字段、数组和变化路径展示上限（默认 32）")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON")
    args = parser.parse_args()
    if not 1 <= args.limit <= 500:
        parser.error("--limit 需在 1 到 500 之间")
    try:
        result = summarize(args.dir, args.limit)
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        for name, periods in result["components"].items():
            for period, entries in periods.items():
                for kind, info in entries.items():
                    print(f"## {name} / {period} / {kind}")
                    if "diff" in info:
                        delta = info["diff"]
                        print(f"对比 {info['compared_with']}，变化 {delta['changed_count']} 处", *delta["changed_paths"])
                        if delta["truncated"]:
                            print("仅展示部分变化路径")
                    else:
                        print(" ".join(f"{p}={t}" for p, t in info["shape"].items()))
                    for path, array in info["arrays"].items():
                        print(path, array["count"], "项，前两项结构", json.dumps(array["sample_rows"], ensure_ascii=False))
                    if info["masked_keys"]:
                        print("已隐藏部分键，差异未覆盖隐藏项")
                    if info["display_truncated"]:
                        print("仅展示部分字段，核实原始报文后再开发")
        for item in result["unpaired"]:
            print("仅单侧报文", item["component"], item["period"], "未见", item["missing"])
        for issue in result["issues"]:
            print("未完整解析", issue["file"], issue["reason"])
    return 2 if result["issues"] else 0


if __name__ == "__main__":
    sys.exit(main())
