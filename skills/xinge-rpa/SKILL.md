---
name: xinge-rpa
description: >-
  Shared core backend (Python AST scripts, reference manuals, and desensitized sequential templates) for Xinge (信鸽 / zbot) RPA workflows, powering `/xinge-migration`, `/xinge-create`, and `/xinge-check`.
  Activate on general natural-language requests to convert Yingdao (影刀 / ShadowBot / xbot / xbot_visual) flows to Xinge, write sequential Xinge `zbot` / `a*` pack automation, or audit `start_execute.py` flow mounting.
disable-slash-command: true
user-invocable: false
---

# `xinge-rpa` 信鸽 RPA 共享核心底座与自然语言主控规约（v3.0 纵道原生风格 & 跨模型硬锁版）

本目录（`skills/xinge-rpa/`）是信鸽（Xinge / `zbot`）RPA 工具链的**后台共享核心底座**：
1. **斜杠菜单隐藏**：已声明 `disable-slash-command: true` 与 `user-invocable: false`，输入 `/xinge` 仅弹出 **`/xinge-migration`**、**`/xinge-create`**、**`/xinge-check`**。
2. **唯一事实源托管**：集中托管零依赖 AST 脚本（`scripts/`）、技术参考手册（`references/`）与脱敏单函数顺序模板（`templates/`），供三个斜杠入口通过 `../xinge-rpa` 统一调用。
3. **自然语言兜底路由**：用户未输斜杠命令直接用自然语言提出迁移、新建或投产检查需求时，按本规约执行 v3.0 闭环。

---

## 一、跨端路径寻址基准（`<SKILL_DIR>`）

- **`<SKILL_DIR>`**：当前 `xinge-rpa/SKILL.md` 所在绝对目录。一切脚本（`<SKILL_DIR>/scripts/*.py`）、手册（`<SKILL_DIR>/references/*.md`）与模板（`<SKILL_DIR>/templates/*.tpl`）必须以 `<SKILL_DIR>` 拼接绝对路径，严禁假设 `cwd` 下存在对应目录。

---

## 二、四条不可违背的全局执行红线

### 红线 1：严格入参门禁与最小读取预算

首句（含会话上下文）缺少下表任一必填定位项时，**严禁盲扫工作区或跑 AST 脚本**，立即按【第五节 · 模板 A】追问：

| 命令意图 | 最小必填入参 |
| :--- | :--- |
| **`/xinge-migration`** | ① 源影刀定位（`processN.py` 或 `影刀目录 + 中文子流程名`） ② 目标信鸽定位（目录或 `.py`） |
| **`/xinge-create`** | ① 目标信鸽定位（目录或 `.py`） ② 页面/需求或实现依据（URL/菜单、参考 `.py`、UI 步骤或报文；中文 KEY/粒度自动推导） |
| **`/xinge-check`** | ① 目标信鸽路径（应用目录或 `.py`） |

> **跨应用秒查与限读红线**：仅给中文简称时用 `--find "<关键词>"` 0.1 秒定位，严禁全目录 `grep`/`glob`；同目录参考兄弟流程**硬上限最多只读 1 个**；严禁翻阅 `a<19位数字>` 公共包内部源码。

### 红线 2：100% 自主拍板零停顿直出落盘（彻底拔除“开发/迁移前求确认”八股暂停）

- `/xinge-migration` 与 `/xinge-create` 在最小入参齐备后，**除 ① 目标同名正式 `.py` 文件已存在（1 句话询问是否覆写）或 ② 迁移模糊名命中 `>= 2` 个影刀候选流（列候选让选 1 个）外，严禁中途停下要求用户回复“确认”**！
- **点名封杀一切“借口求确认”停顿**：严禁因“页面无直接导出按钮需拉取 1~N 个接口/组件拼表”、“拟定流程中文 KEY”、“确认日期/累计快照口径”、“空白目录自动补齐 `main.py`/`global_data.py`/`start_execute.py` 骨架”、“缺少 `a*` 基础指令集”或“本机未装 WPS”暂停求确认；抓包遇懒加载组件须自动滚动/操作抓全，一气呵成完成正式模块落盘、`--mode file` 清零、增量接通 `start_execute.py`、`--mode project` 联调校验并输出交付卡片。

### 红线 3：抓接口唯一锁定 `chrome-devtools` MCP & `R0/R6/R5/R1` 四级去 `# TODO` 破局阶梯

1. **唯一锁定 `chrome-devtools` MCP**：点名禁止其他浏览器/桌面工具、另起空白 Chrome 及扒混淆 JS；未安装（`[MCP_MISSING]`）或配置漏 `--autoConnect`（`[MCP_MISSING_AUTOCONNECT]`，**严禁调用 `list_pages` 防弹出空白受控 Chrome 窗口**）时 1 句询问是否代为自动配置/补齐 `--autoConnect`；连不上或被权限拦截时 1~2 句直指唯一卡点并停在只读阶段（细则见 `references/browser-capture-workflow.md` §1）。
2. **四级破局阶梯（必达 `S3` 判据，≤ 4 次探测硬熔断）**：既有 `[推荐加签入口]` / 企业 `a*` 包复用 → **`R0` 消融**剥离签名/透传凭证 → **`R6` 页面主世界 XHR/`fetch` 原厂自动挂签**（注意 `httpsend`/`downlaod` 属扩展隔离域不触发主世界拦截器；命中 `R6` 必须走 `page.executescriptV3` 自执行请求或分片 Base64 落盘）→ **`R5` 原厂 SDK 显式借签**（3~5 行自执行闭包 `page.executescriptV3("(() => { ... })()")`）→ **`R1` 标准摘要** vs 硬熔断留 `# TODO`（严禁反混淆 JSVMP 或写 `jsdom`，前 4 级未达 `S3` 才顺序留空并在交付卡片标明已排除层级）。

### 红线 4：`start_execute.py` 只增不改安全接通 & 目录洁净红线

- 存在 `start_execute.py` 且未要求暂不挂载时，定点读顶部 `import` 与末尾调度块，100% 沿用真实变量名与实参签名，只增不改存量块并跑 `--mode project`；
- 严禁修改或跨项目硬拷 `a<19位数字>` 公共包目录（只能由用户在信鸽客户端引入）、严禁创建/修改 `_tools.json` 及导入 `a<数字>.a<数字>.*`；严禁擅建 `*_utils.py`、`tests/` 离线单测或遗留 `tmp*` 临时目录；默认直出正式模块 `<前缀>_<英文语义>.py`（仅显式要求暂不挂载时加 `*_temp.py`）。

---

## 三、内置脚本 CLI 与按需加载资源表

```bash
python "<SKILL_DIR>/scripts/locate_and_extract_yingdao.py" --find "<关键词>" [--root "<ShadowBot目录>"]
python "<SKILL_DIR>/scripts/inspect_xinge_env.py" --find "<关键词>" [--root "<Xinge/project目录>"]
python "<SKILL_DIR>/scripts/locate_and_extract_yingdao.py" --file "<processN.py>" [--dump-payloads "<临时目录>"] [--json]
python "<SKILL_DIR>/scripts/locate_and_extract_yingdao.py" --project "<影刀目录>" --name "<中文子流程名>" [--dump-payloads "<临时目录>"] [--json]
python "<SKILL_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或.py>" [--json]
python "<SKILL_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的子流程.py>" [--json]
python "<SKILL_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<信鸽应用目录>" [--json]
```

| 资源路径（相对于 `<SKILL_DIR>`） | 触发读取时机 |
| :--- | :--- |
| `references/xinge-conventions.md` | 编码前必读：v3.0 单函数顺序风格、去模型口音硬锁、动态签名对齐与 `RP004` 幂等补列契约 |
| `references/zbot-and-packs-api.md` | 核对 `zbot` SDK（**`page.downlaod`**、`page.httpsend`、`page.executescriptV3`、`GLV_LOG`）与企业 `a*` 包签名 |
| `references/yingdao-to-xinge-mapping.md` | 影刀迁移必读：闭区间/`in` 方向陷阱、`send_by_web`/`execute_javascript`、`moduleN` 与扩展字典 |
| `references/browser-capture-workflow.md` | 新建流程通过 `chrome-devtools` MCP 抓包必读（代装、卡点话术与 `R0/R6/R5/R1` 破局） |
| `templates/flow_http_export.py.tpl` | **空白新应用（`is_blank_new_app: true`）HTTP 文件导出强制必读**：唯一真相源单函数黄金骨架 |
| `templates/flow_json_to_excel.py.tpl` | **空白新应用且 API JSON 拉取写表强制必读**：`LIST_dic_list` + `openpyxl` 全文本写盘黄金骨架 |
| `templates/flow_ui_automation.py.tpl` | **空白新应用且纯 UI 交互时强制必读**：单函数 `zbot.zweb` 交互导出模板 |
| `templates/app_scaffold/*.tpl` | 空白目录缺 `main.py`/`global_data.py`/`start_execute.py` 时自动读取补齐缺失骨架（无需确认） |

---

## 四、v3.0 纵道原生编码铁律与 `/xinge-check` 审计要点

### 1. `/xinge-migration` 与 `/xinge-create` 共用铁律
1. **去模型口音硬锁**：严禁 `from __future__ import annotations`、`typing`、类型注解、冗余 `class`、嵌套 `def` 闭包、开头网关式入参体检、`zipfile` 验 `.xlsx`、`NamedTemporaryFile`、密集 `isinstance(..., bool)`、过度 `try...except`、裸 `except: pass`（`PY002`）及手写 `_openpyxl_add_excel_col` 分支绕过官方 `add_excel_col`；顶层仅留实际用到的 `import`（防 `MT002`）、`web = zweb()` 与可选 `FLOW_NAME`（迁移优先用 `upstream_flow_keys`）；`<250` 行单函数顺写，单次辅助流拍平内联（选项 A）。
2. **空白新应用黄金骨架对齐**：`is_blank_new_app: true` 时按业务形态读取对应模板（`flow_http_export` / `flow_json_to_excel` / `flow_ui_automation`），对齐 5 参数 `start`、`GLV_LOG.p()`、地道变量名（`_zd_flow_result`/`zd_directory`/`tem_date`/`execute_tag`/`zd_file_name`/`add_col`）与 `#if __name__ == '__main__':` 紧贴 `#` 连续 8 行单测桩，内部取数与拼表逻辑按真实接口灵活编写（勿生搬硬套分页或冗余转换）。
3. **语义陷阱、SDK 必崩排雷与 `RP004`**：影刀 `range_iterator` 闭区间 `+1`、`workflow.test("in")` 反转；禁读 `GLV_Z['_glv_日期对象']`，按天用 `opt_difference_date` + `opt_increment_datetime` 正序闭区间；无周期累计快照固定昨日且写明注释防 `DQ004`、`deter_exe_msg` 传 `uni_ident='是'`；下载前 `os.remove(file_path)` + `with open(file_path, 'rb') as f: head = f.read(300)` 验非错误报文；直下固定 **`page.downlaod(...)`**；`page.httpsend`/`downlaod` 必配 `finally: page.web_data.pop('data', None)`；`wait_element` 等消失传 `waitType=1`；动态 UA 用 `page.get_user_agent()` 并去 `sec-ch-ua*`（`SC002`）；**`add_excel_col` 禁传非空 `str_col`、无守卫 `flow_key=flow_name` 与 `end_excel=True`**，须双解包透传 `data_storage`；`add_col` 对齐兄弟列且 `'RPA日期'` 带前导 `'`；`get_file_name` `{flow_name}` 在前 `{shop_name}` 在后；路径用 `os.path.join`（`MT001`）；禁日志直打未截断 `.text`（`MT003`）。
4. **返工清零闭环**：入口明确 `return True/False`（禁隐式 `None`），底部 `#if __name__ == '__main__':` 紧贴 `#` 无空格全注释 `### 测试` 桩（模式 A 连续 8 行一整块，模式 B 默认防污染正式库，日期动态取昨天）；纯 JSON 或 `.csv` 转表用 `openpyxl` 统一转 `str(val)` + `cell.number_format = '@'` 防科学计数法，第一跳 `page.goto` 禁写死单商户路径段；`validate_xinge_flow.py --mode file` 命中任何 `ERROR` 或 `WARN` 必须当场返工清零，挂载后再跑 `--mode project`。

### 2. `/xinge-check` 投产前全链路审计要点
纯只读运行 `validate_xinge_flow.py --mode project`（或 `--mode file`），采用“新严老宽”双档分级：动态反推入口签名与局部 `save_msg` 封装、豁免存量历史风格，前置输出 **「信鸽客户端官方审查（`v1.0.30`）门禁预判」**（`RP002/003/004`、`PY001/002/006/008`、`SC002`、`MT001~003` 与 SDK 必崩雷）。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板
- **迁移缺参**：追问 ① 源影刀定位（`processN.py` 或 `影刀目录 + 中文流程名`）+ ② 目标信鸽定位（目录或 `.py`）。
- **新建缺参**：追问 ① 目标信鸽定位（目录或 `.py`）+ ② 页面/需求或实现依据（URL/菜单、参考 `.py`、UI 步骤或报文）。
- **检查缺参**：追问目标信鸽路径（应用目录或 `.py`）。

### 模板 B：紧凑三段式交付卡片模板
- **① 落盘路径与 `start_execute.py` 接通摘要**：正式模块路径（`--mode file` `0 ERROR, 0 WARN`）、`start_execute.py` 增量挂载行号与 `curr_process`（`--mode project` 通过）、口径与自动加固摘要及 `# TODO`（若有，标明行号及已排除层级）。
- **② IDE 刷新、双模式免 `param` 单测与本机环境预检**：若缺基础包首行加粗提醒先在客户端引入、提醒刷新 IDE 文件树、说明底部 `#if __name__ == '__main__':` 连续 8 行双模式桩用法（上线前须全注释防 `PY008`）、转述 WPS COM / Node `>= v22` 预检结论与后台端到端联调说明。
- **③ 信鸽后台与环境核对清单**：核对 `config.应用流程`（`<流程中文KEY>`）、`info.otherData` 数据库映射（新建流程已知 `<=30` 列表头时直接附上 `otherData` 字段对照表 JSON 草案）与 `<流程中文KEY>_unique` 观远 24 位 `dsId`，以及依赖/加签 `# TODO` 核对项。
