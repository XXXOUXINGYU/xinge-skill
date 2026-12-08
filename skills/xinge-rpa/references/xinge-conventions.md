# 信鸽 RPA 工程架构与编码质量规范 (`xinge-conventions.md` · v2.0)

本手册基于多套真实信鸽生产工程核实提炼，面向任意业务平台定义信鸽（Xinge / `zbot`）RPA 的底层运行原理、**单函数从上至下顺序可读积木风格**、动态入口签名与既有工具复用机制、`GLV_Z` 与幂等入库契约，以及加签留空 `# TODO` 搭框架交付红线。

---

## 1. 信鸽运行时机制与模块加载原理

### 1.1 原生命令行启动协议
信鸽客户端执行机器人应用时，本质是在应用根目录下启动标准 Python 3.10 进程：

```powershell
python main.py "<param_json>" "<executeId>"
```

- `sys.argv[1]`：信鸽后台下发的 JSON 字符串 `{"params": [{"value": "<参数体或混淆串>"}]}`，由 `paramItal(glv=GLV_Z, param=data)` 解码并向信鸽后台接口 `{loginUrl}robot/getParamByKey` 拉取完整运行配置。
- `sys.argv[2]`：本次任务运行实例 ID（`executeId`），由 `global_data.config(sys.argv)` 初始化本地日志 `./logs/zd-{executeId}-info.log`。

### 1.2 `sys.path[0]` 天然模块发现机制
- Python 启动 `main.py` 时自动将**应用根目录挂载至 `sys.path[0]`**。因此在根目录下新建任何 `.py` 文件，无需注册额外的清单文件，天然即可独立运行单测或被 `start_execute.py` 直接 `import`。
- **IDE 刷新提醒**：AI 在磁盘落盘新 `.py` 文件后，必须在交付卡片中提醒开发者**在信鸽 IDE 刷新文件树**，确保客户端感知新增文件并在发布时同步上传至云端。

### 1.3 浏览器登录态共享机制
- `zbot.zweb.zweb` 通过**本地 Socket 与 Chrome 信鸽扩展插件通信**（非 Selenium/Playwright）。
- `main.py` 调用登录指令集完成平台登录后保留活动页签；后续各业务子流程调用 `page = web.get_current_page()` 即可无缝接管当前已登录页面，直接读取 Cookie、执行页面 JS 或调用 `page.httpsend` / `page.downlaod` 发起同源会话请求与下载。

---

## 2. 四层工程结构、命名前缀与本地工具模块规范

### 2.1 标准目录拓扑

```text
<信鸽应用根目录>/                           # 例：95/、35/、42/、99/、124/、11/
├── _tools.json                             # 声明依赖的公共指令集 ID 与版本清单
├── main.py                                 # [第 1 层：主入口] 解析参数 → 遍历账号/子店 → 登录 → 调 start_execute
├── global_data.py                          # [第 2 层：全局配置] 初始化日志 + 下载根目录 _glv_directory 与重试次数 _glv_retry
├── start_execute.py                        # [第 3 层：分发与重试] 按应用流程配置逐个调度业务子流程 + 整体异常重试
├── <prefix>_<flow_semantic>.py             # [第 4 层：业务子流程] 单函数 start(...) 从上至下顺序直写业务取数闭环
├── [可选既有本地工具模块]                  # 如 dy_sign.py、douyin_utils.py、jzt_http.py、taobao_utils/（只读复用）
└── a<19位数字>/                            # 顶层企业公共指令集（按工程实际引入，只读调用，严禁导入嵌套 a*.a* 或修改包内文件）
```

### 2.2 子流程命名前缀跟随原则
落盘新子流程前，先运行 `inspect_xinge_env.py` 探查目标目录既有业务 `.py` 的前缀并严格跟随：

| 平台 / 既有工程风格 | 既有前缀实证 | 命名示例 |
| :--- | :--- | :--- |
| 聚水潭 ERP（单据 vs 报表） | `p_`（单据）/ `r_`（报表） | `p_sales_order.py`、`r_express_freight.py` |
| 淘宝生意参谋 | `sycm_` | `sycm_goods_product_ranking_day.py`、`sycm_trade_constitute.py` |
| 淘宝商家后台 | `taobao_`（或 `mail_`） | `taobao_finance_daily_bill.py`、`taobao_sold_orders.py` |
| 抖音抖店 | `dy_` | `dy_settlement_detail.py`、`dy_comment_bad.py` |
| 抖音电商罗盘 | `p_compass_` / `compass_` | `p_compass_product_dwn.py` |
| 京东京准通 | `jzt_` | `jzt_finance.py`、`jzt_trade_summary.py` |

### 2.3 临时文件后缀与 `start_execute.py` 禁改红线
1. **已指定具体目标 `.py` 路径**：直接写入该文件。
2. **仅提供目标信鸽应用目录**：在顶层新建 `<应用前缀>_<英文语义>_migration_temp.py`（影刀迁移）或 `<应用前缀>_<英文语义>_create_temp.py`（全新开发），首行三引号 docstring 写明原中文流程名（流程 KEY）。
3. **严禁自动修改 `start_execute.py`**：由开发者独立单测通过、手动去掉 `_migration_temp` / `_create_temp` 后缀后，按交付卡片第二段代码片段自行挂载至 `start_execute.py`，再用 `/xinge-check` 验收。

### 2.4 本地既有工具 / 加签模块灵活复用（严禁擅自新建 `*_utils.py`）
- **有则灵活复用**：当 `inspect_xinge_env.py` 识别出目标目录已存在现成的辅助或加签模块时（例如抖店工程的 `dy_sign.py`、`douyin_utils.py`，京准通的 `jzt_http.py`、`jzt_export.py`，淘宝商家后台的 `taobao_utils/`，小红书的 `xhs_utils.py` 等），若其中已有契合当前业务的会话请求、动态签名（如 `get_a_bogus` / `get_x_bogus` / `mtop_request`）、CSRF 提取或补列入库封装，**应直接 `import` 灵活调用**，保持同工程实现口径一致。
- **无则严禁新建 `*_utils.py` 与 `tests/`**：若目标目录没有此类工具模块，AI **绝对禁止擅自新建 `*_utils.py`** 拆分业务代码；同时**严禁在信鸽应用目录内自动创建或新增 `tests/` 离线 mock 单元测试目录/文件**（即便目录内历史残留 `tests/` 也绝不跟风新建 `test_*.py`，避免冗余文件污染信鸽云端同步）。
- **唯一例外（影刀既有大型加签/加密算法模块独立迁出）**：在 `/xinge-migration` 场景下，若源影刀工程本身自带**百行以上独立的平台加签/加密算法模块**（如 `xhs_sign.py`、`dy_sign.py`），不应强行拍平塞进单个业务子流程内，可在 Plan 确认单中明确列明并经用户确认后，作为独立共享模块一并迁移至目标应用根目录供全应用复用。

---

## 3. v2.0 核心代码风格：单函数 `def start(...)` 从上至下顺序可读积木风

> **核心设计哲学**：RPA 业务子流程面对的是一线 RPA 工程师对照业务步骤与影刀可视化积木的联调与排障。**严禁套用后端微服务“拆十几个碎片私有函数 + 顶部堆满全局常量”的过度工程化模板！**保障逻辑零跳转、一眼从头读到尾、无 Bug 是第一优先级。

### 3.1 四条强制代码组织准则
1. **顶层极简准则**：
   - 文件顶部除首行中文流程名 docstring 与必要的 `import` 外，通常**仅保留一行 `web = zweb()`**。
   - **禁止在模块顶层抽离一堆单次使用的全局常量**（如 `FLOW_NAME`、`REFERER`、`EXPORT_URL`、`DATA_MODULE`、`MAX_DAYS`、`USER_AGENT` 等）——URL、请求头 `headers`、查询字典直接在使用它们的业务步骤处就近定义，上下文一目了然！
   - 唯一例外：多分支 URL 映射字典（如 4 类构成报表 URL 字典）或 30~130+ 列的超长静态 `RPT_CONFIG` 列定义 schema，可置于顶层或循环外以免撑乱主循环缩进。
   - **顶层安全铁律**：除 `web = zweb()` 外，**严禁在模块顶层编写任何未受 `if __name__ == '__main__':` 保护的业务执行调用**（如顶层裸调 `start(...)` 或 `login(...)`），防止 `start_execute.py` 在 `import` 时直接触发运行事故。
2. **单函数 `def start(...)` 从上至下顺序直写**：
   - **废除拆分为 `_fetch_tokens()`、`_query_count()`、`_submit_export()`、`_poll_task()`、`_download()`、`_ensure_excel()` 等单次 `_xxx()` 下划线私有函数的做法！**
   - 所有步骤统一在**单个主入口函数 `def start(...)` 内从上到下按时间顺序直写**。单函数 **100~300 行完全正常且积极鼓励**。
   - 使用 `# 1. 获取已登录页面并跳转`、`# 2. 创建下载目录与计算日期差`、`# 3. 按日循环与幂等判断`、`# 4. 触发导出并轮询下载`、`# 5. 表格新增列`、`# 6. 数据存储与保存执行消息` 等顺序编号中文注释，与影刀积木步骤 1:1 对应。
3. **同包辅助子流程拍平内联规则（选项 A 已锁定）**：
   - 当影刀源流程调用了同应用内的辅助子流程（如抖店 `process89` 调用一次 `process90` 补充评价图片，或聚水潭流程调用一次 `process10` 轮询导出列表）且该子流程在当前文件中**仅被调用 1 次**时，**必须按实际执行顺序将其逻辑直接拍平内联进 `start()` 对应的步骤位置**！
   - **仅当同一多步复杂逻辑块在同一个文件内的不同分支被重复调用 `>= 2` 次时**，才允许在同文件内提取一个局部辅助函数（静态校验器 `validate_xinge_flow.py` 对新生成文件中定义过多单次调用 `_xxx` 私有函数会发出风格 `[WARN]`）。
4. **简洁直白原则与反面教材警示（严禁效仿）**：
   - 严禁写出“主函数 `start()` 只有 10 行，底下拖着 7~8 个仅调用 1 次的 `_split_date_ranges`、`_build_export_url`、`_export_segment` 碎片函数”的过度拆分代码；
   - **克制过度防御性编程（拒绝学院派类型体操）**：聚焦业务主线，保持与目标工程既有兄弟流程一致的清爽直白风格；**严禁堆砌大段 `isinstance(..., bool)` 入口/字段类型校验**，**严禁下载 `.xlsx` 后手写 `zipfile` 拆包校验内部 XML**（下载完成后检查文件存在且大小 `> 0` 即可）；
   - **严禁擅自加戏与返回 `None`**：业务入口 `def start(...)` 必须统一返回明确布尔值 `True` / `False`（**严禁返回 `None`**，避免与 `start_execute.py` 的 `result == True` 契约冲突）；影刀迁移时严禁未经确认擅自添加原流程没有的“空表跳过不入库”等额外业务拦截；`page.goto(...)` 切换业务页面后保留必要缓冲等待（如 `time.sleep(3)`）再读 Cookie 或发请求。

### 3.2 动态入口签名与日志风格对齐

不同平台的信鸽工程在 `start_execute.py` 中向子流程传递的上下文参数不同。**严禁盲目写死固定 5 参数**，必须根据 `inspect_xinge_env.py` 探测到的 `start_execute.py` 调度代码与同目录兄弟流程动态对齐：

| 工程类型 / 代表项目 | 主控实际调用的主入口签名（实证） | 说明 |
| :--- | :--- | :--- |
| **标准 5 参数**（聚水潭 `95` / 生意参谋 `35` / **空白新项目默认**） | `def start(start_date, end_date, account, shop_name, flow_name):` | 无 `start_execute.py` 的全新空白目录默认采用此标准 5 参数签名 |
| **抖店 7 参数**（抖音抖店 `99`） | `def start(start_date, end_date, account, shop_name, shop_id, flow_name, cfg_data=None):` | 增加抖店 `shop_id` 与当前账号配置字典 `cfg_data` |
| **淘宝商家 7 参数**（淘宝商家后台 `124`） | `def start(start_date='', end_date='', account='', shop_name='', flow_name='', p_config=None, shop_num=''):` | `start_execute.py` 采用关键字传参，含 `p_config` 与商家编码 `shop_num` |
| **电商罗盘 9 参数**（抖音电商罗盘 `42`） | `def start(start_date, end_date, account, shop_name, shop_id, flow_name, sell_type, content_type, cfg_data):` | 外层按售卖类型（全部/自营/合作）× 载体（全部/直播/短视频/商品卡/图文）分发 |
| **京准通会话复用入口**（京东京准通 `11`） | `def collect(session, domain, is_main, pin, flow_key, report, start_date, end_date, shop_name, shop_num, config):` | 主控统一初始化 `requests.Session` 与子账号 `pin` 后调用 `collect(...)` |

#### 日志 API 对齐原则
信鸽生产代码并存两种原生日志接口，单文件内保持统一即可：
1. **跟随既有工程**：若同目录兄弟流程使用 `from zbot.by import GLV_LOG` → `GLV_LOG.p().info(...)` / `GLV_LOG.p().warn(...)` / `GLV_LOG.p().error(...)`，或使用 `import zbot.log` → `zbot.log.info(...)` / `zbot.log.warning(...)` / `zbot.log.error(...)`，直接跟随既有风格。
2. **空白新项目默认**：统一使用 `import zbot.log`（`zbot.log.info/warning/error`）。
3. **日志瘦身**：严禁打印数十 KB 的百列 `rpt_config` 或完整业务明细报文，仅打印执行标识、单量、`task_id`、轮询进度与状态摘要。

### 3.3 标杆单函数顺序直写范式（脱敏实证版）

```python
'''
生意参谋-新版-商品排行-日
'''
import os
import time
import zbot.date
import zbot.log
from zbot.zweb import zweb
from zbot.by import GLV_Z, DateOptType, DateOptMode
from a8509353705923231744.tool.Tools import get_file_name
from a8509353705923231744.data_module import data_storage
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.tools_module import judg_yesterday_data_update
from a8509353705923231744.message_module import save_msg, deter_exe_msg

web = zweb()


def start(start_date, end_date, account, shop_name, flow_name):
    _zd_flow_result = True
    # 1. 获取当前已登录网页并跳转至目标业务页激活同源会话
    page = web.get_current_page()
    page.goto('https://sycm.taobao.com/cc/item_rank')
    time.sleep(5)

    # 2. 创建标准归档文件夹并计算分天循环次数
    zd_directory = folder_create(
        directory=GLV_Z['_glv_directory'],
        date=end_date,
        data_platform='生意参谋',
        data_module='商品',
    )
    days = zbot.date.opt_difference_date(start_date, end_date)

    # 3. 按天顺序循环执行（闭区间 days + 1）
    for lp_day in range(days + 1):
        tem_date = zbot.date.opt_increment_datetime(
            date_str=start_date, duration=lp_day, type=DateOptType.ADD, mode=DateOptMode.DAY
        )
        # 3.1 幂等判断（True 表示已执行过，直接跳过）
        execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'
        if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是') == True:
            zbot.log.info(f'{execute_tag}，已执行过，跳过')
            continue

        # 3.2 生成标准文件名并借用浏览器同源会话下载（注意原生方法名拼写为 downlaod）
        zbot.log.info(f'{execute_tag}，开始执行下载')
        zd_file_name = get_file_name(
            start_date=tem_date,
            end_date=tem_date,
            file_name=f'生意参谋-{flow_name}-{shop_name}.xlsx',
        )
        download_url = (
            f'https://sycm.taobao.com/cc/item/view/excel/top.json'
            f'?dateRange={tem_date}%7C{tem_date}&dateType=day&pageSize=100&page=1'
        )
        page.downlaod(url=download_url, path=zd_directory, file_name=zd_file_name)
        time.sleep(3)
        file_path = os.path.join(zd_directory, zd_file_name)
        if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
            raise ValueError(f'{execute_tag}，下载文件不存在或为空：{file_path}')

        # 3.3 Excel 追加标准溯源列（RPA日期必须带前导英文单引号 "'"）
        add_col = {'RPA日期': "'" + tem_date, '店铺名': shop_name, 'RPA账号': account}
        zd_row_count, zd_gauge_data = add_excel_col(
            file_path=file_path, add_col=add_col, glv=GLV_Z, del_excel_before=4
        )

        # 3.4 校验昨日数据是否已更新
        if judg_yesterday_data_update(file_path=file_path, col_name='统计日期', judg_date=tem_date, end_date=end_date) == False:
            zbot.log.warning(f'{flow_name}，{tem_date} 平台数据尚未更新，跳过入库')
            _zd_flow_result = False
            continue

        # 3.5 数据入库并回写成功执行记录
        data_storage(
            glv=GLV_Z,
            file_path=file_path,
            file_ident=f'{flow_name}_unique',
            table_row_sum=zd_row_count,
            table_head_data=zd_gauge_data,
        )
        save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)

    return _zd_flow_result


### 测试
if __name__ == '__main__':
    # import global_data
    # from a8509353705923231744.param_module import paramItal
    # global_data.config()
    # data = "BASE65:<替换为信鸽后台调试参数>"
    # paramItal(glv=GLV_Z, param=data)
    # start('2026-01-01', '2026-01-01', 'demo_account', '示例旗舰店', '新版_商品排行_日')
    pass
```

---

## 4. 全局状态 `GLV_Z`、幂等、补列与入库契约

### 4.1 `GLV_Z` 全局字典核心字段表
`GLV_Z`（`from zbot.by import GLV_Z`，或从已导入它的 `from global_data import GLV_Z` 获取同一引用）主要由 `param_module.paramItal` 与 `global_data.config` 填充：

| 键名 | 写入来源 | 数据类型 / 示例 | 核心用途与缺失影响 |
| :--- | :--- | :--- | :--- |
| `_glv_执行周期` | `paramJSON.runing` | `'day'` \| `'week'` \| `'month'` \| `'days'` \| `'back'` | 控制日期计算与补数分支（`'back'` 为历史补数） |
| `_glv_账号列表` | `paramJSON.acts` | `[{account, password, config, shopName, shopNum, dataRange, ...}]` | `main.py` 账号循环源；`account['config']` 为**嵌套 JSON 字符串** |
| `_glv_数据存储` | `paramJSON.storage` | `{way: 1\|2, database: {...}, email: {...}, mode: 0\|1\|2}` | `data_storage` 入库分流配置（`mode=2` 为先清洗 delete 后 insert） |
| `_glv_执行唯一标识` | `paramJSON.unique` | `str`（缺省 `''`） | 同批次 `run_unique` 追踪标识 |
| `_glv_消息列表` | `paramJSON.send` | `[{type: 0\|1\|2, url, key}]` | 企微(0) / 钉钉(1) / 飞书(2) 告警群机器人列表 |
| `_glv_backFlowName` | `paramJSON.flowName` | `str` | `back` 补数周期指定的目标流程 KEY |
| `_glv_backStartDate` / `_glv_backEndDate` | `paramJSON.startDate` / `endDate` | `'YYYY-MM-DD'` | `back` 补数起止日期 |
| `_glv_开始日期` / `_glv_结束日期` | `paramInital_date` 计算 | `'YYYY-MM-DD'` | 当前周期基准起止日期 |
| `_glv_日期对象` | `paramInital_date` 计算 | `list[list[str]]` | `day` 周期下按 `checkDay` 生成的倒序逐日列表 |
| `_glv_E_开始日期` / `_glv_E_结束日期` | `paramInital_date` 计算 | `'YYYY-MM-DD'` | **`start_execute.py` 实际传给各子流程的业务起止日期** |
| `_glv_robotId` | `paramJSON.info.robotId` | `str` / `int` | **幂等核心主键**：缺失时 `deter_exe_msg` 恒返回 `False`（幂等失效） |
| `_glv_templateId` / `_glv_connectorId` | `paramJSON.info.*` | `str` / `int` | 日志去重与数据库建表固定注入列维度 |
| `_glv_loginUrl` / `_glv_loginAct` / `_glv_loginPwd` | `paramJSON.info.*` | `str`（如 `https://example.com/api/`） | 信鸽后台日志与配置 API 鉴权信息 |
| `_glv_checkDay` | `paramJSON.info.checkDay` | `int` / `str` | `day` 周期自动向前滚动回补检查的天数 |
| `_glv_rowNum` | `paramJSON.info.rowNum` | `int`（通常为 `1`） | `data_storage` 读取 Excel 表头的行号 |
| `_glv_otherData` | `paramJSON.info.otherData` | `dict` | **入库核心配置**：各流程数据库表映射、表头替换规则及观远 BI `dsId` |
| `_glv_directory` | `global_data.config` | `str`（默认 `r'C:\RPA下载'`） | 本地文件下载根目录 |
| `_glv_retry` | `global_data.config` | `int`（默认 `2`） | `start_execute.py` 整体异常重试次数 |

### 4.2 三级幂等闭环契约（切勿颠倒布尔语义）

| 层级 | 所在位置 | 判定函数与返回值语义 | 成功后回写 `save_msg` 规范 |
| :--- | :--- | :--- | :--- |
| **1. 账号级** | `main.py` | `deter_exe_msg(glv=GLV_Z, sign=p_account)`<br/>• **`True` = 已执行过 → 跳过** | `save_msg(glv=GLV_Z, sign=p_account, state='成功', send='否', store='是', content='操作成功')` |
| **2. 流程调度级** | `start_execute.py` | `res = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='<流程KEY>')`<br/>• **`res['zd_opt_result'] == False` = 需要执行**<br/>• `True` = 未配置或已执行 → 跳过 | 当子流程返回 `True` 时：<br/>`save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')` |
| **3. 细粒度级** | 业务子流程 `start()` 内 | `deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是'\|'否')`<br/>• **`True` = 该日/该段已执行 → `continue` 跳过**<br/>• 按天/多维循环传 `uni_ident='是'`；按整段传 `uni_ident='否'` | 在 `add_excel_col` 与 `data_storage` 均完成后：<br/>`save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)` |

### 4.3 `add_excel_col` 补列单引号铁律与 `data_storage` 三处后台配置映射
1. **`'RPA日期'` 单引号铁律**：构造单日或日期类型的 `'RPA日期'` 列时，**必须携带前导英文单引号 `'`（即 `'RPA日期': "'" + target_date` 或 `f"'{target_date}"`）**，防止 Excel/WPS 将日期串自动转为数值序列号导致入库清洗失真（注：若既有工程特定多周期报表采用区间串如 `f"'{s_start}~{s_end}"`，同样建议带前导单引号并对齐兄弟流程列名如 `'店铺名'` / `'RPA账号'` / `'RPA店铺ID'`）。
2. **`data_storage(..., file_ident=f'{flow_name}_unique')` 串联的三处后台配置**（交付卡片第三段必提醒）：
   - 账号配置 `account['config']['应用流程']`：必须包含 `curr_process`（即 `flow_name`）；
   - 应用参数 `info.otherData["<flow_name>"]`（去掉 `_unique`）：MySQL / PostgreSQL 的 `表名称`、`字段对照表`、`店铺字段`、`索引字段`、`索引类型` 及 `mteReplace` / `mteChange`；
   - 应用参数 `info.otherData["<flow_name>_unique"]`：观远 BI 数据集 **`dsId`**（如 `"ds_example_000001"`；若未配置，观远入库分支仅打日志并静默跳过）。

---

## 5. 接口加签职责边界与代码质量加固清单

### 5.1 接口加签职责边界（无现成企业包不硬解，留空 `# TODO` 搭完整框架）
当目标接口涉及签名/加密参数时，AI 严格遵守以下职责边界：
1. **先查当前工程已装企业 `a*` 包与同目录既有本地模块**：通过 `inspect_xinge_env.py` 检查当前工程实际安装的 `a<19位数字>` 企业指令集或同目录已有模块中是否已有现成匹配的加签函数；若有，直接导入调用。
2. **企业包与本地模块均无现成加签方法时 —— 留空 `# TODO` 交回开发者，专注搭好子流程框架**：
   - **严禁 AI 自行尝试解决、试错绕过、逆向或编造加签算法，更严禁擅自退化为脆弱的纯网页元素点击 UI 自动化**！
   - 必须按单函数顺序积木风 100% 搭好完整的子流程代码框架（网页接管、建目录、日期循环、幂等判断、URL/Headers/Payload 拼装、轮询下载、Excel 补列、入库与消息保存、底部单测块），在签名变量处直接留空并显式标记：
     ```python
     # TODO: 请开发者在此补充加签逻辑
     sign_val = ''
     ```
   - 并在交付卡片第 ①、③ 段明确提示开发者在该 `# TODO` 处补充加签后即可直接单测联调。

### 5.2 五项基础质量加固红线
1. **`page.downlaod` 拼写防呆**：信鸽 `zweb` 页面下载方法原生拼写即为 **`page.downlaod`**（非 `download`），严禁拼错。
2. **显式 HTTP `timeout`**：凡使用 `requests.get/post/request/head`，必须显式传入 `timeout=30`（大文件下载 `timeout=120`）。
3. **临时 `web.open(...)` 强制 `try...finally: temp_page.close()`**：子流程内临时新开的标签页必须在 `finally` 中关闭；而 `web.get_current_page()` 主登录页归 `main.py` 托管，子流程内严禁关闭。
4. **异步导出精确 `task_id` 匹配 & 清除抓包硬编码**：严禁盲取导出列表首项 `datas[0]`；彻底清除抓包残留的写死 10~13 位时间戳（`ts___` / `_t` → `int(time.time() * 1000)`）和写死客户公司/店铺 ID（如 `owner_co_id=10000001` → 从 `ck.dic` 动态读取）。
5. **末尾固定全注释脱敏单测块**：每个子流程底部固定附带 `### 测试` + `if __name__ == '__main__':` 全注释调试入口 + `pass`，账号、店铺名与 `BASE65:` 一律使用安全脱敏占位符。

---

## 6. `start_execute.py` 标准挂载代码片段（自适应签名）

开发者单测通过并将 `*_temp.py` 重命名为正式模块 `<module>.py` 后，在 `start_execute.py` 顶部 `import <module>`，并在重试循环内粘贴与当前工程 `start_execute.py` 实参一致的调度块（以下以标准 5 参数 / 抖店 7 参数为例）：

```python
            # ================================= <序号>、<流程中文KEY> =================================
            result = dete_exec_msg_sub(
                glvc=GLV_Z,
                shop_sign=shop_unique_tag,
                app_process=app_process,
                curr_process='<流程中文KEY>',
            )
            zd_opt_key = result['zd_opt_key']
            if result['zd_opt_result'] == False:
                zbot.log.info(f'{account}-开始执行-{zd_opt_key}')
                # 注意：实参列表请严格对齐当前工程 start_execute.py 既有兄弟流程调用签名（如 5 参数 / 7 参数 / 9 参数）
                flow_ok = <module>.start(start_date, end_date, account, shop_name, zd_opt_key)
                if flow_ok == True:
                    save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
                else:
                    _zd_result = False
            else:
                zbot.log.info(f'{account}-未配置或已执行-{zd_opt_key}，当前跳过')
```
