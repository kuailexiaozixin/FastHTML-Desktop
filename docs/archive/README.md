# docs/archive — 历史文档存档

本目录存放**已完成历史使命**的文档：它们要么是**某一轮的点位快照**
（测试计数、基线 HEAD、枚举到的缺陷清单，数字必然随迭代过时），要么是**上游项目
（kuailexiaozixin/wesktop、kuailexiaozixin/PPX）的逐文件转储**（描述的是上游仓库而非
本框架的当前状态）。

**这些都是 git mv 进来的，历史完整可查；不要再把它们当作当前事实引用。**

| 文档 | 原性质 | 为何不再进活索引 |
|---|---|---|
| SELF-AUDIT.md / SELF-AUDIT-2.md | v0.1.0 时点自审 | 枚举的缺陷与测试计数已全部过时 |
| FUNCTIONAL-TEST-REPORT.md / UI-TEST-REPORT.md | 某轮功能/UI 测试报告 | "8 项 / 10 项" 是该轮快照；当前以 `pytest` 实跑为准 |
| QA-SWEEP-REPORT.md | 某轮四类测试扫描 | 硬写"325 项全绿"，每轮必过时 |
| REGRESSION-TEST-REPORT.md | 某轮回归报告 | 基线 HEAD 为历史时点值（已被后续百余个版本超越） |
| WESKTOP-* / PPX-FILE-BY-FILE.md | 上游逐文件对照转储 | 描述上游仓库；上游仓库自身即事实来源 |

**活文档索引见仓库根 `../../README.md`、同级 `../TAURI-BENCHMARK.md` 与 `../API-GUIDE.md`。**