# -*- coding: utf-8 -*-
"""配置集中管理：所有可调参数 + 持久化题库/状态路径"""
import os, json

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(BASE, "shots")
DATA = os.path.join(BASE, "data")
LOGS = os.path.join(BASE, "logs")
for _d in (SHOTS, DATA, LOGS):
    os.makedirs(_d, exist_ok=True)

# ---- ADB ----
# 查找顺序：仓库内 platform-tools/adb.exe → 环境变量 ZHIDAO_ADB → 系统 PATH 里的 adb
ADB_CANDIDATES = [
    os.path.join(BASE, "platform-tools", "adb.exe"),
    os.environ.get("ZHIDAO_ADB", ""),
    "adb",
]
SERIAL = os.environ.get("ZHIDAO_SERIAL", "")  # 空=自动选第一个 device
PACKAGE = "com.able.wisdomtree"
VIDEO_ACTIVITY = ".course.course.studycourse.activity.StudyCourseVideoActivity"

def find_adb():
    for p in ADB_CANDIDATES:
        if p == "adb":
            continue
        if os.path.isfile(p):
            return p
    return "adb"

ADB = os.environ.get("ZHIDAO_ADB", find_adb())

# ---- 设备屏幕（默认 1440x3168 竖屏；不同机型改这里即可，坐标为比例自动换算）----
SCREEN_W = 1440
SCREEN_H = 3168

# ---- 弹题 H5 坐标（实测 1440x3168，资源id=app / popup_test-top-main）----
# 比例坐标：x,y 均为 0..1，运行时按屏幕尺寸换算，兼容其它分辨率
POPUP = {
    "close":      (1254/1440, 564/3168),
    "type":       (750/1440, 686/3168),
    "question":   (720/1440, 876/3168),
    "option_a":   (720/1440, 1158/3168),
    "option_b":   (720/1440, 1406/3168),
    "option_c":   (720/1440, 1658/3168),
    "option_d":   (720/1440, 1906/3168),
    "answer":     (750/1440, 2090/3168),
    "prev_q":     (498/1440, 2476/3168),
    "next_q":     (942/1440, 2476/3168),
    "page":       (720/1440, 2476/3168),
    "note":       (720/1440, 2652/3168),
}
OPTION_KEYS = ["option_a", "option_b", "option_c", "option_d"]

# ---- 播放页控件（实测）----
PLAYER = {
    "center_play": (720/1440, 557/3168),
    "play_btn":    (70/1440, 894/3168),
    "resume_btn":  (719/1440, 684/3168),
    "back_btn":    (52/1440, 220/3168),
    "time_txt_rid": "ijk_layout_controller_cover_time_txt",
    "title_rid":   "ijk_layout_controller_cover_title",
    "tab_tutorial":(128/1440, 1070/3168),
}

# ---- 循环参数 ----
POLL_INTERVAL = 2.0           # 正常轮询间隔（秒）
POPUP_RECHECK = 0.8           # 弹题出现后的复查间隔
STALL_SECONDS = 45            # 进度停滞多少秒判定卡住
QUIET_SECONDS = 120           # 无任何动态文本变化多少秒才判定静默（控制条会隐藏，靠字幕判活跃）
END_PROGRESS_RATIO = 0.985    # 进度 >= 98.5% 视为本节结束
END_HOLD_SECONDS = 12         # 到结尾后等待自动切下一节的秒数
MAX_STALL_RECOVER = 3         # 同一节最多唤醒次数，超过则尝试切换小节
PAUSE_NODE = "ijk_layout_controller_cover_center_play_btn"  # 存在即暂停态（实测可靠）
PROBE_TAP = (720/1440, 420/3168)  # 视频画面空白处：轻触只显示控制条，不会暂停
DAILY_MAX_HOURS = 12          # 单次运行最长时长（小时），0=不限
LOG_EVERY = 30                # 每 N 次轮询写一次状态摘要

# ---- 答题策略 ----
# auto_answer: 从界面"正确答案：X"读取；题库命中；启发式兜底；最后才猜
ANSWER_MODE = os.environ.get("ZHIDAO_ANSWER_MODE", "auto")  # auto | bank | first
CLICK_OPTION_BEFORE_CLOSE = True   # 先点选项再关闭（更接近真人）
CLOSE_AFTER_ANSWER = True
SAVE_SEEN_QUESTIONS = True         # 把遇到过的题+答案写入题库
BANK_PATH = os.path.join(DATA, "question_bank.json")
STATE_PATH = os.path.join(DATA, "state.json")
RUN_LOG = os.path.join(LOGS, "run.log")

# ---- 关键词 ----
POPUP_MARKERS = ["单选题", "多选题", "判断题", "正确答案", "弹题是为了帮助",
                 "关闭", "上一题", "下一题", "请作答", "请答题"]
OPTION_LABELS = ["A", "B", "C", "D", "E", "F"]
ANSWER_RE = r"正确答案\s*[:：]?\s*([A-F对错误正确]+)"

def load_bank():
    if os.path.isfile(BANK_PATH):
        try:
            return json.load(open(BANK_PATH, "r", encoding="utf-8"))
        except Exception:
            return {}
    return {}

def save_bank(bank):
    tmp = BANK_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(bank, f, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(tmp, BANK_PATH)

def load_state():
    if os.path.isfile(STATE_PATH):
        try:
            return json.load(open(STATE_PATH, "r", encoding="utf-8"))
        except Exception:
            pass
    return {"popups_handled": 0, "questions_answered": 0, "sections_finished": 0,
            "last_title": "", "last_progress": "", "started_at": "", "notes": []}

def save_state(st):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_PATH)
