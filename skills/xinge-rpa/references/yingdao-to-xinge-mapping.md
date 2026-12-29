# 影刀 `xbot_visual` 与扩展包迁移字典 (`yingdao-to-xinge-mapping.md`)

本手册基于多套双端真实生产源码，提供从影刀（ShadowBot / `xbot` / `xbot_visual` / `xbot_extensions` / `magic_activities`）到信鸽（`zbot` / 企业 `a*` 公共指令集 / Python 标准库）的跨平台通用映射规范。

> **v3.0 迁移总纲（1:1 顺序可读积木风格）**：
> - 业务主干必须浓缩在**单个 `def start(...)`（或与目标工程对齐的入口函数）**内，用 `# 1. ...`、`# 2. ...` 步骤注释保持与影刀可视化积木一致的自上而下顺序阅读体验。
> - **优先采用上游主控反查出的真实流程 KEY**：优先使用 `locate_and_extract_yingdao.py` 反查出的 `upstream_flow_keys` 作为 `FLOW_NAME` 与 `start_execute.py` 的 `curr_process`（切勿盲目用带 `（分天）` 等后缀的子流程标题覆盖上游主控真实后台短 KEY）。
> - **影刀 `glv['_glv_日期对象']` 分天循环必须转为正序闭区间循环**：严禁照搬 `GLV_Z['_glv_日期对象']`（公共包 `param_module` 在 `back` 补数模式下存在漏首尾日/空列表 Bug），统一基于入参 `start_date, end_date` 使用 `zbot.date.opt_difference_date` + `opt_increment_datetime` 正序闭区间循环（严禁倒序循环）。
> - **严禁抽离单次使用的模块级全局常量**（顶层除 `import` 外仅保留 `web = zweb()` 与可选 `FLOW_NAME`），**严禁把顺序步骤拆成单次调用的 `_xxx()` 下划线私有函数**，**严禁擅自新建 `*_utils.py` 或在应用目录内遗留 `tmp*` 临时测试文件夹**（目标工程已存在的本地工具模块则主动导入复用）。

---

## 1. 五大已实证高危语义陷阱（迁移必查红线）

影刀可视化积木导出的 Python 代码在循环边界、包含判断、惰性求值、子流程调用与自定义模块上与原生 Python 直觉存在重大差异，迁移时**严禁凭字面盲目直译**。

### 陷阱 ①：`workflow.range_iterator(start, stop, step)` 是**闭区间（包含 `stop`）**！
- **实证依据**：影刀中 `range_iterator(start="0", stop=days, step="1")` 会执行 `0, 1, ..., days` 共 `days + 1` 次；轮询 `range_iterator(start="1", stop="30", step="1")` 会执行 `1..30` 共 30 次。
- **错误直译**：`range(0, days)`（漏跑最后一天！）
- **正确转换**：正向步长时终点必须 **`+ 1`**（负向步长时 `- 1`）：

```python
# 影刀源码
for loop_index in xbot_visual.workflow.range_iterator(start="0", stop=days, step="1"):
    ...

# 信鸽正确转换（闭区间 -> stop + 1）
for loop_index in range(0, int(days) + 1, 1):
    ...
```

### 陷阱 ②：`workflow.test(operand1, operator="in", operand2)` 的包含方向**相反**！
- **实证依据**：影刀积木界面文案为「`operand1` 包含 `operand2`」，导出代码形如 `workflow.test(operand1=http_response.content, operator="in", operand2="成功")`。
- **错误直译**：`http_response.content in "成功"`（方向彻底颠倒，条件恒假！）
- **正确转换**：**必须反转左右操作数，写为 `operand2 in operand1`**（同理 `"not in"` 转为 `operand2 not in operand1`）：

```python
# 影刀源码
if xbot_visual.workflow.test(operand1=resp_text, operator="in", operand2="成功", ...):
    ...

# 信鸽正确转换（判断 operand1 是否包含 operand2）
if "成功" in resp_text:
    ...
```

附 `workflow.test` 与 `multiconditional_judgment` 常见操作符对照：
| 影刀 `operator` | 信鸽原生 Python 写法 |
| :--- | :--- |
| `"=="` / `"!="` / `">"` / `">="` / `"<"` / `"<="` | 直接对应比较运算符（注意影刀常把数字存为字符串，比较数值时显式 `int(...)` / `float(...)`） |
| `"in"` / `"not in"` | **`operand2 in operand1`** / **`operand2 not in operand1`**（若 `ignoreCase` 为 `"True"` 则两侧 `.lower()`） |
| `"starts with"` / `"ends with"` | `str(operand1).startswith(operand2)` / `str(operand1).endswith(operand2)` |
| `"empty value"` | `operand1 is None or str(operand1).strip() == ""` |
| `"not empty value"` | `operand1 is not None and str(operand1).strip() != ""` |
| `"is true"` / `"is false"` | `bool(operand1) is True` / `bool(operand1) is False` |
| `multiconditional_judgment(relation="and"\|"or", conditionals=[...])` | 按 `and` / `or` 展开为标准布尔表达式 |

### 陷阱 ③：`programing.variable(value=lambda: ...)` 与 `sh_str(...)` 惰性解包
- **影刀特征**：可视化赋值积木全部生成 `x = xbot_visual.programing.variable(value=lambda: expr)`，入参常包裹 `text=lambda: resp.content[2:]`，字符串拼接全部包裹 `xbot_visual.sh_str(v)`。
- **正确转换**：直接剥离 `programing.variable` 与 `lambda:` 壳层还原为原生表达式，将 `sh_str` 拼接重构为 f-string（如 `f"{account}-{shop_name}"`），并**主动删除源代码中赋值后从未被读取的死变量**。

### 陷阱 ④：`process.run(process="processM")` 同工程辅助子流程 —— **【选项 A】单次调用直接拍平内联进 `start()`**
- **影刀特征**：主流程通过 `res = xbot_visual.process.run(process="process90", package=__name__, inputs={...}, outputs=["download_url"])` 调用同工程另一个辅助 `process90.py`（如生意参谋 `process89` 调 `process90` 执行接口下载，或聚水潭调 `process10` 轮询导出任务），被调文件在底部 `finally: args["download_url"] = download_url` 回传出参。
- **正确转换（【选项 A】顺序拍平内联）**：
  1. 使用 `locate_and_extract_yingdao.py` 自动递归提取被调的 `processM.py`。
  2. **当被调辅助子流程在当前文件中仅被调用 `1` 次时**：必须将其逻辑按实际执行顺序**直接拍平内联进 `def start(...)` 对应的 `# N. 步骤说明` 区块内**，将 `inputs` 与 `finally: args["out"] = ...` 直接衔接为当前作用域局部变量！**严禁为了形式感拆成单次调用的 `_poll_task()` / `_download_report()` 等 `_xxx` 私有方法**，更**严禁生成孤立的 `process90.py` 碎片文件**。
  3. **唯一允许抽局部函数的例外**：仅当同一段辅助子流程在同一个 `.py` 文件的不同分支中**重复调用 `>= 2` 次**且逻辑块较长时，才允许在当前文件内抽取一个复用函数。

### 陷阱 ⑤：`process.invoke_module` 自定义模块（`moduleN.py`）与魔法指令（`magic_activities/*.py`）脱壳拍平
- **影刀特征**：影刀流程常通过 `xbot_visual.process.invoke_module(module="module2", package=__name__, function="convert_date", params={...})` 调用 `xbot_robot/moduleN.py` 中的自定义 Python 函数，或调用 AI 魔法指令 `magic_activities/m_*.py`。
- **正确转换**：
  1. 阅读 `locate_and_extract_yingdao.py` 提取出的 `moduleN.py` / `magic_activities/*.py` 源码，彻底剥离 `import xbot`、`from xbot import web, sleep`、`xbot_visual` 等影刀专属包引用。
  2. **去重型依赖 + 顺序内联**：许多影刀魔法指令仅为做简单的日期格式化或天数推算却 `import pandas as pd`；迁移时优先用 Python 标准库 `datetime` / `json` / `urllib.parse` 或 `zbot.date` 等价改写，并在单次调用时**直接拍平内联进 `def start(...)`**。
  3. 若自定义模块确有不可替代的第三方 `pip` 依赖（如 `execjs`、`cryptography`、`fonttools`），必须在交付卡片第三段显式提醒开发者安装。

---

## 2. `xbot_visual` 标准指令 → 信鸽 `zbot` / Python 对照表

### 2.1 网页与浏览器控制 (`xbot_visual.web.*`)

| 影刀 `xbot_visual` 调用 | 信鸽 `zbot` 标准转换写法 | 关键工程要求 |
| :--- | :--- | :--- |
| `web.get(web_type="chrome", mode="activated", ...)`（常伴随 `while _xbot_retry_time <= 3` 机械模板） | 模块顶层：`web = zweb()`<br/>`start()` 内：`page = web.get_current_page()` | 剥离冗余的 `_xbot_retry_time` 循环；复用的主登录页签**严禁在子流程内关闭** |
| `web.create(web_type="chrome", value=url, ...)` | `temp_page = web.open(url)` | 若只是同域跳转报表页（如切入生意参谋/罗盘某菜单），优先用 `page.goto(url)`；若确需新开临时页签，**必须包裹 `try...finally: temp_page.close()`** |
| `web.browser.navigate(browser, mode="url", url=u)` | `page.goto(u)` | 页内导航后可配合 `time.sleep(...)` 或 `page.wait_element(...)` |
| `web.browser.reload(browser=...)` | `page.reload()` | — |
| `web.browser.close(operation="close_specified", browser=b)` | `temp_page.close()` | 移入 `finally:` 块确保异常时必释放临时页签 |
| `web.browser.execute_javascript(browser=..., code=...)` | • 简单取值：`page.executescript('return localStorage.getItem("msToken");')`<br/>• 复杂闭包 / `async fetch`：`page.executescriptV3("(() => { ... })()")` | 注意剥离影刀 `function (browser, input) { ... }` 外壳；`executescript` 返回值建议兼容单元素 `list`（`res[0] if isinstance(res, list) and res else res`） |
| `web.browser.get_details(browser, operation="html"\|"text"\|"url")` | `page.get_html()` / `page.get_text()` / `page.executescript("return window.location.href;")` | — |
| `web.browser.element_display` / `contains_element_or_text` | `page.exist_element(path, type=...)` / `keyword in page.get_text()` | 高频元素可见性与页面文本判定 |
| `web.browser.start_monitor_network` / `stop_monitor_network` / `get_responses` | `page.start_listen_request(url=..., type='Fetch')` / `page.stop_listen_request()`（抖店/抖音亦可复用 `a8728973842398773248.opt_douyin_details.listen_request`） | 迁移时优先直调对应接口，仅强绑定前端动态态才保留监听 |
| `web.get_cookies(...)` / `web.get_cookies_v2(...)` | `ck = page.get_cookies()` | `ck.str` 为请求头字符串，`ck.dic` 为键值字典 |
| `web.element.click(browser, element=package.selector("..."), simulate=...)` | `page.get_element(path, type=...).click(type=ClickType.Interface\|Manual)` | `simulate=False`（真实鼠标）对应 `ClickType.Manual` |
| `web.element.input(browser, element=..., text=val, ...)` | `page.get_element(path, type=...).input(val, mode=InputMode.Default\|Manual)` | 密码框或受风控输入框建议 `InputMode.Manual` |
| `web.element.hover(browser, element=...)` | `page.get_element(path, type=...).hover()` | — |
| `web.element.get_details(browser, element=..., operation="text"\|"attribute", attribute_name=...)` | `ele.value()` 或 `ele.attribute(name)` | — |
| `web.element.wait(browser, element=..., state="appear"\|"disappear", timeout=...)` | `page.wait_element(path, type=..., duration=int(timeout))` 或轮询 `page.exist_element(...)` | — |

### 2.2 HTTP 请求、浏览器同源请求与文件下载 (`xbot_visual.web_service.*`)

#### 四种生产实证请求与下载形态对照
1. **浏览器会话 GET 导出直链下载（生意参谋、电商罗盘、抖店账单首选）**：
   - 下载前先用 `if os.path.exists(file_path): os.remove(file_path)` 极简清理同名旧文件（防 `page.downlaod` 异步轮询误判旧文件，严禁为此引入 `uuid4` 临时文件替换体操），再调用 `page.downlaod`：
   ```python
   if os.path.exists(file_path):
       os.remove(file_path)
   # ⚠️ 高危拼写红线：SDK 原生方法名即为 downlaod（l-a-o-d），严禁写成 download！
   page.downlaod(url=download_url, path=zd_directory, file_name=zd_file_name)
   zbot.file.wait_file(file_path, timeout=20)
   ```
2. **借用浏览器当前会话发 API 请求（`rest_request(..., send_by_web=True, browser=web_page, save_to_file=False)`）**：
   - 推荐转换为 `page.httpsend(..., func='httpthissend')`（自动携带同源 Cookie 与浏览器指纹；移除抓包残留的硬编码 `sec-ch-ua*` 请求头，仅留动态 `page.get_user_agent()`；**每次调用均在 `finally` 中配对 `page.web_data.pop('data', None)`**）：
   ```python
   try:
       raw_resp = page.httpsend(
           method='POST',
           func='httpthissend',
           url=api_url,
           header=headers,
           body=json.dumps(payload, ensure_ascii=False),
           timeout=30,
       )
   finally:
       page.web_data.pop('data', None)
   resp_json = json.loads(raw_resp) if isinstance(raw_resp, str) else raw_resp
   ```
3. **借用浏览器当前会话流式下载直落盘（`rest_request(..., send_by_web=True, save_to_file=True)`，需自定义请求头或 POST 导出流）**：
   - 同样在下载前清理同名旧文件，并在 `finally` 中配对 `page.web_data.pop('data', None)`：
   ```python
   if os.path.exists(file_path):
       os.remove(file_path)
   try:
       page.httpsend(
           method='GET',
           func='httpthissend',
           url=download_url,
           header=headers,
           filename=file_path,
           timeout=60,
       )
   finally:
       page.web_data.pop('data', None)
   ```
4. **独立 Python `requests` 请求 / 静态 CDN 下载（`send_by_web=False`）**：
   - 将影刀 `\r\n` 分隔的多行 `headers` 字符串解析为标准 Python `dict`，调用 `resp = requests.request(method, url, headers=headers, data=payload, timeout=30)` + `resp.raise_for_status()`（或静态文件用 `zbot.tools.download_file(url, zd_directory, zd_file_name, headers)`）。
   - **属性差异警示**：影刀的 `http_response.content` 在文本接口中实际是**解码后的字符串 `str`**（对应 `requests` 的 **`resp.text`**，而非 `bytes` 类型的 `resp.content`）！例如剥离回调前缀 `http_response.content[2:]`，在 `requests` 中必须写为 **`resp.text[2:]`**。

#### 多层转义表单与百列 `rpt_config` 无损迁移规范
聚水潭等 ERP 的查询（`LoadDataToJSON`）与异步导出（`CreateAsyncExport` / `ExportExcelByCondition`）报文中，`search`、`__CALLBACKPARAM` 与 `rpt_config` 常包含 30~130+ 列的完整列元数据：
1. **严禁手抄或删减列**：必须运行 `locate_and_extract_yingdao.py --dump-payloads <临时目录>` 无损提取解码后的完整 JSON 结构，核对导出的精确列数与列顺序，**100% 原样保留全部列定义**。
2. **就地结构化拼装（不抽顶层全局常量）**：直接在 `def start(...)` 内对应的 `# N. 提交异步导出任务` 步骤处定义 `rpt_config` 列表或模板并通过 `json.dumps(..., ensure_ascii=False, separators=(',', ':'))` + `urllib.parse.quote(val, safe='')` 动态注入起止日期与租户参数，保持模块顶层干净。
3. **必清抓包残留硬编码**：将源码 URL 或 `Referer` 中残留的写死客户公司 ID（如 `owner_co_id=10000001`）与写死 13 位时间戳（如 `ts___=1700000000000`）统一修复为动态提取（如 `ck.dic.get('u_co_id', '')`、`int(time.time() * 1000)`）。

### 2.3 日期、文本、正则、JSON 与日志 (`datetime` / `text` / `json` / `programing`)

| 影刀 `xbot_visual` 调用 | 信鸽 `zbot` / Python 标准库写法 | 注意事项 |
| :--- | :--- | :--- |
| `datetime.difference(begin_datetime=s, end_datetime=e, unit="day")` | `zbot.date.opt_difference_date(s, e)` | 返回 `int`（`e - s` 天数；按日闭区间遍历需 `range(diff + 1)`） |
| `_, d2 = datetime.add(datetime=d1, timeway="increase"\|"decrease", duration=n, unit="day", output_text=True)` | `d2 = zbot.date.opt_increment_datetime(date_str=d1, duration=int(n), type=DateOptType.ADD\|MINUS, mode=DateOptMode.DAY)` | 影刀返回 `(datetime_obj, str)` 二元组，信鸽直接返回格式化 `str` |
| `datetime.to_timestamp(datetime=d, timestamp_level="second"\|"millisecond")` | • 当前时间：`int(time.time())` / `int(time.time() * 1000)`<br/>• 指定日期串 `d`（如 `'2026-01-01'`）：`int(datetime.strptime(f"{d} 00:00:00", "%Y-%m-%d %H:%M:%S").timestamp())`（毫秒 `* 1000`；当日末用 `23:59:59`）或 `zbot.date.convert_timestamp(f"{d} 00:00:00", type=0\|1)` | 抖店/罗盘账单与订单接口高频使用秒级起止时间戳（`00:00:00` ～ `23:59:59`） |
| `datetime.to_string(datetime=None, format="%Y-%m-%d")` | `zbot.date.get_current_datetime().curr_day` | 直接读 `.curr_day` / `.yester_day` 属性 |
| `text.extract_content_from_text(text=t, extract_way="custom", regular_pattern=p, just_get_first=True)` | `zbot.text.extract_content(t, p, first=True)` | **无匹配返回 `''`（非 `None`）**；多行匹配可用 `re.search(p, t, re.S)` |
| `text.replace_content_from_text(text=t, replace_way="content", replace_text=old, dest_text=new)` | `t.replace(old, new)`（`regular` 用 `re.sub(pattern, new, t)`） | — |
| `json.to_json(text=s)` / `json.to_text(json=obj)` | `json.loads(s)` / `json.dumps(obj, ensure_ascii=False)` | — |
| `dictionary.get_value(dict=d, key=k, ...)` | `d[k]` 或 `d.get(k, v)` | — |
| `workflow.list_iterator(list=lst, ...)` | `for item in lst:`（带下标用 `enumerate(lst)`） | — |
| `programing.sleep(random_number=False, seconds="5")` | `time.sleep(5)`（随机用 `time.sleep(random.randint(a, b))`） | — |
| `programing.log(type="info"\|"warning"\|"error", text=msg)` | 跟随目标工程兄弟流程：`GLV_LOG.p().info(msg)` / `.warn(msg)` / `.error(msg)` 或 `zbot.log.info(msg)` / `.warning(msg)` / `.error(msg)` | 同应用内保持日志风格统一 |
| `xbot_visual.decrypt(...)` | 从 `GLV_Z` / 上游账号入参读取（严禁还原硬编码明文密码或密钥） | 影刀加密字面量包装 |

### 2.3b Excel 本地读写、文件操作与高频 `glv` 全局变量对照（基于全司 2,823 流实证）

| 影刀 `xbot_visual` / `glv` 写法 | 信鸽标准迁移写法 | 说明与避坑 |
| :--- | :--- | :--- |
| `excel.launch` + `excel.write_data_to_workbook` + `excel.close`（全库 **1,500+ 次**，常配 `06LIST转数组` 构成占全司 24% 的原型 A） | 优先用基础包标配 `openpyxl.Workbook()` 建表写入（配合 `LIST_dic_list(..., def_str='否')`，逐格设 `'' if v is None else str(v)` + `cell.number_format = '@'` 防科学计数法），零 WPS 依赖；确需操作既有 `.xls`/复杂公式表时再用 `zbot.excel.excel(drive=ExcelDrive.WPS)`（必配 `try...finally: book.close(); app.quit()`） | 参见 `templates/flow_json_to_excel.py.tpl` |
| `excel.read_data_from_workbook` / `get_sheet_name` / `get_row_count` / `get_first_free_row` / `remove_row` / `set_format` | `openpyxl.load_workbook(...)`（`ws.sheetnames`、`ws.max_row`、`ws.delete_rows(...)`、`cell.number_format = '@'`）或 `a8499646584401379328.excel.read_excel(...)` | 读导出 `.xlsx` 遇异常行数先调 `ws.reset_dimensions()` |
| `file.remove` / `file.if_exist` / `file.rename` / `file.move` / `file.copy` / `file.get_file_parts` | `os.remove` / `os.path.exists` / `os.rename` / `shutil.move` / `shutil.copy2` / `os.path.splitext`（或 `zbot.file.*`） | 路径拼接一律 `os.path.join`（`MT001`） |
| `glv['gvar_授权Token']`（全库 **2,973 次**） | **无需读取**：信鸽 `data_storage(glv=GLV_Z, ep_token='', ...)` 内部自动从 `GLV_Z` 获取 | 切勿盲目照搬 `GLV_Z['gvar_授权Token']` 致 `KeyError` |
| `glv['glv_店铺ID']` / `glv['gvar_shopId']` / `glv['gvar_account_id']` | 优先接收 `start_execute.py` 透传参数（`shop_id`/`shop_num`/`cfg_data`），次选接口动态获取 | — |
| `glv['_glv_userAgent']` | 直接用 `page.get_user_agent()` | 严禁写死 `Chrome/1xx`（`SC002`） |

### 2.4 `selectorsV2.xml` 元素库 → `PathType.XPATH` / `PathType.ZPATH`

1. **常规同文档元素 → 优先提炼为简洁 `PathType.XPATH`**：提取目标节点唯一语义属性（如 `id`、`name`、`placeholder`、业务 `class` 或按钮文本），改写为标准 XPath（如 `'//button[.//span[text()="导出"]]'`），剔除脆弱绝对下标与动态哈希属性。
2. **跨 `iframe` 层级选择器 → 映射为 `PathType.ZPATH`**：按序转换为 `list[dict]`（`x:name` → `"name"`，生效属性列表 → `"selectd"` **无第二个 `e`**，键值 → `"attr"`，`<web x:name="iframe">` 节点加 `"zd-iframe-idx": 0`），用 `page.get_element(path=zpath_list, type=PathType.ZPATH)` 一步穿透。

---

## 3. `xbot_extensions` 全平台扩展指令映射字典

### 3.1 `activity_7d3d5b02`（纵道基础流程指令集）↔ `a8509353705923231744`

| 影刀扩展 (`activity_7d3d5b02.*`) | 中文指令名 | 信鸽 `a8509353705923231744` 精确映射 | **参数与行为差异警示** |
| :--- | :--- | :--- | :--- |
| `process1` | `01参数初始化` | `param_module.paramItal(GLV_Z, data)` | 仅在 `main.py` 调用 |
| `process2` | `02判断执行消息` | `message_module.deter_exe_msg(glv=GLV_Z, sign=..., uni_ident=..., sub_flow_jg=...)` | **`True` = 已执行过（跳过）** |
| `process24` | `02判断子流程执行` | `res = message_module.dete_exec_msg_sub(app_process=..., shop_sign=..., curr_process=..., glvc=GLV_Z, j_status=...)` | 影刀返回二元组；**信鸽返回 `dict`**，`res['zd_opt_result'] == False` 为需执行（`start_execute.py` 用） |
| `process6` | `02保存执行消息` | `message_module.save_msg(glv=GLV_Z, content=..., send='否', store='是', state='成功', sign=..., data_cnt=..., data_tms=...)` | 与 `deter_exe_msg` 的 `sign` 严格成对匹配 |
| `process8` | `03创建文件夹` | `create_folder.folder_create(directory=..., date=..., data_platform=..., data_module=..., shop_sign=...)` | `date` 在第 2 位；无子店层级时 `shop_sign=None` |
| `process9` | `03获取文件名称` | `tool.Tools.get_file_name(start_date=..., end_date=..., file_name=...)` | 核对兄弟流程 `file_name` 命名惯例 |
| `process10` | `05表格新增列` | `zd_row_count, zd_gauge_data = excel_module.add_excel_col(file_path=..., add_col=..., glv=GLV_Z, sheet_name=..., excel_head_row=1, del_excel_before=0, del_excel_after=0, is_timestamp='否', time_year_no=4, open_pwd='')` | 1. **严禁传非空 `str_col`（L186 `"'" + val` 遇数值必炸 `TypeError`）、无守卫 `flow_key=flow_name`（未配 `mteReplace` 必崩）与 `end_excel=True`**；<br/>2. 单日 `'RPA日期'` 必须加前导 `\"'\"`（高频审计列常见 `'RPA日期'`、`'店铺名'`、`'RPA店铺ID'`、`'RPA账号'`）；<br/>3. 必须解包双返回值并透传 `data_storage`；<br/>4. 底层已内置 `判断A1列` 校验且仅 `zd_row_count > 2` 时删表前/表后行 |
| `process19` | `06LIST转数组`（全库 **682 次**） | `data_module.LIST_dic_list(lst=..., dic_arr=..., col_arr=..., defed='', append={}, def_str='否')` | `openpyxl` 写盘时 `def_str='否'` 并设 `cell.number_format = '@'`；WPS 写盘可用 `def_str='是'`；**严禁调有源码 Bug 的 `excel_module.ass_excel_data`** |
| `process11` / `process15` | `06判断数据范围` / `06判断筛选KEY` | `data_module.judge_data_range(data_range, data_value)` / `data_module.judge_key(glv=GLV_Z, file_path=..., flow_key=...)` | — |
| `process20` | `07获取网页内容` | `page.goto(url)` + `page.get_text()` +（淘系遇“被挤爆啦”调 `a8536964372896784384.tools.check_slider_info`）+ JSONP 剥壳 | 若需隔离上下文新开页则 `try...finally: temp_page.close()` |
| `process23` / `process120` | `05表格另存为` / `20csv、xls转xlsx` | `excel_module.excel_save(s_file_path=..., suffix='xlsx', text=[])` | 返回 `(zd_folder_name, zd_file_name)` |
| `process22` / `process31` / `process43` | `10切分Excel表格` / `05表格重复列` / `88结束Excel表格进程` | `excel_module.cut_excel` / `excel_repeat_col` / `end_excel` | — |
| `process36` / `process49` / `process47` | `05表格列拆分` / `05百分比转为小数` / `07复制excel列` | 使用原生 Python / `openpyxl` 按顺序内联实现 | **严禁调用 `excel_module.split_excel_col`（源码漏 `enumerate` 且写死第 2 行必崩）与 `data_module.tran_dict`（源码把 `=` 错写为 `==` 静默失效）** |
| `process14` / `process95` | `08数据存储` / `08数据存储（高效）` | `data_module.data_storage(glv=GLV_Z, ep_token='', file_path=..., file_ident=f'{flow_name}_unique', field_ver='跳过', split_table=..., replace_char=..., table_row_sum=..., table_head_data=..., plat_name=..., shop_name=...)` | 丢弃影刀专属的 `扩展存储`、`全量清空`、`驱动类型`、`结束Excel进程` 参数；`field_ver` 固定传 `'跳过'`；`ep_token=''` 无需读 `glv['gvar_授权Token']` |
| `process21` / `process78` / `process123` | `09获取邮箱验证码` / `14当前小时判定` / `82获取UserAgent值` | `tools_module.get_email_verify_code(...)` / `datetime.datetime.now().hour` / `page.get_user_agent()` | — |
| `process112` | `19文件弹框下载` | 优先改用 `page.downlaod` / `page.httpsend(..., filename=file_path)`；仅纯 UI 另存为时调 `a8499646584401379328.change_chrome.handle_download_box` | — |
| `process79` / `process93` | `15判断昨日数据更新` / `15判断当前是否补数` | `tools_module.judg_yesterday_data_update` / `judg_data_is_back` | — |
| `process89` | `16获取日周月日期` | `tools_module.generate_date_data_dwm(day_type=..., stat_date=...)` | 信鸽不支持 `'scope'`，遇 `'scope'` 直接取 `(start_date, end_date)` |
| `process107` | `18获取账号流程配置` | `param_module.get_flow_cfg(glvc=GLV_Z, account=account, flow_key=flow_name, default={}) or {}` | 务必加 `or {}` 防止 `None` |
| `process58~64` / `process90~103` | `60MySQL-*` / `70PostgreSQL-*` | `mysql_module.*` / `pgsql_module.*` | `pgsql_module.init_glv` 失败返回 `None` 需判空 |

### 3.2 `activity_62d305bf` / `activity_4911ed60` / `activity_efba473f` / `activity_212eef6d`（基础工具与浏览器请求）

| 影刀扩展调用 | 中文指令名 | 信鸽等价转换写法 |
| :--- | :--- | :--- |
| `activity_62d305bf.process1` / `process2` | `读取Excel文件` / `读取CSV文件` | `a8499646584401379328.excel.read_excel(...)` / 标准库 `csv.DictReader` |
| `activity_62d305bf.process3` | `3.组装SQL` | `a8499646584401379328.sql.package_by_dictList(...)` |
| `activity_62d305bf.process4` | `11.获取网页cookie` | `ck = page.get_cookies()` → 字符串用 **`ck.str`**，字典用 **`ck.dic`** |
| `activity_62d305bf.process5` / `process6` | `获取日期对象` / `获得日期增减` | `zbot.date.get_current_datetime()` / `zbot.date.opt_increment_datetime(...)` |
| `activity_62d305bf.process10` | `2.解压文件` | `zbot.file.unzip(zip_path, dst_dir)` 或标准库 `zipfile.ZipFile` |
| `activity_62d305bf.process11` | `6.参数URL转码` | `urllib.parse.quote(str(val), safe='')` |
| `activity_62d305bf.process24` / `process26` | `获取网页本地/会话空间内容` | `page.executescript('return window.localStorage.getItem("key");')` / `sessionStorage` |
| `activity_62d305bf.process29` / `process35` | `99谷歌浏览器切换用户` / `21关闭浏览器另存为` | `a8499646584401379328.change_chrome.Chrome` / `handle_download_box` |
| `activity_62d305bf.process34` / `activity_efba473f.process1` | `99判断日期范围` / `判断日期范围` | `a8499646584401379328.other.judge_date_range(type='day', sdate=..., days=...)`（或直接用 `zbot.date.opt_difference_date` 内联判断） |
| `activity_efba473f.process3` | `操作日期拆分` | `a8499646584401379328.other.split_date_range(start_date, end_date, split_threshold)` |
| `activity_62d305bf.process38` | `通用写入记录表` | `a8499646584401379328.other.universal_writing_table(...)` |
| `activity_62d305bf.process39/40` / `activity_212eef6d.process5` | `80发起浏览器请求（GET/POST）` / `操作-发起GET请求` | `a8509353705923231744.http_module.opt_send_get` / `opt_send_post` 或 `page.httpsend(..., func='httpthissend')` |

### 3.3 `activity_4d679685`（抖音抖店 / 电商罗盘扩展指令集）↔ `a8728973842398773248` / 本地工具 / 会话直取

| 影刀扩展 (`activity_4d679685.*`) | 中文指令名 | 信鸽标准迁移写法（按工程已装包与本地模块自适应） |
| :--- | :--- | :--- |
| `process6` | `01抖店-获取_lid` | 已装 `a8728973842398773248` 时调 `from a8728973842398773248.opt_by_auth import generate_auth_lid`；未安装时直接内联 `f"{str(int(time.time() * 1000))[5:]}{random.randint(1000, 9999)}"` |
| `process7` | `01抖店-获取_token&ttwid` | 若工程已有 `douyin_utils.get_common_tokens(page)` 则直接复用；否则内联 `page.httpsend(method='GET', func='httpthissend', url='https://fxg.jinritemai.com/common/index/index', ...)` 取返回 JSON 的 `data.token` 与 `page.get_cookies().dic.get('ttwid', '')` |
| `process13` | `01抖店-获取x-secsdk-csrf-token` | 若工程已有 `douyin_utils.get_secsdk_csrf_token(...)` 则直接复用；否则向同域 `/getSecsdkCsrfToken` 发请求提取 `x-ware-csrf-token` 响应头第 2 段（`val.split(',')[1].strip()`） |
| `process28` | `01抖店-获取BY_MSToken` | 直接在 `start()` 内执行 `ms_token = page.executescriptV3("(() => localStorage.getItem('msToken'))()")`（兼容单元素 `list` 解包，兜底读 `page.get_cookies().dic.get('msToken', '')`） |
| `process14` | `02获取罗盘店铺信息` | `from a8728973842398773248.opt_by_base import fxg_shop_info` → `_, shop_id, actual_shop_name = fxg_shop_info('电商罗盘')` |
| `process29` | `06罗盘-获取成交金额（30天）` | 在罗盘页面会话下用 `page.httpsend(method='GET', func='httpthissend', ...)` 请求罗盘核心指标接口并解析近 30 天成交额（若工程已有现成辅助函数则直接复用） |
| `process5` / `process12` | `01抖店-获取X-Bogus` / `01抖店-获取A-Bogus-去除版权符` | ① **先查目标信鸽工程**顶层 `a*` 包或同目录本地 `dy_sign.py`，有则直接 `import` 复用（严禁重复搬运）；② **仅目标工程缺失时**首次按 `locate_and_extract_yingdao.py` 定位出的源影刀扩展 `Tools.py` + `resources/new_AB_SIGN.js`（或 `xb_sign.js`）无损迁出 1 份：Python 包装统一落为 `dy_sign.py`（延迟 `import execjs` 并设 `execjs.get()._tempfile = True`），`.js` 文件**直接用文件拷贝命令原样复制到 `resources/`（严禁读取或改写 `.js` 内容）**；③ **仅当源影刀缺失 `xbot_extensions/` 源码/资源时**才留空 `# TODO` |

### 3.4 淘系、拼多多、京东与全平台企业扩展包对照表（基于 37 套企业指令集实证）

| 影刀扩展包 | 中文指令 / 功能（精确编号） | 信鸽标准迁移写法 |
| :--- | :--- | :--- |
| `activity_55c03fbd` / `activity_62d305bf.process15` | `process1`/`13` `01淘宝H5APISign`；`process2`/`3` `dynamicToken`；`process7~9` `99淘宝滑块验证`；`process11`/`12` 店铺信息 | • MTOP 签名：已装 `a8536964372896784384` 时 `sign, t_ms = get_tb_H5APISign(page, app_key, data_json)`（或复用本地 `taobao_utils`）；<br/>• 滑块：`a8509353705923231744.captcha_module.ali_captche_base_v1(page)` / `a8536964372896784384.tools.check_slider_info(resp_text)`；<br/>• `dynamicToken`：目标工程缺失且源端带 `resources/dynamicToken.js` 时直接文件拷贝原样迁出 |
| `activity_19db8723`（拼多多流程指令集） | `process1` `99获取ANTI`、`process2` `01获取店铺名称`、`process3`/`4` 字体解密、`process5`/`7`/`9` `ANTI V2/营销V3/V3` | 映射至 `a8744590730164502528`：`shop_info()`、`anti_info()`/`anti_info_v3()`/`anti_info_yx_v3()`、`obtain_font_object(font_path)` + `restore_font_data(font_map, text)`（`_lib.py` 依赖 `fonttools>=4.38.0`） |
| `activity_1fb702bb`（京东流程指令集） | `process2` `01获取京东商智uuid`（**413 次**）；`process5` `user_mnp`（94 次）；`process6` `x_req_sign`；`process4`/`7` `H5ST加签`；`process8` `SHA256` | ① 目标工程已装 **`a8787762173989027840`** 时直接调用 `opt_mnp_sign.{get_uuid_sign, get_user_mnp_sign, get_x_req_sign}` 与 `opt_h5st_sign.get_h5st_sign(appid, code, body)`（`process8` 用 `hashlib.sha256`）；② 否则优先原样拷贝源端 `resources/*.js` 迁出 1 份；③ 仅源端缺源码时留 `# TODO` |
| `activity_ae2d5c92`（快手） / `activity_b8662e7e`（小红书） / `activity_29a8b4df`（微店） | 快手 `process6` `NS_sig3` / 切店；小红书 `process3` `XS值` / `process5` GET；微店 `process1`/`2` `wx_v3` 加解密 | 优先复用目标工程既有 `ks_*` / `xhs_sign.py` / `a8509782927837839360.ks_login.ks_switch_shop`；缺失且源端应用或扩展自带 `resources/*.js`（`get_ks_NS_sig3.js`/`sign_xs.js`/`xs.js`/`wx_v3.js`）时直接原样拷贝迁出；GET 请求转 `page.httpsend(..., func='httpthissend')` |
| `activity_f2cebb1a`（微盟） / `activity_212eef6d`（TikTok） / `activity_c426e288`（美团） / `activity_e3c10cf5`（虾皮） / `activity_17d70f33`（唯品） | 微盟 `bosId/key/token/merchantId/切店`；TikTok `GET/POST/ms_token/切店`；美团 `MTGSIG`/GET；虾皮与唯品切店/店铺信息 | 店铺/租户 ID 优先由 `start_execute.py` 透传或动态会话接口提取（首跳 `page.goto` 禁写死商户路径）；同源发包统一用 `page.httpsend(..., func='httpthissend')` 或 `a8509353705923231744.http_module.{opt_send_get, opt_send_post}`；美团 `MTGSIG` 无法复用/免签时留 `# TODO` |
| `activity_d38b4d9c` / `activity_228201ae` / `activity_784ea274` / `activity_7bca6d` / `activity_d46c23e1` | 纵道各平台登录扩展指令集 | 映射至 `a8509782927837839360`（通常在 `main.py` 执行，务必对照 `zbot-and-packs-api.md` §2.3 核实 `tuple` 与 `dict` 返回形态） |
| `activity_531848f2` | 纵道云雀 ERP 指令集 | 登录用 `a8509782927837839360.lark_erp_login.lark_login`；账单上传由 `data_storage` 或 `a8509353705923231744.larkerp_module` 处理 |
| `activity_9b69dc` / `shadowbot_datatime` / `shadowbot_list` / `web_action` / `activity_efba473f.process2` | `process2` URL 编码（**421 次**）/ 常用日期（**358 次**）/ 多维↔一维列表转换 / 日期选择器 / 放假判定 | 直接替换为 Python 标准库（`urllib.parse.quote(str(v), safe='')`、列表推导式、`datetime`）或 `zbot.date.get_current_datetime()` |
| `activity_f026eecc` | Json 数据递归提取 | 接口结构明确时直接 `json.loads` 按键路径读取，避免引入多余递归辅助函数 |
| `activity_4db973e3` / `activity_4f0f15d7` / `activity_jfbym` | 各类 Web 滑块、点选验证码扩展 | 阿里 `nc_1_n1z` 滑块可用 `a8509353705923231744.captcha_module.ali_captche_base_v1` 或 `a8536964372896784384.tools.check_slider_info`；双图/点选用 `ele.screenshot` + `zbot.verification` + `zbot.win.zwin().moveRandomTo` |

### 3.5 缺失 `xbot_extensions/` 目录与强风控扩展的 v3.0 处置规约

1. **影刀包不含 `xbot_extensions/` 源码目录时的标准处理**：
   - 许多导出的影刀工程仅含 `xbot_robot/`（扩展源码缓存在开发机全局目录）。此时 `locate_and_extract_yingdao.py` 会从 `_block=("...")` 元数据自动提取**中文指令名**与**完整入参/出参变量表**。
   - 直接对照 §3.1～§3.4 的中文指令名与入参语义完成映射，**切勿因本地没有 `xbot_extensions/` 目录而报错停止**。
2. **本地工具复用 vs 严禁擅自拆包**：
   - **严禁修改任何 `a<19位数字>` 目录**，也**严禁在迁移子流程时擅自新建 `*_utils.py`**。
   - 若 `inspect_xinge_env.py` 探测到目标信鸽工程**已存在** `dy_sign.py`、`douyin_utils.py`、`jzt_http.py`、`taobao_utils/` 等本地工具模块，直接 `import` 复用以保持全项目一致。
3. **非风控自定义扩展 → 脱壳拍平内联进 `start()`**：
   - 若可读到扩展 `.py` 源码且属于常规数据组装或请求封装，剥离 `xbot` 依赖后按顺序直接拍平内联进 `def start(...)`（仅同文件重复调用 `>= 2` 次才抽局部函数）。
4. **加签扩展三段式无损迁移原则（先查复用、缺则首次原样迁出、绝不倒退 `# TODO`）**：
   - **① 先查并复用目标工程既有资产**：先查 `inspect_xinge_env.py` 报告的目标信鸽顶层企业 `a*` 包与同目录本地加签模块（如 `dy_sign.py`、`xhs_sign.py`），**已有则直接 `import` 复用，严禁重复搬运**；
   - **② 仅目标工程缺失时首次无损迁出 1 份供全应用共享**：目标工程无现成封装、但源影刀自带可运行源码与资源（`extension_calls[].source_file`、`local_assets.invoked_modules`、`local_assets.resource_files` 或主工程 `module*.py`）时，统一将 Python 包装落为 `<平台前缀>_sign.py`（抖店/罗盘统一 `dy_sign.py`，延迟 `import execjs` 并设 `execjs.get()._tempfile = True`，仅清理 Python 包装内调试样例），**`.js` 资源文件必须直接用文件拷贝命令原样复制到 `resources/<原文件名>`（严禁读取全文或改写 `.js` 内 `init_cookie` 等代码）**，并在交付卡片列明新增文件及 `PyExecJS`/`Node.js` 运行依赖，确保迁移前能跑通的加签迁移后依然可跑通；
   - **③ 仅源端缺失源码/闭源不可得时留空 `# TODO`**：仅当目标工程无现成封装且源影刀缺失 `xbot_extensions/` 源码/资源或调用闭源 `.pyd` 时，严禁 AI 盲猜编造算法或退化为 UI 点击流，留空签名变量标注 `# TODO: 请开发者在此补充 <参数名> 加签逻辑` 并搭齐 100% 顺序框架。
5. **异步导出历史轮询与 OSS/CDN 外部直链下载避坑（来自实测案例）**：
   - **轮询列表必须先匹配 `download_id` 再判状态**：部分老影刀流程在遍历 `downloadItemList` 时误将 `if item['status'] != 'SUCCESS': break` 写在 `download_id` 比对之前，一旦列表第 0 条是他人刚触发的进行中任务就会提前 `break` 导致死等超时；迁移时必须优化为**先 `if item.get('download_id') != down_id: continue` 锁定本任务，再判 `FAIL` 立即抛错、`SUCCESS` 退出**（若同目录工具已有健壮封装如 `douyin_utils.download_export_task` 则优先直接复用）。
   - **OSS/CDN 临时签名直链优先走 `page.downlaod`**：源影刀通过 `downloadFileFromId` 等接口换取临时直链并用浏览器另存为落盘时，若直链为第三方 OSS/CDN 域名，优先采用 **`page.downlaod(url=down_url, path=zd_directory, file_name=zd_file_name)` + 文件落盘轮询 + CSV/xlsx 标准化**（由浏览器按域自动隔离 Cookie），**避免直接把带平台主域 `Cookie` 的 `requests.get` 封装（如仅针对同域接口的 `download_excel_with_session`）拿来下外部 OSS 链接**。
