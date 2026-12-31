# 影刀导出到信鸽的语义与指令映射

§1 先检查边界、条件和出参。§2 按 `xbot_visual` 指令查浏览器、下载、日期、文本、Excel 与选择器。§3 按 `activity_*` 或中文标题查企业扩展。迁移顺序和交付见 [迁移入口](../../xinge-migration/SKILL.md)，信鸽端的 [公共约定](xinge-conventions.md) 和 [API 签名](zbot-and-packs-api.md) 按需读取。

## 1. 影响结果的五个语义差异

### 1.1 闭区间与遍历顺序

`workflow.range_iterator(start, stop, step)` 包含终点。正步长 `range(int(start), int(stop) + 1, int(step))`，负步长终点减一，保留方向。`1..30` 对应 30 轮，`0..days` 对应 `days + 1` 次。跨天补数用实际入参、`opt_difference_date` 和 `opt_increment_datetime` 正序遍历，禁止照抄旧 `_glv_日期对象`。

### 1.2 包含关系与多条件

`workflow.test(operand1=resp_text, operator="in", operand2="成功")` 表示 `"成功" in resp_text`。原条件外带 `not` 时要再取反。数字字符串不能直接按字典序比较。多重条件保留括号和短路求值。

| 影刀 `operator` | 信鸽原生 Python 写法 |
| :--- | :--- |
| `"=="` / `"!="` / `">"` / `">="` / `"<"` / `"<="` | 直接对应比较运算符（注意影刀常把数字存为字符串，比较数值时显式 `int(...)` / `float(...)`） |
| `"in"` / `"not in"` | `operand2 in operand1` / `operand2 not in operand1`（若 `ignoreCase` 为 `"True"` 则两侧 `.lower()`） |
| `"starts with"` / `"ends with"` | `str(operand1).startswith(operand2)` / `str(operand1).endswith(operand2)` |
| `"empty value"` | `operand1 is None or str(operand1).strip() == ""` |
| `"not empty value"` | `operand1 is not None and str(operand1).strip() != ""` |
| `"is true"` / `"is false"` | 先核对源值是布尔还是文本。字符串 `"False"` 不能直接用 `bool(...)`。 |
| `multiconditional_judgment(relation="and"\|"or", conditionals=[...])` | 按 `and` / `or` 展开为标准布尔表达式 |

### 1.3 惰性值、转换和无效赋值

`xbot_visual.programing.variable(value=lambda: expr)` 在原步骤还原为 `expr`。循环中每次重新计算的值不能提到循环前。`sh_str` 拼接可转 f-string，先核对空值、数值、引号和编码。只去掉无副作用、后续未读取的死变量。

### 1.4 同应用流程

认准 `process.run(process="processM", package=__name__, inputs=..., outputs=...)`。对照提取器中的 `subflow_calls`、实际调用次数、源文件和 `finally: args["out"] = ...`。内联时为同名变量划清作用域，保留异常路径上的出参写回、跳过和重试，不让子流程的 `return` 提前结束主流程。总调用次数为 1 时按步骤拍平，不额外导出孤立的 `processM.py`。

`upstream_flow_keys` 是上层实际传值，优先于带修饰后缀的流程标题。按 `main.py` 与 `process*.py` 调用点交叉核对，透传到 `curr_process`、文件名、存储标识和日志。确认循环引用、同名文件、扩展和不同分组，不能以相同的 `processN` 判断为同一流程。

### 1.5 自定义模块与魔法指令

`process.invoke_module` 可指向 `xbot_robot/moduleN.py`、扩展内包装或 `magic_activities/m_*.py`。先核对 `module`、`function`、`params`、返回顺序和内部依赖，按调用顺序移除 `xbot`、`xbot_visual` 胶水。单次简单转换用标准库内联，不为日期转换强加 pandas。多处复用优先已有工具，必要的第三方依赖明确列出。独立签名资产按 §3.5。

## 2. 标准指令

### 2.1 浏览器与网页操作

| 影刀 `xbot_visual` 调用 | 信鸽 `zbot` 标准转换写法 | 关键工程要求 |
| :--- | :--- | :--- |
| `web.get(web_type="chrome", mode="activated", ...)`（常伴随 `while _xbot_retry_time <= 3` 机械模板） | 模块顶层：`web = zweb()`<br/>`start()` 内：`page = web.get_current_page()` | 剥离冗余的 `_xbot_retry_time` 循环，复用的主登录页签禁止在子流程内关闭 |
| `web.create(web_type="chrome", value=url, ...)` | `temp_page = web.open(url)` | 若只是同域跳转报表页（如切入生意参谋/罗盘某菜单），优先用 `page.goto(url)`，若确需新开临时页签，必须包裹 `try...finally: temp_page.close()` |
| `web.browser.navigate(browser, mode="url", url=u)` | `page.goto(u)` | 页内导航后可配合 `time.sleep(...)` 或 `page.wait_element(...)` |
| `web.browser.reload(browser=...)` | `page.reload()` | — |
| `web.browser.close(operation="close_specified", browser=b)` | `temp_page.close()` | 移入 `finally:` 块确保异常时必释放临时页签 |
| `web.browser.execute_javascript` | 取返回值用 `page.executescriptV3("(() => { return document.title; })()")` | 去掉影刀函数壳。简单无返回动作可用 `page.executescript`。 |
| `web.browser.get_details` 的 html、text、url | `page.get_html()` / `page.get_text()` / `str(page.executescriptV3("(() => location.href)()") or "")` | URL 先排除登录重定向。 |
| `web.browser.element_display` / `contains_element_or_text` | `page.exist_element(path, type=...)` / `keyword in page.get_text()` | 高频元素可见性与页面文本判定 |
| `web.browser.start_monitor_network` / `stop_monitor_network` / `get_responses` | `page.start_listen_request(url=..., type='Fetch')` / `page.stop_listen_request()`（抖店/抖音亦可复用 `a8728973842398773248.opt_douyin_details.listen_request`） | 迁移时优先直调对应接口，仅强绑定前端动态态才保留监听 |
| `web.get_cookies(...)` / `web.get_cookies_v2(...)` | `ck = page.get_cookies()` | `ck.str` 为请求头字符串，`ck.dic` 为键值字典 |
| `web.element.click(browser, element=package.selector("..."), simulate=...)` | `page.get_element(path, type=...).click(type=ClickType.Interface\|Manual)` | `simulate=False`（真实鼠标）对应 `ClickType.Manual` |
| `web.element.input(browser, element=..., text=val, ...)` | `page.get_element(path, type=...).input(val, mode=InputMode.Default\|Manual)` | 密码框或受风控输入框建议 `InputMode.Manual` |
| `web.element.hover(browser, element=...)` | `page.get_element(path, type=...).hover()` | — |
| `web.element.get_details(browser, element=..., operation="text"\|"attribute", attribute_name=...)` | `ele.value()` 或 `ele.attribute(name)` | — |
| `web.element.wait` | `page.wait_element(path, type=..., waitType=1, duration=int(timeout))` | 消失用 `waitType=1`，出现用 `0`，单传 `wait=1` 无效。 |

### 2.2 HTTP、异步任务与文件

`web_service.rest_request` 先核对 `send_by_web`、`save_to_file`、页面来源和响应用途。选择一个通道，保持方法、请求头语义、Content-Type、编码层数以及必要的请求顺序。

| 源指令和证据 | 对应写法 | 验证 |
| --- | --- | --- |
| 浏览器直接下载已授权的 GET 链接 | `dl_res = page.downlaod(url=download_url, path=zd_directory, file_name=zd_file_name)` | `path` 是目录。按下方统一收尾。 |
| `send_by_web=True`，取文本 | `raw_resp = page.httpsend(method='POST', func='httpthissend', url=api_url, header=headers, body=body_str, timeout=30)` | `header` 单数，`body` 须传序列化字符串（传 `dict` 会被扩展丢弃），MIME 参数用分号 `;charset=`。 |
| `send_by_web=True, save_to_file=True` | `dl_res = page.httpsend(method=method, func='httpthissend', url=download_url, header=headers, body=body_str, filename=file_path, timeout=60)` | `filename` 是完整文件路径。按下方统一收尾。 |
| `send_by_web=False` | `resp = requests.request(method, url, headers=headers, data=payload, timeout=30)`，再 `resp.raise_for_status()` | 多行请求头按每行首个冒号拆分。表单、JSON 和原始字节按实际协议传入。大文件超时可用 120 秒。 |
| 源流程调用页面内接口 | 已装 `http_module.opt_send_get/opt_send_post` 或 `page.executescriptV3` | 需要页面自身行为时，扩展隔离域代发不能视为等价。 |

- **统一收尾** 浏览器 `httpsend` 和 `downlaod` 各次都配 `finally: page.web_data.pop('data', None)`。文件下载前只清理本次可替换的同名旧下载。返回后打印脱敏的 `str(dl_res)[:300]`，按 [HTTP 模板](../templates/flow_http_export.py.tpl) 有界轮询到存在、非空、写入完成，检查前 300 字节不是错误 JSON 或 HTML。仅等待文件出现不够。
- **文本与字节** 影刀文本接口的 `http_response.content` 通常是解码后的字符串。原来 `content[2:]` 去回调前缀，在 requests 中写 `resp.text[2:]`，不能直接在字节上套文本处理。二进制才用 `resp.content` 或流式保存。
- **异步归属** 创建任务后保存返回 ID。导出列表先匹配 `download_id` 或实际任务标识，再判状态。他人进行中的记录用 `continue`，不能提前 `break`。本任务失败明确报错，成功拿下载地址后退出，有界超时交外层重试。已有等价封装先复用。
- **跨域** OSS/CDN 临时直链优先通过浏览器按域处理。独立请求不能把平台主域 Cookie 或 Authorization 给第三方。下载后按真实格式处理 CSV 或 XLSX。

#### 长表单、嵌套 JSON 与完整导出列

用 `locate_and_extract_yingdao.py` 的目标参数配合 `--dump-payloads "<本次临时目录>"`。对照 `req_*.json` 与 `cols_*.json` 中的原始模板、展开结构、索引列、数据列和总列数。`search`、`__CALLBACKPARAM`、`rpt_config` 等均以原始报文为准。保留空字段、同名参数、数组和顺序，不要将字典再错误地套成字符串。

保持用户给定的列定义、排序、条件组合和请求编码层数。按需要用 `json.dumps(..., ensure_ascii=False, separators=(',', ':'))` 和 `urllib.parse.quote(val, safe='')`，不能对已经转义的整包再编码。日期、时间戳和商户参数就近动态填入。逐列核对输出数量、名称、顺序和多级转义，交付时不贴含凭据的原报文。

### 2.3 日期、文本、正则、JSON 与日志 (`datetime` / `text` / `json` / `programing`)

| 影刀 `xbot_visual` 调用 | 信鸽 `zbot` / Python 标准库写法 | 注意事项 |
| :--- | :--- | :--- |
| `datetime.difference(begin_datetime=s, end_datetime=e, unit="day")` | `zbot.date.opt_difference_date(s, e)` | 返回 `int`（`e - s` 天数，按日闭区间遍历需 `range(diff + 1)`） |
| `_, d2 = datetime.add(datetime=d1, timeway="increase"\|"decrease", duration=n, unit="day", output_text=True)` | `d2 = zbot.date.opt_increment_datetime(date_str=d1, duration=int(n), type=DateOptType.ADD\|MINUS, mode=DateOptMode.DAY)` | 影刀返回 `(datetime_obj, str)` 二元组，信鸽直接返回格式化 `str` |
| `datetime.to_timestamp(datetime=d, timestamp_level=...)` | `int(time.time())` 或 `int(time.time() * 1000)`，指定日期用 `zbot.date.convert_timestamp(f'{d} 00:00:00', type=0)` | 秒用 0，毫秒用 1。区间按实际时区和边界，闭区间日末 `23:59:59`。 |
| `datetime.to_string(datetime=None, format="%Y-%m-%d")` | `zbot.date.get_current_datetime().curr_day` | 直接读 `.curr_day` / `.yester_day` 属性 |
| `text.extract_content_from_text(text=t, extract_way="custom", regular_pattern=p, just_get_first=True)` | `zbot.text.extract_content(t, p, first=True)` | 无匹配返回 `''`（非 `None`），多行匹配可用 `re.search(p, t, re.S)` |
| `text.replace_content_from_text` | `t = t.replace(old, new)`，正则用 `t = re.sub(pattern, new, t)` | 必须接收返回值。 |
| `json.to_json(text=s)` / `json.to_text(json=obj)` | `json.loads(s)` / `json.dumps(obj, ensure_ascii=False)` | — |
| `dictionary.get_value(dict=d, key=k, ...)` | `d[k]` 或 `d.get(k, v)` | — |
| `workflow.list_iterator(list=lst, ...)` | `for item in lst:`（带下标用 `enumerate(lst)`） | — |
| `programing.sleep(random_number=False, seconds="5")` | `time.sleep(5)`（随机用 `time.sleep(random.randint(a, b))`） | — |
| `programing.log(type="info"\|"warning"\|"error", text=msg)` | 跟随目标工程兄弟流程：`GLV_LOG.p().info(msg)` / `.warn(msg)` / `.error(msg)` 或 `zbot.log.info(msg)` / `.warning(msg)` / `.error(msg)` | 同应用内保持日志风格统一 |
| `xbot_visual.decrypt(...)` | 从 `GLV_Z` / 上游账号入参读取（禁止还原硬编码明文密码或密钥） | 影刀加密字面量包装 |

### 2.3b Excel、文件与全局变量

| 影刀 `xbot_visual` / `glv` 写法 | 信鸽标准迁移写法 | 说明与避坑 |
| :--- | :--- | :--- |
| `excel.launch` / `excel.write_data_to_workbook` / `excel.close` | 新建表用 `LIST_dic_list(..., def_str='否')` 和 `openpyxl.Workbook()`，按 [JSON 模板](../templates/flow_json_to_excel.py.tpl) 还原展示文本。 | 旧 `.xls` 或需公式引擎时用 `zbot.excel.excel(drive=ExcelDrive.WPS)`，确保释放 `book` 与 `app`。 |
| `excel.read_data_from_workbook` / `get_sheet_name` / `get_row_count` / `get_first_free_row` / `remove_row` / `set_format` | `openpyxl.load_workbook(...)`（`wb.sheetnames`、`ws.max_row`、`ws.delete_rows(...)`、`cell.number_format = '@'`）或 `a8499646584401379328.excel.read_excel(...)` | 只读工作表的维度元数据异常时核实 `ws.reset_dimensions()` |
| `file.remove` / `file.if_exist` / `file.rename` / `file.move` / `file.copy` / `file.get_file_parts` | `os.remove` / `os.path.exists` / `os.rename` / `shutil.move` / `shutil.copy2` / `os.path.splitext`（或 `zbot.file.*`） | 路径拼接一律 `os.path.join`（`MT001`） |
| `glv['gvar_授权Token']` | `data_storage(glv=GLV_Z, ep_token='', ...)` | 确认信鸽包内部来源，不照抄影刀键。 |
| `glv['glv_店铺ID']` / `glv['gvar_shopId']` / `glv['gvar_account_id']` | 优先接收 `start_execute.py` 透传参数（`shop_id`/`shop_num`/`cfg_data`），次选接口动态获取 | — |
| `glv['_glv_userAgent']` | 直接用 `page.get_user_agent()` | 禁止写死 `Chrome/1xx`（`SC002`） |

### 2.4 `selectorsV2.xml` 元素库 → `PathType.XPATH` / `PathType.ZPATH`

1. 常规同文档元素 → 优先提炼为简洁 `PathType.XPATH`：提取目标节点唯一语义属性（如 `id`、`name`、`placeholder`、业务 `class` 或按钮文本），改写为标准 XPath（如 `'//button[.//span[text()="导出"]]'`），剔除脆弱绝对下标与动态哈希属性。
2. 跨 `iframe` 层级选择器 → 映射为 `PathType.ZPATH`：按序转换为 `list[dict]`（`x:name` → `"name"`，生效属性列表 → `"selectd"` 无第二个 `e`，键值 → `"attr"`，`<web x:name="iframe">` 节点加 `"zd-iframe-idx": 0`），用 `page.get_element(path=zpath_list, type=PathType.ZPATH)` 一步穿透。

---

## 3. `xbot_extensions` 全平台扩展指令映射字典

### 3.1 `activity_7d3d5b02`（纵道基础流程指令集）↔ `a8509353705923231744`

| 影刀扩展 (`activity_7d3d5b02.*`) | 中文指令名 | 信鸽 `a8509353705923231744` 精确映射 | 参数与行为差异警示 |
| :--- | :--- | :--- | :--- |
| `process1` | `01参数初始化` | `param_module.paramItal(GLV_Z, data)` | 仅在 `main.py` 调用 |
| `process2` | `02判断执行消息` | `message_module.deter_exe_msg(glv=GLV_Z, sign=..., uni_ident=..., sub_flow_jg=...)` | `True` = 已执行过（跳过） |
| `process24` | `02判断子流程执行` | `res = message_module.dete_exec_msg_sub(app_process=..., shop_sign=..., curr_process=..., glvc=GLV_Z, j_status=...)` | 影刀返回二元组，信鸽返回 `dict`，`res['zd_opt_result'] == False` 为需执行（`start_execute.py` 用） |
| `process6` | `02保存执行消息` | `message_module.save_msg(glv=GLV_Z, content=..., send='否', store='是', state='成功', sign=..., data_cnt=..., data_tms=...)` | 与 `deter_exe_msg` 的 `sign` 严格成对匹配 |
| `process8` | `03创建文件夹` | `create_folder.folder_create(directory=..., date=..., data_platform=..., data_module=..., shop_sign=...)` | `date` 在第 2 位，无子店层级时 `shop_sign=None` |
| `process9` | `03获取文件名称` | `tool.Tools.get_file_name(start_date=..., end_date=..., file_name=...)` | 核对兄弟流程 `file_name` 命名惯例 |
| `process10` | 05表格新增列 | `zd_row_count, zd_gauge_data = excel_module.add_excel_col(file_path=..., add_col=..., glv=GLV_Z, sheet_name=..., excel_head_row=1, del_excel_before=0, del_excel_after=0, is_timestamp='否', time_year_no=4, open_pwd='')` | 禁止非空 `str_col`、无守卫的 `flow_key`、`end_excel=True`。日期前导单引号、首 Sheet 和双返回透传见约定 §4。 |
| `process19` | `06LIST转数组` | `data_module.LIST_dic_list(lst=..., dic_arr=..., col_arr=..., defed='', append={}, def_str='否')` | `openpyxl` 写盘时 `def_str='否'` 并设 `cell.number_format = '@'`，WPS 写盘可用 `def_str='是'`，禁止调有源码 Bug 的 `excel_module.ass_excel_data` |
| `process11` / `process15` | `06判断数据范围` / `06判断筛选KEY` | `data_module.judge_data_range(data_range, data_value)` / `data_module.judge_key(glv=GLV_Z, file_path=..., flow_key=...)` | — |
| `process20` | 07获取网页内容 | `page.goto(url)`、`page.get_text()`，JSONP 按实际前后缀剥壳 | 页面验证按现有授权流程处理。 |
| `process23` / `process120` | 05表格另存为 / 20csv、xls转xlsx | `excel_module.excel_save(s_file_path=..., suffix='xlsx', text=[])` 返回 `(zd_folder_name, zd_file_name)` | CSV 含长编号时先按文本读取再写 XLSX，禁止直接交 WPS。 |
| `process22` / `process31` / `process43` | `10切分Excel表格` / `05表格重复列` / `88结束Excel表格进程` | `excel_module.cut_excel` / `excel_repeat_col` / `end_excel` | — |
| `process36` / `process49` / `process47` | `05表格列拆分` / `05百分比转为小数` / `07复制excel列` | 使用原生 Python / `openpyxl` 按顺序内联实现 | 禁止调用 `excel_module.split_excel_col`（源码漏 `enumerate` 且写死第 2 行必崩）与 `data_module.tran_dict`（源码把 `=` 错写为 `==` 静默失效） |
| `process14` / `process95` | 08数据存储 / 高效存储 | `data_module.data_storage(glv=GLV_Z, file_path=..., file_ident=f'{flow_name}_unique', field_ver='跳过', table_row_sum=zd_row_count, table_head_data=zd_gauge_data)` | 不直搬影刀专属参数。把拆表、清空与驱动选择还原到真实后端配置，确认写入语义。 |
| `process21` / `process78` / `process123` | `09获取邮箱验证码` / `14当前小时判定` / `82获取UserAgent值` | `tools_module.get_email_verify_code(...)` / `datetime.datetime.now().hour` / `page.get_user_agent()` | — |
| `process112` | `19文件弹框下载` | 优先改用 `page.downlaod` / `page.httpsend(..., filename=file_path)`，仅纯 UI 另存为时调 `a8499646584401379328.change_chrome.handle_download_box` | — |
| `process79` / `process93` | `15判断昨日数据更新` / `15判断当前是否补数` | `tools_module.judg_yesterday_data_update` / `judg_data_is_back` | — |
| `process89` | `16获取日周月日期` | `tools_module.generate_date_data_dwm(day_type=..., stat_date=...)` | 信鸽不支持 `'scope'`，遇 `'scope'` 直接取 `(start_date, end_date)` |
| `process107` | `18获取账号流程配置` | `param_module.get_flow_cfg(glvc=GLV_Z, account=account, flow_key=flow_name, default={}) or {}` | 务必加 `or {}` 防止 `None` |
| `process58~64` / `process90~103` | `60MySQL-*` / `70PostgreSQL-*` | `mysql_module.*` / `pgsql_module.*` | `pgsql_module.init_glv` 失败返回 `None` 需判空 |

### 3.2 `activity_62d305bf` / `activity_4911ed60` / `activity_efba473f` / `activity_212eef6d`（基础工具与浏览器请求）

| 影刀扩展调用 | 中文指令名 | 信鸽等价转换写法 |
| :--- | :--- | :--- |
| `activity_62d305bf.process1` / `process2` | `读取Excel文件` / `读取CSV文件` | `a8499646584401379328.excel.read_excel(...)` / 标准库 `csv.DictReader` |
| `activity_62d305bf.process3` | `3.组装SQL` | `a8499646584401379328.sql.package_by_dictList(...)` |
| `activity_62d305bf.process4` | `11.获取网页cookie` | `ck = page.get_cookies()` → 字符串用 `ck.str`，字典用 `ck.dic` |
| `activity_62d305bf.process5` / `process6` | `获取日期对象` / `获得日期增减` | `zbot.date.get_current_datetime()` / `zbot.date.opt_increment_datetime(...)` |
| `activity_62d305bf.process10` | `2.解压文件` | `zbot.file.unzip(zip_path, dst_dir)` 或标准库 `zipfile.ZipFile` |
| `activity_62d305bf.process11` | `6.参数URL转码` | `urllib.parse.quote(str(val), safe='')` |
| `activity_62d305bf.process24` / `process26` | 获取网页本地/会话空间内容 | `page.executescriptV3` 按业务语义读取授权的页面状态，不输出敏感内容。 |
| `activity_62d305bf.process29` / `process35` | `99谷歌浏览器切换用户` / `21关闭浏览器另存为` | `a8499646584401379328.change_chrome.Chrome` / `handle_download_box` |
| `activity_62d305bf.process34` / `activity_efba473f.process1` | `99判断日期范围` / `判断日期范围` | `a8499646584401379328.other.judge_date_range(type='day', sdate=..., days=...)`（或直接用 `zbot.date.opt_difference_date` 内联判断） |
| `activity_efba473f.process3` | `操作日期拆分` | `a8499646584401379328.other.split_date_range(start_date, end_date, split_threshold)` |
| `activity_62d305bf.process38` | `通用写入记录表` | `a8499646584401379328.other.universal_writing_table(...)` |
| `activity_62d305bf.process39/40` / `activity_212eef6d.process5` | `80发起浏览器请求（GET/POST）` / `操作-发起GET请求` | `a8509353705923231744.http_module.opt_send_get` / `opt_send_post` 或 `page.httpsend(..., func='httpthissend')` |

### 3.3 `activity_4d679685`（抖音抖店 / 电商罗盘扩展指令集）↔ `a8728973842398773248` / 本地工具 / 会话直取

| 影刀扩展 (`activity_4d679685.*`) | 中文指令名 | 信鸽标准迁移写法（按工程已装包与本地模块自适应） |
| :--- | :--- | :--- |
| `process6` | 01抖店-获取_lid | 已装包查 `a8728973842398773248.opt_by_auth.generate_auth_lid`，否则核对源端实现。 |
| `process7` | 01抖店-获取_token&ttwid | 对照已有 `douyin_utils.get_common_tokens(page)` 或源端调用，运行时取值，不记录原值。 |
| `process13` | 01抖店-获取x-secsdk-csrf-token | 对照 `douyin_utils.get_secsdk_csrf_token(...)` 的实际契约，无此模块核对源流程。 |
| `process28` | 01抖店-获取BY_MSToken | 沿用业务现有会话接口，不保留导出时的值。 |
| `process14` | `02获取罗盘店铺信息` | `from a8728973842398773248.opt_by_base import fxg_shop_info` → `_, shop_id, actual_shop_name = fxg_shop_info('电商罗盘')` |
| `process29` | `06罗盘-获取成交金额（30天）` | 在罗盘页面会话下用 `page.httpsend(method='GET', func='httpthissend', ...)` 请求罗盘核心指标接口并解析近 30 天成交额（若工程已有现成辅助函数则直接复用） |
| `process5` / `process12` | 01抖店-获取X-Bogus / 获取A-Bogus | 目标已有 `dy_sign.py` 先核实复用。否则核对扩展 `Tools.py` 与 `resources/new_AB_SIGN.js` 或 `xb_sign.js` 的实际依赖，处理见 §3.5。 |

### 3.4 其他企业扩展包速查

| 影刀扩展包 | 中文指令 / 功能（精确编号） | 信鸽标准迁移写法 |
| :--- | :--- | :--- |
| `activity_55c03fbd` / `activity_62d305bf.process15` | `process1/13` H5APISign、`process2/3` dynamicToken、`process7~9` 页面验证、`process11/12` 店铺信息 | 核对 `a8536964372896784384` 的 `get_tb_H5APISign(page, app_key, data_json)`、已有 `taobao_utils` 与 `resources/dynamicToken.js`。验证受阻停止。 |
| `activity_19db8723`（拼多多流程指令集） | `process1` `99获取ANTI`、`process2` `01获取店铺名称`、`process3`/`4` 字体解密、`process5`/`7`/`9` `ANTI V2/营销V3/V3` | 映射至 `a8744590730164502528`：`shop_info()`、`anti_info()`/`anti_info_v3()`/`anti_info_yx_v3()`、`obtain_font_object(font_path)` + `restore_font_data(font_map, text)`（`_lib.py` 依赖 `fonttools>=4.38.0`） |
| `activity_1fb702bb`（京东） | `process2` uuid、`process5` user_mnp、`process6` x_req_sign、`process4/7` H5ST、`process8` SHA256 | 核对 `a8787762173989027840` 的 `opt_mnp_sign.{get_uuid_sign, get_user_mnp_sign, get_x_req_sign}`、`opt_h5st_sign.get_h5st_sign(appid, code, body)`。原有标准摘要按已知协议调用。 |
| `activity_ae2d5c92`（快手） / `activity_b8662e7e`（小红书） / `activity_29a8b4df`（微店） | 快手 `process6` `NS_sig3` / 切店，小红书 `process3` `XS值` / `process5` GET，微店 `process1`/`2` `wx_v3` 加解密 | 优先复用目标工程既有 `ks_*` / `xhs_sign.py` / `a8509782927837839360.ks_login.ks_switch_shop`，缺失且源端应用或扩展自带 `resources/*.js`（`get_ks_NS_sig3.js`/`sign_xs.js`/`xs.js`/`wx_v3.js`）时直接原样拷贝迁出，GET 请求转 `page.httpsend(..., func='httpthissend')` |
| `activity_f2cebb1a` / `activity_212eef6d` / `activity_c426e288` / `activity_e3c10cf5` / `activity_17d70f33` | 店铺信息、切店、会话请求、签名 | 店铺优先调度透传。核对 `page.httpsend` 或 `a8509353705923231744.http_module.{opt_send_get, opt_send_post}` 与实际页面的执行域。签名见 §3.5。 |
| `activity_d38b4d9c` / `activity_228201ae` / `activity_784ea274` / `activity_7bca6d` / `activity_d46c23e1` | 纵道各平台登录扩展指令集 | 映射至 `a8509782927837839360`（通常在 `main.py` 执行，务必对照 `zbot-and-packs-api.md` §2.3 核实 `tuple` 与 `dict` 返回形态） |
| `activity_531848f2` | 纵道云雀 ERP 指令集 | 登录用 `a8509782927837839360.lark_erp_login.lark_login`，账单上传由 `data_storage` 或 `a8509353705923231744.larkerp_module` 处理 |
| `activity_9b69dc` / `shadowbot_datatime` / `shadowbot_list` / `web_action` / `activity_efba473f.process2` | `process2` URL 编码/ 常用日期/ 多维↔一维列表转换 / 日期选择器 / 放假判定 | 按原逻辑映射。节假日须沿用原日历，其他操作用 Python 标准库（`urllib.parse.quote(str(v), safe='')`、列表推导式、`datetime`）或 `zbot.date.get_current_datetime()` |
| `activity_f026eecc` | Json 数据递归提取 | 接口结构明确时直接 `json.loads` 按键路径读取，避免引入多余递归辅助函数 |
| `activity_4db973e3` / `activity_4f0f15d7` / `activity_jfbym` | 验证码或页面挑战 | 标出原流程所需人工验证和运行依赖。在线采集遇验证码应停止，不能当作已登录业务响应。 |

### 3.5 缺失扩展和共享资产
1. **判断扩展来源** 既有 `xbot_extensions.<包>.processN`，也有独立 `package` 参数，名称未必以 `activity_` 开头。若仅导出 `xbot_robot/`，用 `_block` 中文积木名、调用实参、接收变量、上下游行为和版本交叉定位。包名或编号相同不保证语义相同。
2. **可识别的普通指令** 以实际工程的顶层包签名为准。没有等价包时，简单转换直接在相应步骤内联，不能创建空包或伪造模块。若仅有 `.pyc`、`.pyd`，区分可验证行为和缺失细节，列出不能等价还原的部分。
3. **资产处理顺序** 先查目标已装包和同应用工具，再查源端实现。`extension_calls[].source_file`、`local_assets.invoked_modules`、`local_assets.resource_files`、`app_resource_files` 是候选，需核对真实引用。缺少目标等价实现时才首次迁出一份共享 Python 包装和关联 JS。保留调用输入、字节与相对路径，清理包装内的调试样例，检查 `PyExecJS`、Node 和 `_lib.py`。
4. **缺口说明** 源和目标都无可用实现时，仅在确切缺口处标待补参数与影响。已有可用实现不退回 `# TODO`。不改公共包，不重建单次工具文件，不擅自推测算法或替换成 UI 流程。

### 3.6 迁移后对账

| 比对对象 | 应能回答的问题 |
| --- | --- |
| 调用图 | 每个有效分支、嵌套调用、异常出口、返回写回在目标的哪一步？ |
| 业务范围 | 店铺、周期、首尾日、分页、过滤条件与源端一致吗？是否引入了额外的空表跳过？ |
| HTTP 与文件 | 编码层级、列数量、列顺序、表头和下载格式是否一致？任务匹配是否先查归属再判断状态？ |
| 挂载与入库 | 上游 KEY、三层成功记录、文件标识、审计列与目标后台映射是否一致？哪些项目仍需真实执行确认？ |
