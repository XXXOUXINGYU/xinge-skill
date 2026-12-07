# 信鸽 RPA 工程架构与编码质量规范 (`xinge-conventions.md`)

本手册定义自研信鸽（Xinge / `zbot`）RPA 项目的底层运行原理、目录拓扑、子流程接口契约、全局变量 `GLV_Z`、幂等与数据入库机制，以及代码交付质量红线。所有 `xinge-migration` 与 `xinge-create` 生成的业务代码均须严格遵循本规范。

---

## 1. 信鸽运行时机制与模块加载原理

### 1.1 原生命令行启动协议
信鸽客户端拉起机器人应用时，本质是在应用根目录下执行标准 Python 3.10 进程：

```powershell
python main.py "<param_json>" "<executeId>"
```

- `sys.argv[0]`：入口脚本 `main.py`。
- `sys.argv[1]`：信鸽后台下发的 JSON 字符串，外层结构为 `{"params": [{"value": "<参数体或混淆串>"}]}`，由 `paramItal(glv=GLV_Z, param=data)` 解码并向后台接口 `{loginUrl}robot/getParamByKey` 拉取完整配置。
- `sys.argv[2]`：本次任务运行实例 ID（`executeId`），由 `global_data.config(sys.argv)` 传给 `zbot.log.init_log(pm)`，生成 `./logs/zd-{executeId}-info.log` 日志文件。

### 1.2 `sys.path[0]` 天然模块发现机制
- Python 解释器执行 `python main.py` 时，会自动将 `main.py` 所在的**应用根目录置于 `sys.path[0]`**。
- 因此，在应用根目录下新建任何符合规范的 `.py` 文件（无需维护类似影刀 `package.json` 的流程注册表），天然即可直接通过 `python <flow>.py` 独立单测，或被同目录的 `start_execute.py` 直接 `import <flow>` 加载。
- **IDE 同步提醒**：AI 在本地磁盘创建新的 `.py` 文件后，必须在交付说明中提醒开发者**在信鸽 IDE 中刷新文件树**，确保客户端识别到新文件并在发版时将其一并上传至云端。

### 1.3 浏览器登录态共享机制
- `zbot.zweb.zweb` 并非基于 Selenium 或 Playwright，而是通过**本地 Socket 与 Chrome 浏览器信鸽插件通信**。
- `main.py` 调用登录指令集完成账号登录后保留浏览器活动标签页；后续各业务子流程只需调用 `web.get_current_page()`，即可直接接管已登录的活动页签，读取跨子域 Cookie 或借用浏览器上下文发起请求。

---

## 2. 四层工程目录结构与命名约定

### 2.1 标准四层目录拓扑

```text
<信鸽应用根目录>/                           # 例：95/
├── _tools.json                             # 声明依赖的公共指令集 ID 与版本信息
├── main.py                                 # [第 1 层：主入口] 解析后台参数 → 遍历账号 → 登录 → 调用 start_execute
├── global_data.py                          # [第 2 层：全局配置] 初始化日志 zbot.log.init_log + 下载根目录与重试次数
├── start_execute.py                        # [第 3 层：分发与重试] 按账号应用流程配置逐个调度子流程 + 整体异常重试
├── <prefix>_<flow_semantic>.py             # [第 4 层：业务子流程] 单文件自包含的取数、补列、入库与细粒度幂等实现
├── a8499646584401379328/                   # 顶层公共指令集①：纵道基础工具指令集（只读）
├── a8509353705923231744/                   # 顶层公共指令集②：纵道基础流程指令集（只读）
└── a8509782927837839360/                   # 顶层公共指令集③：纵道登录扩展指令集（只读）
```

> **公共指令集目录铁律**：`a8509353705923231744/` 与 `a8509782927837839360/` 内部可能自带其他 `a*` 的嵌套打包副本（如 `a8509353705923231744/a8499646584401379328/`）。业务代码**只允许 `import` 顶层 `a<19位数字>` 包路径**，严禁导入 `a*.a*` 嵌套路径，严禁修改任何 `a*` 目录内的文件（注意：`a*/_lib.py` 是平台 pip 依赖清单文本，并非合法 Python 模块）。

### 2.2 子流程命名前缀跟随原则
命名新子流程文件前，先通过 `inspect_xinge_env.py` 检查目标目录既有业务 `.py` 文件的前缀风格并保持一致：

| 场景 / 既有工程风格 | 推荐前缀 | 命名示例 |
| :--- | :--- | :--- |
| 聚水潭等 ERP 单据导出类 | `p_` | `p_sales_order.py`、`p_aftersale_order.py` |
| 聚水潭等 ERP 主题/分析报表类 | `r_` | `r_sales_theme.py`、`r_express_freight.py` |
| 淘宝生意参谋业务流程 | `sycm_` | `sycm_trade_constitute.py`、`sycm_goods_ranking_day.py` |
| 其他电商平台或空应用目录 | 跟随既有前缀（如 `jd_`、`dy_`、`pdd_`、`xhs_`） | `dy_compass_live_detail.py` |

### 2.3 临时落盘后缀与 `start_execute.py` 禁改红线
1. **用户已明确指定目标 `.py` 文件路径**：直接写入该指定文件。
2. **用户仅提供目标信鸽应用目录**：统一在顶层目录新建带临时后缀的文件：
   - 影刀迁移任务：`<应用前缀>_<英文语义>_migration_temp.py`（例：`r_express_freight_migration_temp.py`）
   - 全新开发任务：`<应用前缀>_<英文语义>_create_temp.py`（例：`r_inventory_summary_create_temp.py`）
3. **文件首行 docstring**：第一行必须使用三引号写明对应的中文流程名（即流程 KEY），方便开发者与校验脚本核对。
4. **严禁自动修改 `start_execute.py`**：在开发者独立单测通过、手动去除 `_migration_temp` / `_create_temp` 后缀之前，AI 绝不擅自改动 `start_execute.py`，仅在交付卡片第二段给出可直接复制粘贴的标准挂载代码片段。

---

## 3. 子流程编码规范与模块化契约

### 3.1 统一入口函数签名
所有业务子流程必须暴露统一的 `start` 主入口函数，供 `start_execute.py` 标准调度：

```python
def start(start_date, end_date, account, shop_name, flow_name) -> bool:
    """
    执行单个业务子流程的数据采集、Excel 补列与入库闭环。

    Args:
        start_date: 开始日期，格式 'YYYY-MM-DD'（取自 GLV_Z['_glv_E_开始日期']）
        end_date:   结束日期，格式 'YYYY-MM-DD'（取自 GLV_Z['_glv_E_结束日期']）
        account:    当前平台登录账号
        shop_name:  当前店铺名称
        flow_name:  流程中文 KEY（即 start_execute.py 中的 curr_process）

    Returns:
        bool: 流程全部区间/日期成功完成返回 True，存在业务未完成项返回 False；
              网络、接口或校验异常直接向上抛出，交由 start_execute.py 触发整体重试。
    """
```

- 若同一文件确需承载第二个同源入口（如按日 `start` 与按整段 `start_range`），第二个入口同样必须保持 `(start_date, end_date, account, shop_name, flow_name)` 五参数签名。
- **严禁在流程内部用宽泛 `try...except` 吞掉业务异常并返回 `True`**，否则会破坏外层重试机制并污染幂等记录。

### 3.2 模块化职责拆分与顶层零副作用
- **按职责拆分私有辅助函数**：拒绝超过百行的单体巨型函数。`start(...)` 只负责串联业务主干（幂等判定 → 建目录与文件名 → 调用采集函数 → Excel 补列 → 入库 → 保存成功记录），将具体技术细节拆分为以单下划线开头的模块私有函数：
  - `_get_viewstate_info(...)`：提取页面动态隐藏令牌（如 `__VIEWSTATE`、CSRF Token）
  - `_query_total_count(...)`：调用查询接口获取总条数 `DataCount`
  - `_submit_export_task(...)`：提交导出请求并解析真实 `task_id`
  - `_poll_export_download_url(...)`：轮询异步导出任务列表直至完成并返回下载链接
  - `_download_export_file(...)`：下载导出文件并校验落盘非空
- **顶层零执行调用**：模块顶层仅允许编写 `import` 语句、纯常量定义与函数/类定义。**严禁在模块顶层编写未受 `if __name__ == '__main__':` 保护的任何函数调用**（包括将 `web = zweb()` 放在 `start()` 或具体辅助函数内部初始化，而非模块顶层执行），确保 `import` 该模块时绝对安全、零副作用。

### 3.3 注释与日志规范
- **步骤注释**：在 `start(...)` 及关键辅助函数内，使用清晰的顺序中文注释标明阶段（如 `# 1. 幂等校验与目录初始化`、`# 2. 获取页面动态令牌并查询单量`、`# 3. 提交异步导出并轮询下载链接`、`# 4. 下载文件、追加标准列并执行入库`、`# 5. 记录执行成功状态`）。
- **日志 API**：统一导入 `import zbot.log`，使用以下三个标准方法：
  - `zbot.log.info(...)`
  - `zbot.log.warning(...)`
  - `zbot.log.error(...)`
- **禁止日志刷屏与泄密**：不推荐使用 `GLV_LOG.p()`（无需从 `zbot.by` 导入 `GLV_LOG`）；严禁将数十 KB 的 `rpt_config` 列配置、完整 HTML 或含客户敏感信息的原始响应全文打入日志，仅打印关键业务指标（日期区间、查询单量、`task_id`、轮询进度、响应状态码或文本前 200 字符摘要）。

---

## 4. 全局状态 `GLV_Z`、幂等、补列与入库契约

### 4.1 `GLV_Z` 全局字典核心字段表
`GLV_Z`（`from zbot.by import GLV_Z`，或等价从已导入它的 `from global_data import GLV_Z` 获取同一字典引用）是信鸽应用全生命周期共享的唯一上下文字典，主要由 `param_module.paramItal` 与 `global_data.config` 写入：

| 键名 | 写入来源 | 数据类型 / 示例 | 核心用途与缺失影响 |
| :--- | :--- | :--- | :--- |
| `_glv_执行周期` | `paramJSON.runing` | `str`: `'day'` \| `'week'` \| `'month'` \| `'days'` \| `'back'` | 控制日期推算与补数逻辑（`'back'` 表示历史补数） |
| `_glv_账号列表` | `paramJSON.acts` | `list[dict]`: `[{account, password, config, shopName, dataRange, ...}]` | `main.py` 循环主体；注意 `account['config']` 是**嵌套 JSON 字符串** |
| `_glv_数据存储` | `paramJSON.storage` | `dict`: `{way: 1\|2, database: {...}, email: {...}, mode: 0\|1\|2}` | `data_storage` 分流依据（`way=1` 数据库/BI，`way=2` 邮件；`mode=2` 先删后插） |
| `_glv_执行唯一标识` | `paramJSON.unique` | `str`（缺省 `''`） | 同批次 `run_unique` 追踪标识 |
| `_glv_消息列表` | `paramJSON.send` | `list[dict]`: `[{type: 0\|1\|2, url, key}]` | 企微(0) / 钉钉(1) / 飞书(2) 异常告警群机器人配置 |
| `_glv_backFlowName` | `paramJSON.flowName` | `str` | `back` 补数周期下指定的目标流程 KEY |
| `_glv_backStartDate` / `_glv_backEndDate` | `paramJSON.startDate` / `endDate` | `str`: `'YYYY-MM-DD'` | `back` 补数周期的起止日期（任一为空抛 `TypeError`） |
| `_glv_开始日期` / `_glv_结束日期` | `paramInital_date` 计算 | `str`: `'YYYY-MM-DD'` | 当前周期基准起止日期（用于日志上报与周期级幂等） |
| `_glv_日期对象` | `paramInital_date` 计算 | `list[list[str]]` | `day` 周期下按 `checkDay` 生成的倒序逐日列表 |
| `_glv_E_开始日期` / `_glv_E_结束日期` | `paramInital_date` 计算 | `str`: `'YYYY-MM-DD'` | **`start_execute.py` 实际传给各子流程 `start()` 的起止日期** |
| `_glv_robotId` | `paramJSON.info.robotId` | `str` / `int` | **幂等核心维度**：缺失时 `deter_exe_msg` 恒返回 `False`（幂等失效） |
| `_glv_templateId` / `_glv_connectorId` | `paramJSON.info.*` | `str` / `int` | 后台日志去重与入库固定注入列维度 |
| `_glv_loginUrl` / `_glv_loginAct` / `_glv_loginPwd` | `paramJSON.info.*` | `str` | 信鸽后台 API 地址与鉴权凭证 |
| `_glv_robotName` / `_glv_connectorName` | `paramJSON.info.*` | `str` | 群消息推送展示名称 |
| `_glv_checkDay` | `paramJSON.info.checkDay` | `int` / `str` | `day` 周期自动向前滚动回补检查的天数 |
| `_glv_rowNum` | `paramJSON.info.rowNum` | `int`（通常为 `1`） | `data_storage` 读取 Excel 表头的行号 |
| `_glv_otherData` | `paramJSON.info.otherData` | `dict` | **入库核心配置**：存放各流程表结构映射、表头替换规则及观远 BI `dsId` |
| `_glv_directory` | `global_data.config` | `str`（默认 `r'C:\RPA下载'`） | 本地文件下载根目录 |
| `_glv_retry` | `global_data.config` | `int`（默认 `2`） | `start_execute.py` 整体异常重试次数 |

### 4.2 三级幂等闭环契约（重点防错）
信鸽通过后台 `{loginUrl}logs/judge` 与 `logs/save` 实现跨次运行防重。**`deter_exe_msg` 与 `dete_exec_msg_sub` 的布尔值语义切勿颠倒**：

| 层级 | 所在文件 | 判定函数与返回值语义 | 成功后落库函数与 `sign` 格式 |
| :--- | :--- | :--- | :--- |
| **1. 账号级** | `main.py` | `deter_exe_msg(glv=GLV_Z, sign=p_account)`<br/>• **`True` = 当天已执行成功 → `continue` 跳过**<br/>• `False` = 未执行 → 继续登录 | `save_msg(glv=GLV_Z, sign=p_account, state='成功', send='否', store='是', content='操作成功')` |
| **2. 子流程调度级** | `start_execute.py` | `res = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='<流程KEY>')`<br/>• **`res['zd_opt_result'] == False` = 需要执行**<br/>• `True` = 账号未配置该流程或当天已执行 → 跳过 | 当 `<module>.start(...) == True` 时：<br/>`save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')`<br/>（其中 `shop_unique_tag = f'{account}-{shop_name}'`） |
| **3. 细粒度数据级** | 业务子流程 `.py` | `deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是'\|'否')`<br/>• **`True` = 该粒度已执行过 → `continue` 跳过**<br/>• 按单日循环传 `uni_ident='是'`（忽略全局起止日期，仅以 `execute_tag` 自身日期为准）；按日期段传 `uni_ident='否'` | **必须在 `add_excel_col` 与 `data_storage` 均执行完毕后**才调用：<br/>`save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)` |

常用细粒度 `execute_tag` 拼接规范：
- 按天循环：`execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'`
- 按区间分段：`execute_tag = f'{account}-{shop_name}-{flow_name}-{seg_start}-{seg_end}'`

### 4.3 标准目录创建与文件命名
```python
import os
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.tool.Tools import get_file_name

# 生成形如 C:\RPA下载\2026\2026-06\聚水潭\报表
zd_directory = folder_create(
    directory=GLV_Z['_glv_directory'],
    date=end_date,
    data_platform='聚水潭',
    data_module='报表',
)
# 生成形如 20260601-20260601-聚水潭-报表-快递分析-快递运费计算-示例旗舰店.xlsx
zd_file_name = get_file_name(
    start_date=tem_date,
    end_date=tem_date,
    file_name=f'聚水潭-{flow_name}-{shop_name}.xlsx',
)
file_path = os.path.join(zd_directory, zd_file_name)
```

### 4.4 `add_excel_col` 三列契约与 `RPA日期` 单引号铁律
下载落盘的 Excel 必须通过 `add_excel_col` 在最右侧追加标准溯源列：

```python
from a8509353705923231744.excel_module import add_excel_col

# 重点：'RPA日期' 必须带前导英文单引号 "'"！
add_col = {
    'RPA日期': "'" + target_date,
    '店铺名': shop_name,
    'RPA账号': account,
}
zd_row_count, zd_gauge_data = add_excel_col(
    file_path=file_path,
    add_col=add_col,
    glv=GLV_Z,
    flow_key=flow_name,
)
```

- **为什么 `'RPA日期'` 必须带前导英文单引号 `'`**：`add_excel_col` 底层通过 `xlwings` 驱动 WPS/Office 写入单元格。若不加前导 `'`，`2026-06-01` 会被 Excel 自动转换为日期序列号或本地日期格式，导致后续 `openpyxl` 读取或清洗 SQL 匹配 `mustKey='RPA日期'` 时格式失真。静态校验器 `validate_xinge_flow.py` 会将缺失前导单引号直接判定为 `[ERROR]`。
- **自动追加列**：`add_excel_col` 内部会自动注入 `'时间戳'` 列（格式 `YYYY-MM-DD HH:MM:SS`），且当检测到表头已含 `'时间戳'` 时自动跳过不重复补列。
- **源流程列名对齐**：影刀旧工程偶见 `'RPA店铺'` 或 `'店铺名称'`，迁移至信鸽时须核对目标工程既有同平台子流程（信鸽聚水潭等标准工程统一使用 **`'店铺名'`**、**`'RPA账号'`**、**`'RPA日期'`**）。

### 4.5 `data_storage` 与信鸽后台三处配置映射关系
```python
from a8509353705923231744.data_module import data_storage

data_storage(
    glv=GLV_Z,
    file_path=file_path,
    file_ident=f'{flow_name}_unique',
    split_table='否',
    table_row_sum=zd_row_count,
    table_head_data=zd_gauge_data,
)
```

`flow_name`（即 `start_execute.py` 中的 `curr_process`）串联起信鸽后台三处关键配置，交付时必须在交付卡片第三段提醒开发者逐一核对：

1. **账号配置 `account['config']['应用流程']`**：逗号分隔的中文流程名列表。必须包含与 `curr_process` 完全一致的字符串（或设为 `"全部"`），否则 `dete_exec_msg_sub` 会判定未配置并直接跳过。
2. **应用参数 `info.otherData["<flow_name>"]`**（`data_storage` 将 `file_ident` 去掉 `_unique` 后查找）：用于关系型数据库（MySQL / PostgreSQL）建表与清洗，包含 `表名称`、`字段对照表`（`{"物理列名": "Excel中文表头"}`）、`店铺字段`、`索引字段`、`索引类型`（`日期类型` | `字符类型`）以及 `add_excel_col` 使用的 `mteReplace` / `mteChange`。入库时底层还会自动注入 `roboot_id`（历史固定双 `o` 拼写）、`template_id`、`connector_id`、`collection_time` 四列。
3. **应用参数 `info.otherData["<flow_name>_unique"]`**（`data_storage` 直接用 `file_ident` 查找）：当存储方式为 `观远BI（追加数据）` 时，该键存放目标数据集的 **`dsId`**（如 `"ds_example_000001"`）。**若后台漏配此键，`data_storage` 仅打印日志「文件ID为空，无法追加数据」而不会抛异常**，极易造成“看似执行成功实则未入 BI”的静默漏数。

---

## 5. 代码质量加固清单（外严内优）

在严格遵守上述外部接口契约的前提下，生成子流程内部实现时必须主动执行以下 5 项工程加固：

1. **所有 HTTP 请求显式声明 `timeout` 与状态校验**：
   - 凡调用 `requests.get` / `requests.post` / `requests.request`，必须显式传入 `timeout=30`（大文件流式下载可设 `timeout=120`），并调用 `response.raise_for_status()`。绝不依赖 `param_module` 的全局 Session 补丁，防止单测或网络半开连接无限挂起。
2. **临时打开的浏览器页签强制 `try...finally: page.close()`**：
   - 凡在子流程内调用 `temp_page = web.open(url)` 新开标签页（例如打开 `bi.erp321.com` 获取跨子域 Cookie），必须用 `try ... finally:` 包裹，确保异常发生时也能执行 `if temp_page is not None: temp_page.close()`，杜绝宿主机 Chrome 标签页泄漏。
   - 注意：通过 `web.get_current_page()` 获取的主登录页签归 `main.py` 管理，子流程内**不得**将其关闭。
3. **异步导出轮询按精确 `task_id` 匹配**：
   - 提交导出后，优先解析接口直接返回的任务 ID（如 `ReturnValue.Data.id` 或 `NewExportLogs(12345)`）；若大任务接口不直接返回 ID，则在触发前记录秒级时间戳 `submit_ts = int(time.time())`，从任务列表中筛选创建时间差 `abs(submit_ts - task_created_ts) <= 15` 且报表类型一致的任务锁定 `task_id`。
   - 轮询阶段必须校验 `str(item['id']) == str(task_id)`（或 `auto_id`）且状态明确就绪（如 `status == '导出完成'` 或 `progress == '100%' and status != '正在生成文件'`），**严禁盲取列表第一项 `datas[0]` 或传 `task_id=None`**。
4. **彻底清理影刀死变量与抓包硬编码残留**：
   - 删除影刀源码中赋值后从未被读取的死变量与无效导入（如未使用的 `xbot`、`GLV_LOG`、废弃 `token` 变量）。
   - 自动排查并修复请求 URL、Headers（特别是 `Referer`）与 Body 中的抓包瞬态硬编码：
     - 写死的 10~13 位时间戳（如 `ts___=1700000000000`、`_t=1700000000000`）→ 替换为动态实时时间戳 `int(time.time() * 1000)`；
     - 写死的客户公司/租户 ID（如 `owner_co_id=10000001`、`authorize_co_id=10000001`）→ 改为从当前登录 Cookie 字典（如 `ck.dic.get('u_co_id', '')`）或页面上下文动态读取。
5. **文件末尾固定附带全注释脱敏单测块**：
   - 每个业务子流程 `.py` 末尾必须追加标准 `### 测试` 入口，内部代码保持注释状态并保留 `pass`，确保被 `start_execute.py` 导入时零副作用，同时方便开发者在信鸽 IDE 中取消注释即可独立单测：

```python
### 测试
if __name__ == '__main__':
    # import global_data
    # from a8509353705923231744.param_module import paramItal
    # global_data.config()
    # data = "BASE65:<替换为信鸽后台调试参数>"
    # paramItal(glv=GLV_Z, param=data)
    # start('2026-01-01', '2026-01-01', 'demo_account', '示例旗舰店', '<当前流程中文KEY>')
    pass
```

---

## 6. 标准 `start_execute.py` 挂载代码片段范式

当开发者完成单测并将 `<module>_migration_temp.py`（或 `*_create_temp.py`）重命名为正式模块 `<module>.py` 后，需在 `start_execute.py` 顶部添加 `import <module>`，并在 `for idx in range(retry): try:` 块内粘贴以下标准调度片段（随后可运行 `xinge-check` 自动校验挂载闭环）：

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
                flow_ok = <module>.start(start_date, end_date, account, shop_name, zd_opt_key)
                if flow_ok == True:
                    save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
                else:
                    _zd_result = False
            else:
                zbot.log.info(f'{account}-未配置或已执行-{zd_opt_key}，当前跳过')
```
