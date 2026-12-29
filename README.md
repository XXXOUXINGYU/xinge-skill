# `xinge-skill` — 跨端通用信鸽 RPA 迁移、开发与投产验收 Skill 套件（v3.0）

本仓库是一套面向**信鸽 RPA（`zbot` SDK + 企业 `a*` 公共指令集）**的跨业务平台通用 AI Coding Skill 套件，全面兼容 **Antigravity**、**Codex**、**Claude Code**、**WorkBuddy**、**CodeBuddy**、**ZCode** 等主流 AI 编程客户端及 `npx skills` 生态。

仓库采用「**1 个隐藏共享核心底座（`xinge-rpa`）+ 3 个独立斜杠命令入口**」架构：在聊天框输入 `/xinge` 时，下拉菜单直接精准弹出 **`/xinge-migration`**、**`/xinge-create`**、**`/xinge-check`** 三个业务斜杠命令（不显示多余的 `/xinge-rpa`），构建“**子流程迁移/新建 → 跨模型去口音 AST 硬锁 → 安全增量接通 `start_execute.py` + 双模联调校验 → 投产前全链路 & 客户端官方审查门禁前置验收**”的一步到位工程闭环。

---

## 核心特性（v3.0）

- **跨模型代码风格硬锁（削平 GPT / DeepSeek / Claude / Gemini 各自口音，统一为地道信鸽原生手笔）**：
  - 常规流（`<250` 行）在**单个入口函数内从上至下顺序直写**，顶层极简（仅 `web = zweb()` 与可选 `FLOW_NAME`，底部预置 `#if __name__ == '__main__':` 连续 8 行紧贴 `#` 的**零改业务正文双模式免 `param` 单测桩**），内置 **5 锚点关键里程碑日志**，子流程主干直跑、异常带 `[阶段名]` 直抛交给 `start_execute.py` 重试；
  - 内置 **`MODEL_ACCENT_*` AST 自动打假门禁**（`--mode file` 及 `*_temp.py` 强检）：自动拦截 `from __future__ import annotations` / `typing` / 类型注解、`zipfile.ZipFile` 验 `.xlsx`（仅真实 `.zip` 字面量豁免）、`NamedTemporaryFile`、密集 `isinstance(..., bool)`、冗余 `class`、函数内嵌套 `def` 闭包、手写 `_openpyxl_add_excel_col` 绕过官方 `add_excel_col`、开头网关式入参校验体检、过度 `try...except`、日志直打未截断响应体 `.text`（`MT003`）、顶层未注释调试调用与碎片 `_xxx()` 拆分，强制任意模型返工重写直至清零。
- **1:1 前置信鸽客户端官方审查（`v1.0.30`）门禁、本机单测环境预检 & 公共包/SDK 必崩排雷**：
  - `/xinge-check` 采用**“新严老宽”双档分级**：存量工程零误报（自动反推自定义入口名、局部 `save_msg` 包装函数、豁免历史风格差异），同时前置输出**「信鸽客户端官方审查（`v1.0.30`）门禁预判」**（覆盖 `RP002`、`RP003` `shop_unique_tag`、`RP004` `execute_tag`/`get_file_name`/`add_excel_col`+`data_storage` 联动、`PY001/002/006/008`、隐式漏 `return`、`SC002` 动态 UA 与 `MT001/002/003`）；
  - `inspect_xinge_env.py` 自动将同目录本地加签模块的顶层公开函数置顶并标记 **`[推荐加签入口]`**（折叠冗余内部算法类），同时执行**毫秒级本机单测环境预检**（自动预警 WPS COM `ket.Application` 缺失及 Node `>= v22` 与 `execjs` 加签 JS 冲突）；
  - 精准拦截生产必崩地雷与实战隐患：`GLV_Z['_glv_日期对象']` 补数漏首尾日陷阱（`UNSAFE_GLV_DATE_OBJ_LOOP`）、4 条防静默丢数与防表结构污染规则（`DUPLICATE_CURR_PROCESS_KEY` 同层重复流程 KEY、`END_DATE_MIDNIGHT_TRUNCATION` 结束日期误拼 `00:00:00` 截断、`DAILY_EXEC_TAG_MISSING_DATE` 分日幂等标识漏拼循环日期、`ADD_COL_SCHEMA_DRIFT` 擅增筛选列污染表结构）、`add_excel_col(..., flow_key=flow_name)`（未配 `mteReplace` 必崩）、`add_excel_col(..., end_excel=True)`、`page.wait_element(..., wait=1)` 漏传 `waitType=1`、`page.download` 拼写错误（原生 **`page.downlaod`**）、硬编码 `sec-ch-ua` 请求头（`SC002_HARDCODED_SEC_CH_UA`）、`page.httpsend` 未配对 `page.web_data.pop('data', None)`（`HTTPSEND_MISSING_WEBDATA_POP`）以及应用根目录遗留 `tmp*` 测试文件夹（`LEFTOVER_TEMP_DIR`）。
- **跨任意业务平台通用 & 7 大公共指令集全覆盖 & 毫秒级跨应用秒查**：
  - 实时扫描目标工程实际安装的 **7 大顶层 `a<19位数字>` 企业指令集**（含纵道基础/工具/登录/抖音/淘宝/拼多多/京东 `a8787762173989027840`）、`start_execute.py` 真实入口签名与主流日志（空白新工程统一 `global_data.py` `zbot.log.init_log(pm)` + `GLV_LOG.p()`）；
  - **内置 `--find` 跨应用秒查与最小读取预算红线**：无需手翻影刀 UUID 或信鸽 19 位雪花 ID 目录，本地脚本纯读索引清单 0.1 秒秒定路径，并硬限单应用最多参考 1 个兄弟文件、严禁盲扫 `a*` 公共包，大幅压缩 Token 消耗；
  - **全新空白应用零参考开箱即稳**：内嵌无雷「信鸽标准单函数黄金代码骨架」，无既有代码参考时强制锁定 `.tpl` 模板与骨架填槽。
- **锁定 `chrome-devtools` MCP 接管当前浏览器抓包 & `R0/R6/R5/R1` 四级去 `# TODO` 加签破局阶梯**：
  - 抓取接口**仅允许使用 `chrome-devtools` MCP** 接管当前已登录 Chrome（强制预检 `--autoConnect`，未装或漏 `--autoConnect` 时主动 1 句问代配并严禁调 `list_pages` 防弹空白受控窗口，未开 `chrome://inspect/#remote-debugging` 立即停止提示绝不死磕，严禁扒前端混淆 JS）；
  - 遇疑似加签参数按从轻到重四级推进并验证响应直达 **`S3` 判据**（有效业务 JSON 非空壳或 `PK\x03\x04` 合法表格流，排除 `HTTP 200 + 0字节空 body` 静默风控）：① 优先复用同目录 `[推荐加签入口]` 或已装企业 `a*` 包；② **`R0` 消融**剥离签名/透传会话凭证；③ **`R6` 页面主世界 XHR/`fetch` 原厂自动挂签**（通过 `page.executescriptV3` 在主世界发包，注意隔离域 `httpsend`/`downlaod` 不触发主世界拦截器）；④ **`R5` 原厂 SDK 显式借签**（3~5 行 `page.executescriptV3`）；⑤ **`R1` 标准摘要还原** vs **≤ 4 次探测硬熔断**——仅前 4 级均未达 `S3` 时才顺序留空标注 `# TODO`，绝不硬啃 JSVMP 混淆源码。

---

## 仓库目录架构

```text
Xinge-Skill/
├── .gitignore                                  # 隔离本地调试样本、日志与缓存
├── .agents/
│   └── skills.json                             # 本仓库本地调试自发现入口（自动加载 skills/*）
├── README.md                                   # 跨端安装配置指南与三斜杠命令实战手册
├── tests/                                      # 离线 unittest 回归测试套件（位于 skills/ 外，不随 Skill 分发）
│   ├── test_validate_xinge_flow.py             # 静态校验器规则正反例 + R6/R5 零误报 + CLI 烟雾测试
│   ├── test_inspect_and_locate.py              # 环境探针与影刀解包器离线合成目录测试
│   └── test_templates_and_docs.py              # 模板 0 ERROR/WARN 校验与文档防漂移健康断言
└── skills/
    ├── xinge-migration/                        # [斜杠命令入口 1] /xinge-migration 影刀子流程无损顺序迁移
    │   └── SKILL.md
    ├── xinge-create/                           # [斜杠命令入口 2] /xinge-create 全新顺序开发信鸽子流程/应用骨架
    │   └── SKILL.md
    ├── xinge-check/                            # [斜杠命令入口 3] /xinge-check 投产前动态签名与合规审计
    │   └── SKILL.md
    └── xinge-rpa/                              # [共享核心底座] 隐藏斜杠菜单，唯一托管脚本/手册/模板
        ├── SKILL.md                            # 共享底座说明与自然语言兜底路由（disable-slash-command: true）
        ├── references/                         # 按需渐进加载的技术参考手册
        │   ├── xinge-conventions.md            # 单函数顺序积木代码规范、动态入口签名、既有工具复用与幂等补列契约
        │   ├── zbot-and-packs-api.md           # zbot SDK（含 page.downlaod/httpsend/executescriptV3）+ 常见企业 a* 指令集速查
        │   ├── yingdao-to-xinge-mapping.md     # 影刀 xbot_visual / moduleN / magic_activities / 扩展包顺序拍平映射字典
        │   └── browser-capture-workflow.md     # chrome-devtools MCP 接管当前浏览器抓包（防死磕/禁扒JS）与加签留空 TODO 规约
        ├── templates/                          # 100% 脱敏的单函数从上至下顺序直写代码模板
        │   ├── flow_http_export.py.tpl         # 顶层极简 + 单 start() 顺序直写 HTTP/同源会话导出入库模板
        │   ├── flow_json_to_excel.py.tpl       # 顶层极简 + 单 start() API JSON 拉取 + openpyxl 全文本 '@' 写盘模板
        │   ├── flow_ui_automation.py.tpl       # 顶层极简 + 单 start() 顺序直写 zbot.zweb (XPATH/ZPATH) 交互模板
        │   └── app_scaffold/                   # 空白新应用自动补齐缺失入口时使用的三文件骨架模板（绝不碰 _tools.json）
        │       ├── main.py.tpl
        │       ├── global_data.py.tpl
        │       └── start_execute.py.tpl
        └── scripts/                            # 零第三方依赖（纯 Python 3.8+ 标准库）定点 AST 工具
            ├── locate_and_extract_yingdao.py   # 定点解包影刀流程（支持 --find 跨应用秒查、上游主控真实流程 KEY 自动反查）与百列报文提取
            ├── inspect_xinge_env.py            # 动态扫描目标信鸽工程签名/本地模块/企业 a* 包（支持 --find 跨 project 目录秒查）
            └── validate_xinge_flow.py          # 双模式校验器（动态签名对齐、page.downlaod 拼写防呆、顺序风格与幂等闭环审计）
```

---

## 安装与跨端配置指南

> **前置依赖**：本机需安装 **Python 3.8+**（`xinge-rpa/scripts/` 下所有辅助工具仅使用 Python 标准库，无需额外 `pip install`）。

### 方式一：复制下面这段话直接发给你的 AI Agent 自动安装（最省心）

无需手敲命令或查找配置目录，直接复制下方代码块发送给 **Antigravity / Codex / Claude Code / WorkBuddy / CodeBuddy** 中的任意 Agent，即可自动完成整套拉取、安装与环境自检：

```text
请帮我安装信鸽 RPA Skill 套件（xinge-skill）：
1. 优先从 GitHub 仓库 https://github.com/XXXOUXINGYU/xinge-skill.git 拉取（若国内网络访问受限，请改用 Gitee 镜像 https://gitee.com/ouxingyudee/xinge-skill.git）；
2. 将仓库 skills/ 目录下的全部 4 个子目录（共享底座 xinge-rpa + 三个斜杠命令入口 xinge-migration、xinge-create、xinge-check）一并安装到当前 AI 客户端的全局 Skills 目录（例如 ~/.agents/skills/、~/.claude/skills/、~/.codex/skills/、~/.workbuddy/skills/ 或 ~/.codebuddy/skills/，若支持 npx skills 也可整仓安装），完成后清理临时克隆目录；
3. 运行一次 python "<全局skills目录>/xinge-rpa/scripts/inspect_xinge_env.py" --help 验证本机 Python 3.8+ 环境与内置脚本可用，并向我确认 /xinge-migration、/xinge-create、/xinge-check 三个斜杠命令已就绪。
```

### 方式二：通过 `npx skills` 命令行一键整仓安装

```bash
# 全局安装整仓 4 个目录（xinge-rpa 底座 + 3 个斜杠命令）并同步至本机 AI Coding 客户端（GitHub 源）
npx skills add XXXOUXINGYU/xinge-skill -g

# 国内网络可直接使用 Gitee 镜像源一键全局安装
npx skills add https://gitee.com/ouxingyudee/xinge-skill.git -g

# 或仅安装到当前项目工作区
npx skills add XXXOUXINGYU/xinge-skill
```

### 方式三：五大主流 AI Coding 平台手动配置

克隆本仓库（GitHub：`https://github.com/XXXOUXINGYU/xinge-skill.git` / Gitee：`https://gitee.com/ouxingyudee/xinge-skill.git`）后，将 `skills/` 下的 **4 个子目录**（`xinge-rpa`、`xinge-migration`、`xinge-create`、`xinge-check`）一并复制到对应平台的 `skills/` 目录下即可生效：

| 平台 | 全局安装目标目录（放入全部 4 个子目录） | 项目级安装目标目录（仅当前工作区生效） |
| :--- | :--- | :--- |
| **Antigravity** | `~/.agents/skills/`<br/>（Windows: `%USERPROFILE%\.agents\skills\`） | `<项目根>/.agents/skills/`<br/>或在 `.agents/skills.json` 中指向 `skills` |
| **Codex** | `~/.codex/skills/` 或 `~/.agents/skills/`<br/>（Windows: `%USERPROFILE%\.codex\skills\`） | `<项目根>/.codex/skills/` |
| **Claude Code** | `~/.claude/skills/`<br/>（Windows: `%USERPROFILE%\.claude\skills\`） | `<项目根>/.claude/skills/` |
| **WorkBuddy** | `~/.workbuddy/skills/` 或 `~/.agents/skills/`<br/>（也可在客户端 **设置 → 技能管理 → 导入本地技能** 依次导入 `skills/` 下目录） | `<项目根>/.workbuddy/skills/` |
| **CodeBuddy** | `~/.codebuddy/skills/` 或 `~/.agents/skills/`<br/>（也可在 IDE **Skills 面板 → 添加本地 Skill** 导入 `skills/` 下目录） | `<项目根>/.codebuddy/skills/` |
| **ZCode** | `~/.zcode/skills/`<br/>（Windows: `%USERPROFILE%\.zcode\skills\`） | `<项目根>/.zcode/skills/` |

---

## 配置 `chrome-devtools` MCP 接管当前 Chrome 浏览器抓包

在执行 `/xinge-create` 开发全新子流程时，**接口抓取唯一指定使用 `chrome-devtools` MCP**，直接接管你当前已登录业务后台的日常 Chrome 浏览器（**无需敲命令行另起新空白浏览器**；若你尚未安装该 MCP，运行 `/xinge-create` 时 Agent 也会自动检测并询问是否帮你一键写入配置）：

1. **在当前 Chrome 中开启远程调试开关（需 Chrome 144+）**：
   - 在你正在使用的 Chrome 地址栏输入并打开：`chrome://inspect/#remote-debugging`
   - 勾选 **`Allow remote debugging for this browser instance`**。
2. **在 AI 客户端启用 `chrome-devtools` MCP（必须显式携带 `--autoConnect` 参数）**：
   - **Antigravity / Codex / Claude Code / WorkBuddy / CodeBuddy / ZCode**：在对应客户端的 MCP 配置文件（如 Antigravity 的 `~/.gemini/config/mcp_config.json`、CodeBuddy 的 `~/.codebuddy/.mcp.json`、WorkBuddy 的 `~/.workbuddy/mcp.json`、Claude Code 的 `~/.claude.json`、ZCode 的 `~/.zcode/cli/config.json`）中添加（注意：缺少 `--autoConnect` 会弹出全新空白受控浏览器而非接管当前已登录窗口）：
     ```json
     {
       "mcpServers": {
         "chrome-devtools": {
           "command": "npx",
           "args": [
             "-y",
             "chrome-devtools-mcp@latest",
             "--autoConnect"
           ]
         }
       }
     }
     ```
3. **人工点击一次「允许」**：当 AI 首次调用 `chrome-devtools` MCP 接管浏览器时，Chrome 会弹出授权提示框，点击 **「允许（Allow）」** 即可（若浏览器版本过低或未开启上述开关，AI 会直接提示你完成后再继续，不会盲目死磕重试）。

---

## 工程闭环工作流

```mermaid
flowchart LR
    A["1. 迁移或新建子流程<br/>/xinge-migration · /xinge-create"] --> B["2. 只读探测与抓包<br/>100% 自主拍板零停顿"]
    B --> C["3. 直出正式模块并增量接通 start_execute.py<br/>单文件去口音自检 + 全工程签名联调校验"]
    C --> D["4. IDE 刷新文件树 & 单测/联调<br/>后台 config.应用流程填入 KEY 即生效"]
    D --> E["5. 投产前全链路验收<br/>/xinge-check 动态签名与官方门禁预判"]
```

1. **零停顿直出正式模块并安全增量接通 `start_execute.py`**：AI 定点解析需求、动态探测目标工程入口签名与已装企业 `a*` 包/本地工具；只要目标同名正式 `.py` 尚不存在（空白目录自动补齐缺失的 `main.py`/`global_data.py`/`start_execute.py` 骨架，绝不触碰 `_tools.json` 与 `a*` 包目录），**100% 自主拍板不中途暂停求确认**，直接按**单 `def start(...)` 从上至下顺序积木风格**生成正式模块 `.py`，通过 `validate_xinge_flow.py --mode file` 跨模型去口音与 `MT002` 自检清零后，**自动安全增量接通 `start_execute.py`**（100% 复刻当前工程真实变量名与实参签名、只增不改存量块，并追加 `--mode project` 全工程联调校验；仅用户显式要求“暂不挂载”时才生成 `*_temp.py`），最后输出**紧凑三段式交付卡片**。
2. **IDE 刷新与即配即跑**：
   - 在**信鸽客户端 IDE 刷新文件树**确认新 `.py` 文件与 `start_execute.py` 改动已加载（确保云端同步不漏文件）；
   - 既可框选取消新文件底部预置的 `#if __name__ == '__main__':` 连续 8 行全 `#` 注释 `### 测试` 调试块做免 `param` 单文件实测（上线前保持全注释防 `PY008`），也可在信鸽后台 `config.应用流程` 填入交付卡片标明的 `<流程中文KEY>`（并核对 `info.otherData` 与观远 BI `dsId`）直接端到端跑通（未配置 KEY 前后台白名单自动跳过，不影响存量流程）。
3. **投产前验收**：随时执行 `/xinge-check <信鸽应用目录>`，一键审计模块导入存在性、实际调用签名动态匹配、`page.downlaod` SDK 拼写防呆、幂等闭环、`_temp` 残留及客户端官方审查 `v1.0.30` 门禁预判。

---

## 三个斜杠命令入参规范与 Prompt 示例

### 1. 命令必填入参速查表

| 斜杠命令 | 最小必填入参项 | v3.0 核心生成与检查行为 |
| :--- | :--- | :--- |
| **`/xinge-migration`** | 1. **源影刀定位**：`processN.py` 路径，或 `影刀工程目录 + 中文子流程名`<br/>2. **目标信鸽定位**：目标信鸽应用目录，或具体目标 `.py` 路径 | 无歧义直出正式业务模块 `.py` 并安全增量接通 `start_execute.py`（只增不改存量块 + 双模 AST 联调校验）；动态对齐入口签名与本地既有工具，单次辅助流拍平内联进 `start()`，强制通过跨模型去口音与 `MT002` 硬锁 |
| **`/xinge-create`** | 1. **目标信鸽定位**：目标信鸽应用目录，或具体目标 `.py` 路径<br/>2. **页面/需求或实现依据**：目标页面 URL/菜单路径（由 `chrome-devtools` MCP 接管抓包）、同目录参考 `.py`、明确 UI 步骤或接口报文（*未指定中文流程 KEY 或日期粒度时自动推导*） | 100% 自主拍板直出正式模块 `.py`（空白目录自动补齐骨架）并安全增量接通 `start_execute.py`；抓接口唯一锁定 `chrome-devtools` MCP（强制 `--autoConnect` 预检）；`R0/R6/R5/R1` 四级破局，未达 `S3` 留空 `# TODO` |
| **`/xinge-check`** | 1. **目标信鸽路径**：信鸽应用目录（推荐），或待检子流程 `.py` 路径 | 纯只读零停顿审计：动态对照 `start_execute.py` 校验 5/7/9 参数或自定义入口签名、新严老宽防误报、拦截 SDK 必崩雷，并前置输出客户端官方审查 `v1.0.30` 门禁预判 |

---

### 2. 真实感 Prompt 示例（已彻底脱敏）

#### 场景 A：按“影刀目录 + 中文子流程名”定点迁移（`/xinge-migration`）
```text
/xinge-migration 请把 D:\Projects\Yingdao\JST_ERP_Download 工程里的「报表-快递分析-快递运费计算」子流程迁移到信鸽目录 D:\Projects\Xinge\JST_Merchant_95
```

#### 场景 B：含嵌套辅助流与自定义模块的抖店/淘系流程顺序拍平迁移（`/xinge-migration`）
```text
/xinge-migration 将 D:\Projects\Yingdao\DY_Shop_Download\xbot_robot\process89.py（含其单次调用的辅助子流程与自定义模块）按单函数顺序风格迁移到 D:\Projects\Xinge\DY_Merchant_99，并自动对齐目录内现有的 7 参数签名与本地加签工具
```

#### 场景 C：使用 `chrome-devtools` MCP 接管已登录浏览器自动操作抓包新建子流程（`/xinge-create`）
```text
/xinge-create 目标信鸽目录 D:\Projects\Xinge\App_42，新建流程「交易-商品卡成交明细」，按自然日分天导出。当前 Chrome 已开启远程调试并登录好后台，请接管浏览器进入菜单「交易 -> 商品卡分析」操作一次查询与导出抓取接口，搭好完整的单函数顺序子流程框架（若涉及企业包没有的加签参数直接留空标 TODO）。
```

#### 场景 D：参考同目录已有子流程快速新建同类报表（`/xinge-create`）
```text
/xinge-create 在 D:\Projects\Xinge\App_35 下新建「商品-单品排行-周」子流程，按周粒度下载并入库，入口签名与下载入库写法参考同目录的 sycm_goods_product_ranking_day.py，浏览器已登录在对应页面，请通过 chrome-devtools 核对周粒度导出接口参数后生成代码。
```

#### 场景 E：初始化全新信鸽应用骨架并创建首个网页 UI 子流程（`/xinge-create`）
```text
/xinge-create 请在空目录 D:\Projects\Xinge\NewPlatform_01 初始化全新信鸽应用入口框架，并新建首个 UI 自动化子流程「数据中心-经营概览-交易日报」：打开 https://example.com/report/daily，输入开始日期和结束日期，点击「查询」后点击「导出 Excel」，接管另存为对话框落盘入库。
```

#### 场景 F：开发者单测转正并粘贴挂载后执行投产前验收（`/xinge-check`）
```text
/xinge-check 我已经测通 r_express_freight.py 并把它挂载到 D:\Projects\Xinge\JST_Merchant_95\start_execute.py 了，请做一次投产前全链路检查。
```

---

## 开发维护与离线回归测试

仓库根目录 `tests/` 托管纯 Python 3.8+ 标准库编写的离线 `unittest` 回归套件（位于 `skills/` 外，不随 Skill 分发；100% 使用合成临时数据，不读取本机真实信鸽/影刀目录），覆盖 `validate_xinge_flow.py`、`inspect_xinge_env.py`、`locate_and_extract_yingdao.py`、全部 `.tpl` 模板零告警校验及 Skill 文档防漂移断言：

```bash
# 运行全部离线回归单测（1 秒内完成，推荐不生成 __pycache__）
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v

# 或直接运行标准命令
python -m unittest discover -s tests -v
```
