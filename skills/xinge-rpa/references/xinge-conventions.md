# 信鸽 RPA 工程架构与编码质量规范 (`xinge-conventions.md` · v3.0)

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

### 2.3 正式模块命名与 `start_execute.py` 安全增量接通规约
1. **已指定具体目标 `.py` 路径**：直接写入该文件（仅当该正式文件物理已存在时，用 1 句话询问用户是否覆写）。
2. **仅提供目标信鸽应用目录**：默认直接新建正式模块 **`<应用前缀>_<英文语义>.py`**（首行三引号 docstring 写明原中文流程名 / 流程 KEY）；仅当用户显式声明“先建临时测试文件 / 暂不挂载”时才加 `_migration_temp.py` / `_create_temp.py` 后缀。
3. **`start_execute.py` 安全增量接通（只增不改存量块）**：当目标目录已存在 `start_execute.py`（且用户未显式要求暂不挂载）时，定点读取其顶部 `import` 与末尾 1 个标准调度块，**100% 沿用该工程真实的局部变量名、分隔线与调用实参**，只在顶部追加 `import <正式模块名>`、在调度循环末尾追加新块（严禁改动存量块），并立即运行 `validate_xinge_flow.py --mode project` 校验全链路签名与幂等闭环。信鸽 `dete_exec_msg_sub` 后台白名单天然隔离，未在后台 `config.应用流程` 启用该 KEY 时不会误触发。

### 2.4 本地既有工具 / 加签模块灵活复用（严禁擅自新建 `*_utils.py`）
- **有则灵活复用**：当 `inspect_xinge_env.py` 识别出目标目录已存在现成的辅助或加签模块时（例如抖店工程的 `dy_sign.py`、`douyin_utils.py`，京准通的 `jzt_http.py`、`jzt_export.py`，淘宝商家后台的 `taobao_utils/`，小红书的 `xhs_utils.py` 等），若其中已有契合当前业务的会话请求、动态签名（如 `get_a_bogus` / `get_x_bogus` / `mtop_request`）、CSRF 提取或补列入库封装，**应直接 `import` 灵活调用**，保持同工程实现口径一致。
- **无则严禁新建 `*_utils.py`、`tests/` 与 `tmp*` 临时目录**：若目标目录没有此类工具模块，AI **绝对禁止擅自新建 `*_utils.py`** 拆分业务代码；同时**严禁在信鸽应用目录内自动创建或新增 `tests/` 离线 mock 单元测试目录/文件**，**严禁在目标信鸽应用目录内创建或遗留 `tmp*` 临时测试文件夹**（离线语法/导入验证一律在系统临时目录进行并清理，避免冗余文件污染信鸽云端同步）。
- **唯一例外（影刀既有加签/加密模块首次无损迁出）**：在 `/xinge-migration` 场景下，**先查目标信鸽工程是否已有 `a*` 公共加签或同目录 `*_sign.py`（有则直接复用，绝不重复搬运）**；仅当目标工程确实缺失、且源影刀本身自带完整可运行加签源码与资源文件（如主工程 `xhs_sign.py`/`module*.py`，或 `xbot_extensions/activity_*/` 内的 `Tools.py` + `resources/new_AB_SIGN.js`）时，**首次无损迁出 1 份供全应用共享**：
  - **统一模块与资源落盘约定**：Python 包装统一落在目标应用根目录 `<平台前缀>_sign.py`（抖店/电商罗盘统一命名为 `dy_sign.py`，暴露如 `get_a_bogus(query_string, body='', user_agent='')`；其余平台按 `<platform>_sign.py` 命名，函数内延迟 `import execjs` 并设置 `execjs.get()._tempfile = True` 防 Windows GBK 编码报错）；配套 JS 资源统一放在 `resources/<原文件名>`（若目标目录已有 `resources/douyin_sign/` 等既有子目录则沿用既有路径），禁止不同模型随意起名（如 `compass_sign.py`/`p_compass_ab_sign.py`）。
  - **大体积 `.js` 原样复制、严禁读取或改写**：迁出 `resources/*.js` 等算法/混淆 JS 文件时，**必须直接用文件拷贝命令（如 `Copy-Item` / `shutil.copy2`）逐字节原样复制**，**严禁把几十万字节的 `.js` 读入上下文或修改其中 `init_cookie` 等内部代码**（仅清理 Python 包装模块中的硬编码调试样例）；同应用后续流程直接复用该模块，绝不将原本能跑通的加签倒退成 `# TODO`。

---

## 3. v3.0 纵道原生代码风格 & 跨模型去口音硬锁

> **核心设计哲学**：RPA 业务子流程面对的是一线 RPA 工程师对照业务步骤与影刀可视化积木的联调与排障，同时必须消除 GPT/Codex、DeepSeek、Claude、Gemini 等不同模型各自的风格漂移，确保**任意模型产出的代码都具备同一种地道贵司原生手笔，并 100% 过信鸽客户端官方审查门禁**。

### 3.1 五条强制代码组织与去模型口音准则
1. **顶层极简准则（防 `MT002` 与顶层常量堆砌）**：
   - 文件顶部除首行中文流程名 docstring 与**正文实际用到的 `import`** 外，仅保留一行 `web = zweb()` 与可选的 1 个 `FLOW_NAME = '...'` 常量（方便 `start_execute.py` 引用防 KEY 拼写漂移）。
   - **严禁在文件顶部为底部被注释的测试块多写冗余 `import`**（如未在正文用到的 `import global_data`、`from ... import paramItal`，会触发客户端 `MT002` 扣分；应放在底部注释块内部）。
   - **禁止在模块顶层抽离一堆单次使用的短标量全局常量**（如 `REFERER`、`EXPORT_URL`、`MAX_DAYS`、`USER_AGENT` 等）——就近定义在业务步骤内即可。
   - **顶层安全铁律**：除 `web = zweb()` 外，**严禁在模块顶层编写任何未注释的业务执行调用**（如顶层裸调 `start(...)` 或 `login(...)`）。
2. **去模型口音物理硬禁区（AST `MODEL_ACCENT_*` / `BYPASS_OFFICIAL_*` 强拦截，违者必须返工）**：
   - **零类型注解、零 `class` 包装、零嵌套 `def`、禁手搓 WPS 补列兼容分支**：严禁 `from __future__ import annotations`、`from typing import ...`、任何函数参数/返回值/变量类型注解（`: str` / `-> bool`）、业务子流程内定义多余 `class` / `@dataclass`、在 `start()` 内套娃定义嵌套闭包函数（`def sign_headers(...)` 等），以及因本机无 WPS 就在业务子流程手写 `winreg` / `_openpyxl_add_excel_col` 分支绕过官方 `add_excel_col`；
   - **零过度防御性体操 & 禁开头网关式入参体检**：`start_date`/`end_date`/`account`/`shop_name`/`shop_id` 由上游可信传入，严禁在入口前 25 行写 `.isoformat() !=` 反验、`first > last`、`not account` 等校验体操；严禁密集 `isinstance(..., bool)` 类型链，严禁对 `.xlsx` 手写 `zipfile.ZipFile` 拆包校验内部 XML（仅真实下载 `.zip` 压缩包时可豁免），严禁 `NamedTemporaryFile` / `TemporaryDirectory` 原子落盘包装（确认文件存在且 `os.path.getsize(file_path) > 0` 即可）；
   - **子流程主干裸奔抛错，外层 `start_execute.py` 统一重试**：不要给普通业务步骤层层套 `try...except`（仅 `zbot.excel` / 临时页签用 `try...finally` 释放资源，或可选 `*_stat_record` 统计降级 warning）；业务失败直接 `raise ValueError(f'...')` 交给外层重试，严禁裸 `except: pass` 静默吞错（客户端 `PY002` critical 门禁）。
3. **常规流单函数顺序直写 & 超复杂流边界**：
   - 常规业务子流程（有效代码 `< 250` 行）必须在**单个主入口函数内从上至下按 `# 1.`~`# 6.` 顺序直写**，禁止拆出单次调用的 `_xxx()` 私有函数；
   - 仅当超复杂异步分段/分页流程有效代码 `>= 250` 行（或同一多步逻辑重复调用 `>= 2` 次）时，允许抽取少量职责清晰的阶段函数，避免揉成一团面条。
4. **同包辅助子流程拍平内联规则（选项 A 已锁定）**：
   - 影刀被单次调用的同包辅助子流程 `processM.py`、小型 `moduleN.py` / `magic_activities/*.py` 必须按实际执行顺序拍平内联进 `start()` 对应步骤位置；源影刀自带的独立共享加签算法模块（如 `dy_sign.py` / `xhs_sign.py` 及 `resources/*.js`）在目标工程缺失时直接按 §2.4 首次无损迁出 1 份供全应用复用（无需暂停询问确认）。
5. **返回值二态/三态契约、空表语义与底部 `#if __name__ == '__main__':` 全注释调试块**：
   - **返回值契约（防漏 `return` 踩 `PY003`）**：
     - 严禁入口函数漏写 `return` 导致隐式 fall-off 返回 `None`；
     - 默认采用二态布尔返回 **`True` / `False`**；
     - 仅当目标工程 `start_execute.py` 明确存在 `elif result is None:` / `elif result is not None:` 三态分支时，方可在“非执行日（如非每月 1 号）/ 空数据暂缓”路径显式 `return None`（并加注释说明）。
   - **空表 / 0 数据 3 类标准语义**：① 正常空数据 → 跳过上传、回写 `save_msg` 并 `return True`；② 当日未产出/待重跑 → 跳过上传、不写 `save_msg` 并 `return False`；③ 非执行日暂缓 → 仅三态工程显式 `return None`（注：影刀迁移严禁擅自添加源流程没有的空表拦截）。
   - **底部 `#if __name__ == '__main__':` 双模式免 `param` 单测桩（紧贴 `#` 无空格，模式 A 连续 8 行成块、模式 B 默认防污染正式库）**：底部统一用 `#if __name__ == '__main__':` 包裹的紧贴 `#` 全注释 `### 测试` 双模式调试桩（信鸽 IDE 取消注释仅删 `#`，带空格必报 `IndentationError`；外层 `__main__` 符合官方审查 `PY007` 规范，防止忘记注释时被 `main.py` / `start_execute.py` 导入误执行）：**模式 A 要启用的全部 8 行（`#if __name__ == '__main__':`、`#    import datetime, global_data`、`#    global_data.config(['main.py'])`、`#    GLV_Z.update(...)`、`#    save_msg = lambda *a, **kw: True`、`#    _d = ...`、`#    _ok = start(...)`、`#    GLV_LOG.p().info(...)`）必须连续紧挨成一整块**（框选连续 8 行一键取消注释即可零改业务正文直跑）；模式 B 的 `paramItal` 两行放最末尾且默认带 `GLV_Z['_glv_数据存储'] = {'way': 0}` 并保留 `save_msg` 覆写（防止真实账号测试误写后台幂等表或灌入正式库）；测试日期动态取昨天，提交前保持全注释防官方审查 `PY008` 同名覆盖扣分。

### 3.2 动态入口签名与日志风格对齐

不同平台的信鸽工程在 `start_execute.py` 中向子流程传递的上下文参数与入口函数名各不相同（如 5/6/7/9/11 参数，`start`/`collect` 或自定义业务函数名）。**严禁盲目写死固定 5 参数**，必须根据 `inspect_xinge_env.py` 探测到的 `start_execute.py` 调度代码与同目录兄弟流程动态对齐：

| 工程类型 / 代表项目 | 主控实际调用的主入口签名（实证） | 说明 |
| :--- | :--- | :--- |
| **标准 5 参数**（聚水潭 / 生意参谋 / **空白新项目默认**） | `def start(start_date, end_date, account, shop_name, flow_name):` | 无 `start_execute.py` 的全新空白目录默认采用此标准 5 参数签名 |
| **小红书千帆 6 参数** | `def start(date_start, date_end, shop_name, account, shop_id, cfg_data):` | 含 `shop_id` 与账号配置 `cfg_data` |
| **抖店 7 参数**（抖音抖店） | `def start(start_date, end_date, account, shop_name, shop_id, flow_name, cfg_data=None):` | 增加抖店 `shop_id` 与当前账号配置字典 `cfg_data` |
| **淘宝商家 7 参数**（淘宝商家后台） | `def start(start_date='', end_date='', account='', shop_name='', flow_name='', p_config=None, shop_num=''):` | `start_execute.py` 采用关键字传参，含 `p_config` 与商家编码 `shop_num` |
| **电商罗盘 9 参数**（抖音电商罗盘） | `def start(start_date, end_date, account, shop_name, shop_id, flow_name, sell_type, content_type, cfg_data):` | 外层按售卖类型 × 载体分发 |
| **京准通会话复用入口**（京东京准通） | `def collect(session, domain, is_main, pin, flow_key, report, start_date, end_date, shop_name, shop_num, config):` | 主控统一初始化 `requests.Session` 与子账号 `pin` 后调用 `collect(...)` |
| **自定义业务入口名**（快手 / 京麦 / 得物） | 如 `order_detail_daily(...)` / `dw_bill_export(...)` / 模块同名函数 | 迁入此类工程时跟随既有入口命名；`inspect_xinge_env.py` 与 `validate_xinge_flow.py` 已全面支持自动识别 |

#### 日志 API 对齐、5 锚点里程碑日志与分日/整段粒度判据
1. **底层互通与对齐原则**：`global_data.py` 中的 `zbot.log.init_log(pm)` 与 `GLV_LOG.p()` 底层 100% 互通且满足 `RP002-A`；已有工程严格跟随 `inspect_xinge_env.py` 探测到的主流日志风格，全新空白工程统一默认使用 **`GLV_LOG.p().info/warning/error`**。
2. **5 锚点里程碑日志与接口响应打印契约（兼顾可观测性与 `MT003` 瘦身）**：
   - ① **开跑与幂等跳过**：`{execute_tag}，已执行过，跳过` / `{execute_tag}，开始执行下载`；
   - ② **非文件下载 HTTP 接口必打截断响应摘要**：凡非二进制文件下载的接口请求（`requests.get/post/request` 或无 `filename` 的 `page.httpsend`，如查询列表、提交导出任务、获取下载链接等），收到响应后**必须打印切片截断的响应内容摘要**（如 `GLV_LOG.p().info(f'{execute_tag}，[提交导出] 响应：{create_resp.text[:300]}')` 或 `str(res)[:300]`），便于第一时间定位空数据、风控拦截或业务错误码；**严禁直接打印未截断的完整 `resp.text`**（`MT003_VERBOSE_RESPONSE_LOG` 拦截）或百列 `rpt_config`；
   - ③ **轮询降噪（防 `MT003`）**：长轮询接口仅在首轮、每 5 轮或完成/异常时打印状态与截断响应摘要（如 `poll_resp.text[:200]`）；
   - ④ **文件下载接口打返回元信息（不打二进制流）+ 落盘确认**：调用带 `filename=` 的 `page.httpsend(...)` 或 `page.downlaod(...)` 时，**承接返回值 `dl_res` 并打印截断元信息**（`GLV_LOG.p().info(f'{execute_tag}，[下载接口] 返回：{str(dl_res)[:300]}')`；用 `requests.get` 下载文件时打印 `status_code` 与字节数，不打印二进制流），紧接落盘校验后打印 `{execute_tag}，文件已落盘：{file_path}（{os.path.getsize(file_path)} bytes）`（仅当响应头为 `{`/`<` 非表格错误报文时解码前 300 字节并抛出 `ValueError`）；
   - ⑤ **补列入库收尾（区分总行数与有效数据条数）**：当 `zd_row_count < 2` 时打印 `GLV_LOG.p().warning(f'{execute_tag}，当前表格仅表头无有效数据行，data_storage 将跳过入库')`，收尾统一打印 `{execute_tag}，处理完成，总行数={zd_row_count}（有效数据 {max(0, zd_row_count - 1)} 条）`；所有异常信息须带 `[阶段名]` 并对错误响应做 `[:200]`~`[:300]` 截断。
3. **三类报表口径与 `'RPA日期'` 粒度判据**：
   - **按天拆分循环（表内无日期列）**：导出表内无平台日期字段（如商品排行日报，需靠 RPA 标明哪一天）或平台限单日查询 → 统一用信鸽原生 `zbot.date.opt_difference_date` + `opt_increment_datetime`（满足 `RP004-C`）正序闭区间拆天，`'RPA日期': "'" + tem_date`（格式 `'yyyy-MM-dd`）；
   - **区间范围整段导出（表内自带日期列）**：平台导出明细已自带精确日期/时间列（订单/售后/资金流水/差评明细）或区间汇总口径 → 不拆天，直接传 `start_date ~ end_date` 整段一次导出，`execute_tag = f'{account}-{shop_name}-{flow_name}-{start_date}~{end_date}'`，**`'RPA日期': f"'{start_date}~{end_date}"`**（格式 `'yyyy-MM-dd~yyyy-MM-dd`）；
   - **无周期累计快照（页面无日期筛选）**：如微盟「累计会员概览」这类无时间条件的全量累计看板 → 不拆天、不贴历史补数 `end_date`，固定取**昨日** `snapshot_date = (datetime.date.today() - datetime.timedelta(days=1)).strftime('%Y-%m-%d')`，`execute_tag` 与 `'RPA日期': "'" + snapshot_date` 统一落昨日口径，**必须在注释写明“页面无时间筛选，忽略 `start_date`/`end_date` 固定取昨日累计快照”（防官方 `DQ004` 扣分）且 `deter_exe_msg` 传 `uni_ident='是'`（防 `back` 补数重复入库）**。

### 3.3 标杆单函数顺序直写范式（脱敏实证版）

```python
'''
生意参谋-新版-商品排行-日
'''
import os
import time
import zbot.date
from zbot.zweb import zweb
from zbot.by import GLV_Z, GLV_LOG, DateOptType, DateOptMode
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
            GLV_LOG.p().info(f'{execute_tag}，已执行过，跳过')
            continue

        # 3.2 生成标准文件名（flow_name 在前、shop_name 在后）并借用浏览器同源下载
        GLV_LOG.p().info(f'{execute_tag}，开始执行下载')
        zd_file_name = get_file_name(
            start_date=tem_date,
            end_date=tem_date,
            file_name=f'生意参谋-{flow_name}-{shop_name}.xlsx',
        )
        file_path = os.path.join(zd_directory, zd_file_name)
        if os.path.exists(file_path):
            os.remove(file_path)
        download_url = (
            f'https://sycm.taobao.com/cc/item/view/excel/top.json'
            f'?dateRange={tem_date}%7C{tem_date}&dateType=day&pageSize=100&page=1'
        )
        try:
            dl_res = page.downlaod(url=download_url, path=zd_directory, file_name=zd_file_name)
        finally:
            page.web_data.pop('data', None)
        GLV_LOG.p().info(f'{execute_tag}，[下载接口] 返回：{str(dl_res)[:300]}')
        for _ in range(60):
            if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                break
            time.sleep(1)
        if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
            raise ValueError(f'{execute_tag}，[下载落盘] 文件不存在或为空：{file_path}')
        with open(file_path, 'rb') as f_head:
            head_bytes = f_head.read(300).lstrip()
        if head_bytes.startswith((b'{', b'<')):
            raise ValueError(f"{execute_tag}，[下载落盘] 响应疑似错误报文而非表格文件：{head_bytes.decode('utf-8', errors='replace')}")
        GLV_LOG.p().info(f'{execute_tag}，文件已落盘：{file_path}（{os.path.getsize(file_path)} bytes）')

        # 3.3 Excel 追加标准溯源列（单日 RPA日期 必须带前导 "'"；严禁无守卫传 flow_key=flow_name）
        add_col = {'RPA日期': "'" + tem_date, '店铺名': shop_name, 'RPA账号': account}
        zd_row_count, zd_gauge_data = add_excel_col(
            file_path=file_path, add_col=add_col, glv=GLV_Z, del_excel_before=4
        )

        # 3.4 校验昨日数据是否已更新
        if judg_yesterday_data_update(file_path=file_path, col_name='统计日期', judg_date=tem_date, end_date=end_date) == False:
            GLV_LOG.p().warning(f'{flow_name}，{tem_date} 平台数据尚未更新，跳过入库')
            _zd_flow_result = False
            continue

        # 3.5 数据入库并回写成功执行记录（严格透传 table_row_sum / table_head_data）
        data_storage(
            glv=GLV_Z,
            file_path=file_path,
            file_ident=f'{flow_name}_unique',
            table_row_sum=zd_row_count,
            table_head_data=zd_gauge_data,
        )
        save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)
        GLV_LOG.p().info(f'{execute_tag}，处理完成，总行数={zd_row_count}（有效数据 {max(0, zd_row_count - 1)} 条）')

    return _zd_flow_result


### 测试（提交前保持全注释防 PY008；信鸽 IDE 取消注释只删 '#'，须紧贴 '#' 无空格）
### 模式 A（免后台 param 仅测下载与补列：选中下方连续 8 行一键取消注释直跑；外层 __main__ 防 main.py 导入误执行）：
#if __name__ == '__main__':
#    import datetime, global_data
#    global_data.config(['main.py'])
#    GLV_Z.update({'_glv_directory': GLV_Z.get('_glv_directory', r'C:\RPA下载'), '_glv_rowNum': 1, '_glv_数据存储': {'way': 0}, '_glv_otherData': {}})
#    save_msg = lambda *a, **kw: True
#    _d = (datetime.date.today() - datetime.timedelta(days=1)).strftime('%Y-%m-%d')
#    _ok = start(_d, _d, 'demo_account', '示例旗舰店', '新版_商品排行_日')
#    GLV_LOG.p().info(f'单文件调试结果: {_ok}')
### 模式 B（有后台 BASE65 参数测真实账号：将上方 GLV_Z.update 行换为下方两行；默认免查线上幂等、保留 save_msg 覆写与 way=0 防污染正式库，真测入库再删）：
#    from a8509353705923231744.param_module import paramItal
#    paramItal(glv=GLV_Z, param='BASE65:<替换为信鸽后台调试参数>'); GLV_Z['_glv_数据存储'] = {'way': 0}; GLV_Z.pop('_glv_robotId', None)
```

### 3.4 信鸽客户端官方审查（`v1.0.30`）零踩雷速查清单
信鸽客户端「审查 -> 审查代码」门禁为 **`score >= 60 且 critical == 0`**（任一 `critical` 一票否决），`validate_xinge_flow.py` 已将下列确定性硬红线前置拦截：
- **`RP002-A/B`（`main.py` + `global_data.py`）**：`main.py` 首步调 `global_data.config(pm)` + `main(args)` 调 `paramItal(glv=GLV_Z, ...)`；`global_data.py` 调 `zbot.log.init_log(pm)`。
- **`RP003-A~D`（`start_execute.py`）**：`start` 含 `account, shop_name, data_range, app_process`；必须定义变量名 **`shop_unique_tag = f'{account}-{shop_name}'`**（不可改名成 `shop_tag`）；成对使用 `dete_exec_msg_sub` 与 `save_msg(..., store='是', sign=f'{shop_unique_tag}-{zd_opt_key}')`。
- **`RP004-C~K`（业务子流程）**：分日循环必用 `opt_difference_date` + `opt_increment_datetime` + `deter_exe_msg` + `save_msg`，`execute_tag` 严格按 **`account-shop_name-flow_name-...`** 顺序；`get_file_name` 含 **`{flow_name}` 在前 `{shop_name}` 在后**；`add_excel_col` 写 `'RPA日期'` 与店铺列并解包 `zd_row_count, zd_gauge_data`，`data_storage` 透传 `table_row_sum` 与 `table_head_data`。
- **`PY001/002/003/006/008` / `SC001/002` / `MT001/002`**：禁异常类名拼错、禁裸 `except: pass` 静默吞错、禁隐式漏 `return`、禁独立 `==` 比较语句与重复 `def`、禁明文凭据与硬编码 `Chrome/1xx` UA（用 `page.get_user_agent()`）、路径拼装用 `os.path.join`、禁顶层冗余导入。
- **一线环境实战提示**：`openpyxl` 读取导出 `.xlsx` 如遇异常行数先调 `sheet.reset_dimensions()`；Windows GBK 下调用 `PyExecJS` 出现编码报错可设 `runtime._tempfile = True`；`Decimal` 进 `data_storage` / JSON 前先转 `str`。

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
| `_glv_日期对象` | `paramInital_date` 计算 | `list[list[str]]` | `day` 周期下按 `checkDay` 生成的倒序逐日列表（**严禁在业务子流程直接读取/遍历 `GLV_Z['_glv_日期对象']`**，`back` 补数模式下存在漏首尾日/空列表缺陷；请统一用入参 `start_date, end_date` + `opt_difference_date` / `opt_increment_datetime` 正序闭区间循环） |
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

### 4.3 `add_excel_col` 补列单引号铁律、防科学计数法文本规范与 `data_storage` 三处后台配置映射
1. **`'RPA日期'` 三类语义与单引号铁律**：`'RPA日期'` 列值**必须携带前导英文单引号 `'`**（防止 Excel/WPS 自动转为日期序列号）并严格匹配数据形态：分天明细（表内无日期列）写 `"'" + tem_date`；区间范围（表内已有平台日期列，整段导出）写 `f"'{start_date}~{end_date}"`；无周期累计快照（页面无日期筛选）固定取昨日写 `"'" + snapshot_date`（并对齐兄弟流程审计列名如 `'店铺名'` / `'RPA账号'` / `'RPA店铺ID'`）。
2. **表格防科学计数法（`varchar` 入库文本铁律）**：
   - **纯 JSON 看板用 `openpyxl` 自建 `.xlsx`**：基础包 `a8499646584401379328/_lib.py` 已内置标配 `openpyxl>=3.1.2`（零额外依赖）；写入数据单元格时**一律转为字符串 `'' if val is None else str(val)` 并显式设置 `cell.number_format = '@'`**（Excel 原生文本格式，绝不出现科学计数法且单元格不露字面 `'`，MySQL `varchar` 与观远 BI 通吃）；
   - **平台原生下载的 `.csv` / `.xlsx` 防科学计数法**：**严禁向 `add_excel_col` 传入非空 `str_col`**（底层 `excel_module.py` L186 `"'" + loop_excel[idx-1]` 遇数值或空单元格必炸 `TypeError`！）；若平台下载为 `.csv` 含长订单号/会员 ID，严禁直接调 WPS `excel_save`（打开瞬间 `>15` 位数字即被截断丢精度），应先用标准库 `csv` 按字符串逐行读入并用 `openpyxl.Workbook()` 全文本（`str(val)` + `cell.number_format = '@'`）转存 `.xlsx` 后再调 `add_excel_col`。
3. **`data_storage(..., file_ident=f'{flow_name}_unique')` 串联的三处后台配置**（交付卡片第三段必提醒）：
   - 账号配置 `account['config']['应用流程']`：必须包含 `curr_process`（即 `flow_name`）；
   - 应用参数 `info.otherData["<flow_name>"]`（去掉 `_unique`）：MySQL / PostgreSQL 的 `表名称`、`字段对照表`、`店铺字段`、`索引字段`、`索引类型` 及 `mteReplace` / `mteChange`；
   - 应用参数 `info.otherData["<flow_name>_unique"]`：观远 BI 数据集 **`dsId`**（如 `"ds_example_000001"`；若未配置，观远入库分支仅打日志并静默跳过）。

---

## 5. 接口加签职责边界与代码质量加固清单

### 5.1 接口加签职责边界（四级去 `# TODO` 破局阶梯与硬熔断）
当目标接口涉及签名/加密参数时，AI 在信鸽已登录真实 Chrome 场景下按从轻到重四级推进，**所有实测必须验证响应直达 `S3` 判据**（有效业务 JSON 非空壳或二进制魔数 `PK\x03\x04` / 非 `b'{'`/`b'<'` 开头；**严禁把 JSVMP 常见的 `HTTP 200 + 0字节空 body` 误判为免签成功**）：
1. **第 0 级（既有资产复用）**：`inspect_xinge_env.py` 标出的同目录 `[推荐加签入口]`（如 `dy_sign.get_a_bogus`、`xhs_sign.sign_headers_post`/`get`）与已装企业 `a*` 包优先果断复用，定点只读入口定义（几十行）直接 `import` 对接，绝不盲目留 `# TODO`。
2. **第 1 级（`R0` 对照消融 & 会话凭证溯源）**：无现成模块时，在已接管登录页用 `evaluate_script` 剥离疑似签名键/传空串，并核查是否存于 Cookie/`localStorage` 可原样透传（如 `msToken`/`s_v_web_id`）；实测直达 `S3` 即直接省略签名，产出 **0 `# TODO` 成品**。
3. **第 2 级（`R6` 页面主世界 XHR/`fetch` 原厂拦截器自动挂签）**：`R0` 被拒（403/风控码/0 字节空 body）时，用**不含签名的 `clean_url`** 在页面主世界发起 1 次 `XMLHttpRequest`/`fetch` 并回读实际出网请求；若原厂安全 SDK（如抖店/电商罗盘 `bdms`/`webmssdk`）自动补齐合法签名且直达 `S3`，**注意 `page.httpsend`/`page.downlaod` 运行在扩展隔离域不会触发主世界拦截器（裸传 `clean_url` 真机必下出空表）**，信鸽代码必须用 **`page.executescriptV3`** 在页面主世界发包（JSON 接口用 `(async () => { const r = await fetch(...); return await r.text(); })()` 传 `wait=3`；二进制同步直下若无 `R5` 全局签名函数，则在主世界 `fetch` 转 Base64 按 `48000` 字符分片回传解码写盘），零逆向、零 Node/`jsdom` 依赖、0 `# TODO`。
4. **第 3 级（`R5` 页面原厂 SDK 显式借签）**：若需走 `page.httpsend(..., filename=file_path)` / `page.downlaod` 或本地 `requests` 发送且强验签名，只读枚举页面主世界全局签名函数（如 `window.byted_acrawler`/`window._webmsxyw`），用 3~5 行自执行闭包 `page.executescriptV3("(() => { return ...; })()")` 实时取签拼装（禁裸写顶层 `return`，严禁篡改 `window.Error`/`Object.prototype`/`Function.prototype.toString` 污染环境）。
5. **第 4 级（`R1` 标准摘要还原 vs 硬熔断留 `# TODO`）**：仅普通 MD5/SHA256/HMAC 明文拼接用 Python `hashlib`/`hmac` 直写还原并验证达 `S3`。**硬熔断红线**：单次任务在线消融探测 **≤ 4 次请求**（遇 429/验证码立即停），**严禁拉取/反混淆大体积 JSVMP bundle 或写 `jsdom` 补环境代码**，严禁退化为 UI 点击流、套娃写嵌套 `def` 闭包或抛 `NotImplementedError`；前 4 级均未达 `S3` 时立即按单函数顺序风干净留空并显式标记：
   ```python
   # TODO: 请开发者在此补充加签逻辑
   sign_val = ''
   ```
   并在交付卡片第 ①、③ 段写明已验证排除的层级（`R0/R6/R5` 实测结论）与 `# TODO` 行号，提示开发者补齐或单独使用 `hello-js-reverse-skill` 专项构建独立 `<前缀>_sign.py`。

### 5.2 五项基础质量加固红线
1. **下载前极简清旧、`page.downlaod` 拼写防呆、去硬编码 `sec-ch-ua*` 与 `httpsend`/`downlaod` 清理配对**：下载落盘前先用 `if os.path.exists(file_path): os.remove(file_path)` 极简清理同名旧文件（防异步轮询误判旧文件，严禁为此引入 `uuid4` 临时文件替换体操）；`page.downlaod`（SDK 原生拼写非 `download`，底层直调 `self.httpsend` 仅 `sleep(1)` 返回）与 `page.httpsend(..., filename=...)` 后均须配 `for _ in range(60):` 轮询文件大小 `> 0`，并用 2 行原生字节头读取（`with open(file_path, 'rb') as f: head = f.read(300)` 检查非 `b'{'`/`b'<'` 开头，报错直抛 `ValueError`）防假 `.xlsx` 挂死 WPS，严禁引入 `zipfile` 体操；移除抓包残留的硬编码 `sec-ch-ua*` 请求头（仅留动态 `page.get_user_agent()`）；每次 `page.httpsend`（及同文件混用 `executescript*` 时的 `page.downlaod`）均在 `finally` 中配对 `page.web_data.pop('data', None)` 防字典残留污染。
2. **显式 HTTP `timeout`**：凡使用 `requests.get/post/request/head`，必须显式传入 `timeout=30`（大文件下载 `timeout=120`）。
3. **临时 `web.open(...)` 强制 `try...finally: temp_page.close()`**：子流程内临时新开的标签页必须在 `finally` 中关闭；而 `web.get_current_page()` 主登录页归 `main.py` 托管，子流程内严禁关闭。
4. **异步导出精确 `task_id` 匹配 & 第一跳 URL / 商户 ID 清除硬编码**：严禁盲取导出列表首项 `datas[0]`；彻底清除抓包残留的写死 10~13 位时间戳（`ts___` / `_t` → `int(time.time() * 1000)`）和写死客户公司/店铺 ID（**商户/店铺 ID 优先接收 `start_execute.py` 透传参数如 `shop_id`/`shop_num`/`p_config`**，次选从 `ck.dic` / 当前页 URL / 原生商户接口动态读取）；**第一跳 `page.goto(...)` 优先跳转不含商户/租户 ID 的通用入口/主域名**（如 `https://master.weimob.com/`），严禁把测试账号专属的多段商户 URL 写死在 `page.goto(...)`，且读取 `cur_url = str(page.executescriptV3(...) or '')` 须防 `None`。
5. **末尾固定 `#if __name__ == '__main__':` 双模式免 `param` 单测桩（模式 A 连续 8 行成块，紧贴 `#` 无空格）**：每个子流程底部固定附带 `#if __name__ == '__main__':` 包裹的全 `#` 注释 `### 测试` 双模式调试桩——**模式 A 的 8 行代码连续排成一整块（选中一键取消注释直跑，防 `main.py` 导入误执行）**，模式 B 默认保留 `save_msg` 覆写与 `way=0` 防污染正式库；账号/店铺名/`BASE65:` 必须使用 `'示例旗舰店'` 等脱敏占位符，**严禁写入浏览器抓包看到的真实客户店铺名**；提交前保持全注释防 `PY008` 扣分。

---

## 6. `start_execute.py` 标准挂载代码片段（自适应签名）

生成正式模块 `<module>.py` 后，按当前工程 `start_execute.py` 真实上下文变量与调用实参安全增量挂载（顶部追加 `import <module>`，末尾追加调度块，以下以标准 5 参数 / 抖店 7 参数为例）：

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
                GLV_LOG.p().info(f'{account}-开始执行-{zd_opt_key}')
                # 注意：日志写法与实参列表请严格对齐当前工程 start_execute.py 既有兄弟流程（如 5 参数 / 7 参数 / 9 参数）
                flow_ok = <module>.start(start_date, end_date, account, shop_name, zd_opt_key)
                if flow_ok == True:
                    save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
                else:
                    _zd_result = False
            else:
                GLV_LOG.p().info(f'{account}-未配置或已执行-{zd_opt_key}，当前跳过')
```
