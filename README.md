# ZHIDAO 智导

智导是北京科技大学《人工智能原理》课程项目，面向高校课程中的小组协作。学生可以从任务书生成研究计划、提交源码证据和发起答疑。教师和助教可以按权限查看各组的计划、进度与风险，并把反馈发回组内。

[本地演示](#本地演示) · [复现指南](docs/31-队友本机复现.md) · [功能清单](docs/11-功能对照表.md) · [迭代记录](CHANGELOG.md)

![学生工作台的源码评估和进度快照，使用演示数据](docs/screenshots/ant-progress-desktop.png)

*学生工作台将源码快照、工期参考和组员填报放在同一页，每个数字都能回到对应的记录。*

## 从任务书到教学反馈

1. **制定计划**。组长导入任务书，确认周计划与工期。组员提出任务变更，组长审批后更新计划。
2. **提交进度证据**。学生上传源码 ZIP 或提供 Git 仓库，系统记录来源并生成可回看的进度快照。教师和助教结合任务书、源码证据和工期判断风险，并向小组发送提醒。
3. **围绕具体问题会诊**。学生可在问答中选择多个专业角色。各角色分别给出建议，调度角色汇总下一步。回答流式显示，完整会诊可在历史记录中回看。

## 本地演示

使用 **Python 3.11、Node.js 22 和 npm**。在 Windows PowerShell 中从仓库根目录执行以下命令，首次启动时将最后一个参数指向一个新目录。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r api/requirements.txt
npm.cmd --prefix web ci
npm.cmd --prefix web run build
.\.venv\Scripts\python.exe -X utf8 api/scripts/serve_local_course.py ../zhidao-demo-data
```

打开 [本机登录页](http://127.0.0.1:5189/login)，选择学生或教师体验卡。可以先从学生端看计划和进度，再切换到教师端看各组任务与风险。脚本会在指定目录创建独立的 SQLite 数据库和演示资料。基础流程无需 Docker 或模型密钥。macOS／Linux 命令、保留演示数据的启动方式和实时会诊配置见[复现指南](docs/31-队友本机复现.md)。

## 技术实现

```mermaid
flowchart LR
    UI["Vue 角色工作台"] --> API["FastAPI 权限与业务接口"]
    API --> Tasks["任务书、规划和审批"]
    API --> Progress["源码分析与进度快照"]
    API --> Consult["多角色会诊与汇总"]
    Tasks --> DB["SQLite / PostgreSQL"]
    Progress --> DB
    Consult --> DB
    Consult <--> Model["OpenAI 兼容模型"]
    API -->|SSE| UI
```

- **角色和数据范围**由 FastAPI 校验。教师、助教和学生按各自的访问范围读取项目资料和快照。
- **进度估计**将静态源码证据、任务书和工期关联起来，并保留历史快照供对照。静态分析不执行上传的代码，项目是否可运行或满足验收条件仍需人工核对。
- **会诊**由后端编排角色回答与最终汇总，通过 SSE 逐步发送给前端。完整轮次保存后可从会话历史回查。

| 路径 | 内容 |
| --- | --- |
| `web/` | Vue 3、Vite 和 Element Plus 前端 |
| `api/app/` | FastAPI 接口、权限、业务服务和 SQLAlchemy 模型 |
| `api/alembic/`、`api/scripts/` | 数据库迁移、演示初始化和冒烟检查 |
| `deploy/`、`Dockerfile` | 统一容器及部署配置 |

生产容器使用 PostgreSQL，由部署环境注入数据库连接串、签名密钥和管理员初始密码，并关闭快捷演示登录。部署步骤见[统一容器说明](docs/32-腾讯云部署.md)和[变量示例](deploy/tencent-cloud/env.example)。

## 迭代与贡献

- [#24](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/24) 增加多角色会诊与流式展示。
- [#40](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/40) 集成队友贡献的 ZIP 与工期快照，处理历史数据和迁移。
- [#63](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/63) 整合课程演示，提供从空库启动的本机复现流程。
- [#65](https://github.com/muzy7810/ZhiDao-TA-agent-subsystem/pull/65) 增加同源部署的统一容器与生产启动检查。

穆泽友担任组长，负责架构、分工排期、主要前后端功能、系统集成与现场演示。GitHub 进度快照相关模块包含队友贡献。

课程演示版本 `5a578b9` 的测试记录覆盖 64 项，其中 59 项通过、1 项受阻、4 项未执行。该记录对应当时的演示版本，长期运行及真实教学效果仍待验证。维护说明见 [AGENT_HANDOFF.md](AGENT_HANDOFF.md)。
