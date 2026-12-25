---
name: xinge-create
description: >-
  Develop brand-new, top-to-bottom sequential Xinge (信鸽 / zbot) RPA business sub-flows across any target platform via live Chrome DevTools MCP UI-triggered network capture, sibling reference flows, or web UI steps, and optionally initialize a new Xinge app scaffold.
  Trigger immediately when the user invokes `/xinge-create` or `xinge-create`, or asks to build a new Xinge RPA data-export sub-flow or initialize a Xinge RPA project skeleton.
---

# `/xinge-create` — 全新开发信鸽 RPA 业务子流程规约（v3.0 纵道原生风格 & 跨模型硬锁版）

本命令面向任意业务平台，按**信鸽生产级「单函数 `def start(...)` 从上至下顺序可读积木风格」**开发全新业务取数子流程（抓取接口唯一通过 **`chrome-devtools` MCP** 接管用户当前已登录 Chrome 浏览器操作界面采集，亦支持结合同目录参考流程、纯网页 UI 操作步骤或用户已给出的现成报文，以及在显式要求时初始化四层应用入口骨架）。

---

## 一、共享核心底座寻址（`<CORE_DIR>`）与完整性自检

本入口 Skill 与同级共享底座目录 `xinge-rpa` 协同工作（所有 AST 脚本、参考手册与标准代码模板唯一托管于 `xinge-rpa` 中）：

- **`<THIS_SKILL_DIR>`**：当前被加载的 `xinge-create/SKILL.md` 文件所在的绝对目录。
- **`<CORE_DIR>`**：`<THIS_SKILL_DIR>/../xinge-rpa` 解析后的**绝对目录路径**（例如 `~/.agents/skills/xinge-rpa`、`~/.claude/skills/xinge-rpa` 或 `<repo>/skills/xinge-rpa`）。
- **前置底座检查**：首次调用脚本或读取手册前，若检测到 `<CORE_DIR>/scripts/` 目录不存在，**请立即停止并友好提示用户**：
  > 检测到同级共享底座目录 `xinge-rpa` 未安装（缺少 `<CORE_DIR>/scripts/`）。请将仓库 `skills/` 下的 `xinge-rpa` 核心底座与三个斜杠命令目录一并安装到同一 `skills/` 目录（或执行 `npx skills add XXXOUXINGYU/xinge-skill -g` 整仓安装）。
- **强制寻址规则**：严禁假设用户当前工作目录（`cwd`）下存在 `scripts/`、`references/` 或 `templates/`，一切内置资源均以 `<CORE_DIR>` 拼接绝对路径访问。

---

## 二、四条不可违背的全局执行红线

### 红线 1：严格入参门禁（缺最小定位才追问，不因缺细项卡流程）

收到请求的第一时间核对以下**两项最小必填入参**。**只要首句（含当前会话已知上下文）缺少任一项，严禁调用文件搜索、目录遍历或 AST 脚本盲目扫描工作区浪费 Token**，必须立即停止并输出【第五节 · 模板 A】追问缺失项：
1. **目标信鸽定位**：目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录`（若仅提平台/应用简称而未贴 19 位雪花 ID 路径，可直接用 `inspect_xinge_env.py --find "<平台/关键词>"` 0.1 秒定位）。
2. **页面/需求或实现依据**：目标页面 URL / 导出菜单路径与下载需求（由 `chrome-devtools` MCP 接管抓包）、同目录可复用的参考 `.py` 文件、明确纯网页 UI 操作步骤，或用户已直接贴出的接口报文。

> **自动推导与最小读取预算（Token 止血红线）**：
> - 若用户未显式给出规范中文流程 KEY 或日期粒度，AI 根据目标页面标题、菜单路径、筛选控件或接口字段**自动合理推导**并在交付卡片注明，**严禁为了追问一个中文流程 KEY 或命名细节而暂停卡住**；
> - 严禁对信鸽目录执行全目录 `grep`/`glob` 或通读多个兄弟 `.py`；同目录兄弟流程**硬上限最多只读 1 个**，且**严禁翻阅 `a<19位数字>` 公共包内部源码**（仅脚本未识别出某陌生包签名时才定点读那 1 个函数）。

### 红线 2：无歧义直出并接通，仅高风险/歧义时条件确认（零废话停顿）

1. **默认零停顿直出并安全增量接通**：只要两项最小必填入参齐备、目标正式 `.py` 尚未存在且无业务歧义，完成环境探测与抓包/参考分析后，**直接生成正式业务模块 `.py` → 单文件 AST 自检清零 → 安全增量接通 `start_execute.py`（只增不改存量块） → 全工程 AST 联调校验通过 → 输出三段式交付卡片**，不中途暂停等回复确认。
2. **仅以下 3 类场景停留在只读阶段，输出【第五节 · 模板 B：条件确认单】向用户确认 1 次**：
   - **覆写已有正式文件**：用户指定或推导出的落盘路径指向已存在的正式 `.py` 文件；
   - **需新增额外独立文件**：目标目录为空白新应用（缺少 `global_data.py`/`start_execute.py`）且用户未事先说明是否一并初始化四层应用骨架；
   - **无法自动决断的歧义或显式先看方案**：页面存在多套互斥导出入口/口径分歧需拍板，或用户主动要求先出方案 / 宿主开启原生 `/plan` 模式。

### 红线 3：接口抓取唯一锁定 `chrome-devtools` MCP（未开调试绝不死磕）& 无现成加签一律留空 `# TODO`

1. **抓取接口只能使用 `chrome-devtools` MCP 接管当前浏览器，严禁使用任何其他工具或死磕环境**：
   - 严禁调用 Playwright/Selenium/内置其他浏览器工具/Python 爬虫脚本，严禁执行 `chrome.exe --remote-debugging-port=...` 另起空白浏览器，**严禁检索或反编译前端打包混淆 JS 源码（Webpack/Vite bundle）盲猜接口 URL 与参数**！
   - 抓包必须在用户当前已登录的页面**真实操控 UI 控件**（选日期/筛选项 → 点查询 → 点导出），从 `list_network_requests` / `get_network_request` 提取真实发送的 Network 报文。
   - **未安装 MCP 时主动询问代装，环境不满足时绝不死磕**：
     - **未安装检测**：若当前会话可用工具列表中不存在 `chrome-devtools` MCP 工具（如无 `list_pages`），**主动询问用户是否需要帮你自动安装配置 `chrome-devtools` MCP（`--autoConnect` 模式）**；用户同意后按 `<CORE_DIR>/references/browser-capture-workflow.md` §1.1 增量写入当前客户端 MCP 配置（严禁覆盖用户原有其他 MCP）并提醒重载 MCP 生效。
     - **未开启调试防死磕**：若 `chrome-devtools` MCP 已安装但调用 `list_pages` 连接失败、发现浏览器版本过低（需 **Chrome 144+**）、用户尚未在 Chrome 地址栏打开 **`chrome://inspect/#remote-debugging`** 勾选 **`Allow remote debugging for this browser instance`**、未在浏览器弹窗点击「**允许（Allow）**」，或页面遇验证码/无权限阻断，**必须立即停止重试与折腾**，直接清晰提示用户完成开启/点击允许后再继续！
2. **涉及接口加签且企业包无现成方法时，严禁 AI 自行解决加签问题，直接留空 `# TODO` 专注搭好子流程主框架**：
   - 先查看 `inspect_xinge_env.py` 扫描出的**当前工程已安装企业 `a*` 指令集**及**同目录既有本地模块**：若有现成匹配的加签函数，直接导入调用；
   - **只要当前工程的企业 `a*` 包与本地模块中没有现成加签方法**：**严禁 AI 自行尝试解决、试错绕过、逆向或编造加签算法，也严禁擅自退化为脆弱的纯 UI 点击流**！直接将签名变量留空（如 `sign = ''`）并标注 `# TODO: 请开发者在此补充 <参数名> 加签逻辑`，把全部精力放在**将整个子流程从上至下的完整顺序代码框架（接管页面、建目录、日期循环、幂等判断、URL/Headers/Payload 拼装、轮询与下载、Excel 补列、入库与消息保存、底部单测块）100% 干净无误地搭起来**，在交付卡片提示开发者完善该 TODO 即可。

### 红线 4：`start_execute.py` 只增不改安全接通、禁碰 `a<19位数字>` 公共包、禁擅建 `*_utils.py`

1. **默认安全增量接通 `start_execute.py`（只增不改存量块）**：当目标目录已存在 `start_execute.py` 且用户未显式要求“暂不挂载 / 仅建临时文件”时，新模块通过 `--mode file` 自检后，定点读取 `start_execute.py` 顶部 `import` 区与末尾 1 个标准调度块，**100% 沿用该工程真实变量名、分隔线与调用实参**，仅在顶部追加 `import <正式模块名>`、在调度循环末尾追加新块（**严禁改动存量调度块**），并运行 `validate_xinge_flow.py --mode project` 验证联调通过。
2. **严禁触碰 `a<19位数字>` 公共指令集目录**，严禁导入嵌套路径 `a<数字>.a<数字>.*`，**严禁擅自新建 `*_utils.py` 拆分逻辑**（目标工程已存在的本地工具模块则灵活导入调用），**严禁在信鸽应用目录内创建或新增 `tests/` 离线 mock 单元测试文件**（即便目录已有历史 `tests/` 也不跟风新增）。
3. **正式模块生成 vs 全新空白应用骨架引导边界**：默认直接生成正式业务子流程 **`<前缀>_<英文语义>.py`** 并安全增量接通 `start_execute.py`（仅用户显式声明“暂不挂载 / 先出临时文件”时才加 `_create_temp.py` 后缀并跳过挂载）；当用户显式要求初始化应用框架，**或 `inspect_xinge_env.py` 探测到目标目录为全新空白应用（无既有业务子流程且缺少 `global_data.py` / `start_execute.py`）并经条件确认单用户同意一并初始化时**，才额外基于 `<CORE_DIR>/templates/app_scaffold/` 生成脱敏的 `_tools.json`、`main.py`、`global_data.py`、`start_execute.py`（绝不覆盖既有文件）。

---

## 三、内置脚本 CLI 契约与按需加载资源（基于 `<CORE_DIR>`）

### 1. 必用 AST 辅助脚本

```bash
# 0. 跨应用秒查（仅知平台/应用简称，不知 19 位雪花 ID 路径时，0.1 秒定位最新版本目录）
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --find "<平台或流程关键词>" [--root "<Xinge/project目录>"]

# 1. 探测目标信鸽目录既有文件前缀、业务子流程入口签名/日志风格、本地可复用工具/加签模块及顶层 a* 指令集
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]

# 2. 双模式静态合规与联调校验（先 --mode file 单文件清零，接通 start_execute.py 后再跑 --mode project 验证挂载）
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的正式模块.py>" [--json]
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<目标信鸽应用目录>" [--json]
```

### 2. 按需查阅参考手册与标准模板

| 资源路径 | 读取时机 |
| :--- | :--- |
| `<CORE_DIR>/references/xinge-conventions.md` | 编码前必读：核对 v2.0 **单函数从上至下顺序积木风格**、动态入口签名对齐、既有模块复用、加签留空 `# TODO` 规范与幂等补列契约 |
| `<CORE_DIR>/references/zbot-and-packs-api.md` | 核对 `zbot` SDK（含 **`page.downlaod`** 拼写、`page.httpsend`、`page.executescriptV3`、`GLV_LOG`）与常见企业 `a*` 指令集签名 |
| `<CORE_DIR>/references/browser-capture-workflow.md` | **通过 `chrome-devtools` MCP 接管当前浏览器操作抓包时必读**（含 `chrome://inspect/#remote-debugging` 防死磕门禁、禁扒混淆 JS 红线与加签留空 `# TODO` 规范） |
| `<CORE_DIR>/templates/flow_http_export.py.tpl` | **全新空白应用（无既有兄弟代码参考）时【强制必读】**：单函数顺序直写 Cookie/会话 + HTTP 导出/轮询或 `page.downlaod`/`page.httpsend` + 加列 + 入库标准模板 |
| `<CORE_DIR>/templates/flow_ui_automation.py.tpl` | **全新空白应用且属纯 UI 交互场景时【强制必读】**：单函数顺序直写 `zbot.zweb` (`XPATH`/`ZPATH`) 页面交互 + 下载落盘 + 加列 + 入库标准模板 |
| `<CORE_DIR>/templates/app_scaffold/*.tpl` | 用户显式要求初始化全新应用框架，**或空白新应用缺 `global_data.py`/`start_execute.py` 且经条件确认单用户同意初始化时读取** |

---

## 四、精确分步执行 SOP

- **Step 1 · 入参门禁与边界判定**：核对「目标信鸽定位」+「页面/需求或实现依据」（未指定规范中文流程 KEY 或日期粒度时自动推导，不阻断），确认是否需初始化全新应用骨架。仅缺上述两项最小必填时输出【模板 A】追问并终止本轮。
- **Step 2 · 只读环境探测与需求逆向**：
  1. 运行 `inspect_xinge_env.py --xinge "<目标信鸽路径>"`，动态获取既有模块前缀、`start_execute.py` 与兄弟流程的**实际入口参数签名**、**主流日志写法**（`GLV_LOG.p()` 或 `zbot.log`）、**当前工程已安装的企业 `a*` 指令包**以及**同目录已有的本地工具/加签模块**。
     - **【全新空白应用零参考防跑偏规则】**：若探查结果显示当前目录**无任何既有业务子流程（`is_blank_new_app: true`）**，**必须强制读取** `<CORE_DIR>/templates/flow_http_export.py.tpl`（或 UI 模板）并严格复刻下方内嵌的「**信鸽标准单函数黄金代码骨架**」（严禁跳过 `.tpl` 凭通用 Python 习惯自由发挥！）；若同时缺少 `global_data.py` / `start_execute.py` 或未检测到基础流程指令集 `a8509353705923231744`，触发 Step 3 条件确认单主动询问是否一并初始化四层应用入口骨架，并提醒在信鸽 IDE 引入基础流程指令集。
  2. 按实现依据采集技术契约：
     - **分支 A（已登录浏览器页面/菜单路径 → 唯一通过 `chrome-devtools` MCP 接管抓包）**：读取 `<CORE_DIR>/references/browser-capture-workflow.md`；**若检测到当前客户端未安装 `chrome-devtools` MCP，先询问用户是否代为自动安装配置**；若已安装则调用 `list_pages` 校验连接（**若连接失败、浏览器版本低于 Chrome 144、未在 `chrome://inspect/#remote-debugging` 勾选开启或未点击允许，立即停下提示用户开启，严禁死磕或换用其他工具**）。接管成功后在已登录页面真实操作 UI 触发查询与导出，从 Network 请求提取一手接口报文与完整导出列 JSON（**严禁扒前端混淆 JS 猜参数**；涉及加签且企业包/本地无现成方法时直接规划留空 `# TODO` 搭完整框架）。
     - **分支 B（同目录参考流程 / 用户已直接提供的接口报文）**：只读阅读参考 `.py` 或解析给定报文，对齐入口参数、会话请求、本地工具复用与入库写法，剥离写死时间戳（`ts___`）与写死租户 ID。
     - **分支 C（明确纯网页 UI 操作步骤）**：仅针对纯 UI 交互场景，规划 `zbot.zweb` (`PathType.XPATH` / `PathType.ZPATH`，跨 `iframe` 时将 `'zd-iframe-idx'` 置于 `iframe` 节点顶层键) 顺序交互与下载框接管逻辑。
- **Step 3 · 条件确认闸门（无歧义直接跳过进入 Step 4）**：确定正式落盘路径（未指定 `.py` 则定名为 `<前缀>_<英文语义>.py`；仅显式声明暂不挂载时加 `_create_temp.py`）。**若无红线 2 所列高风险/歧义情况，直接跳过本步进入 Step 4 落盘生成**；仅当目标指向已有正式 `.py` 文件、空白目录需询问是否初始化骨架、存在互斥口径分歧或用户显式要求先看方案时，按【模板 B】输出 1 次条件确认单并等待回复。
- **Step 4 · 单函数顺序直写代码生成（v3.0 纵道原生风格 & 跨模型去口音硬锁）**：
  - 读取 `<CORE_DIR>/references/xinge-conventions.md`、`<CORE_DIR>/references/zbot-and-packs-api.md` 及对应模板，严守**跨模型统一代码风格铁律**（无论底层模型是 GPT/Codex、Claude、DeepSeek 还是 Gemini，必须产出同一种地道贵司原生手笔）：
    1. **去模型口音硬禁区（AST 强拦截，违者打回重写）**：
       - 严禁 `from __future__ import annotations`、`from typing import ...`、任何参数/返回/变量类型注解（`: str` / `-> bool`）以及冗余 `class` / `@dataclass`；
       - 严禁过度防御体操：不堆密集 `isinstance(..., bool)` 类型链，严禁手写 `zipfile.ZipFile` 验 `.xlsx` 内部 XML，严禁 `NamedTemporaryFile` / `TemporaryDirectory` 原子落盘包装（确认文件存在且 `os.path.getsize(file_path) > 0` 即可）；
       - 坚持贵司原生**“子流程主干裸奔抛错，外层 `start_execute.py` 重试”**：不给普通业务步骤层层套 `try...except`（仅 `zbot.excel` / 临时页签用 `try...finally` 释放资源，或可选统计模块降级 warning），失败直抛 `raise ValueError(...)`，严禁裸 `except: pass` 静默吞错（`PY002`）；
       - 模块顶层极简：仅保留中文 docstring、实际用到的 `import`（严禁为底部注释测试块多写顶层导入防 `MT002`）、`web = zweb()` 与可选的 `FLOW_NAME` 常量；常规流（`<250` 行）全部在单个入口函数内按 `# 1.`~`# 6.` 顺序直写（零单次 `_xxx()` 私有函数；仅 `>=250` 行超复杂流允许少量清晰阶段函数）；
    2. **动态对齐入口签名、日志与既有工具复用**：严格对齐同目录 `start_execute.py` 与兄弟流程的入口参数签名（兼容自定义入口名）及日志写法（空白新目录默认标准 5 参数 `def start(start_date, end_date, account, shop_name, flow_name):` + **`GLV_LOG.p().info/warning/error`**）；目标目录已有的 `dy_sign.py`、`xhs_sign.py`、`*_utils.py`、`*_http.py`、`*_stat_record.py` 等本地方法合适即灵活导入复用，严禁自行新建 `*_utils.py` 或 `tests/test_*.py`；
    3. **正确使用 `zweb` 原生 API、公共包排雷与客户端 `v1.0.30` 门禁契约**：
       - 浏览器原生直下拼写固定为 **`page.downlaod(url=..., path=..., file_name=...)`**（异步写盘须轮询文件存在且大小 `> 0`）；同源发包用 `page.httpsend(..., func='httpthissend')`（调后 `page.web_data.pop('data', None)` 防字典污染）；JS 返回值用 `page.executescriptV3(...)`；`wait_element` 等消失必传 **`waitType=1`**；动态 UA 用 **`page.get_user_agent()`**（禁硬编码 `Chrome/xxx` 防 `SC002`）；
       - **`add_excel_col(...)` 严禁无守卫传 `flow_key=flow_name`（未配 `mteReplace` 必崩，须省略或传 `flow_key=''`）与 `end_excel=True`**；必须双解包 `zd_row_count, zd_gauge_data = add_excel_col(...)` 并透传 `data_storage(table_row_sum=zd_row_count, table_head_data=zd_gauge_data)`（`RP004-J/K`）；`get_file_name` 须含 `{flow_name}` 在前 `{shop_name}` 在后（`RP004-I`）；分日 `execute_tag` 严格按 `account-shop_name-flow_name-...` 顺序（`RP004-F`）；路径拼装用 `os.path.join`（防 `MT001`）；
       - `page.goto(...)` 后保留 `time.sleep(3~5)`；**业务入口默认返回明确布尔值 `True` / `False`，严禁漏写 `return` 隐式返回 `None`**（仅目标 `start_execute.py` 存在 `is None` 三态分支时可按工程契约显式 `return None`）；
    4. **资源保护、幂等补列入库与贵司原生紧贴 `#` 无空格测试块**：动态化时间戳 `int(time.time() * 1000)` 与租户标识；`requests.*` 显式传 `timeout=30`/`120`；临时 `web.open(...)` 置于 `try...finally: page.close()`；严守 `deter_exe_msg == True` 跳过、`folder_create`、`get_file_name`、**`'RPA日期': "'" + target_date` 前导英文单引号**（单日值）、`data_storage(..., file_ident=f'{flow_name}_unique')`、`save_msg`；**不写 `if __name__ == '__main__':`**，底部统一写**紧贴 `#` 无空格**的 `### 测试` 脱敏调试块（如 `#import global_data`，适配信鸽 IDE 取消注释仅删 `#` 防 `IndentationError`；标注 `paramItal` 仅测入库/幂等时启用，调试用 `import` 放注释块内防 `MT002`）。
- **Step 5 · 单文件 AST 自检、安全增量接通 `start_execute.py` 与全工程联调校验**：
  1. 运行 `validate_xinge_flow.py --mode file --path "<生成的.py>" --json`；**只要输出含任何 `[ERROR]`、`MODEL_ACCENT_*`、`MT002_*`、`RP004_*`、`EXCESSIVE_*` 或 `SC002_*`，必须立刻就地返工重写并重跑直至清零**。
  2. 若目标目录存在 `start_execute.py` 且用户未显式要求“暂不挂载 / 仅建临时文件”：按 `inspect_xinge_env.py` 给出的参考行号定点读取 `start_execute.py` 顶部 `import` 区与末尾 1 个标准调度块，**只增不改存量块**地追加 `import <正式模块名>` 与末尾调度块（100% 沿用该工程真实变量名与实参签名，精确对齐 `curr_process` 流程中文 KEY）。
  3. 接通完毕后紧接着运行 `validate_xinge_flow.py --mode project --xinge "<目标信鸽应用目录>" --json`，核验新增模块导入存在性、调用签名动态匹配与幂等闭环无新增 `[ERROR]`。
- **Step 6 · 三段式交付**：按【模板 C】输出紧凑三段式交付卡片。

### 附：信鸽标准单函数黄金代码骨架（全新空白应用零参考时的强制风格锚点）

当目标目录为**全新应用、没有任何既有兄弟代码可参考**时，生成的代码结构、顶层极简度、步骤注释粒度、信鸽地道变量名（`_zd_flow_result`、`zd_directory`、`tem_date`、`execute_tag`、`zd_file_name`、`add_col`）与底部全注释调试块**必须 1:1 严格复刻以下黄金骨架**（只填业务逻辑，不改骨架形状、不加类型注解与防御体操；迁入已有工程时则将入口签名与日志调用对齐该工程既有约定）：

```python
'''
示例平台-报表模块-报表中文名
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

        # 4. 生成标准文件名（flow_name 在前、shop_name 在后）并按顺序请求/下载落盘
        GLV_LOG.p().info(f'{execute_tag}，开始执行下载')
        zd_file_name = get_file_name(
            start_date=tem_date, end_date=tem_date, file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'
        )
        file_path = os.path.join(zd_directory, zd_file_name)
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
            raise ValueError(f'{execute_tag}，下载文件不存在或为空：{file_path}')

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

    return _zd_flow_result


### 测试（信鸽 IDE 取消注释只删 '#'，须紧贴 '#' 无空格防 IndentationError；提交前保持全注释）
#import global_data
#global_data.config(['main.py'])
### 仅测下载落盘与补列可跳过下方 paramItal（并临时注释 data_storage/save_msg）；测完整入库/幂等时再启用：
#from a8509353705923231744.param_module import paramItal
#paramItal(glv=GLV_Z, param='BASE65:<替换为信鸽后台调试参数>')
#_ok = start('2026-03-01', '2026-03-01', 'demo_account', '示例旗舰店', '示例平台-报表模块-报表中文名')
#GLV_LOG.p().info(f'单文件调试结果: {_ok}')
```

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

```markdown
请补充新建信鸽子流程所需的最小定位信息：
1. **目标信鸽位置**：目标信鸽应用目录（将自动生成正式模块并安全增量接通 `start_execute.py`），或指定的目标 `.py` 文件路径
2. **页面/需求或实现依据**：目标页面 URL / 菜单操作路径（通过 `chrome-devtools` MCP 接管抓包）、同目录参考 `.py` 文件、明确纯网页 UI 步骤或接口报文（中文流程 KEY 与日期粒度可按页面自动推导）

示例：
- `/xinge-create 目标目录 D:\Xinge\App_35，网址 https://example.com/report/words，一级载体选择「全部」-> 自定义日期 -> 下载数据`
- `/xinge-create 在 D:\Xinge\App_95 新建店铺日账单，参考同目录 r_sales_theme.py 并通过 chrome-devtools 抓取导出接口实现`
```

### 模板 B：条件确认单模板（仅命中红线 2 高风险/歧义条件时输出）

```markdown
### 开发前确认（命中：<覆写已有正式文件 / 空白目录是否初始化应用骨架 / 存在口径分歧需拍板>）

- **路径映射**：`<实现依据简述（如 chrome-devtools 真实抓包 / 参考兄弟流程 / 接口报文）>` → `<目标信鸽落盘完整路径>`
- **待确认事项**：<1~2 行明确列出需拍板的点，例如：是否覆写已有正式 `.py` / 是否一并初始化四层应用骨架 / 导出入口或日期口径择一>
- **拟开发概要**（单 `start()` 从上至下直写）：
  1. <入口与会话：对齐目标工程 N 参数签名，复用已登录页凭证或本地既有工具模块，创建标准下载目录>
  2. <循环、下载与入库：按粒度循环幂等校验、发起下载落盘（无现成加签留空 `# TODO`）、补列入库与回写 save_msg>

回复**确认**（或告知你的选择）后，我将一次性生成正式模块代码、安全增量接通 `start_execute.py` 并完成双模静态合规自检。
```

### 模板 C：紧凑三段式交付卡片模板（单文件自检 + 全工程挂载校验通过后输出）

````markdown
### ① 落盘路径与 `start_execute.py` 接通摘要
- **已生成正式模块**：`<目标正式模块完整路径>`（已对齐目标工程入口签名并通过 `validate_xinge_flow.py --mode file` 静态合规自检，`0 ERROR, 0 WARN`）
- **已安全增量接通 `start_execute.py`**：已在顶部新增 `import <正式模块名>`，并在 `start_execute.py` 第 `L<起>~L<止>` 末尾追加调度块（精确挂载流程 KEY：`curr_process='<流程中文KEY>'`，存量调度块零改动，已通过 `--mode project` 全链路联调校验）
  *（注：若用户显式要求暂不挂载或目录尚无 `start_execute.py`，则在此改为标注“未改 `start_execute.py`”并按当前工程真实变量名提供待粘贴挂载片段。）*
- **顺序化与自动加固摘要**：<1~2 行说明关键实现细节，例如：采用单 `start()` 从上至下顺序直写风格，已动态化请求时间戳与租户参数、补齐 `timeout=30` 及 `'RPA日期'` 前导英文单引号；若含待补加签 `# TODO` 请在此**加粗标出行号与参数位置**，提醒补齐加签后再于后台开启该流程 KEY。>

### ② IDE 刷新与双模式调试提示
- **刷新 IDE 文件树**：请先在**信鸽客户端 IDE 刷新项目文件树**，确认新 `.py` 文件与 `start_execute.py` 变更已被加载（确保正常同步上传云端）。
- **单文件调试**：模块底部已预置紧贴 `#` 无空格的 `### 测试` 脱敏调试块（适配信鸽 IDE 取消注释不报缩进错，不写 `if __name__ == '__main__':`）；仅测下载落盘与补列可直接跳过 `paramItal`（并临时注释 `data_storage`/`save_msg`），测完整入库/幂等时再填入后台调试参数运行。
- **端到端联调**：在信鸽后台 `config.应用流程` 填入 `<流程中文KEY>` 后，即可直接从 `main.py` → `start_execute.py` 端到端跑通。

### ③ 信鸽后台与环境核对清单
- **账号流程开关（`config.应用流程`）**：确认执行账号的 `应用流程` 配置已包含 `<流程中文KEY>`（须与 `start_execute.py` 中 `curr_process` 完全一致；未开启前后台白名单自动跳过，不影响存量流程）。
- **入库与观远 BI 配置（`info.otherData`）**：
  - 数据库存储（MySQL / PostgreSQL）：核对 `otherData["<流程中文KEY>"]` 已配置 `表名称`、`字段对照表` 及 `索引字段`。
  - 观远 BI 追加存储：核对 `otherData["<流程中文KEY>_unique"]` 已配置对应的 24 位观远数据集 `dsId`（未配置会导致静默跳过入库）。
- **依赖与联调核对**：<注明“仅使用标准库及当前工程既有 `zbot` / `a*` / 本地工具模块，无额外 `pip` 依赖”，或列出新增第三方包及待开发者补充加签 `# TODO` 完成最后联调的说明>。
````
