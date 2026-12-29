---
name: xinge-create
description: >-
  Develop brand-new, top-to-bottom sequential Xinge (信鸽 / zbot) RPA business sub-flows across any target platform via live Chrome DevTools MCP UI-triggered network capture, sibling reference flows, or web UI steps, and optionally initialize a new Xinge app scaffold.
  Trigger immediately when the user invokes `/xinge-create` or `xinge-create`, or asks to build a new Xinge RPA data-export sub-flow or initialize a Xinge RPA project skeleton.
---

# `/xinge-create` — 全新开发信鸽 RPA 业务子流程规约（v3.0 纵道原生风格 & 跨模型硬锁版）

本命令面向任意业务平台，按**信鸽生产级「单函数 `def start(...)` 从上至下顺序可读积木风格」**开发全新业务取数子流程（抓包唯一通过 **`chrome-devtools` MCP** 接管用户当前已登录 Chrome 浏览器，亦支持结合同目录参考流程、纯网页 UI 步骤或用户提供的报文，以及按需初始化四层应用骨架）。

---

## 一、共享核心底座寻址（`<CORE_DIR>`）与完整性自检

- **`<THIS_SKILL_DIR>`**：当前 `xinge-create/SKILL.md` 所在绝对目录；**`<CORE_DIR>`**：`<THIS_SKILL_DIR>/../xinge-rpa` 解析后的绝对路径。
- **前置检查**：若 `<CORE_DIR>/scripts/` 不存在，立即停止并提示用户：
  > 检测到同级共享底座目录 `xinge-rpa` 未安装（缺少 `<CORE_DIR>/scripts/`）。请将仓库 `skills/` 下的 `xinge-rpa` 核心底座与三个斜杠命令目录一并安装到同一 `skills/` 目录（或执行 `npx skills add XXXOUXINGYU/xinge-skill -g` 整仓安装）。
- **强制寻址**：一切内置脚本、参考手册与模板均以 `<CORE_DIR>` 拼接绝对路径，严禁假设 `cwd` 下存在对应目录。

---

## 二、四条不可违背的全局执行红线

### 红线 1：严格入参门禁（缺最小定位才追问，不因缺细项卡流程）

首句（含会话上下文）缺少以下任一项时，**严禁扫描工作区或跑 AST 脚本**，立即停止并输出【第五节 · 模板 A】：
1. **目标信鸽定位**：目标 `.py` 路径，或 `目标信鸽应用目录`（仅提平台/简称时用 `inspect_xinge_env.py --find "<关键词>"` 0.1 秒定位）。
2. **页面/需求或实现依据**：目标页面 URL/菜单路径（由 `chrome-devtools` MCP 接管抓包）、同目录参考 `.py`、明确纯网页 UI 步骤，或已提供的接口报文。

> **自动推导与最小读取预算**：未给中文流程 KEY 或日期粒度时按页面/报文自动推导并在交付卡片注明，严禁为此暂停；严禁全目录 `grep`/`glob` 或通读多个兄弟 `.py`（同目录兄弟流程**硬上限最多只读 1 个**，严禁翻阅 `a<19位数字>` 公共包源码）。

### 红线 2：100% 自主拍板零停顿直出落盘（彻底拔除“开发前求确认”八股暂停）

1. **默认零停顿一气呵成直出（含空白新应用自动补齐骨架）**：最小入参齐备后，**除目标同名正式 `.py` 文件物理已存在（仅用 1 句话询问是否覆写）外，严禁中途停下要求用户回复“确认”**！直接完成探测与完整抓包（遇懒加载组件自行滚动/切 Tab 抓全）→ 空白目录缺 `main.py`/`global_data.py`/`start_execute.py` 时自动补齐骨架（绝不覆盖已有文件、绝不碰 `_tools.json`）→ 生成正式模块 `.py` → `--mode file` 自检清零 → 安全增量接通 `start_execute.py` → `--mode project` 联调校验 → 输出交付卡片。
2. **点名封杀一切“借口求确认”停顿**：**严禁**以“页面无直接导出按钮需拉取 1~N 个接口/组件拼表”、“拟定流程中文 KEY 请确认”、“确认日期/累计快照口径”、“是否初始化四层骨架”、“缺少 `a*` 基础指令集”或“本机未注册 WPS COM”为由输出开发概要让用户回复确认（所有技术与口径决策由 Agent 自主拍板直接落盘，仅在最终交付卡片第 ① 段一句话注明即可）。

### 红线 3：接口抓取唯一锁定 `chrome-devtools` MCP & `R0/R6/R5/R1` 四级去 `# TODO` 破局阶梯

1. **抓取接口唯一锁定 `chrome-devtools` MCP，点名封杀一切替代工具与擅自降级**：
   - 除非用户明确要求改用其他工具，否则**严禁调用**宿主内置 `browser`、`computer-use` / `cua` / `js`（含 `cua.getState`）、`agent-browser`、`playwright` / `playwright-cli`、`camoufox`、Selenium、Puppeteer、Python 爬虫、另起 `chrome.exe --remote-debugging-port=...` 空白浏览器，以及检索/反编译前端混淆 `.js`（Webpack/Vite bundle）盲猜参数。
   - **双重确定性检测 + 极简 1~2 句卡点回报（0 代码写入、0 替代工具、0 退化 UI 点击流）**：核对 `inspect_xinge_env.py` 的 `chrome-devtools MCP 状态预检` 与当前会话可用工具表（有无 `list_pages` / `take_snapshot`）：
     - **未安装（`[MCP_MISSING]`）**：只输出 1 句询问：`未检测到 chrome-devtools MCP，需要我现在帮你自动配置吗？`（同意后按 `browser-capture-workflow.md` §1.1 增量配置含 `--autoConnect` 并告知重载）。
     - **缺少 `--autoConnect`（`[MCP_MISSING_AUTOCONNECT]`，严禁调 `list_pages` 防弹空白受控窗口！）**：只输出 1 句询问：`检测到当前 chrome-devtools MCP 缺少 --autoConnect 参数（调用会新开空白受控浏览器而非接管当前已登录窗口），需要我现在帮你补上吗？`（同意后增量向该配置文件 `args` 补入 `"--autoConnect"` 并告知重载 MCP）。
     - **连不上 Chrome（或 `list_pages` 仅返回 `about:blank` 空白受控窗口）**：`未连上你已登录的 Chrome：请关闭弹出的空白受控窗口，确认 Chrome ≥ 144 在 chrome://inspect/#remote-debugging 勾选允许远程调试、重载 MCP 并在浏览器点击「允许」后告诉我继续。`
     - **被宿主审批拦截**：`当前会话权限拦截了 chrome-devtools 工具调用，请放行该 MCP 工具权限后再继续（Codex 可在 ~/.codex/config.toml 的 [mcp_servers.chrome-devtools] 下添加 default_tools_approval_mode = "approve"）。`
2. **四级去 `# TODO` 加签破局阶梯（必达 `S3` 判据，≤ 4 次探测硬熔断）**：响应必须验证达 **`S3`**（有效业务 JSON 非空壳或 `PK\x03\x04` 合法表格流，警惕 `HTTP 200 + 0字节空 body` 静默风控，细则见 `browser-capture-workflow.md` §3）：
   - **第 0 级（同应用既有复用）**：优先复用 `inspect_xinge_env.py` 标出的同目录 `[推荐加签入口]`、本地既有 `.js` 资产、已装企业 `a*` 包，或优先读取唯一 1 个标有 `[含加签/鉴权参考]` 的同目录兄弟流程对齐加签写法；
   - **第 1 级（`R0` 消融）**：在已登录页 `evaluate_script` 剥离签名键/透传 Cookie/`localStorage` 凭证，达 `S3` 即省略签名（0 `# TODO`）；
   - **第 2 级（`R6` 页面主世界 XHR/`fetch` 原厂自动挂签）**：`R0` 被拒时，用无签名 `clean_url` 走页面主世界 XHR/`fetch` 验证原厂 SDK（`bdms`/`webmssdk` 等）是否自动补签并达 `S3`；**注意 `page.httpsend`/`downlaod` 运行在扩展隔离域，不会触发页面主世界拦截器（裸传 `clean_url` 真机必下出空表）**——命中 `R6` 时 JSON 接口必须用 `page.executescriptV3(..., wait=3)` 跑页面内自执行 `fetch`，二进制直下优先走 `R5` 取签后交 `httpsend`，或用 `executescriptV3` 在主世界 `fetch` 转 Base64 分片（≤48KB/片，防 `zweb` 单次 `recv` 截断）回传写盘；
   - **第 3 级（`R5` 原厂 SDK 显式借签）**：需 `page.downlaod`/`httpsend` 或本地 `requests` 时，只读枚举页面全局签名函数并用 3~5 行自执行闭包 `page.executescriptV3("(() => { ... })()")` 取签（禁裸写顶层 `return`、禁污染原生原型）；
   - **第 4 级（`R1` 标准摘要 / 跨应用现成资产兜底 vs 硬熔断留 `# TODO`）**：普通 MD5/SHA256/HMAC 用 `hashlib`/`hmac` 直写还原；若当前应用无加签且 `R0/R6/R5` 均未达 `S3`（或离线报文开发），先查探针报告是否列出「本机其他信鸽应用同平台加签兜底资产」——命中时用系统复制命令把对应 `*_sign.py` 与 `.js` 原样拷入当前应用（同步核对 `_lib.py`，**严禁读取/反混淆大 `.js` 或写 `jsdom` 补环境**）；单次任务在线探测 **≤ 4 次**（遇 429/验证码即停），仍未达 `S3` 才顺序留空 `# TODO: 请开发者在此补充 <参数名> 加签逻辑`（禁嵌套 `def`、禁抛 `NotImplementedError`），并在交付卡片注明已排除层级。

### 红线 4：`start_execute.py` 只增不改安全接通、禁碰 `a<19位数字>` 公共包、禁擅建 `*_utils.py`

1. **安全增量接通 `start_execute.py`**：目标存在 `start_execute.py` 且用户未要求暂不挂载时，通过 `--mode file` 后定点读顶部 `import` 与末尾 1 个调度块，**100% 沿用真实变量名、分隔线与实参签名**，只增不改存量块，并跑 `--mode project` 联调校验。
2. **目录洁净红线**：严禁触碰/修改或跨项目硬拷 `a<19位数字>` 公共包目录（公共包只能由用户在信鸽客户端引入），严禁创建/修改 `_tools.json`，严禁导入 `a<数字>.a<数字>.*`；严禁擅建 `*_utils.py`、`tests/` 离线单测或遗留 `tmp*` 临时目录（离线验证一律在系统临时目录进行并清理）。
3. **落盘与骨架边界**：默认直出正式模块 `<前缀>_<英文语义>.py`（仅显式声明暂不挂载时加 `_create_temp.py`）；目标目录缺少 `main.py`/`global_data.py`/`start_execute.py` 时**直接自动基于 `templates/app_scaffold/` 仅补齐缺失的这 3 个 `.py` 骨架文件（绝不覆盖已有文件、绝不碰 `_tools.json`，无需询问确认）**。

---

## 三、内置脚本 CLI 契约与按需加载资源（基于 `<CORE_DIR>`）

```bash
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --find "<平台或流程关键词>" [--root "<Xinge/project目录>"]
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的正式模块.py>" [--json]
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<目标信鸽应用目录>" [--json]
```

| 资源路径 | 读取时机 |
| :--- | :--- |
| `<CORE_DIR>/references/xinge-conventions.md` | 编码前必读：v3.0 单函数顺序积木规范、去模型口音硬锁、动态签名对齐与 `RP004` 幂等补列契约 |
| `<CORE_DIR>/references/zbot-and-packs-api.md` | 核对 `zbot` SDK（**`page.downlaod`**、`page.httpsend`、`page.executescriptV3`、`GLV_LOG`）与企业 `a*` 包签名 |
| `<CORE_DIR>/references/browser-capture-workflow.md` | **`chrome-devtools` MCP 抓包必读**（含代装配置、卡点话术、防扒 JS 与 `R0/R6/R5/R1` 破局细则） |
| `<CORE_DIR>/templates/flow_http_export.py.tpl` | **空白新应用（`is_blank_new_app: true`）HTTP 文件导出时强制必读**：唯一真相源单函数黄金骨架 |
| `<CORE_DIR>/templates/flow_json_to_excel.py.tpl` | **空白新应用且 API JSON 拉取转 Excel（数据看板/分页明细）时强制必读**：`LIST_dic_list` + `openpyxl` 全文本写盘黄金骨架 |
| `<CORE_DIR>/templates/flow_ui_automation.py.tpl` | **空白新应用且纯 UI 交互时强制必读**：单函数 `zbot.zweb` (`XPATH`/`ZPATH`) 交互导出模板 |
| `<CORE_DIR>/templates/app_scaffold/*.tpl` | 空白目录缺 `main.py`/`global_data.py`/`start_execute.py` 时自动读取并补齐缺失骨架（无需确认） |

---

## 四、精确分步执行 SOP

- **Step 1 · 入参门禁**：核对「目标信鸽定位」+「页面/需求或实现依据」，缺项立即输出【模板 A】并终止。
- **Step 2 · 只读环境探测与需求采集**：
  1. 运行 `inspect_xinge_env.py --xinge "<目标路径>"` 获取既有前缀、实际入口签名、主流日志风格、已装 `a*` 包与本地工具/加签模块（若提示非信鸽 19 位注册目录或缺少 `a8509353705923231744` 核心基础包，须在交付卡片中明确提醒先在信鸽客户端新建空项目/安装基础指令集）。
     - **【空白新应用黄金骨架对齐与自动初始化】**：若 `is_blank_new_app: true`，**按业务形态读取对应模板**（`flow_http_export.py.tpl` / `flow_json_to_excel.py.tpl` / `flow_ui_automation.py.tpl`），**对齐其外层单函数骨架、地道变量名（`_zd_flow_result` / `zd_directory` / `tem_date` / `execute_tag` / `zd_file_name` / `add_col`）与 `#if __name__ == '__main__':` 连续 8 行紧贴 `#` 测试桩；内部取数、拼表与循环形态完全按真实接口灵活编写（勿生搬硬套分页或多余转换）**；若缺 `main.py`/`global_data.py`/`start_execute.py`，直接自动基于 `templates/app_scaffold/` 补齐（默认透传可选 `shop_num`/`p_config`，绝不覆盖已有文件，无需暂停询问）；若缺 `a8509353705923231744` 基础包，照常落盘所有代码并仅在最终交付卡片第 ② 段提醒用户在客户端安装。
  2. 按依据采集契约：**分支 A（`chrome-devtools` 抓包）**读 `browser-capture-workflow.md`，未装/连不上/被拦截立即停在只读阶段用红线 3 精确 1~2 句回报，成功接管后真实操作 UI（含滚动页面/切换 Tab/点刷新触发懒加载组件，**未抓全目标组件真实请求前严禁中途停车交半成品，无导出按钮时直接抓数据接口自主拼表，严禁停下求确认**）触发查询与导出，遇加签走 `R0/R6/R5/R1` 四级破局；**分支 B（参考兄弟流/给定报文）**对齐签名并清除写死时间戳与租户 ID；**分支 C（纯网页 UI 点击）**仅用户明确要求或客观无数据接口时采用，严禁因抓包受阻擅自降级。
- **Step 3 · 单函数顺序直写生成（v3.0 纵道原生风格，细则见 `xinge-conventions.md` §3~§5）**：
  1. **去模型口音 & 原生减法**：禁 `from __future__ import annotations`、`typing`、类型注解、冗余 `class`、嵌套 `def` 闭包、开头网关式入参体检、`zipfile` 验 `.xlsx`、`NamedTemporaryFile`、密集 `isinstance(..., bool)`、过度 `try...except` 与裸 `except: pass`（`PY002`）；**严禁因本机无 WPS 预警就在业务代码手写 `winreg` 或 `_openpyxl_add_excel_col` 分支绕过官方 `add_excel_col`（`BYPASS_OFFICIAL_ADD_EXCEL_COL`）**；导出不依赖前置查询时不硬塞 `list` 查询；顶层极简（仅实际用到 `import` 防 `MT002`、`web = zweb()` 与可选 `FLOW_NAME`）；`<250` 行单函数按 `# 1.`~`# 6.` 顺序直写，失败直抛带 `[阶段名]` 与 `[:200]` 截断的 `ValueError`。
  2. **三类粒度、`RPA日期` 与动态对齐**：① 表内无日期列按天拆循环（`opt_difference_date` + `opt_increment_datetime`，禁读 `GLV_Z['_glv_日期对象']`），`'RPA日期': "'" + tem_date`；② 表内已有日期列整段导出（`end_date` 带时分秒统一 `23:59:59`，限跨度复用 `split_date_range`），`'RPA日期': f"'{start_date}~{end_date}"`；③ 无周期累计快照（无日期筛选）不拆天、固定取昨日 `snapshot_date`，`'RPA日期': "'" + snapshot_date`，**必须在注释写明“页面无时间筛选，忽略 `start_date`/`end_date` 固定取昨日累计快照”（防官方审查 `DQ004` 扣分），且 `deter_exe_msg` 传 `uni_ident='是'`（防 `back` 补数重复入库）**。第一跳 `page.goto(...)` 优先不含商户 ID 的通用入口/主域名，商户 ID 优先由 `start_execute.py` 透传（次选 `str(page.executescriptV3(...) or '')` 动态提取，禁写死单商户 URL）；对齐目标工程入口签名（含 `account` 防缺 `RP004-F`）/日志与 `[推荐加签入口]`（空白默认 5 参数 `start` + `GLV_LOG.p()`）。
  3. **5 锚点日志 & SDK/公共包排雷**：覆盖开跑/跳过、异步提交含 `task_id`、轮询降噪、文件落盘含字节数、补列入库区分**总行数与有效数据条数**（`zd_row_count < 2` 时打 `warning` 提示仅表头无有效数据，收尾打 `总行数={zd_row_count}（有效数据 {max(0, zd_row_count - 1)} 条）`）；**所有 HTTP 接口请求必打截断返回摘要**：非文件下载接口打 `resp.text[:300]` / `str(res)[:300]`（轮询按首轮/每 5 轮/完成打印），文件下载接口（带 `filename=` 的 `page.httpsend`/`page.downlaod`）承接返回值打 `str(dl_res)[:300]` 并加 `for _ in range(60):` 落盘轮询（`requests.get` 下载打 `status_code` 与字节数，不打二进制流；落盘异常为 `{`/`<` 时解码前 300 字节报错；**禁直打未截断 `.text` 防 `MT003`**）；下载前 `if os.path.exists(file_path): os.remove(file_path)`，落盘验非空及 2 行 `with open(file_path, 'rb') as f: head = f.read(300)` 非 `b'{'`/`b'<'`；直下固定 **`page.downlaod(...)`**，同源发包 `page.httpsend(..., func='httpthissend')`（及 `page.downlaod`）必配 `finally: page.web_data.pop('data', None)`；`wait_element` 等消失传 `waitType=1`；动态 UA 用 `page.get_user_agent()` 并去硬编码 `sec-ch-ua*`（`SC002`）；**`add_excel_col` 严禁传非空 `str_col`（底层 `excel_module.py` 遇数值必炸 `TypeError`）、无守卫 `flow_key=flow_name` 与 `end_excel=True`**，须双解包 `zd_row_count, zd_gauge_data` 透传 `data_storage`；`get_file_name` 须 `{flow_name}` 在前 `{shop_name}` 在后；路径用 `os.path.join`（`MT001`）。
  4. **资源保护、防科学计数法与 `#if __name__ == '__main__':` 单测桩**：`requests.*` 传 `timeout=30`/`120`；`page.goto` 留 `time.sleep(3~5)`；临时 `web.open` 放 `try...finally: page.close()`；纯 JSON 自建 `.xlsx` 或平台下载 `.csv`（禁调 WPS `excel_save` 防打开即截断长数字，先用 `csv` 按文本读入）统一用基础包标配 `openpyxl.Workbook()` 将单元格转 `'' if val is None else str(val)` 并设 `cell.number_format = '@'` 防科学计数法；`add_col` 严格对齐兄弟列（禁把筛选条件写入 Excel，`'RPA日期'` 必带前导 `'`）；入口明确 `return True/False`（禁隐式 `None`）；底部写**紧贴 `#` 无空格**的 `### 测试` 桩：**模式 A 以 `#if __name__ == '__main__':` 开头全部 8 行连续排成一整块**（框选取消注释直跑，防 `main.py` 导入误执行；日期动态取昨天，脱敏占位 `'示例旗舰店'`），模式 B 默认保留 `save_msg` 覆写与 `GLV_Z['_glv_数据存储'] = {'way': 0}` 防污染正式幂等库与入库，提交前保持全注释防 `PY008`。
- **Step 4 · 自检清零、安全增量接通与全工程联调**：
  1. 运行 `validate_xinge_flow.py --mode file --path "<生成的.py>" --json`；**只要含任何 `[ERROR]`、`MODEL_ACCENT_*`、`BYPASS_OFFICIAL_*`、`ADD_EXCEL_COL_*`、`UNCOMMENTED_MAIN_*`、`MT002_*`、`MT003_*`、`RP004_*`、`EXCESSIVE_*` 或 `SC002_*`，立刻就地返工重写直至 `0 ERROR, 0 WARN`**。
  2. 存在 `start_execute.py` 且未要求暂不挂载时，只增不改追加顶层 `import` 与末尾调度块，再跑 `validate_xinge_flow.py --mode project --xinge "<目标目录>" --json` 核验零新增 `[ERROR]`。
- **Step 5 · 三段式交付**：按【模板 B】输出交付卡片。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

```markdown
请补充新建信鸽子流程所需的最小定位信息：
1. **目标信鸽位置**：目标信鸽应用目录（将自动生成正式模块并安全增量接通 `start_execute.py`），或指定的目标 `.py` 文件路径
2. **页面/需求或实现依据**：目标页面 URL / 菜单操作路径（通过 `chrome-devtools` MCP 接管抓包）、同目录参考 `.py` 文件、明确纯网页 UI 步骤或接口报文（中文流程 KEY 与日期粒度可按页面自动推导）

示例：
- `/xinge-create 目标目录 D:\Xinge\App_35，网址 https://example.com/report/words，一级载体选择「全部」-> 自定义日期 -> 下载数据`
- `/xinge-create 在 D:\Xinge\App_95 新建店铺日账单，参考同目录 r_sales_theme.py 并通过 chrome-devtools 抓取导出接口实现`
```

### 模板 B：紧凑三段式交付卡片模板（单文件自检 + 全工程挂载校验通过后输出）

````markdown
### ① 落盘路径与 `start_execute.py` 接通摘要
- **已生成正式模块**：`<目标正式模块完整路径>`（已对齐目标工程入口签名并通过 `validate_xinge_flow.py --mode file` 静态合规自检，`0 ERROR, 0 WARN`）
- **已安全增量接通 `start_execute.py`**：已在顶部新增 `import <正式模块名>`，并在 `start_execute.py` 第 `L<起>~L<止>` 末尾追加调度块（精确挂载流程 KEY：`curr_process='<流程中文KEY>'`，存量调度块零改动，已通过 `--mode project` 全链路联调校验）
  *（注：若用户显式要求暂不挂载或目录尚无 `start_execute.py`，则在此改为标注“未改 `start_execute.py`”并按当前工程真实变量名提供待粘贴挂载片段。）*
- **口径与自动加固摘要**：<1~2 行说明所选数据粒度口径（分天/区间/昨日累计快照）、动态化时间戳与租户参数及 `'RPA日期'` 前导单引号；若含待补加签 `# TODO` 请**加粗标出行号、参数位置及已排除层级（R0/R6/R5）**。>

### ② IDE 刷新、双模式免 `param` 单测与本机环境预检
- **【如缺公共包必先操作】**：<若 `inspect_xinge_env.py` 或 `--mode project` 检出 `MISSING_LOCAL_PACK_DIR` / 缺 `a8509353705923231744`，在此首行**加粗提醒**：“当前目录尚未安装基础指令集，测试前请先在信鸽客户端引入「纵道基础流程指令集 (`8509353705923231744`)」与「纵道基础工具指令集 (`8499646584401379328`)」，否则运行将报 `ModuleNotFoundError`”；已安装则注明“基础指令集已就绪”。>
- **刷新 IDE 文件树**：请先在**信鸽客户端 IDE 刷新项目文件树**，确认新 `.py` 文件与 `start_execute.py` 变更已被加载（确保正常同步上传云端）。
- **零改业务正文双模式单测**：模块底部已预置 `#if __name__ == '__main__':` 包裹的紧贴 `#` 调试桩（防 `main.py` 导入误执行；上线前须保持全注释防 `PY008`）：
  - **模式 A（免后台 `param`）**：选中「模式 A」下方**连续 8 行**一键取消注释，无需改正文即可直测拉取落盘与补列；
  - **模式 B（真实账号免写库调试）**：将模式 A 中 `GLV_Z.update` 行替换为末尾 `paramItal` 两行并填入后台 `BASE65:` 参数（默认保留 `save_msg` 覆写与 `way=0` 防止污染正式幂等库与入库；需联调真入库再删这两处覆写）。
- **本机与项目目录预检**：<转述 `inspect_xinge_env.py` 检出的非 19 位注册目录、缺失 `a8509353705923231744` 核心基础包、WPS COM / Node `>= v22` 预警，无预警写“本机单测环境预检无异常”。>
- **端到端联调**：在信鸽后台 `config.应用流程` 填入 `<流程中文KEY>` 后，即可从 `main.py` → `start_execute.py` 端到端跑通。

### ③ 信鸽后台与环境核对清单
- **账号流程开关（`config.应用流程`）**：确认已包含 `<流程中文KEY>`（与 `start_execute.py` 中 `curr_process` 完全一致；未开启前后台白名单自动跳过）。
- **入库与观远 BI 配置（`info.otherData`）**：核对 `otherData["<流程中文KEY>"]` 数据库映射与 `otherData["<流程中文KEY>_unique"]` 24 位观远数据集 `dsId`。<若本次新建流程已知确切表头且总列数 `<= 30`，在此直接附上一段可直接粘贴后台的 `{"表名称": "<建议英文表名>", "字段对照表": {"<拼音缩写>": "<中文列名>", ..., "rpa_date": "RPA日期", "shop_name": "店铺名", "rpa_account": "RPA账号"}}` JSON 草案（超宽表省略草案防刷屏）。>
- **依赖与联调核对**：<注明“仅使用标准库及当前工程既有 `zbot` / `a*` / 本地工具模块，无额外 `pip` 依赖”，或列出新增第三方包及待补加签 `# TODO` 说明>。
````
