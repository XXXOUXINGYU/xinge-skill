# 信鸽 zbot 与企业公共包 API 速查

先查 `inspect_xinge_env.py --xinge "<目标>" --brief` 的版本和入口。要精确核对已装包签名，去掉 `--brief`，只取对应模块。这里是开发参考，实际工程版本优先。只导入应用顶层 `a<数字>`，禁止嵌套 `a*.a*` 或修改包内实现。调用示例的 `...` 表示业务实参，枚举选项择一。默认值描述接口，业务代码不添加类型注解、可变默认值或硬编码测试日期。

| 需要什么 | 直接找 |
| --- | --- |
| 枚举、日志、全局变量、跨 iframe | §1.1 `zbot.by`、`ZPATH` |
| 浏览器、下载、元素、等待、监听 | §1.2 `zbot.zweb`，§1.6 版本陷阱 |
| 日期、文本与 JSON | §1.3 `zbot.date`，§1.4 `zbot.text` |
| 文件、WPS、邮件、消息、数据库 | §1.5 按 `zbot.` 模块名 |
| 通用工具 | §2.1 `a8499646584401379328` |
| 参数、幂等、目录、日周月、补列、存储 | §2.2 `a8509353705923231744` |
| 登录、切店、返回值 | §2.3 `a8509782927837839360` |
| 已有平台封装 | §2.4 `a8728973842398773248` · §2.5 `a8536964372896784384` · §2.6 `a8744590730164502528` · §2.7 `a8787762173989027840` |

流程规则见 [信鸽约定](xinge-conventions.md)。加签先查现成能力，新建按 [抓包流程 §3](browser-capture-workflow.md)，迁移按 [迁移字典 §3.5](yingdao-to-xinge-mapping.md)。签名包名和接口名是查找线索，不能替代授权、版本核对或实际接口证据。在线遇登录或验证码由用户处理。

## 1. zbot SDK

### 1.1 zbot.by · 枚举和全局句柄

只导入实际用到的项。`GLV_Z` 是应用进程共享字典，键见信鸽约定 §7.3。`GLV_LOG.p().info(...)`、`.warning(...)`、`.error(...)` 读取同一日志配置。已有工程使用 `zbot.log` 时保持一致。

| 枚举 | 成员和原始值 |
| --- | --- |
| `PathType` | `XPATH='xpath'`，`CPATH='cpath'`（CSS），`ZPATH='zpath'`（跨 iframe 层级） |
| `InputMode` | `Default='default'`，`Manual='manual'`，`Clipboard='clipboard'` |
| `ClickMode` | `Single='0'`，`Double='1'` |
| `ClickType` | `Manual='0'`，`Interface='1'` |
| `DateOptMode` | `YEAR='year'`，`DAY='day'`，`HOUR='hour'`，`MINUTE='minute'`，`SECOND='second'` |
| `DateOptType` | `ADD=0`，`MINUS=1` |
| `ExcelDrive` | `WPS='wps'`，`OFFICE='office'` |
| `VerificationType` | 旧工程可能引用 `vt18`、`vt19`、`vt29`、`vt20–22`、`vt33`、`vt48`、`vt53`。版本差异见 §1.6。 |

ZPATH 直接传 Python 列表。节点的 `name` 是 HTML 小写标签，`selectd` 列出需要匹配的属性名，`attr` 存属性值。iframe 节点顶层的 `zd-iframe-idx` 是从 0 开始的整数，不能放进 `attr`。按实际 DOM 层级填中间节点。

```python
zpath = [
    {"name": "iframe", "selectd": ["id"], "zd-iframe-idx": 0, "attr": {"id": "report-frame"}},
    {"name": "input", "selectd": ["placeholder"], "attr": {"placeholder": "报表名称"}},
]
if page.exist_element(path=zpath, type=PathType.ZPATH):
    page.get_element(path=zpath, type=PathType.ZPATH).input("示例报表")
```

### 1.2 zbot.zweb · 页面、请求和元素

在信鸽应用内 `from zbot.zweb import zweb`，模块顶层 `web = zweb()`。依赖客户端 Socket，勿在外部终端做连接冒烟。`page.downlaod` 保留 SDK 原拼写，`path` 是目录，`file_name` 含后缀。`httpsend` 的 `filename` 接受完整文件路径。文件返回信息、清理和落盘检查按 [导出模板](../templates/flow_http_export.py.tpl)。

#### `zweb` 实例方法
| 方法签名 | 返回值 | 说明与注意事项 |
| :--- | :--- | :--- |
| `web.get_current_page(wait=1)` | `page` | 子流程首选：获取当前活动标签页（直接复用 `main.py` 已登录的会话，子流程内禁止关闭此页签） |
| `web.open(url='', type='chrome', timeout=20, cmdparam=[], wait=1)` | `page` | 临时页用 `try...finally` 关闭。 |
| `web.get_last_page()` | `page` | 获取浏览器最后一个打开的标签页 |
| `web.close(wait=1)` | `None` | 关闭所有关联标签页（子流程内禁止调用） |

#### `page` 页面对象方法
| 方法签名 | 返回值 | 说明与注意事项 |
| :--- | :--- | :--- |
| `page.goto(url='', wait=1)` | 页面导航 | 切到报表所属域和会话环境，确认页面已加载。 |
| `page.reload(timeout=20, wait=1)` | 刷新 | 重新确认页面和元素。 |
| `page.close(wait=1)` | `None` | 关闭当前标签页 |
| `page.active(wait=1)` | 激活 | 切到当前标签。 |
| `page.downlaod(path='', file_name='', method='GET', func='httpthissend', url='', header={}, body='', wait=1)` | 下载调用结果 | 用关键字指定 `url`、`path`、`file_name`，内部调用 `httpsend`，返回不等于落盘完成。 |
| `page.httpsend(method='GET', func='httpthissend', url='', header={}, body='', filename='', timeout=30, wait=1)` | 文本或对象 | 扩展隔离域代发，`header` 单数，`body` 须传字符串（传 `dict` 会被扩展丢弃），`Accept` 参数用 `;charset=` 防 406。均配 `finally: page.web_data.pop('data', None)`。 |
| `page.executescript(script, wait=1)` | 视脚本而定 | 普通页面脚本。新代码要返回值优先用 V3。 |
| `page.executescriptV3(script, wait=1)` | 结果或 `None` | 使用自执行表达式 `(() => { return document.title; })()`，禁裸写顶层 `return`。按耗时设置等待并核实执行完成。大响应见 §1.6。 |
| `page.get_cookies(wait=1)` | `cookie` | `ck.str`、`ck.dic`、`ck.list` 分别为请求头字符串、字典、原始列表，禁止输出真实值。 |
| `page.remove_cookies(name='', url='', wait=1)` | 修改会话 | 仅明确要求管理会话时使用。 |
| `page.get_html(wait=1)` | `str` | HTML 内容 |
| `page.get_text(wait=1)` | `str` | 页面文本 |
| `page.get_user_agent(wait=1)` | `str` | 当前 UA |
| `page.get_element(path, type=PathType.XPATH)` | `element` | 定位单个页面元素（支持 `XPATH` / `CPATH` / `ZPATH`） |
| `page.exist_element(path, type=PathType.XPATH)` | `bool` | 判断元素是否存在（常用于登录态判定、弹窗探测） |
| `page.wait_element(path='', type=PathType.XPATH, wait=0, waitType=0, duration=10)` | `bool` | 消失传 `waitType=1`，出现用 0，单独传 `wait=1` 无效。 |
| `page.start_listen_request(type='XHR', url='', wait=1)` / `page.stop_listen_request(wait=1)` | 见目标版本 | 按实际请求类型传 `Fetch` 或 `XHR`，操作结束停止监听。 |

#### `element` 元素对象方法
| 方法签名 | 返回值 | 说明 |
| :--- | :--- | :--- |
| `ele.input(value='', mode=InputMode.Default, wait=1)` | 输入 | Default、Manual 或 Clipboard |
| `ele.click(type=ClickType.Interface, mode=ClickMode.Single, wait=1)` | 点击 | 对齐实际 DOM 事件或鼠标操作。 |
| `ele.hover(duration=0.2, wait=1)` | 悬停 | 例如展开下拉菜单。 |
| `ele.focus(wait=1)` | 聚焦 | 当前元素 |
| `ele.value(wait=1)` | 当前值 | 表单控件 |
| `ele.attribute(name='', wait=1)` | 属性 | 例如 `href` |
| `ele.location(wait=1)` | `location` | 返回坐标尺寸对象：`.x`/`.y`（中心相对坐标）、`.abs_x`/`.abs_y`（左上角屏幕绝对坐标）、`.width`/`.height` |
| `ele.screenshot(filename='', wait=1)` | 截取 | 限授权范围，避免敏感内容。 |

---
### 1.3 `zbot.date` · 日期推算与时间戳

```python
import zbot.date
from zbot.by import DateOptType, DateOptMode
```

1. `zbot.date.get_current_datetime() -> curr_date`：
   返回日期属性对象（直接用点号读取属性，切勿调用 `vars()`），完整属性如下：
   - 当日与实时时间：`.curr_day` (`'YYYY-MM-DD'`)、`.curr_time` (`'YYYY-MM-DD HH:MM:SS'`)、`.curr_times`、`.curr_timestamp`、`.curr_year`、`.curr_quarter`、`.curr_month`
   - 常用回溯日期：`.yester_day`、`.before_7_day`、`.before_15_day`、`.before_30_day`、`.before_60_day`、`.before_90_day`
   - 周/月/年边界：`.week_start`、`.week_end`、`.last_week_start`、`.last_week_end`、`.month_start`、`.month_end`、`.month_starts`、`.last_month`、`.last_month_start`、`.last_month_end`、`.year_start`、`.year_end`
2. `zbot.date.opt_increment_datetime(date_str='', duration=1, type=DateOptType.ADD, mode=DateOptMode.DAY) -> str`：
   - `YEAR`、`DAY` 使用 `YYYY-MM-DD`，其他模式使用 `YYYY-MM-DD HH:MM:SS`。1.0.94 的 YEAR 以 365 天计算，精确自然年需另核闰年。减法用正数与 MINUS。
3. `zbot.date.opt_difference_date(start_date='', end_date='') -> int`
   - 计算 `end_date - start_date` 的相差天数（入参均为 `'YYYY-MM-DD'`，结果可为 `0` 或负数，注意按日闭区间循环时需 `+ 1`，即 `for i in range(diff + 1):`）。
4. `zbot.date.convert_timestamp(date_str='', type=0) -> int`：
   - `type=0` 返回秒，`type=1` 用整数秒乘 1000。需要当前毫秒精度时用 `int(time.time() * 1000)`。核对执行机与平台时区。
   - 入参格式要求：`date_str` 必须包含时分秒（`'%Y-%m-%d %H:%M:%S'`），如 `f'{tem_date} 00:00:00'`，若仅需获取当前系统实时时间戳，也推荐直接用标准库 `int(time.time())` 或 `int(time.time() * 1000)`。

---

### 1.4 `zbot.text` · 正则提取、替换与 JSON 转换

```python
import zbot.text
```

| 方法签名 | 返回值 | 说明与高危陷阱 |
| :--- | :--- | :--- |
| `zbot.text.extract_content(text='', regex='', first=True)` | `str` 或 `list` | 基于 `re.findall`。默认取第一项并转文本，未命中返回 `''`，判空用 `if not val:`。`first=False` 返回列表。 |
| `zbot.text.replace_content(text, old_text, new_text)` | `str` | 普通子串替换（等价于 `str.replace`，不支持正则表达式） |
| `zbot.text.convert_json_object(text)` | `dict` \| `list` | JSON 反序列化（等价于 `json.loads(text)`） |
| `zbot.text.convert_str_object(obj)` | `str` | JSON 序列化（等价于 `json.dumps(obj, ensure_ascii=False)`） |
| `zbot.text.generate_random_numbers(min=1000, max=9999)` | `int` | 生成 `[min, max]` 范围内的随机整数 |

---

### 1.5 `zbot.log` / `zbot.tools` / `zbot.file` / `zbot.excel` / `zbot.win` / `zbot.verification`

- `zbot.log`（标准日志接口）：
  - `zbot.log.init_log(pm=[])`：仅在 `global_data.config(sys.argv)` 中调用一次。
  - `zbot.log.info(msg)` / `zbot.log.warning(msg)` / `zbot.log.error(msg)`：与 `GLV_LOG.p().info/warn/error` 并行通用的日志接口。
- `zbot.tools`：
  - `zbot.tools.download_file(url, save_dir, filename, headers)`：底层 `requests.get(..., stream=True)` + `raise_for_status()` + 8KB 分块写入本地文件（适合无复杂浏览器指纹绑定的静态 CDN 下载链接）。
  - `zbot.tools.tools().exists(path)` / `.exists_path(path)` / `.create_folder(...)` / `.generate_file_name(...)`
  - `zbot.tools.CryptoRsaUtil(rsa_publicKey, rsa_privateKey)`：提供 `.encrypt()` / `.decrypt()` / `.sign()` / `.verify()`。
- `zbot.file`：
  - `zbot.file.wait_file(filepath, timeout=10)` 只作为等待信号，不能替代文件大小、格式和任务归属校验。
  - `zbot.file.get_file_list(directory, subfolder=False)`
  - `read(file_path, encoding='utf-8')`、`write(file_path, content, encoding='utf-8', mode='w')`、`copy(source_file, destination_file)`、`move(source_file, destination_file)`、`rename(old_name, new_name)`、`remove(file_path)`、`get_fileinfo(file_path)`。
  - `unzip(zip_file_path='', extract_dir='', password='')`、`zip_files(file_list, zip_file_path='', password='')`、`find_file_path(filename, search_path='.')`。
- `zbot.excel`（底层 `xlwings`，驱动本地 WPS / Office）：
  - `app = zbot.excel.excel(drive=ExcelDrive.WPS)` → `book = app.open(path)`
  - `book` 方法：`read(...)`、`read_all()`、`write(...)`、`write_cell(...)`、`delete_row(row)`、`copy(...)`、`copy_row(...)`、`paste(...)`、`get_last_row(sheet)`、`get_last_cell(sheet)`、`add_sheet(name)`、`delete_sheet(name)`、`sheets()`、`copy_sheet(...)`、`copy_other_sheet(...)`、`rename_sheet(...)`、`save()`、`close()`
  - `app.quit()`：退出底层 WPS / Excel 进程（注意避免遗留僵尸进程）。
- `zbot.win.zwin`（硬件鼠标键盘模拟）：
  - `win = zbot.win.zwin()`
  - `win.mouseDown()`、`win.mouseUp()`、`win.click()`、`win.moveTo(x, y, duration=0.5)`、`win.moveRandomTo(distance)`、`win.moveRandomThis(...)`、`win.opt_active_window(...)`。交互动作只在明确授权的工作流中使用。
- `zbot.verification` 为历史依赖索引。在线抓包出现人机验证应停止并请求用户完成。
  - `zbot.verification.get_captcha_code(username, password, typeid, image_path, imageback_path)`
  - `zbot.verification.getImageCode(username, password, image, typeid)`
- 其他辅助模块：
  - `zbot.email.send_email(From, To, Cc, subject, content, host, username, password, use_ssl=False, port=25, attachment=None)`（以及 `get_email(..., floder='Inbox')`、`rst_file_name`、`get_email_body`）
  - `zbot.groupmessage`：`qiwe` / `qiwe_md` / `qiwe_mdv2`、`dingtalk` / `dingtalk_md`、`feishu` / `feishu_md` / `feishu_card`
  - `zbot.mysqldb.mysqldb(host, port, user, password, database)`（`query` / `execute` / `close`）
  - `zbot.floder`（源码拼写即为 `floder`）：`get_floder_list` / `opendir` / `mkdir` / `clear` / `rename` / `copy` / `move` / `get_system_dir`

### 1.6 zbot 1.0.94 版本差异与易错点

| 缺陷 / 特殊拼写 | 源码位置 | 踩坑后果与规避方案 |
| :--- | :--- | :--- |
| `page.downlaod(...)` / `zbot.floder` / `ZPATH["selectd"]` | `zweb.py:L344` / `floder.py` | 框架原生拼写，禁止改成 `download` / `folder` / `selected` |
| `page.web_data` 跨方法字典污染 | `zweb.py:L325,L138,L153` | `httpsend` 写入 `web_data['data']` 后不清理会污染后续 `executescriptV3`，用 `finally: page.web_data.pop('data', None)` |
| `page.wait_element` 参数覆写 | `zweb.py:L268-269` | 首行 `wait = waitType`，等元素消失必传 `waitType=1` |
| `socketsend` 接收上限 | `zweb.py:L602` | 单次 `recv(1024 * 1024)`，响应可能截断。大文件优先采用受支持的文件下载通道。 |
| `VerificationType` 枚举值反转 | `by.py:L75-76` | `vt19 = 29`、`vt29 = 19` 写反，建议直接传整数 `typeid` |
| 旧版缺陷 | `file.py`、`floder.py`、`win.py` | 避免 `zbot.file.get_file_list(..., subfolder=True)`、`zbot.floder.remove(dir)`、`zwin.hotkey(*args)`。分别有接口或参数问题。 |
| `curr_date.curr_timestamp` 位数波动 | `date.py:L96` | 小数不足 3 位时短于 13 位，强要求 13 位时间戳一律用 `int(time.time() * 1000)` |

---

## 2. 顶层企业公共指令集

先核对 `_tools.json` 的 `currentVersion`、本地包、模块与函数。`latestVersion` 不等于已安装版本。本文保留常见版本的调用形态。下列依赖是包清单参考，不是要求统一安装或自动升级。版本冲突时保持现有应用配置，指出实际缺项。不要在业务源码内声明示例凭据。

### 2.1 `a8499646584401379328` · 纵道基础工具指令集

- 定位：通用 Excel 读取、SQL 批量拼装、日期区间拆分与范围判定、URL 转码、RSA 解密与 Chrome 多配置窗口辅助。
- `_lib.py` 依赖：`openpyxl>=3.1.2`、`xlrd>=2.0.1`、`emoji>=2.12.1`、`winshell>=0.6`、`pygetwindow>=0.0.9`。

| 导入路径 | 函数签名 | 返回值与关键说明 |
| :--- | :--- | :--- |
| `import a8499646584401379328.excel as tools_excel` | `read_excel(path, type='页签下标', sheet='0', columnIndex='1', mustKey='')` | `list[dict]`：基于 `openpyxl` 读取 `.xlsx`（不支持 `.xls` 及加密表），`mustKey` 指定列为空的行自动过滤 |
| `import a8499646584401379328.sql as tools_sql` | `package_by_dictList(source_list=[], table_name='table_name', field_obj={}, other_obj={}, row_count=1000, bl_emoji=True, special_str=["'", '#', '$', '\\'], sql_mode='0', db_type='MySQL')` | `list[str]`：将字典列表按 `row_count` 分块拼装为 `INSERT INTO` (`'0'`) 或 `REPLACE INTO` (`'1'`) 语句 |
| `import a8499646584401379328.other as tools_other` | `split_date_range(start_date, end_date, split_threshold)` | `list[list[str]]`：闭区间按自然日分段，每段最多 `split_threshold`（正整数）天，如 `[['2026-01-01', '2026-01-15'], ...]` |
| `import a8499646584401379328.other as tools_other` | `judge_date_range(type='day', sdate='2026-10-01', days=3)` | `bool` \| `None`：仅新版包提供，当 `type=='day'` 时判断 `sdate` 是否落在最近 `days` 天内（含当日） |
| `import a8499646584401379328.other as tools_other` | `find_only_data(old_list=[], old_keys=[], new_list=[], new_keys=[])` | `list[dict]`：新旧字典列表按复合键去重，返回仅存在于 `new_list` 的记录 |
| `import a8499646584401379328.other as tools_other` | `universal_writing_table(path='', unique=[], write_data={}, excel_obj=None)`<br/>`universal_writing_table_by_rows(excel_obj=None, unique=[], uq_value='')` | 按唯一键更新或向 Excel 表尾追加记录 / 按唯一键值查找行号列表 |
| `import a8499646584401379328.tools.Tool as tools_t` | `get_url_en_code(str1, char='utf-8')` | `str`：URL 编码（注：内部实现为 `urllib.parse.quote(str1, char)`，`char` 被当作 `safe` 参数传入，若需严格对全部特殊字符编码，建议直接用标准库 `urllib.parse.quote(str1, safe='')`） |
| `import a8499646584401379328.tools.Tool as tools_t` | `close_win(title)` / `sp_list_dics(list1, key, sp)` / `open_url_get_header(url)` | 关闭匹配标题窗口 / 拼接字典列为带单引号字符串 / GET 获取响应头与正文 |
| `import a8499646584401379328.rsa_util as tools_rsa` | `decrypt(data='')` | `str`：解密信鸽平台内置 RSA 密文 |
| `import a8499646584401379328.change_chrome as tools_chrome` | `Chrome(k_dir, k_name)` | `bool`：读取 `k_dir` 下 `k_name.lnk`（`k_name` 不带 `.lnk`）启动参数，关闭现有 Chrome 并拉起对应多用户配置 |
| `import a8499646584401379328.change_chrome as tools_chrome` | `handle_download_box(path='', s='save', timeout=5, wait_time=30)` | `None`：用 `pywinauto` 操作「另存为」窗口，新开发下载优先用 `page.downlaod(...)` 或 `page.httpsend(..., filename=...)` 替代 |

---

### 2.2 `a8509353705923231744` · 纵道基础流程指令集（业务骨架核心）

- 参数、三级幂等、文件目录、Excel 补列、数据存储和浏览器请求。样本 v229，参数随部署版本变化。
- `_lib.py` 依赖：`mysql-connector-python==8.0.33`、`psycopg2==2.9.6`（v230+）、`requests==2.31.0`、`urllib3==2.0.7`、`chardet==5.2.0`、`charset-normalizer==3.3.2`。
- 旧版 `dy_module.py` 可能为空占位。先查目标版本，再考虑 §2.4 和应用本地 `douyin_utils.py`、`dy_sign.py`。

#### A. 参数、幂等、目录与辅助工具
| 精确导入语句 | 函数签名 | 返回值与关键参数说明 |
| :--- | :--- | :--- |
| `from a8509353705923231744.param_module import paramItal, connectors_login` | `paramItal(glv, param, _log='是')`、`connectors_login(url, act, pwd)` | 前者填充 `GLV_Z`，旧版调用优先用前两个参数。连接器登录按目标版本核对，部分版本另有 `_v`，样本 v229 不接收该参数。 |
| `from a8509353705923231744.param_module import get_flow_cfg` | `get_flow_cfg(glvc={}, account='', flow_key='', default=None)` | `Any`：读取指定 `account` 的 `config[flow_key]` 子配置，调用端宜写 `cfg = get_flow_cfg(...) or {}` |
| `from a8509353705923231744.message_module import deter_exe_msg` | `deter_exe_msg(glv, sign, uni_ident='否', sub_flow_jg='否')` | `True` 跳过。分日、昨日快照、日周月用 `uni_ident='是'`，整段用 `'否'`。 |
| `from a8509353705923231744.message_module import dete_exec_msg_sub` | `dete_exec_msg_sub(app_process, shop_sign, curr_process, glvc, j_status='等于')` | `dict`: `{'zd_opt_result': bool, 'zd_opt_key': curr_process}`，`zd_opt_result == False` 表示需要执行（`j_status` 支持 `'等于'` 精确逗号分割匹配或 `'包含'`） |
| `from a8509353705923231744.message_module import save_msg` | `save_msg(glv, content='', send='是', store='否', state='成功', sign=..., data_cnt=0, data_tms=0)` | 成功记录显式传 `store='是', send='否', state='成功', sign=execute_tag`，不能依赖默认 sign。 |
| `from a8509353705923231744.create_folder import folder_create` | `folder_create(directory, date, data_platform, data_module, shop_sign=None)` | `str`：自动创建并返回 `{directory}\{YYYY}\{YYYY-MM}\{data_platform}\{data_module}[\{shop_sign}]`（注意 `date` 在第 2 位） |
| `from a8509353705923231744.tool.Tools import get_file_name` | `get_file_name(start_date, end_date, file_name)` | 两个日期有效时生成 `YYYYMMDD-YYYYMMDD-文件名`，空日期不加对应前缀。 |
| `from a8509353705923231744.tools_module import generate_date_data_dwm` | `generate_date_data_dwm(day_type='day', stat_date='2025-01-01')` | 08 获取日周月日期，返回 `(zd_start_date, zd_end_date)`。传真实统计日。`day` 当日、`week` 上一完整自然周、`month` 上一完整自然月。另有 `recent7`、`recent30`。无 `scope` 分支，范围直接取起止日。 |
| `from a8509353705923231744.tools_module import judg_data_is_back` | `judg_data_is_back(glv_c=None, start_date='2026-01-01')` | `tuple[bool, str]`：判断当前是否为 `'back'` 补数周期 |
| `from a8509353705923231744.tools_module import judg_yesterday_data_update` | `judg_yesterday_data_update(file_path='', col_name='', judg_date='', end_date='')` | `bool`：校验下载的 Excel 指定日期列是否已更新包含目标日期数据 |
| `from a8509353705923231744.tools_module import get_email_verify_code` | `get_email_verify_code(type='163邮箱', email='', auth='', title='', num=5, tsd=600, front_str='', after_str='', code_pattern=None)` | `list[str]`：通过 IMAP（`'163邮箱'` / `'腾讯邮箱'` / `'阿里邮箱'`）拉取最近 `tsd` 秒内邮件并提取验证码列表 |
| `from a8509353705923231744.tools_module import get_storage_cfg` | `get_storage_cfg(glvc={}, flow_key='')` | `dict`：安全读取 `glvc.get('_glv_otherData', {}).get(flow_key, {})` |

#### B. 补列、字段映射与数据存储

以下均位于 `a8509353705923231744`，函数签名列出关键默认值。例 `from a8509353705923231744.excel_module import add_excel_col`。参数用关键字，避免位置错位。

| 模块 | 函数签名 | 行为 |
| --- | --- | --- |
| `excel_module` | `add_excel_col(file_path, add_col, glv, flow_key='', str_col=[], sheet_name='', excel_head_row=1, del_excel_before=0, del_excel_after=0, is_timestamp='否', time_year_no=4, open_pwd='', end_excel=False)` | 已有有效文件时解包 `zd_row_count, zd_gauge_data`。文件不存在可能直接返回 `None`，调用前先验落盘。 |
| `data_module` | `LIST_dic_list(lst=[], dic_arr=[], col_arr=[], defed='', append={}, def_str='否')` | 06LIST转数组。按 `dic_arr` 取字段、`col_arr` 放表头。openpyxl 用 `def_str='否'` 和文本格式，WPS 按现场选。 |
| `data_module` | `judge_data_range(data_range, data_value)`、`judge_key(glv, file_path, flow_key)` | 数据范围判断与筛选 KEY，分别可能返回布尔和布尔或字符串。 |
| `excel_module` | `excel_save(s_file_path, suffix='xlsx', text=[])`、`excel_repeat_col(file_path, re_col_name='', def_str='', fir_solve='否', excel_head_row=1, sheet_name='')` | 另存返回 `(folder, filename)`。含长编号的 CSV 走文本读取。第二个函数处理重名表头。 |
| `excel_module` | `cut_excel(table_path, sheet_list)`、`end_excel()` | 按页签拆分、结束 Excel 进程。后者可能影响其他工作，仅确认范围后使用。 |
| `data_module` | `data_storage(glv=None, ep_token='', file_path='', file_ident='', field_ver='跳过', split_table='否', replace_char=['*', "'", '$', '\\'], table_row_sum=0, table_head_data=[], plat_name='', shop_name='', mustKey='RPA日期')` | 双返回原样传入第 8、9 参，优先用关键字。默认 `file_ident=f'{flow_name}_unique'`。返回可能含 `authToken`、`data_tms`、`data_cnt`，不可输出整包。 |

**样本版本约束**

- `add_excel_col` 在删除行及补列前取 `book.read(name=sheet_name, row=excel_head_row, last_row=excel_head_row)`。普通多列表头是一维列表，单单元格可能返回标量。原样传给 `table_head_data`，不要构造列名字典。只含表头可返回 `(1, zd_gauge_data)`。
- 仅在行数大于 2 时执行前后删行。先确认删后仍保留正确表头。A1 的值过长且含单引号可能触发错误。时间戳由包处理。禁止非空 `str_col`、无保护的非空 `flow_key` 和 `end_excel=True`，分别防止非文本加前缀失败、缺 `mteReplace` 配置、形参与函数同名遮蔽。
- `BASE_PACK_BUGGY_API` 涉及 `data_module.tran_dict`（比较误作赋值）、`excel_module.ass_excel_data`（变量未初始化）、`excel_module.split_excel_col`（遍历与固定行问题）。按原语义用 Python 或 openpyxl 顺写。
- `table_row_sum=zd_row_count`，`table_head_data=zd_gauge_data`，通常 `field_ver='跳过'`。小于 2 行时记录警告，可能不入库并返回 `None`，取字段前确认返回类型。`way=0` 后仍可能调用 `storage_change_info`。默认调试须同时覆写 `data_storage` 和 `save_msg`，完整切换见 [信鸽约定 §7](xinge-conventions.md)。

#### C. 其他模块

| 精确导入 | 函数签名 | 说明 |
| --- | --- | --- |
| `from a8509353705923231744.guanyuanBI_module import guanyuanBI_login, guanyuanBI_excel_add` | `guanyuanBI_login(sys_url, act, pwd, organ) -> str`<br/>`guanyuanBI_excel_add(sys_url, act, pwd, organ, ep_token, add_file, bi_ident) -> None` | 观远 BI 底层登录（返回 `GY_Token`）与数据集追加上传（通常由 `data_storage` 内部自动调度，无需业务子流程直接调用） |
| `a8509353705923231744.larkerp_module` | `larker_data_storage(account, password, add_file, plat_name='', shop_name='')`、`read_login_cookie(account, password)`、`get_plat_shop_code(cookie, plat_name, shop_name)`、`erp_upload(plat_code, shop_code, file_path, cookie, file_name)` | 云雀 ERP 直传，店铺映射用 `data_plat_code` 和 `data_shop_code`，通常由 `data_storage` 调度。 |
| `from a8509353705923231744.http_module import opt_send_get, opt_send_post` | `opt_send_get(url, header={})`、`opt_send_post(url='url1', body={}, header={'Content-Type': 'application/json'})` | 返回文本。当前活动页的 `executescriptV3` 请求，核对登录态和来源。 |
| `a8509353705923231744.captcha_module` | `ali_captche_base_v1(page=None, log=None)` | 存量依赖索引，在线遇验证应停止。 |
| `import a8509353705923231744.mysql_module as mysql_mod` | `mysql_init(ip='<db_host>', port=3306, account='', password='', db='', plugin='mysql_native_password')` / `mysql_init_cfg(cfg)` / `mysql_init_glv(glv)` / `mysql_query(cnx, sql)` / `mysql_execute(cnx, sql)` / `mysql_close(cnx)` | MySQL 直连查询与执行封装（`mysql_init_glv` 直接读取 `GLV_Z['_glv_数据存储']['database']`） |
| `import a8509353705923231744.pgsql_module as pgsql_mod` | `init(host='<db_host>', port=5432, user='', password='', database='', target='')` / `init_glv(glv={})` / `query(cnx, sql)` / `execute(cnx, sql)` / `close(cnx)` | PostgreSQL 直连封装（`init` / `init_glv` 连接失败时返回 `None`，调用后需判空） |

---

### 2.3 `a8509782927837839360` · 纵道登录扩展指令集（含返回值差异对照）

- 定位：各大电商平台与 ERP 后台登录、店铺切换与退出。
- `_lib.py` 依赖：`requests>=2.32.3`、`pillow>=10.4.0`。
- 先看真实调用与目标版本返回形态。`_config.json` 的描述可能不同。不要给登录接口统一补 `single` 参数。下表来自不同版本的已有调用，部署前复核。

| 平台 | 模块与导入函数 | 签名 | 返回与注意事项 |
| :--- | :--- | :--- | :--- |
| 聚水潭 ERP | `from a8509782927837839360.jst_login import jst_service_login` | `jst_service_login(account='act', password='pwd', single='否')` | 二元 `tuple`：`(zd_login_result: bool, login_page)` |
| 淘宝商家后台 | `from a8509782927837839360.tb_Series_Login import tb_login` | `tb_login(account, password)` | 二元 `tuple`：`(zd_login_result: bool, login_page)`<br/>*(注：`_config.json` 误写为 dict，源码实为二元 tuple)* |
| 阿里妈妈 | `from a8509782927837839360.tb_Series_Login import almm_login` | `almm_login(account, password)` | `dict`：`{'zd_login_result': bool, 'page': login_page}` |
| 京东商家 / 京准通 | `import a8509782927837839360.jd_login as jd_login` | `jd_login.login(account, password, tj_act, tj_pwd, is_single='否', *, chrome_user='否', chrome_dir='', chrome_fast_name='', shop_num='')` | 二元 `tuple`：`(zd_login_result: bool, login_page)` |
| 拼多多商家后台 | `from a8509782927837839360.pdd_service_login import service_login` | `service_login(account='', password='', chrome_user='是', chrome_dir='', chrome_fast_name='', phone='', code_cfg={}, is_single='是')` | 二元 `tuple`：`(zd_login_result: bool, page)`<br/>*(注：`_config.json` 误写为 dict，源码实为二元 tuple)* |
| 抖音抖店 / 电商罗盘 | `from a8509782927837839360.dy_Series_Login import dy_fxg_login` | `dy_fxg_login(account='act', password='pwd', single='否', TJ_act='', TJ_pwd='', code_path='', email='', auth='', chrome_user='否', chrome_dir='', chrome_fast_name='')` | 三元 `tuple`：`(zd_login_result: bool, login_page, zd_err_msg: str)` |
| 巨量百应达人 | `from a8509782927837839360.dy_Series_Login import dy_dr_login, dy_dr_login_by_shortcut` | `dy_dr_login(account='act', single='否', email='', auth='', front_str='', after_str='', email_type='163邮箱')`<br/>`dy_dr_login_by_shortcut(chrome_dir, shortcut_name)` | 三元 `tuple`：`(zd_login_result: bool, login_page, zd_err_msg: str)` |
| 巨量引擎 / 抖超 / 飞瓜 | `a8509782927837839360.dy_Series_Login` | `dy_yq_login(account, password, TJ_act, TJ_pwd, code_path)`、`dy_supermarket_login(account, password, TJ_act, TJ_pwd, code_path)`、`dy_fg_login(account, password, TJ_act, TJ_pwd, code_path)` | 字典 `zd_login_result`、`page`，异常早退也可能返回 `False`。 |
| 小红书千帆 / 蒲公英 / 聚光 | `a8509782927837839360.xhs_Login` | `xhs_ark_login(account, password)`、`xhs_ark_login_by_phone(account, email='', auth='', front_str='', after_str='', email_type='163邮箱')`、`xhs_ark_login_by_shortcut(chrome_dir, shortcut_name)`、`xhs_pgy_login(account, password)`、`xhs_ad_login(account, password)` | 字典 `zd_login_result`、`page`。切店另有 `xhs_ark_switch_shop(shop_text)`。 |
| 有赞商家后台 | `from a8509782927837839360.yz_login import youzhan_login` | `youzhan_login(account, password, yz_act, yz_pwd, yz_path, is_single_shop)` | `dict`：`{'zd_login_result': bool, 'page': page}`<br/>*(注意 `is_single_shop` 无默认值，必传 `'是'` 或 `'否'`)* |
| 唯品会供应商 | `from a8509782927837839360.wph_login import wph_supplier_login` | `wph_supplier_login(account, password, tj_act, tj_pwd)` | 二元 `tuple`：`(zd_login_result: bool, page)` |
| 快手小店 | `a8509782927837839360.ks_login` | `ks_login(account, password, account_type='我是店主', login_shop='全部', retry_times=3, slider_handler=None)`、`ks_switch_shop(page, shop_name, email, auth, front_str, after_str)` | 登录字典含 `zd_login_result`、`page`、`message`。样本切店失败可返回非空字符串，成功需核对 `is True`。 |
| 慧策-慧经营（旺店通） | `from a8509782927837839360.hc_login import hc_service_login` | `hc_service_login(m_account, account, password)` | 二元 `tuple`：`(zd_login_result: bool, page)` |
| 得物商家后台 | `import a8509782927837839360.dw_login as dw_login` | `dw_login.login(account, password, is_single='否')` | `(zd_login_result, login_page)`。历史 v135 存在未保护的顶层测试调用风险，先找可用版本，不能直接改包。 |
| 蝉妈妈 / 蝉圈圈 | `cmm&cqq_login.py` | `cmm_login(account, password)`、`cqq_login(account, password)` | 字典含 `zd_login_result`、`page`。文件名含 `&`，常规 import 不可用。历史版本有顶层调用，核实后再决定加载方式。 |
| 云雀 ERP | `from a8509782927837839360.lark_erp_login import lark_login` | `lark_login(account, password)` | `dict` \| `None`：`{'login_status': bool, 'web_page': web_page, 'web_cookie': str}`（键名与其他模块不同！） |
| 通用退出登录 | `from a8509782927837839360.cookies_OutLogin import quit_login` | `quit_login()` | `None`：清除当前活动页全部 Cookie 并连续 `reload` 两次 |

已知函数返二元组就用 `zd_login_result, login_page = tb_login(account=p_account, password=p_password)`，三元组再接错误消息。字典用对应键，云雀的 `login_status` 与 `web_page` 单独处理。若返回值为空或异常，不能直接解包，也不能把非空错误文本当成成功。不要把兼容所有平台的解析器塞进业务流。

### 2.4 `a8728973842398773248` · 纵道抖音流程指令集

- 定位：抖音抖店（Fxg）、抖音电商罗盘（Compass）、巨量百应达人（Buyin）的 `_lid` 生成、罗盘页面数据更新校验、当前店铺信息提取、集团多子店枚举与切换、前端请求监听。
- 对应影刀扩展：`xbot_extensions.activity_4d679685`（如 `process6` 获取 `_lid`、`process14` 获取罗盘店铺信息等）。

| 精确导入语句 | 函数签名 | 返回值与关键说明 |
| :--- | :--- | :--- |
| `from a8728973842398773248.opt_by_auth import generate_auth_lid` | `generate_auth_lid()` | `str`：基于当前时间戳后段与 4 位随机数生成抖店/罗盘通用 `_lid` 请求参数 |
| `from a8728973842398773248.opt_by_base import judgment_compass_page_is_update` | `judgment_compass_page_is_update(flow_name='', stat_date='')` | `bool`：校验电商罗盘目标页面在 `stat_date`（`'YYYY-MM-DD'`）的数据是否已完成产出更新 |
| `from a8728973842398773248.opt_by_base import fxg_shop_info` | `fxg_shop_info(type='电商罗盘')` | `tuple[bool, Any, str]`：`type` 支持 `'电商罗盘'` 或 `'抖店后台'`，从当前浏览器会话提取店铺信息并返回 `(True, shop_id, shop_name)` |
| `from a8728973842398773248.opt_by_base import fxg_shop_info_by_compass, fxg_shop_info_by_douyin, fxg_shop_info_by_dr` | `fxg_shop_info_by_compass()`<br/>`fxg_shop_info_by_douyin()`<br/>`fxg_shop_info_by_dr()` | 罗盘/抖店返回三元组 `(True, shop_id, shop_name)`，巨量百应达人 `fxg_shop_info_by_dr()` 返回六元组 `(True, shop_id, shop_name, origin_uid, user_id, user_name)` |
| `from a8728973842398773248.opt_by_base import fxg_shop_switch_shops, fxg_shop_switch_actual` | `fxg_shop_switch_shops(shop_name='全部')` -> `(True, zd_shop_list)`<br/>`fxg_shop_switch_actual(web_page=None, shop_name='')` -> `bool` | 抖店后台集团账号枚举可切换子店列表 / 实际执行切换到目标 `shop_name` |
| `from a8728973842398773248.opt_by_base import compass_shop_switch_shops, compass_shop_switch_actual` | `compass_shop_switch_shops(shop_name='全部')` -> `(True, zd_shop_list)`<br/>`compass_shop_switch_actual(web_page=None, shop_name='')` -> `bool` | 抖音电商罗盘集团账号枚举子店列表 / 实际执行切换到目标 `shop_name` |
| `from a8728973842398773248.opt_by_base import dr_shop_switch_shops, dr_account_switch_actual` | `dr_shop_switch_shops(shop_name='全部')` -> `(True, zd_shop_list)`<br/>`dr_account_switch_actual(web_page=None, shop_name='')` -> `bool` | 巨量百应达人账号列表获取与切换 |
| `a8728973842398773248.opt_douyin_details` | `listen_request(url=..., like_url=...)`、`opt_simulate_manual(range_num=10)` | 监听指定页面请求，返回 `(zd_result, zd_result_body)`。另一个接口用于页面滚动。 |

> 签名并非由该包覆盖全部场景。先核对本地 `dy_sign.py` 的 `get_x_bogus`、`get_a_bogus` 和 `douyin_utils.py` 的 `get_secsdk_csrf_token`、`get_common_tokens` 等已有封装。缺失时分别遵循新建和迁移入口的处理顺序，不能据此直接断定无法实现。

---

### 2.5 `a8536964372896784384` · 纵道淘宝流程指令集

- 淘系 MTOP 接口的业务 SDK 和既有辅助函数。以下为存量代码核对索引。
- 运行环境依赖：`H5APISign.py` 内部 `import execjs` 并读取相对路径 `./a8536964372896784384/resources/TAOBAO_H5_SIGN.js`，要求运行机具备 `PyExecJS` 及本地 Node.js 环境（且工作目录为信鸽工程根目录）。
- 对应影刀扩展：`xbot_extensions.activity_55c03fbd.process1`（`01淘宝H5APISign`）。

| 精确导入语句 | 函数签名 | 返回值与关键说明 |
| :--- | :--- | :--- |
| `from a8536964372896784384.H5APISign import get_tb_H5APISign` | `get_tb_H5APISign(web_page, appKey, params)` | `params` 是序列化的业务数据，核对实际请求的一致性。返回 `(zd_taobao_token, zd_taobao_time)`，对应签名和时间。 |
| `from a8536964372896784384.H5APISign import get_tabao_h5_sign, get_tabao_h5_sign_s` | `get_tabao_h5_sign(path, appKey, token, times, data)` -> `str`<br/>`get_tabao_h5_sign_s(path, appKey, token, times, data)` -> `str` | 底层 JS 文件签名调用入口（注意源码函数名拼写即为 `tabao`），一般直接调上层 `get_tb_H5APISign` 即可 |
| `from a8536964372896784384.tools import check_slider_info` | `check_slider_info(content)` | 旧版含浏览器交互副作用。采集时只报告验证要求，不自动继续。 |

---

### 2.6 `a8744590730164502528` · 纵道拼多多流程指令集

- 定位：拼多多商家后台当前店铺信息获取、`anti_content` 风控参数获取与自定义动态字体（`.woff` / `.ttf`）加密数字还原。
- `_lib.py` 依赖：`fonttools>=4.38.0`。

| 精确导入语句 | 函数签名 | 返回值与关键说明 |
| :--- | :--- | :--- |
| `from a8744590730164502528.get_anti_info import anti_info, anti_info_v3, anti_info_yx_v3` | `anti_info()` / `anti_info_v3()` / `anti_info_yx_v3()` | `str`：获取拼多多接口请求所需的动态风控参数 `anti_content`（v8 新增 `anti_info_v3` 与营销版 `anti_info_yx_v3`） |
| `from a8744590730164502528.get_font_info import obtain_font_object, restore_font_data` | `obtain_font_object(path='')`、`restore_font_data(obj={...}, ciphertext='')` | 既有字体映射返回字典，数值还原返回字符串。核对目标版本和显示值。 |
| `from a8744590730164502528.get_shop_info import shop_info` | `shop_info()` | `(mall_id, mall_name)`，旧版留意 `NameError`，核对已装版本。 |

---

### 2.7 `a8787762173989027840` · 纵道京东流程指令集（v9+）

- 定位：京东京麦 / 商智 / 开放后台的 `h5st` 页面态加签与 `uuid` / `user_mnp` / `x_req` 请求加签。

| 精确导入语句 | 函数签名 | 返回值与关键说明 |
| :--- | :--- | :--- |
| `from a8787762173989027840.opt_h5st_sign import get_h5st_sign` | `get_h5st_sign(appid, code, body)` | 字符串。依赖目标业务页的 SDK，核对当前活动页。 |
| `a8787762173989027840.opt_mnp_sign` | `get_uuid_sign(api_url, user_agent, href, type)`、`get_user_mnp_sign(file_path, params)`、`get_x_req_sign(file_path, data)` | 文本或字典。对应 `activity_1fb702bb.process2/5/6`。留意 PyExecJS、Node 和相对资源路径。 |
