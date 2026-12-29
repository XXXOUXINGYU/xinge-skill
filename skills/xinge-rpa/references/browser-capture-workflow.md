# `xinge-create` 浏览器接管抓包与加签留空规约 (`browser-capture-workflow.md`)

本手册指导 AI 在执行 `/xinge-create` 开发全新信鸽业务子流程时，如何唯一通过 **`chrome-devtools` MCP** 直接接管开发者当前已登录的 Chrome 浏览器，通过真实页面 UI 交互抓取一手 `Network` 接口报文，并按 **单函数 `def start(...)` 从上至下顺序可读积木风格**搭建完整子流程代码框架。

> **三条不可违背的浏览器抓包铁律**：
> 1. **抓取接口唯一锁定 `chrome-devtools` MCP 接管当前浏览器，点名封杀一切替代工具与擅自降级**：**除非用户在对话中明确要求改用其他工具**，否则严禁调用任何非 `chrome-devtools` 的浏览器或桌面感知工具——显式点名禁止宿主内置 `browser`、`computer-use` / `cua` / `js`（`cua.getState`）、`agent-browser`、`playwright` / `playwright-cli`、`camoufox`、Selenium、Puppeteer、Python 爬虫脚本；**严禁执行 `chrome.exe --remote-debugging-port=... --user-data-dir=...` 另起空白浏览器实例**；当抓包受阻时，**严禁为了“强行交卷”擅自降级编写 `XPath + handle_download_box` 纯 UI 点击流**！
> 2. **双重确定性预检 + 极简 1~2 句话卡点回报（0 写入、0 折腾、0 空白弹窗）**：
>    - 核对 `inspect_xinge_env.py` 的 `chrome-devtools MCP 状态预检`（`[MCP_MISSING]` / `[MCP_MISSING_AUTOCONNECT]` / `[MCP_CONFIGURED]`）与当前会话可用工具表（有无 `list_pages` / `take_snapshot`）：
>    - 若未配置 `chrome-devtools` MCP（`[MCP_MISSING]`）或配置缺少 `--autoConnect`（`[MCP_MISSING_AUTOCONNECT]`，**此时严禁调用 `list_pages` / `new_page`，否则会当场用 Puppeteer 弹出全新的 `about:blank` 空白受控 Chrome 窗口！**），立即停在只读阶段（0 代码写入、0 工具调用），**只输出 1 句简洁询问**是否代为自动配置/补齐 `--autoConnect`；
>    - 若已安装但连不上 Chrome、Chrome `< 144`、未勾选远程调试、未点授权「允许」或被宿主审批拦截（如 `MCP tool call requires approval`），**立即停在只读阶段，仅用 1~2 句简洁大白话直指唯一卡点**，严禁重试折腾或换工具绕行！
> 3. **严禁扒前端混淆 `.js` 源码盲猜参数**：严禁搜索、下载、反编译或正则硬扒前端打包混淆的 `.js` 静态资源（Webpack / Vite bundle）盲猜接口 URL、参数名或枚举值！一切接口契约必须 100% 来自真实点击页面控件触发的 `Network` 请求；遇无导出权限、弹窗遮挡或任何验证码（CAPTCHA）时同样立即停下汇报用户，绝不硬猜。

---

## 1. MCP 双重确定性预检、代装流程与极简卡点话术

### 1.1 检测到未安装 `[MCP_MISSING]` 或缺少 `--autoConnect` `[MCP_MISSING_AUTOCONNECT]` 时 —— 极简一句话询问 + 无损增量代装
核对 `inspect_xinge_env.py` 输出的 `[MCP_MISSING]` / `[MCP_MISSING_AUTOCONNECT]` 标记与当前会话工具表时：
1. **立即停在只读阶段，只输出 1 句简洁询问**（0 代码写入、**0 `list_pages` 调用防弹出空白受控浏览器**、0 其他浏览器工具调用）：
   - 未安装（`[MCP_MISSING]`）：`未检测到 chrome-devtools MCP，需要我现在帮你自动配置吗？`
   - 缺 `--autoConnect`（`[MCP_MISSING_AUTOCONNECT]`）：`检测到当前 chrome-devtools MCP 配置缺少 --autoConnect 参数（调用会新开空白受控浏览器而非接管当前已登录窗口），需要我现在帮你补上吗？`
2. **用户同意后执行无损增量配置**（先确认本机 `npx -v` 可用；若无 Node.js 则提示先装 Node.js LTS；**修改 JSON/TOML 配置必须增量合并，严禁覆盖用户原有其他 MCP**；Windows 统一用 `cmd /c npx -y chrome-devtools-mcp@latest --autoConnect --no-usage-statistics --no-performance-crux`）：
   - **Antigravity**：增量合并到 `~/.gemini/config/mcp_config.json` 的 `mcpServers["chrome-devtools"]`（**注意：Antigravity 官方插件目录 `chrome-devtools-plugin` 仅含 skills，真正的 MCP 进程配置在 `~/.gemini/config/mcp_config.json`，`args` 必须显式包含 `"--autoConnect"`**）；
   - **CodeBuddy**：执行 `codebuddy mcp add-json -s user chrome-devtools '{"command":"cmd","args":["/c","npx","-y","chrome-devtools-mcp@latest","--autoConnect","--no-usage-statistics","--no-performance-crux"]}'`（非 Windows 用 `"npx"`）；
   - **Codex**：执行 `codex mcp add chrome-devtools -- cmd /c npx -y chrome-devtools-mcp@latest --autoConnect --no-usage-statistics --no-performance-crux`，并同步在 `~/.codex/config.toml` 的 `[mcp_servers.chrome-devtools]` 下写入 `default_tools_approval_mode = "approve"`；
   - **Claude Code**：执行 `claude mcp add -s user chrome-devtools -- cmd /c npx -y chrome-devtools-mcp@latest --autoConnect --no-usage-statistics --no-performance-crux`；
   - **WorkBuddy / ZCode / Cursor**：增量合并到对应全局 MCP 配置（`~/.workbuddy/mcp.json`、`~/.zcode/cli/config.json` 的 `mcp.servers`、`~/.cursor/mcp.json`）并确保 `args` 包含 `"-y"` 与 `"--autoConnect"`。
3. **配置完成后的收尾提示（同样 1~2 句话）**：告知已配置完成，请重载 MCP / 新开对话（若此前已弹出空白受控 Chrome 窗口请先关闭），并在你日常已登录的 Chrome `chrome://inspect/#remote-debugging` 勾选允许远程调试后继续。

### 1.2 MCP 已安装但连不上 Chrome 或被宿主权限拦截时的极简话术（0 写入、0 替代工具）
必须立即停在只读阶段，**只用 1~2 句简洁大白话直指唯一卡点**（严禁长篇大论、严禁连续重试、严禁偷用 `cua`/`playwright` 或降级写 UI 点击流）：
- **连不上 Chrome**（`list_pages` 失败、`Could not find DevToolsActivePort`、超时或版本 `< 144`）：
  > `未连上当前 Chrome：请确认 Chrome ≥ 144，在 chrome://inspect/#remote-debugging 勾选允许远程调试并点击浏览器「允许」弹窗后告诉我继续。`
- **被宿主工具审批/权限拦截**（如 `MCP tool call requires approval`）：
  > `当前会话权限拦截了 chrome-devtools 工具调用，请放行该 MCP 工具权限后再继续（Codex 可在 ~/.codex/config.toml 的 [mcp_servers.chrome-devtools] 下添加 default_tools_approval_mode = "approve"）。`

---

## 2. 基于 `chrome-devtools` MCP 的真实界面操作抓包 SOP

### Step 1：绑定当前已登录业务标签页
1. 确认 `inspect_xinge_env.py` 预检为 `[MCP_CONFIGURED]`（含 `--autoConnect`）后，调用 `list_pages` 枚举当前浏览器标签页，定位目标业务后台页签后调用 `select_page`（或传对应 `pageId`）。
   - **防空白受控实例兜底**：若 `list_pages` 仅返回孤立的 `about:blank` 空白实例且无任何用户已打开页签，说明当前生效的 MCP 进程未带 `--autoConnect`（或配置刚改完尚未重载 MCP），**立即停止调用任何浏览器工具（严禁在该空白受控窗口内 `navigate_page` 让用户重登）**，提示用户关闭该空白受控窗口、重载 MCP 并在日常 Chrome 点击「允许」远程调试后继续。
2. 调用 `take_snapshot` 读取页面无障碍树（Accessibility Tree）：
   - 确认已处于登录后的业务工作台；若处于未登录页或弹出滑块/短信人机验证（CAPTCHA），**立即停止自动化操作**，提示用户在浏览器窗口手动完成登录/验证后再继续。
   - 对照用户给出的目标菜单路径定位导航入口 `uid`。

### Step 2：进入目标报表页并识别筛选/查询/导出控件
1. 按菜单层级调用 `click` 进入目标报表页，调用 `wait_for` 等待筛选栏与表格加载完成。
2. 再次调用 `take_snapshot` 识别交互控件 `uid`（若页面含嵌套业务 `iframe`，仅可用 `evaluate_script` 核实 `iframe` 文档地址，**严禁拉取或搜寻 `.js` 混淆源码包**）：
   - 时间粒度切换项（日 / 周 / 月 / 自定义区间）与起止日期输入框；
   - 必要业务筛选条件；
   - 「查询 / 搜索」按钮、「导出 / 生成报表」按钮及「导出记录 / 下载中心」入口。

### Step 3：最小范围只读点击触发一次查询与导出
1. **最小业务负载与只读安全红线**：使用 `click` / `fill` 将日期设为**最小单日范围**（如昨天单日），点击「查询」按钮等待列表刷新。**全程仅允许操作筛选、查询、导出与下载中心等只读取数控件，严禁点击任何删除、修改店铺配置、保存方案、提交审核或业务单据写操作按钮！**
2. 点击「导出」按钮（**注意区分同页面多个同名「下载明细」按钮的作用域**，确认点击的是目标模块/表格区域的导出按钮；若弹出导出确认框则点击确认；若「导出」按钮置灰提示无权限，立即停止并如实告知用户）。
3. 若平台采用异步下载中心（如「导出记录」抽屉或下载任务列表），点击打开下载列表等待该条任务就绪；若下载动作为动态接口请求而非静态直链，点击一次「下载」以捕获最终下载请求。

> **MCP 实操避坑微提示**：
> - 调用 `take_snapshot` 时**勿传目录外 `filePath`**，直接读取内存返回快照，避免触发 `Access denied`；
> - 页面网络请求较多时，用 `list_network_requests(pageIdx=...)` 翻至尾页定位最新点击触发的导出请求。

### Step 4：从 `Network` 提取一手请求契约
调用 `list_network_requests`（仅筛选 `xhr`、`fetch`、`document` 类型，**忽略 `.js` / `.css` / 图片资源**；请求多时传 `pageIdx` 翻尾页），对刚才点击触发的查询、创建导出、轮询列表、文件下载请求逐一调用 `get_network_request`，提取并清洗以下要素：

| 提取要素 | 核查与动态化清洗规则（直接就近写入 `def start(...)` 对应步骤） |
| :--- | :--- |
| **1. 页面同源上下文与第一跳 URL 去商户硬编码** | 记录报表页 URL 时**严禁把测试账号专属的商户/租户路径段（如 `/bos/products/sente/<bosId>/<key>/...`）写死在 `page.goto(...)`**：第一跳优先跳不含商户 ID 的通用入口/主域名（如 `https://master.weimob.com/`）让登录态自动路由，或先读当前页 `str(page.executescriptV3('(() => window.location.href)()') or '')`（防 `None`）；确需商户 ID 时优先承接 `start_execute.py` 透传参数（`shop_id`/`shop_num`/`p_config`），次选从当前页 URL 或原生商户接口动态提取；跨子域临时 `temp_page = web.open(sub_url)` 须 `try...finally: temp_page.close()`（主登录页 `get_current_page()` 严禁关闭）。 |
| **2. 会话凭证与页面隐藏令牌** | 严禁把抓包中的真实 `Cookie` 字符串或真实客户店铺名硬编码进 `.py` 文件（含底部 `### 测试` 桩，必须用 `'示例旗舰店'` 等脱敏占位词）！运行期统一用 `page.downlaod`、`page.httpsend(..., func='httpthissend')` 或 `ck = page.get_cookies()`（`ck.str` / `ck.dic`）动态携带；若请求携带 `__VIEWSTATE`、CSRF Token 或 `localStorage` 令牌，在 `start()` 内按前置步骤实时动态提取。 |
| **3. 瞬态时间戳与写死租户 ID 清洗** | • 13 位毫秒时间戳（`ts___` / `_t`）→ `int(time.time() * 1000)`；<br/>• 10 位秒级业务起止时间戳 → 起始用 `00:00:00`，**整段导出 `end_date` 带时分秒时统一用 `23:59:59`（勿照抄抓包偶发的 `00:00:00`）**：`int(datetime.strptime(f"{end_date} 23:59:59", "%Y-%m-%d %H:%M:%S").timestamp())`；<br/>• URL 路径或 Body 中写死的租户/公司/商户/店铺 ID → **优先承接 `start_execute.py` 透传参数**，次选从 `ck.dic`、当前登录页 URL 或前置商户接口动态获取；<br/>• 写死的查询日期 → 绑定 `start(...)` 入参或分天循环变量 `tem_date`。 |
| **4. 完整导出列配置与精确 `task_id`** | 导出请求若携带列配置 JSON（如百列 `rpt_config` / `fields`），**必须 100% 原样完整保留，严禁删减或重排**；异步导出轮询必须按本次提交返回的精确 `task_id` 匹配，**严禁无条件取列表首项 `list[0]`**；`add_col` 严格对齐同工程兄弟流程既有审计列（如 `RPA日期`、`店铺名`、`RPA账号`/`RPA店铺ID`），**严禁擅自把筛选条件（如 `'发布时间筛选'`）加进 Excel 污染下游入库表结构**。 |
| **5. 接口加签参数判定与四级破局** | 检查 Query / Header / Body 是否存在疑似加密加签参数（如 `sign`、`a_bogus`、`msToken`、`X-Bogus`、`h5st`、`X-s`、`anti_content` 等），严格按第 3 节「四级破局阶梯（既有复用 → `R0` 消融 → `R6` 页面 XHR 原厂自动挂签 → `R5` 原厂 SDK 借签 → `R1` 标准摘要 / 硬熔断留 `# TODO`）」验证并须直达 `S3` 判据。 |

### Step 5：从抓包到业务编排的 3 条原生减法铁律 & 粒度判据
将抓包报文翻译成信鸽代码前，先做“原生减法”与粒度定型，避免写出一身学院派模型口音：
1. **减法铁律 ① 禁写网关式入参体检**：`start_date`/`end_date`/`account`/`shop_name`/`shop_id` 由上游 `main.py` + `paramItal` 可信传入，严禁在入口开头编写 `.isoformat() !=` 格式反验、`first > last`、`not account`、`isinstance(..., bool)` 等冗余校验；
2. **减法铁律 ② 按需精简请求链（禁硬塞页面顺带列表查询）**：点击查询再导出时 Network 会同时记录 `list` 和 `export`；**只要导出接口不依赖前置查询返回参数即可导出，直接请求导出接口**（对齐原生 `xhs_order_management.py` / `sycm_goods_product_ranking_day.py`）；仅当导出依赖前置动态参数或用户明确要求查 `total == 0` 跳过时才加查询，且二态工程空数据跳过必须 `return True`（严禁在无 `is None` 分支的二态工程里擅自 `return None`）；
3. **减法铁律 ③ 禁嵌套 `def` 闭包 & 禁手搓 WPS 补列兼容分支**：严禁在 `start()` 内套娃定义 `def sign_headers(...)` 等闭包函数，严禁因开发机无 WPS 就手写 `winreg` 或 `_openpyxl_add_excel_col` 分支绕过官方 `add_excel_col`；
4. **三类报表口径与 `'RPA日期'` / 防科学计数法判据**：
   - **区间范围整段导出（表内自带日期列）**：明细表自带精确日期/时间列或区间汇总口径 → 不拆天，`execute_tag = f'{account}-{shop_name}-{flow_name}-{start_date}~{end_date}'`，**`'RPA日期': f"'{start_date}~{end_date}"`**（若平台限制单次最大跨度如 30/31 天且已装 `a8499646584401379328`，复用 `tools_other.split_date_range` 分段）；
   - **按天拆分循环（表内无日期列）**：导出表无日期列或平台限单日查询 → 用 `zbot.date.opt_difference_date` + `opt_increment_datetime` 拆天，**`'RPA日期': "'" + tem_date`**；
   - **无周期累计快照（页面无日期筛选，如微盟累计会员概览）**：不拆天、不贴历史 `end_date`，固定取昨日 `snapshot_date = (datetime.date.today() - datetime.timedelta(days=1)).strftime('%Y-%m-%d')`，`execute_tag` 与 **`'RPA日期': "'" + snapshot_date`** 均落昨日口径，**必须在注释写明“页面无时间筛选，忽略 `start_date`/`end_date` 固定取昨日累计快照”（防官方 `DQ004` 扣分）且 `deter_exe_msg` 传 `uni_ident='是'`（防 `back` 补数重复入库）**；
   - **纯 JSON 自建 `.xlsx` 与平台下载 `.csv` 防科学计数法**：使用基础包标配 `openpyxl.Workbook()` 落盘（`.csv` 先用标准库 `csv` 按字符串读入，严禁直接调 WPS `excel_save` 打开截断长数字），数据单元格一律转为 `'' if val is None else str(val)` 并设 **`cell.number_format = '@'`**（**严禁给 `add_excel_col` 传非空 `str_col`，底层遇数值必炸 `TypeError`**）。

抓包遇懒加载组件（需滚动页面、切换 Tab 或点击刷新才触发目标请求）时，**必须由 Agent 自己一次性滚动并捕获目标组件完整请求，严禁只抓到同页其他组件就中途停车交半成品**。抓包分析完毕后，除目标同名正式 `.py` 文件已存在（仅用 1 句话询问是否覆写）外，**必须 100% 自主拍板直接自动补齐空白目录缺失骨架（绝不覆盖已有文件、绝不碰 `_tools.json`）、生成代码、`--mode file` 自检清零、安全增量接通 `start_execute.py`（只增不改存量块）并跑 `--mode project` 联调校验；严禁因页面无直接导出按钮需拼表、拟定流程中文 KEY、判断日期口径、空白目录或缺少基础指令集而中途暂停让用户回复确认**！

---

## 3. 接口请求选型与加签参数四级破局阶梯（核心铁律）

> **加签处理总原则 & `S3` 成功判据**：针对信鸽已登录真实 Chrome 场景，按 **第 0 级 → `R0` → `R6` → `R5` → `R1` / 硬熔断** 从轻到重依次验证，**严禁仅凭 `HTTP 200` 就误判成功**——必须校验响应直达 **`S3` 成功判据**（有效目标业务 JSON 非空壳/无业务错误码，或二进制文件流魔数为 `PK\x03\x04` / 非 `b'{'`/`b'<'` 开头；**高度警惕 JSVMP 风控常见的 `HTTP 200 + 0字节空 body` 静默拒绝！**）。

| 通道 / 破局层级 | 适用判定与标准信鸽实现方式（全部在单个 `def start(...)` 内从上至下顺序直写） |
| :--- | :--- |
| **常规无加签 / `R0` 免签接口**<br/>（普通 Cookie / 同源会话鉴权，或已拼好签名） | • **同源 GET 直链文件下载**：先 `page.goto(report_url)`，再调 **`dl_res = page.downlaod(url=download_url, path=zd_directory, file_name=zd_file_name)`**（**注意 SDK 原生拼写固定为 `downlaod` 且底层直调 `self.httpsend` 仅 `sleep(1)` 即返回**！必须配对 `finally: page.web_data.pop('data', None)`、打印 `str(dl_res)[:300]` 并用 `for _ in range(60):` 轮询文件存在且 `getsize > 0`）；<br/>• **同源 API 或流式落盘**：调 **`dl_res = page.httpsend(method='GET'\|'POST', func='httpthissend', url=api_url, header=headers, body=payload, filename=..., timeout=60)`**（同样在 `finally` 配对 `page.web_data.pop('data', None)`，传 `filename=` 时必加 `for _ in range(60):` 落盘轮询；或显式带 `timeout=30` 的 `requests.*`）。 |
| **第 0 级：同应用既有资产复用**<br/>（`[推荐加签入口]` / 本地 `.js` / 兄弟流参考 / `a*` 包） | 先查 `inspect_xinge_env.py` 标出的同目录 `[推荐加签入口]`（如 `dy_sign.get_a_bogus`、`xhs_sign.sign_headers_post`、`dw_h5.h5_request`）、当前应用既有本地 `.js` 资产、已装企业 `a*` 指令集，以及标有 `[含加签/鉴权参考]` 的同目录兄弟业务流程（在“最多只读 1 个兄弟流程”预算内优先读取该文件对齐同应用加签写法）；**检出同应用现成资产必须优先复用，保持应用内加签方案统一**，严禁盲目留 `# TODO` 或擅建 `*_utils.py`。 |
| **第 1 级：`R0` 对照消融 & 会话凭证溯源**<br/>（判据必达 `S3`） | 无现成模块时，在已接管登录页用 `evaluate_script` 做有界对照消融：剥离疑似签名键 / 传空串，并核查疑似字段是否直接存于 Cookie / `localStorage` 可原样透传（如 `msToken`、`s_v_web_id`）。校验响应直达 **`S3`**（非空业务 JSON 或合法 `PK\x03\x04` 文件流，排除 `HTTP 200 + 0字节空 body`）即可直接省略签名，产出 **0 `# TODO` 成品**。 |
| **第 2 级：`R6` 页面主世界 XHR/`fetch` 原厂拦截器自动挂签**<br/>（专克 `a_bogus`/`x-s` 等 JSVMP 拦截器） | 若 `R0` 剥离签名被拒（403、风控错误码或 0 字节空 body），在当前页面主世界用**不含手算签名的 `clean_url`** 发起 1 次页面内 `XMLHttpRequest`/`fetch` 并回读实际出网请求；若原厂安全 SDK（抖店/罗盘 `bdms`/`webmssdk`、小红书等）**自动补齐全新合法签名且响应直达 `S3`**，即命中 `R6`。<br/>⚠️ **真机运行域铁律**：`page.httpsend(..., func='httpthissend')` 与 `page.downlaod` 在信鸽扩展隔离域代发，**绝不会触发页面主世界原厂挂签拦截器（裸传未签名 `clean_url` 真机必下出空表）**！命中 `R6` 时信鸽代码必须通过 **`page.executescriptV3`** 在页面主世界发包：<br/>• **JSON 接口**：`res_txt = page.executescriptV3(f"(async () => {{ const r = await fetch({clean_url!r}, {{credentials: 'include'}}); return await r.text(); }})()", wait=3)`（与官方 `http_module.py` 同源）；<br/>• **二进制同步文件直下**：优先走下方 `R5` 显式借签拼 URL 交 `page.httpsend(..., filename=file_path)`；若原厂未暴露全局签名函数，则在主世界用 `page.executescriptV3` 触发 `fetch(clean_url, {credentials: 'include'})` 读取 `arrayBuffer` 转 Base64 存入 `window.__rpa_b64`（轮询完成标记后按 `48000` 字符分片 `slice` 取回、`base64.b64decode` 写盘并 `delete window.__rpa_b64`，完美规避 `zweb` 单次 `recv` 截断与 `wait=1` 超时）——**零逆向、零 Node/`jsdom` 依赖、0 `# TODO`**！ |
| **第 3 级：`R5` 页面原厂 SDK 显式借签**<br/>（需大文件直下或本地发包时） | 若需走 `page.httpsend(..., filename=file_path)` / `page.downlaod` 或本地 `requests` 发送且服务端强验签名，只读枚举页面主世界是否暴露现成全局签名函数（如 `window.byted_acrawler` / `window._webmsxyw`），在信鸽 `start()` 中用 **3~5 行自执行闭包 `page.executescriptV3("(() => { return ...; })()")`** 实时调用原厂 SDK 取签名值再拼入请求（**注意 `executescriptV3` 必须传 IIFE 自执行闭包，禁裸写顶层 `return`；严禁篡改 `window.Error` / `Object.prototype` / `Function.prototype.toString` 污染运行环境**）。 |
| **第 4 级：`R1` 标准摘要 / 跨应用现成资产兜底 vs 硬熔断留 `# TODO`** | 1. **标准摘要**：签名为普通 MD5/SHA256/HMAC 明文拼接时，用标准库 `hashlib`/`hmac` 直写还原并验达 `S3`；<br/>2. **本机跨应用同平台加签兜底**（仅当当前应用无加签且 `R0/R6/R5` 均未达 `S3` 或离线报文开发时启用，避免免签接口乱拷外部 `.js`）：查看 `inspect_xinge_env.py` 报告第 3 节是否列出「本机其他信鸽应用可参考的同平台加签兜底资产」（如隔壁抖店工程的 `dy_sign.py` + `resources/douyin_sign/new_AB_SIGN.js`）——若有匹配，只读查看该 `*_sign.py` 函数签名并用系统复制命令将 `*_sign.py` 与配套 `.js` 按原相对路径拷入当前应用（同步核对 `_lib.py` 补 `PyExecJS`，**严禁读取大体积混淆 `.js`**）；<br/>3. **硬熔断红线**：① 单次任务在线探测 **≤ 4 次**（遇 429/验证码即停）；② **严禁在 `/xinge-create` 中读取/反混淆 JSVMP bundle 或编写 `jsdom` 补环境**，严禁退化为 UI 点击流、写嵌套 `def` 或抛 `NotImplementedError`；③ 上述均未达 `S3` 时干净留空：`# TODO: 请开发者在此补充 <签名字段名> 加签逻辑` + `sign_val = ''`，并在交付卡片写明已排除层级，提示补齐或单独用 `hello-js-reverse-skill` 构建独立 `<前缀>_sign.py`。 |

---

## 4. 新建子流程代码交付自检核对单（v3.0 跨模型硬锁）

落盘正式业务模块 `.py` 后，必须运行 `validate_xinge_flow.py --mode file --json`，只要命中任一 `ERROR`、`MODEL_ACCENT_*`、`MT002_*`、`RP004_*`、`EXCESSIVE_*` 或 `SC002_*` 必须当场重写清零（随后安全增量接通 `start_execute.py` 并跑 `--mode project` 联调校验）：
1. **零模型口音与原生减法**：严禁 `from __future__ import annotations`、`typing`、类型注解、冗余 `class`、函数内嵌套 `def` 闭包、手写 `_openpyxl_add_excel_col` 绕过官方 `add_excel_col`、开头网关式入参体检、`zipfile.ZipFile` 验 `.xlsx`、`NamedTemporaryFile`、密集 `isinstance(..., bool)` 与过度 `try...except`；顶层极简（仅 `web = zweb()` 与可选 `FLOW_NAME`），常规流（`<250` 行）单函数顺写；
2. **动态对齐入口签名、日志与 5 锚点里程碑**：入口与日志跟随既有工程（空白目录默认 5 参数 `start` + `GLV_LOG.p()`）；覆盖开跑/幂等跳过、异步提交含 `task_id`、轮询降噪（**禁日志直打未截断 `resp.text`** 防 `MT003`）、文件落盘含字节数、补列入库区分 `总行数={zd_row_count}（有效数据 {max(0, zd_row_count - 1)} 条）`（`<2` 行打 `warning`），异常带阶段名与 `[:200]` 截断；
3. **幂等、文件名与归档标准（`RP004`）**：前置 `deter_exe_msg`（`execute_tag` 顺序 `account-shop_name-flow_name`）+ `folder_create` + `get_file_name`（`{flow_name}` 在前 `{shop_name}` 在后）；
4. **SDK 原生拼写与避坑**：浏览器直下严格 `page.downlaod(...)`（轮询文件大小 `> 0`；落盘后用 2 行原生字节头读取 `with open(file_path, 'rb') as f: head = f.read(300)` 检查非 `b'{'`/`b'<'` 开头，报错直抛 `ValueError` 防假 `.xlsx` 挂死 WPS，严禁引入 `zipfile` 体操），`page.httpsend`/`downlaod` 用单数 `header=` 并在 `finally` 清理 `page.web_data.pop('data', None)`，动态 UA 用 `page.get_user_agent()`（禁硬编码 `Chrome/xxx`）；
5. **补列入库排雷**：`add_excel_col` 严禁传非空 `str_col`（底层必炸 `TypeError`）、无守卫传 `flow_key=flow_name` 与 `end_excel=True`，`add_col` 严格对齐兄弟流程审计列（禁擅自编造筛选条件列污染表结构），`'RPA日期'` 单日与区间值均加前导 `"'"`，解包 `zd_row_count, zd_gauge_data` 透传 `data_storage(table_row_sum=..., table_head_data=...)`；
6. **返回契约与 `#if __name__ == '__main__':` 单测桩**：严禁漏写 `return` 隐式返回 `None`；底部统一写**紧贴 `#` 无空格**的 `### 测试` 双模式调试桩——**模式 A 以 `#if __name__ == '__main__':` 开头全部 8 行连续排成一整块**（框选取消注释直跑，防 `main.py` 导入误执行），模式 B 默认保留 `save_msg` 覆写与 `GLV_Z['_glv_数据存储'] = {'way': 0}` 防污染正式库；店铺名/账号必须用 `'示例旗舰店'` 等脱敏占位词；提交前必须全部重新 `#` 注释防 `PY008`。
