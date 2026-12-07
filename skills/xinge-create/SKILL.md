---
name: xinge-create
description: >-
  Develop brand-new, top-to-bottom sequential Xinge (信鸽 / zbot) RPA business sub-flows from cURL/HAR network captures, live Chrome DevTools MCP UI-triggered network capture, sibling reference flows, or web UI steps, and optionally initialize a new Xinge app scaffold.
  Trigger immediately when the user invokes `/xinge-create` or `xinge-create`, or asks to build a new Xinge RPA data-export sub-flow or initialize a Xinge RPA project skeleton.
---

# `/xinge-create` — 全新开发信鸽 RPA 业务子流程规约（v2.0 顺序积木版）

本命令按**信鸽生产级「单函数 `def start(...)` 从上至下顺序可读积木风格」**开发全新业务取数子流程（支持抓包 `cURL`/HAR 报文、基于 `chrome-devtools` MCP 的真实页面交互抓包、同目录参考流程、网页 UI 操作步骤，以及在显式要求时初始化四层应用入口骨架）。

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

### 红线 1：严格入参门禁（缺参即追问，绝不盲扫工作区）

收到请求的第一时间核对以下**三项最小必填入参**。**只要首句（含当前会话已知上下文）缺少任一项，严禁调用文件搜索、目录遍历或 AST 脚本盲目扫描工作区浪费 Token**，必须立即停止并输出【第五节 · 模板 A】追问缺失项：
1. **目标信鸽定位**：目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录`。
2. **流程名称与业务需求**：目标平台、流程中文 KEY（如 `报表-资金分析-店铺日账单`）、日期拆分粒度或筛选口径。
3. **实现依据**（四选一）：抓包 `cURL`/HAR/HTTP 报文、已登录浏览器的平台导出菜单路径（启用 `chrome-devtools` MCP 真实交互抓包）、同目录可复用的参考 `.py` 文件、或明确网页 UI 操作步骤。

### 红线 2：强制只读极简 Plan 闸门（先确认，后一气呵成交付）

1. 必填入参齐备后，无论宿主环境是否开启原生 `/plan` 模式，**必须先停留在只读分析阶段**（仅允许运行环境探测脚本、读取参考文件/手册或在已登录页面执行只读查询导出抓包，**严禁创建或修改任何业务代码文件**）。
2. 只读分析完毕后，仅输出【第五节 · 模板 B：极简 Plan 确认单】（`实现依据 → 目标落盘路径` + `3~5 行主要业务步骤概要`，仅存在无法推断的业务分歧时才附带 1 行提问）。
3. **未经用户明确确认，严禁落盘写文件**；用户确认后一次性完成代码生成与静态合规自检，执行期间不再琐碎打扰。

### 红线 3：浏览器抓包禁扒混淆 JS 猜参数 & 强风控禁退化为脆弱 UI 点击

1. **严禁检索或反编译前端打包混淆 JS 源码（Webpack/Vite bundle）盲猜接口 URL、查询参数或 `dateType` 枚举**！使用 `chrome-devtools` MCP 时，必须在已登录页面**真实操控 UI 控件**（选日期/筛选项 → 点击查询 → 点击导出），从真实触发的 Network 请求（`list_network_requests` / `get_network_request`）提取一手报文；若遇权限弹窗、滑块验证码或无法触发请求，立即停下请用户手动点击一次或贴出 `cURL`，绝不硬猜。
2. **遇强风控动态签名时，严禁退化为脆弱的纯 UI 点击元素自动化，更严禁伪造编造假加密算法**！必须按三级策略处置：
   - ① 优先测试 `page.goto` 到目标业务页后，用 **`page.httpsend(..., func='httpthissend')`** 或 **`page.downlaod(...)`** 借浏览器同源会话直发/直下；
   - ② 检查已装 6 大 `a*` 指令集（如淘宝 `a8536964372896784384` 的 `get_tb_H5APISign`、拼多多 `a8744590730164502528` 的 `anti_info`）或目标目录既有加签模块（如 `dy_sign.get_a_bogus`）；
   - ③ 若均无可用现成加签实现，**必须 100% 搭好从上至下完整顺序代码框架**（目录、幂等、请求头与参数拼装、下载、补列、入库、单测），在签名参数处显式标注 `# TODO: [强风控加签] 请在此处接入平台动态签名算法后联调`，并在三段式交付卡片第 ①、③ 段明确交回开发者补齐签名联调。

### 红线 4：禁改 `start_execute.py`、禁碰 `a<19位数字>` 公共包、禁擅建 `*_utils.py`

1. **严禁自动修改既有 `start_execute.py`**：仅在交付卡片第 ② 段提供待粘贴的挂载代码片段。
2. **严禁触碰 `a<19位数字>` 公共指令集目录**，严禁导入嵌套路径 `a<数字>.a<数字>.*`，**严禁擅自新建 `*_utils.py`** 拆分逻辑（目标工程已存在的本地工具模块则灵活导入调用）。
3. **单文件生成 vs 初始化应用骨架边界**：默认仅生成单个业务子流程 `.py`（未指定文件名时自动按应用既有前缀新建 `<应用前缀>_<英文语义>_create_temp.py`）；**仅当用户明确要求“初始化全新信鸽应用框架 / 创建完整工程入口骨架”时**，才在确认后额外基于 `<CORE_DIR>/templates/app_scaffold/` 生成脱敏的 `_tools.json`、`main.py`、`global_data.py`、`start_execute.py`（不覆盖既有文件）。

---

## 三、内置脚本 CLI 契约与按需加载资源（基于 `<CORE_DIR>`）

### 1. 必用 AST 辅助脚本

```bash
# 1. 探测目标信鸽目录既有文件前缀、业务子流程入口签名/日志风格、本地可复用工具/加签模块及顶层 a* 指令集
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]

# 2. 单文件静态合规与顺序风格自检（生成代码后静默运行，必须达成 0 ERROR, 0 WARN）
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的子流程.py>" [--json]
```

### 2. 按需查阅参考手册与标准模板

| 资源路径 | 读取时机 |
| :--- | :--- |
| `<CORE_DIR>/references/xinge-conventions.md` | 编码前必读：核对 v2.0 **单函数从上至下顺序积木风格**、动态入口签名对齐、既有工具复用、强风控 `# TODO` 规范与幂等补列契约 |
| `<CORE_DIR>/references/zbot-and-packs-api.md` | 核对 `zbot` SDK（含 **`page.downlaod`** 拼写、`page.httpsend`、`page.executescriptV3`、`GLV_LOG`）与 6 大 `a*` 公共指令集精确签名 |
| `<CORE_DIR>/references/browser-capture-workflow.md` | **启用 `chrome-devtools` MCP 真实页面交互抓包时必读**（含禁扒混淆 JS 红线与强风控三级处置 SOP） |
| `<CORE_DIR>/templates/flow_http_export.py.tpl` | 单函数顺序直写：Cookie/会话 + HTTP 导出/轮询或 `page.downlaod`/`page.httpsend` + 加列 + 入库标准模板 |
| `<CORE_DIR>/templates/flow_ui_automation.py.tpl` | 单函数顺序直写：`zbot.zweb` (`XPATH`/`ZPATH`) 纯页面交互 + 下载落盘 + 加列 + 入库标准模板 |
| `<CORE_DIR>/templates/app_scaffold/*.tpl` | **仅在用户显式要求初始化全新信鸽应用框架时读取**（`_tools.json` / `main.py` / `global_data.py` / `start_execute.py`） |

---

## 四、精确分步执行 SOP

- **Step 1 · 入参门禁与边界判定**：核对「目标信鸽定位」+「流程名称与业务需求」+「实现依据」，确认是否需初始化全新应用骨架。缺项立即输出【模板 A】追问并终止本轮。
- **Step 2 · 只读环境探测与需求逆向**：
  1. 运行 `inspect_xinge_env.py --xinge "<目标信鸽路径>"`，获取既有模块前缀、`start_execute.py` 与兄弟流程的**实际入口参数签名**（5/7/9 参数或 `collect` 等）、**主流日志写法**（`GLV_LOG.p()` 或 `zbot.log`）、**已有的本地工具/加签模块**（如 `dy_sign.py`、`douyin_utils.py`、`xhs_utils.py`、`jzt_http.py`、`taobao_utils/`）及顶层 `a*` 指令包。
  2. 按实现依据采集技术契约：
     - **分支 A（抓包 `cURL` / HAR / 报文）**：解析请求方法、会话鉴权、动态隐藏令牌、查询与导出参数及轮询下载链路，剥离写死时间戳（`ts___`）与写死租户 ID。
     - **分支 B（已登录浏览器导出菜单路径 + `chrome-devtools` MCP）**：读取 `<CORE_DIR>/references/browser-capture-workflow.md`，在已登录页面真实操作 UI 触发查询与导出，从 Network 请求提取一手接口报文与完整导出列 JSON（**严禁扒前端混淆 JS 猜参数**；遇强风控按红线 3 三级策略处理；若未连接 `chrome-devtools` MCP，提示用户启用或提供 `cURL`）。
     - **分支 C（同目录参考流程）**：只读阅读参考 `.py`，对齐其入口参数、会话请求、本地工具复用与入库写法。
     - **分支 D（明确网页 UI 步骤）**：仅针对纯 UI 导出场景，规划 `zbot.zweb` (`PathType.XPATH` / `PathType.ZPATH`，跨 `iframe` 时将 `'zd-iframe-idx'` 置于 `iframe` 节点顶层键) 顺序交互与下载框接管逻辑。
- **Step 3 · 极简 Plan 闸门**：确定落盘路径（未指定 `.py` 则定名为 `<前缀>_<英文语义>_create_temp.py`），按【模板 B】输出极简 Plan 确认单并暂停等待用户确认。
- **Step 4 · 单函数顺序直写代码生成**（用户确认后执行）：
  - 读取 `<CORE_DIR>/references/xinge-conventions.md`、`<CORE_DIR>/references/zbot-and-packs-api.md` 及对应模板，严守 v2.0 编码准则：
    1. **顶层极简，零多余全局常量，零单次 `_xxx()` 私有函数**：顶层仅保留中文流程名 docstring、必要 `import` 与 `web = zweb()`；URL、请求头、参数字典直接在步骤内就近定义，全部逻辑在**单个入口函数（如 `def start(...)`）内从上到下顺序一气呵成**（100~300 行完全正常），配 `# 1. ...`、`# 2. ...` 步骤注释（仅当同一逻辑块在文件内重复调用 `>= 2` 次才可抽局部辅助函数）；
    2. **动态对齐入口签名、日志与既有工具复用**：严格对齐同目录 `start_execute.py` 与兄弟流程的入口参数签名（5/7/9 参数等）及日志写法（空白新目录默认用标准 5 参数 `def start(start_date, end_date, account, shop_name, flow_name):`）；目标目录已有的 `dy_sign.py`、`*_utils.py` 等本地方法合适即灵活导入复用，严禁自行新建 `*_utils.py`；
    3. **正确使用信鸽 `zweb` 原生 API**：浏览器原生直下方法名固定拼写为 **`page.downlaod(url=..., path=..., file_name=...)`**（**绝非 `download`！**）；同源页面会话发包/流式落盘使用 `page.httpsend(..., func='httpthissend')`；带返回值 JS 执行使用 `page.executescriptV3(...)`；`zbot.text.extract_content` 未命中返回 `''`（用 `if not val:` 判空）；
    4. **资源保护、幂等补列入库与脱敏单测**：动态化时间戳 `int(time.time() * 1000)` 与租户标识；`requests.*` 显式携带 `timeout=30`/`120`；临时 `web.open(...)` 必须置于 `try...finally: page.close()`（主登录页 `web.get_current_page()` 勿关）；严守 `deter_exe_msg == True` 跳过、`folder_create`、`get_file_name`、**`'RPA日期': "'" + target_date` 前导英文单引号**、`data_storage(..., file_ident=f'{flow_name}_unique')`、`save_msg`；底部附上 `### 测试` + `if __name__ == '__main__':` 全注释脱敏单测块 + `pass`。
- **Step 5 · 静默单文件校验**：运行 `validate_xinge_flow.py --mode file --path "<生成的.py>"`；若有任何 `[ERROR]` 或 `[WARN]`，立即自动修正并复检直至 `0 ERROR, 0 WARN`。
- **Step 6 · 三段式交付**：按【模板 C】输出紧凑三段式交付卡片。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

```markdown
请补充新建信鸽子流程所需的必填信息：
1. **目标信鸽位置**：目标信鸽应用目录（将自动生成 `*_create_temp.py`），或指定的目标 `.py` 文件路径
2. **流程名称与业务需求**：平台名称、流程中文 KEY 及取数日期/筛选规则
3. **实现依据**（四选一）：抓包 `cURL`/报文、已登录浏览器的导出菜单路径（启用 `chrome-devtools` 真实操作抓包）、同目录参考 `.py` 文件、或明确网页 UI 操作步骤

示例：
- `/xinge-create 在 D:\Xinge\JST_95 新建「报表-资金分析-店铺日账单」，参考同目录 r_sales_theme.py，使用以下抓包 cURL：...`
- `/xinge-create 目标目录 D:\Xinge\SYCM_35，新建「生意参谋-商品-商品排行-周」，已登录 Chrome 请进入对应菜单真实触发导出抓包实现`
```

### 模板 B：极简 Plan 确认单模板（只读阶段输出）

```markdown
### 极简开发方案确认

- **路径映射**：`<实现依据简述（如 cURL 报文 / chrome-devtools 真实交互抓包 / 参考兄弟流程）>` → `<目标信鸽落盘完整路径>`
- **入口对齐与顺序业务步骤**（单 `start` 从上至下直写）：
  1. <入口与会话：对齐目标工程 N 参数签名，复用已登录页跳转并提取会话凭证（或复用本地既有工具模块），创建标准下载目录>
  2. <循环与幂等：按日期粒度循环并调用 deter_exe_msg 幂等校验，已执行则跳过>
  3. <请求与下载：借 page.downlaod / page.httpsend 同源直下或发起异步导出轮询落盘（若涉无现成算法的强风控签名则预留 # TODO: [强风控加签] 框架）>
  4. <补列与入库：注入前导单引号 'RPA日期' 等审计列，调用 data_storage 入库并回写 save_msg>

（可选，仅存在无法推断的业务分歧时保留一行：**待确认项**：<一句话问题>）

确认上述方案后，我将一次性生成单函数顺序直写子流程代码并完成静态合规自检（不会修改 `start_execute.py`）。请回复**确认**继续。
```

### 模板 C：紧凑三段式交付卡片模板（自检 `0 ERROR, 0 WARN` 后输出）

````markdown
### ① 落盘路径与单测提示
- **已生成文件**：`<目标落盘完整路径>`（已对齐目标工程入口签名并通过 `validate_xinge_flow.py --mode file` 静态合规自检）
- **单文件调试**：文件底部已预置 `if __name__ == '__main__':` 脱敏单测块；单测前请先在**信鸽客户端 IDE 刷新项目文件树**确认新文件已被识别（确保后续能正常同步上传云端），取消单测块注释并填入后台调试参数即可独立运行。
- **顺序化与自动加固摘要**：<1~2 行说明关键实现细节，例如：采用单 `start()` 从上至下顺序直写风格，已动态化请求时间戳与租户参数、补齐 `timeout=30` 及 `'RPA日期'` 前导英文单引号；若含 `# TODO: [强风控加签]` 则明确指出待补签名的代码行号与请求参数位置。>

### ② 待粘贴的 `start_execute.py` 挂载代码片段
单测通过后，请将文件重命名为正式模块 `<正式模块名>.py`（去掉 `_create_temp` 后缀），并将以下片段（已对齐当前工程 `start_execute.py` 实际调用签名）手动挂载至 `start_execute.py`，随后可运行 `/xinge-check <信鸽应用目录>` 一键投产验收：

```python
# 1. 顶部导入新增
import <正式模块名>

# 2. 在 start_execute.py 调度循环内新增（实参列表与目标工程既有兄弟流程保持一致）
#=================================<流程中文KEY>==============================================
result = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='<流程中文KEY>')
zd_opt_key = result['zd_opt_key']
if result['zd_opt_result'] == False:
    GLV_LOG.p().info(f'{account}-开始执行-{zd_opt_key}')
    result = <正式模块名>.start(<对齐当前工程start_execute的实际实参列表, 如 start_date, end_date, account, shop_name, zd_opt_key>)
    if result == True:
        save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
    else:
        _zd_result = False
else:
    GLV_LOG.p().info(f'{account}-未配置或已执行-{zd_opt_key}，当前跳过')
```

### ③ 信鸽后台与环境核对清单
- **账号流程开关（`config.应用流程`）**：确认执行账号的 `应用流程` 配置已包含 `<流程中文KEY>`（须与 `curr_process` 完全一致）。
- **入库与观远 BI 配置（`info.otherData`）**：
  - 数据库存储（MySQL / PostgreSQL）：核对 `otherData["<流程中文KEY>"]` 已配置 `表名称`、`字段对照表` 及 `索引字段`。
  - 观远 BI 追加存储：核对 `otherData["<流程中文KEY>_unique"]` 已配置对应的 24 位观远数据集 `dsId`（未配置会导致静默跳过入库）。
- **依赖与联调核对**：<注明“仅使用标准库及当前工程既有 `zbot` / `a*` / 本地工具模块，无额外 `pip` 依赖”，或列出新增第三方包及 `# TODO: [强风控加签]` 待开发者接入签名算法完成最后联调的说明>。
````
