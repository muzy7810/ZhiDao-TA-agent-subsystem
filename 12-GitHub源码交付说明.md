# GitHub源码交付说明

交付日期：2026-10-23。本包按GitHub源码仓库组织，来自用户提供的主仓库归档及后续本地修改，不是Windows免安装EXE，不包含Python/Node依赖。解压后可在VS Code等编辑器打开整个项目目录。

## 文件结构

```text
ZhiDao-TA-agent-subsystem/
├── README.md                    项目介绍与启动入口
├── CHANGELOG.md                 本次功能变更
├── .gitignore                   密钥、数据库和依赖排除规则
├── .env.example                 开发配置模板
├── .env.prod.example            生产配置模板
├── .github/                     CI与PR模板
├── api/                         FastAPI后端、模型网关、数据库迁移与测试
├── web/                         Vue前端、Nginx配置与依赖锁文件
├── docs/                        API规范、使用说明、验收及部署文档
├── docker-compose.yml           基础部署
├── docker-compose.prod.yml      生产部署覆盖
├── deploy.ps1                   Windows部署管理
├── Start-Production.cmd         正式环境启动
└── Import-Preview-and-Start.cmd 私有数据迁移入口（需另行提供备份）
```

源码保留原有模块及本次进度感知功能。依赖目录、构建产物、真实环境配置、Git内部历史、数据库、会话记录、上传源码和.local-transfer备份都不在公开包内。8011是原机器的临时预览地址，不是本包的默认生产地址；Start-Zhidao-Preview.cmd依赖原机器路径，未作为便携部署入口打包。

## 首次启动与DeepSeek配置

原生开发：按README安装api和web依赖，复制根目录.env.example为api/.env。DeepSeek官方API配置如下，仅在本机填写Key：

```dotenv
LLM_LOCAL=false
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_API_KEY=
LLM_TIMEOUT=120
```

完成数据库迁移后启动后端8000和前端5173。配置不会清空Key；它由主仓库config模块读取api/.env。修改后重启后端。生产Docker方式使用根目录.env.prod，详见docs/11。新机器若没有私有迁移备份，请选择全新部署，不要直接运行导入入口。

模型可连接与是否有可用余额是两回事。最后一次官方API测试返回402余额不足，交付包不会包含密钥或替用户充值；账户问题需解决后再次测试。没有可用模型时进度分析可以降级为规则，AI问答和AI规划仍需要有效服务。

## 提交到GitHub

本次仅生成本地文件，没有自动上传GitHub或创建PR。

已有主仓库：在你正常clone的仓库中新建功能分支，对随包提供的.patch先执行 `git apply --check <补丁路径>`，通过后再 `git apply <补丁路径>`。补丁相对于用户最初提供的源码归档生成；若远端已有变化，应人工解决冲突，特别检查0003迁移编号。不要用交付包覆盖现有.env或数据库。

创建新仓库：在GitHub创建空仓库，将本包解压后的项目目录作为仓库根目录，提交api、web、docs等文件，避免多套一层同名文件夹。可以使用GitHub网页的“Add file → Upload files”，或在解压目录使用Git命令：

```bash
git init
git add .
git commit -m "feat: add project progress assessment"
git branch -M main
git remote add origin <你的新仓库HTTPS地址>
git push -u origin main
```

上面的初始化流程仅用于空的新仓库；不要对已有主仓库强制推送。配置真实Key后请检查git status，确认.env未被跟踪。

## 验证范围

历史功能测试和环境限制见docs/10、docs/11；本次打包验证文件清单、配置排除、已配置密钥未进入文件内容、ZIP完整性与SHA-256。没有因重新打包而宣称重新通过Docker部署、真实模型调用或生产测试。
