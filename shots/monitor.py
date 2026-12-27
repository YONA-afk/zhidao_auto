# -*- coding: utf-8 -*-
"""连续采样守护：捕获界面变化、播放进度、弹题界面真实结构。
运行: python monitor.py [seconds]
输出: shots/monitor_timeline.txt (时间轴), shots/popup_*.xml/.png/.txt (疑似弹题快照)
"""
import subprocess, sys, os, io, re, time, hashlib, json
import xml.etree.ElementTree as ET

ADB = os.environ.get("ZHIDAO_ADB") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "platform-tools", "adb.exe")
OUT = os.path.dirname(os.path.abspath(__file__))
SERIAL = os.environ.get("ZHIDAO_SERIAL", "")   # 空=自动取第一台 device
if not SERIAL:
    try:
        _o = subprocess.run([ADB, "devices"], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=15).stdout.decode("utf-8", "ignore")
        _d = [l.split()[0] for l in _o.splitlines()[1:] if l.strip().endswith("device")]
        SERIAL = _d[0] if _d else ""
    except Exception:
        SERIAL = ""
ADB_ARGS = (["-s", SERIAL] if SERIAL else [])
os.environ["ADBUTILS_ADB_PATH"] = ADB
import uiautomator2 as u2

DURATION = int(sys.argv[1]) if len(sys.argv) > 1 else 480

POPUP_KW = ["题", "选择", "正确答案", "确定", "提交", "继续播放", "继续学习",
            "请作答", "作答", "回答", "答对", "答错", "知道了", "关闭", "单选",
            "多选", "判断", "再看", "重播", "本题", "选项", "以下", "哪项",
            "下列说法正确的是", "弹题", "答完", "恭喜", "返回视频", "点击"]
OPTION_KW = ["A.", "B.", "C.", "D.", "A、", "B、", "C、", "D、", "对", "错", "正确", "错误"]

def adb(*args, timeout=30):
    try:
        p = subprocess.run([ADB, *ADB_ARGS, *args], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout)
        return p.stdout, p.returncode
    except Exception:
        return b"", -1

def parse(h):
    try:
        root = ET.fromstring(h.encode("utf-8") if isinstance(h, str) else h)
    except Exception:
        return []
    rows = []
    for n in root.iter("node"):
        b = n.get("bounds") or ""
        m = re.findall(r"\d+", b)
        x1=y1=x2=y2=cx=cy=0
        if len(m) >= 4:
            x1,y1,x2,y2 = map(int, m[:4]); cx,cy = (x1+x2)//2,(y1+y2)//2
        rows.append(dict(
            text=(n.get("text") or "").strip(),
            desc=(n.get("content-desc") or "").strip(),
            rid=(n.get("resource-id") or "").replace("com.able.wisdomtree:id/",""),
            cls=(n.get("class") or "").split(".")[-1],
            clickable=n.get("clickable")=="true",
            checked=n.get("checked")=="true",
            bounds=b, cx=cx, cy=cy, x1=x1,y1=y1,x2=x2,y2=y2))
    return rows

def sig(rows):
    # 文本+资源id签名，忽略系统状态栏
    parts = []
    for r in rows:
        if r["rid"].startswith("com.android") or "systemui" in r["rid"]: continue
        if r["text"] or r["desc"]:
            parts.append("%s|%s|%s" % (r["rid"], r["text"], r["desc"]))
    return hashlib.md5("\n".join(parts).encode("utf-8")).hexdigest()

def is_popup(rows):
    texts = [r["text"] for r in rows if r["text"]]
    joined = " ".join(texts)
    score = sum(1 for k in POPUP_KW if k in joined)
    has_option = sum(1 for t in texts if any(t.strip().startswith(o) for o in OPTION_KW[:8]))
    # 弹题特征：出现"题/作答/选择" 等 + 有可点击的确定/提交/继续
    click_txt = [r["text"] for r in rows if r["clickable"] and r["text"]]
    action = any(any(k in t for k in ["确定","提交","继续","关闭","知道","下一题","回答"]) for t in click_txt)
    return score >= 2 or (score >= 1 and action) or has_option >= 2

def dump_popup(label, h, rows):
    xpath = os.path.join(OUT, "popup_%s.xml" % label)
    open(xpath, "w", encoding="utf-8").write(h)
    # screenshot
    out,_ = adb("exec-out","screencap","-p",timeout=30)
    open(os.path.join(OUT,"popup_%s.png"%label),"wb").write(out)
    with io.open(os.path.join(OUT,"popup_%s.txt"%label),"w",encoding="utf-8") as f:
        f.write("=== POPUP %s ===\n"%label)
        for r in rows:
            if r["text"] or r["desc"] or r["clickable"]:
                f.write("[%4d,%4d] click=%-5s chk=%-5s rid=%-40s cls=%-16s %s | %s %s\n"%(
                    r["cx"],r["cy"],r["clickable"],r["checked"],r["rid"],r["cls"],
                    r["bounds"],r["text"],r["desc"]))
    # OCR
    try:
        from rapidocr_onnxruntime import RapidOCR
        import cv2, numpy as np
        eng = RapidOCR()
        img = cv2.imdecode(np.fromfile(os.path.join(OUT,"popup_%s.png"%label),dtype=np.uint8),cv2.IMREAD_COLOR)
        res,_ = eng(img)
        with io.open(os.path.join(OUT,"popup_%s_ocr.txt"%label),"w",encoding="utf-8") as f:
            for it in (res or []):
                box,txt,sc = (it[0],it[1],it[2]) if len(it)>=3 else (it[0],it[1],0)
                try: sc=float(sc)
                except: sc=0.0
                xs=[float(p[0]) for p in box]; ys=[float(p[1]) for p in box]
                f.write("[%4d,%4d] %.2f  %s\n"%(int(sum(xs)/len(xs)),int(sum(ys)/len(ys)),sc,str(txt)))
    except Exception as e:
        pass

def main():
    d = u2.connect(SERIAL or None)
    tl = io.open(os.path.join(OUT,"monitor_timeline.txt"),"w",encoding="utf-8",buffering=1)
    tl.write("=== MONITOR start %s duration=%ds ===\n"%(time.strftime("%H:%M:%S"),DURATION))
    t0 = time.time()
    last_sig = None
    last_progress = None
    popup_count = 0
    iter_n = 0
    while time.time()-t0 < DURATION:
        iter_n += 1
        ts = time.strftime("%H:%M:%S")
        try:
            h = d.dump_hierarchy()
        except Exception as e:
            tl.write("%s ERR dump %s\n"%(ts,str(e)[:120]))
            time.sleep(2); continue
        rows = parse(h)
        s = sig(rows)
        # progress
        prog = ""
        for r in rows:
            if "time_txt" in r["rid"] or "cover_time" in r["rid"]:
                prog = r["text"]
        title = ""
        for r in rows:
            if "cover_title" in r["rid"]: title = r["text"]
        changed = s != last_sig
        pop = is_popup(rows)
        tl.write("%s #%03d sig=%s prog=%-14s title=%-16s changed=%s popup=%s\n"%(
            ts,iter_n,s[:8],prog,title[:16],changed,pop))
        if changed:
            # 保存变化摘要
            with io.open(os.path.join(OUT,"change_%03d.txt"%iter_n),"w",encoding="utf-8") as f:
                f.write("=== change #%03d %s sig=%s ===\n"%(iter_n,ts,s[:8]))
                for r in rows:
                    if r["text"] or r["desc"]:
                        f.write("[%4d,%4d] click=%-5s rid=%-40s | %s %s\n"%(
                            r["cx"],r["cy"],r["clickable"],r["rid"],r["text"],r["desc"]))
            last_sig = s
        if pop:
            popup_count += 1
            label = "%s_%02d"%(time.strftime("%H%M%S"),popup_count)
            dump_popup(label,h,rows)
            tl.write("%s   >>> POPUP SAVED %s (kw-score) <<<\n"%(ts,label))
        time.sleep(2.5)
    tl.write("=== MONITOR end %s iters=%d popups=%d ===\n"%(time.strftime("%H:%M:%S"),iter_n,popup_count))
    tl.close()
    print("monitor done iters",iter_n,"popups",popup_count)

if __name__ == "__main__":
    main()
