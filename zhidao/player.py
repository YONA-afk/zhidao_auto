# -*- coding: utf-8 -*-
"""视频守护与状态机：弹题处理、进度停滞检测、自动连播、掉线恢复"""
import time, re, os, hashlib
from . import config as C, device as D, quiz as Q

# 播放页固定文案（不参与"动态文本"判定）
STATIC_TEXTS = {
    "教程", "见面课", "课程提醒", "问答", "资料", "缓存",
    "以上内容仅代表创作者个人学术观点，不代表本平台立场。学生互动画面，仅作教学分享，如有侵权，敬请联系删除。",
    "弹题是为了帮助同学们巩固知识点，不会影响到大家作业和考试的成绩。",
    "关闭", "上一题", "下一题", "单选题", "多选题", "判断题",
}


def dynamic_signature(rows):
    """判活跃的签名：动态字幕 + 进度文本 + SeekBar 数值 + 标题。
    控制条隐藏时靠字幕，显示时靠进度，二者任一变化都算视频在走。"""
    parts = []
    for r in rows:
        t = r["text"].strip()
        rid = r["rid"]
        # 播放器进度 / SeekBar 数值 / 视频标题：一律纳入（最可靠的活跃信号）
        if any(k in rid for k in ["cover_time", "cover_seek_bar", "cover_title",
                                  "subtitle_cover"]):
            if t:
                parts.append(rid.split("/")[-1] + "=" + t)
            continue
        if not t or t in STATIC_TEXTS:
            continue
        if "systemui" in rid or r["pkg"] == "com.android.systemui":
            continue
        if any(k in t for k in ["时长 ", "以上内容仅代表", "弹题是为了"]):
            continue
        if re.match(r"^\d+\.\d+", t) or re.match(r"^第[一二三四五六七八九十]+章", t):
            continue  # 章节目录
        if re.match(r"^\d+\s*/\s*\d+$", t):
            continue
        if len(t) > 80:
            continue  # 长文案/免责声明
        parts.append(t)
    # 去重保序
    seen = set(); uniq = []
    for p in parts:
        if p not in seen:
            seen.add(p); uniq.append(p)
    return hashlib.md5("\n".join(uniq).encode("utf-8")).hexdigest()[:12], uniq


def is_paused(rows):
    """实测依据（hier_course_detail.xml vs hier_resume.xml）：
    center_play_btn 节点始终存在，区别在 selected 属性：
      selected=false -> 暂停/未播放
      selected=true  -> 正在播放
    同时 cover_play_btn 也带同向 selected，作为交叉验证。
    节点完全不存在（弹题覆盖/控制条隐藏）时返回 None，表示'未知'。
    """
    votes = []
    for r in rows:
        if C.PAUSE_NODE in r["rid"] or "ijk_layout_controller_cover_play_btn" in r["rid"]:
            votes.append(r.get("selected", False))
    if not votes:
        return None
    # 任一播放器按钮 selected=true 即视为正在播放
    return not any(votes)


def parse_time(t):
    """'11:54/14:12' -> (714, 852, 0.839)"""
    if not t or "/" not in t:
        return None
    def sec(s):
        parts = s.strip().split(":")
        try:
            if len(parts) == 2:
                return int(parts[0]) * 60 + int(parts[1])
            if len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        except Exception:
            return 0
        return 0
    a, b = t.split("/", 1)
    cur, total = sec(a), sec(b)
    if total <= 0:
        return None
    return cur, total, cur / total


def snapshot():
    """一次观测，返回结构化状态"""
    h, rows = D.hierarchy()
    ts = D.texts(rows)
    joined = " ".join(ts)
    prog = ""
    title = ""
    subtitle = ""
    for r in rows:
        rid = r["rid"]
        if C.PLAYER["time_txt_rid"] in rid:
            prog = r["text"]
        if C.PLAYER["title_rid"] in rid:
            title = r["text"]
        if "subtitle_cover_content" in rid:
            subtitle = r["text"]
    dsig, dtexts = dynamic_signature(rows)
    return dict(rows=rows, texts=ts, joined=joined, prog=prog,
                title=title, subtitle=subtitle,
                dsig=dsig, dtexts=dtexts, paused=is_paused(rows),
                popup=Q.is_popup(rows), hierarchy=h)


class Guard:
    def __init__(self, state=None):
        self.state = state or C.load_state()
        self.last_progress = ""
        self.last_progress_change = time.time()
        self.last_subtitle = ""
        self.last_dsig = ""
        self.last_dynamic_change = time.time()
        self.last_activity = time.time()
        self.stall_recovers = 0
        self.last_title = ""
        self.iterations = 0
        self.started = time.time()
        self.section_start = time.time()
        self.popup_since = None
        self.last_popup_sig = None
        self.away_confirm = 0

    def note(self, msg):
        D.log("[GUARD] " + msg)
        notes = self.state.setdefault("notes", [])
        notes.append("%s %s" % (time.strftime("%H:%M:%S"), msg))
        self.state["notes"] = notes[-200:]

    def observe(self, s):
        """更新活动计时；返回是否发生'状态变化'"""
        now = time.time()
        changed = False
        if s["prog"] and s["prog"] != self.last_progress:
            self.last_progress = s["prog"]
            self.last_progress_change = now
            self.last_activity = now
            changed = True
            self.state["last_progress"] = s["prog"]
        if s["subtitle"] and s["subtitle"] != self.last_subtitle:
            self.last_subtitle = s["subtitle"]
            self.last_activity = now
            changed = True
        # 动态文本（字幕等）变化 = 视频在播，控制条隐藏时也有效
        if s["dsig"] and s["dsig"] != self.last_dsig:
            self.last_dsig = s["dsig"]
            self.last_dynamic_change = now
            self.last_activity = now
            changed = True
        if s["title"] and s["title"] != self.last_title:
            if self.last_title:
                self.note("section switched: %s -> %s (after %.0fs)" % (
                    self.last_title[:20], s["title"][:20], now - self.section_start))
                self.state["sections_finished"] = self.state.get("sections_finished", 0) + 1
                self.stall_recovers = 0
                self.section_start = now
                C.save_state(self.state)
            self.last_title = s["title"]
            self.state["last_title"] = s["title"]
            self.last_activity = now
            changed = True
        return changed

    def handle(self, s):
        """处理一次观测；返回 sleep 秒数"""
        self.iterations += 1
        now = time.time()

        # 0) 明确解析到"别的包名"才拉回；解析不到(unknown)视为正常，避免误打断播放
        if D.definitely_away():
            self.away_confirm += 1
            if self.away_confirm >= 3:   # 连续 3 次确认，避免瞬时切换误判
                pkg = D.app_current()[0]
                if self.away_confirm == 3:   # 去重：连续离开期间只记一次
                    self.note("left app (pkg=%s), trying to return" % pkg)
                D.sh(["shell", "monkey", "-p", C.PACKAGE, "-c",
                      "android.intent.category.LAUNCHER", "1"], timeout=20)
                time.sleep(3)
                return C.POLL_INTERVAL
        else:
            self.away_confirm = 0

        # 1) 弹题优先
        if s["popup"]:
            if self.popup_since is None:
                self.popup_since = now
                self.note("popup detected")
            try:
                ok, info = Q.handle_popup(s["rows"], self.state,
                                          save_shot=(self.iterations % 10 == 1))
                self.last_activity = now
                self.note("popup handled ok=%s src=%s picked=%s" % (
                    ok, info.get("source"), "".join(info.get("picked", []))))
            except Exception as e:
                self.note("popup handle ERR %s" % str(e)[:120])
                # 兜底：直接点关闭
                D.tap("close")
            self.popup_since = None
            return C.POPUP_RECHECK

        # 2) 续播浮层（"上次学到" / 中心播放按钮）
        if "上次学到" in s["joined"] or "continue_study_btn" in s["hierarchy"]:
            # 有续播按钮时点它；否则点中心播放
            rows = s["rows"]
            rb = D.find(rows, rid="continue_study_btn")
            if rb:
                D.tap_px(rb[0]["cx"], rb[0]["cy"])
                self.note("tapped continue_study_btn")
            else:
                D.tap("center_play")
                self.note("tapped center_play (resume overlay)")
            self.last_activity = now
            return 1.5

        # 3) 常规播放：更新活动状态
        changed = self.observe(s)

        # 3a) 明确暂停态（播放器按钮 selected=false）-> 点中心播放恢复
        # paused=None 表示控制条隐藏/弹题覆盖，绝不盲点，避免把播放中的视频点暂停
        if s["paused"] is True:
            self.note("paused detected (play btn selected=false), tapping play")
            D.tap("center_play")
            self.last_activity = now
            self.last_dynamic_change = now
            return 1.5

        # 3b) 进度条可见但长时间不前进 -> 先只轻触画面唤出控制条，确认暂停再点
        pt = parse_time(s["prog"])
        if pt and pt[2] < C.END_PROGRESS_RATIO:
            idle = now - self.last_progress_change
            if idle > C.STALL_SECONDS:
                self.note("progress stalled %.0fs (prog=%s), probing control bar" % (
                    idle, s["prog"]))
                # 关键点：视频画面空白处轻触只显示控制条，不会暂停（实测安全）
                D.tap(C.PROBE_TAP)
                self.last_progress_change = now
                self.last_activity = now
                return 1.2  # 下一轮由 3a 依据 center_play_btn 判定

        # 3c) 动态文本（字幕）长时间完全不变 -> 才认为真静默
        quiet = now - self.last_dynamic_change
        if quiet > C.QUIET_SECONDS:
            self.stall_recovers += 1
            self.note("quiet %.0fs (no subtitle/progress change), recover #%d" % (
                quiet, self.stall_recovers))
            D.wake()
            D.tap(C.PROBE_TAP)   # 唤出控制条，不直接点播放键
            self.last_activity = now
            self.last_dynamic_change = now
            if self.stall_recovers >= C.MAX_STALL_RECOVER:
                self.note("recovers exhausted; center-play once")
                D.tap("center_play")
                self.stall_recovers = 0
            return 2.0

        # 4) 定期心跳日志
        if self.iterations % C.LOG_EVERY == 0:
            D.log("[HB] iter=%d title=%s prog=%s dyn=%s paused=%s popup=%d ans=%d sec=%d uptime=%.0fm" % (
                self.iterations, (s["title"] or "-")[:18], s["prog"] or "-",
                s["dsig"], s["paused"],
                self.state.get("popups_handled", 0),
                self.state.get("questions_answered", 0),
                self.state.get("sections_finished", 0),
                (now - self.started) / 60))
            C.save_state(self.state)

        return C.POLL_INTERVAL


def run(duration_hours=None, stop_flag=lambda: False):
    """主循环入口"""
    hours = duration_hours if duration_hours is not None else C.DAILY_MAX_HOURS
    deadline = time.time() + hours * 3600 if hours else None
    D.log("=== GUARD START hours=%s serial=%s ===" % (hours, D.SERIAL))
    g = Guard()
    g.state["started_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    C.save_state(g.state)
    while True:
        if stop_flag():
            D.log("=== GUARD STOP (flag) ===")
            break
        if deadline and time.time() > deadline:
            D.log("=== GUARD STOP (duration %.1fh reached) ===" % hours)
            break
        try:
            s = snapshot()
            nap = g.handle(s)
        except KeyboardInterrupt:
            D.log("=== GUARD STOP (KeyboardInterrupt) ===")
            break
        except Exception as e:
            D.log("[GUARD] loop ERR %s: %s" % (type(e).__name__, str(e)[:200]))
            nap = C.POLL_INTERVAL * 2
        time.sleep(nap)
    C.save_state(g.state)
    D.log("=== GUARD END popups=%d ans=%d sections=%d ===" % (
        g.state.get("popups_handled", 0), g.state.get("questions_answered", 0),
        g.state.get("sections_finished", 0)))
    return g.state
