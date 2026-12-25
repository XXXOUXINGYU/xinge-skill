---
name: xinge-rpa
description: >-
  Shared core backend (Python AST scripts, reference manuals, and desensitized sequential templates) for Xinge (信鸽 / zbot) RPA workflows, powering `/xinge-migration`, `/xinge-create`, and `/xinge-check`.
  Activate on general natural-language requests to convert Yingdao (影刀 / ShadowBot / xbot / xbot_visual) flows to Xinge, write sequential Xinge `zbot` / `a*` pack automation, or audit `start_execute.py` flow mounting.
disable-slash-command: true
user-invocable: false
---

# `xinge-rpa` 信鸽 RPA 共享核心底座与自然语言主控规约（v3.0 纵道原生风格 & 跨模型硬锁版）

本目录（`skills/xinge-rpa/`）是信鸽（Xinge / `zbot` SDK）RPA 工具链的**后台共享核心底座**：
1. **斜杠菜单隐藏设计**：Frontmatter 已声明 `disable-slash-command: true` 与 `user-invocable: false`，使聊天框输入 `/xinge` 时仅精准弹出同级的 **`/xinge-migration`**、**`/xinge-create`**、**`/xinge-check`** 三个独立业务斜杠命令，避免出现多余的 `/xinge-rpa` 选项。
2. **唯一事实源托管**：集中托管零依赖 AST 脚本（`scripts/`）、通用工程规范与 API 映射手册（`references/`）及单函数顺序直写脱敏模板（`templates/`），面向任意业务平台动态感知当前工程已装企业 `a*` 指令集，供同级三个斜杠命令入口通过 `../xinge-rpa` 统一调用，零冗余副本。
3. **自然语言兜底路由**：当用户未输入斜杠命令、直接用自然语言提出影刀迁移、信鸽新建或投产检查需求时，本规约提供完整的三命令路由与 v2.0 闭环约束。

---

## 一、跨端路径寻址基准（`<SKILL_DIR>`）

- **定义 `<SKILL_DIR>`**：指当前被加载的 `xinge-rpa/SKILL.md` 文件所在的**绝对目录路径**。
- **强制寻址规则**：调用内置 AST 脚本、查阅参考手册或读取代码模板时，**必须始终以 `<SKILL_DIR>` 为基准拼接路径**，严禁假设用户当前工作目录（`cwd`）下存在 `scripts/`、`references/` 或 `templates/`：
  - 内置脚本：`python "<SKILL_DIR>/scripts/<script_name>.py" ...`
  - 参考手册：`<SKILL_DIR>/references/<doc_name>.md`
  - 代码模板：`<SKILL_DIR>/templates/<template_name>.tpl`

---

## 二、四条不可违背的全局执行红线

### 红线 1：严格入参门禁（缺参即追问，绝不盲扫工作区）

收到请求的第一时间，判定目标命令并核对下表**最小必填定位项**。**只要首句（含当前会话已知上下文）缺少任一必填项，严禁调用文件搜索、目录遍历或 AST 脚本盲目扫描工作区浪费 Token**，必须立即停止并按【第五节 · 模板 A】追问缺失项：

| 命令意图 | 最小必填入参 |
| :--- | :--- |
| **`/xinge-migration`** | ① **源影刀定位**：具体的 `processN.py` 文件路径，**或** `影刀工程目录 + 中文子流程名`<br/>② **目标信鸽定位**：已建好的目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录` |
| **`/xinge-create`** | ① **目标信鸽定位**：目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录`<br/>② **页面/需求或实现依据**：目标页面 URL/菜单路径（由 `chrome-devtools` MCP 接管抓包）、同目录参考 `.py`、明确纯网页 UI 步骤或接口报文（*未指定规范中文流程 KEY 或日期粒度时按页面/上下文自动推导并在交付卡片注明，不阻断追问*） |
| **`/xinge-check`** | ① **目标信鸽路径**：待检查的信鸽应用目录（如 `.../95`），或待检查的子流程 `.py` 文件路径 |

> **跨应用秒查与最小读取预算（Token 止血红线）**：
> 1. **只给平台/应用/流程中文名而未给 UUID / 19 位雪花 ID 路径时**：直接调本地脚本 `--find "<关键词>"`（0.1 秒纯读索引清单秒出精确路径），**严禁对 `ShadowBot` 或 `Xinge/project` 全目录执行 `grep`/`glob` 盲扫**；
> 2. **单应用内严格限读**：拿到 `locate_and_extract_yingdao.py` / `inspect_xinge_env.py` 摘要后，**严禁在应用目录内做全目录 `grep`/`glob` 或通读多个兄弟 `.py`**；同目录参考兄弟流程**硬上限最多只读 1 个**；
> 3. **禁翻 `a<19位数字>` 公共包内部源码**：已装公共包的公开函数签名已由 `inspect_xinge_env.py` 自动提取，严禁顺手通读 `a*` 目录源码（仅当脚本提示某陌生企业包未识别出目标函数签名时，才允许定点读取那 1 个 `.py` 的对应函数）。

### 红线 2：无歧义直出并接通，仅高风险/歧义时条件确认（零废话停顿）

对于 **`/xinge-migration`** 与 **`/xinge-create`**：
1. **默认零停顿直出并安全增量接通**：只要最小必填入参齐备、目标正式 `.py` 文件尚未存在且无业务歧义，完成只读探测/解包/抓包后，**直接生成正式业务模块 `.py` → 单文件 AST 自检清零 → 安全增量接通 `start_execute.py`（只增不改存量块，100% 沿用当前工程真实变量名与实参签名） → 全工程 AST 联调校验通过 → 输出三段式交付卡片**，不中途暂停等回复确认。（信鸽 `dete_exec_msg_sub` 后台白名单天然隔离，未在后台 `config.应用流程` 启用该 KEY 时绝不影响存量老流程。）
2. **仅以下 3 类场景停留在只读阶段，输出【第五节 · 模板 B：条件确认单】向用户确认 1 次**：
   - **覆写已有正式文件**：目标落盘路径指向已存在的正式 `.py` 文件；
   - **需新增额外独立文件**：全新空白目录需额外初始化四层应用骨架，或影刀迁移需独立迁出百行以上共享加签算法模块；
   - **无法自动决断的歧义或显式先看方案**：中文流程名模糊命中多候选、发现原流程明显口径错漏、或用户主动要求先出方案 / 宿主开启原生 `/plan` 模式。

### 红线 3：抓接口唯一锁定 `chrome-devtools` MCP（未开调试绝不死磕）& 四级去 `# TODO` 加签破局阶梯

1. **抓取接口唯一使用 `chrome-devtools` MCP 接管当前浏览器（未装主动问代装，未开调试绝不死磕）**：严禁使用其他浏览器工具/爬虫脚本，严禁执行命令行另起空白浏览器，**严禁检索或反编译前端打包混淆 JS 源码（Webpack/Vite bundle）猜测接口参数**！若检测到当前客户端未安装 `chrome-devtools` MCP，主动询问用户是否代为安装配置 `--autoConnect` 模式（详见 `references/browser-capture-workflow.md`）；若已安装但连接失败、浏览器版本低于 **Chrome 144**、未在 **`chrome://inspect/#remote-debugging`** 勾选开启或未点击「**允许（Allow）**」，**立即停止重试并清晰提示用户完成操作**，绝不死磕。
2. **四级去 `# TODO` 加签破局阶梯（必达 `S3` 判据，≤ 4 次探测硬熔断）**：遇疑似加签参数时按从轻到重四级推进（响应必须验证达 **`S3`**：有效业务 JSON 非空壳或 `PK\x03\x04` 合法表格流，警惕 `HTTP 200 + 0字节空 body` 静默风控，详见 `references/browser-capture-workflow.md` §3）：
   - **第 0 级（既有复用）**：优先定点只读 `inspect_xinge_env.py` 标出的同目录 `[推荐加签入口]`（如 `dy_sign.get_a_bogus`、`xhs_sign.sign_headers_*`）或已装企业 `a*` 包并直接 `import`；
   - **第 1 级（`R0` 消融 & 凭证溯源）**：在已登录页剥离签名/传空串并核查 Cookie/`localStorage` 可透传字段，实测达 `S3` 即省略签名产出 0 `# TODO` 成品；
   - **第 2 级（`R6` 页面主世界 XHR 原厂自动挂签）**：`R0` 被拒时，用无签名 `clean_url` 走页面主世界 XHR 验证原厂 SDK（如 `bdms`/`webmssdk`）是否自动补签并达 `S3`，命中则直接用 `page.httpsend(..., func='httpthissend', url=clean_url, filename=file_path)`（`finally` 清理 `web_data`）实现零逆向 0 `# TODO`；
   - **第 3 级（`R5` 原厂 SDK 显式借签）**：需 `page.downlaod` 或本地 `requests` 时，只读枚举页面全局签名函数（如 `window.byted_acrawler`/`window._webmsxyw`），用 3~5 行 `page.executescriptV3(...)` 实时取签（禁污染原生原型）；
   - **第 4 级（`R1` 标准摘要 vs 硬熔断留 `# TODO`）**：仅普通 MD5/SHA256/HMAC 用 `hashlib`/`hmac` 直写还原；单次任务在线探测 **≤ 4 次**（遇 429/验证码即停），**严禁拉取/反混淆大体积 JSVMP bundle 或写 `jsdom` 补环境**；前 4 级均未达 `S3` 时立即顺序留空 `# TODO`（禁嵌套 `def`、禁抛 `NotImplementedError`、禁降级 UI 点击）并在交付卡片注明已排除层级（`R0/R6/R5`），提示开发者补齐或单独用 `hello-js-reverse-skill` 构建独立 `<前缀>_sign.py`。

### 红线 4：`start_execute.py` 只增不改安全接通、禁碰 `a<19位数字>` 企业包、禁擅建 `*_utils.py`

1. **`start_execute.py` 安全增量接通铁律**：当目标目录已存在 `start_execute.py`（且用户未显式要求“暂不挂载 / 仅建临时文件”）时，**默认直接安全增量接通 `start_execute.py`**——先定点读顶部 `import` 与末尾 1 个标准调度块，**100% 沿用该工程真实变量名、分隔线与调用实参**，仅在顶部追加 `import <正式模块名>`、在调度循环末尾追加新块，**严禁改动/删除/重排任何存量调度块**，接通后强制追加 `validate_xinge_flow.py --mode project` 联调校验。
2. **禁碰企业包与禁建冗余文件**：**严禁修改或嵌套拷贝任何 `a<19位数字>` 企业公共指令集目录**，严禁导入 `a<数字>.a<数字>.*`；**严禁擅自新建 `*_utils.py`** 拆分逻辑，**严禁在信鸽应用内创建或新增 `tests/` 离线 mock 单元测试文件**，**严禁在目标信鸽应用目录内创建或遗留 `tmp*` 临时测试文件夹**（离线语法/导入验证一律在系统临时目录进行并清理；目标工程已有的本地工具模块则灵活导入复用；影刀迁移遇到百行以上独立加签算法模块经条件确认后可独立迁出复用）。
3. **目标落盘命名规范**：用户指定了具体 `.py` 则写入该文件；仅提供目标信鸽目录时，默认自动跟随既有模块前缀直接新建正式模块 **`<应用前缀>_<英文语义>.py`**（如 `dy_fund_flow_detail.py`）；仅当用户显式声明“先出临时测试文件 / 暂不挂载”时才加 `_migration_temp.py` / `_create_temp.py` 后缀并跳过挂载。

---

## 三、内置脚本 CLI 契约与按需加载资源表

### 1. 三大零依赖 Python AST 辅助脚本（`scripts/`）

```bash
# 0. 跨应用秒查（仅知平台/应用/流程中文名，不知 UUID 或 19 位雪花 ID 路径时，0.1 秒纯读索引清单定位，零源码读取）
python "<SKILL_DIR>/scripts/locate_and_extract_yingdao.py" --find "<应用名或子流程关键词>" [--root "<ShadowBot目录>"]
python "<SKILL_DIR>/scripts/inspect_xinge_env.py" --find "<平台或流程关键词>" [--root "<Xinge/project目录>"]

# 1. 定点定位并无损解包影刀子流程（兼容无 xbot_extensions 目录工程，自动追踪 processM / moduleN / magic_activities）
python "<SKILL_DIR>/scripts/locate_and_extract_yingdao.py" --file "<processN.py>" [--dump-payloads "<临时目录>"] [--json]
python "<SKILL_DIR>/scripts/locate_and_extract_yingdao.py" --project "<影刀目录>" --name "<中文子流程名>" [--dump-payloads "<临时目录>"] [--json]

# 2. 探测目标信鸽目录前缀、业务子流程入口签名/日志风格、本地可复用工具/加签模块及顶层 a* 指令集
python "<SKILL_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]

# 3. 双模式静态合规与顺序风格校验器（file 单文件静默自检 / project 投产前全链路审计）
python "<SKILL_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的子流程.py>" [--json]
python "<SKILL_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<信鸽应用目录>" [--json]
```

### 2. 按需渐进加载参考手册与模板（`references/` & `templates/`）

| 资源路径（相对于 `<SKILL_DIR>`） | 触发读取时机 |
| :--- | :--- |
| `references/xinge-conventions.md` | 编码前必读：核对 v2.0 **单函数从上至下顺序积木风格**、动态入口签名对齐、既有工具复用、加签留空 `# TODO` 规范与幂等补列契约 |
| `references/zbot-and-packs-api.md` | 核对 `zbot` SDK（含 **`page.downlaod`** 拼写、`page.httpsend`、`page.executescriptV3`、`GLV_LOG`）与常见企业 `a*` 指令包签名 |
| `references/yingdao-to-xinge-mapping.md` | 影刀迁移必读：核对闭区间/`in` 方向陷阱、`send_by_web`/`execute_javascript`、`moduleN`/`magic_activities` 与扩展映射 |
| `references/browser-capture-workflow.md` | 新建流程通过 `chrome-devtools` MCP 接管当前浏览器抓包时必读（含防死磕门禁） |
| `templates/flow_http_export.py.tpl` | **全新空白应用（无既有兄弟代码参考）时【强制必读】**：单函数顺序直写 HTTP 查询/导出/轮询或 `page.downlaod`/`page.httpsend` 标准模板 |
| `templates/flow_ui_automation.py.tpl` | **全新空白应用且属纯 UI 交互场景时【强制必读】**：单函数顺序直写 `zbot.zweb` (`XPATH`/`ZPATH`) 页面交互导出标准模板 |
| `templates/app_scaffold/*.tpl` | 用户显式要求初始化应用框架，**或全新空白应用缺 `global_data.py`/`start_execute.py` 且经条件确认单用户同意一并初始化时读取** |

---

## 四、v3.0 纵道原生编码铁律（跨模型去口音硬锁）与三条命令执行要点

### 1. `/xinge-migration` 与 `/xinge-create` 共用 v3.0 编码铁律
1. **跨模型去口音硬锁（消除 GPT 防御体操 / DeepSeek 碎片化 / Claude 过度封装）**：
   - **零类型注解、零 `class`、零嵌套 `def`、禁写 `if __name__ == '__main__':`**：严禁 `from __future__ import annotations`、`from typing import ...`、类型注解（`: str` / `-> bool`）、冗余 `class` / `@dataclass`、函数内套娃定义嵌套闭包函数（`MODEL_ACCENT_NESTED_DEF`）以及业务子流程写 `if __name__ == '__main__':`（`MODEL_ACCENT_MAIN_GUARD`）；
   - **零过度防御体操 & 禁开头网关式入参体检**：不在入口前 25 行写 `.isoformat() !=` / `first > last` / `not account` 等校验体操（`MODEL_ACCENT_INPUT_VALIDATION`）；严禁密集 `isinstance(..., bool)`、严禁 `zipfile.ZipFile` 拆包验 `.xlsx`（仅真实 `.zip` 路径/URL 字面量豁免）、严禁 `NamedTemporaryFile` / `TemporaryDirectory`；
   - **子流程主干裸奔抛错 + 5 锚点里程碑日志**：不给普通业务步骤层层套 `try...except`，失败直抛带 `[阶段名]` 与 `[:200]` 截断的 `raise ValueError(...)`，严禁裸 `except: pass`（`PY002`）；日志覆盖开跑/跳过、异步提交含 `task_id`、轮询降噪（**禁日志直打未截断 `.text` 防 `MT003`**）、文件落盘含字节数、补列入库含总行数；
   - **顶层极简 + 顺序直写 + 粒度判据**：模块顶层仅保留中文 docstring、实际用到的 `import`（防 `MT002`）、`web = zweb()` 与可选 `FLOW_NAME`（影刀迁移优先采用 `locate_and_extract_yingdao.py` 反查出的 `upstream_flow_keys` 作为 `FLOW_NAME` 与 `start_execute.py` 的 `curr_process`，切勿用带 `（分天）` 的子流程标题覆盖真实后台短 KEY）；常规流（`<250` 行）在单个入口函数内按 `# 1.`~`# 6.` 顺序直写；明细自带日期列或区间汇总优先整段一次导出，无日期列日报按天拆循环（**必须基于入参 `start_date, end_date` 用 `opt_difference_date` + `opt_increment_datetime` 正序闭区间循环，严禁照搬/遍历 `GLV_Z['_glv_日期对象']` 防 `back` 补数漏首尾日 Bug，严禁倒序循环**）；
   - **【选项 A】单次辅助流拍平内联**：影刀被调同包 `processM.py`、小型 `moduleN.py` / `magic_activities/*.py` 仅调用 1 次时直接拍平内联进 `start()`（百行以上独立加签算法模块经条件确认后可独立迁出复用）；迁移严禁擅自加原流程没有的空表拦截。
2. **动态对齐已有工程 & 全新空白应用统一规范**：
   - 已有工程：严格对齐 `inspect_xinge_env.py` 探测到的入口函数名/多参签名（兼容自定义入口名）、日志风格与本地既有模块（`dy_sign.py`、`douyin_utils.py`、`*_http.py`、`*_stat_record.py` 等）；
   - **全新空白应用（`is_blank_new_app: true`）**：**必须强制读取** `templates/flow_http_export.py.tpl`（或 UI 模板）并 1:1 复刻内嵌「信鸽标准单函数黄金代码骨架」——默认 5 参数 `def start(start_date, end_date, account, shop_name, flow_name):`、默认日志 **`GLV_LOG.p().info/warning/error`**（配合 `global_data.py` 的 `zbot.log.init_log(pm)` 底层 100% 互通且过 `RP002-A`）、地道变量名 `_zd_flow_result` / `zd_directory` / `tem_date` / `execute_tag` / `zd_file_name` / `add_col`；缺骨架或基础包 `a8509353705923231744` 时触发条件确认单主动询问初始化。
3. **语义陷阱、公共包必崩雷与客户端官方 `v1.0.30` 门禁前置**：
   - 影刀陷阱：`range_iterator(start, stop, step)` 闭区间 → `range(int(start), int(stop) + 1, int(step))`；`workflow.test(op1, "in", op2)` → `op2 in op1`；`zbot.text.extract_content` 未命中返回 `''`；
   - SDK 必崩防呆：**下载前用 `if os.path.exists(file_path): os.remove(file_path)` 极简清理同名旧文件**（防 `page.downlaod` 异步轮询误判旧文件，严禁为此引入 `uuid4` 临时文件替换体操）；**`page.downlaod(...)`**（拼写固定 `downlaod`，异步落盘须轮询文件存在且大小 `> 0`）；`page.httpsend(..., func='httpthissend')`（**每次调用，含 `filename=` 下载，均在 `finally` 中配对 `page.web_data.pop('data', None)`** 防字典污染）；`page.wait_element` 等消失必传 **`waitType=1`**；`execute_javascript` → `page.executescriptV3(...)`；动态 UA 用 **`page.get_user_agent()`** 并**移除抓包残留的硬编码 `sec-ch-ua*` 请求头**（防 `SC002`）；
   - 公共包必崩雷：**`add_excel_col(...)` 严禁无守卫传 `flow_key=flow_name`（未配 `mteReplace` 必抛 `AttributeError`，须省略或传 `flow_key=''`）与 `end_excel=True`（必抛 `TypeError`）**；必须解包 `zd_row_count, zd_gauge_data = add_excel_col(...)` 并透传 `data_storage(table_row_sum=zd_row_count, table_head_data=zd_gauge_data)`（`RP004-J/K`）；`get_file_name` 须含 `{flow_name}` 在前、`{shop_name}` 在后（`RP004-I`）；分日 `execute_tag` 须按 `account-shop_name-flow_name-...` 顺序（`RP004-F`）；路径拼接用 `os.path.join`（防 `MT001`）。
4. **返回契约、底部全注释测试块与强制返工闭环**：
   - `page.goto(...)` 后保留 `time.sleep(3~5)`；临时 `web.open` 放 `try...finally: page.close()`；**业务入口默认返回明确布尔值 `True`/`False`，严禁漏写 `return` 隐式返回 `None`**（仅目标 `start_execute.py` 已具备 `is None` 三态分支时可按契约显式 `return None`）；
   - **禁写 `if __name__ == '__main__':`，底部统一写「零改业务正文」双模式免 `param` 单测桩（紧贴 `#` 无空格）**：模式 A 用 `GLV_Z.update(...)` + `save_msg = lambda ...` 免后台 `param` 直测下载补列，模式 B 填 `BASE65:` 测完整入库（测试 `import` 放注释块内防 `MT002`，提交前须重新全部 `#` 注释防导入期误执行）；
   - 交付前强制运行 `validate_xinge_flow.py --mode file --json`，凡命中任何 `ERROR`、`MODEL_ACCENT_*`、`MT002_*`、`MT003_*`、`RP004_*`、`EXCESSIVE_*` 或 `SC002_*` **必须当场返工重写直至清零**；安全增量接通 `start_execute.py` 后紧接着运行 `validate_xinge_flow.py --mode project --xinge "<目标目录>" --json` 验证挂载联调零新增问题。

### 2. `/xinge-check` 投产前全链路审计与客户端门禁预判要点
纯只读运行 `validate_xinge_flow.py --mode project --xinge "<信鸽应用目录>"`（或 `--mode file`），采用 **“新严老宽”双档分级**：动态反推任意合法入口名与局部 `save_msg` 包装函数、零误报豁免存量历史习惯，同时前置输出 **「信鸽客户端官方审查（`v1.0.30`）门禁预判」**（含 `RP002`、`RP003` `shop_unique_tag`、`RP004`、`PY001/002/006/008`、`SC002` 与 SDK 必崩雷）。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

- **迁移缺参**：追问 ① **源影刀定位**（`processN.py` 或 `影刀目录 + 中文流程名`）+ ② **目标信鸽定位**（目录或 `.py`），附示例 `/xinge-migration 把 D:\Yingdao\JST_App 里的「报表-快递分析-快递运费计算」迁移到 D:\Xinge\JST_95`。
- **新建缺参**：追问 ① **目标信鸽定位**（目录或 `.py`）+ ② **页面/需求或实现依据**（目标 URL/菜单路径、同目录参考 `.py`、纯 UI 步骤或接口报文），附示例 `/xinge-create 目标目录 D:\Xinge\App_35，网址 https://example.com/report，选择自定义日期下载数据`。
- **检查缺参**：追问 **目标信鸽路径**（应用目录或 `.py`），附示例 `/xinge-check D:\Xinge\JST_95`。

### 模板 B：条件确认单模板（仅命中红线 2 的高风险/歧义条件时输出）

```markdown
### 执行前确认（命中：<覆写已有正式文件 / 需新增骨架或共享加签模块 / 存在歧义需拍板>）

- **路径映射**：`<源影刀文件路径 或 实现依据简述>` → `<目标信鸽落盘完整路径>`
- **待确认事项**：<1~2 行明确列出需用户拍板的点，例如：是否覆写已有正式文件 / 是否一并初始化应用骨架或独立迁出加签模块 / 多候选流程择一>
- **拟执行概要**：<2~3 行单 `start()` 顺序直写步骤概要>

回复**确认**（或告知你的选择）后我将立即生成代码、安全增量接通 `start_execute.py` 并完成双模静态合规自检。
```

### 模板 C：紧凑三段式交付卡片模板（单文件自检 + 全工程挂载校验通过后输出）

````markdown
### ① 落盘路径与 `start_execute.py` 接通摘要
- **已生成正式模块**：`<目标正式模块完整路径>`（已对齐目标工程入口签名并通过 `validate_xinge_flow.py --mode file` 静态合规自检，`0 ERROR, 0 WARN`）
- **已安全增量接通 `start_execute.py`**：已在顶部新增 `import <正式模块名>`，并在 `start_execute.py` 第 `L<起>~L<止>` 末尾追加调度块（精确挂载流程 KEY：`curr_process='<流程中文KEY>'`，存量调度块零改动，已通过 `--mode project` 联调校验）
  *（注：若用户显式要求暂不挂载或目标为空白无 `start_execute.py` 目录，则在此改为标注“未改 `start_execute.py`”并按当前工程真实变量名给出挂载片段。）*
- **实现与自动加固摘要**：<1~2 行说明复用本地工具/顺序拍平、动态替换抓包时间戳与租户 ID、轮询与下载加固；若含待补加签 `# TODO` 请在此**加粗标出行号**，提醒补齐加签后再于后台开启该流程 KEY。>

### ② IDE 刷新、双模式免 `param` 单测与本机环境预检
- **刷新 IDE 文件树**：请先在**信鸽客户端 IDE 刷新项目文件树**，确认新 `.py` 模块与 `start_execute.py` 变更均已被识别（确保同步上传云端）。
- **零改业务正文双模式单测**：底部已预置紧贴 `#` 无空格的 `### 测试` 双模式调试桩（模式 A 免后台 `param` 零改正文直测下载补列；模式 B 填 `BASE65:` 测完整入库；禁写 `if __name__ == '__main__':`，测完须全部重新 `#` 注释）。
- **本机单测环境预检**：<转述 `inspect_xinge_env.py` 检出的 WPS COM / Node `>= v22` 预警，无预警则注明无异常。>
- **端到端联调**：在信鸽后台 `config.应用流程` 填入 `<流程中文KEY>` 后，即可直接通过 `main.py` → `start_execute.py` 完整跑通。

### ③ 信鸽后台与环境核对清单
- **账号流程开关（`config.应用流程`）**：确认已添加 `<流程中文KEY>`（与 `start_execute.py` 中 `curr_process` 100% 一致；未配置前后台白名单默认跳过，不影响存量流程）。
- **入库与观远 BI 配置（`info.otherData`）**：核对 `<流程中文KEY>` 表配置与 `<流程中文KEY>_unique` 观远 24 位 `dsId`。
- **依赖与联调核对**：<注明无额外 `pip` 依赖，或列出新增第三方包及待开发者补充加签 `# TODO` 联调项>。
````
