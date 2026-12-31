# 信鸽工程约定

定位后按需阅读。§1 运行时与装配 · §2 入口与风格 · §3 日期与幂等 · §4 表格与入库 · §5 下载与日志 · §6 挂载 · §7 IDE 调试和交付。

**判断优先级** 先保留用户的业务目标、输入输出与明确边界。迁移时按源条件、口径和列序逐项对应。调用适配目标工程实际签名。模板只提供可靠的外层结构，内部请求以真实证据为准。未证实的签名、列映射、权限、部署状态不能补猜。

## 1. 运行时与装配

### 1.1 四层分工

| 位置 | 负责的行为 |
| --- | --- |
| `main.py` | 取启动参数，遍历账号和店铺，检查账号幂等，登录，调用调度，成功后写账号结果。登录失败应记录失败并跳过，退出时关所拥有的页面。 |
| `global_data.py` | `config(pm)` 调 `zbot.log.init_log(pm)`，初始化 `GLV_Z` 下载根、重试数等。 |
| `start_execute.py` | 根据账号配置分发流程，保留每个流程的 KEY、调用实参和幂等关系，集中处理异常重试。 |
| 业务模块 | 接收调度上下文，按数据口径下载或生成文件，补列、入库、记录成功，显式返回。 |

客户端以 `main.py` 为入口。`sys.argv[1]` 为后台参数体，常见结构为 `{"params":[{"value":"<参数体>"}]}`，由 `paramItal(glv=GLV_Z, param=data)` 解析并按需获取完整配置。`sys.argv[2]` 是执行实例 ID，供 `global_data.config(sys.argv)` 初始化 `logs/zd-{executeId}-info.log`。不要在终端模拟客户端启动。配置、日志与请求均可能含敏感数据。

应用根目录可直接导入同级业务模块，无需把新流程写进指令集清单。`zbot.zweb` 通过本机 Socket 与信鸽浏览器扩展通信，业务代码复用已登录页。开发时用 Chrome DevTools MCP 采集证据，交付脚本运行时使用信鸽 SDK。二者会话能力和执行上下文不同。

### 1.2 探测和写入边界

1. 用 `inspect_xinge_env.py --xinge` 读应用。`is_blank_new_app` 只表示未识别到业务流，不能证明目录为空。检查 `framework_files_present`、目标是否存在、已挂载 KEY、`missing_core_packs` 与 `tools_error`。当前项目禁扫无关目录时显式给 `--root`，不能省略后让工具去宿主找包。
2. 同名正式文件未授权覆盖先确认。只读检查不得装配。开发时只按实际缺项使用 `--init-scaffold` 补三个缺失的框架文件，`--ensure-packs` 从受限根或本机缓存补实际目录和登记。额外包用 `--packs "ID1,ID2"`。带 `--json` 查看 `bootstrap_actions`。目标为目录时直接用目录，新文件路径可用其父目录。
3. 两个核心包为 `a8499646584401379328`（工具）和 `a8509353705923231744`（流程）。脚本检查已有导入，仅读顶层 `a<数字>`，禁导入 `a<数字>.a<数字>.*`。不改公共包内部实现，不从无登记来源猜版本，不伪造 `_tools.json`。已装但缺所需函数时核对版本与可用等价入口。
4. 装配退出码 `0` 表示本次命令完成，并不证明所有运行条件齐备。`1` 表示失败，先排查路径、权限、清单格式等。`2` 且报告含 `unresolved_packs` 表示部分依赖未解决，详见 `unresolved_reasons`。损坏的清单先按备份恢复，脚本变更有效清单前保存 `tools_backup`，按版本证据处理半缺失，不覆盖未知文件。只对明确可解决的缺口重跑。
5. 新骨架 `main.py` 默认 `False, None` 防止未登录继续执行。按已装登录包和实际返回顺序实现登录，保留原账号失败处理。无有效登录依据时标明待接登录，不能把占位改成成功。非注册目录可以是离线工作副本，部署需客户端创建的应用与版本目录。

## 2. 入口、命名与顺写

### 2.1 先看实际调用

默认模块名 `<前缀>_<英文语义>.py`。依用户指定名称和探针识别的工程习惯选择前缀，保留单据、报表等分组，例如 `p_`、`r_`、`sycm_`、`taobao_`、`mail_`、`dy_`、`p_compass_`、`compass_`、`jzt_`。不能由平台名倒推固定签名。

| 场景 | 示例形参顺序 |
| --- | --- |
| 新建无参考 | `start(start_date, end_date, account, shop_name, flow_name)` |
| 6 参 | `start(date_start, date_end, shop_name, account, shop_id, cfg_data)` |
| 7 参 | `start(start_date, end_date, account, shop_name, shop_id, flow_name, cfg_data=None)` |
| 关键字传参 | `start(start_date='', end_date='', account='', shop_name='', flow_name='', p_config=None, shop_num='')` |
| 外层枚举维度 | `start(start_date, end_date, account, shop_name, shop_id, flow_name, sell_type, content_type, cfg_data)` |
| 复用已有会话 | `collect(session, domain, is_main, pin, flow_key, report, start_date, end_date, shop_name, shop_num, config)` |

还可能有自定义业务函数名。核对变量含义、位置、关键字、必填项、默认值和调度作用域。已有工程有多套签名时选与当前上下文最接近且能传齐关键参数的一套，不能一律复制出现最多的旧调用。外层循环负责的维度不在内层重复展开。

### 2.2 单函数原生写法

- 文件首行中文流程说明，模块顶层只留正文必要导入、需要时的 `web = zweb()` 与可选 `FLOW_NAME`。按用途显式导入 `zbot.date`、`zbot.log` 等。调试依赖仅放在底部注释桩。不得在 import 时触发登录、下载或业务调用。
- 用 `# 1.` 等步骤标记，从目录、日期、幂等、查询或触发、落盘、补列到入库顺写。沿用 `_zd_flow_result`、`zd_directory`、`tem_date`、`execute_tag`、`zd_file_name`、`add_col` 等惯用名。只写实际需要的步骤，直链下载不额外造列表查询。
- 常规有效代码少于 250 行时保持单函数。多步逻辑确实复用至少两次，或超过约 250 行且分段清晰，才考虑少量顶层阶段函数。不要为行数拆一次性包装、嵌套 `def`、通用类、类型注解、`typing`、装饰器或成组一次性全局常量。
- 不复验上游可信参数，不写密集类型判断和逐行异常包装。用 `try...finally` 释放页面、文件和 WPS。可选统计降级须明确记录。业务失败直接带阶段和脱敏摘要抛出，由上层重试。禁止宽泛捕获后只打日志、`pass` 或 `break`。
- 优先复用探针列出的本项目工具与签名入口。禁止为单流新造 `*_utils.py`，禁止在目标工程内留 `tests/`、临时报文、临时生成脚本或缓存。可复用的影刀签名资产按 [迁移入口](../../xinge-migration/SKILL.md) 单独处理。

### 2.3 返回语义

所有路径显式结束。真实成功返回 `True`。正常空结果且业务允许视为完成，跳过上传、记录成功、多日循环继续下一日。尚未产出、需要重跑时不写成功，置 `_zd_flow_result = False` 并保留最终失败状态。仅工程明确承接 `is None` 等三态协议时，非执行日等可显式 `return None` 并注释原因。迁移不能新增源端没有的业务过滤、空表拦截或成功记录。

## 3. 日期与三级幂等

### 3.1 四类口径

先看接口支持的筛选和表中实际维度。用户明确指定的周期优先。`RPA日期` 是补列审计值，保留前导英文单引号，避免 WPS 转序列号。已有工程用 `日期` 作为同义审计列时对齐既有映射，勿与同名业务列相撞。

| 场景 | 窗口与结果 | 审计值 | `uni_ident` |
| --- | --- | --- | --- |
| 分天 | 表内无业务日期、聚合数据不可跨天还原，或平台只接受单日。起止日都要覆盖。 | `"'" + tem_date` | `'是'` |
| 区间 | 单一粒度且每行有业务日期的明细，整段导出。有限制时按实际最大跨度分段。 | `f"'{start_date}~{end_date}"`，分段取该段实际起止 | `'否'` |
| 昨日累计快照 | 页面无时间筛选，不循环历史日期。固定昨日，文件名和幂等键同一口径。 | `"'" + snapshot_date` | `'是'` |
| 日周月 DWM | 遍历统计基准日，分别取该日、上一完整自然周、上一完整自然月。每个独立周期单独下载、落盘、补列、入库。 | 日用 `"'" + zd_start_date`，周月用 `f"'{zd_start_date}~{zd_end_date}"` | `'是'` |

分天用 `days = zbot.date.opt_difference_date(start_date, end_date)`，负值报错防止空跑成功。正序 `range(days + 1)`，以 `opt_increment_datetime(date_str=start_date, duration=lp_day, type=DateOptType.ADD, mode=DateOptMode.DAY)` 取当天。回推用正数加 `DateOptType.MINUS`，避免双负反转。不要遍历 `GLV_Z['_glv_日期对象']`，历史补数可能漏首尾或为空。

区间按接口时间精度、时区和边界处理。闭区间结束日带时分秒用 `23:59:59`，半开区间用次日零点。不能把当天零点当作当天结束。长区间复用目标包的 `split_date_range` 或等价实现，验证首尾与相邻段无漏重。

快照用 `snapshot_date = (datetime.date.today() - datetime.timedelta(days=1)).strftime('%Y-%m-%d')`，保留注释 `# 页面无时间筛选，忽略 start_date/end_date 固定取昨日累计快照`。不得给今天的累计值贴上任意历史补数日期。

### 3.2 日周月与多个组件

下面几行放入现有分天循环，省略的业务操作须留在对应循环内部。配置为列表时按实际取值，其他数据类型先按目标契约解析。关闭某周期以用户或明确配置为依据。

```python
flow_cfg = get_flow_cfg(glvc=GLV_Z, account=account, flow_key=flow_name, default={}) or {}
for loop_date_type in flow_cfg.get('日期类型', ['day', 'week', 'month']):
    zd_start_date, zd_end_date = generate_date_data_dwm(day_type=loop_date_type, stat_date=tem_date)
    execute_tag = f'{account}-{shop_name}-{flow_name}-{loop_date_type}-{zd_start_date}~{zd_end_date}'
    if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是'):
        GLV_LOG.p().info(f'{execute_tag}，已执行过，跳过')
        continue
    zd_file_name = get_file_name(zd_start_date, zd_end_date, f'{flow_name}-{loop_date_type}-{shop_name}.xlsx')
```

- `generate_date_data_dwm` 来自 `a8509353705923231744.tools_module`。`day` 的起止即当天，`week` 为上周一至周日，`month` 为上月首尾。`scope` 是直接使用指定起止范围的业务分支，不作为这个函数的参数取值。
- 键里不再追加 `tem_date`，否则同一周、月会被补数的多个基准日反复写入。多周期不能只取第一项。不把网页默认滚动窗口的合计数挂到某一天。改日期时联动实际比较期和跨度，组件之间不拼接互斥筛选。
- `日期类型` 或 `日期粒度` 只放在 Excel 表体业务列，禁止放入 `add_col`。同一 `file_ident` 固定列名、顺序、类型与含义，不按日、周、月变更时间列表头。下游若以时间、日期类型、店铺联合去重，检查其他业务维度是否也进入唯一键。
- 一个文件只用一个入库 Sheet。先确定行粒度，再按业务选长表或宽表。同粒度按键对齐，不同粒度保留组件身份，不丢维度。按固定列名建行，缺项显式补空，不把多段变长列表相加。覆盖值以 `if override is not None:` 区分未提供、零、空值和布尔假。

### 3.3 三层成功记录

| 层级 | 判定 | 成功回写 |
| --- | --- | --- |
| 账号 | `deter_exe_msg(glv=GLV_Z, sign=p_account)` 为真即跳过 | `main.py` 在应执行的流程成功后用 `sign=p_account` |
| 调度 | `dete_exec_msg_sub` 返回字典，`zd_opt_result == False` 时才执行 | `sign=f'{shop_unique_tag}-{zd_opt_key}'`，必须与本调度块的 KEY 和店铺对应 |
| 业务 | `deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident=...)` 为真跳过当前粒度 | 文件完成且已按配置处理后，`save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)` |

分天键 `f'{account}-{shop_name}-{flow_name}-{tem_date}'`，区间键尾部用实际起止日，快照用昨日，多周期见上。若已存在合法的生产去重键契约，变更它会触发历史重跑，先核实影响。失败告警 `state='失败'` 与成功记录分别处理。保存成功时显式传 `store='是'`，默认值不持久化。分日去重不能代替调度幂等。

## 4. 表格、审计列和入库

### 4.1 写入契约

1. 文件导出以平台原始列为准。自建 Excel 以页面和报文逐列校对标签、数值、枚举、单位、精度。若表头有重复业务名，先按业务语义区分并固定映射，不允许字典静默覆盖。空串、缺失和零分开处理。
2. 原始比例 `0.9717` 按界面两位百分比写 `f'{Decimal(str(v))*100:.2f}%'`，已带百分号或原值已经按百分数表示时不要重复缩放。金额按真实单位转换，再按页面保留小数位。移除展示用千分位与货币符号。整数不要附加小数尾巴，编码与编号自始至终按字符串处理。
3. 使用 `openpyxl.Workbook()` 的 `wb.active`。如需另建唯一工作表，先去除默认空页。基础包默认读取首 Sheet。行数据按固定键序构造，可用 `LIST_dic_list`。文本值设 `cell.number_format = '@'`，来自外部且以 `=` 开头的文本要按字符串写入，避免当公式执行。
4. 未规定显示精度的浮点数用 `format(Decimal(str(val)), 'f')`，防小数科学计数法和默认六位舍入，涉及精确金额从原始字符串构造 `Decimal`。进 JSON 或存储前转文本。CSV 用标准库 `csv` 读原始文本，再用 `openpyxl` 写成文本格式。长编号禁止先经 WPS 打开再转存。维度元数据异常时仅在只读工作表上调用 `sheet.reset_dimensions()` 后重新遍历。

### 4.2 补列与透传

```python
add_col = {'RPA日期': "'" + tem_date, '店铺名': shop_name, 'RPA账号': account}
zd_row_count, zd_gauge_data = add_excel_col(file_path=file_path, add_col=add_col, glv=GLV_Z)
if zd_row_count < 2:
    GLV_LOG.p().warning(f'{execute_tag}，仅表头无有效数据行，核实是否应重跑')
data_storage(glv=GLV_Z, file_path=file_path, file_ident=f'{flow_name}_unique',
             split_table='否', table_row_sum=zd_row_count, table_head_data=zd_gauge_data)
```

- 依主流审计列对齐，例如 `店铺名`、`RPA账号` 或 `RPA店铺ID`。筛选条件不写入审计列。`时间戳` 由公共包追加，不手工重复添加。每个文件新建 `add_col`，避免共享可变字典。
- 禁止非空 `str_col`（数值和空单元格可能触发类型错误）、无保护的 `flow_key=flow_name`、`end_excel=True`。不能在生产正文手写 `winreg` 或 `_openpyxl_add_excel_col` 替换公共包。
- 双返回原样透传，`table_row_sum` 和 `table_head_data` 分别是第 8、9 个位置参数，优先用关键字。样本公共包在补列前读取表头，普通多列表头为列表，单格可能为标量。不要把表头重构为列名字典。调试模拟不证明 WPS 的数据转换和实际入库。
- 先看原业务的空结果约定。`zd_row_count < 2` 时必须记录 warning，不能把未产出的报表一律记成功。明确区分“入库调用完成”和“数据库已写入”，有些分支缺少映射只记日志。

### 4.3 后台映射

- 账号配置 `config.应用流程` 包含中文 KEY，与调度中的 `curr_process` 一致。账号数据的 `config` 可能是嵌套 JSON 字符串。
- 数据库配置 `info.otherData["<flow_name>"]` 对应表名称、字段对照表、店铺字段、索引字段、索引类型、`mteReplace`、`mteChange` 等。沿用现有映射方向、字段顺序与类型。新增列只按实际业务填。不可覆盖旧映射。
- 观远 BI 常用 `info.otherData["<flow_name>_unique"]` 对应数据集 `dsId`，核实现场的 24 位标识及目标表。不同工程以实际 `file_ident` 和包版本为准。没有证据不要伪造 ID、声称已经入库或自行切换删除重写模式。

## 5. 请求、下载与日志

### 5.1 复用真实契约

按场景选一个完整示例，[文件导出](../templates/flow_http_export.py.tpl)、[JSON 写表](../templates/flow_json_to_excel.py.tpl) 或 [UI 操作](../templates/flow_ui_automation.py.tpl)。新建抓包与签名判断见 [抓包流程](browser-capture-workflow.md)，影刀语义与扩展见 [迁移字典](yingdao-to-xinge-mapping.md)，精确签名查 [API 手册](zbot-and-packs-api.md)。

- 主登录页由 `main.py` 管理，子流程复用 `web.get_current_page()` 不关闭它。临时 `web.open` 用 `try...finally` 关闭。`page.goto` 后给 3–5 秒加载时间并确认目标状态。首跳通用入口，商户与店铺优先从 `shop_id`、`shop_num`、`p_config` 获取，其次按授权从当前会话或接口取，禁止写死测试账号路径。读取页面值防 `None`。
- 时间戳按接口实际单位生成，毫秒可用 `int(time.time() * 1000)`。不要复用抓包时间、签名、Cookie、令牌或 `sec-ch-ua*` 版本头。UA 用 `page.get_user_agent()`。`requests` 和 Session 调用均传显式 `timeout`，普通请求 30 秒，文件可用 120 秒。外域直链不带查询域 Cookie 或 Authorization。
- 轮询有上限，按提交返回的任务 ID 或经确认的唯一归属定位，再判断状态，不默认读列表第一个。超时、失败、缺结果要区分。分页按实际总数、游标、末页标志或空页终止。若服务端限制每页条数，短页不一定是末页。核对已取条数，防止重复取同一页。非分页接口不要加循环。
- `page.downlaod` 是 SDK 实际拼写。`page.httpsend(..., func='httpthissend')` 是扩展会话请求。各次调用在 `finally` 对对应页面执行 `page.web_data.pop('data', None)`。不能用隔离域代发冒充页面主世界。等待元素消失传 `waitType=1`。

### 5.2 文件落盘

`get_file_name` 先流程后店铺，路径用 `os.path.join`。只清理由本任务生成且可替换的同名旧下载，保护用户原始文件。浏览器下载调用返回不保证已完成，按模板 `for _ in range(60):` 有界轮询，确认存在、非空且下载完成。检测文件头用上下文管理器。

```python
with open(file_path, 'rb') as f:
    head = f.read(300).lstrip()
if head.startswith((b'{', b'<')):
    raise ValueError(f'{execute_tag}，[下载落盘] 返回疑似 JSON 或网页，检查登录态和任务状态')
```

非表格错误响应仅在确认安全时解码并给出脱敏片段。不要打印二进制内容。不要用 `zipfile` 拆验 XLSX 或用 `NamedTemporaryFile` 过度包装，真实 ZIP 业务归档按原流程处理。

### 5.3 五处可定位日志

跟随兄弟日志。新工程使用 `GLV_LOG.p().info/warning/error`。每条带 `execute_tag` 和阶段，先去敏再截断，截断本身不能脱敏。出错用短消息说明失败阶段和可核对信息，不打印请求头、配置、密钥、完整响应和长数组。

1. 开始、跳过及跳过原因。
2. 非文件 HTTP 返回的业务状态与必要摘要。无敏感信息时可用 `resp.text[:300]` 或 `str(res)[:300]`。异步提交带任务 ID。
3. 长轮询和分页仅首轮、每 5 轮、结束或异常时打印截断状态，失败摘要一般不超过 200 字符。
4. 下载文件时记录返回元信息。浏览器用 `dl_res` 接收并打印安全的 `str(dl_res)[:300]`，HTTP 文件记录状态码、字节数。落盘后记录文件路径和实际大小。
5. 补列、入库和收尾要区分总行数与有效条数。单行表头的示例为 `总行数={zd_row_count}（有效数据 {max(0, zd_row_count - 1)} 条）`。多行表头或删行后依真实数据量计算。

## 6. 增量挂载与验收

### 6.1 只增加必要的导入与调度

除明确暂缓或覆盖、导入存在阻断外，单文件通过后直接挂载。定点读 `start_execute.py` 的顶部导入、目标作用域和一个邻近调度块。确认 KEY 与模块不重复。按原缩进、日志、分隔和实参增量写入，不能重排旧块。标准骨架在重试循环的 `try` 中、`err_status = False` 之前追加。以下示例配合顶部 `import flow_report`，已有工程按实际上下文替换。

```python
result = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag,
                           app_process=app_process, curr_process='示例报表')
zd_opt_key = result['zd_opt_key']
if result['zd_opt_result'] == False:
    GLV_LOG.p().info(f'{account}-开始执行-{zd_opt_key}')
    flow_ok = flow_report.start(start_date, end_date, account, shop_name, zd_opt_key)
    if flow_ok == True:
        save_msg(glv=GLV_Z, store='是', send='否', content='操作成功',
                 sign=f'{shop_unique_tag}-{zd_opt_key}')
    else:
        _zd_result = False
else:
    GLV_LOG.p().info(f'{account}-未配置或已执行-{zd_opt_key}，跳过')
```

`shop_unique_tag = f'{account}-{shop_name}'`。每轮重试先将 `_zd_result` 置真，同一轮任何失败不得被后续成功覆盖。普通失败告警可以另发 `state='失败'`，它不证明存在成功保存。已有嵌套条件、不同 KEY 的互斥分支、局部保存包装和三态调度应就地适配。

### 6.2 双模式验收

用 `validate_xinge_flow.py --mode file --path "<文件>" --json` 检查每个新流，修到 0 ERROR、0 WARN。挂载后用 `--mode project --xinge "<应用>" --strict-files "flow_report.py" --json`，多文件逗号分隔。不得为了通过而改错去重键、取消日期、关闭检查或全量严检历史文件。旧工程已有问题与本次变更分开。

返回码为 0 仅表示没有本地 ERROR。警告也可能命中 `client_review_gate`。本地 v1.0.30 规则预判不能代替客户端实际分数、critical 项和真机运行。先核对源码再修复，遇无法判断的静态告警说明证据。未挂载时明确给出待接位置，禁止把预期步骤写成完成状态。

## 7. 调试与交付

### 7.1 模板底部的两种模式

以当前 `.tpl` 为唯一代码来源。保持 `### 测试` 块和 `#if __name__ == '__main__':`，模式 A 连续 19 行，首个 `#` 后保留原代码缩进。只改入口与测试参数，使之匹配实际签名。姓名、店铺和参数用脱敏占位。提交前全部注释。只在信鸽 IDE 调试，终端不执行 `zbot.zweb`。

- **模式 A** 免后台参数，动态取昨天。在 IDE 选中 A 的整段代码取消注释。若 Windows 缺 `ket.Application`，在调试桩内用 `openpyxl` 模拟补列。模拟可验证表格结构，不能代替生产 WPS 验证。
- **模式 B** 用末尾两行替换 A 的 `GLV_Z.update`，本地填入授权调试参数。保留 `paramItal`，它会取后台配置。默认不写入库和成功记录。测试会访问真实账号环境、查询或触发导出，仍须在授权范围内进行。
- **三处保护** ① 同一行覆写 `save_msg` 和 `data_storage`，防成功记录和额外表结构上报。② `GLV_Z['_glv_数据存储'] = {'way': 0}`。③ `GLV_Z.pop('_glv_robotId', None)` 避免命中线上幂等。仅改 `way` 无法保证没有其他请求。模块别名、二层包装或额外上报需按实际调用点核实覆盖，无法隔离时不能声称免写。
- 仅在明确授权真实入库、已核对账号、覆盖范围、表映射和 WPS 后，**同步移除以上三处保护**，保留初始化得到的 `_glv_robotId`。未恢复机器人 ID 就启用真实 `save_msg` 可能报 `KeyError`。未经授权不执行。测试后恢复安全默认、全注释并清除真实参数。

### 7.2 统一极简交付格式

最终回复必须直击重点，严格按以下固定板块与 `1. 2. 3.` 编号短句输出（正文控制在 15 行内）：

```text
产物：
1. 文件名：<文件名.py>（<完整路径>；迁移注明源 <processN.py>；若有新增/复用加签模块一并列出）
2. 流程挂载：已接入 start_execute.py（流程 KEY：<中文KEY>） / 未挂载（原因：<原因>）
3. 数据口径：<分天 / 区间 / 昨日累计快照 / 日周月 DWM>，共 <N> 列（<表头列名，超 10 列仅列前 8 列+总数>）
4. 静态校验：单文件 <E> ERROR / <W> WARN，工程级 <E> ERROR / <W> WARN（未实跑须注明“未真机运行”）

调试：
1. 信鸽 IDE 刷新文件树（旧标签页关闭重开），取消文件底部 ### 模式 A 下连续 19 行 # 注释即可单测（默认已屏蔽入库与成功回写）。

待完成：
1. <需人工补齐的阻断或占位，如 main.py:行号 待接登录、待补加签、未解决依赖或本机缺 WPS/Node；无则省略>
2. <后台配置：账号 config.应用流程 添加 KEY「<中文KEY>」，配置 info.otherData 表映射与观远 dsId>
3. <待真机核验项：需在信鸽 IDE 实跑确认的数据边界或未在线验证项>
```

- **可选表映射草案**：仅当新建流程表头已知且 `<= 30` 列时，在末尾附一段紧凑单行 JSON（如 `{"表名称":"demo_report","字段对照表":{"amount":"金额","rpa_date":"RPA日期","shop_name":"店铺名","rpa_account":"RPA账号"}}`，注明字段名待确认）；超 30 列不贴 JSON。
- **严禁输出过程噪音**：禁止在最终回复中罗列抓包接口 URL、请求报文参数细节、`--init-scaffold` / `--ensure-packs` 执行过程、`a8499...` 等基础包 ID 与版本号、模式 A/B 三处保护原理复述或自我解释废话。

### 7.3 GLV_Z 速查

| 键 | 来源和用途 |
| --- | --- |
| `_glv_账号列表` | `acts` 的账号、店铺、配置、数据范围 |
| `_glv_执行周期`、`_glv_checkDay` | `runing` 与 `info.checkDay`，调度周期和回补窗口 |
| `_glv_backFlowName`、`_glv_backStartDate`、`_glv_backEndDate` | 后台 `flowName`、`startDate`、`endDate` 的补数目标 |
| `_glv_开始日期`、`_glv_结束日期` | 当前周期基准日期 |
| `_glv_E_开始日期`、`_glv_E_结束日期` | 调度实际传入的业务日期 |
| `_glv_数据存储`、`_glv_rowNum`、`_glv_otherData` | `storage`、表头行号与映射。按包版本核对 `way` 和 `mode`，特别注意先删后写。 |
| `_glv_robotId`、`_glv_templateId`、`_glv_connectorId` | 机器人、模板、连接器标识。缺机器人 ID 时可能跳过幂等查询。 |
| `_glv_执行唯一标识`、`_glv_消息列表` | `unique` 批次标识和 `send` 通知配置 |
| `_glv_loginUrl`、`_glv_loginAct`、`_glv_loginPwd` | 后台连接参数，禁止输出 |
| `_glv_directory`、`_glv_retry` | 本地下载根和重试设置，来自 `global_data.config` |
