---
name: xinge-check
description: >-
  Audit Xinge (信鸽 / zbot) RPA applications and business sub-flows before production release, dynamically verifying `start_execute.py` module mounting and call-signature alignment (5/7/9-param `start` or `collect`), `page.downlaod` SDK spelling, sequential single-function style, idempotency pairing, `*_temp.py` cleanup, `'RPA日期'` leading single quotes, and top-level import safety.
  Trigger immediately when the user invokes `/xinge-check` or `xinge-check`, or asks to inspect or validate Xinge flow integration before release.
---

# `/xinge-check` — 信鸽 RPA 投产前全链路合规 & 客户端官方审查门禁前置验收规约（v3.0）

当子流程完成开发/迁移并接通 `start_execute.py` 后，本命令用于一键执行投产前全链路静态合规、客户端官方审查门禁预判与防呆检查。

---

## 一、共享核心底座寻址（`<CORE_DIR>`）与完整性自检

本入口 Skill 与同级共享底座目录 `xinge-rpa` 协同工作（所有 AST 校验脚本与技术参考手册唯一托管于 `xinge-rpa` 中）：

- **`<THIS_SKILL_DIR>`**：当前被加载的 `xinge-check/SKILL.md` 文件所在的绝对目录。
- **`<CORE_DIR>`**：`<THIS_SKILL_DIR>/../xinge-rpa` 解析后的**绝对目录路径**（例如 `~/.agents/skills/xinge-rpa`、`~/.claude/skills/xinge-rpa` 或 `<repo>/skills/xinge-rpa`）。
- **前置底座检查**：首次调用校验脚本前，若检测到 `<CORE_DIR>/scripts/validate_xinge_flow.py` 不存在，**请立即停止并友好提示用户**：
  > 检测到同级共享底座目录 `xinge-rpa` 未安装（缺少 `<CORE_DIR>/scripts/validate_xinge_flow.py`）。请将仓库 `skills/` 下的 `xinge-rpa` 核心底座与三个斜杠命令目录一并安装到同一 `skills/` 目录（或执行 `npx skills add XXXOUXINGYU/xinge-skill -g` 整仓安装）。
- **强制寻址规则**：严禁假设用户当前工作目录（`cwd`）下存在 `scripts/` 或 `references/`，始终以 `<CORE_DIR>` 拼接绝对路径调用脚本。

---

## 二、两条不可违背的全局执行红线

### 红线 1：严格入参门禁（缺参即追问，绝不盲扫工作区）

收到请求的第一时间核对**目标信鸽路径**（待检查的信鸽应用目录，或待检查的子流程 `.py` 文件路径；若仅提平台/应用中文简称而未贴 19 位雪花 ID 路径，可先用 `inspect_xinge_env.py --find "<关键词>"` 0.1 秒定位）。**若首句（含当前会话已知上下文）既无明确路径也无具体应用关键词，严禁调用目录搜索遍历整个工作区浪费 Token**，必须立即停止并输出【第五节 · 模板 A】追问。

> **最小读取预算**：直接以 `validate_xinge_flow.py` 输出为唯一事实源，仅在需要为 `[ERROR]`/`[WARN]` 拼出修复代码片段时按行号定点读取对应文件片段，严禁通读全目录或 `a<19位数字>` 公共包源码。

### 红线 2：纯只读静态审计保护（未经授权绝不擅改源码）

`xinge-check` 默认是 **100% 纯只读审计命令**（无需任何确认暂停即可直接运行静态校验器）：
- 严禁在审计过程中擅自修改 `start_execute.py`、业务子流程 `.py`、本地工具模块或任何 `a<19位数字>` 公共指令集文件；
- 仅在审计报告中定位问题文件与精确行号，并附上可直接复制的最小修复代码片段（仅当用户随后明确发出修改指令时才按需协助编辑业务文件，且任何情况下严禁修改 `a<19位数字>` 公共指令包）。

---

## 三、内置校验脚本 CLI 契约与参考手册（基于 `<CORE_DIR>`）

### 1. 双模式静态合规校验脚本

```bash
# 模式 A：项目级全链路审计（投产前首选，全面检查已挂载业务子流程 + start_execute.py 调用签名与幂等闭环）
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<信鸽应用目录>" [--json]

# 模式 B：单文件静态合规与顺序风格审计（针对独立子流程或 *_temp.py）
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<待检子流程.py>" [--json]
```
> **退出码约定**：存在任一 `[ERROR]` 阻断项时退出码为 `1`；仅含 `[WARN]` 风险提示或零问题全通过时退出码为 `0`。

### 2. 按需查阅参考手册（生成修复建议需核对规范时读取）

- `<CORE_DIR>/references/xinge-conventions.md`：核对 v3.0 单函数顺序积木风格、动态入口签名对齐、`start_execute.py` 标准挂载结构与幂等补列契约。
- `<CORE_DIR>/references/zbot-and-packs-api.md`：核对 `zbot` SDK（含 `page.downlaod` 正确拼写）与常见顶层企业 `a*` 指令包函数签名。

---

## 四、精确分步执行 SOP 与 v3.0 审计覆盖矩阵（“新严老宽”双档分级）

- **Step 1 · 入参门禁**：核对「目标信鸽路径」。缺项立即输出【模板 A】追问并终止本轮。
- **Step 2 · 运行 AST 静态审计**：
  - 若用户输入的是**信鸽应用目录**（如 `D:\Projects\Xinge\JST_Merchant_95`）：直接运行 `--mode project --xinge "<信鸽应用目录>"`。
  - 若用户输入的是**单个 `.py` 文件路径**：先运行 `--mode file --path "<待检.py>"`；若该文件所在父目录同时存在 `start_execute.py` 且文件非 `*_temp.py`，同步运行一次 `--mode project --xinge "<父目录>"` 检查其挂载签名与幂等闭环。
- **Step 3 · 复核关键问题并输出结构化报告**：
  对照校验脚本输出，按【模板 B】向用户汇报以下核心审计维度的核验结论，并对每条 `[ERROR]` / `[WARN]` 给出精确修复建议：
  1. **`start_execute.py` 调度挂载、动态入口反推与幂等闭环（项目级）**：
     - `[ERROR]` 顶部 `import` 的本地业务模块 `.py` 是否真实存在、是否误挂载 `_migration_temp` / `_create_temp` 临时模块；
     - `[ERROR]` **动态调用签名对齐**：从幂等块自动反推任意合法入口名（兼容自定义函数名、元组解包与 5/6/7/9/11 多参，自动豁免 `dy_sign.py`、`*_utils.py` 等工具模块），核查实参与形参精确绑定；
     - `[ERROR]` 每个调度分支的幂等检查（`dete_exec_msg_sub` / `deter_exe_msg`）与执行成功后的 `save_msg(..., sign=...)`（含局部封装函数如 `save_completed_flow`）是否成对闭环；同层并列调度块是否存在重复静态流程 KEY（`DUPLICATE_CURR_PROCESS_KEY`，防后置模块命中幂等被静默跳过）；
     - `[WARN]` 存量项目自动豁免 `if __name__ == '__main__':`、多函数历史习惯与纯 DB 运维脚本，只提示未清理的 `*_temp.py` / 未挂载业务流，以及应用根目录疑似临时测试残留目录 `LEFTOVER_TEMP_DIR`（`tmp*`/`temp_test*`/`pytest_cache`）。
  2. **信鸽客户端官方审查（`v1.0.30`）门禁前置与 SDK 必崩雷拦截**：
     - **`RP002` / `RP003`（项目级门禁预判）**：`main.py` 调 `global_data.config(pm)` + `paramItal(glv=GLV_Z)`、`global_data.py` 调 `zbot.log.init_log(pm)`、`start_execute.py` 定义必填参数与 **`shop_unique_tag`**（防止命名成 `shop_tag` 触发客户端一票否决）；
     - **`RP004` / `DQ004` / `PY001~008` / `SC002` / `MT001~003`**：分日循环三要素（`RP004_DAILY_LOOP_CONTRACT`：`opt_increment_datetime` + `deter_exe_msg` + `save_msg`）、分日 `execute_tag` 顺序（`account-shop_name-flow_name`）、`get_file_name` 顺序（`{flow_name}` 在前 `{shop_name}` 在后）、`add_col` 必填审计列（`RP004_ADD_COL_REQUIRED_KEYS`：日期列 + 店铺列）、`add_excel_col` 双返解包 + `data_storage(table_row_sum, table_head_data)` 透传、`save_msg(..., store='是')`（`SAVE_MSG_STORE_DISABLED`）、`DQ004_IGNORED_DATE_PARAMS`（忽略起止日期入参且无快照注释说明）、隐式漏 `return`（`FLOW_IMPLICIT_NONE_RETURN`）、`PY001` 异常名拼错与未导入符号直用（`PY001_UNIMPORTED_SYMBOL`，覆盖四层骨架与子流程）、`PY002` 静默吞错、`PY006` 裸比较语句、`PY008` 同名函数重定义、`SC002` 硬编码 Chrome UA 与硬编码 `sec-ch-ua` 版本头（`SC002_HARDCODED_SEC_CH_UA`，新文件）、`MT001` 反斜杠路径拼接、`MT002` 顶层未使用导入（新文件强检）、`MT003_VERBOSE_RESPONSE_LOG` 日志直打未截断响应体 `.text` 预警（新文件）；
     - **SDK / 公共包必崩雷、防静默丢数与顶层调试防呆**：`UNSAFE_GLV_DATE_OBJ_LOOP`（新文件 `[ERROR]`：禁读/遍历 `GLV_Z['_glv_日期对象']` 防 `back` 补数漏首尾日）、`END_DATE_MIDNIGHT_TRUNCATION`（新文件 `[ERROR]`：拦截右边界日期变量误拼 `00:00:00` 导致单日查询丢全天数据）、`DAILY_EXEC_TAG_MISSING_DATE`（新文件 `[ERROR]`：拦截分天循环内 `execute_tag` / `sign` 漏拼循环日期变量导致多天区间后续天被静默跳过）、`OPENPYXL_MISSING_TEXT_FORMAT`（新文件 `[WARN]`：AST 级校验 `openpyxl` 自建表是否真实赋值 `cell.number_format = '@'` 防科学计数法）、`ADD_COL_SCHEMA_DRIFT`（`[WARN]`：单文件提醒页面筛选维度自创列或键数 `>= 5`，项目级比对同工程主流审计列提示额外自创列）、`HTTPSEND_MISSING_WEBDATA_POP`（新文件 `[WARN]`：`page.httpsend` 未配对 `page.web_data.pop('data', None)`）、`page.download` 拼写错误（原生 **`page.downlaod`**）、`add_excel_col(..., flow_key=非空无守卫)`、`add_excel_col(..., end_excel=True)`、`add_excel_col(..., str_col=非空)`（`ADD_EXCEL_COL_STR_COL_BUG`：底层 `"'" + val` 遇数值必炸 `TypeError`）、`BYPASS_OFFICIAL_ADD_EXCEL_COL`（新文件 `[ERROR]` / 项目级 `[WARN]`：拦截手写 `_wps_com_available` / `_openpyxl_add_excel_col` 绕过官方 `add_excel_col`）、`page.wait_element(..., wait=1)` 漏传 `waitType=1`、模块顶层未保护的调试调用（`UNGUARDED_TOPLEVEL_CALL`）以及未重新 `#` 注释的 `if __name__ == '__main__':` 调试块（`UNCOMMENTED_MAIN_DEBUG_BLOCK` `[WARN]`）。
  3. **跨模型去口音风格审计（仅 `--mode file` 及未转正 `*_temp.py` 强检，不误伤存量工程）**：
     - `[ERROR]` `MODEL_ACCENT_TYPE_ANNOTATIONS`（拦截 `typing` / `from __future__ import annotations` / 类型注解）、`MODEL_ACCENT_DEFENSIVE_BLOAT`（拦截 `zipfile.ZipFile` 拆包验 `.xlsx` 仅真实 `.zip` 路径/URL 字面量豁免、`NamedTemporaryFile`、密集 `isinstance(..., bool)`、业务子流程建 `class`）与 `MODEL_ACCENT_NESTED_DEF`（拦截业务主函数内套娃定义嵌套 `def` 闭包）；
     - `[WARN]` `MODEL_ACCENT_INPUT_VALIDATION`（拦截入口前 25 行网关式入参格式/非空校验体操）、`MODEL_ACCENT_OVER_TRY_EXCEPT`（过度 `try...except`）、`<250` 行流拆出 `>=2` 个单次 `_xxx()` 函数、`>=3` 个单次顶层常量（已豁免 `FLOW_NAME`）、二态工程显式 `return None`（已放行三态 `is None` 工程）；同时配合 `inspect_xinge_env.py` 可一键做本机单测环境预检（WPS COM 与 Node `>= v22` 兼容性）。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

```markdown
请提供需要执行投产前合规检查的目标路径（信鸽应用目录或待检 `.py` 文件路径）：
- 检查整个信鸽应用（含 `start_execute.py` 动态签名、挂载审计与客户端官方门禁预判）：`/xinge-check D:\Xinge\JST_95`
- 仅检查单个业务子流程文件：`/xinge-check D:\Xinge\JST_95\r_express_freight.py`
```

### 模板 B：结构化投产审计报告模板

````markdown
### `/xinge-check` 投产前合规审计报告

- **审计目标**：`<目标目录或文件完整路径>`
- **总体结论**：`<PASS（可安全投产） / FAIL（存在 N 项阻断错误 [ERROR] 需修复后投产）>`（统计：`<X> ERROR, <Y> WARN`）
- **信鸽客户端官方审查（`v1.0.30`）门禁预判**：`<预计 PASS / 预计 FAIL（列出命中的客户端 critical 门禁项）>`

#### 1. 核心维度核验摘要
- **`start_execute.py` 挂载、动态签名对齐与幂等闭环**：<通过 / 指出具体不匹配模块与行号>
- **客户端官方门禁（`RP002`~`RP004`/`PY002`/`SC002`）与 SDK 必崩排雷**：<通过 / 指出具体异常文件与行号>
- **跨模型风格一致性（去模型口音）与顶层导入安全**：<通过 / 指出具体异常或风格警告项>
- **未转正 `*_temp.py` 或待开发者补充加签 `# TODO` 提醒**：<无残留 / 列出待处理项>

#### 2. 待修复项与代码建议（若 `0 ERROR, 0 WARN` 则省略本节）
1. **`[ERROR/WARN]` `<文件名>:<行号>`** — <问题简述>
   ```python
   # 建议修复写法
   <最小修复代码片段>
   ```

#### 3. 上线前最后一步提醒
- 请确认在**信鸽客户端 IDE 刷新文件树**后同步上传云端，并核对信鸽后台账号 `config.应用流程` 与数据模板 `info.otherData`（含观远 BI `<flow_key>_unique` 的 `dsId`）已配置完毕。
````
