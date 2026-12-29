---
name: xinge-migration
description: >-
  Migrate Yingdao (影刀 / ShadowBot / xbot / xbot_visual) RPA sub-flows, nested helper processes, and custom modules into standalone, top-to-bottom sequential Xinge (信鸽 / zbot) Python sub-flow files.
  Trigger immediately when the user invokes `/xinge-migration`, `xinge-migration`, or `xinge-migrate`, or asks to convert a Yingdao `processN.py` or Chinese sub-flow into Xinge Python code.
---

# `/xinge-migration` — 影刀子流程无损迁移至信鸽 RPA 规约（v3.0 纵道原生风格 & 跨模型硬锁版）

本命令将指定的影刀（ShadowBot / `xbot_visual`）业务子流程（含同包辅助流、自定义模块 `moduleN` / `magic_activities` 与扩展指令逻辑）按**信鸽生产级「单函数 `def start(...)` 从上至下顺序可读积木风格」**无损迁移为独立的信鸽 Python 子流程文件。

---

## 一、共享核心底座寻址（`<CORE_DIR>`）与完整性自检

- **`<THIS_SKILL_DIR>`**：当前 `xinge-migration/SKILL.md` 所在绝对目录；**`<CORE_DIR>`**：`<THIS_SKILL_DIR>/../xinge-rpa` 解析后的绝对路径。
- **前置检查**：若 `<CORE_DIR>/scripts/` 不存在，立即停止并提示用户：
  > 检测到同级共享底座目录 `xinge-rpa` 未安装（缺少 `<CORE_DIR>/scripts/`）。请将仓库 `skills/` 下的 `xinge-rpa` 核心底座与三个斜杠命令目录一并安装到同一 `skills/` 目录（或执行 `npx skills add XXXOUXINGYU/xinge-skill -g` 整仓安装）。
- **强制寻址**：一切内置脚本、参考手册与模板均以 `<CORE_DIR>` 拼接绝对路径，严禁假设 `cwd` 下存在对应目录。

---

## 二、三条不可违背的全局执行红线

### 红线 1：严格入参门禁（缺参即追问，绝不盲扫工作区）

首句（含会话上下文）缺少以下任一项时，**严禁扫描工作区或跑 AST 脚本**，立即停止并输出【第五节 · 模板 A】：
1. **源影刀定位**：具体的 `processN.py` 路径，或 `影刀工程目录 + 中文子流程名`（仅提应用/流程名时用 `locate_and_extract_yingdao.py --find "<关键词>"` 0.1 秒定位，唯一命中直走，多候选再确认）。
2. **目标信鸽定位**：目标 `.py` 路径，或 `目标信鸽应用目录`（仅提平台/简称时用 `inspect_xinge_env.py --find "<关键词>"` 0.1 秒定位）。

> **最小读取预算**：严禁对 `ShadowBot` 或信鸽应用全目录 `grep`/`glob`；同目录信鸽兄弟流程**硬上限最多只读 1 个**，严禁翻阅 `a<19位数字>` 公共包内部源码。

### 红线 2：100% 自主拍板零停顿直出落盘（彻底拔除“迁移前求确认”八股暂停）

1. **默认零停顿一气呵成直出（含空白新应用自动补齐骨架）**：源/目标定位齐备后，**除 ① 目标同名正式 `.py` 文件已存在（1 句话询问是否覆写）或 ② 模糊流程名命中 `>= 2` 个不同影刀子流程候选（列出候选让选 1 个）外，严禁中途停下要求用户回复“确认”**！直接完成只读解包与环境探测 → 空白目录缺 `main.py`/`global_data.py`/`start_execute.py` 时自动补齐骨架（绝不覆盖已有文件、绝不碰 `_tools.json`）→ 生成正式模块 `.py` → `--mode file` 自检清零 → 安全增量接通 `start_execute.py` → `--mode project` 联调校验 → 输出交付卡片。
2. **点名封杀一切“借口求确认”停顿**：**严禁**以“确认流程中文 KEY”、“确认口径”、“是否初始化四层骨架”、“是否一并迁出加签 `.py`/`.js`”、“缺少 `a*` 基础指令集”或“本机未注册 WPS COM”为由输出迁移概要让用户回复确认。

### 红线 3：`start_execute.py` 只增不改安全接通、禁碰 `a<19位数字>` 公共包、禁擅建 `*_utils.py`

1. **安全增量接通 `start_execute.py`**：目标存在 `start_execute.py` 且用户未要求暂不挂载时，通过 `--mode file` 后定点读顶部 `import` 与末尾 1 个调度块，**100% 沿用真实变量名、分隔线与实参签名**，只增不改存量块，并跑 `--mode project` 联调校验。**`curr_process` 流程中文 KEY 首选 `locate_and_extract_yingdao.py` 反查出的 `upstream_flow_keys`**（勿用带 `（分天）` 后缀的子流程标题覆盖上游真实后台短 KEY）。
2. **目录洁净与既有加签资产无损迁出**：严禁修改或跨项目硬拷 `a<19位数字>` 公共包目录（只能由用户在信鸽客户端引入）、严禁创建/修改 `_tools.json` 及导入 `a<数字>.a<数字>.*`；严禁擅建 `*_utils.py`、`tests/` 离线单测或遗留 `tmp*` 临时目录（离线验证一律在系统临时目录进行并清理）。未指定文件名时跟随目标目录前缀直出正式模块 `<前缀>_<英文语义>.py`（仅显式要求暂不挂载时加 `_migration_temp.py`）。目标工程既有本地工具/加签模块直接复用；**源影刀自带的现成加签实现与资源文件（含 `xbot_robot/module*.py` 及 `xbot_extensions/activity_*/` 下的 `.py` 与 `resources/*.js`）必须直接无损迁入目标目录**（清理硬编码调试凭据，并在交付卡片注明文件路径与运行依赖），绝不将原影刀原本能跑通的加签倒退成 `# TODO`。

---

## 三、内置脚本 CLI 契约与按需加载资源（基于 `<CORE_DIR>`）

```bash
python "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --find "<应用名或子流程关键词>" [--root "<ShadowBot目录>"]
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --find "<平台或流程关键词>" [--root "<Xinge/project目录>"]
python "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --file "<processN.py>" [--dump-payloads "<临时目录>"] [--json]
python "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --project "<影刀目录>" --name "<中文子流程名>" [--dump-payloads "<临时目录>"] [--json]
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的正式模块.py>" [--json]
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<目标信鸽应用目录>" [--json]
```
> **重要**：源流程含 `rest_request` 复杂表单或百列 `rpt_config` JSON 时，务必传 `--dump-payloads "<系统临时目录>"` 读取独立导出 JSON，杜绝手抄漏列。

| 资源路径 | 读取时机 |
| :--- | :--- |
| `<CORE_DIR>/references/yingdao-to-xinge-mapping.md` | 核对 `xbot_visual` 闭区间/`in` 方向陷阱、`send_by_web`/`execute_javascript` 映射、`moduleN`/`magic_activities` 与扩展字典 |
| `<CORE_DIR>/references/xinge-conventions.md` | 核对 v3.0 单函数顺序积木风格、去模型口音硬锁、动态签名对齐、既有工具复用与 `RP004` 幂等补列契约 |
| `<CORE_DIR>/references/zbot-and-packs-api.md` | 核对 `zbot` SDK（**`page.downlaod`**、`page.httpsend`、`page.executescriptV3`、`GLV_LOG`）与企业 `a*` 包精确签名 |
| `<CORE_DIR>/templates/flow_http_export.py.tpl` | **空白新应用（`is_blank_new_app: true`）HTTP 文件导出时强制必读**：唯一真相源单函数黄金骨架 |
| `<CORE_DIR>/templates/flow_json_to_excel.py.tpl` | **空白新应用且 API JSON 拉取写表（全司 24% 主力原型，如 `06LIST转数组` + 写 Excel）时强制必读**：`LIST_dic_list` + `openpyxl` 全文本写盘黄金骨架 |
| `<CORE_DIR>/templates/flow_ui_automation.py.tpl` | **空白新应用且纯 UI 交互时强制必读**：单函数 `zbot.zweb` (`XPATH`/`ZPATH`) 交互导出模板 |
| `<CORE_DIR>/templates/app_scaffold/*.tpl` | 空白目录缺 `main.py`/`global_data.py`/`start_execute.py` 时自动读取并补齐缺失骨架（无需确认） |

---

## 四、精确分步执行 SOP

- **Step 1 · 入参门禁**：核对「源影刀定位」+「目标信鸽定位」，缺项立即输出【模板 A】并终止。
- **Step 2 · 只读解包与目标环境探测**：
  1. 并行运行 `locate_and_extract_yingdao.py`（带 `--dump-payloads "<临时目录>"`）与 `inspect_xinge_env.py --xinge "<目标路径>"`（`--name` 模糊命中多候选时列出请用户确认）。
  2. **【空白新应用黄金骨架对齐与自动初始化】**：若 `is_blank_new_app: true`，**按业务形态读取对应模板**（`flow_http_export.py.tpl` / `flow_json_to_excel.py.tpl` / `flow_ui_automation.py.tpl`），**对齐其外层单函数骨架、地道变量名（`_zd_flow_result` / `zd_directory` / `tem_date` / `execute_tag` / `zd_file_name` / `add_col`）与 `#if __name__ == '__main__':` 紧贴 `#` 连续 8 行调试桩；内部取数、拼表与循环形态完全按源影刀真实逻辑灵活编写（勿生搬硬套分页或多余转换）**；若缺 `main.py`/`global_data.py`/`start_execute.py`，直接自动基于 `templates/app_scaffold/` 补齐（绝不覆盖已有文件，无需暂停询问）；若缺 `a8509353705923231744` 基础包，照常落盘所有代码并仅在最终交付卡片第 ② 段提醒用户在客户端安装。
  3. 分段读取源 `processN.py`、脚本追踪出的被调 `processM.py` / `moduleN.py` / `magic_activities/*.py` 与 `references/` 手册（同目录兄弟流最多只读 1 个，禁翻 `a*` 公共包源码）。
- **Step 3 · 单函数顺序直写生成（v3.0 纵道原生风格，细则见 `xinge-conventions.md` 与 `yingdao-to-xinge-mapping.md`）**：
  1. **去模型口音 & 顶层极简**：禁 `from __future__ import annotations`、`typing`、类型注解、冗余 `class`、嵌套 `def` 闭包、开头网关式入参体检、`zipfile` 验 `.xlsx`、`NamedTemporaryFile`、密集 `isinstance(..., bool)`、过度 `try...except` 与裸 `except: pass`（`PY002`）；**严禁因本机无 WPS 预警手写 `winreg` 或 `_openpyxl_add_excel_col` 分支绕过官方 `add_excel_col`**；顶层仅保留实际用到的 `import`（防 `MT002`）、`web = zweb()` 与可选 `FLOW_NAME`；`<250` 行单函数按 `# 1.`~`# 6.` 顺序直写，失败直抛带 `[阶段名]` 与 `[:200]` 截断的 `ValueError`。
  2. **【选项 A】单次辅助流拍平内联 & 忠实还原口径**：同包 `processM.py`、小型 `moduleN.py`/`magic_activities/*.py` 仅调用 1 次时直接拍平内联进 `start()`（还原 `finally: args["out"]` 出参；仅重复调用 `>= 2` 次才抽局部函数；源影刀现成共享加签模块及 `resources/*.js` 资源直接无损迁出）。动态对齐目标工程入口签名、日志风格与既有本地工具；严禁擅自新增原流程不存在的“空表跳过不入库”等额外拦截。
  3. **影刀语义陷阱 & SDK/公共包排雷**：
     - 影刀陷阱：`range_iterator(start, stop, step)` 闭区间 → `range(int(start), int(stop) + 1, int(step))`；`workflow.test(op1, "in", op2)` → `op2 in op1`；`zbot.text.extract_content` 未命中返回 `''`；**影刀 `glv['_glv_日期对象']` 分天循环必须改为基于入参 `start_date, end_date` 的 `zbot.date.opt_difference_date` + `opt_increment_datetime` 正序闭区间循环（严禁读/遍历 `GLV_Z['_glv_日期对象']`）**；回推日期用 `opt_increment_datetime(..., duration=<正整数>, type=DateOptType.MINUS)`（禁传负 `duration` 致双负反转）。
     - SDK 防呆：`send_by_web=True` → `page.httpsend(..., func='httpthissend')`（及 `page.downlaod`）必配 `finally: page.web_data.pop('data', None)`；`execute_javascript` 带返回值统一用自执行闭包 `page.executescriptV3("(() => { ... })()")`；下载前 `if os.path.exists(file_path): os.remove(file_path)`，带 `filename=` 的 `httpsend`/`downlaod` 后加 `for _ in range(60):` 轮询落盘并验非空及 2 行 `with open(file_path, 'rb') as f: head = f.read(300)` 非 `b'{'`/`b'<'`；浏览器直下固定 **`page.downlaod(url=..., path=..., file_name=...)`**（OSS/CDN 外链优先走 `page.downlaod` 避免错发 Cookie）；`wait_element` 等消失传 `waitType=1`；动态 UA 用 `page.get_user_agent()` 并去硬编码 `sec-ch-ua*`（`SC002`）；异步导出轮询必须**先按 `download_id` 匹配再判状态**。
     - 公共包与 `RP004`：**`add_excel_col` 严禁传非空 `str_col`（底层遇数值必炸 `TypeError`）、无守卫 `flow_key=flow_name` 与 `end_excel=True`**，须双解包 `zd_row_count, zd_gauge_data` 透传 `data_storage`；`get_file_name` 须 `{flow_name}` 在前 `{shop_name}` 在后；分日 `execute_tag` 严格 `account-shop_name-flow_name-...`；路径用 `os.path.join`（`MT001`）。
  4. **加签三段式优先级、5 锚点日志与 `#if __name__ == '__main__':` 单测桩**：① **先查目标信鸽工程**：优先复用 `inspect_xinge_env.py` 标出的 `[推荐加签入口]` / 已装 `a*` 包 / 同目录既有 `*_sign.py`，**已有则直接 `import` 复用，严禁重复搬运**；② **仅目标工程缺失时首次无损迁出 1 份供全应用共享**：若源影刀含现成加签源码或资源（`extension_calls[].source_file` / `local_assets` / `module*.py`），Python 包装统一落为 `<平台前缀>_sign.py`（抖店/罗盘统一 `dy_sign.py`，函数内延迟 `import execjs` 并设 `execjs.get()._tempfile = True`，仅清理 Python 包装内调试样例），**`.js` 资源必须直接用系统文件拷贝命令原样复制到 `resources/<原文件名>`（严禁读取全文或改写大体积/混淆 `.js` 内容）**，同应用后续流程直接复用该模块，绝不倒退为 `# TODO`；③ **仅当源端缺失源码/资源或闭源不可得时**，才顺序留空 `# TODO: 请开发者在此补充 <参数名> 加签逻辑`（禁盲猜编造、降级 UI、嵌套 `def` 或抛 `NotImplementedError`）。覆盖 5 锚点日志（收尾区分 `总行数={zd_row_count}（有效数据 {max(0, zd_row_count - 1)} 条）` 并在 `<2` 行时打 `warning`），**所有 HTTP 接口请求必打截断返回摘要**：非文件下载接口打 `resp.text[:300]` / `str(res)[:300]`（轮询按首轮/每 5 轮/完成打印），文件下载接口（带 `filename=` 的 `page.httpsend`/`page.downlaod`）承接返回值打 `str(dl_res)[:300]`（`requests.get` 下载打 `status_code` 与字节数，不打二进制流；落盘异常为 `{`/`<` 时解码前 300 字节报错；**禁直打未截断 `.text` 防 `MT003`**）；清除写死时间戳与租户 ID（第一跳 `page.goto` 禁写死单商户路径段，商户 ID 优先由 `start_execute.py` 透传），100% 保留导出列；`requests.*` 传 `timeout=30`/`120`；`page.goto` 留 `time.sleep(3~5)`；临时 `web.open` 放 `try...finally: page.close()`；`'RPA日期'` 按三类口径带前导 `'`（分天单日 / 范围 `f"'{start_date}~{end_date}"` / 无周期累计快照固定昨日且写明注释防 `DQ004`、`deter_exe_msg` 传 `uni_ident='是'`），纯 JSON 或 `.csv` 转表用 `openpyxl` 统一 `str(val)` + `cell.number_format = '@'` 防科学计数法；明确 `return True/False`（禁隐式 `None`）；底部写**紧贴 `#` 无空格**的 `### 测试` 桩（**模式 A 以 `#if __name__ == '__main__':` 开头 8 行连续成块**，模式 B 默认保留 `save_msg` 覆写与 `way=0` 防污染正式库，日期动态取昨天，提交前全注释防 `PY008`）。
- **Step 4 · 自检清零、安全增量接通与全工程联调**：
  1. 运行 `validate_xinge_flow.py --mode file --path "<生成的.py>" --json`；**只要含任何 `[ERROR]`、`MODEL_ACCENT_*`、`BYPASS_OFFICIAL_*`、`ADD_EXCEL_COL_*`、`UNCOMMENTED_MAIN_*`、`MT002_*`、`MT003_*`、`RP004_*`、`EXCESSIVE_*` 或 `SC002_*`，立刻就地返工重写直至 `0 ERROR, 0 WARN`**（并清理 `--dump-payloads` 临时目录）。
  2. 存在 `start_execute.py` 且未要求暂不挂载时，只增不改追加顶层 `import` 与末尾调度块，再跑 `validate_xinge_flow.py --mode project --xinge "<目标目录>" --json` 核验零新增 `[ERROR]`。
- **Step 5 · 三段式交付**：按【模板 B】输出交付卡片。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

```markdown
请补充迁移所需的必填定位信息（无需扫描整个工作区）：
1. **源影刀流程**：具体的 `processN.py` 路径，或 `影刀工程目录 + 中文子流程名`
2. **目标信鸽位置**：目标信鸽应用目录（默认自动生成正式模块并安全增量接通 `start_execute.py`），或指定的目标 `.py` 文件路径

示例：
- `/xinge-migration 把 D:\Yingdao\JST_App 里的「报表-快递分析-快递运费计算」迁移到 D:\Xinge\JST_95`
- `/xinge-migration 源 D:\Yingdao\DY_App\xbot_robot\process89.py 迁移到 D:\Xinge\DY_99`
```

### 模板 B：紧凑三段式交付卡片模板（单文件自检 + 全工程挂载校验通过后输出）

````markdown
### ① 落盘路径与 `start_execute.py` 接通摘要
- **已生成正式模块**：`<目标正式模块完整路径>`（已对齐目标工程入口签名并通过 `validate_xinge_flow.py --mode file` 静态合规自检，`0 ERROR, 0 WARN`）
- **已安全增量接通 `start_execute.py`**：已在顶部新增 `import <正式模块名>`，并在 `start_execute.py` 第 `L<起>~L<止>` 末尾追加调度块（精确挂载流程 KEY：`curr_process='<流程中文KEY>'`，存量调度块零改动，已通过 `--mode project` 全链路联调校验）
  *（注：若用户显式要求暂不挂载或目录尚无 `start_execute.py`，则在此改为标注“未改 `start_execute.py`”并按当前工程真实变量名提供待粘贴挂载片段。）*
- **顺序化与自动加固摘要**：<1~2 行说明复用本地工具或单 `start()` 顺序拍平、轮询防误打断与下载加固、动态替换抓包时间戳与租户 ID；若含待补加签 `# TODO` 请**加粗标出行号**。>

### ② IDE 刷新、双模式免 `param` 单测与本机环境预检
- **【如缺公共包必先操作】**：<若 `inspect_xinge_env.py` 或 `--mode project` 检出 `MISSING_LOCAL_PACK_DIR` / 缺 `a8509353705923231744`，在此首行**加粗提醒**：“当前目录尚未安装基础指令集，测试前请先在信鸽客户端引入「纵道基础流程指令集 (`8509353705923231744`)」与「纵道基础工具指令集 (`8499646584401379328`)」，否则运行将报 `ModuleNotFoundError`”；已安装则注明“基础指令集已就绪”。>
- **刷新 IDE 文件树**：请先在**信鸽客户端 IDE 刷新项目文件树**，确认新 `.py` 文件与 `start_execute.py` 变更已被加载（确保正常同步上传云端）。
- **零改业务正文双模式单测**：模块底部已预置 `#if __name__ == '__main__':` 包裹的紧贴 `#` 调试桩（防 `main.py` 导入误执行；上线前须保持全注释防 `PY008`）：
  - **模式 A（免后台 `param`）**：选中「模式 A」下方**连续 8 行**一键取消注释，无需改正文即可直测下载落盘与补列；
  - **模式 B（真实账号免写库调试）**：将模式 A 中 `GLV_Z.update` 行替换为末尾 `paramItal` 两行并填入后台 `BASE65:` 参数（默认保留 `save_msg` 覆写与 `way=0` 防止污染正式幂等库与入库；需联调真入库再删这两处覆写）。
- **本机单测环境预检**：<转述 `inspect_xinge_env.py` 检出的 WPS COM / Node `>= v22` 预警，无预警写“本机单测环境预检无异常”。>
- **端到端联调**：在信鸽后台 `config.应用流程` 填入 `<流程中文KEY>` 后，即可从 `main.py` → `start_execute.py` 端到端跑通。

### ③ 信鸽后台与环境核对清单
- **账号流程开关（`config.应用流程`）**：确认已包含 `<流程中文KEY>`（与 `start_execute.py` 中 `curr_process` 完全一致；未开启前后台白名单自动跳过）。
- **入库与观远 BI 配置（`info.otherData`）**：核对 `otherData["<流程中文KEY>"]` 数据库映射与 `otherData["<流程中文KEY>_unique"]` 24 位观远数据集 `dsId`。
- **依赖与联调核对**：<注明“仅使用标准库及当前工程既有 `zbot` / `a*` / 本地工具模块，无额外 `pip` 依赖”，或列出新增第三方包及待补加签 `# TODO` 联调说明>。
````
