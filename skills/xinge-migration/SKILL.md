---
name: xinge-migration
description: >-
  把影刀 ShadowBot 的 processN.py、中文子流程或嵌套流程迁移到信鸽 Xinge，保留现有业务口径、扩展和加签资源，接入 start_execute.py。用于 /xinge-migration、xinge-migrate、影刀转信鸽。仅查看、排查影刀导出时不自动迁移。
---

# 从影刀迁移到信鸽

以源流程实际行为和用户指定的改动为准。成功标准是同一组输入得到同样的业务范围、字段顺序、文件和状态回写，且新模块能被目标工程调度。不要把现有流程重做成通用抓包示例。

`<CORE_DIR>` 是本文件所在目录的同级 `xinge-rpa` 绝对路径。宿主未给路径时依次检查本项目 `skills/`、`.agents/skills/`、当前客户端技能目录、`~/.agents/skills/`。选同一套安装，核对 `scripts/`、`references/`、`templates/`，缺失时提示整套安装，勿拼用不同版本。命令中替换尖括号占位符。

## 1. 只读定位

需要影刀源文件，或影刀应用加流程名，以及目标信鸽应用目录或目标 `.py`。会话已有的信息不再问。只有简称时先按关键词查找，有路径直接跳过。两个根目录分别指定，切勿混用，未限定可省略 `--root`。

```powershell
python -B "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --find "<应用名或流程关键词>" --root "<影刀根目录>"
python -B "<CORE_DIR>/scripts/inspect_xinge_env.py" --find "<应用或流程关键词>" --root "<信鸽根目录>"
```

- 路径唯一就继续。同名流程分组不同也属于多候选，结合明确的分组、文件名、用户上下文消歧。仍不唯一只列相关候选让用户选，带分组和文件名。禁止默取第一条。只有路径缺失且无关键词时才直接追问。
- 目标正式文件已存在且没有覆盖授权，先说明冲突路径。其他已确定事项直接完成。禁止全盘搜索和盲读业务目录。只读、只分析或要求给代码时遵守指定范围，不顺带落盘。
- 源影刀工程保持原样。只运行下面的 CLI，禁止在业务迁移时通读 `<CORE_DIR>/scripts/*.py` 或 `a*` 包源码。单流程无需反复 `TaskCreate` / `TaskUpdate`。

## 2. 并行提取和探测

前两条二选一，最后一条并行执行。已知有复杂表单、多层转义或长列定义时，提取直接加 `--dump-payloads "<本次独立临时目录>"`。平铺导出与 `xbot_robot/` 均可用。有范围约束时把 `--root` 同步传给信鸽探测和后续装配。

```powershell
python -B "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --file "<processN.py>" --json
python -B "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --project "<影刀应用>" --name "<中文名或准确文件名>" --json
python -B "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<信鸽目标>" --brief
```

`matched=false` 时读取 `candidates`，不要把退出码 1 误当成解析成功。选定后用 `--file`。先以结构化输出建立对应关系，按需定点读脚本标出的源代码，避免把整份 JSON 再贴给模型。报文含凭据时只在授权本地处理，交付前清理本次临时副本。

| 证据 | 决策 |
| --- | --- |
| `upstream_flow_keys`、入口实参、调用处 | 后台中文 KEY 优先取实际传入值。流程标题的“（分天）”等说明不能覆盖真实 KEY。多个真实 KEY 还要按调用场景区分。 |
| `target_flow`、`subflow_calls`、输入输出、步骤 | 沿调用链复核循环、分支、异常重试与 `finally` 出参。发现循环引用或解析异常时追到原调用点，不能当作空步骤。 |
| `custom_module_calls`、`extension_calls`、`local_assets`、`app_resource_files` | 区分应用内子流、扩展指令、魔法指令和共享模块。扩展不一定以 `activity_` 开头。只迁本流程依赖。 |
| `http_requests`、`req_*.json`、`cols_*.json` | 逐请求复核请求方法、来源、参数类型、编码与输出列。报文多时一次 Python 批量核对字段数、顺序、筛选和差异，禁止分几十轮拆包或手抄长数组。 |
| `selectors`、语义提醒、源文件行号 | 标明 UI 定位与 iframe 层级，核对实际输入、点击及等待。不要凭标题猜业务行为。 |

先用 `--brief` 看概览，确定需要精确签名时去掉该参数。目标端看探针输出的前缀、签名、日志、主流 `add_col`、既有工具、包及缺口。最多看一个信鸽兄弟流的相关片段，仅对齐调用、日志、审计列和鉴权。建表与底部调试桩用当前模板，不能把旧桩或旧日期对象带到新代码里。

## 3. 还原语义

按需读 [影刀映射 §1 及命中指令](../xinge-rpa/references/yingdao-to-xinge-mapping.md) 与 [信鸽约定](../xinge-rpa/references/xinge-conventions.md)。公共包精确签名按函数名查 [API 目录](../xinge-rpa/references/zbot-and-packs-api.md)。

1. 同包辅助流、小型 `moduleN.py` 或 `magic_activities/*.py` 单次调用时在 `start` 内按执行顺序展开。还原 `args.get` 默认值、变量作用域、`finally: args['out'] = ...` 和调用端接收顺序。重复逻辑先找既有实现，确需抽取时才用顶层复用函数，不在业务函数里嵌套 `def`。
2. `range_iterator` 包含终点，正步长按 `stop + 1`、负步长按 `stop - 1`。`workflow.test(a, 'in', b)` 转 `b in a`，原有取反也要保留。解开 `lambda`、`sh_str` 时保留求值时机。提取正则未命中可能是空串。
3. 保留请求先后关系、任务 ID 匹配、全部列及缺省值。不要给原业务添加空结果即成功、少拉周期或跳过保存的分支。`send_by_web=True` 对应 `page.httpsend(..., func='httpthissend')`，浏览器直下用 `page.downlaod`。对照模板核实清理、日志和落盘。普通免签接口 0 次重放，已有影刀契约不需要重抓。
4. 日期按分天、区间、昨日累计快照、日周月四类核对。禁读 `GLV_Z['_glv_日期对象']`。快照写明忽略起止日期的依据，传 `uni_ident='是'`。DWM 用周期和实际起止日去重，分别落盘入库。日期类型只写进表体业务列，禁止放入 `add_col`。同一 `file_ident` 固定表头和列序，入库数据只用首个 Sheet。

### 现成加签与资源

- 先用目标项目已验证的入口，核对签名语义、参数和版本，兼容就直接复用。不能仅按函数名判等。
- 目标缺失时从源流程追到实际模块、资源和依赖。可用 Python 包装迁为一份 `<平台前缀>_sign.py` 供应用共享，遵循现有命名。清除影刀启动胶水、调试样例与硬编码凭据。保留算法、入参顺序、编码和签名时机。JS 用文件复制保留原始字节、相对路径和依赖，核对一致性，不读改大体积混淆脚本。已有同名不同内容不得覆盖。
- 对原本使用 `execjs` 的实现，在函数内延迟导入，按源运行时核对 `execjs.get()._tempfile = True`、Node 版本和 `_lib.py`。只在目标无等价实现、源也确实缺失或闭源不可用时，才在对应位置标 `# TODO: 请开发者在此补充 <参数名> 加签逻辑`。注明缺口与影响，不能宣称已可投产。

## 4. 写出、接通、复检

需补骨架或指令集时按缺项运行。脚本只补缺，不手写 `_tools.json`，不改 `a*` 包源码。退出码 2 读 `unresolved_packs`、`unresolved_reasons`，按来源和版本排查。未补齐的导入风险须明示。新骨架登录占位需对接真实登录。

```powershell
python -B "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<应用目录>" --init-scaffold --ensure-packs --json
```

只取一个匹配模板，[文件导出](../xinge-rpa/templates/flow_http_export.py.tpl)、[JSON 写表](../xinge-rpa/templates/flow_json_to_excel.py.tpl) 或 [纯 UI](../xinge-rpa/templates/flow_ui_automation.py.tpl)。直接一次 Write 到正式语义文件，不用临时生成器二次拼接。默认按目标签名单函数顺写，保留全注释调试桩。仅明确暂不挂载且未指定文件名时用 `_migration_temp.py`。

```powershell
python -B "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<迁入模块.py>" --json
python -B "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<应用目录>" --strict-files "<迁入文件名.py>" --json
```

单文件修到 **0 ERROR, 0 WARN**。按约定 §6 在 `start_execute.py` 增量追加导入和调度块，复用真实变量和 KEY；若要求暂缓或有导入阻断则保留原调度并给待接片段。项目复检仅对本次正式流严检，区分历史与新增问题。终端禁调 `zbot.zweb` 或试跑业务。

最终回复严格按以下极简模板输出（严禁罗列接口参数细节、基础包号、装配过程或调试桩保护原理）：

```text
产物：
1. 文件名：<新模块路径>（源：<processN.py>；含复用或迁入的加签资源）
2. 流程挂载：<已接入 start_execute.py（上游 KEY：xxx）/ 未挂载原因>
3. 数据口径：<周期类型，共 N 列（表头列名）>
4. 静态校验：<单文件与工程级结果，未实跑注明未真机运行>

调试：
1. 信鸽 IDE 刷新文件树，取消底部 ### 模式 A 下连续 19 行 # 注释即可单测。

待完成：
1. <登录占位 / 加签 / 依赖缺口，无则省略>
2. <后台 config.应用流程 核对 KEY，核对 info.otherData 与观远 dsId>
3. <待真机核验项>
```
