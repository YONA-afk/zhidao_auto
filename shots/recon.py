# -*- coding: utf-8 -*-
"""侦察脚本：导出当前界面文本节点 + OCR 结果"""
import subprocess, sys, os, io, json, re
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
        cx = cy = 0
        x1 = y1 = x2 = y2 = 0
        if len(m) >= 4:
            x1, y1, x2, y2 = map(int, m[:4])
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        rows.append(dict(text=txt, desc=desc, hint=hint, rid=rid,
                         cls=n.get("class", "").split(".")[-1],
                         clickable=n.get("clickable"), checked=n.get("checked"),
                         selected=n.get("selected"), bounds=b, cx=cx, cy=cy,
                         x1=x1, y1=y1, x2=x2, y2=y2))
    return rows

def main():
    shot = os.path.join(OUT, "screen2.png")
    n = cap(shot)
    print("screenshot bytes", n)
    # hierarchy via uiautomator2
    try:
        import uiautomator2 as u2
        os.environ["ADBUTILS_ADB_PATH"] = ADB
        d = u2.connect(SERIAL or None)
        h = d.dump_hierarchy()
        xpath = os.path.join(OUT, "hierarchy.xml")
        open(xpath, "w", encoding="utf-8").write(h)
        rows = nodes_from_xml(xpath)
        with io.open(os.path.join(OUT, "nodes.txt"), "w", encoding="utf-8") as f:
            f.write("=== UI TEXT NODES (%d with text/desc/hint) ===\n" % sum(1 for r in rows if r["text"] or r["desc"] or r["hint"]))
            for r in rows:
                if r["text"] or r["desc"] or r["hint"]:
                    f.write("[%4d,%4d] click=%-5s rid=%-55s cls=%-18s | %s %s %s\n" % (
                        r["cx"], r["cy"], r["clickable"], r["rid"], r["cls"],
                        r["text"], r["desc"], r["hint"]))
            f.write("\n=== CLICKABLE NODES (%d) ===\n" % sum(1 for r in rows if r["clickable"] == "true"))
            for r in rows:
                if r["clickable"] == "true":
                    f.write("[%4d,%4d] rid=%-55s cls=%-18s bounds=%s | %s %s\n" % (
                        r["cx"], r["cy"], r["rid"], r["cls"], r["bounds"], r["text"], r["desc"]))
            f.write("\n=== ALL NODES WITH BOUNDS (tree order) ===\n")
            for r in rows:
                f.write("%-20s %-55s click=%-5s [%d,%d][%d,%d] text=%s desc=%s\n" % (
                    r["cls"], r["rid"], r["clickable"], r["x1"], r["y1"], r["x2"], r["y2"],
                    r["text"][:60], r["desc"][:60]))
            f.write("\n=== APP ===\n")
            try:
                f.write(json.dumps(d.app_current(), ensure_ascii=False) + "\n")
            except Exception as e:
                f.write("app_current err %s\n" % e)
    except Exception as e:
        print("hierarchy ERR", type(e).__name__, str(e)[:400])

    # OCR
    try:
        from rapidocr_onnxruntime import RapidOCR
        import cv2, numpy as np
        engine = RapidOCR()
        img = cv2.imdecode(np.fromfile(shot, dtype=np.uint8), cv2.IMREAD_COLOR)
        res, _ = engine(img)
        with io.open(os.path.join(OUT, "ocr.txt"), "w", encoding="utf-8") as f:
            f.write("=== OCR (%d boxes, img=%s) ===\n" % (len(res or []), str(img.shape)))
            for item in (res or []):
                if len(item) >= 3:
                    box, text, score = item[0], item[1], item[2]
                else:
                    box, text, score = item[0], item[1], 0.0
                try:
                    sc = float(score)
                except (TypeError, ValueError):
                    sc = 0.0
                xs = [float(p[0]) for p in box]; ys = [float(p[1]) for p in box]
                cx, cy = int(sum(xs) / len(xs)), int(sum(ys) / len(ys))
                f.write("[%4d,%4d] %.2f  %s\n" % (cx, cy, sc, str(text)))
        print("ocr boxes", len(res or []))
    except Exception as e:
        print("OCR ERR", type(e).__name__, str(e)[:400])
        import traceback; traceback.print_exc()

if __name__ == "__main__":
    main()
