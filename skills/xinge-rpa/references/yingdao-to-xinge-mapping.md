# 影刀 `xbot_visual` 与扩展包迁移字典 (`yingdao-to-xinge-mapping.md`)

本手册提供从影刀（ShadowBot / `xbot` / `xbot_visual` / `xbot_extensions`）到信鸽（`zbot` / 三大 `a*` 公共指令集 / Python 标准库）的一手实证映射规范，重点标注高危语义陷阱、超长百列报文无损迁移方法、选择器转换规则及扩展指令内联策略。

---

## 1. 四大已实证高危语义陷阱（迁移必查红线）

影刀可视化积木导出的 Python 代码在循环边界、包含判断、变量求值与子流程出参上与原生 Python 直觉存在重大差异，迁移时**严禁凭字面盲目直译**。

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
- **实证依据**：影刀积木界面文案为「`operand1` 包含 `operand2`」，导出代码形如 `workflow.test(operand1=http_response.content, operator="in", operand2="已发送验证码")`。
- **错误直译**：`http_response.content in "已发送验证码"`（方向彻底颠倒，条件恒假！）
- **正确转换**：**必须反转左右操作数，写为 `operand2 in operand1`**（同理 `"not in"` 转为 `operand2 not in operand1`）：

```python
# 影刀源码
if xbot_visual.workflow.test(operand1=resp_text, operator="in", operand2="已发送验证码", ...):
    ...

# 信鸽正确转换（判断 operand1 是否包含 operand2）
if "已发送验证码" in resp_text:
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
- **影刀特征**：可视化赋值积木全部生成 `x = xbot_visual.programing.variable(value=lambda: expr)`，JSON 解析等入参也包裹 `text=lambda: resp.content[2:]`，字符串拼接全部包裹 `xbot_visual.sh_str(v)`。
- **正确转换**：直接剥离 `programing.variable` 与 `lambda:` 壳层还原为原生表达式，将 `sh_str` 拼接重构为 f-string（如 `f"{account}-{shop_name}"`），并**主动删除源代码中赋值后从未被读取的死变量**。

### 陷阱 ④：`process.run(process="processM")` 同应用辅助子流程调用内联
- **影刀特征**：主子流程通过 `res = xbot_visual.process.run(process="process10", package=__name__, inputs={"autoid": task_id}, outputs=["download_url"])` 调用同工程另一个 `process10.py`，被调文件在底部 `finally: args["download_url"] = download_url` 回传出参，调用端用 `res.download_url`（单输出时部分写法直接解包或读属性）取值。
- **正确转换（单文件自包含）**：使用 `locate_and_extract_yingdao.py` 自动递归解析被调的 `processM.py`，**将其重构内联为当前信鸽业务 `.py` 内部的 `_私有辅助函数`**（例如 `def _poll_export_task_url(cookies_str, autoid) -> str:`），把 `finally: args["out"] = val` 改为标准 `return val`。**严禁在信鸽应用目录中额外生成孤立的 `process10.py` 碎片文件**。

---

## 2. `xbot_visual` 标准指令 → 信鸽 `zbot` / Python 对照表

### 2.1 网页与浏览器控制 (`xbot_visual.web.*`)

| 影刀 `xbot_visual` 调用 | 信鸽 `zbot` 标准转换写法 | 关键工程要求 |
| :--- | :--- | :--- |
| `web.get(web_type="chrome", mode="activated", ...)`（常伴随外层 `while _xbot_retry_time <= 3` 机械模板） | `web = zweb()`<br/>`page = web.get_current_page()` | 剥离冗余的 `_xbot_retry_time` 循环；复用的主登录页签**严禁在子流程内关闭** |
| `web.create(web_type="chrome", value=url, ...)` | `temp_page = web.open(url)` | 若只是在同域跳转，优先复用 `page.goto(url)`；若确需新开页签（如跨 `bi.` 域取 Cookie），**必须包裹 `try...finally: temp_page.close()`** |
| `web.browser.navigate(browser, mode="url", url=u)` | `page.goto(u)` | 页内导航后可配合 `time.sleep(...)` 或 `page.wait_element(...)` |
| `web.browser.reload(browser=...)` | `page.reload()` | — |
| `web.browser.close(operation="close_specified", browser=b)` | `temp_page.close()` | 移入 `finally:` 块确保异常时必释放页签 |
| `web.browser.get_details(browser, operation="html"\|"text"\|"url")` | `page.get_html()` / `page.get_text()` / `page.executescript("return window.location.href;")` | — |
| `web.get_cookies(...)` / `web.get_cookies_v2(...)` | `ck = page.get_cookies()` | `ck.str` 为请求头字符串，`ck.dic` 为键值字典 |
| `web.element.click(browser, element=package.selector("..."), simulate=...)` | `page.get_element(path, type=...).click(type=ClickType.Interface\|Manual)` | `simulate=False`（真实鼠标）对应 `ClickType.Manual` |
| `web.element.input(browser, element=..., text=val, ...)` | `page.get_element(path, type=...).input(val, mode=InputMode.Default\|Manual)` | 密码框或受风控输入框建议 `InputMode.Manual` |
| `web.element.hover(browser, element=...)` | `page.get_element(path, type=...).hover()` | — |
| `web.element.get_details(browser, element=..., operation="text"\|"attribute", attribute_name=...)` | `ele.value()` 或 `ele.attribute(name)` | — |
| `web.element.wait(browser, element=..., state="appear"\|"disappear", timeout=...)` | `page.wait_element(path, type=..., duration=int(timeout))` 或轮询 `page.exist_element(...)` | — |

### 2.2 HTTP 请求、文件下载与超长百列报文无损迁移 (`xbot_visual.web_service.*`)

#### 三种请求/下载形态转换
1. **常规 HTTP 接口请求（`rest_request(..., send_by_web=False, save_to_file=False)`）**：
   - 将影刀以 `\r\n` 分隔的多行 `headers` 字符串解析为标准 Python `dict`。
   - 转换为 `resp = requests.request(method, url, headers=headers, data=payload, timeout=30)` + `resp.raise_for_status()`。
   - **属性差异注意**：影刀的 `http_response.content` 在文本接口中实际是**解码后的字符串 `str`**（对应 `requests` 的 **`resp.text`**，而非 `bytes` 类型的 `resp.content`）！例如影刀中剥离 ASP.NET 回调前缀 `http_response.content[2:]`，在 `requests` 中必须写为 **`resp.text[2:]`**。
2. **借用浏览器上下文请求（`rest_request(..., send_by_web=True, browser=web_page)`）**：
   - 转换为 `page.httpsend(method=method, url=url, header=headers, body=payload, timeout=30)`，或使用 `a8509353705923231744.http_module` 的 `opt_send_get` / `opt_send_post`。
3. **文件下载（`rest_request(..., save_to_file=True)` 或 `web_service.download(...)`）**：
   - **首选方式（浏览器会话直落盘，无弹窗依赖）**：
     ```python
     page.httpsend(method='GET', func='httpsend', url=down_url, header=headers, filename=file_path, timeout=60)
     ```
   - **备选方式（纯 HTTP 流式下载）**：
     ```python
     zbot.tools.download_file(url=down_url, save_dir=zd_directory, filename=zd_file_name, headers=headers)
     ```
   - 下载完成后建议校验 `if not os.path.exists(file_path) or os.path.getsize(file_path) == 0: raise RuntimeError(...)`。

#### 多层转义表单与百列 `rpt_config` 无损迁移规范
聚水潭等 ERP 的查询（`LoadDataToJSON`）与异步导出（`CreateAsyncExport` / `ExportExcelByCondition`）报文中，`search`、`__CALLBACKPARAM` 与 `rpt_config` 常包含 30~130+ 列的完整列元数据及多层反斜杠转义（单行可达 130KB）：
1. **严禁手抄或删减列**：必须运行 `locate_and_extract_yingdao.py --dump-payloads <临时目录>` 无损提取解码后的完整 JSON 结构，核对导出的精确列数与列顺序，**100% 原样保留全部列定义**（列集合或顺序变化会直接导致下游数据库字段校验失败或错位）。
2. **推荐结构化拼装**：在子流程模块顶层将 `rpt_config` 定义为清晰的 Python `list[dict]` 常量（或原样保留经校验的 JSON 模板串），通过 `json.dumps(..., ensure_ascii=False, separators=(',', ':'))` 与 `urllib.parse.quote(val, safe='')` 动态注入业务日期 `start_date`/`end_date`、单量 `data_count` 及租户 ID，彻底杜绝手工拼接三层 `\\\"` 转义出错。
3. **必清抓包残留硬编码**：
   - 影刀源码 URL 或 `Referer` 中常残留抓包时的写死客户公司 ID（如 `owner_co_id=10000001&authorize_co_id=10000001`）与写死 13 位时间戳（如 `ts___=1700000000000`、`_t=1700000000000`）。
   - 迁移时必须统一修复为动态提取（如 `u_co_id = ck.dic.get('u_co_id', '')`、`ts_ms = int(time.time() * 1000)`）。

### 2.3 日期、文本、正则、JSON 与基础编程 (`datetime` / `text` / `json` / `programing`)

| 影刀 `xbot_visual` 调用 | 信鸽 `zbot` / Python 标准库写法 | 注意事项 |
| :--- | :--- | :--- |
| `datetime.difference(begin_datetime=s, end_datetime=e, unit="day")` | `zbot.date.opt_difference_date(s, e)` | 返回 `int`（`e - s` 天数） |
| `_, d2 = datetime.add(datetime=d1, timeway="increase"\|"decrease", duration=n, unit="day", output_text=True)` | `d2 = zbot.date.opt_increment_datetime(date_str=d1, duration=int(n), type=DateOptType.ADD\|MINUS, mode=DateOptMode.DAY)` | 影刀返回 `(datetime_obj, str)` 二元组，信鸽直接返回格式化 `str` |
| `datetime.to_timestamp(datetime=None, timestamp_level="millisecond"\|"second")` | `int(time.time() * 1000)`（毫秒） / `int(time.time())`（秒） | 若转换指定时间串 `dt_str`（`%Y-%m-%d %H:%M:%S`），用 `zbot.date.convert_timestamp(dt_str, type=1\|0)` |
| `datetime.to_string(datetime=None, format="%Y-%m-%d")` | `zbot.date.get_current_datetime().curr_day` | 直接读 `.curr_day` / `.yester_day` 属性 |
| `text.extract_content_from_text(text=t, extract_way="custom", regular_pattern=p, just_get_first=True)` | `zbot.text.extract_content(t, p, first=True)` | **无匹配返回 `''`（非 `None`）**；若正则含多行锚点 `^...$` 也可用 `m = re.search(p, t, re.S)` |
| `text.replace_content_from_text(text=t, replace_way="content", replace_text=old, dest_text=new)` | `zbot.text.replace_content(t, old, new)` 或 `t.replace(old, new)` | 若 `replace_way="regular"` 则用 `re.sub(pattern, new, t)` |
| `json.to_json(text=s)` / `json.to_text(json=obj)` | `json.loads(s)` / `json.dumps(obj, ensure_ascii=False)` | 亦可用 `zbot.text.convert_json_object` / `convert_str_object` |
| `dictionary.get_value(dict=d, key=k, key_not_exist_process_way=..., default_value=v)` | `d[k]`（`raise_error`）或 `d.get(k, v)` | — |
| `workflow.list_iterator(list=lst, loop_start_index="0", loop_end_index="-1")` | `for item in lst:` | 若 `output_with_index=True` 则 `for idx, item in enumerate(lst):` |
| `programing.sleep(random_number=False, seconds="5")` | `time.sleep(5)` | `random_number=True` 时用 `time.sleep(random.randint(int(start), int(stop)))` |
| `programing.log(type="info"\|"warning"\|"error", text=msg)` | `zbot.log.info(msg)` / `zbot.log.warning(msg)` / `zbot.log.error(msg)` | 统一 `import zbot.log` |

### 2.4 `selectorsV2.xml` 元素库 → `PathType.XPATH` / `PathType.ZPATH`

影刀代码通过 `package.selector("元素名称")` 引用 `selectorsV2.xml` 中的 `<selector name="元素名称">` 节点（每个层级为 `<web x:name="标签名" 生效属性="值"><optional 未勾选候选属性="..."/></web>`）：

1. **常规单层/同文档元素 → 优先提炼为简洁 `PathType.XPATH`**：
   - 提取目标节点（及最近稳定祖先）上的唯一语义属性（如 `id`、`name`、`placeholder`、稳定的业务 `class` 或按钮文本），改写为标准 XPath（如 `'//button[.//span[text()="导出"]]'`）。避免照搬脆弱的绝对层级 `index` 与动态哈希属性（如 `data-spm-anchor-id`）。
2. **跨 `iframe` 或无法简化为单条 XPath 的层级选择器 → 映射为 `PathType.ZPATH`**：
   - 将 `<selector>` 下各层 `<web>` 节点按序转换为 Python `list[dict]`：
     - `x:name` → `"name"`；
     - `<web>` 标签上直接声明的生效属性名列表 → `"selectd"`（**注意拼写无第二个 `e`**），对应键值放入 `"attr"`；`<optional>` 子节点中的未勾选属性忽略不选（`"selectd": []`）；
     - 遇到 `<web x:name="iframe">` 层级时，添加 `"zd-iframe-idx": 0`（对应 `optional` 中的 `index-of-type`，0 基整数），调用 `page.get_element(path=zpath_list, type=PathType.ZPATH)` 即可一步穿透定位。

---

## 3. `xbot_extensions` 扩展指令映射字典与内联规约

### 3.1 `activity_7d3d5b02`（纵道基础流程指令集）↔ `a8509353705923231744`

| 影刀扩展调用 (`activity_7d3d5b02.*`) | 中文指令名 | 信鸽 `a8509353705923231744` 精确映射 | **参数与行为差异警示** |
| :--- | :--- | :--- | :--- |
| `process1` | `01参数初始化` | `param_module.paramItal(glv=GLV_Z, param=data)` | 仅在 `main.py` 调用 |
| `process2` | `02判断执行消息` | `message_module.deter_exe_msg(glv=GLV_Z, sign=..., uni_ident=..., sub_flow_jg=...)` | **`True` = 已执行过（跳过）** |
| `process24` | `02判断子流程执行` | `res = message_module.dete_exec_msg_sub(app_process=..., shop_sign=..., curr_process=..., glvc=GLV_Z, j_status=...)` | 影刀返回 `(zd_opt_result, zd_opt_key)` 二元组；**信鸽返回 `dict`**，且 `res['zd_opt_result'] == False` 为需执行（仅 `start_execute.py` 使用） |
| `process6` | `02保存执行消息` | `message_module.save_msg(glv=GLV_Z, content=..., send=..., store=..., state=..., sign=..., data_cnt=..., data_tms=...)` | 子流程落库传 `send='否', store='是', sign=execute_tag` |
| `process8` | `03创建文件夹` | `create_folder.folder_create(directory=..., date=..., data_platform=..., data_module=..., shop_sign=...)` | 影刀输入键 `文件目录/业务日期/数据平台/数据模块/店铺标记`（为空时传 `shop_sign=None`） |
| `process9` | `03获取文件名称` | `tool.Tools.get_file_name(start_date=..., end_date=..., file_name=...)` | 注意核对 `file_name` 是否需带平台前缀（如 `f'聚水潭-{flow_name}-{shop_name}.xlsx'`） |
| `process10` | `05表格新增列` | `excel_module.add_excel_col(file_path=..., add_col=..., glv=GLV_Z, flow_key=..., str_col=..., sheet_name=..., excel_head_row=1, del_excel_before=0, del_excel_after=0, is_timestamp='否', time_year_no=4, open_pwd='', end_excel=False)` | 1. 信鸽**无** `判断A1列` 参数（内部恒校验 A1）；<br/>2. 影刀常直接传 `'RPA日期': 结束日期`，**信鸽必须改为 `'RPA日期': "'" + target_date`**；<br/>3. 统一对齐目标工程列名（如 `'店铺名'`、`'RPA账号'`） |
| `process23` / `process120` | `05表格另存为` / `20csv、xls转xlsx` | `excel_module.excel_save(s_file_path=..., suffix='xlsx', text=[])` | 返回 `(zd_folder_name, zd_file_name)` |
| `process22` / `process31` / `process43` | `10切分Excel表格` / `05表格重复列` / `88结束Excel表格进程` | `excel_module.cut_excel` / `excel_repeat_col` / `end_excel` | — |
| `process14` / `process95` | `08数据存储` / `08数据存储（高效）` | `data_module.data_storage(glv=GLV_Z, ep_token='', file_path=..., file_ident=f'{flow_name}_unique', field_ver='跳过', split_table=..., replace_char=..., table_row_sum=..., table_head_data=..., plat_name=..., shop_name=...)` | 信鸽**无** `扩展存储`、`全量清空`、`驱动类型`、`结束Excel进程` 参数（丢弃即可）；`授权Token` 无需维护包变量 `gvar_授权Token`，传默认 `ep_token=''` 即可；`field_ver` 固定传 `'跳过'` |
| `process11` / `process15` / `process19` | `06判断数据范围` / `06判断筛选KEY` / `06LIST转数组` | `data_module.judge_data_range` / `judge_key` / `LIST_dic_list` | — |
| `process21` | `09获取邮箱验证码` | `tools_module.get_email_verify_code(type=..., email=..., auth=..., title=..., num=5, tsd=600, front_str=..., after_str=...)` | 返回 `list[str]` |
| `process79` / `process93` | `15判断昨日数据更新` / `15判断当前是否补数` | `tools_module.judg_yesterday_data_update` / `judg_data_is_back` | — |
| `process89` | `16获取日周月日期` | `tools_module.generate_date_data_dwm(day_type=..., stat_date=...)` | 影刀额外支持 `day_type='scope'`（直接取入参起止日期），**信鸽未实现 `'scope'`**，遇 `'scope'` 分支直接用 `(start_date, end_date)` |
| `process107` | `18获取账号流程配置` | `param_module.get_flow_cfg(glvc=GLV_Z, account=account, flow_key=flow_name, default={})` | 信鸽在缺省场景下可能返回 `None`，调用后务必加 `cfg = cfg or {}` |
| `process58~61/64` | `60MySQL-*` 系列 | `mysql_module.mysql_init` / `mysql_init_glv` / `mysql_query` / `mysql_execute` / `mysql_close` | — |
| `process90~92/102/103` | `70PostgreSQL-*` 系列 | `pgsql_module.init` / `init_glv` / `query` / `execute` / `close` | `init_glv` 返回 `None` 时需显式抛异常 |

### 3.2 `activity_62d305bf` / `activity_4911ed60`（纵道工具指令集）↔ `a8499646584401379328` / `zbot`

| 影刀扩展调用 (`activity_62d305bf.*`) | 中文指令名 | 信鸽等价转换写法 |
| :--- | :--- | :--- |
| `process1` | `读取Excel文件` | `a8499646584401379328.excel.read_excel(path, type=..., sheet=..., columnIndex=..., mustKey=...)` |
| `process2` | `读取CSV文件` | Python 标准库 `csv.DictReader`（注意 `utf-8-sig` / `gb18030` 编码兼容） |
| `process3` | `3.组装SQL` | `a8499646584401379328.sql.package_by_dictList(...)` |
| `process4` | `11.获取网页cookie` | `ck = page.get_cookies()` → 出参 `zd_cookies` / `zd_cookies_v2` 对应 **`ck.str`**；出参 `zd_cookie_data` 对应 **`ck.dic`** |
| `process5` / `process6` | `获取日期对象` / `获得日期增减` | `zbot.date.get_current_datetime()` / `zbot.date.opt_increment_datetime(...)` |
| `process10` | `2.解压文件` | `zbot.file.unzip(zip_path, dst_dir)` 或标准库 `zipfile.ZipFile` |
| `process11` | `6.参数URL转码` | `urllib.parse.quote(str(val), safe='')`（或兼容旧写法 `a8499646584401379328.tools.Tool.get_url_en_code`） |
| `process12` | `7.识别图片验证码` | `zbot.verification.getImageCode` / `get_captcha_code` |
| `process13` / `process14` | `8.拼接List字符` / `9.获得Response头` | `a8499646584401379328.tools.Tool.sp_list_dics` / `requests.get(url, timeout=30).headers` |
| `process19` | `15.获取邮箱验证码` | `a8509353705923231744.tools_module.get_email_verify_code(...)` |
| `process24` / `process26` | `获取网页本地/会话空间内容` | `page.executescript("return window.localStorage.getItem('key');")` / `sessionStorage` |
| `process29` | `99谷歌浏览器切换用户` | `a8499646584401379328.change_chrome.Chrome(k_dir, k_name)` |
| `process34` | `99判断日期范围` | `a8499646584401379328.other.judge_date_range(type='day', sdate=..., days=3)` |
| `process35` | `21关闭浏览器另存为` | `a8499646584401379328.change_chrome.handle_download_box(s='cancel', timeout=3)` |
| `process37` | `99过滤表情符号` | `emoji.replace_emoji(text, replace='')` 或正则过滤非 BMP 四字节字符 |
| `process38` | `通用写入记录表` | `a8499646584401379328.other.universal_writing_table(...)` |
| `process39` / `process40` | `80发起浏览器请求（GET/POST）` | `a8509353705923231744.http_module.opt_send_get` / `opt_send_post` 或 `page.httpsend(...)` |

### 3.3 其他常见 `xbot_extensions` 扩展包对照表

| 影刀扩展包目录 | 扩展包名称 | 信鸽目标实现方式 |
| :--- | :--- | :--- |
| `activity_d38b4d9c` / `activity_228201ae` / `activity_7bca6d` / `activity_d46c23e1` | 纵道登录扩展指令集 / 旧版流程登录 / 登录扩展操作 / 唯品会扩展 | 映射至 `a8509782927837839360` 对应平台登录函数（如 `process76` 聚水潭登录 → `jst_service_login`；注意核对 `zbot-and-packs-api.md` §2.3 中的 `tuple` 与 `dict` 返回形态，登录通常在 `main.py` 完成） |
| `activity_531848f2` | 纵道云雀ERP指令集（`process59~61`） | 云雀网页登录用 `a8509782927837839360.lark_erp_login.lark_login`；平台账单入库直接由 `data_storage`（`type='云雀ERP（平台账单）'`）或 `a8509353705923231744.larkerp_module` 处理 |
| `activity_9b69dc` | 链接编码和解码（`process1` 解码 / `process2` 编码） | 直接使用 Python 标准库：<br/>• 解码：UTF-8 用 `urllib.parse.unquote(url)`，GBK 用 `urllib.parse.unquote_to_bytes(url).decode('gbk')`<br/>• 编码：`urllib.parse.quote(url, safe=safe_chars)`（原扩展默认 `safe='/?:=!*();&,#[]+@&'`） |
| `activity_f026eecc` | Json 数据提取（递归解析字符串提取指定键） | 若接口结构明确（如 `0\|{"ReturnValue": "..."}`），直接用两步 `json.loads` 提取；若层级不固定，将扩展内 `recursion` 逻辑内联为当前 `.py` 的 `_extract_json_values(data, key) -> list` 私有函数 |
| `activity_4db973e3` / `activity_4f0f15d7` / `activity_jfbym` / `activity_bintuo` | 各类 Web 滑块、点选、旋转验证码识别扩展 | 切换为信鸽标准验证码方案：`ele.screenshot(img_path)` + `zbot.verification.getImageCode` / `get_captcha_code`（图鉴识别） + `ele.hover()` + `zbot.win.zwin().mouseDown() / moveRandomTo(distance) / mouseUp()` |
| `web_action` / `activity_fe2a1069` / `cookie_login` / `activity_47680f64` | 网页扩展操作 / Chrome 指令集 / Cookie 操作 / 小工具指令集 | 优先映射 `zbot.zweb`（`page.executescript(...)` 实现滚动/隐藏元素/读 Storage、`page.get_cookies()`、`page.remove_cookies()`）及 `zbot.file` / Python `os`、`shutil`、`zipfile` |

### 3.4 无对应公共指令集时的标准内联规约

当源流程调用了信鸽三大 `a*` 指令集未覆盖的特殊扩展（例如 `activity_ee6183d4` 小红书 `X-s` 签名、`activity_ae2d5c92` 快手 `NS_sig3`、`activity_62d305bf.process15` 淘系接口加签或自定义加密模块）时，严格按以下三步处理：

1. **严禁污染 `a*` 公共包**：绝不修改任何 `a<19位数字>` 目录，也不创建新的外部辅助模块文件。
2. **读取扩展源码并脱壳内联**：定点读取影刀工程 `xbot_extensions/<activity_id>/` 下被调的 `.py` 源码，剥离 `import xbot` / `xbot_visual` 包装，将其核心算法或请求逻辑提炼为当前业务子流程 `.py` 内的 **`_私有辅助函数`**（若算法实际依赖在页面上下文执行 JS 取签名，优先改为 `page.executescript(...)` 或 `http_module.opt_send_get/post`）。
3. **显式申报额外 `pip` 依赖**：对照三大指令集默认已装依赖（`requests`、`openpyxl`、`xlrd`、`emoji`、`pillow`、`pywinauto`、`pywin32`、`mysql-connector-python`、`psycopg2`），若内联代码引入了额外第三方库（如 `pyexecjs`、`pycryptodome`、`cryptography`、`lxml` 等），必须在**交付卡片第三段（信鸽后台与环境核对）**明确提示开发者在运行环境中安装对应 `pip` 包。
