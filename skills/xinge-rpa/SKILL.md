---
name: xinge-rpa
description: >-
  信鸽 RPA 共享资源索引。为维护或定位 Xinge 套件的脚本、参考手册和模板提供入口。新建、影刀迁移和投产前检查各由对应业务技能处理。
disable-slash-command: true
user-invocable: false
---

# 信鸽 RPA 共享资源

本目录是 `<CORE_DIR>`。三个业务技能直接调用这里的资源，已经在使用其中一个时无需再次加载本索引。客户端若按自然语言进入这里，依据交付目标只选一个入口。

| 要完成的工作 | 入口与最小定位 |
| --- | --- |
| 为任意平台新建信鸽取数、导出、UI 子流程 | [xinge-create](../xinge-create/SKILL.md) 用目标应用或文件，加页面、参考流程、操作步骤或报文。仅建骨架时只需目标目录。 |
| 将影刀的既有流程迁为信鸽 | [xinge-migration](../xinge-migration/SKILL.md) 用影刀文件或工程加流程名，以及目标信鸽位置。 |
| 检查信鸽代码、挂载和投产条件 | [xinge-check](../xinge-check/SKILL.md) 用应用目录或文件，默认只读。 |

单纯审阅影刀导出、编写普通 Python、Excel 数据分析均不自动进入迁移。只要求解释或方案时保留只读边界。创建与迁移自带静态验收，无需再启动一次检查技能。

## 按问题取材料

| 遇到的问题 | 资源 |
| --- | --- |
| 定位、入口签名、现有流程、工具包、环境、补齐骨架 | `scripts/inspect_xinge_env.py` |
| 多组件报文体批量对照和周期差异 | `scripts/summarize_capture.py` |
| 影刀入口、调用链、上游 KEY、扩展、选择器与完整报文 | `scripts/locate_and_extract_yingdao.py` |
| 单文件严检、项目审计、指定新文件严检 | `scripts/validate_xinge_flow.py` |
| 运行时、四类日期、幂等、日志、补列、挂载、调试、交付 | [信鸽约定](references/xinge-conventions.md) |
| 接管已登录 Chrome、抓包证据、会话和加签 | [抓包流程](references/browser-capture-workflow.md) |
| 影刀语义差异与扩展映射 | [迁移字典](references/yingdao-to-xinge-mapping.md) |
| 精确 SDK 调用、枚举与公共包签名 | [API 目录](references/zbot-and-packs-api.md) |
| 已有导出文件、JSON 自建表、纯 UI 操作 | 按主路径三选一，[文件导出](templates/flow_http_export.py.tpl) · [JSON 写表](templates/flow_json_to_excel.py.tpl) · [UI 导出](templates/flow_ui_automation.py.tpl) |

## 运行边界

- CLI 用 `python -B` 和绝对路径。四个命令及内部模块 `scripts/_xinge_contracts.py` 随目录一起分发。业务任务只调用 CLI，勿翻脚本实现、公共包源码或整库。仅给简称用 `--find`，指定 `--root` 后在该范围内查找。
- 探测与校验默认不写业务工程。装配只能在开发任务中用 `--init-scaffold`、`--ensure-packs`。不手写包登记，不改变公共包内部代码。迁移报文仅按需导出至本次临时目录并清理。
- 新流先过 `--mode file`，挂载后 `--mode project --strict-files "新模块.py"`。保留历史工程默认检查强度。终端不调用 `zbot.zweb` 或运行生产业务。静态结论、客户端门禁预判与真实执行分别报告。
