# 上传 GitHub 前的本地准备

当前项目位于工作区根目录；`AI-log-investigator/` 是另一个独立仓库，已忽略，不要混在此次上传里。
本文件仅提供命令，助手没有执行暂存、提交、创建远程仓库或推送。

## 上传范围

上传源码、`knowledge_docs/` 手册、`tests/` 合成样例与测试、`scripts/` 准备脚本、依赖清单和说明文档。
`.env.example` 只含占位符，可以上传。真实 Key 只保存在本机 `.env`。

不上传 `.env`、凭证、`.venv/`、`data/`、`.cache/`、真实业务日志、临时文件、编辑器配置和嵌套仓库。
模型和数据库由使用者本地下载或构建，不放 GitHub。
`.gitignore` 只影响未跟踪文件，不会从历史提交中删除已经泄露的密钥；曾公开过的 Key 应撤销更换。

## 在当前项目根目录运行

先运行本地测试：

```powershell
.\.venv\Scripts\python.exe -m tests
```

确认敏感内容被忽略：

```powershell
git check-ignore -v .env .venv data .cache AI-log-investigator
```

当前根目录已经有 Git 仓库，分支为 main，没有提交和远程地址，无需再执行 `git init`。
仅加入明确属于本项目的文件，不使用 `git add .`：

```powershell
git add .gitignore .env.example README.md GITHUB_UPLOAD.md requirements.txt requirements-kb.txt requirements-test.txt main.py agent.py agent_tools.py mcp_server.py test_ask.py
git add kb knowledge_docs tests scripts
git diff --cached --name-only
git diff --cached --check
git diff --cached
```

检查列表里没有 `.env`、`.venv/`、`data/`、`.cache/`、真实日志或 `AI-log-investigator/`。
阅读差异，确认只有预期源码、手册、合成样例和文档。
若误暂存敏感文件，先取消其暂存并检查忽略规则，不要直接提交。

确认无误后提交：

```powershell
git commit -m "Add learning log-analysis agent with offline tests"
```

在 GitHub 网页创建一个空仓库，先不要自动生成 README、License 或 .gitignore，以免与本地文件冲突。
把下面地址换成你自己的仓库地址，再由你执行：

```powershell
git remote add origin https://github.com/YOUR_NAME/YOUR_REPOSITORY.git
git remote -v
git push -u origin main
```

如果之后已经配置过 origin，先检查地址，不要重复运行 `git remote add`。
登录 GitHub 使用 Git 自身的凭据流程，不要把访问令牌写进仓库 URL、源码或 README。
