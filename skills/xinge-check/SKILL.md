---
name: xinge-check
description: >-
  Audit Xinge (信鸽 / zbot) RPA applications and business sub-flows before production release, verifying `start_execute.py` module mounting, 5-parameter `start()` signatures, idempotency loop pairing, `*_temp.py` cleanup, `'RPA日期'` leading single quotes, and top-level execution safety.
  Trigger immediately when the user invokes `/xinge-check` or `xinge-check`, or asks to inspect or validate Xinge flow integration before release.
---

# `/xinge-check` — 信鸽 RPA 投产前全链路挂载与静态合规审计规约

当开发者完成子流程单文件实测、去掉 `_migration_temp` / `_create_temp` 后缀并将调度片段粘贴进 `start_execute.py` 后，本命令用于一键执行投产前全链路静态合规检查。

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

收到请求的第一时间核对**目标信鸽路径**（待检查的信鸽应用目录，或待检查的子流程 `.py` 文件路径）。**若首句（含当前会话已知上下文）未提供明确目标路径，严禁调用目录搜索遍历整个工作区浪费 Token**，必须立即停止并输出【第五节 · 模板 A】追问。

### 红线 2：纯只读静态审计保护（未经授权绝不擅改源码）

`xinge-check` 默认是 **100% 纯只读审计命令**（无需极简 Plan 确认闸门即可直接运行静态校验器）：
- 严禁在审计过程中擅自修改 `start_execute.py`、业务子流程 `.py` 或任何 `a<19位数字>` 公共指令集文件；
- 仅在审计报告中定位问题文件与精确行号，并附上可直接复制的最小修复代码片段（仅当用户随后明确发出修改指令时才按需协助编辑业务文件，且任何情况下严禁修改 `a<19位数字>` 公共指令包）。

---

## 三、内置校验脚本 CLI 契约与参考手册（基于 `<CORE_DIR>`）

### 1. 双模式静态合规校验脚本

```bash
# 模式 A：项目级全链路审计（投产前首选，全面检查业务子流程 + start_execute.py 挂载闭环）
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode project --xinge "<信鸽应用目录>" [--json]

# 模式 B：单文件静态合规审计（针对尚未挂载的独立子流程 .py）
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<待检子流程.py>" [--json]
```
> **退出码约定**：存在任一 `[ERROR]` 阻断项时退出码为 `1`；仅含 `[WARN]` 风险提示或零问题全通过时退出码为 `0`。

### 2. 按需查阅参考手册（生成修复建议需核对签名时读取）

- `<CORE_DIR>/references/xinge-conventions.md`：核对 `start_execute.py` 标准挂载结构、三级幂等闭环与 `'RPA日期'` 单引号契约。
- `<CORE_DIR>/references/zbot-and-packs-api.md`：核对 `zbot` SDK 与三大顶层 `a*` 公共指令包精确函数签名。

---

## 四、精确分步执行 SOP 与审计覆盖矩阵

- **Step 1 · 入参门禁**：核对「目标信鸽路径」。缺项立即输出【模板 A】追问并终止本轮。
- **Step 2 · 运行 AST 静态审计**：
  - 若用户输入的是**信鸽应用目录**（如 `D:\Projects\Xinge\JST_Merchant_95`）：直接运行 `--mode project --xinge "<信鸽应用目录>"`。
  - 若用户输入的是**单个 `.py` 文件路径**：先运行 `--mode file --path "<待检.py>"`；若该文件所在父目录同时存在 `start_execute.py` 且文件非 `*_temp.py`，同步运行一次 `--mode project --xinge "<父目录>"` 检查其是否已完成挂载闭环。
- **Step 3 · 复核关键问题并输出结构化报告**：
  对照校验脚本输出，按【模板 B】向用户汇报以下核心审计维度的核验结论，并对每条 `[ERROR]` / `[WARN]` 给出精确修复建议：
  1. **`start_execute.py` 调度挂载完整性（项目级）**：
     - `[ERROR]` 顶部 `import` 的本地业务模块 `.py` 是否真实存在；
     - `[ERROR]` 是否误将仍带 `_migration_temp` / `_create_temp` 后缀的临时文件挂载进了 `start_execute.py`；
     - `[ERROR]` 调用 `<module>.start(...)` 的实参个数是否与目标模块 `def start(...)` 签名严格匹配；
     - `[ERROR]` 每个调度分支的 `dete_exec_msg_sub(..., shop_sign=..., curr_process=...)` 与执行成功后的 `save_msg(..., sign=...)` 幂等标识是否成对闭环；
     - `[WARN]` 目录内是否残留未转正/未清理的 `*_migration_temp.py` / `*_create_temp.py` 文件，或存在顶层业务子流程 `.py` 尚未在 `start_execute.py` 中挂载。
  2. **业务子流程单文件合规性（单文件 & 项目级）**：
     - `[ERROR]` Python AST 语法正确性、无残留 `xbot` / `xbot_visual` / `xbot_extensions` 导入、无嵌套 `a<数字>.a<数字>` 导入；
     - `[ERROR]` 标准五参数入口 `def start(start_date, end_date, account, shop_name, flow_name):` 存在且参数兼容；
     - `[ERROR]` 模块顶层无未受 `if __name__ == '__main__':` 保护的执行性函数调用（严防 `import` 即触发运行事故）；
     - `[ERROR]` `add_col` 字典中 `'RPA日期'` 列值必须带前导英文单引号 `"'"`（如 `"'" + target_date`）；
     - `[WARN]` `requests.*` 显式携带 `timeout`、临时打开的 `.open(` 网页配有 `.close(` 清理、无硬编码私钥/未注释 `BASE65:` 长串/写死 `ts___` 时间戳、具备 `if __name__ == '__main__':` 单测保护块。

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

```markdown
请提供需要执行投产前合规检查的目标路径（信鸽应用目录或待检 `.py` 文件路径）：
- 检查整个信鸽应用（含 `start_execute.py` 挂载审计）：`/xinge-check D:\Xinge\JST_95`
- 仅检查单个业务子流程文件：`/xinge-check D:\Xinge\JST_95\r_express_freight.py`
```

### 模板 B：结构化投产审计报告模板

````markdown
### `/xinge-check` 投产前合规审计报告

- **审计目标**：`<目标目录或文件完整路径>`
- **总体结论**：`<PASS（可安全投产） / FAIL（存在 N 项阻断错误 [ERROR] 需修复后投产）>`（统计：`<X> ERROR, <Y> WARN`）

#### 1. 核心维度核验摘要
- **`start_execute.py` 挂载与幂等闭环**：<通过 / 指出具体异常模块与行号>
- **入口签名与顶层导入安全**：<通过 / 指出具体异常文件与行号>
- **补列契约（`'RPA日期'` 前导单引号）与资源加固**：<通过 / 指出具体异常或警告项>
- **未转正 `*_temp.py` 或未挂载模块提示**：<无残留 / 列出待处理文件名>

#### 2. 待修复项与代码建议（若 `0 ERROR, 0 WARN` 则省略本节）
1. **`[ERROR/WARN]` `<文件名>:<行号>`** — <问题简述>
   ```python
   # 建议修复写法
   <最小修复代码片段>
   ```

#### 3. 上线前最后一步提醒
- 请确认在**信鸽客户端 IDE 刷新文件树**后同步上传云端，并核对信鸽后台账号 `config.应用流程` 与数据模板 `info.otherData`（含观远 BI `<flow_key>_unique` 的 `dsId`）已配置完毕。
````
