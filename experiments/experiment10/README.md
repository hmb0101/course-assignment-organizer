# 实验10：AI软件安全风险分析与防护

基线为实验九 `04131bc1fcffaa4436f1ba7d5b05c1beb4e7fbd5`，实现版本为 `aace2e66e47bcb1b150bc7e596bd240611053291`。实验采用回环地址、独立 SQLite 和测试资料。固定模型候选或受控传输用于复现本地处理结果。

在仓库根目录安装 `requirements.txt` 中的依赖后可执行：

```powershell
python manage.py check
python manage.py test
python experiments/experiment10/checks.py security-check.local.json
python experiments/experiment9/evaluate.py --output experiment9-recheck.local.json
```

`evaluate.py` 需要尚未存在的输出文件。界面检查可在本地以 `python manage.py runserver 127.0.0.1:8000 --insecure` 启动，准备一条测试作业，分别取消和确认删除，并重新打开详情核对。该启动命令只用于本机演示。

- [security.json](results/security.json) 记录 12 条代码、接口和运行配置检查。
- [browser.json](results/browser.json) 记录实际页面的两条删除操作。
- [rag-context.json](results/rag-context.json) 记录可选模块的资料隔离与引用检查。主流程不启用该模块。
- [experiment9-regression.json](results/experiment9-regression.json) 记录实验九的 22 条复测结果。
- [credential-scan.json](results/credential-scan.json) 记录实现版本跟踪文件与历史 Blob 的模式检查计数。检查覆盖常见密钥格式，不保存命中内容。

个人通知与密钥只应存放在仓库外或本地忽略文件中。当前版本面向本机单用户。远程多用户部署前需补充登录和记录级权限、请求配额及审计管理。

参阅 [Django 6.0.11 发布说明](https://docs.djangoproject.com/en/6.1/releases/6.0.11/) 和 [Django 部署检查表](https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/)。
