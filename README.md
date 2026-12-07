# `xinge-skill` — 跨端通用信鸽 RPA 迁移、开发与投产验收 Skill 套件（v2.0）

本仓库是一套面向**信鸽 RPA（`zbot` SDK + 6 大 `a*` 公共指令集）**的开放标准 AI Coding Skill 套件，全面兼容 **Antigravity**、**Codex**、**Claude Code**、**WorkBuddy**、**CodeBuddy** 等主流 AI 编程客户端及 `npx skills` 生态。

仓库采用「**1 个隐藏共享核心底座（`xinge-rpa`）+ 3 个独立斜杠命令入口**」架构：在聊天框输入 `/xinge` 时，下拉菜单直接精准弹出 **`/xinge-migration`**、**`/xinge-create`**、**`/xinge-check`** 三个业务斜杠命令（不显示多余的 `/xinge-rpa`），构建“**子流程迁移/新建 → 开发者独立单测与手动挂载 → 投产前全链路静态验收**”的安全工程闭环。

---

## 核心特性（v2.0）

- **1:1 还原影刀积木阅读体验的「单函数从上至下顺序直写」代码风格**：
  - 彻底摒弃后端过度工程化的碎片拆分——**顶层极简零多余全局常量，零单次调用的 `_xxx()` 下划线私有函数**；
  - 主流程在**单个 `def start(...)` 内从上至下顺序一气呵成**（单方法 100~300 行完全自然），配 `# 1. ...`、`# 2. ...` 步骤编号注释一一对应业务动作；
  - 被单次调用的影刀同包辅助子流程（`processM`）、自定义模块（`moduleN` / `magic_activities`）按执行顺序**直接拍平内联进 `start()` 对应步骤处**，让 RPA 工程师无需上下跳转即可顺畅通读。
- **6 大信鸽公共指令集与主流电商/ERP 平台开箱适配**：
  - 完整覆盖信鸽 **6 大 `a<19位数字>` 公共指令集**（基础工具、基础流程、登录扩展、抖音流程集、淘宝流程集、拼多多流程集），开箱适配**聚水潭 ERP、京东京准通、抖音抖店、抖音电商罗盘、淘宝商家后台、淘宝生意参谋、拼多多**等主流平台；
  - 自动探测并动态对齐目标工程的**真实入口签名**（5 参数 / 7 参数 / 9 参数 `start(...)` 或 `collect(...)` 等）与日志写法（`GLV_LOG.p()` / `zbot.log`），灵活复用目标目录既有本地工具与加签模块（如 `dy_sign.py`、`douyin_utils.py`、`jzt_http.py`、`taobao_utils/`），且绝不擅自新建 `*_utils.py`。
- **真实页面 UI 交互 Network 抓包 & 强风控加签框架先行交付**：
  - **拒绝盲猜前端混淆 JS**：使用 `chrome-devtools` MCP 抓包时，严禁检索或反编译前端 Webpack/Vite 混淆 JS bundle 硬猜接口参数，必须在已登录页面**真实操作 UI 触发查询与导出**，从 Network 请求提取一手报文；
  - **强风控绝不退化为脆弱 UI 点击**：遇强风控动态签名接口时，优先尝试 `page.httpsend(func='httpthissend')` / `page.downlaod` 同源会话直发，或调用 `a*` 指令集与本地加签模块；若均无现成签名算法，**100% 搭好完整顺序代码框架并标注 `# TODO: [强风控加签]`** 交回开发者接入算法联调，绝不编造假签名或退化为易碎的纯 UI 点击流。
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
        │   ├── zbot-and-packs-api.md           # zbot SDK（含 page.downlaod/httpsend/executescriptV3）+ 6 大 a* 指令集速查
        │   ├── yingdao-to-xinge-mapping.md     # 影刀 xbot_visual / moduleN / magic_activities / 扩展包顺序拍平映射字典
        │   └── browser-capture-workflow.md     # 真实页面交互 Network 抓包（禁扒混淆 JS）与强风控三级处置规约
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
            ├── inspect_xinge_env.py            # 区分业务子流程签名/日志风格与本地可复用工具/加签模块，扫描 6+ 顶层 a* 包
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

## 可选增强：启用 `chrome-devtools` MCP 真实页面交互抓包

在执行 `/xinge-create` 开发全新报表导出子流程时，若手头没有现成抓包 `cURL`，可连接已登录目标后台的 Chrome 浏览器，由 AI 在页面**真实操作 UI 触发一次查询与导出**（绝不盲扒前端混淆 JS 猜参数），从真实 Network 请求提取完整接口契约并生成代码：

1. **以远程调试端口启动本地 Chrome**（并在该窗口手动完成目标商家后台登录）：
   ```powershell
   chrome.exe --remote-debugging-port=9222 --user-data-dir="C:\chrome-rpa-debug"
   ```
2. **在客户端启用 Chrome DevTools MCP**：
   - **Antigravity**：直接在插件市场启用官方 **Chrome DevTools** 插件，或在 MCP 配置中添加下方服务。
   - **Codex / Claude Code / WorkBuddy / CodeBuddy**：在对应客户端的 MCP 配置文件中添加：
     ```json
     {
       "mcpServers": {
         "chrome-devtools": {
           "command": "npx",
           "args": [
             "-y",
             "chrome-devtools-mcp@latest",
             "--browser-url=http://127.0.0.1:9222"
           ]
         }
       }
     }
     ```

---

## 工程闭环工作流

```mermaid
flowchart LR
    A["1. 迁移或新建子流程<br/>/xinge-migration · /xinge-create"] --> B["2. 极简 Plan 确认<br/>只读解包 & 动态签名探测"]
    B --> C["3. 单 start() 顺序落盘 *_temp.py<br/>静默自检 & 不改 start_execute.py"]
    C --> D["4. 开发者独立单测（及补齐强风控签名）<br/>IDE 刷新文件树 → 去 _temp → 粘贴挂载"]
    D --> E["5. 投产前全链路检查<br/>/xinge-check 动态签名与防呆审计"]
```

1. **只读确认与单函数顺序生成**：AI 定点解析需求、探测目标工程入口签名（5/7/9 参数等）与本地可复用工具，输出 3~5 行极简 Plan；确认后按**单 `def start(...)` 从上至下顺序积木风格**生成独立的 `*_migration_temp.py` 或 `*_create_temp.py`（遇无现成算法的强风控签名自动搭好完整框架并留 `# TODO: [强风控加签]`），静默通过 `validate_xinge_flow.py --mode file` 自检后输出**紧凑三段式交付卡片**。
2. **单文件调试与手动转正**：
   - 在**信鸽客户端 IDE 刷新文件树**确认新文件已加载（确保云端同步不漏文件）；
   - 使用文件底部预置的 `if __name__ == '__main__':` 脱敏调试块完成单流程实测（若有 `# TODO: [强风控加签]` 则在此步接入签名算法联调）；
   - 去掉文件名中的 `_migration_temp` / `_create_temp` 后缀，将交付卡片第 ② 段的挂载代码粘贴至 `start_execute.py`，并对照第 ③ 段核对信鸽后台 `config.应用流程` 与 `info.otherData`（含观远 BI `dsId`）。
3. **投产前验收**：执行 `/xinge-check <信鸽应用目录>`，一键审计模块导入存在性、实际调用签名动态匹配、`page.downlaod` SDK 拼写防呆、幂等闭环、`_temp` 残留及顶层安全。

---

## 三个斜杠命令入参规范与 Prompt 示例

### 1. 命令必填入参速查表

| 斜杠命令 | 必填入参项 | v2.0 核心生成与检查行为 |
| :--- | :--- | :--- |
| **`/xinge-migration`** | 1. **源影刀定位**：`processN.py` 路径，或 `影刀工程目录 + 中文子流程名`<br/>2. **目标信鸽定位**：目标信鸽应用目录，或具体目标 `.py` 路径 | 动态对齐目标工程入口签名与本地既有工具，将单次辅助流 `processM`/`moduleN` **按顺序拍平内联至单个 `start()`**，落盘 `*_migration_temp.py`（或指定 `.py`），**不改 `start_execute.py`** |
| **`/xinge-create`** | 1. **目标信鸽定位**：目标信鸽应用目录，或具体目标 `.py` 路径<br/>2. **流程名称与业务需求**：平台名、流程中文 KEY、日期/筛选口径<br/>3. **实现依据**：`cURL`/HAR 报文、已登录浏览器导出菜单路径（真实 UI 抓包）、同目录参考 `.py`、或 UI 步骤 | 单 `start()` 顺序直写生成 `*_create_temp.py`；浏览器抓包禁扒混淆 JS 猜参数；遇强风控无现成加签时保留完整请求框架并标 `# TODO: [强风控加签]`；仅显式要求时才初始化 `app_scaffold` |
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

#### 场景 C：基于抓包 `cURL` + 同目录参考文件新建子流程（`/xinge-create`）
```text
/xinge-create 在 D:\Projects\Xinge\SYCM_35 下新建「生意参谋-商品-单品排行-周」子流程，按周粒度下载并写入观远 BI，入口签名与 page.downlaod 下载方式参考同目录的 sycm_goods_product_ranking_day.py，抓包 cURL 如下：
curl "https://example.com/cc/item/view/excel/top.json?dateType=week&dateRange=2026-03-02%7C2026-03-08" -H "Accept: application/json"
```

#### 场景 D：连接已登录浏览器真实交互抓包新建子流程（`/xinge-create` + `chrome-devtools`）
```text
/xinge-create 目标信鸽目录 D:\Projects\Xinge\Compass_42，新建流程「电商罗盘-交易-商品卡成交明细」，按自然日分天导出。当前 Chrome 已登录测试账号 demo_account（示例旗舰店），请通过 chrome-devtools 进入菜单「交易 -> 商品卡分析」真实触发一次查询与导出抓包生成代码（若有动态签名无现成算法请搭好完整顺序框架标明 TODO）。
```

#### 场景 E：初始化全新信鸽应用骨架并创建首个网页 UI 子流程（`/xinge-create`）
```text
/xinge-create 请在空目录 D:\Projects\Xinge\NewPlatform_01 初始化全新信鸽应用入口框架，并新建首个 UI 自动化子流程「数据中心-经营概览-交易日报」：打开 https://example.com/report/daily，输入开始日期和结束日期，点击「查询」后点击「导出 Excel」，接管另存为对话框落盘入库。
```

#### 场景 F：开发者单测转正并粘贴挂载后执行投产前验收（`/xinge-check`）
```text
/xinge-check 我已经测通 r_express_freight.py 并把它挂载到 D:\Projects\Xinge\JST_Merchant_95\start_execute.py 了，请做一次投产前全链路检查。
```
