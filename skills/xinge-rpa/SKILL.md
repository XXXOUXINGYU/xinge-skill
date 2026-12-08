---
name: xinge-rpa
description: >-
  Shared core backend (Python AST scripts, reference manuals, and desensitized sequential templates) for Xinge (信鸽 / zbot) RPA workflows, powering `/xinge-migration`, `/xinge-create`, and `/xinge-check`.
  Activate on general natural-language requests to convert Yingdao (影刀 / ShadowBot / xbot / xbot_visual) flows to Xinge, write sequential Xinge `zbot` / `a*` pack automation, or audit `start_execute.py` flow mounting.
disable-slash-command: true
user-invocable: false
---

# `xinge-rpa` 信鸽 RPA 共享核心底座与自然语言主控规约（v2.0 顺序积木版）

本目录（`skills/xinge-rpa/`）是信鸽（Xinge / `zbot` SDK）RPA 工具链的**后台共享核心底座**：
1. **斜杠菜单隐藏设计**：Frontmatter 已声明 `disable-slash-command: true` 与 `user-invocable: false`，使聊天框输入 `/xinge` 时仅精准弹出同级的 **`/xinge-migration`**、**`/xinge-create`**、**`/xinge-check`** 三个独立业务斜杠命令，避免出现多余的 `/xinge-rpa` 选项。
2. **唯一事实源托管**：集中托管零依赖 AST 脚本（`scripts/`）、通用工程规范与 API 映射手册（`references/`）及单函数顺序直写脱敏模板（`templates/`），面向任意业务平台动态感知当前工程已装企业 `a*` 指令集，供同级三个斜杠命令入口通过 `../xinge-rpa` 统一调用，零冗余副本。
3. **自然语言兜底路由**：当用户未输入斜杠命令、直接用自然语言提出影刀迁移、信鸽新建或投产检查需求时，本规约提供完整的三命令路由与 v2.0 闭环约束。

---

## 一、跨端路径寻址基准（`<SKILL_DIR>`）

- **定义 `<SKILL_DIR>`**：指当前被加载的 `xinge-rpa/SKILL.md` 文件所在的**绝对目录路径**。
- **强制寻址规则**：调用内置 AST 脚本、查阅参考手册或读取代码模板时，**必须始终以 `<SKILL_DIR>` 为基准拼接路径**，严禁假设用户当前工作目录（`cwd`）下存在 `scripts/`、`references/` 或 `templates/`：
  - 内置脚本：`python "<SKILL_DIR>/scripts/<script_name>.py" ...`
  - 参考手册：`<SKILL_DIR>/references/<doc_name>.md`
  - 代码模板：`<SKILL_DIR>/templates/<template_name>.tpl`

---

## 二、四条不可违背的全局执行红线

### 红线 1：严格入参门禁（缺参即追问，绝不盲扫工作区）

收到请求的第一时间，判定目标命令并核对下表**最小必填定位项**。**只要首句（含当前会话已知上下文）缺少任一必填项，严禁调用文件搜索、目录遍历或 AST 脚本盲目扫描工作区浪费 Token**，必须立即停止并按【第五节 · 模板 A】追问缺失项：

| 命令意图 | 最小必填入参 |
| :--- | :--- |
| **`/xinge-migration`** | ① **源影刀定位**：具体的 `processN.py` 文件路径，**或** `影刀工程目录 + 中文子流程名`<br/>② **目标信鸽定位**：已建好的目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录` |
| **`/xinge-create`** | ① **目标信鸽定位**：目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录`<br/>② **流程名称与业务需求**：目标平台、流程中文 KEY、日期粒度或筛选口径<br/>③ **实现依据**：已登录浏览器的目标页面/导出菜单路径（由 `chrome-devtools` MCP 接管抓包）、同目录参考流程文件、明确纯网页 UI 步骤（或已提供的接口报文） |
| **`/xinge-check`** | ① **目标信鸽路径**：待检查的信鸽应用目录（如 `.../95`），或待检查的子流程 `.py` 文件路径 |

### 红线 2：强制只读极简 Plan 闸门（先确认，后一气呵成交付）

对于 **`/xinge-migration`** 与 **`/xinge-create`**：
1. 必填入参齐备后，无论宿主是否开启原生 `/plan`，**必须先停留在只读分析阶段**（仅允许运行只读探测/解包脚本、读取源流程/参考手册或执行只读浏览器抓包，**严禁创建或修改任何业务代码文件**）。
2. 只读分析完毕后，仅输出【第五节 · 模板 B：极简 Plan 确认单】（`源/实现依据 → 目标落盘路径` + `3~5 行顺序业务步骤概要`）。
3. **未经用户明确确认，严禁落盘写文件**；确认后一次性完成代码生成与静态合规自检，中途不再琐碎追问。

### 红线 3：抓接口唯一锁定 `chrome-devtools` MCP（未开调试绝不死磕）& 无现成加签留空 `# TODO`

1. **抓取接口唯一使用 `chrome-devtools` MCP 接管当前浏览器（未装主动问代装，未开调试绝不死磕）**：严禁使用其他浏览器工具/爬虫脚本，严禁执行命令行另起空白浏览器，**严禁检索或反编译前端打包混淆 JS 源码（Webpack/Vite bundle）猜测接口参数**！若检测到当前客户端未安装 `chrome-devtools` MCP，主动询问用户是否代为安装配置 `--autoConnect` 模式（详见 `references/browser-capture-workflow.md`）；若已安装但连接失败、浏览器版本低于 **Chrome 144**、未在 **`chrome://inspect/#remote-debugging`** 勾选开启或未点击「**允许（Allow）**」，**立即停止重试并清晰提示用户完成操作**，绝不死磕。
2. **涉及加签且企业包无现成方法时，严禁 AI 自行解决加签问题**：先查 `inspect_xinge_env.py` 扫描出的当前工程已装企业 `a*` 指令包或同目录既有模块，有现成加签方法直接调用；**若均无现成方法，严禁 AI 自行尝试解决、绕过或编写加签代码（更严禁退化为点页面 UI 元素）**，直接将签名变量留空并标注 `# TODO: 请开发者在此补充加签逻辑`，专注把整个子流程单函数从上至下的完整顺序代码框架 100% 搭好交付。

### 红线 4：禁改 `start_execute.py`、禁碰 `a<19位数字>` 企业包、禁擅建 `*_utils.py`

1. **严禁自动修改 `start_execute.py`**（仅在交付卡片输出待粘贴挂载片段）；**严禁修改或嵌套拷贝任何 `a<19位数字>` 企业公共指令集目录**，严禁导入 `a<数字>.a<数字>.*`；**严禁擅自新建 `*_utils.py`** 拆分逻辑，**严禁在信鸽应用内创建或新增 `tests/` 离线 mock 单元测试文件**（目标工程已有的本地工具模块则灵活导入复用；影刀迁移遇到百行以上独立加签算法模块经 Plan 确认可独立迁出复用）。
2. **目标落盘命名规范**：用户指定了具体 `.py` 则写入该文件；仅提供目标信鸽目录时，自动跟随既有模块前缀新建 `<应用前缀>_<英文语义>_migration_temp.py` 或 `<应用前缀>_<英文语义>_create_temp.py`。

---

## 三、内置脚本 CLI 契约与按需加载资源表

### 1. 三大零依赖 Python AST 辅助脚本（`scripts/`）

```bash
# 1. 定点定位并无损解包影刀子流程（兼容无 xbot_extensions 目录工程，自动追踪 processM / moduleN / magic_activities）
python "<SKILL_DIR>/scripts/locate_and_extract_yingdao.py" --file "<processN.py>" [--dump-payloads "<临时目录>"] [--json]
python "<SKILL_DIR>/scripts/locate_and_extract_yingdao.py" --project "<影刀目录>" --name "<中文子流程名>" [--dump-payloads "<临时目录>"] [--json]

# 2. 探测目标信鸽目录前缀、业务子流程入口签名/日志风格、本地可复用工具/加签模块及顶层 a* 指令集
python "<SKILL_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]

# 3. 双模式静态合规与顺序风格校验器（file 单文件静默自检 / project 投产前全链路审计）
python "<SKILL_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的子流程.py>" [--json]
python "<SKILL_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<信鸽应用目录>" [--json]
```

### 2. 按需渐进加载参考手册与模板（`references/` & `templates/`）

| 资源路径（相对于 `<SKILL_DIR>`） | 触发读取时机 |
| :--- | :--- |
| `references/xinge-conventions.md` | 编码前必读：核对 v2.0 **单函数从上至下顺序积木风格**、动态入口签名对齐、既有工具复用、加签留空 `# TODO` 规范与幂等补列契约 |
| `references/zbot-and-packs-api.md` | 核对 `zbot` SDK（含 **`page.downlaod`** 拼写、`page.httpsend`、`page.executescriptV3`、`GLV_LOG`）与常见企业 `a*` 指令包签名 |
| `references/yingdao-to-xinge-mapping.md` | 影刀迁移必读：核对闭区间/`in` 方向陷阱、`send_by_web`/`execute_javascript`、`moduleN`/`magic_activities` 与扩展映射 |
| `references/browser-capture-workflow.md` | 新建流程通过 `chrome-devtools` MCP 接管当前浏览器抓包时必读（含防死磕门禁） |
| `templates/flow_http_export.py.tpl` | **全新空白应用（无既有兄弟代码参考）时【强制必读】**：单函数顺序直写 HTTP 查询/导出/轮询或 `page.downlaod`/`page.httpsend` 标准模板 |
| `templates/flow_ui_automation.py.tpl` | **全新空白应用且属纯 UI 交互场景时【强制必读】**：单函数顺序直写 `zbot.zweb` (`XPATH`/`ZPATH`) 页面交互导出标准模板 |
| `templates/app_scaffold/*.tpl` | 用户显式要求初始化应用框架，**或全新空白应用缺 `global_data.py`/`start_execute.py` 且在 Plan 确认单经用户同意一并初始化时读取** |

---

## 四、v2.0 核心编码准则与三条命令执行要点

### 1. `/xinge-migration` 与 `/xinge-create` 共用 v2.0 编码准则
1. **单函数 `def start(...)` 从上至下顺序可读积木风（简洁直白，拒绝过度防御体操）**：
   - 顶层仅保留中文流程名 docstring、必要 `import` 与 `web = zweb()`，**禁止抽离多余顶层全局常量**，**禁止拆出单次调用的 `_xxx()` 下划线私有函数**；
   - 主干逻辑在单个入口函数内按 `# 1. ...`、`# 2. ...` 步骤注释从上至下顺序一气呵成（100~300 行完全正常且鼓励），**不堆砌大段 `isinstance(..., bool)` 类型体操，不手写 `zipfile` 拆包校验 `.xlsx`**；
   - **【选项 A】单次辅助流拍平内联**：影刀被调同包 `processM.py`、小型 `moduleN.py` / `magic_activities/*.py` 或内联扩展只要在当前文件仅调用 1 次，**必须直接按执行顺序拍平内联进 `start()` 对应步骤处**（仅重复调用 `>= 2` 次才抽局部辅助函数；百行以上独立加签算法模块经 Plan 确认允许独立迁出复用）；迁移时**严禁未经确认擅自加原流程没有的业务拦截**。
2. **动态入口签名、日志、既有工具对齐与全新空白应用兜底**：
   - 已有工程：严格对齐 `inspect_xinge_env.py` 探测到的 `start_execute.py` 与兄弟流程入口签名（5/7/9 参数或 `collect` 等）及日志写法（`GLV_LOG.p()` 或 `zbot.log`）；目标工程已有的 `dy_sign.py`、`douyin_utils.py`、`jzt_http.py`、`taobao_utils/` 等本地方法合适即直接导入调用；
   - **全新空白应用（`is_blank_new_app: true`，无任何既有兄弟子流程代码参考）**：**必须强制读取** `templates/flow_http_export.py.tpl`（或 UI 模板）并严格对照 `xinge-create/SKILL.md`（及 `references/xinge-conventions.md` §3.3）中的黄金代码骨架，采用标准 5 参数 `def start(start_date, end_date, account, shop_name, flow_name):` 与地道信鸽变量名（`_zd_flow_result`、`zd_directory`、`tem_date`、`execute_tag`、`zd_file_name`、`add_col`），严禁自由发挥写成野生 Python 脚本；若目录缺少 `global_data.py` / `start_execute.py` 或未引入基础流程指令集 `a8509353705923231744`，在 Plan 确认单主动询问是否一并初始化四层应用入口骨架并提醒在信鸽 IDE 引入基础流程指令集。
3. **语义陷阱与 SDK 防呆**：`range_iterator(start, stop, step)` 闭区间 → `range(int(start), int(stop) + 1, int(step))`；`workflow.test(op1, "in", op2)` → `op2 in op1`；`zbot.text.extract_content` 未命中返回 `''`；**浏览器原生下载方法名拼写固定为 `page.downlaod(url=..., path=..., file_name=...)`（绝非 `download`！）**；`send_by_web=True` 映射 `page.httpsend(..., func='httpthissend')`；`execute_javascript` 映射 `page.executescriptV3(...)`。
4. **加固、返回契约、幂等补列入库与自洽脱敏单测**：剥离写死 `ts___`/`_t` 与租户 ID，100% 无损保留导出列；`requests.*` 显式传 `timeout=30`/`120`；`page.goto(...)` 后留缓冲等待；临时 `web.open` 置于 `try...finally: page.close()`；**业务入口统一返回布尔值 `True`/`False`（严禁返回 `None`）**；严守 `deter_exe_msg == True` 跳过、`folder_create`、`get_file_name`、**`'RPA日期': "'" + target_date` 前导英文单引号**、`data_storage(..., file_ident=f'{flow_name}_unique')`、`save_msg`；底部附 `### 测试` + 全行注释且变量名自洽的 `if __name__ == '__main__':` 脱敏单测块 + `pass`；交付前静默运行 `validate_xinge_flow.py --mode file` 确保 `0 ERROR, 0 WARN`。

### 2. `/xinge-check` 投产前全链路审计要点
纯只读运行 `validate_xinge_flow.py --mode project --xinge "<信鸽应用目录>"`（或 `--mode file`），动态审计 `start_execute.py` 模块存在性、`_temp` 误挂载、**实际调用函数名与 5/7/9 参数实参个数对齐度**（自动豁免 `dy_sign.py`/`*_utils.py` 等非挂载工具模块）、幂等闭环、**`page.downlaod` 拼写防呆**、顺序直写风格、`'RPA日期'` 单引号及顶层安全，输出结构化修复建议。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

- **迁移缺参**：追问 ① **源影刀定位**（`processN.py` 或 `影刀目录 + 中文流程名`）+ ② **目标信鸽定位**（目录或 `.py`），附示例 `/xinge-migration 把 D:\Yingdao\JST_App 里的「报表-快递分析-快递运费计算」迁移到 D:\Xinge\JST_95`。
- **新建缺参**：追问 ① **目标信鸽定位** + ② **流程名称与业务需求** + ③ **实现依据**（已登录浏览器的目标页面/导出菜单路径、同目录参考 `.py`、或明确纯 UI 步骤），附示例 `/xinge-create 目标目录 D:\Xinge\App_35，新建「商品-商品排行-周」，Chrome 已开启远程调试并登录后台，请进入对应菜单操作抓包搭好框架`。
- **检查缺参**：追问 **目标信鸽路径**（应用目录或 `.py`），附示例 `/xinge-check D:\Xinge\JST_95`。

### 模板 B：极简 Plan 确认单模板（只读阶段输出）

```markdown
### 极简执行方案确认

- **路径映射**：`<源影刀文件路径 或 实现依据简述>` → `<目标信鸽落盘完整路径>`
- **入口对齐与顺序业务步骤**（单 `start` 从上至下直写）：
  1. <对齐目标工程 N 参数签名，复用当前登录页提取会话凭证（或复用本地既有工具模块），创建本地下载目录>
  2. <按日期/维度循环执行 deter_exe_msg 幂等校验，已执行则跳过>
  3. <按顺序拍平发起查询/导出与下载落盘（若涉及加签且企业包无现成方法则留空标注 # TODO 交由开发者完善）>
  4. <注入 'RPA日期' 等审计列，调用 data_storage 入库并回写 save_msg>

确认上述方案后，我将一次性生成单函数顺序直写代码并完成静态合规自检（不会修改 `start_execute.py`）。请回复**确认**继续。
```

### 模板 C：紧凑三段式交付卡片模板（自检 `0 ERROR, 0 WARN` 后输出）

````markdown
### ① 落盘路径与单测提示
- **已生成文件**：`<目标落盘完整路径>`（已对齐目标工程入口签名并通过 `validate_xinge_flow.py --mode file` 静态合规自检）
- **单文件调试**：底部已预置 `if __name__ == '__main__':` 脱敏单测块；单测前请先在**信鸽客户端 IDE 刷新项目文件树**确认新文件已加载，取消注释填入后台调试参数即可独立运行。
- **顺序化与自动加固摘要**：<1~2 行说明单 `start()` 顺序拍平、动态替换抓包时间戳/租户 ID、`timeout` 与 `'RPA日期'` 单引号加固；若含待补加签 `# TODO` 明确指出行号与联调入口。>

### ② 待粘贴的 `start_execute.py` 挂载代码片段
单测通过后去掉 `_migration_temp` / `_create_temp` 后缀，将以下对齐当前工程调用签名的片段手动粘贴至 `start_execute.py`，随后运行 `/xinge-check <信鸽应用目录>` 投产验收：

```python
import <正式模块名>

#=================================<流程中文KEY>==============================================
result = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='<流程中文KEY>')
zd_opt_key = result['zd_opt_key']
if result['zd_opt_result'] == False:
    GLV_LOG.p().info(f'{account}-开始执行-{zd_opt_key}')
    result = <正式模块名>.start(<对齐当前工程start_execute的实际实参列表>)
    if result == True:
        save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
    else:
        _zd_result = False
else:
    GLV_LOG.p().info(f'{account}-未配置或已执行-{zd_opt_key}，当前跳过')
```

### ③ 信鸽后台与环境核对清单
- **账号流程开关（`config.应用流程`）**：确认已添加 `<流程中文KEY>`。
- **入库与观远 BI 配置（`info.otherData`）**：核对 `<流程中文KEY>` 表配置与 `<流程中文KEY>_unique` 观远 24 位 `dsId`。
- **依赖与联调核对**：<注明无额外 `pip` 依赖，或列出新增第三方包及待开发者补充加签 `# TODO` 联调项>。
````
