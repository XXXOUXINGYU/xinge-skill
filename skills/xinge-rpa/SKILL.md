---
name: xinge-rpa
description: >-
  Shared core backend (Python AST scripts, reference manuals, and desensitized templates) for Xinge (信鸽 / zbot) RPA workflows, powering `/xinge-migration`, `/xinge-create`, and `/xinge-check`.
  Activate on general natural-language requests to convert Yingdao (影刀 / ShadowBot / xbot / xbot_visual) flows to Xinge, write Xinge `zbot` / `a*` pack automation, or audit `start_execute.py` flow mounting.
disable-slash-command: true
user-invocable: false
---

# `xinge-rpa` 信鸽 RPA 共享核心底座与自然语言主控规约

本目录（`skills/xinge-rpa/`）是信鸽（Xinge / `zbot` SDK）RPA 工具链的**后台共享核心底座**：
1. **斜杠菜单隐藏设计**：Frontmatter 已声明 `disable-slash-command: true` 与 `user-invocable: false`，使聊天框输入 `/xinge` 时仅精准弹出同级的 **`/xinge-migration`**、**`/xinge-create`**、**`/xinge-check`** 三个独立业务斜杠命令，避免出现多余的 `/xinge-rpa` 选项。
2. **唯一事实源托管**：本目录集中托管零依赖 AST 脚本（`scripts/`）、深度参考手册（`references/`）与脱敏代码模板（`templates/`），供同级三个斜杠命令入口通过 `../xinge-rpa` 统一调用，零冗余副本。
3. **自然语言兜底路由**：当用户未输入斜杠命令、直接用自然语言提出影刀迁移、信鸽新建或投产检查需求时，本规约同样提供完整的三命令路由与闭环约束。

---

## 一、跨端路径寻址基准（`<SKILL_DIR>`）

本 Skill 支持通过 `npx skills add` 或手动拷贝安装到任意 AI Coding Harness 的全局或项目级目录（如 `~/.agents/skills/xinge-rpa`、`~/.claude/skills/xinge-rpa`、`~/.codex/skills/xinge-rpa` 或仓库本地 `skills/xinge-rpa`）。

- **定义 `<SKILL_DIR>`**：指当前被加载的 `SKILL.md` 文件所在的**绝对目录路径**。
- **强制寻址规则**：调用内置 AST 辅助脚本、按需查阅技术参考手册或读取代码模板时，**必须始终以 `<SKILL_DIR>` 为基准拼接路径**，严禁假设用户当前工作目录（`cwd`）下存在 `scripts/`、`references/` 或 `templates/`：
  - 内置脚本：`python "<SKILL_DIR>/scripts/<script_name>.py" ...`
  - 参考手册：`<SKILL_DIR>/references/<doc_name>.md`
  - 代码模板：`<SKILL_DIR>/templates/<template_name>.tpl`

---

## 二、三条不可违背的全局执行红线

### 红线 1：严格入参门禁（缺参即追问，绝不盲扫工作区）

收到请求的第一时间，判定目标命令并核对下表**最小必填定位项**。**只要首句（含当前会话已知上下文）缺少任一必填项，严禁调用文件搜索、目录遍历或 AST 脚本盲目扫描工作区浪费 Token**，必须立即停止并按【第五节 · 模板 A】追问缺失项：

| 命令 | 最小必填入参 |
| :--- | :--- |
| **`xinge-migration`** | ① **源影刀定位**：具体的 `processN.py` 文件路径，**或** `影刀工程目录 + 中文子流程名`<br/>② **目标信鸽定位**：已建好的目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录` |
| **`xinge-create`** | ① **目标信鸽定位**：目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录`<br/>② **流程名称与业务需求**：目标平台、流程中文 KEY（如 `报表-快递分析-快递运费计算`）、日期粒度或筛选口径<br/>③ **实现依据**（四选一）：抓包 `cURL`/HAR/报文、明确网页 UI 步骤、同目录参考流程文件、或已登录浏览器的平台导出菜单路径（用于 `chrome-devtools` 自动抓包） |
| **`xinge-check`** | ① **目标信鸽路径**：待检查的信鸽应用目录（如 `.../95`），或待检查的子流程 `.py` 文件路径 |

### 红线 2：强制只读极简 Plan 闸门（先确认，后一气呵成交付）

对于 **`xinge-migration`** 与 **`xinge-create`**：
1. 必填入参齐备后，无论宿主环境是否开启原生 `/plan` 模式，**必须先停留在只读分析阶段**（仅允许运行只读探测/提取脚本、读取必要的源流程文件与参考手册，**严禁创建或修改任何业务代码文件**）。
2. 只读分析完毕后，仅向用户输出【第五节 · 模板 B：极简 Plan 确认单】：
   - **`源 → 目标落盘路径`**（新建流程为 `实现依据 → 目标落盘路径`）；
   - **`3~5 行主要业务步骤概要`**；
   - 仅当存在无法从源码或报文推断的业务阻塞点时才附带 **1 行精炼提问**（不罗列冗长字段表）。
3. **未经用户明确确认，严禁落盘写文件**；用户确认后一次性完成代码生成并静默运行单文件校验自检，执行期间不再琐碎追问。

### 红线 3：禁改 `start_execute.py` 与 `a<19位数字>` 公共指令集目录

1. **严禁自动修改 `start_execute.py`**：子流程生成阶段绝不触碰 `start_execute.py`（除非用户在后续对话中显式要求代为挂载），仅在交付卡片中输出待粘贴的挂载代码片段供开发者单测转正后手动粘贴。
2. **严禁触碰 `a<19位数字>` 公共指令集目录**：严禁修改、新增或嵌套拷贝 `a8499646584401379328`、`a8509353705923231744`、`a8509782927837839360` 等公共指令包目录，严禁导入嵌套路径 `a<数字>.a<数字>.*`。
3. **目标落盘命名规范**：
   - 用户已指定具体目标 `.py` 文件路径 → 直接写入该文件；
   - 用户仅提供目标信鸽应用目录、未指定具体文件名 → 自动跟随该目录既有业务模块前缀风格（如 `p_` 单据、`r_` 报表、`sycm_` 生意参谋；无既有前缀时按业务语义取 `p_`/`r_`/`flow_`），在该目录下新建：
     - 迁移子流程：**`<应用前缀>_<英文语义>_migration_temp.py`**（例：`r_express_freight_migration_temp.py`）
     - 新建子流程：**`<应用前缀>_<英文语义>_create_temp.py`**（例：`r_refund_detail_create_temp.py`）

---

## 三、内置脚本 CLI 契约与按需加载资源表

### 1. 三大零依赖 Python AST 辅助脚本（`scripts/`）

1. **定点定位并无损解包影刀子流程**：
   ```bash
   # 方式 A：已知具体 processN.py 路径
   python "<SKILL_DIR>/scripts/locate_and_extract_yingdao.py" --file "<processN.py>" [--dump-payloads "<临时目录>"] [--json]

   # 方式 B：已知影刀工程目录 + 中文子流程名（仅读 package.json 定点定位，不扫无关流程）
   python "<SKILL_DIR>/scripts/locate_and_extract_yingdao.py" --project "<影刀目录>" --name "<中文子流程名>" [--dump-payloads "<临时目录>"] [--json]
   ```
   > **提示**：当源流程包含 `rest_request` 复杂表单或百列 `rpt_config` JSON 时，务必传入 `--dump-payloads "<系统或会话临时目录>"`（切勿指向用户源码或样本目录），直接从导出的 UTF-8 `.json` 文件读取完整列配置与解码参数，杜绝手抄漏列或多层转义损坏。

2. **轻量探测目标信鸽环境**：
   ```bash
   python "<SKILL_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]
   ```
   > 返回目标目录既有 `.py` 命名前缀、`start_execute.py` 已注册 `curr_process` 流程 KEY 清单（防重名）及顶层 `a*` 公共指令集可用函数签名（自动跳过嵌套 `a*/a*` 副本）。

3. **双模式静态合规校验器**：
   ```bash
   # 模式 1：单文件自检（AI 生成子流程后必须静默运行，确保 0 ERROR, 0 WARN 后再交付）
   python "<SKILL_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的子流程.py>" [--json]

   # 模式 2：项目级投产前全链路审计（专供 xinge-check 命令）
   python "<SKILL_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<信鸽应用目录>" [--json]
   ```

### 2. 按需渐进加载参考手册与模板（`references/` & `templates/`）

请根据当前所处阶段按需读取，避免一次性无差别加载全部文档：

| 资源路径（相对于 `<SKILL_DIR>`） | 触发读取时机 |
| :--- | :--- |
| `references/xinge-conventions.md` | `xinge-migration` / `xinge-create` 编码前必读：核对 `GLV_Z`、幂等闭环、补列单引号、入库契约与质量红线 |
| `references/zbot-and-packs-api.md` | 编码涉及 `zbot` SDK（`zweb`/`ZPATH`/`date`/`text`/`log`）或三大 `a*` 公共指令包调用签名时读取 |
| `references/yingdao-to-xinge-mapping.md` | 仅 `xinge-migration` 读取：核对 `xbot_visual` 闭区间/`in` 语义陷阱、`selectorsV2.xml` 与 `xbot_extensions` 映射 |
| `references/browser-capture-workflow.md` | 仅 `xinge-create` 启用 `chrome-devtools` MCP 自动操作已登录浏览器抓包逆向时读取 |
| `templates/flow_http_export.py.tpl` | 编写基于「复用登录页 Cookie + HTTP 查询/异步导出/轮询/下载/加列/入库」的子流程时参考 |
| `templates/flow_ui_automation.py.tpl` | 编写基于「`zbot.zweb` (`XPATH`/`ZPATH`) 页面交互 + 下载落盘 + 加列/入库」的子流程时参考 |
| `templates/app_scaffold/*.tpl` | **仅当用户显式要求“初始化全新信鸽应用框架/工程骨架”时读取**（含 `_tools.json`、`main.py`、`global_data.py`、`start_execute.py` 四份脱敏骨架） |

---

## 四、三条命令精确分步执行 SOP

### 1. `xinge-migration`（影刀子流程迁移至信鸽）

- **Step 1 · 入参门禁**：核对「源影刀定位」+「目标信鸽定位」。缺项立即输出【模板 A】追问并终止本轮。
- **Step 2 · 只读解包与环境探测**：
  1. 运行 `locate_and_extract_yingdao.py`（带 `--dump-payloads "<临时目录>"` 保存完整 HTTP 报文与列配置）；若 `--name` 未精确命中返回模糊候选列表，列出候选向用户确认。
  2. 并行运行 `inspect_xinge_env.py --xinge "<目标信鸽路径>"` 感知命名前缀、已挂载 `curr_process` 与本地 `a*` 公共包签名。
  3. 分段读取目标 `processN.py`、脚本自动追踪出的同包被调辅助流 `processM.py`（如公共轮询子流程），以及 `references/yingdao-to-xinge-mapping.md`、`references/xinge-conventions.md`、`references/zbot-and-packs-api.md`。
- **Step 3 · 极简 Plan 闸门**：确定落盘路径（未指定 `.py` 则定名为 `<前缀>_<英文语义>_migration_temp.py`），按【模板 B】输出极简 Plan 确认单并等待用户确认。
- **Step 4 · 单文件自包含代码生成**（用户确认后执行）：
  - **辅助流与扩展内联规则**：
    - 同应用被调辅助子流程 `processM.py` 一律提炼内联为当前 `.py` 内的 `_私有辅助函数`，准确还原 `finally: args["out"] = ...` 出参回传；
    - `xbot_extensions` 扩展指令优先映射 `zbot` SDK 或目标环境顶层 `a*` 公共包；若确无对应公共指令，只读查阅源工程 `xbot_extensions/<activity>/` 实现并内联为当前 `.py` 的 `_私有辅助函数`（严禁改动 `a*` 目录；若涉及额外第三方库，在交付卡片第 ③ 段提示 `pip` 依赖）。
  - **外严内优编码准则**（详见 `references/xinge-conventions.md` 与 `templates/flow_*.py.tpl`）：
    1. 顶部三引号 docstring 写明原中文流程名；统一使用 `import zbot.log`（`zbot.log.info/warning/error`）与 `from global_data import GLV_Z`；模块顶层严禁任何未受 `if __name__ == '__main__':` 保护的执行性函数调用（`web = zweb()` 建议在 `start()` 或辅助函数内按需获取）；
    2. 标准入口签名 `def start(start_date, end_date, account, shop_name, flow_name):` 返回真实 `bool`；按认证/动态令牌、查询、触发导出、精确轮询、下载入库拆分为职责单一的 `_私有辅助函数`，配 `# 1. 步骤说明` 中文注释；
    3. 规避影刀高危语义陷阱：`workflow.range_iterator(start, stop, step)` 为**闭区间** → `range(int(start), int(stop) + 1, int(step))`；`workflow.test(op1, "in", op2)` 为 **`op2 in op1`**；`zbot.text.extract_content` 未命中返回空串 `''`（使用 `if not val:` 判断）；
    4. 自动清除抓包硬编码与死代码：将请求 URL、Headers（含 `referer`）和 Body 中写死的抓包时间戳（如 `ts___=<写死13位时间戳>`、`_t=<写死13位时间戳>`）全部替换为动态毫秒时间戳 `int(time.time() * 1000)`；将写死的客户公司/店铺 ID（如 `owner_co_id=<写死数字>`）替换为从 `ck.dic` 或页面动态提取；异步任务轮询优先按导出接口返回的真实 `task_id` / `down_id` 精确匹配；100% 无损保留导出列集合与列顺序；
    5. 健壮性加固：所有 `requests.*` 调用显式携带 `timeout=30`（大文件下载可设 `timeout=120`）；子流程内通过 `web.open(...)` 打开的临时页签必须使用 `try...finally: page.close()` 确保关闭（`web.get_current_page()` 主登录页签由 `main.py` 托管，子流程内勿关）；
    6. 标准幂等、补列与入库闭环：`deter_exe_msg(glv=GLV_Z, sign=execute_tag, ...) == True` 跳过 → `folder_create` + `Tools.get_file_name` → `add_excel_col` 中 **`'RPA日期': "'" + target_date` 必须带前导英文单引号** → `data_storage(..., file_ident=f'{flow_name}_unique')` → `save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)`；
    7. 底部固定附上 `### 测试` + `if __name__ == '__main__':` 全注释脱敏单测块 + `pass`（统一使用 `demo_account`、`示例旗舰店`、`BASE65:<替换为信鸽后台调试参数>` 等占位符，严禁拷贝源样本中的真实账号、店铺名、密码或私钥）。
- **Step 5 · 静默单文件校验**：运行 `validate_xinge_flow.py --mode file --path "<生成的.py>"`。若出现任何 `[ERROR]` 或 `[WARN]`，立即自动修正并复检直至 `0 ERROR, 0 WARN`。
- **Step 6 · 三段式交付**：按【模板 C】输出紧凑三段式交付卡片。

---

### 2. `xinge-create`（全新开发信鸽业务子流程 / 可选初始化应用框架）

- **Step 1 · 入参门禁与边界判定**：
  - 核对「目标信鸽定位」+「流程名称与业务需求」+「实现依据」。缺项立即按【模板 A】追问。
  - **单文件 vs 应用骨架边界**：**默认仅生成单个业务子流程 `.py` 文件**（绝不覆盖或新建 `main.py` / `start_execute.py`）。仅当用户显式要求“初始化全新信鸽应用框架 / 创建完整工程入口骨架”时，才在确认后结合 `templates/app_scaffold/` 生成脱敏的 `_tools.json`、`main.py`、`global_data.py`、`start_execute.py`（已存在的文件默认不覆盖）。
- **Step 2 · 只读环境探测与需求逆向**：
  1. 运行 `inspect_xinge_env.py --xinge "<目标信鸽路径>"` 获取目录前缀风格与可用 `a*` 指令。
  2. 根据用户提供的实现依据执行只读采集：
     - **抓包 `cURL` / HAR / 报文**：解析请求方法、多域 Cookie、动态隐藏令牌（如 `__VIEWSTATE` / CSRF）、查询与导出参数、轮询下载链路，剥离抓包瞬态时间戳与写死租户 ID。
     - **网页 UI 步骤**：映射为 `zbot.zweb` (`PathType.XPATH` / `PathType.ZPATH`) 页面元素交互与下载落盘等待。
     - **同目录参考流程**：只读分析参考 `.py` 的认证、日期切分与轮询模式。
     - **已登录浏览器导出路径（`chrome-devtools` MCP 高阶模式）**：读取 `references/browser-capture-workflow.md`，通过 `chrome-devtools` 在已登录页面执行只读查询与导出抓包，自动提取完整 HTTP 导出契约与全部列配置（若遇强签名风控则按手册三级策略平滑降级为页面上下文请求或 `zbot.zweb` UI 流；若当前环境未连接 `chrome-devtools` MCP，直接提示用户开启 MCP 或提供 `cURL`/UI 步骤）。
- **Step 3 · 极简 Plan 闸门**：确定落盘路径（未指定 `.py` 则定名为 `<前缀>_<英文语义>_create_temp.py`），按【模板 B】输出极简 Plan 确认单并等待确认。
- **Step 4 · 代码生成**：读取 `references/xinge-conventions.md`、`references/zbot-and-packs-api.md` 及对应模板（`templates/flow_http_export.py.tpl` 或 `templates/flow_ui_automation.py.tpl`），遵循与 `xinge-migration` Step 4 相同的外严内优标准生成代码。
- **Step 5 · 静默单文件校验**：运行 `validate_xinge_flow.py --mode file --path "<生成的.py>"`，确保 `0 ERROR, 0 WARN`。
- **Step 6 · 三段式交付**：按【模板 C】输出紧凑三段式交付卡片。

---

### 3. `xinge-check`（投产前全链路挂载与合规检查）

当开发者完成单文件调试、去掉 `_migration_temp` / `_create_temp` 后缀并将挂载片段粘贴进 `start_execute.py` 后，调用本命令做投产前静态验收：

- **Step 1 · 入参门禁**：核对「目标信鸽路径」（目录或 `.py` 文件）。缺项按【模板 A】追问。
- **Step 2 · 执行静态审计**（纯只读操作，无需 Plan 确认闸门）：
  - 若目标为信鸽应用目录：
    ```bash
    python "<SKILL_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<信鸽应用目录>"
    ```
  - 若目标为单个 `.py` 文件：先运行 `--mode file --path "<目标.py>"`；若其父目录存在 `start_execute.py`，同步运行 `--mode project --xinge "<父目录>"` 核查该文件在调度入口中的挂载闭环。
- **Step 3 · 输出结构化检查报告**：
  - 清晰列出检查结论（通过 / 存在阻断错误 `[ERROR]` / 存在风险提示 `[WARN]`）；
  - 逐条定位问题文件、行号与修复办法（涵盖：`start_execute.py` `import` 模块存在性、误挂载 `*_temp` 临时模块、`<module>.start(...)` 参数签名匹配、`dete_exec_msg_sub` 与 `save_msg` 幂等标识闭环、目录内未转正/未挂载文件提示、模块顶层未保护执行调用残留、`'RPA日期'` 前导单引号、请求 `timeout`、临时页签 `close()` 及硬编码敏感信息）；
  - 未经用户明确指令修改前，保持只读，仅在报告中给出精确修复代码片段。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

**1) `xinge-migration` 缺参追问：**
```markdown
请补充迁移所需的必填定位信息（无需扫描整个工作区）：
1. **源影刀流程**：具体的 `processN.py` 路径，或 `影刀工程目录 + 中文子流程名`
2. **目标信鸽位置**：目标信鸽应用目录（将自动生成 `*_migration_temp.py`），或指定的目标 `.py` 文件路径

示例：
- `/xinge-migration 把 D:\Yingdao\JST_App 里的「报表-快递分析-快递运费计算」迁移到 D:\Xinge\JST_95`
- `/xinge-migration 源 D:\Yingdao\JST_App\xbot_robot\process2.py 迁移到 D:\Xinge\JST_95\r_express_freight.py`
```

**2) `xinge-create` 缺参追问：**
```markdown
请补充新建信鸽子流程所需的必填信息：
1. **目标信鸽位置**：目标信鸽应用目录（将自动生成 `*_create_temp.py`），或指定的目标 `.py` 文件路径
2. **流程名称与业务需求**：平台名称、流程中文 KEY 及取数日期/筛选规则
3. **实现依据**（四选一）：抓包 `cURL`/报文、网页 UI 操作步骤、同目录参考 `.py` 文件、或已登录浏览器的导出菜单路径（启用 `chrome-devtools` 自动抓包）

示例：
- `/xinge-create 在 D:\Xinge\JST_95 新建「报表-资金分析-店铺账单」，参考同目录 r_sales_theme.py，使用以下抓包 cURL：...`
```

**3) `xinge-check` 缺参追问：**
```markdown
请提供需要执行投产前检查的目标路径（信鸽应用目录或待检 `.py` 文件路径）：
- 示例：`/xinge-check D:\Xinge\JST_95`
```

---

### 模板 B：极简 Plan 确认单模板（只读阶段输出）

```markdown
### 极简执行方案确认

- **路径映射**：`<源影刀文件路径 或 实现依据简述>` → `<目标信鸽落盘完整路径>`
- **主要业务步骤**：
  1. <步骤 1：复用当前登录页获取 Cookie / 动态上下文参数（如 u_co_id、__VIEWSTATE），创建本地下载目录>
  2. <步骤 2：按日期策略执行幂等检查（deter_exe_msg），未执行则发起数据查询与异步导出任务>
  3. <步骤 3：按精确 task_id 轮询导出状态获取下载链接（内联辅助流/剥离抓包硬编码时间戳）>
  4. <步骤 4：下载文件落盘，注入前导单引号 'RPA日期' 等扩展列，调用 data_storage 入库并记录 save_msg>

（可选，仅存在无法推断的业务分歧时保留一行：**待确认项**：<一句话问题>）

确认上述方案后，我将一次性生成完整子流程代码并完成静态合规自检（不会修改 `start_execute.py`）。请回复**确认**继续。
```

---

### 模板 C：紧凑三段式交付卡片模板（自检 `0 ERROR, 0 WARN` 后输出）

````markdown
### ① 落盘路径与单测提示
- **已生成文件**：`<目标落盘完整路径>`（已通过 `validate_xinge_flow.py --mode file` 静态合规自检）
- **单文件调试**：文件底部已预置 `if __name__ == '__main__':` 脱敏单测块；单测前请先在**信鸽客户端 IDE 刷新项目文件树**确认新文件已被识别（确保后续能正常同步上传云端），取消单测块注释并填入后台调试参数即可独立运行。
- **自动加固摘要**：<1~2 行说明本次自动完成的优化，例如：已将抓包写死的 `ts___` 时间戳与 `owner_co_id` 替换为动态提取，补齐 HTTP `timeout=30`、临时页签 `try...finally` 关闭及 `'RPA日期'` 前导英文单引号。>

### ② 待粘贴的 `start_execute.py` 挂载代码片段
单测通过后，请将文件重命名为正式模块 `<正式模块名>.py`（去掉 `_migration_temp` / `_create_temp` 后缀），并将以下片段手动挂载至 `start_execute.py`（挂载完成后可运行 `/xinge-check <信鸽应用目录>` 一键投产验收）：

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
