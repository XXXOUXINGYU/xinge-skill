---
name: xinge-create
description: >-
  Develop brand-new Xinge (信鸽 / zbot) RPA business sub-flows from cURL/HAR network captures, web UI steps, sibling reference flows, or live Chrome DevTools MCP capture, and optionally initialize a new Xinge app scaffold.
  Trigger immediately when the user invokes `/xinge-create` or `xinge-create`, or asks to build a new Xinge RPA data-export sub-flow or initialize a Xinge RPA project skeleton.
---

# `/xinge-create` — 全新开发信鸽 RPA 业务子流程规约

本命令用于按信鸽（Xinge / `zbot` SDK）最高工程规范开发全新业务取数子流程（支持抓包 `cURL`/HAR 报文、网页 UI 操作步骤、同目录参考流程，以及基于 `chrome-devtools` MCP 的已登录浏览器自动抓包逆向；并在用户显式要求时支持初始化四层应用入口骨架）。

---

## 一、共享核心底座寻址（`<CORE_DIR>`）与完整性自检

本入口 Skill 与同级共享底座目录 `xinge-rpa` 协同工作（所有 AST 脚本、参考手册与标准代码模板唯一托管于 `xinge-rpa` 中）：

- **`<THIS_SKILL_DIR>`**：当前被加载的 `xinge-create/SKILL.md` 文件所在的绝对目录。
- **`<CORE_DIR>`**：`<THIS_SKILL_DIR>/../xinge-rpa` 解析后的**绝对目录路径**（例如 `~/.agents/skills/xinge-rpa`、`~/.claude/skills/xinge-rpa` 或 `<repo>/skills/xinge-rpa`）。
- **前置底座检查**：首次调用脚本或读取手册前，若检测到 `<CORE_DIR>/scripts/` 目录不存在，**请立即停止并友好提示用户**：
  > 检测到同级共享底座目录 `xinge-rpa` 未安装（缺少 `<CORE_DIR>/scripts/`）。请将仓库 `skills/` 下的 `xinge-rpa` 核心底座与三个斜杠命令目录一并安装到同一 `skills/` 目录（或执行 `npx skills add XXXOUXINGYU/xinge-skill -g` 整仓安装）。
- **强制寻址规则**：严禁假设用户当前工作目录（`cwd`）下存在 `scripts/`、`references/` 或 `templates/`，一切内置资源均以 `<CORE_DIR>` 拼接绝对路径访问。

---

## 二、三条不可违背的全局执行红线

### 红线 1：严格入参门禁（缺参即追问，绝不盲扫工作区）

收到请求的第一时间核对以下**三项最小必填入参**。**只要首句（含当前会话已知上下文）缺少任一项，严禁调用文件搜索、目录遍历或 AST 脚本盲目扫描工作区浪费 Token**，必须立即停止并输出【第五节 · 模板 A】追问缺失项：
1. **目标信鸽定位**：目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录`。
2. **流程名称与业务需求**：目标平台、流程中文 KEY（如 `报表-资金分析-店铺日账单`）、日期拆分粒度或筛选口径。
3. **实现依据**（四选一）：抓包 `cURL`/HAR/HTTP 报文、明确网页 UI 步骤、同目录可复用的参考 `.py` 文件、或已登录浏览器的平台导出菜单路径（用于 `chrome-devtools` MCP 自动抓包）。

### 红线 2：强制只读极简 Plan 闸门（先确认，后一气呵成交付）

1. 必填入参齐备后，无论宿主环境是否开启原生 `/plan` 模式，**必须先停留在只读分析阶段**（仅允许运行环境探测脚本、读取参考文件/手册或执行只读浏览器抓包，**严禁创建或修改任何业务代码文件**）。
2. 只读分析完毕后，仅输出【第五节 · 模板 B：极简 Plan 确认单】（`实现依据 → 目标落盘路径` + `3~5 行主要业务步骤概要`，仅存在无法推断的业务分歧时才附带 1 行提问）。
3. **未经用户明确确认，严禁落盘写文件**；用户确认后一次性完成代码生成与静态合规自检，执行期间不再琐碎打扰。

### 红线 3：禁改 `start_execute.py`、禁碰 `a<19位数字>` 公共包与单文件边界

1. **严禁自动修改既有 `start_execute.py`**：默认绝不触碰 `start_execute.py`，仅在交付卡片第 ② 段提供待粘贴的挂载代码片段。
2. **严禁触碰 `a<19位数字>` 公共指令集目录**：严禁修改、新增或嵌套拷贝 `a8499646584401379328`、`a8509353705923231744`、`a8509782927837839360` 等公共包目录，严禁导入嵌套路径 `a<数字>.a<数字>.*`。
3. **单文件生成 vs 初始化应用骨架边界**：
   - **常规默认行为**：仅生成单个业务子流程 `.py` 文件。用户已指定具体 `.py` 路径则写入该文件；仅给目标信鸽目录则自动跟随该目录既有前缀风格（如 `p_`/`r_`/`sycm_`，无既有前缀按语义取 `p_`/`r_`/`flow_`），新建 **`<应用前缀>_<英文语义>_create_temp.py`**（例：`r_daily_bill_create_temp.py`）。
   - **显式初始化应用骨架**：**仅当用户明确要求“初始化全新信鸽应用框架 / 创建完整工程入口骨架”时**，才在确认后额外基于 `<CORE_DIR>/templates/app_scaffold/` 生成脱敏的 `_tools.json`、`main.py`、`global_data.py`、`start_execute.py`（已存在的文件默认不覆盖）。

---

## 三、内置脚本 CLI 契约与按需加载资源（基于 `<CORE_DIR>`）

### 1. 必用 AST 辅助脚本

```bash
# 1. 轻量探测目标信鸽目录既有文件前缀、已挂载 curr_process 与顶层 a* 可用函数签名
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]

# 2. 单文件静态合规自检（生成代码后静默运行，必须达成 0 ERROR, 0 WARN）
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的子流程.py>" [--json]
```

### 2. 按需查阅参考手册与标准模板

| 资源路径 | 读取时机 |
| :--- | :--- |
| `<CORE_DIR>/references/xinge-conventions.md` | 编码前必读：核对 `GLV_Z`、幂等闭环、`'RPA日期'` 前导单引号、入库契约与代码质量红线 |
| `<CORE_DIR>/references/zbot-and-packs-api.md` | 核对 `zbot` SDK（`zweb`/`ZPATH`/`date`/`text`/`log`）与三大 `a*` 公共指令集精确调用签名 |
| `<CORE_DIR>/references/browser-capture-workflow.md` | **仅在启用 `chrome-devtools` MCP 自动操作已登录浏览器抓包时必读**（含六步抓包 SOP 与三级平滑降级策略） |
| `<CORE_DIR>/templates/flow_http_export.py.tpl` | 编写「复用登录页 Cookie + HTTP 查询/异步导出/精确轮询/下载/加列/入库」子流程时参考 |
| `<CORE_DIR>/templates/flow_ui_automation.py.tpl` | 编写「`zbot.zweb` (`XPATH`/`ZPATH`) 页面交互 + 下载落盘 + 加列/入库」子流程时参考 |
| `<CORE_DIR>/templates/app_scaffold/*.tpl` | **仅在用户显式要求初始化全新信鸽应用框架时读取**（`_tools.json` / `main.py` / `global_data.py` / `start_execute.py`） |

---

## 四、精确分步执行 SOP

- **Step 1 · 入参门禁与边界判定**：核对「目标信鸽定位」+「流程名称与业务需求」+「实现依据」，并确认是否属于显式初始化应用骨架请求。缺项立即输出【模板 A】追问并终止本轮。
- **Step 2 · 只读环境探测与需求逆向**：
  1. 运行 `inspect_xinge_env.py --xinge "<目标信鸽路径>"` 感知目录前缀风格、已注册 `curr_process` 与本地 `a*` 公共包签名。
  2. 按实现依据采集技术契约：
     - **分支 A（抓包 `cURL` / HAR / 报文）**：解析请求方法、多域 Cookie、动态隐藏令牌（如 `__VIEWSTATE` / CSRF）、查询与导出参数、轮询下载链路，识别并剥离写死时间戳（`ts___`）与写死公司/店铺 ID。
     - **分支 B（网页 UI 操作步骤）**：规划 `zbot.zweb` (`PathType.XPATH` / `PathType.ZPATH`，跨 `iframe` 时将 `'zd-iframe-idx'` 置于 `iframe` 节点顶层键) 页面交互与下载框接管等待逻辑。
     - **分支 C（同目录参考流程）**：只读阅读参考 `.py`，对齐其站点认证、动态令牌获取与异步任务轮询模式。
     - **分支 D（已登录浏览器导出菜单路径 + `chrome-devtools` MCP）**：读取 `<CORE_DIR>/references/browser-capture-workflow.md`，通过 `chrome-devtools` 在已登录页面用单日最小负载触发一次查询与导出，拦截 Network 提取完整接口链路与全部导出列配置（若接口受强风控签名保护则按手册平滑降级为 `http_module`/`page.httpsend` 页面上下文请求或 `zbot.zweb` UI 流；若当前环境未连接 `chrome-devtools` MCP，立即提示用户开启 MCP 或补充 `cURL`/UI 步骤）。
- **Step 3 · 极简 Plan 闸门**：确定落盘路径（未指定 `.py` 则定名为 `<前缀>_<英文语义>_create_temp.py`），按【模板 B】输出极简 Plan 确认单并暂停等待用户确认。
- **Step 4 · 代码生成**（用户确认后执行）：
  - 读取 `<CORE_DIR>/references/xinge-conventions.md`、`<CORE_DIR>/references/zbot-and-packs-api.md` 及对应模板（`flow_http_export.py.tpl` 或 `flow_ui_automation.py.tpl`），严守以下编码准则：
    1. 顶部三引号 docstring 写明中文流程名；统一使用 `import zbot.log`（`zbot.log.info/warning/error`）与 `from global_data import GLV_Z`；模块顶层严禁任何未受 `if __name__ == '__main__':` 保护的执行性函数调用；
    2. 标准入口签名 `def start(start_date, end_date, account, shop_name, flow_name):` 返回真实 `bool`；按职责拆分为清晰的 `_私有辅助函数`，配 `# 1. 步骤说明` 中文注释；
    3. 动态化所有瞬态参数：时间戳统一使用 `int(time.time() * 1000)`，租户/店铺标识从 `ck.dic` 或页面动态提取（`zbot.text.extract_content` 未命中返回 `''`，务必用 `if not val:` 判空），异步导出按精确 `task_id` 轮询；
    4. 资源与超时保护：所有 `requests.*` 显式携带 `timeout=30`（大文件下载可设 `timeout=120`）；所有通过 `web.open(...)` 打开的临时页签必须包在 `try...finally: page.close()` 中（`web.get_current_page()` 主登录页签勿关）；
    5. 标准幂等、补列与入库闭环：`deter_exe_msg(glv=GLV_Z, sign=execute_tag, ...) == True` 跳过 → `folder_create` + `Tools.get_file_name` → `add_excel_col` 中 **`'RPA日期': "'" + target_date` 必须带前导英文单引号** → `data_storage(..., file_ident=f'{flow_name}_unique')` → `save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)`；
    6. 底部固定附上 `### 测试` + `if __name__ == '__main__':` 全注释脱敏单测块 + `pass`（统一使用 `demo_account`、`示例旗舰店`、`BASE65:<替换为信鸽后台调试参数>` 等安全占位符）。
- **Step 5 · 静默单文件校验**：运行 `validate_xinge_flow.py --mode file --path "<生成的.py>"`；若有任何 `[ERROR]` 或 `[WARN]`，立即自动修正并复检直至 `0 ERROR, 0 WARN`。
- **Step 6 · 三段式交付**：按【模板 C】输出紧凑三段式交付卡片。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

```markdown
请补充新建信鸽子流程所需的必填信息：
1. **目标信鸽位置**：目标信鸽应用目录（将自动生成 `*_create_temp.py`），或指定的目标 `.py` 文件路径
2. **流程名称与业务需求**：平台名称、流程中文 KEY 及取数日期/筛选规则
3. **实现依据**（四选一）：抓包 `cURL`/报文、网页 UI 操作步骤、同目录参考 `.py` 文件、或已登录浏览器的导出菜单路径（启用 `chrome-devtools` 自动抓包）

示例：
- `/xinge-create 在 D:\Xinge\JST_95 新建「报表-资金分析-店铺日账单」，参考同目录 r_sales_theme.py，使用以下抓包 cURL：...`
- `/xinge-create 目标目录 D:\Xinge\JST_95，新建「报表-仓储分析-出库明细」，已登录 Chrome 请通过菜单「数据报表 -> 仓储分析 -> 出库明细」自动抓包实现`
```

### 模板 B：极简 Plan 确认单模板（只读阶段输出）

```markdown
### 极简开发方案确认

- **路径映射**：`<实现依据简述（如 cURL 报文 / chrome-devtools 抓包 / UI 交互）>` → `<目标信鸽落盘完整路径>`
- **主要业务步骤**：
  1. <步骤 1：复用当前登录页获取 Cookie / 动态状态令牌，创建本地标准下载目录>
  2. <步骤 2：按日期粒度执行幂等检查（deter_exe_msg），未执行则发起查询/筛选与导出请求>
  3. <步骤 3：按精确 task_id 轮询导出结果并流式下载落盘（或通过 zbot.zweb 接管另存为对话框落盘）>
  4. <步骤 4：注入前导单引号 'RPA日期' 等审计列，调用 data_storage 入库并记录 save_msg>

（可选，仅存在无法推断的业务分歧时保留一行：**待确认项**：<一句话问题>）

确认上述方案后，我将一次性生成完整子流程代码并完成静态合规自检（不会修改 `start_execute.py`）。请回复**确认**继续。
```

### 模板 C：紧凑三段式交付卡片模板（自检 `0 ERROR, 0 WARN` 后输出）

````markdown
### ① 落盘路径与单测提示
- **已生成文件**：`<目标落盘完整路径>`（已通过 `validate_xinge_flow.py --mode file` 静态合规自检）
- **单文件调试**：文件底部已预置 `if __name__ == '__main__':` 脱敏单测块；单测前请先在**信鸽客户端 IDE 刷新项目文件树**确认新文件已被识别（确保后续能正常同步上传云端），取消单测块注释并填入后台调试参数即可独立运行。
- **自动加固摘要**：<1~2 行说明关键实现与加固细节，例如：已动态化请求时间戳与租户参数，补齐 HTTP `timeout=30`、临时页签 `try...finally` 关闭及 `'RPA日期'` 前导英文单引号。>

### ② 待粘贴的 `start_execute.py` 挂载代码片段
单测通过后，请将文件重命名为正式模块 `<正式模块名>.py`（去掉 `_create_temp` 后缀），并将以下片段手动挂载至 `start_execute.py`（挂载完成后可运行 `/xinge-check <信鸽应用目录>` 一键投产验收）：

```python
# 1. 顶部导入新增
import <正式模块名>

# 2. 在 start() 的 retry 循环 try 块内新增调度段
#=================================<流程中文KEY>==============================================
result = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='<流程中文KEY>')
zd_opt_key = result['zd_opt_key']
if result['zd_opt_result'] == False:
    zbot.log.info(f'{account}-开始执行-{zd_opt_key}')
    result = <正式模块名>.start(start_date, end_date, account, shop_name, zd_opt_key)
    if result == True:
        save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
    else:
        _zd_result = False
else:
    zbot.log.info(f'{account}-未配置或已执行-{zd_opt_key}，当前跳过')
```

### ③ 信鸽后台与环境核对清单
- **账号流程开关（`config.应用流程`）**：确认执行账号的 `应用流程` 配置已包含 `<流程中文KEY>`（须与 `curr_process` 完全一致）。
- **入库与观远 BI 配置（`info.otherData`）**：
  - 数据库存储（MySQL / PostgreSQL）：核对 `otherData["<流程中文KEY>"]` 已配置 `表名称`、`字段对照表`（含 `RPA日期`、`店铺名`、`RPA账号` 等注入列）及 `索引字段`。
  - 观远 BI 追加存储：核对 `otherData["<流程中文KEY>_unique"]` 已配置对应的 24 位观远数据集 `dsId`（未配置会导致静默跳过入库）。
- **Python 依赖核对**：<注明“仅使用标准库及当前工程既有 `zbot` / `a*` 指令集，无额外 `pip` 依赖” 或 列出新增第三方包名及版本建议>。
````
