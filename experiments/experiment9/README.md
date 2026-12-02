# 实验九  作业通知草稿的可靠性评测

本实验评测实验八的草稿接口和实验七的草稿生成逻辑。22 条用例包含实验七的 12 条原用例，以及参照实验八异常流程补充的 10 条用例。测试数据均为虚构的作业通知。

`cases.json` 保存用例编号、类别、输入、前置条件、模型传输方式和预期结果。十条用例回放实验七实际取得的模型原始输出，四条在本地预检阶段结束，八条注入固定候选或故障。文字用例通过 Django 测试客户端进入正式草稿接口，图片用例直接进入同一原型函数。只替换模型传输。Django 初始化独立内存 SQLite，每次新建任务编号和模型上下文，检查字段、状态、提示、调用次数及是否写库。

## 运行

按项目主页安装依赖，从仓库根目录执行。离线评测无需密钥，不发送网络请求。输出路径应指向新文件。

```powershell
python experiments/experiment9/evaluate.py --output .ui-preview/experiment9.json
python experiments/experiment9/evaluate.py --repeat 3 --ids D01 D02 F01 F02 --output .ui-preview/stability.json
python manage.py test
```

每份结果可按 `cases[].id` 找到任务编号、原输入、接口输出、模型候选、校验证据、Trace、耗时、错误及判定。`manual_review` 供人工备注。本测试以明确字段、格式和状态为判定依据。中途按 Ctrl+C 停止时，尚未完成的用例标为 `not_run`，仍计入通过率的分母。均时包含已执行的失败及故障注入，未执行不计；不包含真实远程服务等待。

## 版本与证据

| 版本 | 生产代码 Commit | 保存结果 |
|---|---|---|
| 实验八基线 | `3ce1bf6` | `results/baseline.json`、`results/baseline-stability.json` |
| 第一轮 | `a3f7ed3` | `results/round1.json` |
| 第二轮 | `45f8ccd` | `results/round2.json`、`results/round2-stability.json` |

可分别在独立 Git 工作区运行。复跑基线时也可检出 `1f88171`，该提交只增加评测文件，生产代码和 `3ce1bf6` 相同。模型与提示词用实验八配置，配置样例见 [实验七 .env.example](../experiment7/.env.example)。恢复云端探测时，把实际配置文件放在本地并用 `--env` 提供给原型，独立复跑 `python experiments/experiment7/draft.py --env 本地配置文件 draft --sample N01`。本次云端探测结果见 `results/live-probe.json`，离线通过率只说明本地接口、校验和回退的表现。超时注入直接抛出受控错误，不测真实超时等待长度。
