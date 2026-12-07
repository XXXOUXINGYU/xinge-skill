# `xinge-create` 高阶浏览器自动抓包与强风控处置规约 (`browser-capture-workflow.md`)

本手册指导 AI 在执行 `xinge-create`（新建信鸽业务子流程）且用户未粘贴现成 `cURL`/HAR 报文时，如何利用 **`chrome-devtools` MCP** 在用户已登录的浏览器中通过**真实页面 UI 交互**捕获一手 `Network` 请求链路，按 **v2.0 单函数 `def start(...)` 顺序积木风格**生成代码，并对强风控动态签名执行标准三级处置。

> **最高抓包红线（反 `workbuddy_deepseek` 反例铁律）**：
> 1. **严禁搜索、下载、反编译或正则硬扒前端打包混淆的 `.js` 静态资源（Webpack / Vite chunk bundle）去盲猜接口 URL、请求参数名或 `dateType` / ` orderType` 枚举值！** 前端混淆包中包含大量废弃接口与死分支，硬扒必导致参数幻觉与线上故障。
> 2. **一切接口契约必须 100% 来自真实页面交互产生的 `Network` 抓包报文**（先在已登录页面选筛选条件 → 点查询 → 点导出 → 用 `list_network_requests` + `get_network_request` 提取真实发送的请求 URL、Headers、Query/Body 与响应结构）。
> 3. **受阻即停，绝不盲猜**：若页面被权限弹窗遮挡、「导出」按钮置灰无权限、需要子账号二次短信认证或出现任何滑块/点选验证码（CAPTCHA），**必须立即停止自动化点击并如实向用户汇报**，请用户手动点击一次导出或直接粘贴一条 `cURL`，严禁自行绕过或猜测报文。

---

## 1. 触发条件与安全操作边界

### 1.1 适用前置条件
当同时满足以下三个条件时，进入本手册定义的浏览器交互抓包流程：
1. 用户调用 `xinge-create` 请求新建信鸽子流程，已提供**目标信鸽路径**与**业务流程需求**；
2. 用户未直接提供现成 `cURL`/HAR 报文，但给出了**目标平台导出菜单路径或报表页面 URL**，且本机 Chrome 已处于登录状态；
3. 当前宿主环境可用 `chrome-devtools` MCP 工具集（`list_pages`、`select_page`、`take_snapshot`、`click`、`fill`、`list_network_requests`、`get_network_request`、`evaluate_script` 等）。

### 1.2 安全与合规铁律
- **零明文账密与零真实 Cookie 落盘**：直接复用浏览器现有登录会话，严禁向用户索要明文密码，也严禁将抓包捕获的真实 `Cookie` 字符串硬编码进生成的 `.py` 源码（运行期一律通过 `page.downlaod`、`page.httpsend(func='httpthissend')` 或 `page.get_cookies()` 动态携带）。
- **验证码与未登录门禁即停**：若快照显示未登录、会话失效跳回登录页，或触发任何滑块/点选/短信人机验证（CAPTCHA），**立即暂停自动化操作**，交由用户在可见浏览器窗口手动完成后再继续，严禁尝试破解或绕过任何验证码门禁。
- **最小业务负载原则**：抓包探测时仅选择**最小时间范围（如昨天单日）**触发 **1 次**查询与 **1 次**导出，绝不批量触发大跨度历史导出任务。
- **严守极简 Plan 闸门**：浏览器交互抓包与 `Network` 报文分析均属于**只读探查阶段**；解析完毕后必须先向用户输出极简 Plan 确认单（`目标落盘路径` + `3~5 行实现步骤概要`，含强风控加签探测结论），待用户确认后方可落盘生成 `.py` 文件。

---

## 2. 基于 `chrome-devtools` MCP 的六步真实交互抓包 SOP

### Step 1：前置检查（绑定已登录页签与核实菜单路径）
1. 调用 `list_pages` 枚举当前浏览器标签页，定位目标平台页签后调用 `select_page`。
2. 调用 `take_snapshot` 读取页面无障碍树（Accessibility Tree）：
   - 核实页面已处于登录后的业务工作台（可见侧边菜单、店铺名称）；若处于登录页，立即提示用户先完成登录。
   - 对照用户给出的菜单路径（例如「生意参谋 → 品类 → 商品排行」或「电商罗盘 → 商品 → 商品榜单」），定位菜单入口 `uid`。

### Step 2：页面快照导航与定位筛选/查询/导出控件
1. 按菜单层级调用 `click` 进入目标报表页，并用 `wait_for` 等待筛选栏与数据表格加载完毕。
2. 再次执行 `take_snapshot` 识别真实交互控件（注意：聚水潭等传统 ERP 常在外层 `default.aspx` 内嵌套业务 `iframe`，必要时仅可用 `evaluate_script` 读取 `iframe.src` 确认文档地址，**严禁用 `evaluate_script` 拉取或搜寻 `.js` 源码包**）：
   - 时间粒度切换项（日 / 周 / 月 / 自定义区间）与起止日期输入框；
   - 业务必选筛选条件（如订单状态、类目、交易口径）；
   - 「查询 / 搜索」按钮、「导出 / 生成报表」按钮，以及「导出记录 / 下载中心」抽屉或跳转入口。

### Step 3：真实点击触发单次最小范围查询与导出
1. 使用 `click` / `fill` 将日期设为**单日**（如昨日），点击「查询」按钮，等待页面列表刷新（使 `Network` 捕获完整查询报文）。
2. 点击「导出」按钮（若弹出导出字段确认框或异步任务提示框，点击确认，保持平台默认全量列或用户指定列）。
3. 若导出进入异步下载中心（如聚水潭「导出记录」抽屉、抖店/罗盘下载中心），点击打开下载列表并等待任务变为「可下载」状态；若下载按钮是动态接口而非静态 `href`，点击一次「下载」以捕获最终文件流请求。

### Step 4：提取真实 `Network` 请求（锁定 6 大核心契约）
调用 `list_network_requests`（筛选 `xhr`、`fetch`、`document` 类型，**跳过 `.js` / `.css` / 图片资源**）定位刚才交互触发的业务请求，逐条调用 `get_network_request` 核实以下 6 项契约：

| 提取维度 | 核查要点与信鸽 v2.0 代码映射规则 |
| :--- | :--- |
| **1. 同源归属与多域 Cookie** | 核查请求 `Origin` / `Referer` 与 `Host`：<br/>• 同源电商后台（生意参谋、电商罗盘、抖店、淘系）：记录报表页面 URL，信鸽代码中先 `page.goto(report_url)` 再用 `page.downlaod` 或 `page.httpsend(func='httpthissend')` 同源直发。<br/>• 跨子域 ERP（如聚水潭查询在 `bi.erp321.com`、下载在 `www.erp321.com`）：主站复用 `web.get_current_page()`，子站用 `temp_page = web.open(bi_url)` 且**必须包裹 `try...finally: temp_page.close()`**。 |
| **2. 页面隐藏令牌与存储态** | 检查 Header / Query / Form 中是否携带 `__VIEWSTATE`、`x-secsdk-csrf-token`、`msToken`、`_m_h5_tk`、`_lid` 等会话令牌；回查前置请求或 `localStorage` / Cookie 来源，在 `def start(...)` 内按顺序步骤实时动态提取。 |
| **3. 查询接口与数据量判定** | 记录前置查询接口 URL、Method、请求体及总条数字段（如 `DataCount`、`total`），用于无数据时提前记录日志跳过导出，或传给导出接口的 `dataPageCount`。 |
| **4. 导出接口与完整列配置** | 无损提取导出接口中的**完整列配置 JSON**（如百列 `rpt_config` / `fields`），**严禁删减或重排任何一列**，就地写在 `def start(...)` 的提交导出步骤中（不抽顶层全局常量）；记录同步返回直链还是异步返回 `task_id`。 |
| **5. 异步轮询与精确 `task_id`** | 提取任务列表轮询接口与完成态条件；按提交返回的精确 `task_id`（或提交时刻 `abs(submit_ts - created_ts) <= 15` + 报表类型）锁定本次任务，**严禁无条件取列表第 1 条 `list[0]`**。 |
| **6. 动态风控签名识别** | 检查 Query 或 Header 是否包含强风控动态签名参数（如淘系 MTOP `sign`、抖音 `a_bogus` / `X-Bogus`、拼多多 `anti_content`、京东 `h5st`、小红书 `X-s`），并按第 3 节三级处置策略选型。 |

### Step 5：剥离抓包瞬态硬编码参数（动态化清洗必查表）
在把真实 `Network` 报文转化为 `def start(...)` 内的顺序代码前，必须逐项清洗以下抓包瞬态值：

| 抓包报文中的瞬态硬编码特征 | 脱敏示例（严禁保留抓包原值） | 信鸽代码标准动态化写法 |
| :--- | :--- | :--- |
| 13 位毫秒级时间戳 | `ts___=1700000000000`、`_t=1700000000000` | `int(time.time() * 1000)` |
| 10 位秒级业务起止时间戳 | `begin_time=1700000000`、`end_time=1700086399` | `int(datetime.strptime(f"{tem_date} 00:00:00", "%Y-%m-%d %H:%M:%S").timestamp())`（当日末用 `23:59:59`） |
| 防缓存随机数 / `_lid` | `r=0.657032`、`_lid=782341901234` | `random.random()` / `generate_auth_lid()` |
| URL / `Referer` / Body 中的租户或公司 ID | `owner_co_id=10000001`、`authorize_co_id=10000001` | 从当前登录 Cookie 动态读取：`ck.dic.get('u_co_id', '')` |
| 写死的特定店铺 ID 或店铺名 | `"shop_id": "10001"` | 动态调用店铺信息接口（如 `fxg_shop_info`）或移除写死过滤 |
| 写死的查询日期字符串 | `"2026-06-01"` | 绑定 `start(...)` 入参或按日循环变量 `tem_date` |
| 写死的总条数 | `dataPageCount=481284` | 绑定前置查询接口实时返回的条数变量 |
| 写死的 `Cookie` / `__VIEWSTATE` | `Cookie: session=...` | 走浏览器同源会话 `page.downlaod` / `page.httpsend(func='httpthissend')`，或动态读取 `page.get_cookies().str` |

### Step 6：评估风控处置级别并输出极简 Plan 确认单
对照第 3 节确定接口实现方式后，先输出极简 Plan 确认单：
- **目标落盘路径**：`<目标目录>/<前缀>_<英文语义>_create_temp.py`（或用户明确指定的路径）
- **3~5 行实现步骤概要**：说明对齐的 `start(...)` 参数签名、真实抓包接口链路、下载方式（`page.downlaod` / `page.httpsend` / `requests`）以及是否存在需 `# TODO: [强风控加签]` 移交的动态签名参数。

用户确认后生成单函数 `def start(...)` 顺序风格代码，并静默运行 `validate_xinge_flow.py --mode file` 自检。

---

## 3. 接口调用与强风控签名三级处置策略（v2.0 核心规约）

> **架构铁律**：在 `xinge-create` 接口逆向场景中，**彻底废除「遇强风控签名就擅自退化为纯 UI 元素点击流」的脆弱做法，同时严禁凭想象编造假的加密/哈希算法**！必须严格按以下 **Tier 1 → Tier 2 → Tier 3** 顺序处置（仅当目标页面本身根本不存在后端导出接口、或用户明确指定要求编写纯 UI 点击流程时，才使用 `flow_ui_automation.py.tpl` 编写 UI 自动化）。

### 三级处置决策矩阵

| 处置层级 | 适用场景与判定条件 | 标准信鸽实现方式（全部在单个 `def start(...)` 内顺序直写） |
| :--- | :--- | :--- |
| **Tier 1（首选）**<br/>**浏览器同源会话直发 / 标准 HTTP** | • 导出链接为同源 GET 直链（如生意参谋、电商罗盘导出 URL）；<br/>• 接口依赖浏览器同源 Cookie、TLS 指纹与登录态，但无需额外前端黑盒签名（或签名由浏览器同源请求自动豁免）；<br/>• 传统 ERP（如聚水潭）仅校验 Cookie + `__VIEWSTATE`。 | 1. 先 `page = web.get_current_page()` + `page.goto(report_page_url)` 确保处于同源域名上下文；<br/>2. **GET 导出直链落盘**：调用 **`page.downlaod(url=download_url, path=zd_directory, file_name=zd_file_name)`**（**注意 SDK 原生拼写为 `downlaod`，绝不可写成 `download`！**）+ `zbot.file.wait_file(file_path, timeout=20)`；<br/>3. **同源 API 查询 / 流式落盘**：调用 **`page.httpsend(method='GET'\|'POST', func='httpthissend', url=api_url, header=headers, body=payload, filename=..., timeout=30)`**（或 `http_module.opt_send_get/post`；传统 ERP 亦可用 `requests.request(..., timeout=30)`）。 |
| **Tier 2（次选）**<br/>**复用已装 6 大 `a*` 公共指令集或工程本地既有加签模块** | `Network` 报文包含必传动态风控参数，且 `inspect_xinge_env.py` 探测确认当前工程**已安装对应平台 `a*` 公共包**或**已存在本地加签模块**。 | 直接导入现成受信任能力（**严禁擅自新建 `*_utils.py`**）：<br/>• **淘系 MTOP `sign`**：已装 `a8536964372896784384` 时调 `get_tb_H5APISign(page, app_key, data_json)` + `check_slider_info(resp_text)`，或复用工程本地 `taobao_utils`；<br/>• **拼多多 `anti_content` / 字体加密**：已装 `a8744590730164502528` 时调 `anti_info()`、`obtain_font_object` + `restore_font_data`；<br/>• **抖音 `_lid` / 店铺信息 / `X-Bogus` / `A-Bogus`**：已装 `a8728973842398773248` 时调 `generate_auth_lid()` / `fxg_shop_info()`；若工程根目录已有 `dy_sign.py` / `douyin_utils.py` 则直接 `from dy_sign import get_a_bogus, get_x_bogus`；<br/>• **京东京准通**：若工程根目录已有 `jzt_http.py` 等本地请求封装则直接导入复用。 |
| **Tier 3（兜底）**<br/>**100% 顺序代码框架先行 + `# TODO: [强风控加签]` 移交联调** | `Network` 报文强校验 `a_bogus`、`X-Bogus`、`h5st`、`X-s`、`NS_sig3` 等前端黑盒签名，经 Tier 1 实测不带签名返回拦截错误，且当前信鸽工程**既未安装对应 `a*` 包也无本地加签模块**。 | 1. **严禁编造伪造的签名函数，严禁退化为脆弱的 UI 点击导出流**；<br/>2. **100% 写完完整顺序代码框架**：包括对齐兄弟流程的 `def start(...)` 签名、按日/整段循环、`deter_exe_msg` 幂等检查、真实抓包清洗后的 URL / Headers / Payload 字典、响应解析与异步任务轮询、`page.downlaod` / `page.httpsend` 文件落盘、`add_excel_col`（`'RPA日期': "'" + ...`）、`data_storage`、`save_msg` 与底部全注释 `__main__` 测试块；<br/>3. 在签名参数构造处留下标准化可检索标记：<br/>`# TODO: [强风控加签] <平台与接口名> 需接入 <签名参数名，如 a_bogus> 算法后联调`<br/>`a_bogus = ''`<br/>4. 在**三段式交付卡片第 ① 段与第 ③ 段**醒目说明该 `# TODO: [强风控加签]` 位置、抓包实测的待签名入参串格式及潜在运行环境依赖（如 `PyExecJS` + Node.js），交由开发者补齐签名调用后一键联调。 |

---

## 4. 新建子流程统一代码结构与收尾闭环核对单

无论走 Tier 1、Tier 2 还是 Tier 3，生成的 `*_create_temp.py` 都必须满足以下 8 项收尾标准（对标 `35/sycm_goods_product_ranking_day.py` 与 `42/p_compass_product_dwn.py`）：

1. **极简模块顶层**：除必要 `import` 外，顶层仅允许保留 `web = zweb()`，**0 多余顶层常量，0 单次调用的 `_xxx()` 私有函数**；
2. **动态对齐入口签名与日志**：`def start(...)`（或 `collect(...)`）参数个数、顺序及日志写法（`GLV_LOG.p()` 或 `zbot.log`）与目标工程 `start_execute.py` 及兄弟流程 100% 一致；
3. **前置幂等跳过**：`if deter_exe_msg(GLV_Z, execute_tag, uni_ident=...): return True`；
4. **标准归档路径**：`folder_create(...)` 创建目录 + `get_file_name(...)` 生成带起止日期前缀的文件名；
5. **浏览器会话落盘与文件非空校验**：优先使用 `page.downlaod(url=..., path=zd_directory, file_name=zd_file_name)`（严格核对 `downlaod` 拼写！）或 `page.httpsend(..., filename=file_path)`，并校验文件存在且大小 `> 0`；
6. **溯源列前导单引号**：`add_excel_col` 中 `'RPA日期': "'" + target_date` 必须带前导英文单引号 `"'"`，其余列名（如 `'店铺名'`、`'RPA账号'`）与兄弟流程保持一致；
7. **入库与幂等闭环**：`data_storage(GLV_Z, file_path=file_path, file_ident=f'{flow_name}_unique', field_ver='跳过', ...)` + `save_msg(GLV_Z, ..., send='否', store='是', state='成功', sign=execute_tag, ...)`；
8. **脱敏测试尾块**：底部仅保留 `### 测试` + 全注释脱敏 `if __name__ == '__main__':` 示例 + `pass`（严禁出现任何真实店铺名、真实 Cookie、真实手机号或真实客户 ID）。
