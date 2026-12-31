---
name: xinge-create
description: >-
  新建信鸽取数、报表导出、接口转 Excel 或网页操作子流程，初始化信鸽应用骨架。用于 /xinge-create、从已登录 Chrome 抓包开发、按接口报文或现有信鸽流程新增业务。影刀转信鸽用 xinge-migration，仅审计用 xinge-check。
---

# 新建信鸽子流程

目标是交付符合当前工程签名、能从 `start_execute.py` 调度、可在信鸽 IDE 验证的正式模块。先确定用户要哪些数据、哪些店铺和日期、输出给谁使用。已有表结构、字段顺序、文件类型和明确指定的输出范围优先。

`<CORE_DIR>` 是本文件所在目录的同级 `xinge-rpa` 绝对路径。宿主未给路径时依次检查本项目 `skills/`、`.agents/skills/`、当前客户端技能目录、`~/.agents/skills/`。选同一套安装，核对 `scripts/`、`references/`、`templates/`，缺失时提示整套安装，勿拼用不同版本。命令中替换尖括号占位符。

## 1. 定位并一次探测

- 至少需要目标信鸽位置（目录、目标 `.py` 或可定位的应用名）和一项依据（URL/菜单、接口报文、同类流程、明确 UI 步骤）。已有上下文可用。只问缺项，例如“请给目标信鸽应用和报表入口或样例报文”。仅初始化应用时只需目录，不抓包、不生成示例业务。
- 只有简称才查 `--find`。唯一命中继续，多候选列名称、路径和区分信息让用户选。未授权覆盖同名正式文件时仅确认这一点。没有定位信息不扫盘。
- 单流程不反复调用 `TaskCreate` / `TaskUpdate`。可并行做目标只读探测、读取相关模板和手册、记录存量项目诊断。无需再请求确认 KEY、日期、拼表、缺 WPS 或装配方案。

```powershell
python -B "<CORE_DIR>/scripts/inspect_xinge_env.py" --find "<应用或流程关键词>"
python -B "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<目录或目标.py>" --brief
```

探针先看入口和挂载 KEY、前缀、日志、主流 `add_col`、本地工具、推荐加签入口、基础包和 MCP 预检。限定目录时给探测、查找、装配都传同一 `--root "<信鸽根目录>"`。先用 `--brief`，需完整函数签名去掉该参数，需结构化字段用 `--json`。脚本当 CLI 用，不翻 `<CORE_DIR>/scripts/*.py` 或 `a*` 包源码。

兄弟流最多定点读一个，只参考真实签名、日志、审计列、鉴权复用和用户指定的业务契约。**建表和底部调试桩以当前模板为准**，不复制旧桩、旧日期对象或历史缺陷。

## 2. 取得足以写代码的证据

| 已有依据 | 执行方式 |
| --- | --- |
| 需要在线抓包 | 先读 [抓包流程 §1–2](../xinge-rpa/references/browser-capture-workflow.md)。默认只用 `chrome-devtools` MCP 接管已登录 Chrome，先核宿主配置与会话工具。遇 `MCP_MISSING_AUTOCONNECT` 不调 `list_pages`。 |
| 报文、接口说明或现有流程已够用 | 直接推导请求变量和输出映射，标注未在线验证部分。不要额外开浏览器或创造前置查询。 |
| 指定纯 UI 或已证实没有可用数据接口 | 走页面步骤，验证选择器、日期控件、下载和窗口生命周期。抓包工具不可用时不得自行改道。 |

抓包缺 MCP、无法连接、未登录、用户需过验证码、权限或审批受阻时，停在只读阶段，按手册只说明当前卡点和最小恢复动作。无需重复询问已给的授权。配置变更先备份。没有导出按钮时取查询接口，自建表。通过滚动、切页签、切周期触发懒加载，核对页面组件清单与请求覆盖，排除统计上报、预取、旧缓存。

**普通免签接口 0 次 `evaluate_script` / `fetch` 重放**。只有证据指向签名问题才查抓包手册 §3，优先既有实现，再按 R0 / R6 / R5 / R1 验证，最多 4 次，达到 S3 即止。不能把登录失效、越权、429、验证码或风控当作加签问题继续试。

### 多组件一次取全

1. 同一页面拿到请求编号后，同轮并行 `get_network_request`。异步任务取首次提交和最终成功包，保留用于关联任务 ID 的必要证据。根据响应和页面确认中间状态，不能把某个数字状态当成跨平台协议。
2. 多包需落盘时用独立临时目录，用 `python -B "<CORE_DIR>/scripts/summarize_capture.py" --dir "<临时目录>"` 一次批量对照请求和响应（含请求脱敏短值预览、周期值变化与响应数值格式线索，不回显隐私自由文本，命名见抓包流程 §2）。内部核对每组件的标识、URL、字段与顺序、筛选、排序、分页、样例行结构和周期差异，缺包只补缺口。禁止逐包反复跑短命令、输出整份响应或把抓包细节与凭据写进最终回复。
3. 每个组件保留抓包原始结构、类型与嵌套关系。只修改有证据的动态字段，周期变化要联动对应区间、比较期和跨度等字段。多周期局部覆盖显式 `if override is not None:`，保留合法的 `0`、`False`、空数组。禁止跨组件拼合相斥筛选。
4. 先确定行代表什么，再选长表或宽表。按固定表头字典或固定列位补空，禁止变长列表相加造成错列。每文件仅一个入库 Sheet，业务表头与 `add_col` 不重名，跨周期同一 `file_ident` 保持列名与顺序一致。

## 3. 一次写出正式模块

编码前读 [信鸽约定](../xinge-rpa/references/xinge-conventions.md) 的签名、日期、输出、挂载和调试小节。只读对应的一个模板，分别是 [HTTP 导出](../xinge-rpa/templates/flow_http_export.py.tpl)、[JSON 写表](../xinge-rpa/templates/flow_json_to_excel.py.tpl)、[UI 操作](../xinge-rpa/templates/flow_ui_automation.py.tpl)。空白应用按模板定形，现有应用按实际入口适配。特定 API 仅按包号和函数名查 [API 目录](../xinge-rpa/references/zbot-and-packs-api.md)。

仅在开发目标已确定且不存在抓包硬阻断后，缺框架用 `--init-scaffold`，缺物理包或登记用 `--ensure-packs`，两者都缺时合并执行。缺额外包可传 `--packs "<ID1>,<ID2>"`。禁止手编 `_tools.json`、修改包源码或重建已有工程。

```powershell
python -B "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<应用目录>" --init-scaffold --ensure-packs --json
```

装配退出码 `2` 表示仍有 `unresolved_packs`，核对 `unresolved_reasons`、可用来源和实际版本。能补的先补，不伪造就绪。新骨架保留安全登录占位，按已知登录接口接入，证据不足明确标出。

**常用签名**（以目标应用实际版本为准）

- `generate_date_data_dwm(day_type=loop_date_type, stat_date=tem_date)` 返回 `(zd_start_date, zd_end_date)`。类型为 `day`、`week`、`month`。
- `get_flow_cfg(glvc=GLV_Z, account=account, flow_key=flow_name, default={}) or {}` 读取本流程配置。
- `get_file_name(start_date, end_date, file_name)` 的文件名先流程后店铺。

单函数顺写，入口无注解、不嵌套 `def`，顶层只留必要导入、`web = zweb()` 和必要常量。无日期列按天，有日期列按区间，无时间筛选按昨日累计快照，日周月按周期分别落盘入库。DWM 的键含 `{loop_date_type}-{zd_start_date}~{zd_end_date}`，不得额外拼遍历日。日期类型写进业务列，禁止放入 `add_col`。自建表按页面展示还原比例、金额和精度，长编号保留文本。

直接一次 Write 写正式 `<前缀>_<英文语义>.py`，只对校验发现的问题定点修正。不要再写临时脚本拼接源码。仅用户要求暂不挂载时按约定使用 `_create_temp.py`，明确指定文件名时尊重原名。调试桩从模板复制并适配实参，保持全注释，禁止在终端裸调 `zbot.zweb` 或业务入口。

## 4. 验收与交付

先做单文件校验，修到 **0 ERROR, 0 WARN**。按工程现有变量和缩进，仅增量接入 `start_execute.py` 的 import 和调度块。未要求暂缓挂载时，在无导入阻断的前提下直接完成。挂载后指定这次的正式文件，其他旧流保持默认档。

```powershell
python -B "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<新文件.py>" --json
python -B "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<目录>" --strict-files "<新文件名.py>" --json
```

核实 KEY、签名、幂等、依赖与新增诊断，禁止靠删除日期、放宽门禁或修改无关旧流求绿。清理本次临时报文。

最终回复严格按以下极简模板输出（已知表头 `<= 30` 列时末尾附单行 `info.otherData` JSON 草案；严禁罗列抓包 URL、请求参数细节、基础包号、装配过程或调试桩保护原理）：

```text
产物：
1. 文件名：<路径>
2. 流程挂载：<已接入 start_execute.py（流程 KEY：xxx）/ 未挂载原因>
3. 数据口径：<周期类型，共 N 列（表头列名）>
4. 静态校验：<单文件与工程级结果，未实跑注明未真机运行>

调试：
1. 信鸽 IDE 刷新文件树，取消底部 ### 模式 A 下连续 19 行 # 注释即可单测。

待完成：
1. <登录占位 / 加签 / 依赖缺口，无则省略>
2. <后台 config.应用流程 添加 KEY，配置 info.otherData 与观远 dsId>
3. <待真机核验项>
```
