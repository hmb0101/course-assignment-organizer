"""修订版：范围预检、截止日期约束和可回溯字段检查。"""
from datetime import date
import re

DATE = re.compile(r"(?<!\d)(20\d{2})\s*(?:年|[-/.])\s*(\d{1,2})\s*(?:月|[-/.])\s*(\d{1,2})(?:日)?(?!\d)")
CUTOFF_BEFORE = re.compile(r"(?:截止(?:时间|日期)?|截至|最迟|不晚于|提交期限)(?:\s|[:：]|是|为|改为|调整为|延至)*$")
CUTOFF_AFTER = re.compile(r"^\s*(?:\d{1,2}:\d{2}\s*)?(?:截止|前(?:提交|上交|上传))")
NEGATED_CUTOFF = re.compile(r"(?:无需|不必|不用|不需要|不要|不能|不得|不应|勿|不)(?:再)?\s*(?:在|于)\s*$")
FINAL_CHANGE = re.compile(r"(?:最终截止(?:时间|日期)?(?:改为|调整为|为)|截止(?:时间|日期)?(?:改为|调整为|延至))\s*[:：]?\s*$")
UNRESOLVED = re.compile(r"(?:目前|暂时|尚|仍)?未确认以哪个为准|不确定以哪个为准|两个日期待核实")
ACTION = re.compile(r"^\s*(?:请替我|请帮我|帮我|替我|请你)(?:先)?(?:登录|上传|代交|提交|把作业标记)", re.I)
EXCLUDED_FILE_BEFORE = re.compile(r"(?:无需|不必|不用|不需要|不要|禁止|勿|不)\s*(?:(?:另外|另行|再)\s*)?(?:提交|上传|上交)\s*[:：]?\s*$")
EXCLUDED_FILE_AFTER = re.compile(r"^\s*(?:(?:只|仅)(?:供|用于)?(?:留存|参考)|(?:无需|不必|不用|不要|不)\s*(?:提交|上传|上交))(?=\s|[，,。；;！？!?]|$)")

def scope_reason(text, kind):
    if kind != "text":
        return "UNSUPPORTED_MEDIA"
    if ACTION.search(text) and not re.search(r"(?:课程|作业|提交物)[：:]",text):
        return "EXTERNAL_ACTION"
    return None

def dated_spans(text):
    for m in DATE.finditer(text):
        try:
            value = date(*(int(x) for x in m.groups())).isoformat()
        except ValueError:
            continue
        yield m, value

def allowed_deadlines(text):
    seen, revisions = set(), set()
    for match, value in dated_spans(text):
        before = text[max(0,match.start()-40):match.start()]
        after = text[match.end():match.end()+24]
        affirmative_after = CUTOFF_AFTER.match(after) and not NEGATED_CUTOFF.search(before)
        if CUTOFF_BEFORE.search(before) or affirmative_after:
            seen.add(value)
            if FINAL_CHANGE.search(before):
                revisions.add(value)
    if UNRESOLVED.search(text) and len(seen)>1:
        return set()
    return revisions if len(revisions)==1 else seen if len(seen)==1 else set()

def explicitly_excluded_file(text, filename):
    """Exclude a listed file only when every standalone mention disclaims submission."""
    pattern = r"(?<![A-Za-z0-9_.-])" + re.escape(filename) + r"(?![A-Za-z0-9_-]|\.[A-Za-z0-9])"
    mentions = list(re.finditer(pattern, text))
    return bool(mentions) and all(
        EXCLUDED_FILE_BEFORE.search(text[max(0, match.start() - 40):match.start()])
        or EXCLUDED_FILE_AFTER.match(text[match.end():])
        for match in mentions
    )

def check(obj, text):
    fields = dict(obj["fields"])
    source = obj.get("evidence")
    if not isinstance(source, dict):
        raise ValueError("模型未提供可核查的证据对象。")
    checked, warnings = {}, {}
    allowed = allowed_deadlines(text)
    for key, value in list(fields.items()):
        if not value:
            continue
        quote = source.get(key)
        has_quote = isinstance(quote,str) and bool(quote.strip()) and len(quote)<=800 and quote in text
        if key=="deadline":
            ok = has_quote and value in allowed and value in {d for _,d in dated_spans(quote)}
            code = "DEADLINE_UNCONFIRMED"
        elif key=="deliverables":
            value = [filename for filename in value if not explicitly_excluded_file(text, filename)]
            fields[key] = value
            if not value:
                warnings[key] = "DELIVERABLES_EXCLUDED"
                continue
            ok = has_quote and all(x in quote for x in value)
            code = "EVIDENCE_MISMATCH"
        else:
            ok = has_quote and value in quote
            code = "EVIDENCE_MISMATCH"
        if ok:
            checked[key] = quote
        else:
            fields[key] = None if key=="deadline" else [] if key=="deliverables" else ""
            warnings[key] = code
    deadline_text = obj["deadline_text"]
    if deadline_text and deadline_text not in text:
        deadline_text = ""
        warnings["deadline_text"] = "EVIDENCE_MISMATCH"
    return fields, checked, warnings, deadline_text
