# Xinge-Skill · 信鸽 RPA 智能开发、影刀迁移与投产审查套件

面向企业**信鸽 RPA**（`zbot` SDK + `a*` 公共指令集）的跨平台 AI Agent 技能套件，兼容 **Antigravity、Codex、Claude Code、CodeBuddy、WorkBuddy、Cursor、Trae、ZCode、Qoder** 等主流 AI 编程工具。

套件采用「**3 个业务斜杠命令 + 1 个隐藏共享底座**」架构：输入 `/xinge` 即可调用新建、迁移与投产前审查能力，统一产出**单函数从上至下顺序直写、零 AI 过度工程口音、符合企业三级幂等与入库规范**的原生信鸽代码。

- GitHub 仓库：`https://github.com/XXXOUXINGYU/xinge-skill`
- Gitee 国内镜像：`https://gitee.com/ouxingyudee/xinge-skill`

---

## 一、快速安装

> **前置环境**：本机需安装 **Python 3.8+**（内置 AST 与摘要脚本仅使用 Python 标准库，零第三方 `pip` 依赖）。运行信鸽业务流程另需信鸽客户端、`zbot` SDK 及 `openpyxl` / WPS 等运行环境。

### 方式一：发给 AI Agent 自动安装（推荐）

直接复制下方提示词发给你的 AI Agent，即可自动完成拉取、四目录同步安装与环境自检：

```text
请帮我安装信鸽 RPA 技能套件（Xinge-Skill）：
1. 克隆仓库到临时目录（国内网络若访问 GitHub 超时请直接用 Gitee 镜像）：
   - GitHub：https://github.com/XXXOUXINGYU/xinge-skill.git
   - Gitee：https://gitee.com/ouxingyudee/xinge-skill.git
2. 定位当前 Agent 生效的全局 skills 目录（如 ~/.agents/skills/、~/.claude/skills/、
   ~/.codex/skills/、~/.codebuddy/skills/、~/.workbuddy/skills/、~/.cursor/skills/、
   ~/.trae-cn/skills/ 或 ~/.zcode/skills/；若已有旧版且含本地修改请先备份），
   将仓库 skills/ 下的 xinge-create、xinge-migration、xinge-check、xinge-rpa
   四个目录完整复制进去，完成后清理临时克隆目录与 __pycache__。
3. 执行以下命令自检，确认 Python 3.8+ 环境、入口与模板均验证通过后告知安装路径：
   python -B "<skills目录>/xinge-rpa/scripts/inspect_xinge_env.py" --help
   python -B "<skills目录>/xinge-rpa/scripts/validate_xinge_flow.py" --mode file --path "<skills目录>/xinge-rpa/templates/flow_json_to_excel.py.tpl"
4. 检查当前客户端是否已配置 chrome-devtools MCP 且包含 --autoConnect 参数：
   - 若已就绪，直接说明即可；
   - 若未配置或缺少 --autoConnect，请询问我是否需要自动增量配置（用于 /xinge-create 接管已登录 Chrome 抓包）；
     我确认后先备份原配置再增量写入（Windows 用 cmd /c npx -y chrome-devtools-mcp@latest --autoConnect），
     并提醒我重载 MCP / 新开会话及在 Chrome 打开 chrome://inspect/#remote-debugging 勾选允许远程调试。
```

### 方式二：使用 `npx skills` 命令行安装

安装时请确保包含共享底座 `xinge-rpa` 在内的全部 4 个技能目录：

```bash
# 全局安装（GitHub 源）
npx skills add XXXOUXINGYU/xinge-skill -g

# 全局安装（国内网络推荐 Gitee 镜像源）
npx skills add https://gitee.com/ouxingyudee/xinge-skill.git -g

# 仅安装到当前项目工作区
npx skills add XXXOUXINGYU/xinge-skill
```

### 方式三：手动克隆与目录复制

克隆仓库后，将 `skills/` 下的 **`xinge-create`、`xinge-migration`、`xinge-check`、`xinge-rpa` 四个子目录并列复制**到对应客户端的技能目录（切勿只复制单个 `SKILL.md`）：

```bash
git clone https://github.com/XXXOUXINGYU/xinge-skill.git
# 或国内 Gitee 镜像
git clone https://gitee.com/ouxingyudee/xinge-skill.git
```

| 客户端 / Agent | 全局技能目录（放入全部 4 个子目录） | 项目级技能目录 |
| --- | --- | --- |
| **Antigravity** | `~/.agents/skills/` | `.agents/skills/`（或 [`.agents/skills.json`](.agents/skills.json)） |
| **Codex** | `~/.codex/skills/` 或 `~/.agents/skills/` | `.codex/skills/` 或 `.agents/skills/` |
| **Claude Code** | `~/.claude/skills/` | `.claude/skills/` |
| **CodeBuddy** | `~/.codebuddy/skills/` | `.codebuddy/skills/` |
| **WorkBuddy** | `~/.workbuddy/skills/` | `.workbuddy/skills/` |
| **Cursor** | `~/.cursor/skills/` | `.cursor/skills/` |
| **Trae** | `~/.trae-cn/skills/` 或 `~/.trae/skills/` | `.trae/skills/` |
| **ZCode / Qoder** | `~/.zcode/skills/` · `~/.qoder-cn/skills/` | `.zcode/skills/` · `.qoder/skills/` |

---

## 二、功能入口与提问示例

| 命令入口 | 适用场景 | 最少需提供的信息 |
| --- | --- | --- |
| [`/xinge-create`](skills/xinge-create/SKILL.md) | 新建取数、报表导出、接口转 Excel、纯 UI 子流程，或初始化空白应用骨架 | 目标信鸽目录（或 `.py`）+ 页面入口 / 接口报文 / 同目录参考流 / UI 步骤之一（仅建骨架只需目录） |
| [`/xinge-migration`](skills/xinge-migration/SKILL.md) | 影刀 ShadowBot 流程无损迁移至信鸽，保留业务口径、列序与加签资产 | 影刀 `processN.py`（或影刀工程 + 中文流程名）+ 目标信鸽目录（或 `.py`） |
| [`/xinge-check`](skills/xinge-check/SKILL.md) | 投产前只读静态审查（挂载签名、三级幂等、丢数/错列风险与客户端 `v1.0.30` 门禁预判） | 目标信鸽目录或单个 `.py`（可指定本次新增文件严检，默认只读） |

> [`xinge-rpa`](skills/xinge-rpa/SKILL.md) 为隐藏共享底座，也可直接用自然语言触发上述任务。只给简称时 Agent 会通过 `--find` 检索本机索引，多候选时列出路径供确认。

### 常用提问模板

```text
# 1. 接管已登录 Chrome 在线抓包新建（空白项目自动补齐骨架与核心指令集）
/xinge-create 在信鸽新建流程，路径：微盟-数据-CRM-客户分析-拉新，维度：日周月。
本机浏览器已打开 https://master.weimob.com/
信鸽目录：C:\Users\xxx\AppData\Local\Xinge\project\8826498983374946304\1\

# 2. 按现成报文或参考同目录流程新建（免开浏览器）
/xinge-create 按我给的接口报文，在 D:\Xinge\project\95 生成退款明细子流程，
入口签名与日志对齐同目录 r_orders.py。

# 3. 按“影刀工程 + 中文子流程名”或 processN.py 迁移到信鸽
/xinge-migration 把 D:\Yingdao\JST_ERP 中「交易-商品明细（分天）」迁到 D:\Xinge\project\95
/xinge-migration 将 D:\Yingdao\DY_Shop\xbot_robot\process89.py 迁入 D:\Xinge\project\99

# 4. 投产前全链路与客户端门禁审查
/xinge-check 检查 D:\Xinge\project\95 的投产条件，本次新增 r_orders.py 和 r_refunds.py
```

---

## 三、联机抓包配置（仅 `/xinge-create` 在线采集需要）

已有报文、离线迁移影刀或做审查时**无需配置**。在线接管本机已登录 Chrome 时统一使用 `chrome-devtools` MCP（免命令行重启浏览器）：

1. **开启 Chrome 远程调试**：在已登录 Chrome 地址栏打开 `chrome://inspect/#remote-debugging`，勾选允许当前实例远程调试（需 Chrome 144+）。
2. **配置 MCP（必须带 `--autoConnect`）**：缺少 `--autoConnect` 会拉起全新空白浏览器而非接管已登录窗口。Windows 标准配置如下（macOS / Linux 将 `command` 改为 `"npx"` 并去掉 `"/c"` 与 `"npx"`）：

```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "cmd",
      "args": ["/c", "npx", "-y", "chrome-devtools-mcp@latest", "--autoConnect", "--no-usage-statistics", "--no-performance-crux"]
    }
  }
}
```

3. **首次接管点「允许」**：在 Chrome 弹出的远程调试授权提示中点击允许即可。常规免签接口实行**零次 `evaluate_script` 重放**，详见 [Chrome 抓包手册](skills/xinge-rpa/references/browser-capture-workflow.md)。

---

## 四、核心工程保障

- **空白工程一键装配，零多余打断**：空白项目自动通过 `--init-scaffold --ensure-packs` 补齐三文件骨架及核心 `a*` 指令集与 `_tools.json` 登记（失败自动回滚，不改公共包源码），直出正式模块并增量挂载 `start_execute.py`。
- **严守四类口径与全文本入库**：覆盖**分天、区间、昨日累计快照、日周月（DWM 各周期独立落盘，幂等键含起止区间）**；自建 Excel 全文本 `'@'` 写入防科学计数法，按界面还原百分比与金额精度，`RPA日期` 前置 `'`，`日期类型` 仅入业务列。
- **双模式安全 IDE 调试桩**：底部预置全注释 **模式 A**（连续 19 行，免后台参数、无 WPS 自动降级 `openpyxl` 模拟补列）与 **模式 B**（默认覆写 `save_msg`/`data_storage`、置 `way=0` 并 `GLV_Z.pop('_glv_robotId', None)`，防污染线上幂等与正式表）。
- **去口音与底层排雷**：静态拦截嵌套 `def`、类型注解等 AI 口音，排雷 `page.downlaod` 拼写、`page.httpsend` 未序列化 `body` / 非法 MIME 头 / 漏清 `page.web_data.pop('data', None)` 及 `GLV_Z['_glv_日期对象']` 补数漏日。
- **极简统一交付**：结束时固定按 **`产物 / 调试 / 待完成`** 三块编号短句输出重点，拒绝过程噪音。

---

## 五、仓库结构与文档索引

```text
xinge-skill/
├── skills/
│   ├── xinge-create/SKILL.md       # 新建子流程与骨架初始化规约
│   ├── xinge-migration/SKILL.md    # 影刀子流程无损迁移规约
│   ├── xinge-check/SKILL.md        # 投产前只读静态审查规约
│   └── xinge-rpa/                  # 共享核心底座（须与上面三目录同级安装）
│       ├── SKILL.md
│       ├── scripts/                # Python 3.8+ 纯标准库 CLI 工具链
│       │   ├── inspect_xinge_env.py          # 探测、秒查与骨架/指令集自动装配
│       │   ├── locate_and_extract_yingdao.py # 影刀解包、真实 KEY 反查与报文提取
│       │   ├── summarize_capture.py          # 多包脱敏配对、周期差异与格式摘要
│       │   ├── validate_xinge_flow.py        # 去口音严检、工程联调与门禁预判
│       │   └── _xinge_contracts.py           # AST 静态契约与规则共享内核
│       ├── references/             # 领域参考手册（工程约定/抓包/迁移字典/API）
│       └── templates/              # 标准单函数业务模板与 app_scaffold 骨架模板
└── tests/                          # 离线合成数据 unittest 回归套件
```

- **参考手册**：[信鸽工程约定](skills/xinge-rpa/references/xinge-conventions.md) · [Chrome 抓包手册](skills/xinge-rpa/references/browser-capture-workflow.md) · [影刀迁移字典](skills/xinge-rpa/references/yingdao-to-xinge-mapping.md) · [SDK 与指令集目录](skills/xinge-rpa/references/zbot-and-packs-api.md)
- **标准模板**：[flow_http_export.py.tpl](skills/xinge-rpa/templates/flow_http_export.py.tpl) · [flow_json_to_excel.py.tpl](skills/xinge-rpa/templates/flow_json_to_excel.py.tpl) · [flow_ui_automation.py.tpl](skills/xinge-rpa/templates/flow_ui_automation.py.tpl)

---

## 六、CLI 命令与离线回归测试

```powershell
# 信鸽工程探测、空白应用骨架装配、影刀解包、抓包摘要与双模式静态校验
python -B skills/xinge-rpa/scripts/inspect_xinge_env.py --help
python -B skills/xinge-rpa/scripts/inspect_xinge_env.py --xinge "D:\Demo\Xinge\95" --root "D:\Demo\Xinge" --brief
python -B skills/xinge-rpa/scripts/inspect_xinge_env.py --xinge "D:\Demo\Xinge\1" --root "D:\Demo\Xinge" --init-scaffold --ensure-packs --json
python -B skills/xinge-rpa/scripts/locate_and_extract_yingdao.py --project "D:\Demo\Yingdao" --name "交易明细" --json
python -B skills/xinge-rpa/scripts/summarize_capture.py --dir "D:\Demo\Capture" --limit 32
python -B skills/xinge-rpa/scripts/validate_xinge_flow.py --mode file --path "D:\Demo\Xinge\95\r_orders.py" --json
python -B skills/xinge-rpa/scripts/validate_xinge_flow.py --mode project --xinge "D:\Demo\Xinge\95" --strict-files "r_orders.py,r_refunds.py" --json

# 离线回归测试与三份标准业务模板零告警自检
python -B -m unittest discover -s tests -v
python -B skills/xinge-rpa/scripts/validate_xinge_flow.py --mode file --path skills/xinge-rpa/templates/flow_http_export.py.tpl
python -B skills/xinge-rpa/scripts/validate_xinge_flow.py --mode file --path skills/xinge-rpa/templates/flow_json_to_excel.py.tpl
python -B skills/xinge-rpa/scripts/validate_xinge_flow.py --mode file --path skills/xinge-rpa/templates/flow_ui_automation.py.tpl
```
