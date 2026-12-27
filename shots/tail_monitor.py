# -*- coding: utf-8 -*-
"""观察视频播到结尾后的行为：是否自动下一节 / 弹题 / 停住"""
import subprocess, os, io, time, re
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

def main():
    d = u2.connect(SERIAL or None)
    f = io.open(os.path.join(OUT,"tail_timeline.txt"),"w",encoding="utf-8",buffering=1)
    t0=time.time(); i=0
    while time.time()-t0 < 210:
        i+=1
        ts=time.strftime("%H:%M:%S")
        try: h=d.dump_hierarchy()
        except Exception as e:
            f.write("%s ERR %s\n"%(ts,str(e)[:100])); time.sleep(3); continue
        root=ET.fromstring(h.encode("utf-8"))
        texts=[]; prog=""; title=""; clickable=[]
        for n in root.iter("node"):
            t=(n.get("text") or "").strip(); r=(n.get("resource-id") or ""); b=n.get("bounds") or ""
            if t and "systemui" not in r: texts.append(t)
            if "cover_time" in r: prog=t
            if "cover_title" in r: title=t
            if n.get("clickable")=="true" and t: clickable.append(t)
        joined=" ".join(texts)
        popup = any(k in joined for k in ["单选题","多选题","判断题","正确答案","关闭"])
        f.write("%s #%03d prog=%-14s title=%-20s popup=%-5s | %s\n"%(
            ts,i,prog,title[:20],popup,joined[:220].replace("\n"," ")))
        if popup or (prog and prog.startswith("14:12")) or "下一" in joined:
            open(os.path.join(OUT,"tail_%03d.xml"%i),"w",encoding="utf-8").write(h)
        time.sleep(3)
    f.write("=== end ===\n"); f.close()
    print("tail monitor done")

if __name__=="__main__": main()
