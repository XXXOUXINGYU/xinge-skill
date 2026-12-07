# `xinge-skill` — 跨端通用信鸽 RPA 迁移、开发与投产验收 Skill 套件（v2.0）

本仓库是一套面向**信鸽 RPA（`zbot` SDK + 企业 `a*` 公共指令集）**的跨业务平台通用 AI Coding Skill 套件，全面兼容 **Antigravity**、**Codex**、**Claude Code**、**WorkBuddy**、**CodeBuddy** 等主流 AI 编程客户端及 `npx skills` 生态。

仓库采用「**1 个隐藏共享核心底座（`xinge-rpa`）+ 3 个独立斜杠命令入口**」架构：在聊天框输入 `/xinge` 时，下拉菜单直接精准弹出 **`/xinge-migration`**、**`/xinge-create`**、**`/xinge-check`** 三个业务斜杠命令（不显示多余的 `/xinge-rpa`），构建“**子流程迁移/新建 → 开发者独立单测与手动挂载 → 投产前全链路静态验收**”的安全工程闭环。

---

## 核心特性（v2.0）

- **1:1 还原影刀积木阅读体验的「单函数从上至下顺序直写」代码风格**：
  - 彻底摒弃后端过度工程化的碎片拆分——**顶层极简零多余全局常量，零单次调用的 `_xxx()` 下划线私有函数**；
  - 主流程在**单个 `def start(...)` 内从上至下顺序一气呵成**（单方法 100~300 行完全自然），配 `# 1. ...`、`# 2. ...` 步骤编号注释一一对应业务动作；
  - 被单次调用的影刀同包辅助子流程（`processM`）、自定义模块（`moduleN` / `magic_activities`）按执行顺序**直接拍平内联进 `start()` 对应步骤处**，让 RPA 工程师无需上下跳转即可顺畅通读。
- **跨任意业务平台通用 & 动态对齐当前工程上下文**：
  - 不绑定特定业务平台——内置环境探针实时扫描目标信鸽工程实际安装的 **`a<19位数字>` 企业指令集**（自动解析 `_config.json` 与公开函数）、**`start_execute.py` 真实入口签名**（5 参数 / 7 参数 / 9 参数 `start(...)` 或 `collect(...)` 等）与日志写法（`GLV_LOG.p()` / `zbot.log`）；
  - 灵活复用目标目录已有的本地工具与加签模块，同时严禁 AI 擅自新建 `*_utils.py` 拆分逻辑；
  - **全新空白应用零参考开箱即稳**：在斜杠命令主规约内直接嵌入**信鸽标准单函数黄金代码骨架**，并在环境探针识别到无既有业务代码的全新空目录时**强制锁定 `.tpl` 标准模板 + 主动引导四层入口骨架初始化**，彻底杜绝无参考项目写出“野生 Python 脚本味”。
- **锁定 `chrome-devtools` MCP 接管当前浏览器抓包 & 加签留空 `# TODO` 搭框架**：
  - **唯一接口抓取通道 & 缺省自动引导安装 / 绝不死磕环境**：抓取接口**仅允许使用 `chrome-devtools` MCP** 直接接管开发者当前已登录的 Chrome（通过 `chrome://inspect/#remote-debugging` 开启并点击允许，绝不另起空白浏览器，严禁扒前端混淆 JS 猜参数）；**若检测到客户端尚未安装 `chrome-devtools` MCP，主动询问用户是否代为一键配置**；若已安装但浏览器版本不满足（需 Chrome 144+）、未勾选远程调试开关或未点击允许连接，**立即停止并提示用户开启，绝不死磕重试**；
  - **无现成加签绝不硬解，专注搭齐子流程框架**：涉及接口加签时，若当前工程的企业 `a*` 包或本地既有模块中无现成加签方法，**严禁 AI 自行尝试解决、绕过或编写加签算法（也绝不退化为点 UI 元素）**，直接将签名参数留空并标注 `# TODO` 交由开发者完善，AI 专注将整个子流程从上到下的完整顺序代码框架搭好。
- **严格入参门禁、极简 Plan 闸门与生产级防呆校验**：
  - 首句缺必填定位项即追问（绝不盲扫工作区浪费 Token）；写代码前强制先输出 `源 → 目标路径` + `3~5 行顺序步骤概要` 的**极简 Plan 确认单**；
  - 严禁自动修改 `start_execute.py` 与 `a*` 公共指令集目录；内置双模式 AST 校验器动态核验挂载调用签名、内置 **`page.downlaod` SDK 原生拼写防呆**、顺序风格检查、`'RPA日期'` 前导英文单引号及幂等闭环审计。

---

## 仓库目录架构

```text
Xinge-Skill/
├── .gitignore                                  # 隔离本地调试样本、日志与缓存
├── .agents/
│   └── skills.json                             # 本仓库本地调试自发现入口（自动加载 skills/*）
├── README.md                                   # 跨端安装配置指南与三斜杠命令实战手册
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
        │   ├── flow_ui_automation.py.tpl       # 顶层极简 + 单 start() 顺序直写 zbot.zweb (XPATH/ZPATH) 交互模板
        │   └── app_scaffold/                   # 显式初始化全新信鸽应用时使用的四层入口骨架模板
        │       ├── _tools.json.tpl
        │       ├── main.py.tpl
        │       ├── global_data.py.tpl
        │       └── start_execute.py.tpl
        └── scripts/                            # 零第三方依赖（纯 Python 3.8+ 标准库）定点 AST 工具
            ├── locate_and_extract_yingdao.py   # 定点解包影刀流程、兼容无扩展目录、追踪 processM/moduleN/magic_activities 与百列报文
            ├── inspect_xinge_env.py            # 动态扫描目标工程业务子流程签名/日志风格、本地可复用模块与已装企业 a* 包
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

---

## 配置 `chrome-devtools` MCP 接管当前 Chrome 浏览器抓包

在执行 `/xinge-create` 开发全新子流程时，**接口抓取唯一指定使用 `chrome-devtools` MCP**，直接接管你当前已登录业务后台的日常 Chrome 浏览器（**无需敲命令行另起新空白浏览器**；若你尚未安装该 MCP，运行 `/xinge-create` 时 Agent 也会自动检测并询问是否帮你一键写入配置）：

1. **在当前 Chrome 中开启远程调试开关（需 Chrome 144+）**：
   - 在你正在使用的 Chrome 地址栏输入并打开：`chrome://inspect/#remote-debugging`
   - 勾选 **`Allow remote debugging for this browser instance`**。
2. **在 AI 客户端启用 `chrome-devtools` MCP（`--autoConnect` 模式）**：
   - **Antigravity**：直接在插件市场启用官方 **Chrome DevTools** 插件（或配置下方 `--autoConnect` 参数）。
   - **Codex / Claude Code / WorkBuddy / CodeBuddy**：在对应客户端的 MCP 配置文件中添加：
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
    A["1. 迁移或新建子流程<br/>/xinge-migration · /xinge-create"] --> B["2. 极简 Plan 确认<br/>只读解包 & 动态签名探测"]
    B --> C["3. 单 start() 顺序落盘 *_temp.py<br/>静默自检 & 不改 start_execute.py"]
    C --> D["4. 开发者独立单测（及补充 TODO 加签）<br/>IDE 刷新文件树 → 去 _temp → 粘贴挂载"]
    D --> E["5. 投产前全链路检查<br/>/xinge-check 动态签名与防呆审计"]
```

1. **只读确认与单函数顺序生成**：AI 定点解析需求、动态探测目标工程入口签名与已装企业 `a*` 包/本地工具，输出 3~5 行极简 Plan；确认后按**单 `def start(...)` 从上至下顺序积木风格**生成独立的 `*_migration_temp.py` 或 `*_create_temp.py`（若涉及企业包/当前工程未提供的加签，AI 不自行硬解，直接搭好完整框架并留空 `# TODO`），静默通过 `validate_xinge_flow.py --mode file` 自检后输出**紧凑三段式交付卡片**。
2. **单文件调试与手动转正**：
   - 在**信鸽客户端 IDE 刷新文件树**确认新文件已加载（确保云端同步不漏文件）；
   - 使用文件底部预置的 `if __name__ == '__main__':` 脱敏调试块完成单流程实测（若有留空的 `# TODO` 加签参数则在此步由开发者补充）；
   - 去掉文件名中的 `_migration_temp` / `_create_temp` 后缀，将交付卡片第 ② 段的挂载代码粘贴至 `start_execute.py`，并对照第 ③ 段核对信鸽后台 `config.应用流程` 与 `info.otherData`（含观远 BI `dsId`）。
3. **投产前验收**：执行 `/xinge-check <信鸽应用目录>`，一键审计模块导入存在性、实际调用签名动态匹配、`page.downlaod` SDK 拼写防呆、幂等闭环、`_temp` 残留及顶层安全。

---

## 三个斜杠命令入参规范与 Prompt 示例

### 1. 命令必填入参速查表

| 斜杠命令 | 必填入参项 | v2.0 核心生成与检查行为 |
| :--- | :--- | :--- |
| **`/xinge-migration`** | 1. **源影刀定位**：`processN.py` 路径，或 `影刀工程目录 + 中文子流程名`<br/>2. **目标信鸽定位**：目标信鸽应用目录，或具体目标 `.py` 路径 | 动态对齐目标工程入口签名与本地既有工具，将单次辅助流 `processM`/`moduleN` **按顺序拍平内联至单个 `start()`**，落盘 `*_migration_temp.py`（或指定 `.py`），**不改 `start_execute.py`** |
| **`/xinge-create`** | 1. **目标信鸽定位**：目标信鸽应用目录，或具体目标 `.py` 路径<br/>2. **流程名称与业务需求**：平台名、流程中文 KEY、日期/筛选口径<br/>3. **实现依据**：已登录浏览器页面/菜单路径（通过 `chrome-devtools` MCP 接管抓包）、同目录参考 `.py`、明确 UI 步骤（或已提供的接口报文） | 单 `start()` 顺序直写生成 `*_create_temp.py`；抓接口唯一锁定 `chrome-devtools` MCP（未开启远程调试或版本不符立即提示用户，绝不死磕）；无现成企业包加签一律留空 `# TODO` 搭完整框架；仅显式要求时才初始化 `app_scaffold` |
| **`/xinge-check`** | 1. **目标信鸽路径**：信鸽应用目录（推荐），或待检子流程 `.py` 路径 | 纯只读审计：动态对照 `start_execute.py` 校验 5/7/9 参数或自定义入口签名、豁免本地工具模块、拦截 `page.download` 拼写错误、检查顺序风格与幂等闭环 |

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
