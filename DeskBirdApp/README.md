# 报时鸟 App（第三阶段最小闭环）

本目录在上一版 `AgentProject` 基础上实现第三阶段第一块功能：

```text
自然语言新增提醒 -> SQLite 持久化 -> 到点扫描触发
```

保留上一版的四个核心模块，不复制、不改写：

- `Agent`
- `Planner`
- `ToolBox`
- `Memory`

本阶段新增：

- `reminder_scheduler.py`：提醒存储、到期扫描、once/daily/interval 重排；
- `reminder_planner.py`：识别常见提醒说法，其余请求交回上一版规划器；
- `notice_parser.py`：把一段群通知拆成多条待确认提醒；
- `conflict.py`：检查课程与已有提醒冲突，并建议可用时间；
- `time_hub.py`：学习任务、每日计划、考试冲刺和专注训练；
- `knowledge_hub.py`：课程笔记、摘要、复习卡、错题本和薄弱知识点；
- `reading_hub.py`：论文题录、阅读状态和结构化阅读提纲；
- `study_common.py`：三个学习域共用的数据库连接与文本分析工具；
- `reminder_toolbox.py`：在原有 9 个工具上增加课表查询，工具总数保持 10；
- `web_server.py`：REST API、到期事件推送和后台值守线程；
- `web/`：真实可交互网页，支持文字、浏览器语音、提醒面板和主动弹窗；
- `app.py`：命令行入口与值守扫描。

## 运行

在仓库根目录执行：

```powershell
python DeskBirdApp/app.py "提醒我 明天 22:00 交软工作业"
python DeskBirdApp/app.py "每天 21:00 提醒背单词"
python DeskBirdApp/app.py "每 45 分钟提醒我起来喝水"
python DeskBirdApp/app.py "查看提醒"
python DeskBirdApp/app.py --tick
python DeskBirdApp/app.py --watch 5
```

不带消息时进入交互模式。`--watch 5` 表示每 5 秒检查一次到期提醒。

## 网页运行

双击 `启动报时鸟.bat`，脚本会启动服务并打开浏览器。

浏览器打开 <http://127.0.0.1:8765>。网页支持：

- 自然语言对话，后台工具按需调用；
- 课表查询；
- 一次性、每日、固定间隔提醒；
- 提醒完成与 10 分钟推迟；
- 到期主动弹窗和语音播报；
- 浏览器语音识别，失败时保留文字输入；
- 提醒中心按待处理、逾期、全部和已完成筛选；
- 粘贴一段群通知，自动识别多件事并批量加入；
- 新增提醒时检测课程/提醒冲突并给出顺延时间；
- 时间域：提醒协同、今日分段计划、学习任务、考试冲刺和专注训练；
- 知识域：课程笔记摘要、间隔复习卡、错题本和薄弱知识点；
- 阅读域：论文队列、结构化提纲和阅读状态；
- “触发主动提醒演示”按钮。

停止服务时双击 `停止报时鸟.bat`。

## 测试

```powershell
python -m unittest discover -s DeskBirdApp/tests -t DeskBirdApp -v
.\DeskBirdApp\verify_alpha.ps1
```

也可以直接双击 `一键验收.bat`。

## 当前范围

已验证：

- 一次性、每日、固定间隔提醒；
- 提醒持久化、完成、推迟；
- 后台工具仍可在对话中调用；
- 对话中的工具调用仍可用，但不提供无交互的工具列表页；
- 到期事件可触发弹窗与语音；
- 58 个自动化测试通过。

尚未实现：

- ESP32 硬件联动（等核心功能稳定后再接入）；
- 云端部署与大模型接口现场联调；
- 14 天冲刺的团队成员原始视频和亲笔过程材料。
