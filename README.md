# 知到（智慧树）手机端自动刷课

注意：该软件本体仅仅适用于iQOOneo10系列，如果使用者是别的手机，请自己动用ai修改屏幕参数比例！！！！！！

针对「看视频时随时弹出答题界面、不答就卡住播放」的场景做的 ADB 守护程序。
实测环境：Android 手机（1440×3168 竖屏，Android 14+），知到包名 `com.able.wisdomtree`；其它分辨率按比例坐标自动换算，无需改代码。

## 已验证的事实

| 项目 | 实测结果 |
|---|---|
| 弹题形式 | H5 WebView（`resource-id=app` / `popup_test-top-main`），节点全部 `clickable=false`，必须按坐标点击 |
| 弹题题型 | 实测遇到 **单选题 / 判断题 / 多选题** 三种，均为 `1 / 1`；坐标模板完全一致（关闭 1254,564；选项 A~D 在 y=1158/1406/1658/1906） |
| 答案可见性 | 单选题界面直接标注 `正确答案：A`；判断题/多选题**无答案标注**，走题库或启发式 |
| 答题闭环 | 点选项 → 点「关闭」→ 弹题消失 → 进度从 `11:56` 继续走到 `12:00/14:12`，字幕持续变化 ✅ |
| 真机验证 | 三种题型各自在真机完成「识别→作答→关闭→恢复播放」闭环，`popup=2 ans=2`、零误报、零卡死 ✅ |
| 视频结尾 | **App 自动连播下一节**：`示例视频一` 播完 → 自动切到 `示例视频二 00:00/09:45`，全程无需点击 ✅ |
| 暂停判定 | `center_play_btn` 节点始终存在，靠 `selected` 属性区分：`false`=暂停、`true`=播放中；控制条隐藏/弹题覆盖时节点消失→判定为「未知」，**绝不盲点**以免把视频点暂停 |
| 活跃判定 | 控制条自动隐藏后进度/ijk 节点全部消失，靠**动态字幕变化**判活跃（实测每 3~6 秒换一句），不误报卡死 |

所以守护只需要三件事：**盯弹题 → 自动作答并关闭 → 保持设备唤醒 / 兜底防卡死**，连播交给 App 自己。

## 目录

```
zhidao_auto/
├── run.py                 # 主入口（--status / --selftest / --wait / --hours）
├── start.bat              # 一键启动（等待设备模式，纯 ASCII）
├── start_8h.bat           # 运行 8 小时后自动停
├── status.bat             # 查看当前状态
├── zhidao.ico             # 桌面快捷方式图标
├── make_icon.py           # 生成图标
├── make_launcher.py       # 生成 start.bat
├── make_shortcut.ps1      # 创建桌面快捷方式
├── README.md
├── zhidao/
│   ├── config.py          # 全部可调参数、坐标、题库路径
│   ├── device.py          # ADB 设备层（连接/截图/点击/UI 层级）
│   ├── quiz.py            # 弹题识别 + 取答案 + 点选项 + 关闭 + 题库自学习
│   └── player.py          # 守护状态机（停滞检测、连播、掉线恢复）
├── platform-tools/        # 官方 adb 37.0.1（已统一起 server）
├── data/
│   ├── question_bank.json # 自动积累的题库（题干→答案）
│   └── state.json         # 运行统计
├── logs/run.log           # 运行日志
└── shots/                 # 侦察快照、弹题截图（调试用）
```

## 快速开始

**桌面快捷方式**：双击桌面上的 `知到自动刷课`（深蓝播放键 + 绿色对勾图标）即可一键启动。
创建/重建方式：`python make_icon.py` → `python make_launcher.py` → `& .\make_shortcut.ps1`。

前置：手机开启 **USB 调试**，用数据线连接电脑，在弹窗里点「允许」；知到里打开任意课程视频。

安装：

```bat
pip install -r requirements.txt
```

adb：仓库**不包含** `platform-tools/`（官方 adb 压缩包约 8MB，不适合入库）。
请自行下载 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)，
解压后把 `adb.exe` 及同目录 dll 放进 `platform-tools/`，或直接把 adb 加到系统 `PATH`。
程序会按 `platform-tools/adb.exe` → `PATH` 的顺序查找（见 `zhidao/config.py` 的 `ADB_CANDIDATES`）。

1. 双击桌面快捷方式（或 `start.bat`）
2. 窗口显示 `就绪：已进入播放页 ...` 后即开始守护；若手机没在知到，会提示 `等待知到：请在手机上打开课程视频`，打开后自动接管
3. 保持电脑亮屏/不休眠、USB 不断开即可；**关掉窗口 = 停止**

> `start.bat` 为纯 ASCII + CRLF（中文提示由 Python 输出），避免 cmd.exe 的 BOM/编码导致首行报错；`make_launcher.py` 是它的生成源，改提示后重新运行该文件即可。

命令行等价：

```bat
python run.py --wait              :: 等设备/等 App，永久运行
python run.py --wait --hours 8    :: 跑 8 小时自动停
python run.py --status            :: 看当前界面 + 累计统计
python run.py --selftest          :: 离线自检（不碰手机）
python run.py --once              :: 单次观测（调试）
python run.py --serial 设备号     :: 多设备时指定
```

## 答题逻辑（优先级）

1. **界面直读**：解析 `正确答案：A` / `答案：B` / `答案：对`，精确点对应选项（单选题实测走这条）
2. **题库命中**：`data/question_bank.json` 里见过的题直接复用（按题干归一化 MD5）
3. **启发式兜底**（判断题/多选题无答案标注时）：
   - 多选题按正向得分**返回多个选项**，题干含「哪些/包括/以下…方面」时倾向全选
   - 含「以上都/全部正确」加权、含「一定/绝对/唯一」降权、含「可能/通常」微加权
   - 单选/判断返回得分最高的一项
4. **最后猜 A**

> 单选题界面本身就标注了正确答案，且提示「弹题不会影响作业和考试成绩」；判断/多选题则靠题库+启发式，遇到过的题会自动积累。

答案来源会写进题库：`ui-answer` 标为 `high` 置信，`heuristic` 标为 `low`；高置信不会被低置信覆盖，低置信答案变优（如多选 `A`→`ABCD`）时自动刷新。

## 防卡死设计

- 每 2 秒 dump 一次 UI 层级（uiautomator2，可读 WebView 文字；失败自动重连 / 退回 shell dump）
- **活跃判定**：动态文本签名 = 字幕 + 进度 + SeekBar 数值 + 标题，任一变化即认为视频在走；控制条隐藏后仍能靠字幕判活跃
- **暂停判定**：播放器按钮 `selected=false` 才点中心播放；节点不存在（弹题覆盖/控制条隐藏）返回「未知」，不盲点
- 进度可见但 45 秒不前进 → 只在视频画面空白处轻触唤出控制条（实测不会暂停），下一轮再依据 `selected` 决定是否点播放
- 动态字幕 120 秒完全不变 → `KEYCODE_WAKEUP` 亮屏 + 轻触；连续多次才点一次中心播放
- 章节标题变化自动记一次 `sections_finished`
- 离开 App：只有**明确解析到别的包名**且连续 3 次确认才用 `monkey` 拉回；`dumpsys` 瞬时解析不到视为「未知」，不打断播放（2026-11-11 加固，避免 `left app (pkg=)` 刷屏与误拉回）
- 设备掉线 → `wait_ready` 循环等待，重新插上 USB 自动接管
- 关键词判定带 H5 根节点 + 题型 + 关闭/答案组合，播放页不会误判成弹题（5 组夹具自检全通过）
- 点「关闭」后复查弹窗是否真消失，残留则再关一次

## 换手机 / 换分辨率

`zhidao/config.py` 里所有坐标都是 **比例**（0~1），运行时按 `SCREEN_W/SCREEN_H` 换算。
不同机型只需：

```python
SCREEN_W = 1080
SCREEN_H = 2400
```

若弹题布局有差异，用 `python run.py --once` 或 `shots/recon.py` 抓一份 `hierarchy.xml`，
把 `POPUP` / `PLAYER` 里的比例按新实测 bounds 更新即可。

## 可调参数（`config.py`）

| 参数 | 默认 | 说明 |
|---|---|---|
| `POLL_INTERVAL` | 2.0 | 轮询间隔（秒） |
| `POPUP_RECHECK` | 0.8 | 处理弹题后的复查间隔 |
| `STALL_SECONDS` | 45 | 进度停滞判定阈值 |
| `QUIET_SECONDS` | 120 | 动态文本完全不变才算静默 |
| `END_PROGRESS_RATIO` | 0.985 | 视为本节播完的比例 |
| `MAX_STALL_RECOVER` | 3 | 同一节最多唤醒次数 |
| `DAILY_MAX_HOURS` | 12 | 单次最长运行（小时），0=不限 |
| `ANSWER_MODE` | auto | `auto` / `bank` / `first`，也可设环境变量 `ZHIDAO_ANSWER_MODE` |
| `CLICK_OPTION_BEFORE_CLOSE` | True | 先点选项再关闭 |
| `SAVE_SEEN_QUESTIONS` | True | 自动积累题库 |

## 日志示例

```
17:40:11 connected serial=<设备序列号>
17:40:18 ready: pkg=com.able.wisdomtree act=.course...StudyCourseVideoActivity
[GUARD] popup detected
[QUIZ] 单选题 1 / 1 ans=A picked=A src=ui-answer q=示例单选题干...
[GUARD] popup handled ok=True src=ui-answer picked=A
[GUARD] section switched: 示例视频一 -> 示例视频二 (after 132s)
[HB] iter=30 title=示例视频二 prog=02:14/09:45 popup=3 ans=3 sec=1 uptime=1m
```

## 排错

| 现象 | 处理 |
|---|---|
| `no adb device in 'device' state` | 重开 USB 调试、重插线、手机上点「允许」；`adb devices -l` 应显示 `device` 而非 `unauthorized` |
| `server version doesn't match` | 程序已统一用 `platform-tools/adb.exe` 并 kill/start server；不要同时开其它手机助手 |
| 弹题没被识别 | `python run.py --once` 看输出；`shots/` 下留了截图和 XML，按 `config.py` 更新关键词/坐标 |
| 点错位置 | 用 `shots/recon.py` 抓当前 `hierarchy.xml`，核对 `POPUP` 比例 |
| 视频不动 | 看 `logs/run.log` 是否有 `progress stalled`；确认手机没锁屏、没切到后台 |

## 备注

- 只通过 ADB 标准输入事件（tap / swipe / keyevent）与 uiautomator2 读界面，不改 App、不改数据、不注入进程。
- 需要电脑保持运行；手机息屏不影响（守护会按需要唤醒），但建议关掉自动锁屏外的省电限制。
- 题库与统计都在本地 `data/`，随时可删掉重来。
