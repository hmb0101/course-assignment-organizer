# 课程作业要求智能整理系统

本项目面向需要同时处理多个课程作业通知的大学生，将原始通知整理为可核对的作业要求，集中查看截止时间、提交物、提交方式和文件命名。支持手工录入和提交状态管理，也可在新增作业时生成草稿。

## 最终版本

网页端支持粘贴通知、生成草稿、人工确认、保存和编辑作业、搜索与按课程筛选、日历查看和手动维护提交状态。状态标记只更新本机记录。已有项目更新后先执行数据库迁移，迭代背景见[实验四记录](docs/experiment4/iteration-record.md)。

## 本地运行

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --insecure
```

准备 Python 3.13。演示数据由 `seed_demo` 写入，可省略该步以使用空白数据库。浏览器访问 `http://127.0.0.1:8000/`。

上面的命令只用于本机开发，`--insecure` 在关闭 Django 调试时提供开发静态文件。可通过进程环境中的 `DJANGO_SECRET_KEY` 提供稳定签名密钥，未设置时每次启动生成临时密钥。

清空并恢复演示数据：

```powershell
python manage.py reset_demo
python manage.py reset_demo --empty
```

执行自动化测试：

```powershell
python manage.py test
```

## 智能整理流程

草稿功能复用[实验七原型](experiments/experiment7/README.md)。将根目录的 `.env.example` 复制为 `.env`，填入 `LLM_API_KEY`。配置文件留在本机。也可在启动 Django 前设置进程环境变量 `LLM_API_KEY`，或用 `ASSIGNMENT_AI_ENV` 指向另一份配置文件。站点的 `DJANGO_SECRET_KEY`、`DJANGO_DEBUG` 则由进程环境读取。未配置模型时仍可手工录入。

1. 在“新增作业”左侧粘贴通知，点击“生成草稿”。
2. 通义千问提取字段，校验通过的结果预填空白项，已有手工输入会保留。
3. 用户确认或修改关键信息。
4. 系统保存作业记录和内容要求，由用户维护提交状态。

等待、取消、重试及浏览器复测见[实验八集成说明](docs/experiment8/README.md)。

## 功能范围

网页接收粘贴的通知文字。实验七命令行原型支持读取 `.txt` 和 `.md`。最终提交的核心流程使用草稿运行控制与结果校验。实验五的可选问答模块需另行准备，设置 `ASSIGNMENT_RAG_DIR` 后才显示入口，核心功能无需该模块。

图片 OCR、PDF 解析、自动抓取学习通、课表同步和系统级通知未纳入本版。

## 验证

在项目根目录按下列步骤检查基础功能、草稿回归和安全用例。两份结果文件需要使用新文件名。脚本采用独立测试库和固定模型返回，可以离线运行。解压提交包运行时，结果中的 Git 版本字段为空，提交版本见设计与实现文档。

```powershell
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe experiments/experiment9/evaluate.py --output regression.json
.\.venv\Scripts\python.exe experiments/experiment10/checks.py security.json
```

查看[可靠性测试](experiments/experiment9/README.md)、[安全验收](experiments/experiment10/README.md)和[一次线上生成记录](docs/final-live-check.json)。

## 技术方案

- Python 3.13
- Django 6.0.11
- SQLite
- 阿里云百炼通义千问

密钥通过环境变量或本地配置读取。接口失败时页面保留原文和已填写字段，用户可以继续手工录入。

## 文档

- [个人项目方案](docs/project-proposal.md)
- [需求说明V1](docs/requirements-v1.md)
- [调研与访谈摘要](docs/research-notes.md)
- [软件架构设计V1](docs/design/architecture-design-v1.md)
- [数据与接口设计V1](docs/design/data-api-design-v1.md)
- [界面与交互设计V1](docs/design/interface-design-v1.md)

