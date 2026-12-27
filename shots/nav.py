# -*- coding: utf-8 -*-
"""导航动作 + 侦察：nav.py <x> <y> [label] 或 nav.py back / home"""
import subprocess, sys, os, io, json, re, time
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

def adb(*args, timeout=30):
    p = subprocess.run([ADB, *ADB_ARGS, *args], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=timeout)
    return p.stdout, p.stderr, p.returncode

def cap(path):
    out, err, rc = adb("exec-out", "screencap", "-p", timeout=30)
    open(path, "wb").write(out)
    return len(out)

def nodes_from_xml(path):
    root = ET.parse(path).getroot()
    rows = []
    for n in root.iter("node"):
        txt = (n.get("text") or "").strip()
        desc = (n.get("content-desc") or "").strip()
        hint = (n.get("hint") or "").strip()
        rid = n.get("resource-id", "")
        b = n.get("bounds") or ""
        m = re.findall(r"\d+", b)
        cx = cy = 0; x1 = y1 = x2 = y2 = 0
        if len(m) >= 4:
            x1, y1, x2, y2 = map(int, m[:4]); cx, cy = (x1+x2)//2, (y1+y2)//2
        rows.append(dict(text=txt, desc=desc, hint=hint, rid=rid,
                         cls=n.get("class","").split(".")[-1],
                         clickable=n.get("clickable"), checked=n.get("checked"),
                         selected=n.get("selected"), bounds=b, cx=cx, cy=cy,
                         x1=x1, y1=y1, x2=x2, y2=y2))
    return rows

def recon(label):
    shot = os.path.join(OUT, "screen_%s.png" % label)
    cap(shot)
    d = u2.connect(SERIAL or None)
    h = d.dump_hierarchy()
    xpath = os.path.join(OUT, "hier_%s.xml" % label)
    open(xpath, "w", encoding="utf-8").write(h)
    rows = nodes_from_xml(xpath)
    with io.open(os.path.join(OUT, "recon_%s.txt" % label), "w", encoding="utf-8") as f:
        f.write("=== %s | %s ===\n" % (label, time.strftime("%H:%M:%S")))
        try: f.write("APP " + json.dumps(d.app_current(), ensure_ascii=False) + "\n")
        except Exception as e: f.write("app err %s\n" % e)
        f.write("\n=== TEXT NODES ===\n")
        for r in rows:
            if r["text"] or r["desc"] or r["hint"]:
                f.write("[%4d,%4d] click=%-5s rid=%-52s cls=%-16s | %s %s %s\n" % (
                    r["cx"], r["cy"], r["clickable"], r["rid"].replace("com.able.wisdomtree:id/",""), r["cls"],
                    r["text"], r["desc"], r["hint"]))
        f.write("\n=== CLICKABLE ===\n")
        for r in rows:
            if r["clickable"] == "true":
                f.write("[%4d,%4d] %-52s %-16s %s | %s %s\n" % (
                    r["cx"], r["cy"], r["rid"].replace("com.able.wisdomtree:id/",""), r["cls"],
                    r["bounds"], r["text"], r["desc"]))
    # OCR
    try:
        from rapidocr_onnxruntime import RapidOCR
        import cv2, numpy as np
        engine = RapidOCR()
        img = cv2.imdecode(np.fromfile(shot, dtype=np.uint8), cv2.IMREAD_COLOR)
        res, _ = engine(img)
        with io.open(os.path.join(OUT, "ocr_%s.txt" % label), "w", encoding="utf-8") as f:
            for item in (res or []):
                box, text, score = (item[0], item[1], item[2]) if len(item)>=3 else (item[0], item[1], 0)
                try: sc = float(score)
                except: sc = 0.0
                xs=[float(p[0]) for p in box]; ys=[float(p[1]) for p in box]
                f.write("[%4d,%4d] %.2f  %s\n" % (int(sum(xs)/len(xs)), int(sum(ys)/len(ys)), sc, str(text)))
    except Exception as e:
        print("ocr err", e)
    print("recon done:", label, "nodes", len(rows))

def main():
    label = sys.argv[3] if len(sys.argv) > 3 else time.strftime("t%H%M%S")
    arg = sys.argv[1]
    d = u2.connect(SERIAL or None)
    if arg == "back":
        adb("shell", "input", "keyevent", "4")
    elif arg == "home":
        adb("shell", "input", "keyevent", "3")
    elif arg == "swipe":
        x1,y1,x2,y2 = map(int, sys.argv[2].split(","))
        adb("shell", "input", "swipe", str(x1),str(y1),str(x2),str(y2), "600")
    elif arg == "none":
        pass
    else:
        x, y = int(arg), int(sys.argv[2])
        adb("shell", "input", "tap", str(x), str(y))
    time.sleep(2.0)
    recon(label)

if __name__ == "__main__":
    main()
