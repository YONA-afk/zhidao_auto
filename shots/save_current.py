# -*- coding: utf-8 -*-
"""保存当前界面 hierarchy + 截图，作为回归夹具"""
import os, sys, subprocess, time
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

label = sys.argv[1] if len(sys.argv) > 1 else time.strftime("cur_%H%M%S")
d = u2.connect(SERIAL or None)
h = d.dump_hierarchy()
with open(os.path.join(OUT, "hier_%s.xml" % label), "w", encoding="utf-8") as f:
    f.write(h)
out = subprocess.run([ADB,*ADB_ARGS,"exec-out","screencap","-p"],
                     stdout=subprocess.PIPE).stdout
with open(os.path.join(OUT,"screen_%s.png" % label),"wb") as f:
    f.write(out)
print("saved", label, "xml", len(h), "png", len(out))
