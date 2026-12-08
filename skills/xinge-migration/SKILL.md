---
name: xinge-migration
description: >-
  Migrate Yingdao (影刀 / ShadowBot / xbot / xbot_visual) RPA sub-flows, nested helper processes, and custom modules into standalone, top-to-bottom sequential Xinge (信鸽 / zbot) Python sub-flow files.
  Trigger immediately when the user invokes `/xinge-migration`, `xinge-migration`, or `xinge-migrate`, or asks to convert a Yingdao `processN.py` or Chinese sub-flow into Xinge Python code.
---

# `/xinge-migration` — 影刀子流程无损迁移至信鸽 RPA 规约（v2.0 顺序积木版）

本命令将指定的影刀（ShadowBot / `xbot_visual`）业务子流程（含其调用的同包辅助流、自定义 Python 模块 `moduleN` / `magic_activities` 与扩展指令逻辑）按**信鸽生产级「单函数 `def start(...)` 从上至下顺序可读积木风格」**无损迁移为独立的信鸽 Python 子流程文件。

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

### 红线 3：禁改 `start_execute.py`、禁碰 `a<19位数字>` 公共包、禁擅建 `*_utils.py`

1. **严禁自动修改 `start_execute.py`**：子流程迁移阶段绝不触碰 `start_execute.py`（除非用户在后续对话中显式要求代为挂载），仅在交付卡片第 ② 段输出待粘贴的挂载代码片段。
2. **严禁触碰 `a<19位数字>` 企业公共指令集目录**：严禁修改、新增或嵌套拷贝任何 `a*` 企业公共包目录，严禁导入嵌套路径 `a<数字>.a<数字>.*`。
3. **目标落盘命名与单文件边界**：
   - 用户已指定具体目标 `.py` 文件路径 → 直接写入该文件；
   - 用户仅提供目标信鸽应用目录、未指定具体文件名 → 自动跟随该目录既有业务模块前缀风格（如 `p_`、`r_`、`sycm_`、`dy_`、`taobao_`、`jzt_`；无既有前缀时按语义取 `p_`/`r_`/`flow_`），新建 **`<应用前缀>_<英文语义>_migration_temp.py`**（例：`r_express_freight_migration_temp.py`）；
   - **严禁擅自新建 `*_utils.py`** 拆分业务代码，**严禁在信鸽应用目录内创建或新增 `tests/` 离线 mock 单元测试文件**（即便目录已有历史 `tests/` 也不跟风新增）；对目标工程**已存在**的本地工具/加签模块则灵活导入复用；
   - **唯一例外（大型独立加签模块迁移）**：若源影刀工程自带**百行以上独立的平台加签/加密算法模块**（如 `xhs_sign.py`、`dy_sign.py`），在 Plan 确认单显式列明并经用户确认后，允许作为独立共享模块一并迁出至目标目录供全应用复用，不强行拍平塞进单个子流程。

---

## 三、内置脚本 CLI 契约与按需加载资源（基于 `<CORE_DIR>`）

### 1. 必用 AST 辅助脚本

```bash
# 1. 定点定位并无损解包源影刀子流程（支持无 xbot_extensions 目录工程、自动追踪 processM / moduleN / magic_activities）
python "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --file "<processN.py>" [--dump-payloads "<临时目录>"] [--json]
python "<CORE_DIR>/scripts/locate_and_extract_yingdao.py" --project "<影刀目录>" --name "<中文子流程名>" [--dump-payloads "<临时目录>"] [--json]

# 2. 探测目标信鸽目录前缀、业务子流程入口签名/日志风格、本地可复用工具/加签模块及顶层 a* 指令集
python "<CORE_DIR>/scripts/inspect_xinge_env.py" --xinge "<目标信鸽目录或目标.py路径>" [--json]

# 3. 单文件静态合规与顺序风格自检（生成代码后静默运行，必须达成 0 ERROR, 0 WARN）
python "<CORE_DIR>/scripts/validate_xinge_flow.py" --mode file --path "<生成的子流程.py>" [--json]
```
> **重要**：当源流程含 `rest_request` 复杂表单或百列 `rpt_config` JSON 时，务必向 `locate_and_extract_yingdao.py` 传入 `--dump-payloads "<系统或会话临时目录>"`（切勿写入用户源码或样本目录），直接读取导出的独立 UTF-8 `.json` 文件获取完整列配置，杜绝手抄漏列。

### 2. 按需查阅参考手册与标准模板

| 资源路径 | 读取时机 |
| :--- | :--- |
| `<CORE_DIR>/references/yingdao-to-xinge-mapping.md` | 核对 `xbot_visual` 闭区间/`in` 方向陷阱、`send_by_web`/`execute_javascript` 映射、`moduleN`/`magic_activities` 及扩展字典 |
| `<CORE_DIR>/references/xinge-conventions.md` | 核对 v2.0 **单函数从上至下顺序积木风格**、动态入口签名对齐、既有工具复用、加签留空 `# TODO` 框架规范与幂等补列契约 |
| `<CORE_DIR>/references/zbot-and-packs-api.md` | 核对 `zbot` SDK（含 **`page.downlaod`** 拼写、`page.httpsend`、`page.executescriptV3`、`GLV_LOG`）与常见企业 `a*` 指令集精确签名 |
| `<CORE_DIR>/templates/flow_http_export.py.tpl` | **全新空白应用（无既有兄弟代码参考）时【强制必读】**：单函数顺序直写 Cookie/会话 + HTTP 导出/轮询或 `page.downlaod`/`page.httpsend` + 加列 + 入库标准模板 |
| `<CORE_DIR>/templates/flow_ui_automation.py.tpl` | **全新空白应用且属纯 UI 交互场景时【强制必读】**：单函数顺序直写 `zbot.zweb` (`XPATH`/`ZPATH`) 页面交互 + 下载落盘 + 加列 + 入库标准模板 |
| `<CORE_DIR>/templates/app_scaffold/*.tpl` | 目标目录为全新空白应用（缺 `global_data.py` / `start_execute.py`）且在 Plan 确认单经用户同意一并初始化工程骨架时读取 |

---

## 四、精确分步执行 SOP

- **Step 1 · 入参门禁**：核对「源影刀定位」+「目标信鸽定位」。缺项立即输出【模板 A】追问并终止本轮。
- **Step 2 · 只读解包与目标环境探测**：
  1. 运行 `locate_and_extract_yingdao.py`（带 `--dump-payloads "<临时目录>"`）；若 `--name` 未精确命中返回模糊候选列表，列出候选请用户确认。
  2. 并行运行 `inspect_xinge_env.py --xinge "<目标信鸽路径>"`，重点记录三项环境事实：
     - 目标工程既有**业务子流程入口签名**（如聚水潭/生意参谋 5 参数、抖店/淘宝商家 7 参数、电商罗盘 9 参数、京准通 `collect(...)` 等）与**主流日志写法**（`GLV_LOG.p().info/warn/error` 或 `zbot.log.info/warning/error`）；
     - 目标目录**已有的本地工具/加签模块**（如 `dy_sign.py`、`douyin_utils.py`、`jzt_http.py`、`taobao_utils/` 等公开函数）；
     - 目标工程已安装的顶层 `a*` 公共指令集；
     - **【全新空白应用零参考防跑偏规则】**：若探查显示目标信鸽目录**无任何既有业务子流程（`is_blank_new_app: true`）**，**必须强制读取** `<CORE_DIR>/templates/flow_http_export.py.tpl`（或 UI 模板）并严格复刻下方内嵌的「**信鸽标准单函数黄金代码骨架**」（严禁跳过 `.tpl` 凭通用 Python 习惯自由发挥！）；若同时缺少 `global_data.py` / `start_execute.py` 或未检测到基础流程包 `a8509353705923231744`，须在 Step 3 的 Plan 确认单中主动附带 1 行询问用户是否一并初始化四层应用入口骨架，并提醒在信鸽 IDE 引入基础流程指令集。
  3. 分段读取源 `processN.py`、脚本追踪出的被调同包 `processM.py` / `moduleN.py` / `magic_activities/*.py`，以及 `<CORE_DIR>/references/` 下三份迁移手册（必要时参考 1 个同目录兄弟业务流程文件对齐风格）。
- **Step 3 · 极简 Plan 闸门**：确定落盘路径（未指定 `.py` 则定名为 `<前缀>_<英文语义>_migration_temp.py`），按【模板 B】输出极简 Plan 确认单并暂停等待用户确认。
- **Step 4 · 单函数顺序直写代码生成**（用户确认后执行）：
  - **v2.0 核心代码风格铁律（1:1 还原影刀积木阅读直觉）**：
    1. **顶层极简、顺序直写、简洁直白（拒绝过度防御体操）**：顶层仅保留原中文流程名 docstring、必要 `import` 与 `web = zweb()`（除非确有百列级超长静态 schema），**零多余顶层全局常量，零单次 `_xxx()` 私有方法**；全部主干在单个入口函数内按 `# 1. ...`、`# 2. ...` 顺序直写；**克制过度防御性编程**——不堆大段 `isinstance(..., bool)` 类型校验、不手写 `zipfile` 拆包验 `.xlsx`（确认文件存在且非空即可）；
    2. **【选项 A】辅助子流程与自定义模块拍平内联规则（含大型加签库例外）**：对于同工程被调辅助子流程 `processM.py`、小型自定义模块 `moduleN.py` / `magic_activities/*.py` 或无公共包对应的 `xbot_extensions` 逻辑，只要在当前文件内**仅调用 1 次**，**必须按执行顺序直接拍平内联进 `start()` 对应步骤位置**（准确还原 `finally: args["out"] = ...` 出参变量）；仅当同一多步逻辑块重复调用 `>= 2` 次才可抽局部辅助函数；若依赖源影刀**百行以上独立加签算法模块**（如 `xhs_sign.py`），经 Plan 确认后允许独立迁出复用；
    3. **动态对齐入口签名、日志与忠实还原业务口径（不擅自加戏）**：入口函数名、参数列表及日志调用必须与 `inspect_xinge_env.py` 探测到的 `start_execute.py` 及兄弟流程严格一致（空白新目录默认 5 参数 `start()`）；目标目录已有的 `dy_sign.py`、`xhs_sign.py`、`*_utils.py` 等本地方法合适即直接导入调用；**严禁未经确认擅自新增源影刀流程不存在的“空表跳过不入库”等额外业务拦截**（发现原流程明显配置错漏须在 Plan 确认单单列 1 行征询用户确认）；
    4. **规避影刀高危语义陷阱、SDK 原生拼写与运行契约**：
       - `workflow.range_iterator(start, stop, step)` 为**闭区间** → `range(int(start), int(stop) + 1, int(step))`；
       - `workflow.test(op1, "in", op2)` 为 **`op2 in op1`**；
       - `zbot.text.extract_content` 未命中返回空串 `''`（用 `if not val:` 判空）；
       - `rest_request(..., send_by_web=True)` → `page.httpsend(..., func='httpthissend')`（直落盘传 `filename=file_path`）；
       - `execute_javascript` → `page.executescriptV3(...)`；
       - **浏览器原生下载方法名固定拼写为 `page.downlaod(url=..., path=..., file_name=...)`**（注意是 **`downlaod`** 而非 `download`！）；
       - `page.goto(...)` 后保留缓冲等待（如 `time.sleep(3)`）；**入口函数统一返回明确布尔值 `True` / `False`，严禁返回 `None`**；
    5. **涉及加签积木的清晰职责边界（无现成企业包则直接留空 `# TODO` 搭框架）**：若源流程调用了平台加签积木，先看 `inspect_xinge_env.py` 探测到的**当前目标工程已装企业 `a*` 指令集**、**同目录既有本地模块**，或源影刀自带可独立迁出的完整加签算法模块；**若均无现成加签实现，严禁 AI 自行尝试解决、绕过或编写加签算法（更严禁退化为点页面 UI 元素）**，直接将签名变量留空并标注 `# TODO: 请开发者在此补充 <参数名> 加签逻辑`，专注把整个子流程从上到下的完整顺序代码框架 100% 搭好并在交付卡片提示开发者完善；
    6. **净化硬编码、资源保护、幂等补列入库与自洽脱敏单测**：剥离抓包写死的 `ts___`/`_t` 时间戳（改为 `int(time.time() * 1000)`）与写死公司/店铺 ID（动态提取），100% 无损保留全部导出列集合与列顺序；`requests.*` 显式传 `timeout=30`/`120`；临时 `web.open(...)` 必须置于 `try...finally: page.close()`（主登录页 `web.get_current_page()` 勿关）；严守 `deter_exe_msg == True` 跳过、`folder_create`、`get_file_name`、**`'RPA日期': "'" + target_date` 前导英文单引号**（或遵循同目录兄弟流程区间日期约定）、`data_storage(..., file_ident=f'{flow_name}_unique')`、`save_msg`；底部附上 `### 测试` + 全行注释且变量名自洽的 `if __name__ == '__main__':` 脱敏单测块 + `pass`。
- **Step 5 · 静默单文件校验**：运行 `validate_xinge_flow.py --mode file --path "<生成的.py>"`；若有任何 `[ERROR]` 或 `[WARN]`（含 `page.download` 拼写错误或过多单次 `_xxx` 函数警告），立即自动修正并复检直至 `0 ERROR, 0 WARN`（顺手清理 `--dump-payloads` 临时目录）。
- **Step 6 · 三段式交付**：按【模板 C】输出紧凑三段式交付卡片。

### 附：信鸽标准单函数黄金代码骨架（全新空白应用零参考时的强制风格锚点）

当迁入的目标信鸽目录是**全新空白应用（无任何既有兄弟子流程代码可参考）**时，生成的代码结构、顶层极简度、步骤注释粒度、信鸽地道变量名（`_zd_flow_result`、`zd_directory`、`tem_date`、`execute_tag`、`zd_file_name`、`add_col`）与底部单测块**必须严格对齐以下黄金骨架**（迁入已有工程时则将 `def start(...)` 参数签名与日志写法动态对齐该工程既有约定）：

```python
'''
示例平台-报表模块-原中文子流程名
'''
import os
import time
import zbot.log
import zbot.date
import global_data
from zbot.zweb import zweb
from zbot.by import GLV_Z, GLV_LOG, DateOptType, DateOptMode
from a8509353705923231744.param_module import paramItal
from a8509353705923231744.tool.Tools import get_file_name
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.data_module import data_storage
from a8509353705923231744.message_module import deter_exe_msg, save_msg

# 顶层极简：仅保留 web = zweb()，严禁抽离多余全局常量，严禁拆出单次调用的 _xxx() 私有函数
web = zweb()


def start(start_date, end_date, account, shop_name, flow_name):
    _zd_flow_result = True

    # 1. 获取当前已登录网页并提取会话凭证（严禁写死抓包残留的租户/店铺 ID）
    page = web.get_current_page()
    page.goto('https://example.com/report/list')
    time.sleep(3)
    ck = page.get_cookies()
    cookie_str = ck.str

    # 2. 创建本地标准归档目录并计算分天循环次数
    zd_directory = folder_create(
        directory=GLV_Z['_glv_directory'], date=end_date, data_platform='示例平台', data_module='报表'
    )
    days = zbot.date.opt_difference_date(start_date, end_date)

    # 3. 按天顺序循环与幂等校验（闭区间 days + 1）
    for lp_day in range(days + 1):
        tem_date = zbot.date.opt_increment_datetime(
            date_str=start_date, duration=lp_day, type=DateOptType.ADD, mode=DateOptMode.DAY
        )
        execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'
        if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是') == True:
            GLV_LOG.p().info(f'{execute_tag}，已执行过，跳过')
            continue

        # 4. 生成标准文件名并按顺序拍平请求/轮询/下载落盘（单次辅助流直接内联在此处）
        GLV_LOG.p().info(f'{execute_tag}，开始执行下载')
        zd_file_name = get_file_name(
            start_date=tem_date, end_date=tem_date, file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'
        )
        file_path = os.path.join(zd_directory, zd_file_name)
        ts_ms = int(time.time() * 1000)
        # 若涉及加签且当前工程企业 a* 包与本地目录均无现成方法，直接留空并标注 TODO，严禁自行硬解加签：
        sign_val = ''  # TODO: 请开发者在此补充 sign 加签逻辑
        download_url = f'https://example.com/api/export?date={tem_date}&_t={ts_ms}&sign={sign_val}'
        # 浏览器原生直链下载拼写固定为 downlaod（send_by_web=True 则用 page.httpsend(..., header=..., filename=file_path)）：
        page.downlaod(url=download_url, path=zd_directory, file_name=zd_file_name)
        time.sleep(3)
        if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
            raise ValueError(f'{execute_tag}，下载文件不存在或为空：{file_path}')

        # 5. Excel 追加审计列（单日 'RPA日期' 值必须携带前导英文单引号 "'"）
        add_col = {'RPA日期': "'" + tem_date, '店铺名': shop_name, 'RPA账号': account}
        zd_row_count, zd_gauge_data = add_excel_col(
            file_path=file_path, add_col=add_col, glv=GLV_Z, flow_key=flow_name
        )

        # 6. 数据入库并回写成功执行记录
        data_storage(
            glv=GLV_Z,
            file_path=file_path,
            file_ident=f'{flow_name}_unique',
            split_table='否',
            table_row_sum=zd_row_count,
            table_head_data=zd_gauge_data,
        )
        save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)

    return _zd_flow_result


### 测试
if __name__ == '__main__':
    # global_data.config(['main.py'])
    # paramItal(glv=GLV_Z, param='BASE65:<替换为信鸽后台调试参数>')
    # start('2026-03-01', '2026-03-01', 'demo_account', '示例旗舰店', '示例平台-报表模块-原中文子流程名')
    pass
```

---

## 五、标准交互输出模板

### 模板 A：缺参极简追问模板

```markdown
请补充迁移所需的必填定位信息（无需扫描整个工作区）：
1. **源影刀流程**：具体的 `processN.py` 路径，或 `影刀工程目录 + 中文子流程名`
2. **目标信鸽位置**：目标信鸽应用目录（将自动生成 `*_migration_temp.py`），或指定的目标 `.py` 文件路径

示例：
- `/xinge-migration 把 D:\Yingdao\JST_App 里的「报表-快递分析-快递运费计算」迁移到 D:\Xinge\JST_95`
- `/xinge-migration 源 D:\Yingdao\DY_App\xbot_robot\process89.py 迁移到 D:\Xinge\DY_99`
```

### 模板 B：极简 Plan 确认单模板（只读阶段输出）

```markdown
### 极简迁移方案确认

- **路径映射**：`<源影刀 processN.py 完整路径（原中文流程名）>` → `<目标信鸽落盘完整路径>`
- **入口对齐与顺序业务步骤**（单 `start` 从上至下直写）：
  1. <入口与会话：对齐目标工程 N 参数签名，复用已登录页获取会话 Cookie/令牌（或调用本地既有工具模块），创建下载目录>
  2. <循环与幂等：按日期/维度循环执行 deter_exe_msg 幂等判断，未执行则发起查询与导出请求（无损保留全部列配置）>
  3. <拍平轮询与下载：将单次辅助流按顺序拍平内联至 start()，按精确 task_id 轮询或借 page.httpsend / page.downlaod 下载落盘>
  4. <补列与入库：注入 'RPA日期' 等审计列，调用 data_storage 入库并回写 save_msg 成功记录>

（可选，仅存在无法推断的业务分歧时保留一行：**待确认项**：<一句话问题>）

确认上述方案后，我将一次性生成单函数顺序直写子流程代码并完成静态合规自检（不会修改 `start_execute.py`）。请回复**确认**继续。
```

### 模板 C：紧凑三段式交付卡片模板（自检 `0 ERROR, 0 WARN` 后输出）

````markdown
### ① 落盘路径与单测提示
- **已生成文件**：`<目标落盘完整路径>`（已对齐目标工程入口签名并通过 `validate_xinge_flow.py --mode file` 静态合规自检）
- **单文件调试**：文件底部已预置 `if __name__ == '__main__':` 脱敏单测块；单测前请先在**信鸽客户端 IDE 刷新项目文件树**确认新文件已被识别（确保后续能正常同步上传云端），取消单测块注释并填入后台调试参数即可独立运行。
- **顺序化与自动加固摘要**：<1~2 行说明本次处理要点，例如：已按单 `start()` 从上至下顺序拍平内联被调辅助流，动态替换抓包写死的时间戳与租户 ID，补齐 `timeout=30` 与 `'RPA日期'` 前导单引号；若含待补加签 `# TODO` 则明确指出待补签名的代码行号。>

### ② 待粘贴的 `start_execute.py` 挂载代码片段
单测通过后，请将文件重命名为正式模块 `<正式模块名>.py`（去掉 `_migration_temp` 后缀），并将以下片段（已对齐当前工程 `start_execute.py` 实际调用签名）手动挂载至 `start_execute.py`，随后可运行 `/xinge-check <信鸽应用目录>` 一键投产验收：

```python
# 1. 顶部导入新增
import <正式模块名>

# 2. 在 start_execute.py 调度循环内新增（实参列表与目标工程既有兄弟流程保持一致）
#=================================<流程中文KEY>==============================================
result = dete_exec_msg_sub(glvc=GLV_Z, shop_sign=shop_unique_tag, app_process=app_process, curr_process='<流程中文KEY>')
zd_opt_key = result['zd_opt_key']
if result['zd_opt_result'] == False:
    GLV_LOG.p().info(f'{account}-开始执行-{zd_opt_key}')
    result = <正式模块名>.start(<对齐当前工程start_execute的实际实参列表, 如 start_date, end_date, account, shop_name, zd_opt_key>)
    if result == True:
        save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
    else:
        _zd_result = False
else:
    GLV_LOG.p().info(f'{account}-未配置或已执行-{zd_opt_key}，当前跳过')
```

### ③ 信鸽后台与环境核对清单
- **账号流程开关（`config.应用流程`）**：确认执行账号的 `应用流程` 配置已包含 `<流程中文KEY>`（须与 `curr_process` 完全一致）。
- **入库与观远 BI 配置（`info.otherData`）**：
  - 数据库存储（MySQL / PostgreSQL）：核对 `otherData["<流程中文KEY>"]` 已配置 `表名称`、`字段对照表` 及 `索引字段`。
  - 观远 BI 追加存储：核对 `otherData["<流程中文KEY>_unique"]` 已配置对应的 24 位观远数据集 `dsId`（未配置会导致静默跳过入库）。
- **依赖与联调核对**：<注明“仅使用标准库及当前工程既有 `zbot` / `a*` / 本地工具模块，无额外 `pip` 依赖”，或列出新增第三方包及待开发者补充加签 `# TODO` 联调说明>。
````
