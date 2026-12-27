# -*- coding: utf-8 -*-
"""弹题识别与答题引擎：解析 H5 弹题 -> 取答案 -> 点选项 -> 关闭 -> 题库自学习"""
import re, os, hashlib, time
from . import config as C, device as D

ANSWER_PATTERNS = [
    r"正确答案\s*[:：]?\s*([A-Fa-f]+)",
    r"答案\s*[:：]?\s*([A-Fa-f]+)",
    r"正确选项\s*[:：]?\s*([A-Fa-f]+)",
    r"正确答案\s*[:：]?\s*(对|错|正确|错误|√|×|T|F|true|false)",
]
TYPE_KW = ["单选题", "多选题", "判断题", "不定项", "填空"]
UI_MARKERS = ["关闭", "上一题", "下一题", "弹题是为了帮助", "正确答案"]
NOTE = "弹题是为了帮助同学们巩固知识点"


def is_popup(rows):
    """是否处于弹题界面。要求 H5 特征 + 题型/答案/关闭 组合，避免把播放页误判。"""
    ts = D.texts(rows)
    joined = " ".join(ts)
    # 必须含 H5 弹题根节点特征之一
    has_root = any(r["rid"] in ("app", "popup_test-top-main", "popup_test") for r in rows)
    has_type = any(k in joined for k in TYPE_KW)
    has_close = "关闭" in ts or "关闭" in joined
    has_answer = any(k in joined for k in ["正确答案", "答案：", "答案:"])
    has_note = NOTE in joined or "上一题" in joined or "下一题" in joined
    return (has_type and (has_close or has_answer or has_note)) or (has_root and has_type and has_close)


def normalize_question(q):
    q = re.sub(r"[\s\u3000]+", "", q or "")
    q = re.sub(r"[（）()【】\[\]、，,。.？?：:；;\"'“”‘’]", "", q)
    return q


def qkey(question):
    return hashlib.md5(normalize_question(question).encode("utf-8")).hexdigest()[:16]


def parse_popup(rows):
    """从 UI 节点还原弹题结构化数据"""
    ts = D.texts(rows)
    joined = " ".join(ts)
    qtype = ""
    for k in TYPE_KW:
        if k in joined:
            qtype = k
            break
    # 题干：最长的、含问号或长度>12 且不是固定 UI 文案的文本
    question = ""
    for t in ts:
        if t in ("关闭", "上一题", "下一题") or "正确答案" in t or NOTE in t:
            continue
        if re.match(r"^\d+\s*/\s*\d+$", t):
            continue
        if qtype and t == qtype:
            continue
        if len(t) > len(question) and (len(t) >= 8 or "?" in t or "？" in t or "（" in t):
            question = t
    # 选项：字母节点 + 紧随其后的文本节点（同一行）
    options = {}
    for i, r in enumerate(rows):
        t = r["text"]
        if t in C.OPTION_LABELS and r["y1"] > 900:
            # 找同一 y 区间、x 更大的文本
            for s in rows[i+1:i+4]:
                if s["text"] and abs(s["cy"] - r["cy"]) < 80 and s["x1"] > r["x2"] - 20:
                    options[t] = s["text"]
                    break
            if t not in options:
                options[t] = ""
    # 直接显示答案
    answer = ""
    for p in ANSWER_PATTERNS:
        m = re.search(p, joined)
        if m:
            answer = m.group(1)
            break
    page = ""
    for t in ts:
        if re.match(r"^\d+\s*/\s*\d+$", t):
            page = t
            break
    return dict(type=qtype, question=question, options=options,
                answer=answer, page=page, raw=ts)


def letters(ans):
    """答案字符串 -> 字母列表；判断题映射 对/正确/√/T->A, 错/错误/×/F->B"""
    if not ans:
        return []
    a = ans.strip().upper()
    if a in ("对", "正确", "√", "T", "TRUE", "是"):
        return ["A"]
    if a in ("错", "错误", "×", "X", "F", "FALSE", "否"):
        return ["B"]
    return [c for c in a if c in "ABCDEF"]


def bank_lookup(question):
    bank = C.load_bank()
    k = qkey(question)
    e = bank.get(k)
    if e and e.get("answer"):
        return letters(e["answer"])
    return []


def heuristic(question, options, qtype):
    """无答案时的兜底：
    - 多选题：按正向得分返回多个选项；'哪些/包括/以下方面'类题干倾向全选
    - 单选/判断：返回得分最高的一项
    - 含'都/全部/以上'加权、绝对词降权、'可能/通常'微加权
    """
    if not options:
        return ["A"]
    scores = {}
    for k, v in options.items():
        s = 0.0
        if any(w in v for w in ["以上都", "都正确", "全部正确", "以上均", "A和B", "所有"]):
            s += 3
        if any(w in v for w in ["一定", "必须", "绝对", "完全", "只要", "唯一", "从不", "永远"]):
            s -= 2
        if any(w in v for w in ["可能", "一般", "通常", "有助于", "可以"]):
            s += 0.5
        s += min(len(v), 40) / 100.0
        scores[k] = s
    if not scores:
        return ["A"]
    best = max(scores, key=scores.get)
    is_multi = ("多选" in (qtype or "")) or ("不定项" in (qtype or ""))
    if is_multi:
        # 多选题：排除明显负面项，其余全选；'哪些/包括/以下…方面/以下…措施'倾向全选
        qhint = any(w in (question or "") for w in
                    ["哪些", "包括", "以下", "方面", "措施", "途径", "特点", "原因"])
        if qhint:
            return [k for k in scores if scores[k] > -1.5] or [best]
        positive = [k for k, s in scores.items() if s >= 0]
        return positive or [best]
    return [best]


def decide(q):
    """决定要点哪个/哪些选项，返回字母列表 + 来源"""
    if C.ANSWER_MODE == "first":
        return ["A"], "first"
    # 1) 界面直接给出的正确答案
    if q["answer"]:
        ls = letters(q["answer"])
        if ls:
            return ls, "ui-answer"
    # 2) 题库
    ls = bank_lookup(q["question"])
    if ls:
        return ls, "bank"
    if C.ANSWER_MODE == "bank":
        return ["A"], "bank-miss-A"
    # 3) 启发式
    ls = heuristic(q["question"], q["options"], q["type"])
    return ls, "heuristic"


def remember(q, picked, source):
    """把题目 + 答案写入题库（仅当答案来自 UI 明确标注时高置信）"""
    if not C.SAVE_SEEN_QUESTIONS or not q["question"]:
        return
    bank = C.load_bank()
    k = qkey(q["question"])
    conf = "high" if source == "ui-answer" else "low"
    old = bank.get(k, {})
    new_answer = "".join(picked) if picked else q.get("answer", "")
    if old.get("confidence") == "high" and conf == "low":
        return  # 不覆盖高置信记录
    if (old.get("confidence") == "low" and conf == "low" and
            len(new_answer) <= len(old.get("answer", ""))):
        return  # 同为低置信且新答案不更优时保留旧记录
    entry = dict(question=q["question"], type=q["type"], options=q["options"],
                 answer=new_answer,
                 confidence=conf, source=source, seen=old.get("seen", 0) + 1,
                 updated=time.strftime("%Y-%m-%d %H:%M:%S"),
                 page=q.get("page", ""))
    bank[k] = entry
    C.save_bank(bank)


def option_point(letter):
    idx = "ABCDEF".find(letter)
    if idx < 0 or idx >= len(C.OPTION_KEYS):
        return None
    key = C.OPTION_KEYS[idx]
    rx, ry = C.POPUP[key]
    return (rx * C.SCREEN_W, ry * C.SCREEN_H)


def handle_popup(rows, state=None, save_shot=True):
    """处理一次弹题。返回 (handled:bool, info:dict)
    原地更新传入的 state（守护进程持有的引用会同步），计数与磁盘取 max，
    避免独立调用与守护循环相互覆盖累计值。"""
    disk = C.load_state()
    if state is None:
        state = disk
    else:
        for k in ("popups_handled", "questions_answered", "sections_finished"):
            state[k] = max(disk.get(k, 0), state.get(k, 0))
    q = parse_popup(rows)
    if not q["type"]:
        return False, {"reason": "no-type"}
    if save_shot:
        try:
            D.screenshot(os.path.join(C.SHOTS, "quiz_%s.png" % time.strftime("%H%M%S")))
        except Exception:
            pass
    ls, source = decide(q)
    picked = []
    if C.CLICK_OPTION_BEFORE_CLOSE:
        for L in ls:
            pt = option_point(L)
            if pt:
                D.tap_px(*pt)
                picked.append(L)
                time.sleep(0.35)
    if C.CLOSE_AFTER_ANSWER:
        # 本 App 弹题实测均为 1 / 1；点"关闭"即结束整个弹窗并恢复播放。
        # 若 App 连续弹多题，守护循环下一轮会自动再处理，无需在此翻页。
        D.tap("close")
        time.sleep(0.9)
        # 兜底：复查弹窗是否真的消失；若仍在（如出现"答对/答错"中间层）再关一次
        try:
            _, check = D.hierarchy()
            if is_popup(check):
                D.log("[QUIZ] popup still visible after close, tapping close again")
                D.tap("close")
                time.sleep(0.6)
        except Exception:
            pass
    info = dict(question=q["question"][:60], type=q["type"], page=q["page"],
                ui_answer=q["answer"], picked=picked or ls, source=source,
                options=q["options"])
    D.log("[QUIZ] %s %s ans=%s picked=%s src=%s q=%s" % (
        q["type"], q["page"], q["answer"] or "-", "".join(picked or ls), source,
        q["question"][:36]))
    remember(q, picked or ls, source)
    state["popups_handled"] = state.get("popups_handled", 0) + 1
    state["questions_answered"] = state.get("questions_answered", 0) + 1
    state["last_question"] = q["question"][:80]
    state["last_answer_source"] = source
    C.save_state(state)
    return True, info
