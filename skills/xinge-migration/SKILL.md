---
name: xinge-migration
description: >-
  Migrate Yingdao (影刀 / ShadowBot / xbot / xbot_visual) RPA sub-flows, nested helper processes, and custom modules into standalone, top-to-bottom sequential Xinge (信鸽 / zbot) Python sub-flow files.
  Trigger immediately when the user invokes `/xinge-migration`, `xinge-migration`, or `xinge-migrate`, or asks to convert a Yingdao `processN.py` or Chinese sub-flow into Xinge Python code.
---

# `/xinge-migration` — 影刀子流程无损迁移至信鸽 RPA 规约（v3.0 纵道原生风格 & 跨模型硬锁版）

本命令将指定的影刀（ShadowBot / `xbot_visual`）业务子流程（含其调用的同包辅助流、自定义 Python 模块 `moduleN` / `magic_activities` 与扩展指令逻辑）按**信鸽生产级「单函数 `def start(...)` 从上至下顺序可读积木风格」**无损迁移为独立的信鸽 Python 子流程文件。

---

## 一、共享核心底座寻址（`<CORE_DIR>`）与完整性自检

本入口 Skill 与同级共享底座目录 `xinge-rpa` 协同工作（所有 AST 脚本、参考手册与标准代码模板唯一托管于 `xinge-rpa` 中）：

- **`<THIS_SKILL_DIR>`**：当前被加载的 `xinge-migration/SKILL.md` 文件所在的绝对目录。
- **`<CORE_DIR>`**：`<THIS_SKILL_DIR>/../xinge-rpa` 解析后的**绝对目录路径**（例如 `~/.agents/skills/xinge-rpa`、`~/.claude/skills/xinge-rpa` 或 `<repo>/skills/xinge-rpa`）。
- **前置底座检查**：首次调用脚本或读取手册前，若检测到 `<CORE_DIR>/scripts/` 目录不存在，**请立即停止并友好提示用户**：
  > 检测到同级共享底座目录 `xinge-rpa` 未安装（缺少 `<CORE_DIR>/scripts/`）。请将仓库 `skills/` 下的 `xinge-rpa` 核心底座与三个斜杠命令目录一并安装到同一 `skills/` 目录（或执行 `npx skills add XXXOUXINGYU/xinge-skill -g` 整仓安装）。
- **强制寻址规则**：严禁假设用户当前工作目录（`cwd`）下存在 `scripts/`、`references/` 或 `templates/`，一切内置资源均以 `<CORE_DIR>` 拼接绝对路径访问。

---

## 二、三条不可违背的全局执行红线

### 红线 1：严格入参门禁（缺参即追问，绝不盲扫工作区）

收到请求的第一时间核对以下**两项最小必填定位入参**。**只要首句（含当前会话已知上下文）缺少任一项，严禁调用文件搜索、目录遍历或 AST 脚本盲目扫描工作区浪费 Token**，必须立即停止并输出【第五节 · 模板 A】追问缺失项：
1. **源影刀定位**：具体的 `processN.py` 文件路径，**或** `影刀工程目录 + 中文子流程名`（若用户仅提应用名/子流程中文名而未贴 UUID 路径，可直接用 `locate_and_extract_yingdao.py --find "<关键词>"` 0.1 秒跨应用定位；唯一命中即直走，多候选再确认）。
2. **目标信鸽定位**：已建好的目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录`（若仅提平台/应用简称而未贴 19 位雪花 ID 路径，可直接用 `inspect_xinge_env.py --find "<平台/关键词>"` 0.1 秒定位）。

> **最小读取预算（Token 止血红线）**：严禁对 `ShadowBot` 或信鸽应用执行全目录 `grep`/`glob`；拿到两份脚本摘要后，信鸽同目录兄弟流程**硬上限最多只读 1 个**，且**严禁翻阅 `a<19位数字>` 公共包内部源码**（仅脚本未识别出某陌生包签名时才定点读那 1 个函数）。

### 红线 2：无歧义直出并接通，仅高风险/歧义时条件确认（零废话停顿）

1. **默认零停顿直出并安全增量接通**：只要源/目标定位齐备、目标正式 `.py` 尚未存在且无业务歧义，完成只读解包与环境探测后，**直接生成正式业务模块 `.py` → 单文件 AST 自检清零 → 安全增量接通 `start_execute.py`（只增不改存量块） → 全工程 AST 联调校验通过 → 输出三段式交付卡片**，不中途暂停等回复确认。
2. **仅以下 3 类场景停留在只读阶段，输出【第五节 · 模板 B：条件确认单】向用户确认 1 次**：
   - **覆写已有正式文件**：用户指定或推导出的落盘路径指向已存在的正式 `.py` 文件；
   - **需新增额外独立文件**：目标目录为空白新应用需一并初始化四层入口骨架，或源影刀含**百行以上独立共享加签算法模块**需单独迁出；
   - **无法自动决断的歧义或显式先看方案**：中文子流程名模糊命中多个候选、发现原影刀流程存在明显配置错漏/口径分歧，或用户主动要求先看方案 / 宿主开启原生 `/plan` 模式。

### 红线 3：`start_execute.py` 只增不改安全接通、禁碰 `a<19位数字>` 公共包、禁擅建 `*_utils.py`

1. **默认安全增量接通 `start_execute.py`（只增不改存量块）**：
   - 当目标目录已存在 `start_execute.py` 且用户未显式要求“暂不挂载 / 仅建临时文件”时，新模块通过 `--mode file` 自检后，**立即安全增量接通 `start_execute.py`**；
   - 挂载前按 `inspect_xinge_env.py` 报告给出的参考行号，定点读取 `start_execute.py` 顶部 `import` 区与末尾 1 个标准调度块，**100% 复刻该工程真实的局部变量名（如 `shop_tag`/`gate`/`flow_key` 或 `shop_unique_tag`/`result`/`zd_opt_key`）、分隔线风格与实参列表**，只在顶部追加 `import <正式模块名>`、在调度循环末尾追加新块，**严禁修改、删除或重排任何已有子流程块**；
   - **`curr_process` 流程中文 KEY 首选上游主控真实 KEY**：优先采用 `locate_and_extract_yingdao.py` 反查出的 `upstream_flow_keys` 作为 `FLOW_NAME` 与 `start_execute.py` 的 `curr_process`（切勿盲目用带 `（分天）` 等后缀的子流程标题覆盖上游主控真实后台短 KEY）；无上游反查结果时再对齐同工程既有命名风格并防重名，同时运行 `validate_xinge_flow.py --mode project` 验证全链路联调通过。
2. **严禁触碰 `a<19位数字>` 企业公共指令集目录**：严禁修改、新增或嵌套拷贝任何 `a*` 企业公共包目录，严禁导入嵌套路径 `a<数字>.a<数字>.*`。
3. **目标落盘命名与单文件边界**：
   - 用户已指定具体目标 `.py` 文件路径 → 直接写入该文件；
   - 用户仅提供目标信鸽应用目录、未指定具体文件名 → 默认自动跟随该目录既有业务模块前缀风格（如 `p_`、`r_`、`sycm_`、`dy_`、`taobao_`、`jzt_`、`xhs_`；无既有前缀时按语义取 `p_`/`r_`/`flow_`），直接新建正式模块 **`<应用前缀>_<英文语义>.py`**（例：`dy_fund_flow_detail.py`）；仅当用户显式要求“先出临时测试文件 / 暂不挂载”时才加 `_migration_temp.py` 后缀并跳过 `start_execute.py` 挂载；
   - **严禁擅自新建 `*_utils.py`** 拆分业务代码，**严禁在信鸽应用目录内创建或新增 `tests/` 离线 mock 单元测试文件**（即便目录已有历史 `tests/` 也不跟风新增），**严禁在目标信鸽应用目录内创建或遗留 `tmp*` 临时测试文件夹**（离线语法/导入验证一律在系统临时目录进行并清理）；对目标工程**已存在**的本地工具/加签模块则灵活导入复用；
   - **唯一例外（大型独立加签模块迁移）**：若源影刀工程自带**百行以上独立的平台加签/加密算法模块**（如 `xhs_sign.py`、`dy_sign.py`），通过【模板 B：条件确认单】显式列明并经用户确认后，允许作为独立共享模块一并迁出至目标目录供全应用复用，不强行拍平塞进单个子流程。

---

## 三、内置脚本 CLI 契约与按需加载资源（基于 `<CORE_DIR>`）

### 1. 必用 AST 辅助脚本

```bash
# 0. 跨应用秒查（仅知中文应用/流程名，不知 UUID 或 19 位雪花 ID 时，0.1 秒纯读索引清单定位）
python "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --find "<应用名或子流程关键词>" [--root "<ShadowBot目录>"]
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --find "<平台或流程关键词>" [--root "<Xinge/project目录>"]

# 1. 定点定位并无损解包源影刀子流程（支持无 xbot_extensions 目录工程、自动追踪 processM / moduleN / magic_activities）
python "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --file "<processN.py>" [--dump-payloads "<临时目录>"] [--json]
python "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --project "<影刀目录>" --name "<中文子流程名>" [--dump-payloads "<临时目录>"] [--json]

# 2. 探测目标信鸽目录前缀、业务子流程入口签名/日志风格、本地可复用工具/加签模块及顶层 a* 指令集
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]

# 3. 双模式静态合规与联调校验（先 --mode file 单文件清零，接通 start_execute.py 后再跑 --mode project 验证挂载）
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的正式模块.py>" [--json]
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<目标信鸽应用目录>" [--json]
```
> **重要**：当源流程含 `rest_request` 复杂表单或百列 `rpt_config` JSON 时，务必向 `locate_and_extract_yingdao.py` 传入 `--dump-payloads "<系统或会话临时目录>"`（切勿写入用户源码或样本目录），直接读取导出的独立 UTF-8 `.json` 文件获取完整列配置，杜绝手抄漏列。

### 2. 按需查阅参考手册与标准模板

| 资源路径 | 读取时机 |
| :--- | :--- |
| `<CORE_DIR>/references/yingdao-to-xinge-mapping.md` | 核对 `xbot_visual` 闭区间/`in` 方向陷阱、`send_by_web`/`execute_javascript` 映射、`moduleN`/`magic_activities` 及扩展字典 |
| `<CORE_DIR>/references/xinge-conventions.md` | 核对 v2.0 **单函数从上至下顺序积木风格**、动态入口签名对齐、既有工具复用、加签留空 `# TODO` 框架规范与幂等补列契约 |
| `<CORE_DIR>/references/zbot-and-packs-api.md` | 核对 `zbot` SDK（含 **`page.downlaod`** 拼写、`page.httpsend`、`page.executescriptV3`、`GLV_LOG`）与常见企业 `a*` 指令集精确签名 |
| `<CORE_DIR>/templates/flow_http_export.py.tpl` | **全新空白应用（无既有兄弟代码参考）时【强制必读】**：单函数顺序直写 Cookie/会话 + HTTP 导出/轮询或 `page.downlaod`/`page.httpsend` + 加列 + 入库标准模板 |
| `<CORE_DIR>/templates/flow_ui_automation.py.tpl` | **全新空白应用且属纯 UI 交互场景时【强制必读】**：单函数顺序直写 `zbot.zweb` (`XPATH`/`ZPATH`) 页面交互 + 下载落盘 + 加列 + 入库标准模板 |
| `<CORE_DIR>/templates/app_scaffold/*.tpl` | 目标目录为全新空白应用（缺 `global_data.py` / `start_execute.py`）且经条件确认单用户同意一并初始化工程骨架时读取 |

---

## 四、精确分步执行 SOP

- **Step 1 · 入参门禁**：核对「源影刀定位」+「目标信鸽定位」。缺项立即输出【模板 A】追问并终止本轮。
- **Step 2 · 只读解包与目标环境探测**：
  1. 运行 `locate_and_extract_yingdao.py`（带 `--dump-payloads "<临时目录>"`）；若 `--name` 未精确命中返回模糊候选列表，列出候选请用户确认。
  2. 并行运行 `inspect_xinge_env.py --xinge "<目标信鸽路径>"`，重点记录三项环境事实：
     - 目标工程既有**业务子流程入口签名**（如聚水潭/生意参谋 5 参数、抖店/淘宝商家 7 参数、电商罗盘 9 参数、京准通 `collect(...)` 等）与**主流日志写法**（`GLV_LOG.p().info/warn/error` 或 `zbot.log.info/warning/error`）；
     - 目标目录**已有的本地工具/加签模块**（如 `dy_sign.py`、`douyin_utils.py`、`jzt_http.py`、`taobao_utils/` 等公开函数）；
     - 目标工程已安装的顶层 `a*` 公共指令集；
     - **【全新空白应用零参考防跑偏规则】**：若探查显示目标信鸽目录**无任何既有业务子流程（`is_blank_new_app: true`）**，**必须强制读取** `<CORE_DIR>/templates/flow_http_export.py.tpl`（或 UI 模板）并严格复刻下方内嵌的「**信鸽标准单函数黄金代码骨架**」（严禁跳过 `.tpl` 凭通用 Python 习惯自由发挥！）；若同时缺少 `global_data.py` / `start_execute.py` 或未检测到基础流程包 `a8509353705923231744`，触发 Step 3 条件确认单主动询问是否一并初始化四层应用入口骨架，并提醒在信鸽 IDE 引入基础流程指令集。
  3. 分段读取源 `processN.py`、脚本追踪出的被调同包 `processM.py` / `moduleN.py` / `magic_activities/*.py`，以及 `<CORE_DIR>/references/` 下三份迁移手册（必要时**最多只读 1 个**同目录兄弟业务流程文件对齐风格；**严禁通读多个兄弟 `.py` 或翻阅 `a*` 公共包内部源码**）。
- **Step 3 · 条件确认闸门（无歧义直接跳过进入 Step 4）**：确定正式落盘路径（未指定 `.py` 则定名为 `<前缀>_<英文语义>.py`；仅显式声明暂不挂载时加 `_migration_temp.py`）。**若无红线 2 所列高风险/歧义情况，直接跳过本步进入 Step 4 落盘生成**；仅当目标指向已有正式 `.py` 文件、需新增额外独立文件（空白应用骨架 / 百行以上共享加签模块）、中文名多候选/源流程口径有歧义或用户显式要求先看方案时，按【模板 B】输出 1 次条件确认单并等待回复。
- **Step 4 · 单函数顺序直写代码生成（v3.0 纵道原生风格 & 跨模型去口音硬锁）**：
  - **跨模型风格统一铁律（无论底层是 GPT/Codex、Claude、DeepSeek 还是 Gemini，必须产出同一种地道贵司代码风格）**：
    1. **去模型口音硬禁区（AST 强拦截，违者打回重写）**：
       - 严禁 `from __future__ import annotations`、`from typing import ...`、任何参数/返回/变量类型注解（`: str` / `-> bool`）、冗余 `class` / `@dataclass`、函数内嵌套 `def` 闭包以及在业务子流程写 `if __name__ == '__main__':`；
       - 严禁过度防御体操与开头网关式入参体检：不堆密集 `isinstance(..., bool)` 类型链，不在入口前 25 行写 `.isoformat() !=` / `not account` 等校验，严禁手写 `zipfile.ZipFile` 验 `.xlsx` 内部 XML，严禁 `NamedTemporaryFile` / `TemporaryDirectory` 原子落盘包装（确认文件存在且 `os.path.getsize(file_path) > 0` 即可）；
       - 坚持贵司原生**“子流程主干裸奔抛错，外层 `start_execute.py` 重试”**：不给普通业务步骤层层套 `try...except`（仅 `zbot.excel` / 临时页签用 `try...finally` 释放资源，或可选统计模块降级 warning），失败直抛带 `[阶段名]` 与 `[:200]` 截断的 `raise ValueError(...)`，严禁裸 `except: pass` 静默吞错（`PY002`）；
       - 模块顶层极简：仅保留中文 docstring、实际用到的 `import`（严禁为底部注释测试块多写顶层导入防 `MT002`）、`web = zweb()` 与可选的 `FLOW_NAME` 常量；常规流（`<250` 行）全部在单个入口函数内按 `# 1.`~`# 6.` 顺序直写（零单次 `_xxx()` 私有函数；仅 `>=250` 行超复杂流允许少量清晰阶段函数）；
    2. **【选项 A】辅助子流程与自定义模块拍平内联规则（含大型加签库例外）**：对于同工程被调辅助子流程 `processM.py`、小型自定义模块 `moduleN.py` / `magic_activities/*.py` 或无公共包对应的 `xbot_extensions` 逻辑，只要在当前文件内**仅调用 1 次**，**必须按执行顺序直接拍平内联进 `start()` 对应步骤位置**（准确还原 `finally: args["out"] = ...` 出参变量）；仅当同一多步逻辑块重复调用 `>= 2` 次才可抽局部辅助函数；若依赖源影刀**百行以上独立加签算法模块**（如 `xhs_sign.py`），经条件确认单确认后允许独立迁出复用；
    3. **动态对齐入口签名、日志与忠实还原业务口径（不擅自加戏）**：入口函数名、参数列表及日志调用必须与 `inspect_xinge_env.py` 探测到的 `start_execute.py` 及兄弟流程严格一致（空白新目录默认 5 参数 `start()` + `GLV_LOG.p().info/warning/error`）；目标目录已有的 `dy_sign.py`、`xhs_sign.py`、`*_utils.py`、`*_http.py`、`*_stat_record.py` 等本地方法合适即直接导入调用；**严禁未经确认擅自新增源影刀流程不存在的“空表跳过不入库”等额外业务拦截**（发现原流程明显配置错漏时触发条件确认单征询用户确认）；
    4. **规避影刀高危语义陷阱、SDK/公共包必崩雷与官方审查 `v1.0.30` 门禁契约**：
       - 影刀语义：`range_iterator(start, stop, step)` 为闭区间 → `range(int(start), int(stop) + 1, int(step))`；`workflow.test(op1, "in", op2)` → `op2 in op1`；`zbot.text.extract_content` 未命中返回 `''`；**影刀 `glv['_glv_日期对象']` 分天循环必须转为基于入参 `start_date, end_date` 的 `zbot.date.opt_difference_date` + `opt_increment_datetime` 正序闭区间循环**（严禁照搬 `GLV_Z['_glv_日期对象']` 防 `back` 补数漏首尾日/空列表 Bug，严禁倒序循环）；
       - SDK 防呆：`rest_request(..., send_by_web=True)` → `page.httpsend(..., func='httpthissend')`（**每次 `page.httpsend`，含 `filename=` 下载，均在 `finally` 中配对 `page.web_data.pop('data', None)`** 防字典污染）；`execute_javascript` → `page.executescriptV3(...)`；**下载前用 `if os.path.exists(file_path): os.remove(file_path)` 极简清理同名旧文件**（防 `page.downlaod` 异步轮询误判旧文件，严禁为此引入 `uuid4` 临时文件替换体操；若导出接口异常时可能以 HTTP 200 返回 JSON/HTML 错误包，落盘后可用 2 行原生字节头读取 `open(file_path, 'rb').read(64)` 检查非 `b'{'`/`b'<'` 开头，报错直抛 `ValueError` 防假 `.xlsx` 挂死 WPS，严禁引入 `zipfile` 体操）；**浏览器原生下载拼写固定 `page.downlaod(url=..., path=..., file_name=...)`**（异步写盘须轮询文件存在且大小 `> 0`；OSS/CDN 外部签名直链优先走 `page.downlaod` 避免向第三方域错发平台 Cookie）；`wait_element` 等消失必传 **`waitType=1`**；动态 UA 用 **`page.get_user_agent()`** 并**移除抓包残留的硬编码 `sec-ch-ua*` 请求头**（防 `SC002` 版本不一致）；异步导出历史轮询必须**先按 `download_id` 匹配再判状态（防列表首条他人在跑任务误 `break` 超时）**；
       - 公共包必崩雷与 `RP004`：**`add_excel_col(...)` 严禁无守卫传 `flow_key=flow_name`（未配 `mteReplace` 必崩，须省略或传 `flow_key=''`）与 `end_excel=True`**；必须解包 `zd_row_count, zd_gauge_data = add_excel_col(...)` 并透传 `data_storage(table_row_sum=zd_row_count, table_head_data=zd_gauge_data)`；`get_file_name` 须含 `{flow_name}` 在前 `{shop_name}` 在后；分日 `execute_tag` 须严格按 `account-shop_name-flow_name-...` 顺序；路径拼装用 `os.path.join`（防 `MT001`）；
       - `page.goto(...)` 后留 `time.sleep(3~5)`；**业务入口默认返回明确布尔值 `True` / `False`，严禁漏写 `return` 隐式返回 `None`**（仅目标 `start_execute.py` 存在 `is None` 三态分支时可按工程契约显式 `return None`）；
    5. **涉及加签积木的清晰职责边界（既有入口果断复用，无现成实现才留空 `# TODO`）**：先查 `inspect_xinge_env.py` 标出的同目录 `[推荐加签入口]`（定点只读几十行定义直接 `import` 对接复用）、当前工程已装企业 `a*` 指令集或源影刀自带可迁出加签模块；**仅当均无现成实现时才留空 `# TODO: 请开发者在此补充 <参数名> 加签逻辑`**（严禁自行硬解、退化为 UI 点击、套娃嵌套 `def` 或抛 `NotImplementedError`）；
    6. **5 锚点里程碑日志、净化硬编码与双模式免 `param` 单测桩**：按开跑/跳过、异步提交含 `task_id`、轮询降噪（**禁日志直打未截断 `resp.text`** 防 `MT003`）、文件落盘含字节数、补列入库含总行数打关键日志；剥离抓包写死 `ts___`/`_t` 与租户 ID，100% 保留导出列；`requests.*` 传 `timeout=30`/`120`；临时 `web.open(...)` 置于 `try...finally: page.close()`；严守 `deter_exe_msg == True`、`folder_create`、`get_file_name`、单日 `'RPA日期': "'" + target_date`、`data_storage`、`save_msg`；**禁写 `if __name__ == '__main__':`**，底部统一写**紧贴 `#` 无空格**的 `### 测试` 双模式免 `param` 调试桩（模式 A `GLV_Z.update(...)` + `save_msg = lambda ...` 零改正文测下载补列；模式 B 启用 `paramItal` 测完整入库；测试用 `import` 放注释块内防 `MT002`，提交前必须全注释）。
- **Step 5 · 单文件 AST 自检、安全增量接通 `start_execute.py` 与全工程联调校验**：
  1. 运行 `validate_xinge_flow.py --mode file --path "<生成的.py>" --json`；**只要输出含任何 `[ERROR]`、`MODEL_ACCENT_*`、`MT002_*`、`RP004_*`、`EXCESSIVE_*` 或 `SC002_*`，必须立刻就地返工重写并重跑直至清零**（并清理 `--dump-payloads` 临时目录）。
  2. 若目标目录存在 `start_execute.py` 且用户未显式要求“暂不挂载 / 仅建临时文件”：按 `inspect_xinge_env.py` 给出的参考行号定点读取 `start_execute.py` 顶部 `import` 区与末尾 1 个标准调度块，**只增不改存量块**地追加 `import <正式模块名>` 与末尾调度块（100% 沿用该工程真实变量名与实参签名，精确对齐 `curr_process` 流程中文 KEY）。
  3. 接通完毕后紧接着运行 `validate_xinge_flow.py --mode project --xinge "<目标信鸽应用目录>" --json`，核验新增模块导入存在性、调用签名动态匹配与幂等闭环无新增 `[ERROR]`。
- **Step 6 · 三段式交付**：按【模板 C】输出紧凑三段式交付卡片。

### 附：信鸽标准单函数黄金代码骨架（全新空白应用零参考时的强制风格锚点）

当迁入的目标信鸽目录是**全新空白应用（无任何既有兄弟子流程代码可参考）**时，生成的代码结构、顶层极简度、步骤注释粒度、信鸽地道变量名（`_zd_flow_result`、`zd_directory`、`tem_date`、`execute_tag`、`zd_file_name`、`add_col`）与底部全注释调试块**必须 1:1 严格复刻以下黄金骨架**（只填业务逻辑，不改骨架形状、不加类型注解与防御体操；迁入已有工程时则将入口签名与日志写法动态对齐该工程既有约定）：

```python
'''
示例平台-报表模块-原中文子流程名
'''
import os
import time
import zbot.date
from zbot.zweb import zweb
from zbot.by import GLV_Z, GLV_LOG, DateOptType, DateOptMode
from a8509353705923231744.tool.Tools import get_file_name
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.data_module import data_storage
from a8509353705923231744.message_module import deter_exe_msg, save_msg

# 顶层极简：仅保留 web = zweb()（严禁类型注解、严禁多余全局常量、严禁拆单次 _xxx() 私有函数）
web = zweb()


def start(start_date, end_date, account, shop_name, flow_name):
    _zd_flow_result = True

    # 1. 获取当前已登录网页并提取会话凭证（动态读取 UA 防 SC002，严禁写死租户/店铺 ID）
    page = web.get_current_page()
    page.goto('https://example.com/report/list')
    time.sleep(5)
    ck = page.get_cookies()
    cookie_str = ck.str
    user_agent = page.get_user_agent()

    # 2. 创建本地标准归档目录并计算分天循环次数
    zd_directory = folder_create(
        directory=GLV_Z['_glv_directory'], date=end_date, data_platform='示例平台', data_module='报表'
    )
    days = zbot.date.opt_difference_date(start_date, end_date)

    # 3. 按天顺序循环与幂等校验（闭区间 days + 1）
    for lp_day in range(days + 1):
        tem_date = zbot.date.opt_increment_datetime(
            date_str=start_date, duration=lp_day, type=DateOptType.ADD, mode=DateOptMode.DAY
        )
        execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'
        if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是') == True:
            GLV_LOG.p().info(f'{execute_tag}，已执行过，跳过')
            continue

        # 4. 生成标准文件名（flow_name 在前、shop_name 在后）并按顺序拍平请求/轮询/下载落盘
        GLV_LOG.p().info(f'{execute_tag}，开始执行下载')
        zd_file_name = get_file_name(
            start_date=tem_date, end_date=tem_date, file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'
        )
        file_path = os.path.join(zd_directory, zd_file_name)
        if os.path.exists(file_path):
            os.remove(file_path)
        ts_ms = int(time.time() * 1000)
        # 若涉及加签且当前工程企业 a* 包与本地目录均无现成方法，直接留空并标注 TODO，严禁自行硬解加签：
        sign_val = ''  # TODO: 请开发者在此补充 sign 加签逻辑
        download_url = f'https://example.com/api/export?date={tem_date}&_t={ts_ms}&sign={sign_val}'
        # 浏览器原生直链下载拼写固定为 downlaod（异步写盘须轮询文件存在且大小 > 0）：
        page.downlaod(url=download_url, path=zd_directory, file_name=zd_file_name)
        for _ in range(30):
            if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                break
            time.sleep(1)
        if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
            raise ValueError(f'{execute_tag}，[下载落盘] 文件不存在或为空：{file_path}')
        GLV_LOG.p().info(f'{execute_tag}，文件已落盘：{file_path}（{os.path.getsize(file_path)} bytes）')

        # 5. Excel 追加审计列（单日 'RPA日期' 须带前导 "'"；严禁无守卫传 flow_key=flow_name 或 end_excel=True）
        add_col = {'RPA日期': "'" + tem_date, '店铺名': shop_name, 'RPA账号': account}
        zd_row_count, zd_gauge_data = add_excel_col(
            file_path=file_path, add_col=add_col, glv=GLV_Z
        )

        # 6. 数据入库并回写成功执行记录（严格透传 table_row_sum / table_head_data）
        data_storage(
            glv=GLV_Z,
            file_path=file_path,
            file_ident=f'{flow_name}_unique',
            split_table='否',
            table_row_sum=zd_row_count,
            table_head_data=zd_gauge_data,
        )
        save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)
        GLV_LOG.p().info(f'{execute_tag}，处理完成，共 {zd_row_count} 行')

    return _zd_flow_result


### 测试（信鸽 IDE 取消注释只删 '#'，须紧贴 '#' 无空格防 IndentationError；提交前保持全注释）
#import global_data
#global_data.config(['main.py'])
### 模式 A（免后台 param 仅测下载与补列，无需注释上方业务正文里的 data_storage/save_msg）：
#GLV_Z.update({'_glv_rowNum': 1, '_glv_数据存储': {'way': 0}, '_glv_otherData': {}})
#save_msg = lambda *a, **kw: True
### 模式 B（有后台 BASE65 调试参数，测完整幂等与入库时注释上方两行并启用下方两行）：
#from a8509353705923231744.param_module import paramItal
#paramItal(glv=GLV_Z, param='BASE65:<替换为信鸽后台调试参数>')
#_ok = start('2026-03-01', '2026-03-01', 'demo_account', '示例旗舰店', '示例平台-报表模块-原中文子流程名')
#GLV_LOG.p().info(f'单文件调试结果: {_ok}')
```

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

```markdown
请补充迁移所需的必填定位信息（无需扫描整个工作区）：
1. **源影刀流程**：具体的 `processN.py` 路径，或 `影刀工程目录 + 中文子流程名`
2. **目标信鸽位置**：目标信鸽应用目录（将自动生成 `*_migration_temp.py`），或指定的目标 `.py` 文件路径

示例：
- `/xinge-migration 把 D:\Yingdao\JST_App 里的「报表-快递分析-快递运费计算」迁移到 D:\Xinge\JST_95`
- `/xinge-migration 源 D:\Yingdao\DY_App\xbot_robot\process89.py 迁移到 D:\Xinge\DY_99`
```

### 模板 B：条件确认单模板（仅命中红线 2 高风险/歧义条件时输出）

```markdown
### 迁移前确认（命中：<覆写已有正式文件 / 需独立迁出共享加签模块或初始化空白骨架 / 存在歧义需拍板>）

- **路径映射**：`<源影刀 processN.py 完整路径（原中文流程名）>` → `<目标信鸽落盘完整路径>`
- **待确认事项**：<1~2 行明确列出需拍板的点，例如：是否覆写已有正式 `.py` / 是否独立迁出百行加签模块或初始化应用骨架 / 多个候选流程择一>
- **拟迁移概要**（单 `start()` 从上至下直写）：
  1. <入口与会话：对齐目标工程 N 参数签名，复用已登录页凭证或本地既有工具模块，创建下载目录>
  2. <循环、拍平与下载：幂等校验、单次辅助流拍平内联、下载落盘、补列入库与回写 save_msg>

回复**确认**（或告知你的选择）后，我将一次性生成正式模块代码、安全增量接通 `start_execute.py` 并完成双模静态合规自检。
```

### 模板 C：紧凑三段式交付卡片模板（单文件自检 + 全工程挂载校验通过后输出）

````markdown
### ① 落盘路径与 `start_execute.py` 接通摘要
- **已生成正式模块**：`<目标正式模块完整路径>`（已对齐目标工程入口签名并通过 `validate_xinge_flow.py --mode file` 静态合规自检，`0 ERROR, 0 WARN`）
- **已安全增量接通 `start_execute.py`**：已在顶部新增 `import <正式模块名>`，并在 `start_execute.py` 第 `L<起>~L<止>` 末尾追加调度块（精确挂载流程 KEY：`curr_process='<流程中文KEY>'`，存量调度块零改动，已通过 `--mode project` 全链路联调校验）
  *（注：若用户显式要求暂不挂载或目录尚无 `start_execute.py`，则在此改为标注“未改 `start_execute.py`”并按当前工程真实变量名提供待粘贴挂载片段。）*
- **顺序化与自动加固摘要**：<1~2 行说明复用本地工具或单 `start()` 顺序拍平、轮询防误打断与下载加固、动态替换抓包时间戳与租户 ID；若含待补加签 `# TODO` 请在此**加粗标出行号**，提醒补完加签后再于后台开启该流程 KEY。>

### ② IDE 刷新、双模式免 `param` 单测与本机环境预检
- **刷新 IDE 文件树**：请先在**信鸽客户端 IDE 刷新项目文件树**，确认新 `.py` 文件与 `start_execute.py` 变更已被加载（确保正常同步上传云端）。
- **零改业务正文双模式单测**：模块底部已预置紧贴 `#` 无空格的 `### 测试` 双模式调试桩（禁写 `if __name__ == '__main__':`；测试完毕须重新全注释）：
  - **模式 A（免后台 `param`）**：取消注释 `GLV_Z.update(...)` 与 `save_msg = lambda ...`，**无需注释业务正文里的 `data_storage`/`save_msg`** 即可直测下载落盘与 Excel 补列；
  - **模式 B（完整联调）**：注释模式 A 两行并填入后台 `BASE65:` 调试参数，实测完整幂等与入库。
- **本机单测环境预检**：<若 `inspect_xinge_env.py` 检出本机缺少 WPS COM（`ket.Application`）或 Node `>= v22` 与 `execjs` 加签 JS 冲突预警，直接在此转述；无预警则写“本机单测环境预检无异常”。>
- **端到端联调**：在信鸽后台 `config.应用流程` 填入 `<流程中文KEY>` 后，即可直接从 `main.py` → `start_execute.py` 端到端跑通。

### ③ 信鸽后台与环境核对清单
- **账号流程开关（`config.应用流程`）**：确认执行账号的 `应用流程` 配置已包含 `<流程中文KEY>`（须与 `start_execute.py` 中 `curr_process` 完全一致；未开启前后台白名单自动跳过，不影响存量流程）。
- **入库与观远 BI 配置（`info.otherData`）**：
  - 数据库存储（MySQL / PostgreSQL）：核对 `otherData["<流程中文KEY>"]` 已配置 `表名称`、`字段对照表` 及 `索引字段`。
  - 观远 BI 追加存储：核对 `otherData["<流程中文KEY>_unique"]` 已配置对应的 24 位观远数据集 `dsId`（未配置会导致静默跳过入库）。
- **依赖与联调核对**：<注明“仅使用标准库及当前工程既有 `zbot` / `a*` / 本地工具模块，无额外 `pip` 依赖”，或列出新增第三方包及待开发者补充加签 `# TODO` 联调说明>。
````
