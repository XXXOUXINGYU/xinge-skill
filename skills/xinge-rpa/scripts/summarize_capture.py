#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量对照已保存的报文体。只读本地文件，不访问网络，请求展示脱敏短值预览，响应仅输出结构与数值格式线索。"""

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# 精准匹配明确敏感凭据键，不误杀 session_count、sessions、token_usage 等普通业务统计字段。
_SENSITIVE = re.compile(
    r"(?i)(?:^|[_.-])(?:cookie|cookies|authorization|passwd|password|secret|"
    r"csrf(?:[_-]?token)?|xsrf(?:[_-]?token)?|"
    r"access[_-]?token|refresh[_-]?token|id[_-]?token|auth[_-]?token|bearer[_-]?token|jwt|"
    r"api[_-]?key|private[_-]?key|app[_-]?secret|client[_-]?secret|"
    r"session[_-]?id|session[_-]?key|jsessionid|phpsessid)(?:$|[_.-])|"
    r"^(?:token|sign|signature|auth|credential|credentials|session)$|"
    r"密钥|密码|凭据|令牌"
)
# 允许中文与常见报表列名符号（括号、百分号、斜杠、冒号、波浪号、加减点等）。
_FIELD = re.compile(r"^[\w()（）%/／:：~+_.\- ]{1,96}$")
_NAME_PART = re.compile(r"^[\w()（）.\- ]{1,96}$")
_RE_LONG_DIGITS = re.compile(r"\d{7,}")
_RE_HEX24 = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{24,}(?![0-9a-fA-F])")

_RE_BEARER = re.compile(r"(?i)\bBearer\s+\S+")
_RE_COOKIE_VAL = re.compile(
    r"(?i)(?:^|;\s*)(?:cookie|sessionid|jsessionid|phpsessid|token|access_token|refresh_token|csrf|xsrf)\s*=|"
    r"(?:^|;\s*)[A-Za-z0-9_.-]{2,32}=[^;\s]{3,};\s*[A-Za-z0-9_.-]{2,32}="
)
_RE_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_RE_IDCARD = re.compile(
    r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)"
)
_RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_RE_PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*KEY-----")
_RE_HIGH_ENTROPY = re.compile(r"^[A-Za-z0-9+/=._~-]{37,}$")
_RE_URL_SENSITIVE = re.compile(r"(?i)[?&](?:token|access_token|auth|signature|sign|x-amz-signature|ossaccesskeyid|q-signature)=")

_RE_PERCENT = re.compile(r"^[+-]?\d+(?:\.\d+)?%$")
_RE_DATE = re.compile(
    r"^(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?|"
    r"(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]))$"
)
_RE_NUMERIC = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?)$")

_KINDS = {".network-request": "request", ".network-response": "response", ".json": "json"}
_MAX_PATHS = 20000
_MAX_PREVIEW_LEN = 32


def _classify_key(key):
    if _SENSITIVE.search(key):
        return "sensitive", "[redacted]"
    if _RE_HEX24.search(key):
        return "hex", "[<hex>]"
    if _RE_LONG_DIGITS.search(key):
        return "id", "<id>"
    if _FIELD.fullmatch(key):
        return "normal", key
    return "other", "[<key>]"


def _is_safe_name_part(part):
    if not part or part in (".", "..") or len(part) > 96:
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in part):
        return False
    if not _NAME_PART.fullmatch(part):
        return False
    if _SENSITIVE.search(part):
        return False
    if _RE_PHONE.search(part) or _RE_IDCARD.search(part) or _RE_HEX24.search(part):
        return False
    return True


def _is_sensitive_str(text):
    if _RE_BEARER.search(text) or _RE_COOKIE_VAL.search(text) or _RE_PRIVATE_KEY.search(text):
        return True
    if _RE_PHONE.search(text) or _RE_IDCARD.search(text) or _RE_EMAIL.search(text):
        return True
    if text.startswith(("http://", "https://")):
        return bool(_RE_URL_SENSITIVE.search(text))
    if len(text) > 36 and not re.search(r"[\s\u4e00-\u9fff]", text) and _RE_HIGH_ENTROPY.fullmatch(text):
        return True
    return False


def _sanitize_request_preview(value):
    """对请求体标量参数做脱敏短值预览，字符串截断 <= 32 字符。"""
    if value is None or isinstance(value, bool):
        return value, False
    if isinstance(value, int):
        if 13000000000 <= value <= 19999999999:
            return "[redacted]", True
        return value, False
    if isinstance(value, float):
        return value, False
    if isinstance(value, str):
        if _is_sensitive_str(value):
            return "[redacted]", True
        if len(value) > _MAX_PREVIEW_LEN:
            return value[: _MAX_PREVIEW_LEN - 1] + "…", False
        return value, False
    if isinstance(value, dict):
        return f"<object({len(value)})>", False
    if isinstance(value, list):
        return f"<array({len(value)})>", False
    return str(value)[:_MAX_PREVIEW_LEN], False


def _format_hint(value):
    """仅返回响应值的数值/格式形态标签，绝不回显普通自由文本原文。"""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "number(int)"
    if isinstance(value, float):
        if 0 < abs(value) < 1:
            return "number(ratio_or_float)"
        return "number(float)"
    if isinstance(value, str):
        s = value.strip()
        if _RE_PERCENT.fullmatch(s):
            return "str(percent)"
        if _RE_DATE.fullmatch(s):
            return "str(date)"
        if _RE_NUMERIC.fullmatch(s):
            return "str(numeric)"
        return "str"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    return "str"


def _read_body(path):
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("超过 32 MiB，请缩小样本")
    text = path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError("空响应或无请求体")
    if text.startswith(("{", "[")):
        return json.loads(text)
    if path.suffix == ".network-request" and re.match(r"^[^&=\s]+=", text):
        pairs = parse_qsl(text, keep_blank_values=True, strict_parsing=False, max_num_fields=10000)
        if not pairs:
            raise ValueError("仅处理 UTF-8 JSON 对象、数组或表单请求，未解析其他格式")
        body = {}
        for k, v in pairs:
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
    """请求按完整结构比对并输出脱敏短值，响应只抽取前两行结构与数值格式线索；shape 按浅层优先配额。"""
    values = {}
    nodes = []
    array_nodes = []
    clipped = False
    masked_keys = False
    masked_values = False
    order = 0

    def next_order():
        nonlocal order
        order += 1
        return order

    def walk(value, path, depth):
        nonlocal clipped, masked_keys, masked_values
        if len(values) >= _MAX_PATHS or depth > 32:
            clipped = True
            return
        kind = _kind(value)
        is_scalar = not isinstance(value, (dict, list))
        if is_response:
            hint_or_preview = _format_hint(value) if is_scalar else f"<{kind}({len(value)})>"
        else:
            hint_or_preview, val_masked = _sanitize_request_preview(value)
            if val_masked:
                masked_values = True
        nodes.append((depth, next_order(), path, kind, hint_or_preview, is_scalar))
        values[path] = (kind, len(value) if isinstance(value, (dict, list)) else value, hint_or_preview)

        if isinstance(value, dict):
            dyn_counts = {"id": 0, "hex": 0, "other": 0}
            for k, v in value.items():
                cls, name = _classify_key(k)
                if cls == "sensitive":
                    masked_keys = True
                    red_path = path + '["[redacted]"]'
                    if red_path not in values and len(values) < _MAX_PATHS:
                        nodes.append((depth + 1, next_order(), red_path, "[redacted]", "[redacted]", True))
                        values[red_path] = ("[redacted]", None, "[redacted]")
                    continue
                if cls in ("id", "hex", "other"):
                    masked_keys = True
                    dyn_counts[cls] += 1
                    idx = dyn_counts[cls]
                    if is_response and idx > 2:
                        continue
                    if cls == "id":
                        seg = ".<id>" if idx == 1 else f".<id#{idx}>"
                    elif cls == "hex":
                        seg = "[<hex>]" if idx == 1 else f"[<hex#{idx}>]"
                    else:
                        seg = "[<key>]" if idx == 1 else f"[<key#{idx}>]"
                    walk(v, path + seg, depth + 1)
                    continue
                # 带点、空格或括号的实际字段用括号表示，避免与同名嵌套路径相互覆盖。
                segment = "." + name if name.isidentifier() else "[" + json.dumps(name, ensure_ascii=False) + "]"
                walk(v, path + segment, depth + 1)
        elif isinstance(value, list):
            sample_rows = []
            for row in value[:2]:
                if isinstance(row, dict):
                    row_summary = {}
                    dyn_row = {"id": 0, "hex": 0, "other": 0}
                    for rk, rv in row.items():
                        if len(row_summary) >= limit:
                            break
                        rcls, rname = _classify_key(rk)
                        if rcls == "sensitive":
                            masked_keys = True
                            continue
                        if rcls in ("id", "hex", "other"):
                            masked_keys = True
                            dyn_row[rcls] += 1
                            ridx = dyn_row[rcls]
                            label = rname if ridx == 1 else f"{rname}#{ridx}"
                            row_summary[label] = _format_hint(rv) if is_response else _kind(rv)
                        else:
                            row_summary[rname] = _format_hint(rv) if is_response else _kind(rv)
                    sample_rows.append(row_summary)
                else:
                    sample_rows.append(_format_hint(row) if is_response else _kind(row))
            array_nodes.append((depth, next_order(), path, {"count": len(value), "sample_rows": sample_rows}))
            for i, item in enumerate(value[:2] if is_response else value):
                if len(values) >= _MAX_PATHS:
                    clipped = True
                    break
                walk(item, f"{path}[{i}]", depth + 1)

    walk(body, "$", 0)

    # 按层级由浅到深（同层保持原始字段顺序）分配 limit 配额，避免前部大数组挤掉顶层关键参数。
    nodes.sort(key=lambda item: (item[0], item[1]))
    shape = {}
    sample_values = {}
    field_formats = {}
    for _, _, p, k, extra, is_scalar in nodes[:limit]:
        shape[p] = k
        if is_scalar and k != "[redacted]":
            if is_response:
                field_formats[p] = extra
            else:
                sample_values[p] = extra

    array_nodes.sort(key=lambda item: (item[0], item[1]))
    arrays = {p: info for _, _, p, info in array_nodes[:limit]}

    result = {
        "shape": shape,
        "arrays": arrays,
        "display_truncated": len(shape) < len(values),
        "analysis_truncated": clipped,
        "masked_keys": masked_keys,
        "masked_values": masked_values,
        "response_sample_only": is_response,
    }
    if is_response:
        result["field_formats"] = field_formats
    else:
        result["sample_values"] = sample_values
    return result, values


def _diff(baseline, now, limit):
    def _cmp_key(entry):
        return None if entry is None else (entry[0], entry[1])

    changed = sorted(p for p in set(baseline) | set(now) if _cmp_key(baseline.get(p)) != _cmp_key(now.get(p)))
    shown = changed[:limit]
    changes = [
        {
            "path": p,
            "before": baseline[p][2] if p in baseline else "<missing>",
            "after": now[p][2] if p in now else "<missing>",
        }
        for p in shown
    ]
    return {
        "changed_count": len(changed),
        "changed_paths": shown,
        "changes": changes,
        "truncated": len(changed) > limit,
    }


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
        if not _is_safe_name_part(name) or not _is_safe_name_part(period):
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
                        print(f"对比 {info['compared_with']}，变化 {delta['changed_count']} 处")
                        for ch in delta.get("changes", []):
                            b_txt = json.dumps(ch["before"], ensure_ascii=False)
                            a_txt = json.dumps(ch["after"], ensure_ascii=False)
                            print(f"  {ch['path']}: {b_txt} -> {a_txt}")
                        if delta["truncated"]:
                            print("仅展示部分变化路径")
                    else:
                        if kind == "response":
                            fmt_map = info.get("field_formats", {})
                            print(" ".join(f"{p}={fmt_map.get(p, t)}" for p, t in info["shape"].items()))
                        else:
                            val_map = info.get("sample_values", {})
                            parts = []
                            for p, t in info["shape"].items():
                                if p in val_map:
                                    parts.append(f"{p}={t}({json.dumps(val_map[p], ensure_ascii=False)})")
                                else:
                                    parts.append(f"{p}={t}")
                            print(" ".join(parts))
                    for path, array in info["arrays"].items():
                        print(path, array["count"], "项，前两项结构", json.dumps(array["sample_rows"], ensure_ascii=False))
                    if info["masked_keys"] or info.get("masked_values"):
                        print("已隐藏部分敏感键或值，差异未覆盖隐藏项")
                    if info["display_truncated"]:
                        print("仅展示部分字段，核实原始报文后再开发")
        for item in result["unpaired"]:
            print("仅单侧报文", item["component"], item["period"], "未见", item["missing"])
        for issue in result["issues"]:
            print("未完整解析", issue["file"], issue["reason"])
    return 2 if result["issues"] else 0


if __name__ == "__main__":
    sys.exit(main())
