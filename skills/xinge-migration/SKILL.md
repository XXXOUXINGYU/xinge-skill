---
name: xinge-migration
description: >-
  Migrate Yingdao (影刀 / ShadowBot / xbot / xbot_visual) RPA sub-flows and nested helper processes into standalone, compliant Xinge (信鸽 / zbot) Python sub-flow files.
  Trigger immediately when the user invokes `/xinge-migration`, `xinge-migration`, or `xinge-migrate`, or asks to convert a Yingdao `processN.py` or Chinese sub-flow into Xinge Python code.
---

# `/xinge-migration` — 影刀子流程无损迁移至信鸽 RPA 规约

本命令用于将指定的影刀（ShadowBot / `xbot_visual`）业务子流程（含其调用的同包辅助流与扩展指令逻辑）按信鸽（Xinge / `zbot` SDK）最高工程标准迁移为独立的信鸽 Python 子流程文件。

---

## 一、共享核心底座寻址（`<CORE_DIR>`）与完整性自检

本入口 Skill 与同级共享底座目录 `xinge-rpa` 协同工作（所有 AST 脚本、参考手册与标准代码模板唯一托管于 `xinge-rpa` 中）：

- **`<THIS_SKILL_DIR>`**：当前被加载的 `xinge-migration/SKILL.md` 文件所在的绝对目录。
- **`<CORE_DIR>`**：`<THIS_SKILL_DIR>/../xinge-rpa` 解析后的**绝对目录路径**（例如 `~/.agents/skills/xinge-rpa`、`~/.claude/skills/xinge-rpa` 或 `<repo>/skills/xinge-rpa`）。
- **前置底座检查**：首次调用脚本或读取手册前，若检测到 `<CORE_DIR>/scripts/` 目录不存在，**请立即停止并友好提示用户**：
  > 检测到同级共享底座目录 `xinge-rpa` 未安装（缺少 `<CORE_DIR>/scripts/`）。请将仓库 `skills/` 下的 `xinge-rpa` 核心底座与三个斜杠命令目录一并安装到同一 `skills/` 目录（或执行 `npx skills add XXXOUXINGYU/xinge-skill -g` 整仓安装）。
- **强制寻址规则**：严禁假设用户当前工作目录（`cwd`）下存在 `scripts/`、`references/` 或 `templates/`，一切内置资源均以 `<CORE_DIR>` 拼接绝对路径访问。

---

## 二、三条不可违背的全局执行红线

### 红线 1：严格入参门禁（缺参即追问，绝不盲扫工作区）

收到请求的第一时间核对以下**两项最小必填定位入参**。**只要首句（含当前会话已知上下文）缺少任一项，严禁调用文件搜索、目录遍历或 AST 脚本盲目扫描工作区浪费 Token**，必须立即停止并输出【第五节 · 模板 A】追问缺失项：
1. **源影刀定位**：具体的 `processN.py` 文件路径，**或** `影刀工程目录 + 中文子流程名`。
2. **目标信鸽定位**：已建好的目标信鸽 `.py` 文件路径，**或** `目标信鸽应用目录`。

### 红线 2：强制只读极简 Plan 闸门（先确认，后一气呵成交付）

1. 必填入参齐备后，无论宿主环境是否开启原生 `/plan` 模式，**必须先停留在只读分析阶段**（仅允许运行只读解包/探测脚本、读取源流程与参考手册，**严禁创建或修改任何业务代码文件**）。
2. 只读分析完毕后，仅输出【第五节 · 模板 B：极简 Plan 确认单】（`源 → 目标落盘路径` + `3~5 行主要业务步骤概要`，仅存在无法从源码推断的业务分歧时才附带 1 行提问）。
3. **未经用户明确确认，严禁落盘写文件**；用户确认后一次性完成代码生成与静态合规自检，执行期间不再琐碎打扰。

### 红线 3：禁改 `start_execute.py` 与 `a<19位数字>` 公共指令集目录

1. **严禁自动修改 `start_execute.py`**：子流程迁移阶段绝不触碰 `start_execute.py`（除非用户在后续对话中显式要求代为挂载），仅在交付卡片第 ② 段输出待粘贴的挂载代码片段。
2. **严禁触碰 `a<19位数字>` 公共指令集目录**：严禁修改、新增或嵌套拷贝 `a8499646584401379328`、`a8509353705923231744`、`a8509782927837839360` 等公共包目录，严禁导入嵌套路径 `a<数字>.a<数字>.*`。
3. **目标落盘命名规范**：
   - 用户已指定具体目标 `.py` 文件路径 → 直接写入该文件；
   - 用户仅提供目标信鸽应用目录、未指定具体文件名 → 自动跟随该目录既有业务模块前缀风格（如 `p_` 单据、`r_` 报表、`sycm_` 生意参谋；无既有前缀时按语义取 `p_`/`r_`/`flow_`），新建 **`<应用前缀>_<英文语义>_migration_temp.py`**（例：`r_express_freight_migration_temp.py`）。

---

## 三、内置脚本 CLI 契约与按需加载资源（基于 `<CORE_DIR>`）

### 1. 必用 AST 辅助脚本

```bash
# 1. 定点定位并无损解包源影刀子流程（二选一）
python "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --file "<processN.py>" [--dump-payloads "<临时目录>"] [--json]
python "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --project "<影刀目录>" --name "<中文子流程名>" [--dump-payloads "<临时目录>"] [--json]

# 2. 轻量探测目标信鸽目录前缀、已挂载 curr_process 与顶层 a* 可用函数签名
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]

# 3. 单文件静态合规自检（生成代码后静默运行，必须达成 0 ERROR, 0 WARN）
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的子流程.py>" [--json]
```
> **重要**：当源流程含 `rest_request` 复杂表单或百列 `rpt_config` JSON 时，务必向 `locate_and_extract_yingdao.py` 传入 `--dump-payloads "<系统或会话临时目录>"`（切勿写入用户源码或样本目录），直接读取导出的独立 UTF-8 `.json` 文件获取完整列配置，彻底杜绝手抄漏列或转义损坏。

### 2. 按需查阅参考手册与标准模板

| 资源路径 | 读取时机 |
| :--- | :--- |
| `<CORE_DIR>/references/yingdao-to-xinge-mapping.md` | 核对 `xbot_visual` 闭区间/`in` 方向高危语义陷阱、`selectorsV2.xml` 及 `xbot_extensions` 映射字典 |
| `<CORE_DIR>/references/xinge-conventions.md` | 核对 `GLV_Z`、幂等闭环、`'RPA日期'` 前导单引号、入库契约与代码质量红线 |
| `<CORE_DIR>/references/zbot-and-packs-api.md` | 核对 `zbot` SDK（`zweb`/`ZPATH`/`date`/`text`/`log`）与三大 `a*` 公共指令集精确调用签名 |
| `<CORE_DIR>/templates/flow_http_export.py.tpl` | HTTP 查询/异步导出/精确轮询/下载/加列/入库类流程标准模板 |
| `<CORE_DIR>/templates/flow_ui_automation.py.tpl` | `zbot.zweb` (`XPATH`/`ZPATH`) 页面交互 + 下载落盘 + 加列/入库类流程标准模板 |

---

## 四、精确分步执行 SOP

- **Step 1 · 入参门禁**：核对「源影刀定位」+「目标信鸽定位」。缺项立即输出【模板 A】追问并终止本轮。
- **Step 2 · 只读解包与环境探测**：
  1. 运行 `locate_and_extract_yingdao.py`（带 `--dump-payloads "<临时目录>"`）；若 `--name` 未精确命中返回模糊候选列表，列出候选请用户确认。
  2. 并行运行 `inspect_xinge_env.py --xinge "<目标信鸽路径>"` 获取命名前缀、已挂载 `curr_process` 清单（防冲突）与顶层 `a*` 签名。
  3. 分段读取源 `processN.py`、脚本自动追踪出的同包被调辅助流 `processM.py`（如公共轮询子流程），以及 `<CORE_DIR>/references/` 下三份迁移参考手册。
- **Step 3 · 极简 Plan 闸门**：确定落盘路径（未指定 `.py` 则定名为 `<前缀>_<英文语义>_migration_temp.py`），按【模板 B】输出极简 Plan 确认单并暂停等待用户确认。
- **Step 4 · 单文件自包含代码生成**（用户确认后执行）：
  - **辅助流与扩展内联规则**：
    - 同应用被调辅助子流程 `processM.py` 一律内联为当前 `.py` 内的 `_私有辅助函数`，准确还原 `finally: args["out"] = ...` 出参回传；
    - `xbot_extensions` 扩展指令优先映射 `zbot` SDK 或目标环境顶层 `a*` 公共包；确无对应公共指令时，只读查阅源工程 `xbot_extensions/<activity>/` 实现并内联为当前 `.py` 的 `_私有辅助函数`（严禁改动 `a*` 目录；若引入第三方库，在交付卡片第 ③ 段提示 `pip` 依赖）。
  - **外严内优编码准则**：
    1. 顶部三引号 docstring 写明原中文流程名；统一使用 `import zbot.log`（`zbot.log.info/warning/error`）与 `from global_data import GLV_Z`；模块顶层严禁任何未受 `if __name__ == '__main__':` 保护的执行性函数调用（`web = zweb()` 在 `start()` 或辅助函数内获取）；
    2. 标准入口签名 `def start(start_date, end_date, account, shop_name, flow_name):` 返回真实 `bool`；按认证/动态令牌、查询、触发导出、精确轮询、下载入库拆分为职责单一的 `_私有辅助函数`，配 `# 1. 步骤说明` 中文注释；
    3. 规避影刀高危语义陷阱：`workflow.range_iterator(start, stop, step)` 为**闭区间** → `range(int(start), int(stop) + 1, int(step))`；`workflow.test(op1, "in", op2)` 为 **`op2 in op1`**；`zbot.text.extract_content` 未命中返回空串 `''`（使用 `if not val:` 判断）；
    4. 自动清除抓包硬编码与死代码：将请求 URL、Headers（含 `referer`）和 Body 中写死的抓包时间戳（如 `ts___=<写死13位时间戳>`、`_t=<写死13位时间戳>`）全部替换为动态毫秒时间戳 `int(time.time() * 1000)`；将写死的客户公司/店铺 ID（如 `owner_co_id=<写死数字>`）替换为从 `ck.dic` 或页面动态提取；异步任务轮询优先按导出接口返回的真实 `task_id` / `down_id` 精确匹配；100% 无损保留导出列集合与列顺序；
    5. 健壮性加固：所有 `requests.*` 调用显式携带 `timeout=30`（大文件下载可设 `timeout=120`）；子流程内通过 `web.open(...)` 打开的临时页签必须使用 `try...finally: page.close()` 确保关闭（`web.get_current_page()` 主登录页签由 `main.py` 托管，子流程内勿关）；
    6. 标准幂等、补列与入库闭环：`deter_exe_msg(glv=GLV_Z, sign=execute_tag, ...) == True` 跳过 → `folder_create` + `Tools.get_file_name` → `add_excel_col` 中 **`'RPA日期': "'" + target_date` 必须带前导英文单引号** → `data_storage(..., file_ident=f'{flow_name}_unique')` → `save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)`；
    7. 底部固定附上 `### 测试` + `if __name__ == '__main__':` 全注释脱敏单测块 + `pass`（统一使用 `demo_account`、`示例旗舰店`、`BASE65:<替换为信鸽后台调试参数>` 等安全占位符，严禁拷贝源样本中的真实账号、店铺名、密码或私钥）。
- **Step 5 · 静默单文件校验**：运行 `validate_xinge_flow.py --mode file --path "<生成的.py>"`；若有任何 `[ERROR]` 或 `[WARN]`，立即自动修正并复检直至 `0 ERROR, 0 WARN`（顺手清理 `--dump-payloads` 临时目录）。
- **Step 6 · 三段式交付**：按【模板 C】输出紧凑三段式交付卡片。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

```markdown
请补充迁移所需的必填定位信息（无需扫描整个工作区）：
1. **源影刀流程**：具体的 `processN.py` 路径，或 `影刀工程目录 + 中文子流程名`
2. **目标信鸽位置**：目标信鸽应用目录（将自动生成 `*_migration_temp.py`），或指定的目标 `.py` 文件路径

示例：
- `/xinge-migration 把 D:\Yingdao\JST_App 里的「报表-快递分析-快递运费计算」迁移到 D:\Xinge\JST_95`
- `/xinge-migration 源 D:\Yingdao\JST_App\xbot_robot\process2.py 迁移到 D:\Xinge\JST_95\r_express_freight.py`
```

### 模板 B：极简 Plan 确认单模板（只读阶段输出）

```markdown
### 极简迁移方案确认

- **路径映射**：`<源影刀 processN.py 完整路径（原中文流程名）>` → `<目标信鸽落盘完整路径>`
- **主要业务步骤**：
  1. <步骤 1：复用当前登录页获取 Cookie / 动态上下文参数（如 u_co_id、__VIEWSTATE），创建本地下载目录>
  2. <步骤 2：按日期策略执行幂等检查（deter_exe_msg），未执行则发起数据查询与异步导出任务（无损保留全部 N 列配置）>
  3. <步骤 3：按精确 task_id 轮询导出状态获取下载链接（内联辅助流/剥离抓包硬编码时间戳与写死公司 ID）>
  4. <步骤 4：下载文件落盘，注入前导单引号 'RPA日期' 等扩展列，调用 data_storage 入库并记录 save_msg>

（可选，仅存在无法推断的业务分歧时保留一行：**待确认项**：<一句话问题>）

确认上述方案后，我将一次性生成完整子流程代码并完成静态合规自检（不会修改 `start_execute.py`）。请回复**确认**继续。
```

### 模板 C：紧凑三段式交付卡片模板（自检 `0 ERROR, 0 WARN` 后输出）

````markdown
### ① 落盘路径与单测提示
- **已生成文件**：`<目标落盘完整路径>`（已通过 `validate_xinge_flow.py --mode file` 静态合规自检）
- **单文件调试**：文件底部已预置 `if __name__ == '__main__':` 脱敏单测块；单测前请先在**信鸽客户端 IDE 刷新项目文件树**确认新文件已被识别（确保后续能正常同步上传云端），取消单测块注释并填入后台调试参数即可独立运行。
- **自动加固摘要**：<1~2 行说明本次自动完成的优化，例如：已将抓包写死的 `ts___` 时间戳与 `owner_co_id` 替换为动态提取，补齐 HTTP `timeout=30`、临时页签 `try...finally` 关闭及 `'RPA日期'` 前导英文单引号。>

### ② 待粘贴的 `start_execute.py` 挂载代码片段
单测通过后，请将文件重命名为正式模块 `<正式模块名>.py`（去掉 `_migration_temp` 后缀），并将以下片段手动挂载至 `start_execute.py`（挂载完成后可运行 `/xinge-check <信鸽应用目录>` 一键投产验收）：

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
