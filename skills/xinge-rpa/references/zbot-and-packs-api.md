# `zbot` SDK 与三大公共指令集 API 速查手册 (`zbot-and-packs-api.md`)

本手册基于信鸽 RPA 运行时 `zbot` SDK 与三大顶层公共指令集（`a8499646584401379328`、`a8509353705923231744`、`a8509782927837839360`）的一手 Python 源码核实编写，供 `xinge-migration` 与 `xinge-create` 阶段精确查阅方法签名、参数默认值与返回值形态。

> **调用红线**：
> 1. **只允许导入顶层 `a<19位数字>` 包路径**（如 `from a8509353705923231744.excel_module import add_excel_col`），**严禁导入嵌套的 `a*.a*` 副本路径**。
> 2. **严禁修改任何 `a*` 目录内的源码文件**；若公共指令集缺少某项扩展能力，应在当前业务子流程 `.py` 中编写 `_私有辅助函数` 内联实现。

---

## 第一部分：`zbot` SDK 全模块 API 速查

### 1.1 `zbot.by` —— 核心枚举与全局状态

```python
from zbot.by import (
    GLV_Z,
    PathType,
    InputMode,
    ClickMode,
    ClickType,
    DateOptMode,
    DateOptType,
    ExcelDrive,
    VerificationType,
)
```

- **`GLV_Z: dict`**：全应用进程级共享的全局字典（详见 `xinge-conventions.md` §4.1）。
- **`PathType`（元素定位器类型）**：
  - `PathType.XPATH = "xpath"`：标准 XPath 字符串（默认定位方式，如 `'//div[@id="side"]'`）。
  - `PathType.CPATH = "cpath"`：CSS 选择器（底层对应 `document.querySelectorAll`）。
  - `PathType.ZPATH = "zpath"`：**信鸽专属层级 JSON 数组选择器，原生支持跨 `iframe` 穿透**。

#### `PathType.ZPATH` 层级结构与跨 `iframe` 穿透语法
`ZPATH` 的 `path` 参数不是字符串，而是 **`list[dict]`**（直接传 Python 列表对象）。每个节点字典包含：
- `"name"`：HTML 标签名（小写，如 `"div"`, `"iframe"`, `"input"`, `"button"`）。
- `"selectd"`：**注意 SDK 固定拼写为 `"selectd"`（无第二个 `e`！）**，表示参与匹配生效的属性名列表（如 `["class"]`、`["id"]`、`["placeholder"]`；不校验属性时传 `[]`）。
- `"attr"`：属性键值对字典（如 `{"class": "captcha-slider-btn"}`）。
- `"zd-iframe-idx"`：仅在 `"name": "iframe"` 节点上使用，传入 **0 基整数下标**（如 `0`）即可直接穿透进入该 `iframe` 内部定位深层元素（也可通过 `"selectd": ["id"], "attr": {"id": "iframe_id"}` 指定特定 `iframe`）。

```python
# 实战示例：穿透第 0 个 iframe 定位内部验证码输入框与提交按钮
zpath_iframe_input = [
    {"name": "div", "selectd": [], "attr": {}},
    {"name": "iframe", "selectd": [], "zd-iframe-idx": 0, "attr": {}},
    {"name": "div", "selectd": [], "attr": {}},
    {"name": "div", "selectd": ["class"], "attr": {"class": "input-area"}},
    {"name": "input", "selectd": ["placeholder"], "attr": {"placeholder": "请输入验证码"}},
]

if page.exist_element(path=zpath_iframe_input, type=PathType.ZPATH):
    page.get_element(path=zpath_iframe_input, type=PathType.ZPATH).input("123456")
```

- **交互与驱动枚举**：
  - `InputMode`：`Default = "default"`（JS 赋值/常规输入）、`Manual = "manual"`（逐字模拟人工键入，适合带风控密码框）、`Clipboard = "clipboard"`（剪贴板粘贴）。
  - `ClickMode`：`Single = "0"`（单击）、`Double = "1"`（双击）。
  - `ClickType`：`Interface = "1"`（默认，DOM/JS 事件点击）、`Manual = "0"`（移动硬件鼠标真实点击，适合滑块/登录按钮防检测）。
  - `DateOptMode`：`YEAR = 'year'`、`DAY = 'day'`、`HOUR = 'hour'`、`MINUTE = 'minute'`、`SECOND = 'second'`。
  - `DateOptType`：`ADD = 0`（增加）、`MINUS = 1`（减少）。
  - `ExcelDrive`：`WPS = 'wps'`、`OFFICE = 'office'`。
  - `VerificationType`（图鉴打码类型码）：`vt18`（双图缺口 x 距离）、`vt19`/`vt29`（单坐标点选）、`vt20`/`vt21`/`vt22`（多坐标点选）、`vt33`（单图阴影滑块距离）、`vt48`（轨迹）、`vt53`（拼图）。

---

### 1.2 `zbot.zweb` —— 浏览器自动化（Socket 插件通信）

```python
from zbot.zweb import zweb

# 推荐在 start() 或具体函数内实例化，避免模块导入期产生顶层调用副作用
web = zweb()
```

#### `zweb` 实例方法
| 方法签名 | 返回值 | 说明与注意事项 |
| :--- | :--- | :--- |
| `web.get_current_page(wait=1)` | `page` | **子流程首选**：获取当前活动标签页（直接复用 `main.py` 已登录的会话，子流程内**严禁关闭**此页签） |
| `web.open(url, type='chrome', timeout=20, cmdparam=[], wait=1)` | `page` | 新开标签页访问 `url`；在子流程内临时打开时，**必须放入 `try...finally: page.close()`** |
| `web.get_last_page()` | `page` | 获取浏览器最后一个打开的标签页 |
| `web.close(wait=1)` | `None` | 关闭所有关联标签页（子流程内严禁调用） |

#### `page` 页面对象方法
| 方法签名 | 返回值 | 说明与注意事项 |
| :--- | :--- | :--- |
| `page.goto(url, wait=1)` | `None` | 当前标签页内跳转到指定 URL |
| `page.reload(timeout=20)` | `None` | 刷新当前页面 |
| `page.close(wait=1)` | `None` | 关闭当前标签页 |
| `page.active()` | `None` | 激活当前标签页至前台 |
| `page.get_cookies()` | `cookie` | 返回 `cookie` 数据对象：<br/>• `ck.str`：可直接填入 HTTP 请求头 `"cookie"` 的完整键值对字符串<br/>• `ck.dic`：`dict` 形式（如 `ck.dic.get('u_co_id')`）<br/>• `ck.list`：原始 Cookie 列表 |
| `page.remove_cookies(name, url)` | `None` | 删除指定 Cookie |
| `page.get_html()` | `str` | 获取当前页面 `document.documentElement.innerHTML` |
| `page.get_text()` | `str` | 获取页面纯文本内容 |
| `page.get_user_agent()` | `str` | 获取当前浏览器 `User-Agent` |
| `page.get_element(path, type=PathType.XPATH)` | `element` | 定位单个页面元素（支持 `XPATH` / `CPATH` / `ZPATH`） |
| `page.exist_element(path, type=PathType.XPATH)` | `bool` | 判断元素是否存在（常用于登录成功判定、弹窗探测） |
| `page.wait_element(path, type=PathType.XPATH, wait=1, waitType=..., duration=10)` | `bool` | 轮询等待元素出现或消失 |
| `page.executescript(js)` / `page.executescriptV3(js)` | `Any` | 在当前页面上下文执行 JavaScript 脚本并返回结果 |
| `page.httpsend(method='GET', func='httpthissend', url='', header={}, body='', filename='', timeout=30)` | `Any` | **借用浏览器当前会话发送 HTTP 请求**；传入 `filename=file_path` 时可直接将文件流落盘（`func` 传 `'httpsend'` 或 `'httpthissend'` 均可，无桌面另存为弹窗依赖） |
| `page.start_listen_request(...)` / `page.stop_listen_request(...)` | `Any` | 启动 / 停止页面 XHR 网络请求监听 |

#### `element` 元素对象方法
| 方法签名 | 返回值 | 说明 |
| :--- | :--- | :--- |
| `ele.input(value, mode=InputMode.Default)` | `None` | 向输入框填入文本（支持 `Default` / `Manual` / `Clipboard`） |
| `ele.click(type=ClickType.Interface, mode=ClickMode.Single, wait=1)` | `None` | 点击元素；防反爬按钮可传 `type=ClickType.Manual` |
| `ele.hover(duration=0.2)` | `None` | 鼠标悬停到元素中心（常用于展开下拉菜单或滑块按下前定位） |
| `ele.focus()` | `None` | 聚焦当前元素 |
| `ele.value()` | `str` | 获取表单元素当前值 |
| `ele.attribute(name)` | `str` | 获取指定 HTML 属性值（如 `ele.attribute('href')`） |
| `ele.location()` | `location` | 返回坐标尺寸对象：`.x`/`.y`（中心相对坐标）、`.abs_x`/`.abs_y`（左上角屏幕绝对坐标）、`.width`/`.height` |
| `ele.screenshot(filename)` | `None` | 截取当前元素图像并保存至 `filename` |

---

### 1.3 `zbot.date` —— 日期推算与时间戳

```python
import zbot.date
from zbot.by import DateOptType, DateOptMode
```

1. **`zbot.date.get_current_datetime() -> curr_date`**：
   返回日期属性对象（**直接用点号读取属性，切勿调用 `vars()`**），完整属性如下：
   - 当日与实时时间：`.curr_day` (`'YYYY-MM-DD'`)、`.curr_time` (`'YYYY-MM-DD HH:MM:SS'`)、`.curr_times`、`.curr_timestamp`、`.curr_year`、`.curr_quarter`、`.curr_month`
   - 常用回溯日期：`.yester_day`、`.before_7_day`、`.before_15_day`、`.before_30_day`、`.before_60_day`、`.before_90_day`
   - 周/月/年边界：`.week_start`、`.week_end`、`.last_week_start`、`.last_week_end`、`.month_start`、`.month_end`、`.month_starts`、`.last_month`、`.last_month_start`、`.last_month_end`、`.year_start`、`.year_end`
2. **`zbot.date.opt_increment_datetime(date_str='', duration=1, type=DateOptType.ADD, mode=DateOptMode.DAY) -> str`**：
   - 对日期字符串做加减计算；`mode` 为 `YEAR` 或 `DAY` 时返回 `'YYYY-MM-DD'`，为 `HOUR`/`MINUTE`/`SECOND` 时返回 `'YYYY-MM-DD HH:MM:SS'`。
3. **`zbot.date.opt_difference_date(start_date, end_date) -> int`**：
   - 计算 `end_date - start_date` 的相差天数（入参均为 `'YYYY-MM-DD'`，结果可为 `0` 或负数）。
4. **`zbot.date.convert_timestamp(date_str='', type=0) -> int`**：
   - 将时间字符串转为整数时间戳：`type=0` 返回**秒级**（10 位），`type=1` 返回**毫秒级**（13 位）。
   - **入参格式要求**：`date_str` 必须包含时分秒（`'%Y-%m-%d %H:%M:%S'`），例如 `zbot.date.get_current_datetime().curr_time`；若仅需获取当前系统实时时间戳，也推荐直接使用 Python 标准库 `int(time.time())`（秒）或 `int(time.time() * 1000)`（毫秒）。

---

### 1.4 `zbot.text` —— 正则提取、替换与 JSON 转换

```python
import zbot.text
```

| 方法签名 | 返回值 | 说明与高危陷阱 |
| :--- | :--- | :--- |
| `zbot.text.extract_content(text='', regex='', first=True)` | `str` \| `list` | **高危陷阱**：底层使用 `re.findall`。当 `first=True`（默认）且**未匹配到任何内容时，返回空字符串 `''` 而非 `None`！**<br/>判空必须写 `if not val:` 或 `if len(val) == 0:`，**严禁仅用 `if val is None:` 判断**！`first=False` 时返回匹配列表 `list`。 |
| `zbot.text.replace_content(text, old_text, new_text)` | `str` | 普通子串替换（等价于 `str.replace`，不支持正则表达式） |
| `zbot.text.convert_json_object(text)` | `dict` \| `list` | JSON 反序列化（等价于 `json.loads(text)`） |
| `zbot.text.convert_str_object(obj)` | `str` | JSON 序列化（等价于 `json.dumps(obj, ensure_ascii=False)`） |
| `zbot.text.generate_random_numbers(min=1000, max=9999)` | `int` | 生成 `[min, max]` 范围内的随机整数 |

---

### 1.5 `zbot.log` / `zbot.tools` / `zbot.file` / `zbot.excel` / `zbot.win` / `zbot.verification`

- **`zbot.log`（标准日志接口）**：
  - `zbot.log.init_log(pm=[])`：仅在 `global_data.config(sys.argv)` 中调用一次。
  - `zbot.log.info(msg)` / `zbot.log.warning(msg)` / `zbot.log.error(msg)`：业务子流程统一日志输出方法。
- **`zbot.tools`**：
  - `zbot.tools.download_file(url, save_dir, filename, headers)`：底层 `requests.get(..., stream=True)` + `raise_for_status()` + 8KB 分块写入本地文件。
  - `zbot.tools.tools().exists(path)` / `.exists_path(path)` / `.create_folder(...)` / `.generate_file_name(...)`
  - `zbot.tools.CryptoRsaUtil(rsa_publicKey, rsa_privateKey)`：提供 `.encrypt()` / `.decrypt()` / `.sign()` / `.verify()`。
- **`zbot.file`**：
  - `zbot.file.wait_file(filepath, timeout=10)`：轮询等待文件落盘出现。
  - `zbot.file.get_file_list(directory, subfolder=False)`
  - `zbot.file.read(path)` / `write(path, content)` / `copy(src, dst)` / `move(src, dst)` / `rename(src, dst)` / `remove(path)` / `unzip(zip_path, dst_dir)` / `zip_files(files, zip_path)` / `find_file_path(...)` / `get_fileinfo(path)`
- **`zbot.excel`（底层 `xlwings`，驱动本地 WPS / Office）**：
  - `app = zbot.excel.excel(drive=ExcelDrive.WPS)` → `book = app.open(path)`
  - `book` 方法：`read(...)`、`read_all()`、`write(...)`、`write_cell(...)`、`delete_row(row)`、`copy(...)`、`copy_row(...)`、`paste(...)`、`get_last_row(sheet)`、`get_last_cell(sheet)`、`add_sheet(name)`、`delete_sheet(name)`、`sheets()`、`copy_sheet(...)`、`copy_other_sheet(...)`、`rename_sheet(...)`、`save()`、`close()`
  - `app.quit()`：退出底层 WPS / Excel 进程（注意避免遗留僵尸进程）。
- **`zbot.win.zwin`（硬件鼠标键盘模拟）**：
  - `win = zbot.win.zwin()`
  - `win.mouseDown()`、`win.mouseUp()`、`win.click()`、`win.moveTo(x, y, duration=0.5)`、`win.moveRandomTo(distance)`（带拟人随机轨迹向右拖动指定像素距离，滑块主力）、`win.moveRandomThis(...)`、`win.opt_active_window(...)`
- **`zbot.verification`（图鉴验证码识别服务）**：
  - `zbot.verification.get_captcha_code(username, password, typeid, image_path, imageback_path)`：双图缺口识别（如 `typeid=18`）。
  - `zbot.verification.getImageCode(username, password, image, typeid)`：单图识别（如 `typeid=33` 阴影滑块、`typeid=19/21` 点选，返回字典中 `res["data"]` 为识别结果）。
- **其他辅助模块**：
  - `zbot.email.send_email(host, From, To, Cc, subject, attachment)`
  - `zbot.groupmessage.qiwe(url, cont)` / `dingtalk(url, key, cont)` / `feishu(url, key, cont)`
  - `zbot.floder.mkdir(path)`（注：模块名源码拼写即为 `floder`）

---

## 第二部分：三大顶层 `a*` 公共指令集精确 API

### 2.1 `a8499646584401379328` —— 纵道基础工具指令集

定位：通用文件读取、SQL 批量拼装、日期分段、URL 转码、RSA 解密与 Chrome 窗口辅助。

| 导入路径 | 函数签名 | 返回值与关键说明 |
| :--- | :--- | :--- |
| `import a8499646584401379328.excel as tools_excel` | `read_excel(path, type='页签下标', sheet='0', columnIndex='1', mustKey='')` | `list[dict]`：基于 `openpyxl` 读取 `.xlsx`（不支持 `.xls` 及加密表），`mustKey` 指定列为空的行自动过滤 |
| `import a8499646584401379328.sql as tools_sql` | `package_by_dictList(source_list=[], table_name='table_name', field_obj={}, other_obj={}, row_count=1000, bl_emoji=True, special_str=["'", '#', '$', '\\'], sql_mode='0', db_type='MySQL')` | `list[str]`：将字典列表按 `row_count` 分块拼装为 `INSERT INTO` (`'0'`) 或 `REPLACE INTO` (`'1'`) 语句 |
| `import a8499646584401379328.other as tools_other` | `split_date_range(start_date, end_date, split_threshold)` | `list[list[str]]`：**闭区间**按自然日分段，每段最多 `split_threshold`（正整数）天，如 `[['2026-01-01', '2026-01-15'], ...]` |
| `import a8499646584401379328.other as tools_other` | `judge_date_range(type='day', sdate='2026-10-01', days=3)` | `bool` \| `None`：仅当 `type=='day'` 时判断 `sdate` 是否落在最近 `days` 天内（含当日）；其他 `type` 返回 `None` |
| `import a8499646584401379328.other as tools_other` | `find_only_data(old_list=[], old_keys=[], new_list=[], new_keys=[])` | `list[dict]`：新旧字典列表按复合键去重，返回仅存在于 `new_list` 的记录 |
| `import a8499646584401379328.other as tools_other` | `universal_writing_table(path='', unique=[], write_data={}, excel_obj=None)` | `None`：按唯一键更新或向 Excel 表尾追加一行记录 |
| `import a8499646584401379328.tools.Tool as tools_t` | `get_url_en_code(str1, char='utf-8')` | `str`：URL 编码（注：内部实现为 `urllib.parse.quote(str1, char)`，`char` 被当作 `safe` 参数传入；若需严格对所有特殊字符编码，建议直接用标准库 `urllib.parse.quote(str1, safe='')`） |
| `import a8499646584401379328.tools.Tool as tools_t` | `close_win(title)` / `sp_list_dics(list1, key, sp)` / `open_url_get_header(url)` | 关闭匹配标题窗口 / 拼接字典列为带单引号字符串 / GET 获取响应头与正文 |
| `import a8499646584401379328.rsa_util as tools_rsa` | `decrypt(data='')` | `str`：解密信鸽平台内置 RSA 密文 |
| `import a8499646584401379328.change_chrome as tools_chrome` | `Chrome(k_dir, k_name)` | `bool`：读取 `k_dir` 下 `k_name.lnk`（`k_name` 不带 `.lnk`）启动参数，关闭现有 Chrome 并拉起对应多用户配置 |
| `import a8499646584401379328.change_chrome as tools_chrome` | `handle_download_box(path='', s='save', timeout=5, wait_time=30)` | `None`：用 `pywinauto` 操作「另存为」窗口（`s='save'` 保存并等待文件，`s='cancel'` 取消）；新开发下载优先用 `page.httpsend(..., filename=...)` 替代 |

---

### 2.2 `a8509353705923231744` —— 纵道基础流程指令集（业务骨架核心）

定位：参数初始化、三级幂等与消息上报、目录与文件名生成、Excel 溯源补列、多后端数据入库（观远 BI / MySQL / PostgreSQL / 云雀 ERP / 邮件）与浏览器内 `fetch` 请求。

#### A. 参数、幂等、目录与辅助工具
| 精确导入语句 | 函数签名 | 返回值与关键参数说明 |
| :--- | :--- | :--- |
| `from a8509353705923231744.param_module import paramItal` | `paramItal(glv, param, _log='是')` | `dict`：主入口 `main.py` 专用，解析后台参数并原地填充 `GLV_Z` |
| `from a8509353705923231744.param_module import get_flow_cfg` | `get_flow_cfg(glvc={}, account='', flow_key='', default=None)` | `Any`：读取指定 `account` 的 `config[flow_key]` 子配置；若 `_glv_账号列表` 不存在可能返回 `None`，调用端宜写 `cfg = get_flow_cfg(...) or {}` |
| `from a8509353705923231744.message_module import deter_exe_msg` | `deter_exe_msg(glv, sign, uni_ident='否', sub_flow_jg='否')` | `bool`：**`True` = 已执行过（应跳过）**，`False` = 未执行；按日循环时 `sign` 含当日日期且传 `uni_ident='是'` |
| `from a8509353705923231744.message_module import dete_exec_msg_sub` | `dete_exec_msg_sub(app_process, shop_sign, curr_process, glvc, j_status='等于')` | `dict`: `{'zd_opt_result': bool, 'zd_opt_key': curr_process}`；**`zd_opt_result == False` 表示需要执行**（`j_status` 支持 `'等于'` 精确逗号分割匹配或 `'包含'`） |
| `from a8509353705923231744.message_module import save_msg` | `save_msg(glv, content='', send='是', store='否', state='成功', sign='示例旗舰店', data_cnt=0, data_tms=0)` | `bool`：写执行成功幂等记录时传 `store='是', send='否', state='成功', sign=execute_tag` |
| `from a8509353705923231744.create_folder import folder_create` | `folder_create(directory, date, data_platform, data_module, shop_sign=None)` | `str`：自动创建并返回 `{directory}\{YYYY}\{YYYY-MM}\{data_platform}\{data_module}[\{shop_sign}]`（注意参数顺序 `date` 在第 2 位） |
| `from a8509353705923231744.tool.Tools import get_file_name` | `get_file_name(start_date, end_date, file_name)` | `str`：将起止日期去除 `-` 后前置拼接为 `{YYYYMMDD}-{YYYYMMDD}-{file_name}` |
| `from a8509353705923231744.tools_module import generate_date_data_dwm` | `generate_date_data_dwm(day_type='day', stat_date='2025-01-01')` | `tuple[str, str]`：按 `'day'` / `'recent7'` / `'recent30'` / `'week'` / `'month'` 返回 `(start_date, end_date)`（注：不支持影刀侧的 `'scope'` 模式，若源流程传 `'scope'` 直接取入参 `(start_date, end_date)`） |
| `from a8509353705923231744.tools_module import judg_data_is_back` | `judg_data_is_back(glv_c=None, start_date='2026-01-01')` | `tuple[bool, str]`：判断当前是否为 `'back'` 补数周期 |
| `from a8509353705923231744.tools_module import judg_yesterday_data_update` | `judg_yesterday_data_update(file_path='', col_name='', judg_date='', end_date='')` | `bool`：校验下载的 Excel 指定日期列是否已更新包含目标日期数据 |
| `from a8509353705923231744.tools_module import get_email_verify_code` | `get_email_verify_code(type='163邮箱', email='', auth='', title='', num=5, tsd=600, front_str='', after_str='', code_pattern=None)` | `list[str]`：通过 IMAP（支持 `'163邮箱'` / `'腾讯邮箱'` / `'阿里邮箱'`）拉取最近 `tsd` 秒内邮件并提取验证码列表 |
| `from a8509353705923231744.tools_module import get_storage_cfg` | `get_storage_cfg(glvc={}, flow_key='')` | `dict`：安全读取 `glvc.get('_glv_otherData', {}).get(flow_key, {})` |

#### B. Excel 处理、数据入库、页面上下文 HTTP 与数据库直连
| 精确导入语句 | 函数签名 | 返回值与关键参数说明 |
| :--- | :--- | :--- |
| `from a8509353705923231744.excel_module import add_excel_col` | `add_excel_col(file_path, add_col, glv, flow_key='', str_col=[], sheet_name='', excel_head_row=1, del_excel_before=0, del_excel_after=0, is_timestamp='否', time_year_no=4, open_pwd='', end_excel=False)` | `tuple[int, list]` \| `None`：返回 `(zd_row_count, zd_gauge_data)`；`add_col` 中 `'RPA日期'` **必加前导英文单引号 `"'"`**；`str_col` 可指定需加前导 `'` 防长数字精度丢失的列名列表 |
| `from a8509353705923231744.excel_module import excel_save, excel_repeat_col, cut_excel, end_excel` | `excel_save(s_file_path, suffix='xlsx', text=[])`<br/>`excel_repeat_col(file_path, re_col_name='', def_str='', fir_solve='否', excel_head_row=1, sheet_name='')`<br/>`cut_excel(table_path, sheet_list)`<br/>`end_excel()` | `excel_save` 将 CSV/XLS 另存为 `.xlsx` 并返回 `(folder, filename)`；`excel_repeat_col` 为重名表头加 `_1/_2` 后缀；`cut_excel` 按页签拆分文件；`end_excel` 强杀残留 Excel/WPS 进程 |
| `from a8509353705923231744.data_module import data_storage` | `data_storage(glv=None, ep_token='', file_path='', file_ident='', field_ver='跳过', split_table='否', replace_char=['*', "'", '$', '\\'], table_row_sum=0, table_head_data=[], plat_name='', shop_name='', mustKey='RPA日期')` | `dict` \| `None`：成功返回 `{'authToken': ..., 'data_tms': ..., 'data_cnt': ...}`（空表或文件缺失时返回 `None`）；**务必保持 `field_ver='跳过'`**，`file_ident` 固定传 `f'{flow_name}_unique'` |
| `from a8509353705923231744.http_module import opt_send_get, opt_send_post` | `opt_send_get(url, header={})`<br/>`opt_send_post(url='url1', body={}, header={'Content-Type': 'application/json'})` | `str`：通过 `page.executescriptV3` 在当前活动浏览器页面内执行 `fetch(..., {credentials: 'include'})`，适合带前端环境绑定或复杂同源 Cookie 的接口调用 |
| `import a8509353705923231744.mysql_module as mysql_mod` | `mysql_init(ip, port, account, password, db, plugin='mysql_native_password')` / `mysql_init_cfg(cfg)` / `mysql_init_glv(glv)` / `mysql_query(cnx, sql)` / `mysql_execute(cnx, sql)` / `mysql_close(cnx)` | MySQL 直连查询与执行封装（`mysql_init_glv` 直接读取 `GLV_Z['_glv_数据存储']['database']`） |
| `import a8509353705923231744.pgsql_module as pgsql_mod` | `init(host, port, user, password, database, target='')` / `init_glv(glv={})` / `query(cnx, sql)` / `execute(cnx, sql)` / `close(cnx)` | PostgreSQL 直连封装（注意 `init` / `init_glv` 连接失败时返回 `None` 而非直接抛错，调用后需判空 `if cnx is None: raise ...`） |

---

### 2.3 `a8509782927837839360` —— 纵道登录扩展指令集（含返回值差异对照）

定位：各大电商平台与 ERP 后台登录与退出。**特别注意：不同平台登录函数的返回值类型存在 `tuple`（二元组 / 三元组）与 `dict` 的客观差异，且部分函数真实源码返回值与 `_config.json` 描述文本不一致，调用时必须以下表核实后的源码真实返回形态为准！**

#### 各平台登录入口精确签名与真实返回形态表

| 平台 | 模块与导入函数 | 核实后的精确函数签名 | **源码真实返回形态（重点）** |
| :--- | :--- | :--- | :--- |
| **聚水潭 ERP** | `from a8509782927837839360.jst_login import jst_service_login` | `jst_service_login(account='act', password='pwd', single='否')` | **二元 `tuple`**：`(zd_login_result: bool, login_page)` |
| **淘宝商家后台** | `from a8509782927837839360.tb_Series_Login import tb_login` | `tb_login(account, password)` | **二元 `tuple`**：`(zd_login_result: bool, login_page)`<br/>*(注：`_config.json` 误写为 dict，源码实为二元 tuple)* |
| **阿里妈妈** | `from a8509782927837839360.tb_Series_Login import almm_login` | `almm_login(account, password)` | **`dict`**：`{'zd_login_result': bool, 'page': login_page}` |
| **京东商家后台** | `import a8509782927837839360.jd_login as jd_login` | `jd_login.login(account, password, tj_act, tj_pwd, is_single='否', *, chrome_user='否', chrome_dir='', chrome_fast_name='', shop_num='')` | **二元 `tuple`**：`(zd_login_result: bool, login_page)` |
| **拼多多商家后台** | `from a8509782927837839360.pdd_service_login import service_login` | `service_login(account='', password='', chrome_user='是', chrome_dir='', chrome_fast_name='', phone='', code_cfg={}, is_single='是')` | **二元 `tuple`**：`(zd_login_result: bool, page)`<br/>*(注：`_config.json` 误写为 dict，源码实为二元 tuple)* |
| **抖音电商罗盘** | `from a8509782927837839360.dy_Series_Login import dy_fxg_login` | `dy_fxg_login(account='act', password='pwd', single='否', TJ_act='', TJ_pwd='', code_path='', email='', auth='', chrome_user='否', chrome_dir='', chrome_fast_name='')` | **三元 `tuple`**：`(zd_login_result: bool, login_page, zd_err_msg: str)` |
| **巨量百应达人** | `from a8509782927837839360.dy_Series_Login import dy_dr_login, dy_dr_login_by_shortcut` | `dy_dr_login(account='act', single='否', email='', auth='', front_str='', after_str='', email_type='163邮箱')`<br/>`dy_dr_login_by_shortcut(chrome_dir, shortcut_name)` | **三元 `tuple`**：`(zd_login_result: bool, login_page, zd_err_msg: str)` |
| **巨量引擎 / 抖音超市 / 飞瓜** | `from a8509782927837839360.dy_Series_Login import dy_yq_login, dy_supermarket_login, dy_fg_login` | `dy_yq_login(account, password, TJ_act, TJ_pwd, code_path)`<br/>`dy_supermarket_login(account, password, TJ_act, TJ_pwd, code_path)`<br/>`dy_fg_login(account, password, TJ_act, TJ_pwd, code_path)` | **`dict`**：`{'zd_login_result': bool, 'page': login_page}`<br/>*(注：`dy_yq_login` / `dy_supermarket_login` 异常早退分支可能直接返回 `False`)* |
| **小红书千帆 / 蒲公英 / 聚光** | `from a8509782927837839360.xhs_Login import xhs_ark_login, xhs_ark_login_by_phone, xhs_ark_login_by_shortcut, xhs_pgy_login, xhs_ad_login` | `xhs_ark_login(account, password)`<br/>`xhs_ark_login_by_phone(account, email='', auth='', front_str='', after_str='', email_type='163邮箱')`<br/>`xhs_ark_login_by_shortcut(chrome_dir, shortcut_name)`<br/>`xhs_pgy_login(account, password)`<br/>`xhs_ad_login(account, password)` | **`dict`**：`{'zd_login_result': bool, 'page': login_page, ...}`<br/>*(另有店铺切换辅助：`xhs_ark_switch_shop(shop_text) -> bool`)* |
| **有赞商家后台** | `from a8509782927837839360.yz_login import youzhan_login` | `youzhan_login(account, password, yz_act, yz_pwd, yz_path, is_single_shop)` | **`dict`**：`{'zd_login_result': bool, 'page': page}`<br/>*(注意：`is_single_shop` 无默认值，必须显式传 `'是'` 或 `'否'`)* |
| **唯品会供应商** | `from a8509782927837839360.wph_login import wph_supplier_login` | `wph_supplier_login(account, password, tj_act, tj_pwd)` | **二元 `tuple`**：`(zd_login_result: bool, page)` |
| **快手小店** | `from a8509782927837839360.ks_login import ks_login, ks_switch_shop` | `ks_login(account, password, account_type='我是店主', login_shop='全部', retry_times=3, slider_handler=None)` | **`dict`**：`{'zd_login_result': bool, 'page': page, 'message': str}`<br/>*(另有子店切换：`ks_switch_shop(page, shop_name, email, auth, ...) -> bool`)* |
| **慧策-慧经营（旺店通）** | `from a8509782927837839360.hc_login import hc_service_login` | `hc_service_login(m_account, account, password)` | **二元 `tuple`**：`(zd_login_result: bool, page)` |
| **云雀 ERP** | `from a8509782927837839360.lark_erp_login import lark_login` | `lark_login(account, password)` | **`dict` \| `None`**：`{'login_status': bool, 'web_page': web_page, 'web_cookie': str}`（键名与其他模块不同！） |
| **通用退出登录** | `from a8509782927837839360.cookies_OutLogin import quit_login` | `quit_login()` | `None`：清除当前活动页全部 Cookie 并连续 `reload` 两次 |

> **安全警示**：`a8509782927837839360/cmm&cqq_login.py` 文件名含特殊字符 `&`，且其源码在模块顶层存在未受 `if __name__ == '__main__':` 保护的直接调用，切勿盲目 `import`。

#### 登录返回值通用归一化辅助写法（供初始化新应用 `main.py` 使用）
当在全新应用的 `main.py` 中对接上述返回形态各异的登录函数时，可使用以下兼容解包逻辑：

```python
def _unpack_login_result(raw_res):
    """兼容 tuple(2/3) 与 dict 形态的登录返回值，统一返回 (ok: bool, page, err_msg: str)。"""
    if isinstance(raw_res, dict):
        ok = bool(raw_res.get('zd_login_result', raw_res.get('login_status', False)))
        page = raw_res.get('page', raw_res.get('web_page'))
        return ok, page, str(raw_res.get('message', ''))
    if isinstance(raw_res, tuple):
        if len(raw_res) >= 3:
            return bool(raw_res[0]), raw_res[1], str(raw_res[2] or '')
        if len(raw_res) == 2:
            return bool(raw_res[0]), raw_res[1], ''
    return bool(raw_res), None, ''
```
