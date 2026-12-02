# 软件工程课程作业仓库

本仓库按作业阶段整理代码、设计文档、演示材料和版本发布记录。

| 目录 | 内容 |
| --- | --- |
| `3124004477/` | 第一次个人编程作业：论文查重 |
| `PairProject/` | 结对项目：小学四则运算题目生成与批改 |
| `AgentProject/` | 小组作业：能说会做的办公小助手 |
| `DeskBird/` | 团队项目第一次作业：团队展示、选题、需求分析 |
| `DeskBirdDesign/` | 团队项目第二次作业：原型设计、系统设计与数据库设计 |
| `DeskBirdApp/` | 团队项目第三次作业：当前可运行系统 |
| `AlphaSprint/` | Alpha 冲刺 PPT、Vlog 和版本发布说明 |
| `AlphaSprint/releases/` | 各版本发布说明 |

团队项目“报时鸟（DeskBird）”面向大学生，把对话、提醒、学习计划、专注训练、
知识复习和论文阅读组织成四个职责清楚的主入口。

当前版本：`v0.1.0-alpha.7`

快速入口：

- 系统运行：`DeskBirdApp/README.md`
- 当前 PPT：`AlphaSprint/PPT/报时鸟-Alpha冲刺答辩-v0.1.0-alpha.7.pptx`
- Alpha Vlog：`AlphaSprint/vlog/报时鸟-Alpha冲刺Vlog.mp4`

## 系统运行流程

### 1. 环境

- Windows 10/11。
- Python 3.8 或更高版本。
- Chrome 或 Edge 浏览器。

### 2. 获取仓库

```powershell
git clone https://github.com/Siruetto/liuhaobin.git
cd liuhaobin
```

### 3. 自动验收

```powershell
cd DeskBirdApp
.\verify_alpha.ps1
```

验收脚本会执行 71 个自动化测试，并检查服务启动、对话 API、提醒事件、
时间域接口、知识域接口和阅读域接口。

### 4. 启动系统

```powershell
.\启动报时鸟.bat
```

浏览器访问 <http://127.0.0.1:8765/>。

### 5. 建议演示流程

1. 在对话页输入“提醒我明天 22:00 交软工作业”。
2. 在时间页粘贴或导入自己的课表。
3. 查看提醒、完成或推迟提醒，并验证课程冲突检测。
4. 添加学习任务并生成每日计划。
5. 开始专注，记录一次打断并继续。
6. 在知识页添加课程笔记并生成复习卡。
7. 记录错题，查看薄弱知识点排名。
8. 在阅读页添加论文摘要并生成结构化提纲。
9. 点击“触发主动提醒演示”，查看弹窗和语音播报。

大模型配置方法见 `DeskBirdApp/README.md`。没有 API Key 时系统自动使用离线规则。

### 6. 停止系统

```powershell
.\停止报时鸟.bat
```
