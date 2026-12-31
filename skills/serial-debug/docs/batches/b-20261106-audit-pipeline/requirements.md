# b-20261106-audit-pipeline 需求规格(PO)

## 目标
对 2026-11-05 更新后的 serial-debug 技能(live 树)做结构化只读审计,沉淀文档而非改代码。更新依据 progress/progress.md:3、:24(三方合并,171 项测试绿);技能定义 SKILL.md:2-3。

## 三轨范围
- 轨1 scripts 模块清单:scripts/ 全部 .py/.json 的职责/入口/依赖(test-plan.md:10、:29)。
- 轨2 tests 覆盖映射:tests/ 全部 .py ↔ 被测模块(含 windows/ 组件,test-plan.md:119)静态映射与缺口;不跑 pytest 保只读;核对 test-plan.md:49(101 项,自标过期)与 progress/progress.md:24(171 项)差异。
- 轨3 文档锚点存活性:SKILL.md、README.md、AGENTS.md、windows/README.md、docs/、references/ 内指向仓库内文件的路径/章节引用逐条核验(SKILL.md:116-124、AGENTS.md:5-17)。

## 验收标准
通用:①只读——仅写 docs/batches/b-20261106-audit-pipeline/,不改不删既有文件,产出 UTF-8 无 BOM【枚举】;②结论二值——每轨结论仅 APPROVE/REJECT【产物】;③抽查条目附 文件:行 锚点供回读核验【行锚】。
- 轨1:清单与 scripts/ 枚举全量一致;每条含职责;抽查 ≥5 条带锚点;test-plan.md:29 四个共用核心模块在列且职责与源码一致【枚举+行锚】。
- 轨2:映射覆盖 tests/ 全部文件,依据(import/符号)可核;缺口显式(无测试/引用缺失模块);抽查 ≥5 条带锚点;基线差异列为发现【枚举+检索+行锚】。
- 轨3:抽 ≥10 条内部引用,死链/章节不匹配逐条列明;抽查条目带锚点;与 test-plan.md:172-175(L1–L4)交叉核对【行锚+检索】。

证据来源类型:【枚举】目录清单;【行锚】行号读取;【检索】内容搜索;【产物】本批文件回读。事实引用一律带锚点,禁止臆测。
