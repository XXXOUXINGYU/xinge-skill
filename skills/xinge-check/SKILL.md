---
name: xinge-check
description: >-
  信鸽 Xinge 投产前只读静态审查，检查单个 Python 子流程或整个信鸽应用的挂载、签名、幂等、丢数风险和客户端门禁。适用于 /xinge-check、信鸽上线检查、检查 start_execute.py。影刀源流程审查和普通 Python 评审不使用本入口。
---

# 信鸽投产前检查

默认只读。给出阻断结论、风险证据和最小修复建议。无明确修复指令，不改业务代码、配置、调度或公共包，不运行 `--init-scaffold`、`--ensure-packs`，不清理用户文件，不执行项目、登录、抓包、导出或入库。用户指定单文件、范围、只看不改时遵守原范围。

`<CORE_DIR>` 是本文件所在目录的同级 `xinge-rpa` 绝对路径。宿主未给路径时依次检查本项目 `skills/`、`.agents/skills/`、当前客户端技能目录、`~/.agents/skills/`。选同一套安装，核对 `scripts/`、`references/`、`templates/`，缺失时提示整套安装，勿拼用不同版本。命令中替换尖括号占位符。

## 1. 确定检查对象

接收应用目录、具体 `.py` 或可定位的名称。只有简称时用以下命令，用户给出限定根目录则加 `--root "<信鸽根目录>"`。唯一命中直接检查。多候选仅列名称、版本和路径，请用户选定。无有效定位才问“请提供要检查的信鸽应用目录或子流程路径”。不遍历无关目录。

```powershell
python -B "<CORE_DIR>/scripts/inspect_xinge_env.py" --find "<关键词>"
```

## 2. 选择校验命令

| 用户目标 | 检查组合 |
| --- | --- |
| 全应用、上线前审计 | `project`。默认保留旧流兼容档，历史 `*_temp.py` 仍严检并报告残留。 |
| 刚新建、迁移或明确指定本次变更的业务流 | 对每个新流用 `file`，再用 `project --strict-files` 指定这些正式文件。不要猜测旧流的新旧状态。 |
| 单文件 | `file`。若需核实挂载且同目录有 `start_execute.py`，再跑项目模式。明确“只看该文件”或仅临时草稿时不扩大检查范围。 |
| 调度或框架入口 | 全链路优先 `project`，单文件模式仅执行对应框架专项检查。 |

```powershell
python -B "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<子流程.py>" --json
python -B "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<应用目录>" --json
python -B "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<应用目录>" --strict-files "flow_a.py,flow_b.py" --json
```

以上是三种用法，按任务选择。`--strict-files` 接受应用根目录内已存在的业务文件名或绝对路径，可重复传参。空项、未知文件、框架文件或越界路径必须先处理，不能删除参数降档求绿。普通 `project` 与严格 `project` 无需重复运行，除非比较基线。

## 3. 先判断结果是否可用

- 保留输出、退出码、检查目标和模式。用 `requested_strict_files` 核对请求清单，若有 `INVALID_STRICT_FILE`，严格范围未完整生效。退出码 `0` 表示无本地 ERROR，可能仍有警告。`1` 可能是诊断阻断，也可能是输入错误。先确认 JSON 完整且对应指定目标。非预期退出、只有 stderr、读盘或语法错误、脚本缺失时列为未完成或覆盖不全。
- 从 `passed`、`error_count`、`warn_count`、`diagnostics` 报告本地结果，另外列 `client_review_gate.predicted_pass` 及 `critical_gate_codes`。存量兼容档可出现零错误但预判失败，核对 `review_warning_codes`。这是按仓库内 v1.0.30 规则做的静态预判，客户端实际审查和运行需另验。
- 有阻断、未解决的导入、必需的登录或签名占位、未完成挂载时明确影响。发现 `SCAFFOLD_LOGIN_PLACEHOLDER` 要明确登录固定失败，暂不可投产。不要把“脚本运行成功”“无 ERROR”“客户端预计通过”和“已投产验证”混为一谈。没有检查的维度标为未核实。
- 以脚本诊断定位。必要时只读相关调用点、定义和上下文，复核真实风险。禁止为解释错误翻阅 `<CORE_DIR>/scripts/*.py`、整套业务工程或 `a*` 包源码。遇签名差异可用只读探针核对目标版本，按需查 [信鸽约定](../xinge-rpa/references/xinge-conventions.md) 和 [API 目录](../xinge-rpa/references/zbot-and-packs-api.md)。

## 4. 按影响复核

| 风险 | 核实证据 |
| --- | --- |
| 启动即失败 | 导入与实际模块位置、包目录和 `_tools.json` 登记、编码、顶层调用、调试桩、SDK 拼写。离线源码缺包和已注册应用缺包分别报告。 |
| 调度错配或重复入库 | `main.py` → `start_execute.py` → 真实入口。按具体形参与关键字核对 5/6/7/9/11 参等变体。检查同层重复 KEY、分支作用域、布尔返回、调度和分日两层 sign。失败通知不能代替成功回写。 |
| 漏数或错列 | 分天、区间、昨日累计快照、日周月的边界及去重键。日周月各自落盘、同表固定列序、日期类型在业务列。核对首 Sheet、表头与 `add_col` 重名、展示精度、补列双返回、任务归属、轮询上限和下载内容。 |
| 风格与运行隐患 | 只对明确的新文件执行完整单函数风格约束。核对日志脱敏与截断、异常处理、页面和文件清理、调试或临时文件残留。不要用强制宽表、硬编码单平台参数或取消幂等修复告警。 |

## 5. 报告

最终回复严格按以下固定板块与 `1. 2. 3.` 编号短句输出，禁止铺陈大段排查过程：

```text
检查结论：
1. 检查范围：<应用目录或文件>（模式：<file / project / strict-files 列表>）
2. 校验结果：<E> ERROR / <W> WARN，客户端门禁预判：<通过 / 不通过>（附关键门禁码）
3. 投产判定：<静态通过待真机验证 / 存在阻断不可投产（点明首要阻断）>

问题清单：（零问题写“1. 无静态告警”，双模式同源问题合并计一次）
1. [<级别>] <规则码>（<文件:行号>）：<一句话影响> -> 修复：<最小改法>

待完成：
1. <未覆盖的运行前提或人工待办，如登录占位、后台 config.应用流程、info.otherData / dsId、IDE 刷新与真机实跑>
```

无对比基线时不猜测新增与历史归属；隐藏凭据和真实账号。只有用户授权修复才进入编辑，改后按原范围复检，涉及新业务流再加严格项目复检。
