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

### 红线 2：无歧义直出并接通，仅高风险/歧义时条件确认

- `/xinge-migration` 与 `/xinge-create` 在最小入参齐备、目标正式 `.py` 不存在且无歧义时，**零停顿一气呵成直出（空白目录缺 `main.py`/`global_data.py`/`start_execute.py` 直接自动补齐骨架，绝不覆盖已有文件，严禁中途询问初始化骨架或基础包；抓包遇懒加载组件须自动滚动/操作抓全）→ 正式模块生成 → `--mode file` 清零 → 安全增量接通 `start_execute.py` → `--mode project` 联调校验 → 输出三段式交付卡片**。
- 仅 ① 覆写已有正式文件、② 多候选/互斥入口/口径分歧或用户显式要求先看方案时，输出【模板 B】确认 1 次。

### 红线 3：抓接口唯一锁定 `chrome-devtools` MCP & `R0/R6/R5/R1` 四级去 `# TODO` 破局阶梯

1. **唯一锁定 `chrome-devtools` MCP**：点名禁止其他浏览器/桌面工具、另起空白 Chrome 及扒混淆 JS；未安装时 1 句询问 `未检测到 chrome-devtools MCP，需要我现在帮你自动配置吗？`；连不上或被权限拦截时 1~2 句直指唯一卡点并停在只读阶段（细则见 `references/browser-capture-workflow.md` §1）。
2. **四级破局阶梯（必达 `S3` 判据，≤ 4 次探测硬熔断）**：既有 `[推荐加签入口]` / 企业 `a*` 包复用 → **`R0` 消融**剥离签名/透传凭证 → **`R6` 页面主世界 XHR/`fetch` 原厂自动挂签**（注意 `httpsend`/`downlaod` 属扩展隔离域不触发主世界拦截器；命中 `R6` 必须走 `page.executescriptV3` 自执行请求或分片 Base64 落盘）→ **`R5` 原厂 SDK 显式借签**（3~5 行自执行闭包 `page.executescriptV3("(() => { ... })()")`）→ **`R1` 标准摘要** vs 硬熔断留 `# TODO`（严禁反混淆 JSVMP 或写 `jsdom`，前 4 级未达 `S3` 才顺序留空并在交付卡片标明已排除层级）。

### 红线 4：`start_execute.py` 只增不改安全接通 & 目录洁净红线

- 存在 `start_execute.py` 且未要求暂不挂载时，定点读顶部 `import` 与末尾调度块，100% 沿用真实变量名与实参签名，只增不改存量块并跑 `--mode project`；
- 严禁碰 `a<19位数字>` 目录及导入 `a<数字>.a<数字>.*`；严禁擅建 `*_utils.py`、`tests/` 离线单测或遗留 `tmp*` 临时目录；默认直出正式模块 `<前缀>_<英文语义>.py`（仅显式要求暂不挂载时加 `*_temp.py`）。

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
1. **去模型口音硬锁**：严禁 `from __future__ import annotations`、`typing`、类型注解、冗余 `class`、嵌套 `def` 闭包、`if __name__ == '__main__':`、开头网关式入参体检、`zipfile` 验 `.xlsx`、`NamedTemporaryFile`、密集 `isinstance(..., bool)`、过度 `try...except` 与裸 `except: pass`（`PY002`）；顶层仅留实际用到的 `import`（防 `MT002`）、`web = zweb()` 与可选 `FLOW_NAME`（迁移优先用 `upstream_flow_keys`）；`<250` 行单函数顺写，单次辅助流拍平内联（选项 A）。
2. **空白新应用黄金骨架对齐**：`is_blank_new_app: true` 时按业务形态读取对应模板（`flow_http_export` / `flow_json_to_excel` / `flow_ui_automation`），对齐 5 参数 `start`、`GLV_LOG.p()`、地道变量名（`_zd_flow_result`/`zd_directory`/`tem_date`/`execute_tag`/`zd_file_name`/`add_col`）与紧贴 `#` 双模式单测桩，内部取数与拼表逻辑按真实接口灵活编写（勿生搬硬套分页或冗余转换）。
3. **语义陷阱、SDK 必崩排雷与 `RP004`**：影刀 `range_iterator` 闭区间 `+1`、`workflow.test("in")` 反转；禁读 `GLV_Z['_glv_日期对象']`，按天用 `opt_difference_date` + `opt_increment_datetime` 正序闭区间；下载前 `os.remove(file_path)` + `with open(file_path, 'rb') as f: head = f.read(64)` 验非错误报文；直下固定 **`page.downlaod(...)`**；`page.httpsend` 必配 `finally: page.web_data.pop('data', None)`；`wait_element` 等消失传 `waitType=1`；动态 UA 用 `page.get_user_agent()` 并去 `sec-ch-ua*`（`SC002`）；`add_excel_col` 禁无守卫 `flow_key=flow_name` 与 `end_excel=True`，须双解包透传 `data_storage`；`add_col` 对齐兄弟列且 `'RPA日期'` 带前导 `'`；`get_file_name` `{flow_name}` 在前 `{shop_name}` 在后；路径用 `os.path.join`（`MT001`）；禁日志直打未截断 `.text`（`MT003`）。
4. **返工清零闭环**：入口明确 `return True/False`（禁隐式 `None`），底部紧贴 `#` 无空格全注释 `### 测试` 桩（模式 A 连续 8 行一整块，日期动态取昨天）；纯 JSON 用 `openpyxl` 写表统一转 `str(val)` + `cell.number_format = '@'` 防科学计数法，第一跳 `page.goto` 禁写死单商户路径段；`validate_xinge_flow.py --mode file` 命中任何 `ERROR`、`MODEL_ACCENT_*`、`MT002_*`、`MT003_*`、`RP004_*`、`EXCESSIVE_*`、`SC002_*` 必须当场返工清零，挂载后再跑 `--mode project`。

### 2. `/xinge-check` 投产前全链路审计要点
纯只读运行 `validate_xinge_flow.py --mode project`（或 `--mode file`），采用“新严老宽”双档分级：动态反推入口签名与局部 `save_msg` 封装、豁免存量历史风格，前置输出 **「信鸽客户端官方审查（`v1.0.30`）门禁预判」**（`RP002/003/004`、`PY001/002/006/008`、`SC002`、`MT001~003` 与 SDK 必崩雷）。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板
- **迁移缺参**：追问 ① 源影刀定位（`processN.py` 或 `影刀目录 + 中文流程名`）+ ② 目标信鸽定位（目录或 `.py`）。
- **新建缺参**：追问 ① 目标信鸽定位（目录或 `.py`）+ ② 页面/需求或实现依据（URL/菜单、参考 `.py`、UI 步骤或报文）。
- **检查缺参**：追问目标信鸽路径（应用目录或 `.py`）。

### 模板 B：条件确认单模板（仅命中红线 2 高风险/歧义时输出）
列出 **路径映射**、**待确认事项**（覆写已有正式文件 / 多候选或口径歧义拍板）与 **2~3 行单 `start()` 拟执行概要**，提示用户回复**确认**后一次性落盘、增量接通 `start_execute.py` 并完成双模自检。

### 模板 C：紧凑三段式交付卡片模板
- **① 落盘路径与 `start_execute.py` 接通摘要**：正式模块路径（`--mode file` `0 ERROR, 0 WARN`）、`start_execute.py` 增量挂载行号与 `curr_process`（`--mode project` 通过）、自动加固摘要与 `# TODO`（若有，标明行号及已排除层级）。
- **② IDE 刷新、双模式免 `param` 单测与本机环境预检**：提醒刷新 IDE 文件树、说明底部紧贴 `#` 双模式桩用法（测完须全注释）、转述 WPS COM / Node `>= v22` 预检结论与后台端到端联调说明。
- **③ 信鸽后台与环境核对清单**：核对 `config.应用流程`（`<流程中文KEY>`）、`info.otherData` 数据库映射与 `<流程中文KEY>_unique` 观远 24 位 `dsId`，以及依赖/加签 `# TODO` 核对项。
