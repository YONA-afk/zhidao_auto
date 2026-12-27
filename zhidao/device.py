# -*- coding: utf-8 -*-
"""ADB 设备层：连接管理、截图、点击/滑动/按键、UI 层级解析"""
import subprocess, os, re, time, xml.etree.ElementTree as ET
from . import config as C

os.environ["ADBUTILS_ADB_PATH"] = C.ADB
SERIAL = None
_U2 = None

def log(msg):
    line = "%s %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    try:
        with open(C.RUN_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

def sh(args, timeout=30, binary=False):
    """执行 adb 命令；binary=True 时返回原始 stdout bytes"""
    cmd = [C.ADB]
    if SERIAL:
        cmd += ["-s", SERIAL]
    cmd += args
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        if binary:
            return p.stdout, p.stderr, p.returncode
        return p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"), p.returncode
    except subprocess.TimeoutExpired:
        return (b"" if binary else ""), ("timeout" if not binary else b"timeout"), -1
    except Exception as e:
        return (b"" if binary else ""), (str(e) if not binary else str(e).encode()), -1

def devices():
    out, _, _ = sh(["devices", "-l"])
    rows = []
    for ln in out.splitlines()[1:]:
        ln = ln.strip()
        if not ln:
            continue
        parts = ln.split()
        if len(parts) >= 2:
            rows.append((parts[0], parts[1]))
    return rows

def connect(prefer=None, reset_server=True):
    """选择设备并统一 adb server 版本；返回 serial
    reset_server=False 时不动 server（供只读查询/多进程共存，避免打断正在运行的守护）。"""
    global SERIAL, _U2
    if reset_server:
        sh(["kill-server"], timeout=15)
        sh(["start-server"], timeout=20)
        time.sleep(0.8)
    else:
        sh(["start-server"], timeout=20)  # 幂等：已有 server 时直接返回
    ds = devices()
    ok = [s for s, st in ds if st == "device"]
    if not ok and reset_server is False:
        # 只读模式下列不到设备，再尝试一次完整重启
        sh(["kill-server"], timeout=15)
        sh(["start-server"], timeout=20)
        time.sleep(0.8)
        ds = devices()
        ok = [s for s, st in ds if st == "device"]
    if prefer and prefer in ok:
        SERIAL = prefer
    elif C.SERIAL and C.SERIAL in ok:
        SERIAL = C.SERIAL
    elif ok:
        SERIAL = ok[0]
    else:
        SERIAL = None
        raise RuntimeError("no adb device in 'device' state: %r" % ds)
    # 重置 uiautomator2 连接
    _U2 = None
    try:
        import uiautomator2 as u2
        _U2 = u2.connect(SERIAL)
    except Exception as e:
        log("uiautomator2 connect warn: %s (fallback to shell uiautomator)" % e)
    log("connected serial=%s adb=%s" % (SERIAL, C.ADB))
    return SERIAL

def app_current(retry=2):
    """返回 (pkg, activity)。解析不到时重试，仍失败返回 ('','') 表示'未知'。"""
    patterns = [
        r"topResumedActivity=ActivityRecord\{[^}]*?\s+([^\s/]+)/([^\s}]+)",
        r"mResumedActivity=ActivityRecord\{[^}]*?\s+([^\s/]+)/([^\s}]+)",
        r"ResumedActivity:\s*ActivityRecord\{[^}]*?\s+([^\s/]+)/([^\s}]+)",
        r"mFocusedApp=ActivityRecord\{[^}]*?\s+([^\s/]+)/([^\s}]+)",
    ]
    for attempt in range(retry + 1):
        out, _, _ = sh(["shell", "dumpsys", "activity", "activities"], timeout=30)
        for p in patterns:
            m = re.search(p, out)
            if m:
                return m.group(1).strip(), m.group(2).strip()
        if attempt < retry:
            time.sleep(0.4)
    return "", ""

def in_app():
    pkg, act = app_current()
    if not pkg:
        return None          # 解析不到 = 未知，不当作"离开"
    return pkg == C.PACKAGE

def in_video():
    pkg, act = app_current()
    if not pkg:
        return None
    return pkg == C.PACKAGE and (C.VIDEO_ACTIVITY in act or "Video" in act)

def definitely_away():
    """只有明确解析到别的包名，才认为真的离开了 App（用于触发拉回）。"""
    pkg, act = app_current()
    return bool(pkg) and pkg != C.PACKAGE

def wake():
    """点亮屏幕并保持在应用内（不解锁之外不改用户数据）"""
    sh(["shell", "input", "keyevent", "224"])  # KEYCODE_WAKEUP
    out, _, _ = sh(["shell", "dumpsys", "power"])
    # 仅在确实锁屏时上滑；已知设备通常保持 Awake
    if "mWakefulness=Asleep" in out:
        sh(["shell", "input", "swipe", "720", "2400", "720", "800", "300"])

def tap_px(x, y):
    sh(["shell", "input", "tap", str(int(x)), str(int(y))])

def tap(key_or_xy):
    """接受配置里的比例键名，或 (rx,ry) 比例，或 (x,y) 绝对像素(大于1判定)"""
    if isinstance(key_or_xy, str):
        rx, ry = C.POPUP[key_or_xy] if key_or_xy in C.POPUP else C.PLAYER[key_or_xy]
    else:
        rx, ry = key_or_xy
    if rx <= 1 and ry <= 1:
        x, y = rx * C.SCREEN_W, ry * C.SCREEN_H
    else:
        x, y = rx, ry
    tap_px(x, y)
    return (int(x), int(y))

def swipe(x1, y1, x2, y2, ms=500):
    sh(["shell", "input", "swipe", str(int(x1)), str(int(y1)), str(int(x2)), str(int(y2)), str(int(ms))])

def key(k):
    sh(["shell", "input", "keyevent", str(k)])

def screenshot(path=None):
    """二进制截图，返回 (bytes, path)"""
    out, err, rc = sh(["exec-out", "screencap", "-p"], timeout=30, binary=True)
    if path:
        with open(path, "wb") as f:
            f.write(out)
    return out, path

def hierarchy():
    """返回 (xml_string, rows)；优先 uiautomator2（能读 WebView 文字），失败退回 shell dump"""
    global _U2
    if _U2 is not None:
        try:
            h = _U2.dump_hierarchy()
            return h, parse_hierarchy(h)
        except Exception as e:
            log("dump_hierarchy err %s, retry reconnect" % str(e)[:120])
            try:
                import uiautomator2 as u2
                _U2 = u2.connect(SERIAL)
                h = _U2.dump_hierarchy()
                return h, parse_hierarchy(h)
            except Exception as e2:
                log("reconnect dump err %s" % str(e2)[:120])
    # fallback
    sh(["shell", "uiautomator", "dump", "/sdcard/_z.xml"], timeout=30)
    out, _, _ = sh(["shell", "cat", "/sdcard/_z.xml"], timeout=30)
    return out, parse_hierarchy(out)

def parse_hierarchy(h):
    if not h or not h.strip().startswith("<"):
        return []
    try:
        root = ET.fromstring(h.encode("utf-8") if isinstance(h, str) else h)
    except Exception:
        return []
    rows = []
    for n in root.iter("node"):
        b = n.get("bounds") or ""
        m = re.findall(r"\d+", b)
        x1 = y1 = x2 = y2 = cx = cy = 0
        if len(m) >= 4:
            x1, y1, x2, y2 = map(int, m[:4])
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        rows.append(dict(
            text=(n.get("text") or "").strip(),
            desc=(n.get("content-desc") or "").strip(),
            rid=(n.get("resource-id") or ""),
            cls=(n.get("class") or "").split(".")[-1],
            pkg=(n.get("package") or ""),
            clickable=n.get("clickable") == "true",
            checked=n.get("checked") == "true",
            selected=n.get("selected") == "true",
            bounds=b, x1=x1, y1=y1, x2=x2, y2=y2, cx=cx, cy=cy))
    return rows

def texts(rows, ignore_system=True):
    out = []
    for r in rows:
        if ignore_system and ("systemui" in r["rid"] or r["pkg"] == "com.android.systemui"):
            continue
        if r["text"]:
            out.append(r["text"])
    return out

def find(rows, text=None, rid=None, contains=False):
    res = []
    for r in rows:
        if text is not None:
            if (contains and text in r["text"]) or (not contains and r["text"] == text):
                res.append(r)
        if rid is not None and rid in r["rid"]:
            if r not in res:
                res.append(r)
    return res
