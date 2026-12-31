# Xinge-Skill · 信鸽 RPA 开发与投产检查

用现有企业 `zbot` 和 `a*` 指令集，把影刀流程迁到信鸽、从网页或报文新建数据子流程，或在发布前检查整套应用。核心目标是保留业务语义、对齐现有工程、让一线开发者能按步骤读懂和调试生成的代码。

## 从目标选入口

| 需求 | 入口 | 最少给什么 |
| --- | --- | --- |
| 迁入现有影刀流程 | [`/xinge-migration`](skills/xinge-migration/SKILL.md) | 影刀 `processN.py` 或应用目录加中文子流程名，以及目标信鸽目录或文件 |
| 新建取数、下载、UI 自动化或应用骨架 | [`/xinge-create`](skills/xinge-create/SKILL.md) | 目标位置，另给页面、菜单、接口报文、参考流程或操作步骤之一。仅建骨架只需目录。 |
| 投产前查挂载、幂等与数据风险 | [`/xinge-check`](skills/xinge-check/SKILL.md) | 应用目录或文件，可指定本次新增的正式文件。默认只读。 |

[`xinge-rpa`](skills/xinge-rpa/SKILL.md) 是共享底座，提供脚本、四份手册和六份模板。支持隐藏标记的客户端只展示三个业务入口。也可用自然语言表达相同需求。

### 可直接改写的提问

```text
/xinge-migration 把 D:\Demo\Yingdao 中“交易-商品明细（分天）”迁到 D:\Demo\Xinge\95，保留上游流程 KEY、字段顺序和空表处理。
/xinge-migration 将 D:\Demo\Yingdao\xbot_robot\process89.py 及实际调用的辅助流迁入 D:\Demo\Xinge\95，暂不挂载。
/xinge-create 在 D:\Demo\Xinge\95 新建交易概览。已登录 Chrome，进入“交易 → 商品分析”，取日周月，按界面还原转化率。
/xinge-create 依据我提供的报文，在 D:\Demo\Xinge\95 生成退款明细，参考同目录 r_orders.py 的入口和日志，无需打开浏览器。
/xinge-create 在 D:\Demo\Xinge\1 补齐空白应用骨架，按我提供的 UI 步骤新建日报导出。
/xinge-check 检查 D:\Demo\Xinge\95 的投产条件，本次新加 r_orders.py 和 r_refunds.py，其他历史文件做兼容检查，不改代码。
```

只给应用简称时可用 `--find` 查索引，存在同名候选时列出分组和文件名。默认直出正式模块，只增加本次导入和调度块。用户只要分析、要求暂不挂载或指定输出格式时按原范围处理。

## 安装

四个目录须来自同一版本，并列放在宿主的技能根目录下。不要只复制三个 `SKILL.md` 文件。升级前备份本地改动，检查链接和实际生效路径。维护仓库时，远程安装只能拿到已发布内容，验证工作区改动请直接用本地 `skills/`。

### 方法一 · 交给客户端安装

```text
请把 xinge-skill 仓库 skills/ 下的 xinge-create、xinge-migration、xinge-check、xinge-rpa 四个目录一起安装到当前客户端。先核对并保留本地已有修改，安装后检查入口、脚本 --help 和模板，说明哪些已验证。
```

源仓库可选 [GitHub](https://github.com/XXXOUXINGYU/xinge-skill) 或 [Gitee](https://gitee.com/ouxingyudee/xinge-skill)。

### 方法二 · 已使用 npx skills 时

按需选一条，安装器提示选择时包含共享底座。安装后检查四目录是否齐全。

```bash
npx skills add XXXOUXINGYU/xinge-skill -g
npx skills add https://gitee.com/ouxingyudee/xinge-skill.git -g
npx skills add XXXOUXINGYU/xinge-skill
```

### 方法三 · 手动复制

以下是常用候选位置。先确认客户端实际发现的路径，避免重复安装造成加载旧版本。根目录 [`.agents/skills.json`](.agents/skills.json) 指向本仓库 `skills`，仅适用于识别该索引的宿主。

| 客户端 | 用户目录候选 | 项目相对目录候选 |
| --- | --- | --- |
| Antigravity | `~/.agents/skills/` | `.agents/skills/` |
| Codex | `~/.agents/skills/` 或已有 `~/.codex/skills/` | `.agents/skills/` 或已有 `.codex/skills/` |
| Claude Code | `~/.claude/skills/` | `.claude/skills/` |
| WorkBuddy | `~/.workbuddy/skills/` 或 `~/.agents/skills/` | `.workbuddy/skills/` |
| CodeBuddy | `~/.codebuddy/skills/` 或 `~/.agents/skills/` | `.codebuddy/skills/` |
| ZCode | `~/.zcode/skills/` | `.zcode/skills/` |

客户端重新加载后，验证三个业务入口和底座资源。CLI 使用 Python 3.8+ 标准库。运行生成的流程另需信鸽客户端、相应 SDK 和指令集，依实际操作还可能需要 WPS、openpyxl、Node 或其他依赖。

## 联机抓包

仅需要在线采集时配置。默认使用 `chrome-devtools` MCP 连接已登录的 Chrome。先确认本机支持远程调试，核查 `chrome://inspect/#remote-debugging` 与浏览器授权提示。优先以探针给出的 `source` 为准，先备份再合并，不覆盖其他 MCP 或用户审批设置。

Windows 示例使用 `cmd /c` 启动 npx。此处采用 `mcpServers` 格式，TOML 等宿主按实际配置格式转换。其他系统直接以 `npx` 为命令，去掉 `/c` 和参数内的 `npx`。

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

加上 `--autoConnect` 或确认已有授权端点，重载后核对实际标签页。权限、登录、验证码或只有空白受控页时先解决连接问题。不要另起浏览器或擅自改写 UI 流程。抓包、离线摘要和签名选择见 [浏览器手册](skills/xinge-rpa/references/browser-capture-workflow.md)。普通免签接口零重放。

## 直接使用 CLI

以下以仓库根目录为工作目录。路径是示例，运行前换成实际授权位置。`--root` 限定查找和跨应用来源，显式限定时后续调用都要保留。默认探测和校验不修改目标应用。

```powershell
python -B skills/xinge-rpa/scripts/inspect_xinge_env.py --help
python -B skills/xinge-rpa/scripts/inspect_xinge_env.py --xinge "D:\Demo\Xinge\95" --root "D:\Demo\Xinge" --brief
python -B skills/xinge-rpa/scripts/locate_and_extract_yingdao.py --project "D:\Demo\Yingdao" --name "交易明细" --json
python -B skills/xinge-rpa/scripts/summarize_capture.py --dir "D:\Demo\Capture" --limit 32
python -B skills/xinge-rpa/scripts/validate_xinge_flow.py --mode file --path "D:\Demo\Xinge\95\r_orders.py" --json
python -B skills/xinge-rpa/scripts/validate_xinge_flow.py --mode project --xinge "D:\Demo\Xinge\95" --strict-files "r_orders.py,r_refunds.py" --json
```

- `--brief` 精简探测报告，保留入口、挂载、包状态与旧调试桩等风险。查完整函数签名时去掉它，完整结构用 `--json`。内部模块 `_xinge_contracts.py` 必须随脚本分发。
- 报文摘要只读本地文件，按 `组件__周期.network-request` 与 `组件__周期.network-response` 配对。可用 `.json` 对照同组请求，差异仅显示字段路径。`unpaired` 提示只有单侧报文体的组件与周期。原始报文留在本地授权范围内。
- `file` 走新业务严检。`project` 默认检查历史签名、调度和依赖，保留兼容档。新建和迁移完成后用 `--strict-files` 指定新增的正式流。只读检查整个旧项目可以省略该参数。
- 校验退出码 0 表示无本地 ERROR，1 表示存在阻断或输入错误。先核对有效输出，另看 `client_review_gate.predicted_pass`。兼容警告也可能触发客户端门禁预判。静态通过不能证明平台返回正确、后台已配置或已成功入库。

### 仅开发时补齐应用

下列命令会写入目标。按需选择 `--init-scaffold`、`--ensure-packs` 或两者。`--packs` 必须配合 `--ensure-packs` 使用。`--find` 单独运行。只查代码时不要装配。不要手写清单或修改 `a*` 内源码。

```powershell
python -B skills/xinge-rpa/scripts/inspect_xinge_env.py --xinge "D:\Demo\Xinge\1" --root "D:\Demo\Xinge" --init-scaffold --ensure-packs --json
```

脚本只创建缺失的 `main.py`、`global_data.py`、`start_execute.py`，并从具备实际导入模块且有版本证据的缓存补齐指令集及 `_tools.json` 登记。已有目录缺件时保留现场，按 `missing_pack_modules` 定位。有效清单写入前留备份，损坏清单停止写入。按同盘暂存、逐项替换、清单最后发布处理，发生可捕获的写入异常时回滚本次新增项。退出码 2 且有 `bootstrap_actions.unresolved_packs` 时查 `unresolved_reasons`，缺依赖不可宣称就绪。骨架登录默认保留失败占位，需按真实签名接入。

## 模板和交付

根据真实业务选择 [flow_http_export.py.tpl](skills/xinge-rpa/templates/flow_http_export.py.tpl)、[flow_json_to_excel.py.tpl](skills/xinge-rpa/templates/flow_json_to_excel.py.tpl) 或 [flow_ui_automation.py.tpl](skills/xinge-rpa/templates/flow_ui_automation.py.tpl)。生成模块保持单函数顺写，按实际调度签名适配。日周月各自独立落盘入库，表头一致、单 Sheet，日期类型置于业务列。长表或宽表由业务决定。

信鸽 IDE 刷新后按模板尾部调试。模式 A 连续 19 行，可在无 WPS 的开发机模拟补列。模式 B 默认保留三处保护，同一行覆写 `save_msg` 和 `data_storage`，设置 `way=0`，并执行 `GLV_Z.pop('_glv_robotId', None)`。只在明确授权真实入库且环境就绪时同步移除三处，测试后恢复全注释。关闭写入不等于离线，仍可能访问真实账号和触发导出。

详见 [工程约定与交付清单](skills/xinge-rpa/references/xinge-conventions.md)、[影刀迁移字典](skills/xinge-rpa/references/yingdao-to-xinge-mapping.md) 和 [SDK / 指令集目录](skills/xinge-rpa/references/zbot-and-packs-api.md)。

## 维护与离线回归

脚本仅依赖标准库。全量测试额外需要 `openpyxl` 来实际写回临时 Excel。测试基于合成目录、模拟服务和版本契约，不连接用户真实应用、浏览器或数据库。

```powershell
python -B -m unittest discover -s tests -v
python -B skills/xinge-rpa/scripts/validate_xinge_flow.py --mode file --path skills/xinge-rpa/templates/flow_http_export.py.tpl
python -B skills/xinge-rpa/scripts/validate_xinge_flow.py --mode file --path skills/xinge-rpa/templates/flow_json_to_excel.py.tpl
python -B skills/xinge-rpa/scripts/validate_xinge_flow.py --mode file --path skills/xinge-rpa/templates/flow_ui_automation.py.tpl
```

验收时逐项检查退出码。三份业务模板都应为 `0 ERROR, 0 WARN`。单测还检查文档字符预算、单行长度、本地链接、命令用法、调试防写和从空目录装配到严格复检的调用链。验收后另查工作区无新增 `__pycache__` 或字节码文件。
