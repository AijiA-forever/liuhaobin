# 报时鸟 Alpha 冲刺交付索引

冲刺周期：2026-11-30 至 2026-12-13，共 14 天。

| 评分项 | 交付物 | 状态 |
| --- | --- | --- |
| 冲刺计划 15 分 | `01-冲刺计划.md` | 已完成计划主体，Day 1 实际数据已填 |
| Vlog 25 分 | `vlog/` | 3 分钟成片已完成；真实成员录像待团队补录并替换 |
| 冲刺总结 60 分 | `02-冲刺总结.md` | 结构与实际完成项已完成，14 天收尾数据和成员亲笔心得待补 |
| PPT | `PPT/报时鸟-Alpha冲刺答辩.pptx` | 由答辩内容生成 |
| Release | [v0.1.0-alpha.1](https://github.com/Siruetto/liuhaobin/releases/tag/v0.1.0-alpha.1) | Tag 与 GitHub 预发布 Release 已发布 |
| 可复现项目 | `../DeskBirdApp/` | 网页、API、SQLite、提醒、语音降级、26 个测试已完成 |

## 需求对应

| 作业要求 | 本项目落点 |
| --- | --- |
| 冲刺前总结与改进思路 | 冲刺计划第二、三节 |
| 每名成员实际工作与工作量 | 冲刺计划第五节；总结第四节 |
| 是否实现计划、亮点、不足 | 冲刺总结第二节 |
| 冲刺计划链接 | 冲刺总结开头 |
| 每位成员过程体会 | `05-成员材料收集模板.md` + 冲刺总结第六节 |
| GitHub 仓库链接 | 冲刺计划、总结和 PPT |
| Vlog 3 分钟 | `vlog/报时鸟-Alpha冲刺Vlog.mp4` |
| 答辩 PPT | 分工、计划、进度、问题、架构、测试、体会 |
| Release | 语义化版本 `v0.1.0-alpha.1` |

## Alpha 版可直接复现

```powershell
cd liuhaobin\DeskBirdApp
.\verify_alpha.ps1
.\run_alpha.ps1
```

打开 <http://127.0.0.1:8765>。
