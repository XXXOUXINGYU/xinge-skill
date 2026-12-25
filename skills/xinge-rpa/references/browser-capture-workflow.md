# `xinge-create` 浏览器接管抓包与加签留空规约 (`browser-capture-workflow.md`)

本手册指导 AI 在执行 `/xinge-create` 开发全新信鸽业务子流程时，如何唯一通过 **`chrome-devtools` MCP** 直接接管开发者当前已登录的 Chrome 浏览器，通过真实页面 UI 交互抓取一手 `Network` 接口报文，并按 **单函数 `def start(...)` 从上至下顺序可读积木风格**搭建完整子流程代码框架。

> **三条不可违背的浏览器抓包铁律**：
> 1. **抓取接口唯一锁定 `chrome-devtools` MCP 接管当前浏览器**：严禁使用 Playwright、Selenium、Puppeteer、内置其他浏览器工具或 Python 爬虫脚本抓包；**严禁执行 `chrome.exe --remote-debugging-port=... --user-data-dir=...` 另起空白浏览器实例**（开发者登录态与插件均在当前正在运行的日常 Chrome 中，必须通过 `--autoConnect` 直接接管）。
> 2. **未安装 MCP 时主动询问代装；版本不符或未开调试开关时立即提示用户，绝不死磕**：
>    - 若当前会话工具列表中**未检测到 `chrome-devtools` MCP 工具**（未安装/未启用），**先礼貌询问用户是否需要帮你一键安装配置**（严禁未经同意私自改配置，也严禁换其他工具硬抓）；
>    - 若 MCP 已安装但首次调用 `list_pages` 连接失败、报 `Could not find DevToolsActivePort`、超时，或检测到用户 Chrome 版本低于 **Chrome 144**、尚未开启远程调试开关、尚未点击授权弹窗「允许」，**必须立即停止一切重试、重启浏览器或绕行折腾**，直接按第 1 节标准话术提示用户完成后再继续！
> 3. **严禁扒前端混淆 `.js` 源码盲猜参数**：严禁搜索、下载、反编译或正则硬扒前端打包混淆的 `.js` 静态资源（Webpack / Vite bundle）盲猜接口 URL、参数名或枚举值！一切接口契约必须 100% 来自真实点击页面控件触发的 `Network` 请求；遇无导出权限、弹窗遮挡或任何验证码（CAPTCHA）时同样立即停下汇报用户，绝不硬猜。

---

## 1. MCP 安装自检、代装流程与「绝不死磕」用户指引

### 1.1 检测到未安装 `chrome-devtools` MCP 时 —— 主动询问并协助一键配置
当发现当前客户端工具列表中没有 `chrome-devtools` MCP（例如无 `list_pages` / `list_network_requests` 工具）时：
1. **先询问确认**：暂停抓包并直接询问用户：
   > “检测到当前 AI 客户端尚未安装或启用 `chrome-devtools` MCP，是否需要我现在帮你自动配置（采用 `--autoConnect` 直接接管当前 Chrome 模式）？”
2. **用户同意后执行无损增量配置**（先确认本机 `npx -v` 可用；若无 Node.js 则提示用户先装 Node.js LTS；**修改任何 JSON/TOML 配置文件时必须先读取原文件做增量合并，严禁覆盖用户原有的其他 `mcpServers`！**）：
   - **Antigravity**：优先引导启用插件市场的官方 **Chrome DevTools** 插件，或增量合并写入 `~/.gemini/config/mcp_config.json` 的 `mcpServers["chrome-devtools"]`；
   - **Claude Code**：执行 `claude mcp add chrome-devtools -s user -- npx -y chrome-devtools-mcp@latest --autoConnect`（Windows 下若报 `npx` 启动失败则用 `cmd /c npx -y chrome-devtools-mcp@latest --autoConnect`）；
   - **Codex**：执行 `codex mcp add chrome-devtools -- npx -y chrome-devtools-mcp@latest --autoConnect`（或增量写入 `~/.codex/config.toml` 的 `[mcp_servers.chrome-devtools]`）；
   - **WorkBuddy / CodeBuddy / 其他标准 MCP 客户端**：定位客户端全局 MCP 配置文件（如 `~/.workbuddy/mcp.json`、`~/.codebuddy/mcp.json` 或客户端设置目录中的 MCP 配置文件），在 `mcpServers` 下增量添加：
     ```json
     "chrome-devtools": {
       "command": "npx",
       "args": ["-y", "chrome-devtools-mcp@latest", "--autoConnect"]
     }
     ```
     *（注：Windows 客户端若直接调 `npx` 找不到可执行文件，可将 `"command"` 设为 `"cmd"`，`"args"` 设为 `["/c", "npx", "-y", "chrome-devtools-mcp@latest", "--autoConnect"]`。）*
3. **配置完成后的收尾提示**：告知用户配置文件已写入，请**在客户端刷新/重载 MCP 服务（或重开当前对话）**使工具挂载生效，同时顺手完成下方 1.2 的 Chrome 远程调试勾选即可开始抓包。

### 1.2 标准接管前置条件（无需命令行，不新开浏览器）
`chrome-devtools` MCP（`--autoConnect` 模式）接管当前 Chrome 需满足：
1. 本机正在运行的 Chrome 版本为 **Chrome 144 及以上**；
2. 用户已在当前 Chrome 地址栏打开 **`chrome://inspect/#remote-debugging`**，并勾选 **`Allow remote debugging for this browser instance`**；
3. AI 首次调用 `list_pages` 发起连接时，用户在 Chrome 弹出的授权提示框中点击 **「允许（Allow）」**。

### 1.3 MCP 已安装但连接失败时的标准提示话术（立即停止，绝不死磕）
当调用 `list_pages` 失败（如 `Could not find DevToolsActivePort`、连接被拒绝、返回空空白配置实例或超时）时，**严禁连续重试或执行终端命令干预用户浏览器**，直接向用户输出以下提示并等待用户回复：

```markdown
当前无法通过 `chrome-devtools` MCP 接管你的 Chrome 浏览器，请按以下 3 步检查完成后告知我继续（无需重启或新开空白浏览器）：
1. **确认 Chrome 版本**：需为 **Chrome 144+**（可在 `chrome://settings/help` 查看）；
2. **开启远程调试按钮**：在当前已登录业务后台的 Chrome 地址栏输入 `chrome://inspect/#remote-debugging`，勾选 **`Allow remote debugging for this browser instance`**；
3. **点击允许授权**：客户端 MCP 配置使用 `chrome-devtools-mcp@latest --autoConnect`，首次连接时请在 Chrome 弹出的提示框中点击 **「允许（Allow）」**。
```

---

## 2. 基于 `chrome-devtools` MCP 的真实界面操作抓包 SOP

### Step 1：绑定当前已登录业务标签页
1. 调用 `list_pages` 枚举当前浏览器标签页，定位目标业务后台页签后调用 `select_page`（或传对应 `pageId`）。
2. 调用 `take_snapshot` 读取页面无障碍树（Accessibility Tree）：
   - 确认已处于登录后的业务工作台；若处于未登录页或弹出滑块/短信人机验证（CAPTCHA），**立即停止自动化操作**，提示用户在浏览器窗口手动完成登录/验证后再继续。
   - 对照用户给出的目标菜单路径定位导航入口 `uid`。

### Step 2：进入目标报表页并识别筛选/查询/导出控件
1. 按菜单层级调用 `click` 进入目标报表页，调用 `wait_for` 等待筛选栏与表格加载完成。
2. 再次调用 `take_snapshot` 识别交互控件 `uid`（若页面含嵌套业务 `iframe`，仅可用 `evaluate_script` 核实 `iframe` 文档地址，**严禁拉取或搜寻 `.js` 混淆源码包**）：
   - 时间粒度切换项（日 / 周 / 月 / 自定义区间）与起止日期输入框；
   - 必要业务筛选条件；
   - 「查询 / 搜索」按钮、「导出 / 生成报表」按钮及「导出记录 / 下载中心」入口。

### Step 3：最小范围真实点击触发一次查询与导出
1. **最小业务负载原则**：使用 `click` / `fill` 将日期设为**最小单日范围**（如昨天单日），点击「查询」按钮等待列表刷新。
2. 点击「导出」按钮（若弹出导出确认框则点击确认；若「导出」按钮置灰提示无权限，立即停止并如实告知用户）。
3. 若平台采用异步下载中心（如「导出记录」抽屉或下载任务列表），点击打开下载列表等待该条任务就绪；若下载动作为动态接口请求而非静态直链，点击一次「下载」以捕获最终下载请求。

### Step 4：从 `Network` 提取一手请求契约
调用 `list_network_requests`（仅筛选 `xhr`、`fetch`、`document` 类型，**忽略 `.js` / `.css` / 图片资源**），对刚才点击触发的查询、创建导出、轮询列表、文件下载请求逐一调用 `get_network_request`，提取并清洗以下要素：

| 提取要素 | 核查与动态化清洗规则（直接就近写入 `def start(...)` 对应步骤） |
| :--- | :--- |
| **1. 页面同源上下文与多域归属** | 记录报表页 URL：信鸽代码中先 `page = web.get_current_page()` + `page.goto(report_url)` 激活同源上下文；若跨子域需临时 `temp_page = web.open(sub_url)`，**必须包裹 `try...finally: temp_page.close()`**（主登录页 `get_current_page()` 严禁关闭）。 |
| **2. 会话凭证与页面隐藏令牌** | 严禁把抓包中的真实 `Cookie` 字符串硬编码进 `.py` 文件！运行期统一用 `page.downlaod`、`page.httpsend(..., func='httpthissend')` 或 `ck = page.get_cookies()`（`ck.str` / `ck.dic`）动态携带；若请求携带 `__VIEWSTATE`、CSRF Token 或 `localStorage` 令牌，在 `start()` 内按前置步骤实时动态提取。 |
| **3. 瞬态时间戳与写死租户 ID 清洗** | • 13 位毫秒时间戳（`ts___` / `_t`）→ `int(time.time() * 1000)`；<br/>• 10 位秒级业务起止时间戳 → `int(datetime.strptime(f"{tem_date} 00:00:00", "%Y-%m-%d %H:%M:%S").timestamp())`（日末用 `23:59:59`）；<br/>• URL/Body 中写死的租户/公司/店铺 ID → 改为从 `ck.dic` 或前置用户信息接口动态获取；<br/>• 写死的查询日期 → 绑定 `start(...)` 入参或分天循环变量 `tem_date`。 |
| **4. 完整导出列配置与精确 `task_id`** | 导出请求若携带列配置 JSON（如百列 `rpt_config` / `fields`），**必须 100% 原样完整保留，严禁删减或重排**；异步导出轮询必须按本次提交返回的精确 `task_id` 匹配，**严禁无条件取列表首项 `list[0]`**。 |
| **5. 接口加签参数判定** | 检查 Query / Header / Body 是否存在加密加签参数（如 `sign`、`a_bogus`、`X-Bogus`、`h5st`、`X-s`、`anti_content` 等），严格按第 3 节规则处理。 |

### Step 5：无歧义直出正式模块并接通 `start_execute.py`（条件确认机制）
抓包分析完毕后，若目标正式模块尚不存在且无导出入口/业务口径歧义，**直接进入代码生成、单文件自检、安全增量接通 `start_execute.py`（只增不改存量块）与全工程联调校验，不中途暂停等确认**；仅当目标指向已有正式 `.py` 文件、空白目录需询问是否初始化骨架、存在互斥业务口径分歧或用户显式要求先看方案时，才先输出 1 次条件确认单等待用户拍板。

---

## 3. 接口请求选型与加签参数处理边界（核心铁律）

> **加签处理总原则**：**如果涉及加签，且当前工程的企业 `a*` 包与本地既有模块中没有现成加签方法，绝对不要让 AI 自行去解决、试错绕过或编写加签逻辑！直接留空标注 `# TODO` 让开发者完善，AI 的核心任务是把整个子流程从上到下的完整顺序代码框架无 Bug 地搭起来。**

| 接口类型 | 标准信鸽实现方式（全部在单个 `def start(...)` 内从上至下顺序直写） |
| :--- | :--- |
| **1. 常规无加签接口**<br/>（普通 Cookie / 同源会话鉴权） | • **同源 GET 直链文件下载**：先 `page.goto(report_url)`，再调 **`page.downlaod(url=download_url, path=zd_directory, file_name=zd_file_name)`**（**注意 SDK 原生方法名拼写就是 `downlaod`，严禁写成 `download`！**）；<br/>• **同源 API 请求或带自定义头流式落盘**：调 **`page.httpsend(method='GET'\|'POST', func='httpthissend', url=api_url, header=headers, body=payload, filename=..., timeout=30)`**（或显式带 `timeout=30` 的 `requests.*`）。 |
| **2. 带加签接口 —— 当前工程已有现成方法**<br/>（`inspect_xinge_env.py` 查到已装 `a*` 企业包或同目录本地模块已提供对应加签函数） | 直接 `import` 现成的企业 `a*` 指令包函数或同目录既有加签模块方法（**严禁擅自新建 `*_utils.py`**），与同工程兄弟流程保持一致。 |
| **3. 带加签接口 —— 企业包与当前工程无现成方法**<br/>（需平台专属签名，但本地无现成封装） | 1. **严禁 AI 自行解决加签问题**：不尝试不带签名的试错绕过、不逆向前端混淆 JS、不编造假加密函数、**绝不擅自退化为脆弱的页面 UI 元素点击流**；<br/>2. **100% 搭好完整子流程顺序代码框架**：将对齐目标工程的入口签名、网页接管、`page.get_user_agent()`、目录与文件名创建、按日/按段循环、`deter_exe_msg` 幂等判断、真实抓包清洗后的 URL / Headers / Payload 拼装、响应解析与异步任务轮询、下载落盘、`add_excel_col`（不传 `flow_key`，解包 `zd_row_count, zd_gauge_data`）、`data_storage`、`save_msg` 以及底部全注释调试块全部写完整；<br/>3. **签名变量直接留空并标明 `# TODO`**：<br/>`# TODO: 请开发者在此补充 <签名字段名> 加签逻辑`<br/>`sign_val = ''`<br/>（注：若抓包中观察到页面挂载了现成全局签名函数或动态鉴权头，可在交付卡片建议开发者后续用 `page.executescriptV3` / `page.start_listen_request` 复用，但 AI 绝不擅自逆向混淆 JS）<br/>4. 在**三段式交付卡片**中明确指出 `# TODO` 所在行号与字段名，交由开发者补充加签后直接联调。 |

---

## 4. 新建子流程代码交付自检核对单（v3.0 跨模型硬锁）

落盘正式业务模块 `.py` 后，必须运行 `validate_xinge_flow.py --mode file --json`，只要命中任一 `ERROR`、`MODEL_ACCENT_*`、`MT002_*`、`RP004_*`、`EXCESSIVE_*` 或 `SC002_*` 必须当场重写清零（随后安全增量接通 `start_execute.py` 并跑 `--mode project` 联调校验）：
1. **零模型口音**：严禁 `from __future__ import annotations`、`typing`、类型注解、冗余 `class`、`zipfile` 验 `.xlsx`、`NamedTemporaryFile`、密集 `isinstance(..., bool)` 与过度 `try...except`；顶层极简（仅 `web = zweb()` 与可选 `FLOW_NAME`），常规流（`<250` 行）单函数顺写；
2. **动态对齐入口签名与日志**：入口与日志严格跟随既有工程；空白新工程默认 5 参数 `start` + `GLV_LOG.p().info/warning/error`；
3. **幂等、文件名与归档标准（`RP004`）**：前置 `deter_exe_msg`（分日 `execute_tag` 顺序 `account-shop_name-flow_name`）+ `folder_create` + `get_file_name`（`{flow_name}` 在前 `{shop_name}` 在后）；
4. **SDK 原生拼写与避坑**：浏览器直下严格 `page.downlaod(...)`（轮询文件大小 `> 0`），`page.httpsend` 用单数 `header=` 并在 `finally` 清理 `page.web_data.pop('data', None)`，动态 UA 用 `page.get_user_agent()`（禁硬编码 `Chrome/xxx`）；
5. **补列入库排雷**：`add_excel_col` 严禁无守卫传 `flow_key=flow_name` 与 `end_excel=True`，单日 `'RPA日期'` 加前导 `"'"`，解包 `zd_row_count, zd_gauge_data` 透传 `data_storage(table_row_sum=..., table_head_data=...)`；
6. **返回契约与无 `if __name__ == '__main__':`**：严禁漏写 `return` 隐式返回 `None`；底部统一写**紧贴 `#` 无空格**的 `### 测试` 调试块（如 `#import global_data`，适配信鸽 IDE 取消注释防 `IndentationError`，测试 `import` 放注释块内防 `MT002`）。
