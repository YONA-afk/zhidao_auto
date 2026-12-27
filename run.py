# -*- coding: utf-8 -*-
"""知到自动刷课 · 一键入口

用法:
  python run.py                 # 正常启动（自动连设备、等 App、开始守护）
  python run.py --hours 8       # 运行 8 小时后自动停
  python run.py --wait          # 等设备/等进入播放页，再开始（拔线后插回也能接管）
  python run.py --selftest      # 离线自检（不碰手机，验证解析/答题逻辑）
  python run.py --status        # 只看当前状态
"""
import sys, os, time, argparse

# Windows 控制台 UTF-8
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from zhidao import config as C, device as D, quiz as Q, player as P


def status():
    D.connect(reset_server=False)
    h, rows = D.hierarchy()
    s = P.snapshot()
    D.log("pkg=%s act=%s in_app=%s in_video=%s" % (
        D.app_current()[0], D.app_current()[1], D.in_app(), D.in_video()))
    D.log("title=%s prog=%s popup=%s" % (s["title"], s["prog"], s["popup"]))
    print("--- visible texts ---")
    for t in s["texts"][:60]:
        print("  ", t)
    st = C.load_state()
    print("--- state ---")
    for k, v in st.items():
        if k != "notes":
            print("  %s = %s" % (k, v))
    print("  bank entries =", len(C.load_bank()))


def selftest():
    """用真实捕获的弹题 XML 做离线验证"""
    import glob
    print("=== SELFTEST (offline) ===")
    files = sorted(glob.glob(os.path.join(C.SHOTS, "popup_*.xml")))
    if not files:
        print("no popup_*.xml fixtures found in", C.SHOTS)
        return
    f = files[0]
    with open(f, "r", encoding="utf-8") as fh:
        h = fh.read()
    rows = D.parse_hierarchy(h)
    print("fixture:", os.path.basename(f), "nodes:", len(rows))
    print("is_popup:", Q.is_popup(rows))
    q = Q.parse_popup(rows)
    print("type:", q["type"])
    print("question:", q["question"])
    print("options:", q["options"])
    print("ui answer:", q["answer"], "page:", q["page"])
    ls, src = Q.decide(q)
    print("decide:", ls, "source:", src)
    for L in ls:
        print("  option point", L, Q.option_point(L))
    print("parse_time 11:54/14:12 ->", P.parse_time("11:54/14:12"))
    print("parse_time 00:00/09:45 ->", P.parse_time("00:00/09:45"))

    # 播放态/暂停态/弹题态 三态检测回归
    fixtures = {
        "paused":   ("hier_course_detail.xml", False, True),   # selected=false
        "playing":  ("hier_resume.xml", False, False),          # selected=true
        "popup":    ("popup_173336_01.xml", True, None),        # 单选题，弹题覆盖
        "judge":    ("hier_judge_popup.xml", True, None),       # 判断题，无答案标注
        "selftest": ("hier_playing.xml", False, True),          # 等待续播浮层
    }
    all_ok = True
    for name, (fn, exp_popup, exp_paused) in fixtures.items():
        fp = os.path.join(C.SHOTS, fn)
        if not os.path.isfile(fp):
            continue
        with open(fp, "r", encoding="utf-8") as fh:
            rr = D.parse_hierarchy(fh.read())
        sig, dt = P.dynamic_signature(rr)
        pop, paused = Q.is_popup(rr), P.is_paused(rr)
        ok = (pop == exp_popup and paused == exp_paused)
        all_ok &= ok
        print("%-9s is_popup=%-5s paused=%-5s dsig=%s %s expect(popup=%s,paused=%s)" % (
            name, pop, paused, sig, "OK" if ok else "FAIL", exp_popup, exp_paused))
    # 判断题解析回归
    jf = os.path.join(C.SHOTS, "hier_judge_popup.xml")
    if os.path.isfile(jf):
        with open(jf, "r", encoding="utf-8") as fh:
            jr = D.parse_hierarchy(fh.read())
        jq = Q.parse_popup(jr)
        jl, js = Q.decide(jq)
        jok = jq["type"] == "判断题" and jq["answer"] == "" and set(jq["options"]) == {"A", "B"}
        all_ok &= jok
        print("judge-parse type=%s options=%s ui_answer=%r decide=%s/%s %s" % (
            jq["type"], jq["options"], jq["answer"], jl, js, "OK" if jok else "FAIL"))
    print("=== SELFTEST %s ===" % ("PASS" if all_ok else "FAIL"))


def wait_ready(timeout=0, quiet=False):
    """等设备出现、App 在前台、且已进入播放页"""
    t0 = time.time()
    last = ""
    while True:
        try:
            ds = D.devices()
            ok = any(st == "device" for _, st in ds)
            if not ok:
                msg = "等待设备：请用数据线连接手机，并开启 USB 调试（adb devices 需显示 device）"
                if msg != last:
                    D.log(msg); last = msg
                if timeout and time.time() - t0 > timeout:
                    return False
                time.sleep(3)
                continue
            if D.SERIAL is None:
                D.connect()
            pkg, act = D.app_current()
            if pkg != C.PACKAGE:
                msg = "等待知到：请在手机上打开课程视频（当前 %s）" % (pkg or "未知/桌面")
                if msg != last:
                    D.log(msg); last = msg
                if timeout and time.time() - t0 > timeout:
                    return False
                time.sleep(3)
                continue
            # 已在 App：检查是否播放页，不是就只警告不强行跳（由用户/连播自然进入）
            s = P.snapshot()
            D.log("就绪：已进入播放页 pkg=%s act=%s 章节=%s 进度=%s 弹题=%s" % (
                pkg, act, s["title"] or "-", s["prog"] or "-", s["popup"]))
            return True
        except Exception as e:
            D.log("wait_ready err %s" % str(e)[:150])
            try:
                D.connect()
            except Exception:
                pass
            if timeout and time.time() - t0 > timeout:
                return False
            time.sleep(3)


def main():
    ap = argparse.ArgumentParser(description="知到(智慧树)手机端自动刷课")
    ap.add_argument("--hours", type=float, default=None, help="运行时长（小时），默认取 config")
    ap.add_argument("--wait", action="store_true", help="等设备/App 就绪后再开始")
    ap.add_argument("--wait-timeout", type=float, default=0, help="等待超时秒数，0=永久")
    ap.add_argument("--serial", default=None, help="指定 adb serial")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--once", action="store_true", help="只跑一次观测（调试）")
    args = ap.parse_args()

    if args.selftest:
        selftest(); return
    if args.serial:
        C.SERIAL = args.serial

    D.connect(prefer=args.serial, reset_server=not (args.status or args.once))
    if args.status:
        status(); return
    if args.once:
        s = P.snapshot()
        D.log("popup=%s prog=%s title=%s" % (s["popup"], s["prog"], s["title"]))
        if s["popup"]:
            q = Q.parse_popup(s["rows"])
            D.log("Q=%s ans=%s" % (q["question"][:40], q["answer"]))
        return

    if args.wait:
        if not wait_ready(args.wait_timeout):
            D.log("wait timeout, exit")
            return

    # 开始前先处理可能已经挂着的弹题
    try:
        s = P.snapshot()
        if s["popup"]:
            D.log("pre-existing popup, handling now")
            Q.handle_popup(s["rows"], C.load_state())
    except Exception as e:
        D.log("pre-check err %s" % str(e)[:150])

    P.run(duration_hours=args.hours)


if __name__ == "__main__":
    main()
