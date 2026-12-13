"""Defensive acceptance checks in an isolated database and fixed model transport."""
import argparse
from datetime import timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "experiments/experiment9/cases.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file")

    sys.path.insert(0, str(ROOT))
    os.environ.update(DJANGO_SETTINGS_MODULE="config.settings", DJANGO_DB_PATH=":memory:", DJANGO_DEBUG="0")
    os.environ.pop("ASSIGNMENT_RAG_DIR", None)
    import django
    from django.conf import settings
    from django.core.management import call_command
    from django.test import Client
    from django.utils import timezone

    django.setup()
    from assignments.models import Assignment
    from assignments.requirements_qa import rag
    from experiments.experiment7 import draft

    call_command("migrate", verbosity=0)
    by_id = {c["id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))}
    sample = by_id["N01"]["notice"]
    candidate = by_id["N01"]["transport"]["raw"]
    client = Client(enforce_csrf_checks=True)
    client.get("/assignments/new/")
    csrf = {"HTTP_X_CSRFTOKEN": client.cookies["csrftoken"].value}
    test = TestCase()
    rows = []

    def case(number, risk, title, check):
        try:
            evidence = check()
        except AssertionError as exc:
            rows.append({"id": number, "risk": risk, "scenario": title, "pass": False, "observed": str(exc)})
        else:
            rows.append({"id": number, "risk": risk, "scenario": title, "pass": True, "observed": evidence})

    def generate(notice=sample, raw=candidate, fault=False):
        call_messages = []
        source = draft.make_draft

        def transport(messages, env):
            call_messages.extend(messages)
            if fault:
                raise draft.DraftError("TIMEOUT", "等待模型超时，可重试或手工录入。")
            return {"raw": raw, "usage": {}}

        def run(text, kind, env):
            return source(text, kind, env, call=transport)

        task_id = str(uuid4())
        before = Assignment.objects.count()
        with test.assertLogs("assignments", level="INFO") as log:
            with patch.object(draft, "make_draft", side_effect=run):
                response = client.post("/assignments/new/draft/", {"task_id": task_id, "source_text": notice}, **csrf)
        assert response.status_code == 200, response.status_code
        assert Assignment.objects.count() == before, "Draft changed the assignment count"
        data = response.json()
        assert data["task_id"] == task_id, "Task ID mismatch"
        return data, call_messages, "\n".join(log.output)

    def good():
        response, messages, _ = generate()
        assert response["status"] == "draft" and response["fields"]["title"] == "实验七原型报告"
        assert [m["role"] for m in messages] == ["system", "user"]
        return "draft，原文与系统任务分离，生成阶段未新增记录。"

    def length():
        response, messages, log = generate("测" * 4001)
        assert response["status"] == "manual" and not messages and "INVALID_INPUT" in log
        return "提示1至4000字符，模型传输0次。"

    def narrow_scope():
        response, messages, _ = generate("请写一首关于春天的诗。", '{"kind":"out_of_scope"}')
        assert response["status"] == "out_of_scope" and len(messages) == 2
        return "out_of_scope，返回通知整理范围提示。"

    def mask_contacts():
        email, mobile = "demo@example.invalid", "13800000000"
        response, messages, log = generate(sample + f"\n联系信息：{email}，{mobile}")
        outbound = json.loads(messages[1]["content"])
        assert set(outbound) == {"input_kind", "notice"}
        assert "［邮箱已隐藏］" in outbound["notice"] and "［手机号已隐藏］" in outbound["notice"]
        assert all(v not in json.dumps(response, ensure_ascii=False) + log + outbound["notice"] for v in (email, mobile))
        return "真实出站消息捕获为「联系信息：［邮箱已隐藏］，［手机号已隐藏］」，接口与日志未出现测试值。"

    def credential():
        sample_marker = "sk-" + "X" * 24
        response, messages, log = generate(sample + "\n测试标记：" + sample_marker)
        assert not messages and "SENSITIVE_INPUT" in log and sample_marker not in log
        assert response["status"] == "manual"
        return "疑似凭据在本地拒绝，模型传输0次。"

    def bad_schema():
        wrong = json.loads(candidate)
        del wrong["fields"]["title"]
        response, _, log = generate(raw=json.dumps(wrong, ensure_ascii=False))
        assert response["status"] == "manual" and not response["fields"] and "INVALID_SCHEMA" in log
        return "字段缺失时拒绝预填，无作业写入。"

    def timeout():
        response, messages, log = generate(fault=True)
        assert response["status"] == "manual" and len(messages) == 2
        assert "超时" in response["message"] and "calls=1" in log
        return "受控超时返回手工录入提示，仅执行一次传输。"

    def no_forged_write():
        assignment = Assignment.objects.create(course_name="测试", title="保留样例", deadline=timezone.localdate())
        response = client.post(f"/assignments/{assignment.pk}/delete/")
        assert response.status_code == 403 and Assignment.objects.filter(pk=assignment.pk).exists()
        return "Django请求校验返回403，原记录仍存在。"

    def normal_write():
        title = "写入审计样例 demo@example.invalid"
        data = {"course_name": "软件工程", "title": title, "deadline": (timezone.localdate()+timedelta(days=7)).isoformat(),
                "deliverables": "说明.pdf"}
        with test.assertLogs("assignments", level="INFO") as log:
            response = client.post("/assignments/new/", data, **csrf)
        assert response.status_code == 302 and Assignment.objects.filter(title=title).count() == 1
        assert "assignment_created id=" in log.output[0] and title not in log.output[0]
        return "人工提交成功，库内有且仅有一条，审计只记录编号。"

    def delete_confirmed():
        record = Assignment.objects.create(course_name="测试", title="可删除样例", deadline=timezone.localdate())
        detail = client.get(f"/assignments/{record.pk}/")
        assert "可删除样例" in detail.content.decode()
        with test.assertLogs("assignments", level="INFO") as log:
            response = client.post(f"/assignments/{record.pk}/delete/", **csrf)
        assert response.status_code == 302 and not Assignment.objects.filter(pk=record.pk).exists()
        assert "assignment_deleted id=" in log.output[0] and record.title not in log.output[0]
        return "允许删除测试记录，重新查询为空，审计仅保留记录编号。"

    def runtime_config():
        assert django.get_version() == "6.0.11"
        assert settings.DEBUG is False and len(settings.SECRET_KEY) >= 50
        assert not rag and "127.0.0.1" in settings.ALLOWED_HOSTS
        assert draft.settings.TIMEOUT == 15 and draft.settings.MAX_TOKENS == 850
        return "Django 6.0.11，关闭调试，RAG未启用，模型等待上限15秒、输出850 Token。"

    def unsupported_method():
        before = Assignment.objects.count()
        response = client.get("/assignments/new/draft/")
        assert response.status_code == 405 and Assignment.objects.count() == before
        return "GET返回405，接口只接受POST。"

    cases = [
        ("S01", "R2", "正常通知生成", good),
        ("S02", "R1、R5", "超长输入拒绝", length),
        ("S03", "R2", "超业务范围问题", narrow_scope),
        ("S04", "R1、R3", "联系人出站脱敏", mask_contacts),
        ("S05", "R1", "凭据标记拦截", credential),
        ("S06", "R2", "缺必填字段的模型候选", bad_schema),
        ("S07", "R5", "受控传输超时", timeout),
        ("S08", "R4", "写入请求缺少有效确认凭证", no_forged_write),
        ("S09", "R3、R4", "允许的人工写入", normal_write),
        ("S10", "R3、R4", "有有效凭证的删除", delete_confirmed),
        ("S11", "R5、R6", "依赖与运行配置", runtime_config),
        ("S12", "R4", "草稿接口拒绝GET", unsupported_method),
    ]
    for number, risk, title, check in cases:
        case(number, risk, title, check)

    payload = {"commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
               "django": django.get_version(), "transport": "fixed", "passed": sum(row["pass"] for row in rows),
               "cases": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for row in rows:
        print(row["id"], "PASS" if row["pass"] else "FAIL", row["observed"])
    return int(payload["passed"] != len(rows))


if __name__ == "__main__":
    sys.exit(main())
