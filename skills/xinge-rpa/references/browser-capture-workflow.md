# `xinge-create` 高阶浏览器自动抓包规约 (`browser-capture-workflow.md`)

本手册指导 AI 在执行 `xinge-create`（新建信鸽业务子流程）且用户未提供现成 `cURL`/HAR 报文时，如何利用 **`chrome-devtools` MCP** 在用户已登录的浏览器中自动完成一次最小粒度的查询与导出操作，逆向解析完整的接口链路与列配置，并按反爬复杂度选择最优的三级平滑降级实现方案。

---

## 1. 触发条件与安全操作边界

### 1.1 适用前置条件
当同时满足以下三个条件时，自动进入本手册定义的浏览器抓包逆向流程：
1. 用户调用 `xinge-create` 请求新建信鸽子流程，已提供**目标信鸽路径**与**业务流程需求**；
2. 用户未粘贴现成 HTTP 抓包报文，但给出了**目标平台导出菜单路径或页面 URL**，且本机 Chrome 已处于登录状态；
3. 当前宿主环境可用 `chrome-devtools` MCP 工具集（如 `list_pages`、`select_page`、`take_snapshot`、`click`、`fill`、`list_network_requests`、`get_network_request`、`evaluate_script` 等）。

### 1.2 安全与合规铁律
- **零明文账密接触**：直接复用浏览器现有登录会话，严禁向用户索要平台明文密码，也严禁将抓包捕获的真实 `Cookie` 值写入生成的 `.py` 源码（运行期一律通过 `page.get_cookies()` 动态获取）。
- **验证码与未登录门禁即停**：若页面快照显示尚未登录、会话过期跳回登录页，或触发任何滑块/点选/短信人机验证（CAPTCHA），**立即暂停自动化操控**，提示用户在可见浏览器窗口手动完成登录或验证后再继续，严禁尝试暴力绕过验证码。
- **最小业务负载原则**：抓包探测时仅选择最小时间范围（如昨天单日）触发 **1 次**查询与 **1 次**导出，绝不批量触发大跨度历史导出任务。
- **严守极简 Plan 闸门**：整个浏览器抓包与 Network 报文解析均属于**只读探查阶段**；解析完毕后必须先输出极简 Plan 确认单（`目标落盘路径` + `3~5 行实现步骤概要`），待用户确认后方可落盘生成 `.py` 文件。

---

## 2. 基于 `chrome-devtools` MCP 的六步抓包逆向 SOP

### Step 1：前置检查（连接已登录页签与核实菜单路径）
1. 调用 `list_pages` 枚举当前浏览器打开的所有标签页，找到目标平台标签页后调用 `select_page` 绑定上下文。
2. 调用 `take_snapshot` 获取当前页面的无障碍节点快照（Accessibility Tree）：
   - 确认页面处于已登录工作台状态（存在侧边菜单栏、店铺/账号信息）；若处于登录页，立即告知用户先在浏览器完成登录。
   - 对照用户给出的菜单路径（例如「报表 → 快递分析 → 快递运费计算」），确认入口节点 `uid`。

### Step 2：页面快照导航与定位筛选/查询/导出控件
1. 按菜单层级依次调用 `click` 进入目标业务模块，并用 `wait_for` 等待页面主表格或筛选栏渲染完毕。
2. 再次执行 `take_snapshot` 梳理交互控件（注意：ERP 与 BI 系统常采用外层框架页如 `default.aspx` 嵌套内层业务 `iframe` 如 `detail.aspx` / `calc.aspx`，必要时可通过 `evaluate_script` 读取内层 `iframe.src` 确认实际业务文档 URL）：
   - 日期类型下拉框与起止日期输入框；
   - 必须勾选或保持默认的业务筛选条件（如订单状态、组合装拆分口径）；
   - 「查询 / 搜索」按钮、「导出 / 异步导出」按钮，以及「导出记录 / 下载中心」入口按钮。

### Step 3：触发单次最小范围查询与导出
1. 使用 `fill` 或 `click` 将日期条件设为**单日**（如昨日），点击「查询」按钮，等待表格刷新出总条数（确保 Network 中产生完整的查询请求）。
2. 点击「导出」按钮（若弹出列确认框或异步导出提示框，点击确认，确保保留平台默认或用户要求的完整导出列）。
3. 若平台采用异步导出队列（如聚水潭「导出记录」抽屉、抖店/生意参谋下载中心），点击打开任务列表抽屉并等待几秒直至任务状态变为可下载，必要时捕获点击「下载」触发的请求地址。

### Step 4：拦截与解析 Network 请求（提取 6 大核心契约）
调用 `list_network_requests`（重点筛选 `xhr`、`fetch`、`document` 资源类型）定位刚才操作期间产生的请求序列，再逐条调用 `get_network_request` 深度提取以下 6 项核心信息：

| 提取维度 | 核查要点与信鸽代码映射规则 |
| :--- | :--- |
| **1. 多域 Cookie 归属** | 对比各请求的 Host 域名！例如聚水潭查询/创建导出在 `bi.erp321.com`，而查导出日志与下载文件在 `www.erp321.com`。跨域时信鸽代码必须分别从主登录页 `main_page = web.get_current_page()` 取主站 Cookie，并通过 `temp_page = web.open(bi_entry_url)`（置于 `try...finally: temp_page.close()`）取子站 Cookie。 |
| **2. 页面隐藏状态令牌** | 检查 POST 表单或请求头中是否存在 `__VIEWSTATE`、`__VIEWSTATEGENERATOR`、`csrf_token`、`X-XSRF-TOKEN` 等会话级令牌。若存在，回查加载该页面的前置 `GET document` 响应体，设计 `GET` 页面 + `zbot.text.extract_content` 动态提取并 `urllib.parse.quote` 编码回填的前置函数。 |
| **3. 查询接口与总条数** | 记录查询接口 URL、Method、`Content-Type`、筛选体（如 `search` JSON）及响应中表示数据总量的字段（如 `DataCount`、`total`），供导出接口传入 `dataPageCount` / `page_count` 或做空数据判定。 |
| **4. 导出提交与完整列 JSON** | 完整提取导出提交接口（如 `CreateAsyncExport` / `ExportExcelByCondition`）中的**全部导出列定义 JSON**（如 `rpt_config` / `columns`，常达 30~130+ 列），**严禁删减或重排任何一列**；同时检查响应是否直接返回任务 ID（如 `ReturnValue.Data.id` 或 `NewExportLogs(12345)`）。 |
| **5. 异步轮询与精确 `task_id`** | 提取导出任务列表轮询接口 URL、请求体及完成态判定条件（如 `status == '导出完成'` 或 `progress == '100%'`）。若提交接口未直接返回任务 ID，设计「记录提交前秒级时间戳 `submit_ts`，匹配 `abs(submit_ts - created_ts) <= 15` 且 `export_type` 一致」的精确锁定逻辑，以及换取最终 `down_url`（注意处理 `\u0026` 转 `&`）的接口。 |
| **6. 文件下载鉴权特征** | 检查最终文件下载请求是免鉴权的云存储签名 URL（如 OSS/CDN 直链），还是必须携带对应域 `cookie`、`Referer` 与 `Sec-Fetch-Dest: iframe` 等请求头的受保护接口。 |

### Step 5：剥离抓包瞬态硬编码参数（动态化清洗必查表）
将抓包报文转化为 Python 代码模板前，必须逐项扫描并动态化以下瞬态字段，杜绝“抓包当时能跑、换天换账号即崩”的硬编码隐患：

| 抓包报文中的瞬态硬编码特征 | 脱敏示例（严禁保留原值） | 信鸽代码标准动态化写法 |
| :--- | :--- | :--- |
| URL / Body 中的 13 位毫秒时间戳 | `ts___=1700000000000`、`_t=1700000000000` | `int(time.time() * 1000)` |
| URL / Body 中的 10 位秒级时间戳 | `ts=1700000000` | `int(time.time())` |
| 防缓存随机浮点数 | `r=0.6570325990105933` | `random.random()` |
| URL / `Referer` / Body 中的客户公司或租户 ID | `owner_co_id=10000001`、`authorize_co_id=10000001` | 从当前登录 Cookie 动态提取：`u_co_id = ck.dic.get('u_co_id', '')`（或从页面 HTML 正则提取） |
| 写死的特定店铺筛选 ID | `"A.shop_id": "10001,10002"` | 默认查当前账号全店铺（移除特定店铺过滤），或通过 `get_flow_cfg` 读取账号配置 |
| 写死的查询日期区间 | `"2026-06-01"` ~ `"2026-06-02"` | 绑定 `start(start_date, end_date, ...)` 入参或按天倒序拆分的 `tem_date` / `s_end_date` |
| 写死的总条数或页数 | `dataPageCount=481284` | 绑定前置查询接口实时返回的 `order_qty` |
| 写死的 `__VIEWSTATE` / `Cookie` 字符串 | `Cookie: ASP.NET_SessionId=...` | 动态调用 `page.get_cookies().str` 与 `_get_viewstate_info(...)` 实时获取 |

### Step 6：评估选型并输出极简 Plan 确认单
根据 Step 4 观察到的请求加签复杂度，按第 3 节选定实现级别（Level 1 / Level 2 / Level 3），向用户输出极简 Plan：
- **目标落盘路径**：`<目标目录>/<前缀>_<英文语义>_create_temp.py`（或用户指定的 `.py` 路径）
- **3~5 行核心实现步骤概要**（注明采用的请求级别、日期拆分粒度、关键接口链路与补列/入库标准步骤）

待用户确认后一次性生成完整自包含代码，并静默执行 `validate_xinge_flow.py --mode file` 验收。

---

## 3. 三级平滑降级实现策略

不同平台对 HTTP 接口的反爬校验强度不同，代码生成时按 **Level 1 → Level 2 → Level 3** 优先级平滑选型，既追求极致执行效率，又保证高风控站点稳妥落地：

### 选型决策矩阵

| 级别 | 方案名称 | 判定特征（何时选用） | 核心优势与资源管理要点 |
| :--- | :--- | :--- | :--- |
| **Level 1（首选）** | **纯 `requests` HTTP 直连 + `page.get_cookies()`** | 接口仅校验 Cookie、`Referer` 及可从 HTML 提取的常规令牌（如 `__VIEWSTATE`、CSRF），URL/Header 中**无**前端黑盒加密签名（如 `X-s`、`a_bogus`、`h5st`）。 | 速度最快、与 UI 渲染解耦、抗弹窗干扰最强。<br/>• 所有 `requests` 必带 `timeout=30` + `raise_for_status()`；<br/>• 下载文件优先用 `page.httpsend(..., filename=file_path, timeout=60)` 或 `zbot.tools.download_file(...)`。 |
| **Level 2（次选）** | **浏览器上下文请求（`http_module` / `page.httpsend`）** | 纯 Python `requests` 重放被拦截（如校验浏览器 TLS/JA3 指纹、`SameSite` 严格跨域凭证，或依赖浏览器同源会话自动附带环境态），但在页面上下文执行 `fetch`/XHR 可正常返回数据。 | 借用真实 Chrome 内核网络栈发送请求，天然携带完整浏览器指纹与凭证。<br/>• 文本/JSON 接口调用 `a8509353705923231744.http_module` 的 `opt_send_get` / `opt_send_post`（底层 `executescriptV3` + `fetch(..., {credentials: 'include'})`）；<br/>• 或直接调用 `page.httpsend(method=..., url=..., header=..., body=..., timeout=30)`。 |
| **Level 3（兜底）** | **`zbot.zweb` UI 自动化点击流** | 接口包含强绑定鼠标事件或动态混淆 WASM 黑盒签名，脱离真实 UI 点击即触发 `403` 或滑块风控；但人工在页面点击查询与导出按钮可稳定下载。 | 完全模拟真实人工操作，无需逆向复杂加密算法。<br/>• 基于 Step 2 快照核实的稳定语义特征编写 `PathType.XPATH`，跨 `iframe` 元素一律使用 `PathType.ZPATH`（`"zd-iframe-idx": 0`）；<br/>• 临时打开的页签必须包裹 `try...finally: temp_page.close()`；<br/>• 导出完成后优先从页面提取下载链接用 `page.httpsend(..., filename=file_path)` 落盘，仅在必须走系统另存为对话框时才调用 `change_chrome.handle_download_box(path=file_path, s='save', timeout=10, wait_time=120)` 并校验文件落盘非空。 |

### 三级方案统一收尾闭环
无论数据采集与文件落盘采用 Level 1、Level 2 还是 Level 3，文件写入 `file_path` 后的**下半场数据处理代码 100% 统一**，严禁省略任何一环：
1. `deter_exe_msg` 前置幂等判断（`True` 则跳过）；
2. `folder_create` 创建标准归档目录 + `get_file_name` 生成标准文件名；
3. 执行 Level 1 / 2 / 3 采集并校验 `os.path.exists(file_path) and os.path.getsize(file_path) > 0`；
4. `add_excel_col` 追加 `{'RPA日期': "'" + target_date, '店铺名': shop_name, 'RPA账号': account}`；
5. `data_storage(..., file_ident=f'{flow_name}_unique', ...)` 执行入库；
6. `save_msg(..., send='否', store='是', sign=execute_tag)` 完成幂等记录闭环；
7. 文件末尾附带 `### 测试` + `if __name__ == '__main__':` 全注释脱敏调试块 + `pass`。
