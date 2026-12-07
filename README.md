# `xinge-skill` — 跨端通用信鸽 RPA 迁移、开发与投产验收 Skill 套件

本仓库是一套面向**信鸽 RPA（`zbot` SDK + `a*` 公共指令集）**的开放标准 AI Coding Skill 套件，全面兼容 **Antigravity**、**Codex**、**Claude Code**、**WorkBuddy**、**CodeBuddy** 等主流 AI 编程客户端及 `npx skills` 生态。

仓库采用「**1 个隐藏共享核心底座（`xinge-rpa`）+ 3 个独立斜杠命令入口**」架构：在聊天框输入 `/xinge` 时，下拉菜单直接精准弹出 **`/xinge-migration`**、**`/xinge-create`**、**`/xinge-check`** 三个业务斜杠命令（不显示多余的 `/xinge-rpa`），构建“**子流程迁移/新建 → 开发者独立单测与手动挂载 → 投产前全链路静态验收**”的安全工程闭环。

---

## 核心特性

- **精准三斜杠命令直达**：聊天框键入 `/xinge` 即刻唤出 `/xinge-migration`（影刀迁移）、`/xinge-create`（全新开发）、`/xinge-check`（投产审计）三个独立命令，底层共享同一套 AST 脚本、手册与模板底座，零冗余维护。
- **严格入参门禁（零盲扫省 Token）**：首句缺少必填源/目标定位信息时立即按精炼模板追问，绝不盲目遍历工作区或误扫无关 `process*.py`。
- **强制只读极简 Plan 闸门**：`/xinge-migration` 与 `/xinge-create` 在写代码前强制停留于只读阶段，仅输出 `源 → 目标落盘路径` + `3~5 行主要业务步骤概要`，确认后一气呵成交付。
- **百列报文无损提取与内联自包含**：内置纯标准库 AST 解包器，毫秒级定位中文子流程、递归追踪同工程被调辅助流（如公共轮询 `processM`）、反解 `xbot_extensions` 扩展指令，并将 100KB+ 多层转义 HTTP 报文与百列 `rpt_config` 无损解码导出，杜绝大模型手抄漏列。
- **生产级安全边界与外严内优**：
  - **严禁自动修改 `start_execute.py`** 与 **`a<19位数字>` 公共指令集目录**；未指定具体目标文件名时自动按应用前缀生成 `*_migration_temp.py` 或 `*_create_temp.py`。
  - 自动剥离抓包残留的写死时间戳（`ts___`）与客户公司 ID，强制补齐 HTTP `timeout`、临时页签 `try...finally: page.close()`、`'RPA日期'` 前导英文单引号 `"'"` 及底部 `if __name__ == '__main__':` 脱敏单测入口。

---

## 仓库目录架构

```text
Xinge-Skill/
├── .gitignore                                  # 隔离本地调试样本、日志与缓存
├── .agents/
│   └── skills.json                             # 本仓库本地调试自发现入口（自动加载 skills/*）
├── README.md                                   # 跨端安装配置指南与三斜杠命令实战手册
└── skills/
    ├── xinge-migration/                        # [斜杠命令入口 1] /xinge-migration 影刀子流程无损迁移
    │   └── SKILL.md
    ├── xinge-create/                           # [斜杠命令入口 2] /xinge-create 全新开发信鸽子流程/应用骨架
    │   └── SKILL.md
    ├── xinge-check/                            # [斜杠命令入口 3] /xinge-check 投产前全链路挂载与合规审计
    │   └── SKILL.md
    └── xinge-rpa/                              # [共享核心底座] 隐藏斜杠菜单，唯一托管脚本/手册/模板
        ├── SKILL.md                            # 共享底座说明与自然语言兜底路由（disable-slash-command: true）
        ├── references/                         # 按需渐进加载的技术参考手册
        │   ├── xinge-conventions.md            # 信鸽运行机制、GLV_Z、幂等/补列/入库契约与代码质量规范
        │   ├── zbot-and-packs-api.md           # zbot SDK 全模块 + 三大 a* 公共指令集精确 API 速查
        │   ├── yingdao-to-xinge-mapping.md     # 影刀 xbot_visual（闭区间/in 方向陷阱）/ 选择器 / 扩展包映射字典
        │   └── browser-capture-workflow.md     # 基于 chrome-devtools MCP 的高阶自动操作浏览器抓包规约
        ├── templates/                          # 100% 脱敏的信鸽标准代码模板
        │   ├── flow_http_export.py.tpl         # Cookie + HTTP 查询/异步导出/精确轮询/下载/加列/入库模板
        │   ├── flow_ui_automation.py.tpl       # zbot.zweb (XPATH/ZPATH) 页面交互 + 下载落盘 + 加列/入库模板
        │   └── app_scaffold/                   # 显式初始化全新信鸽应用时使用的四层入口骨架模板
        │       ├── _tools.json.tpl
        │       ├── main.py.tpl
        │       ├── global_data.py.tpl
        │       └── start_execute.py.tpl
        └── scripts/                            # 零第三方依赖（纯 Python 3.8+ 标准库）定点 AST 工具
            ├── locate_and_extract_yingdao.py   # 定点定位影刀子流程、追踪嵌套辅助流、无损提取超长 HTTP 报文与百列配置
            ├── inspect_xinge_env.py            # 轻量探测目标信鸽目录前缀、已挂载流程 KEY 与顶层 a* 指令签名
            └── validate_xinge_flow.py          # 双模式静态合规校验器（file 单文件静默自检 / project 投产前全链路审计）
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

## 可选增强：启用 `chrome-devtools` MCP 高阶自动抓包

在执行 `/xinge-create` 开发全新报表导出子流程时，若手头没有现成抓包 `cURL`，可连接已登录目标后台的 Chrome 浏览器，由 AI 自动触发一次查询与导出并逆向生成完整 HTTP 导出代码：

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
    A["1. 迁移或新建子流程<br/>/xinge-migration · /xinge-create"] --> B["2. 极简 Plan 确认<br/>只读解包 & 环境探测"]
    B --> C["3. 落盘 *_temp.py & 静默自检<br/>不改动 start_execute.py"]
    C --> D["4. 开发者独立单测<br/>IDE 刷新文件树 → 去 _temp → 粘贴挂载"]
    D --> E["5. 投产前全链路检查<br/>/xinge-check 一键静态审计"]
```

1. **只读确认与隔离生成**：AI 定点解析需求并输出 3~5 行极简 Plan；确认后生成独立的 `*_migration_temp.py` 或 `*_create_temp.py`（除非用户指定了具体 `.py` 路径），自动通过 `validate_xinge_flow.py --mode file` 单文件合规自检，并输出**紧凑三段式交付卡片**。
2. **单文件调试与手动转正**：
   - 在**信鸽客户端 IDE 刷新文件树**确认新文件已加载（确保云端同步不漏文件）；
   - 使用文件底部预置的 `if __name__ == '__main__':` 脱敏调试块完成单流程实测；
   - 去掉文件名中的 `_migration_temp` / `_create_temp` 后缀，将交付卡片第 ② 段的挂载代码粘贴至 `start_execute.py`，并对照第 ③ 段核对信鸽后台 `config.应用流程` 与 `info.otherData`（含观远 BI `dsId`）。
3. **投产前验收**：执行 `/xinge-check <信鸽应用目录>`，一键审计模块导入存在性、5 参数签名匹配、`dete_exec_msg_sub` / `save_msg` 幂等闭环、`_temp` 残留及顶层未保护调用。

---

## 三个斜杠命令入参规范与 Prompt 示例

### 1. 命令必填入参速查表

| 斜杠命令 | 必填入参项 | 默认落盘行为 |
| :--- | :--- | :--- |
| **`/xinge-migration`** | 1. **源影刀定位**：`processN.py` 路径，或 `影刀工程目录 + 中文子流程名`<br/>2. **目标信鸽定位**：目标信鸽应用目录，或具体目标 `.py` 路径 | 指定目录时新建 `<前缀>_<英文语义>_migration_temp.py`；指定 `.py` 时写入该文件；**不改 `start_execute.py`** |
| **`/xinge-create`** | 1. **目标信鸽定位**：目标信鸽应用目录，或具体目标 `.py` 路径<br/>2. **流程名称与业务需求**：平台名、流程中文 KEY、日期/筛选口径<br/>3. **实现依据**：`cURL`/HAR 报文、UI 步骤、同目录参考 `.py`、或已登录浏览器的导出菜单路径 | 默认仅生成单个 `<前缀>_<英文语义>_create_temp.py`（或指定 `.py`）；仅显式要求时才初始化 `app_scaffold` 应用入口骨架 |
| **`/xinge-check`** | 1. **目标信鸽路径**：信鸽应用目录（推荐），或待检子流程 `.py` 路径 | 纯只读审计，输出结构化问题清单与修复代码建议 |

---

### 2. 真实感 Prompt 示例（已彻底脱敏）

#### 场景 A：按“影刀目录 + 中文子流程名”定点迁移（`/xinge-migration`）
```text
/xinge-migration 请把 D:\Projects\Yingdao\JST_ERP_Download 工程里的「报表-快递分析-快递运费计算」子流程迁移到信鸽目录 D:\Projects\Xinge\JST_Merchant_95
```

#### 场景 B：按具体 `processN.py` 迁移至指定目标文件（`/xinge-migration`）
```text
/xinge-migration 将 D:\Projects\Yingdao\JST_ERP_Download\xbot_robot\process16.py（含其调用的辅助轮询子流程）迁移到 D:\Projects\Xinge\JST_Merchant_95\r_inventory_ledger.py
```

#### 场景 C：基于抓包 `cURL` + 同目录参考文件新建子流程（`/xinge-create`）
```text
/xinge-create 在 D:\Projects\Xinge\JST_Merchant_95 下新建「报表-资金分析-店铺日账单」子流程，按自然日分天下载并写入观远 BI，Cookie 获取与异步任务轮询方式参考同目录的 r_sales_theme.py，导出提交接口抓包 cURL 如下：
curl "https://example.com/app/finance/export.aspx?am___=CreateAsyncExport" -H "Content-Type: application/x-www-form-urlencoded" --data-raw "begin_date=2026-03-01&end_date=2026-03-01"
```

#### 场景 D：连接已登录浏览器自动抓包新建子流程（`/xinge-create` + `chrome-devtools`）
```text
/xinge-create 目标信鸽目录 D:\Projects\Xinge\JST_Merchant_95，新建流程「报表-仓储分析-出库绩效明细」，按 start_date~end_date 区间一次性导出。当前 Chrome 已登录测试账号 demo_account（示例旗舰店），请通过 chrome-devtools 进入顶部菜单「数据报表 -> 仓储分析 -> 出库绩效明细」自动抓包查询与导出接口并生成代码。
```

#### 场景 E：初始化全新信鸽应用骨架并创建首个网页 UI 子流程（`/xinge-create`）
```text
/xinge-create 请在空目录 D:\Projects\Xinge\NewPlatform_01 初始化全新信鸽应用入口框架，并新建首个 UI 自动化子流程「数据中心-经营概览-交易日报」：打开 https://example.com/report/daily，输入开始日期和结束日期，点击「查询」后点击「导出 Excel」，接管另存为对话框落盘入库。
```

#### 场景 F：开发者单测转正并粘贴挂载后执行投产前验收（`/xinge-check`）
```text
/xinge-check 我已经测通 r_express_freight.py 并把它挂载到 D:\Projects\Xinge\JST_Merchant_95\start_execute.py 了，请做一次投产前全链路检查。
```
