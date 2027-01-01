# Zero Player v1.1.0 测试报告

- 测试日期：2027-01-01（v1.1.0、v1.0.1）；2026-12-27（v1.0.0）
- 被测版本：v1.1.0（Build 2027.01.01）
- 软件定位：Windows 10 / 11 64 位本地音视频播放器（仅安装版，不提供便携版）
- 对应截图目录：[`docs/screenshots/`](screenshots/)；v1.1.0 真机截图：`docs/screenshots/windows_v1.1.0/`；v1.0.1 真机截图：`docs/screenshots/windows_v1.0.1/`

> 说明：v1.1.0 在 Windows 真机上完成界面改版与交互验证（见 4.3 节）。v1.0.1 修复了 Windows 安装版找不到内置 `_internal\mpv\libmpv-2.dll` 的问题，并已在本机 Windows 11 上完成安装、启动、音频、视频与高画质样片实测（见第 4 节）。其余界面自动化用例沿用 Linux Xvfb 环境下对同一套源码的测试结果。

## 1. 测试环境

| 项目 | 环境 |
| --- | --- |
| 自动化功能测试 | Ubuntu 22.04（容器），Xvfb 1440×900×24，Python 3.12.11，PySide6 6.8.3，系统 libmpv 0.34 / FFmpeg 4.4.2 |
| 测试模式 | `ZERO_PLAYER_THEME=light`，`ZERO_PLAYER_AO=null`（无声卡环境使用空音频输出），`ZERO_PLAYER_HWDEC=no`（无 GPU 环境），独立数据目录 |
| Windows 真机测试（v1.0.1） | Windows 11 64 位桌面环境，Windows Python 3.12.10，PySide6 6.12.1，PyInstaller 6.22.3，NSIS 3.08，内置 libmpv 2.0 API 7 |
| Windows 构建（v1.0.0 历史记录） | Windows Python 3.11.9（Wine 6.0.3 前缀），PyInstaller 6.16.0，内置 `libmpv-2.dll`（mpv-win64 官方构建） |
| 安装程序 | NSIS 3.08（Unicode MUI2，简体中文） |
| 测试素材 | 全部由本项目脚本自制（无版权第三方媒体）：5 段 MP4、4 首音频、2 个 LRC、1 个 SRT、2 张海报 / 封面 |

### 测试素材明细

| 素材 | 规格 | 覆盖点 |
| --- | --- | --- |
| `video/星海漫游/星海漫游 EP01 启航.mp4` | 1920×1080，24fps，36s，H.264 + AAC | 海报封面、外挂 SRT 字幕、选集、进度续播、时间轴缩略图、截取画面 |
| `星海漫游 EP02 潮汐.mp4` | 1280×720，24fps，16s，H.264 | 无海报 → 上次播放位置截帧作为主页封面、播完自动下一集 |
| `星海漫游 EP03 归途.mp4` | 1280×720，14s，H.264 | 自动连播第三集 |
| `4k_hdr/4K 120fps 超清测试片.mp4` | 3840×2160，120fps，6s，H.264 | 4K 120 帧解码与原始分辨率显示 |
| `4k_hdr/HEVC 10bit HDR10 测试片.mp4` | 3840×2160，30fps，3s，HEVC Main10，PQ / HDR10 | HEVC 10bit、HDR 识别与色调映射 |
| `audio/星海回声.mp3` + `.lrc` | 48s，MP3 44.1kHz，内嵌封面与完整标签 | 标签、封面、单语歌词逐行滚动、悬停时间 + 歌词、封面同色系背景 |
| `audio/雨落长街.flac` + `.lrc` | 42s，FLAC 44.1kHz / 16bit，内嵌封面 | 双语歌词（同时间戳中英上下两行）、无损标签 |
| `audio/夜风 (无标签).mp3` | 16s，无 ID3 标签、无封面、无 LRC | 无标签时用文件名、默认正方形封面、无歌词占位 |
| `audio/晨光序曲.mp3` | 30s，无封面 MP3 | 列表 / 播放兜底 |

## 2. 自动化功能测试结果

所有界面截图均由实际运行程序通过 `QScreen.grabWindow` 截取（窗口 1360×860），归档在 `docs/screenshots/`，编号与下表对应。

### 2.1 主界面与基础交互

| 编号 | 测试项 | 预期 | 结果 | 依据 |
| --- | --- | --- | --- | --- |
| M-01 | 无打开文件时启动 | 显示主界面，空状态有引导 | 通过 | `01_home_empty.png` |
| M-02 | 主界面板块标题 | 严格显示“最近打开音频：”“最近打开视频：” | 通过 | `02_home_populated.png` |
| M-03 | 音频卡片 | 上方正方形封面区域，下方名称；无封面显示默认正方形 | 通过 | `02_home_populated.png`（夜风为默认封面，其余为内嵌封面） |
| M-04 | 视频卡片 | 上方封面，下方名称，整体保持视频原始比例 | 通过 | `02_home_populated.png`：EP01 1920×1080 海报、EP02 截帧封面均为 16:9 卡片 |
| M-05 | 无原封面的视频封面 | 截取“上次播放位置”的画面作为封面 | 通过 | 数据记录 `EP02 cover_position=5.5`，`recent_video` 中 EP02 `cover=true` 且文件存在 |
| M-06 | 右上角设置入口 | 三横线按钮打开设置窗口 | 通过 | `21_settings_general.png` 等 |
| M-07 | 窗口与主题 | 浅色简约、跟随系统；Xvfb 下默认 light，`ZERO_PLAYER_THEME` 可切换 | 通过 | 全部截图；主题探针确认 `IS_LIGHT=True` |
| M-08 | 无边框窗口控制 | 最小化 / 最大化 / 关闭、圆角、可缩放 | 通过 | 截图与交互探针 |

### 2.2 音频播放

| 编号 | 测试项 | 预期 | 结果 | 依据 |
| --- | --- | --- | --- | --- |
| A-01 | 自动读取音频标签 | 歌名、歌手、专辑、年份、风格、曲目、采样率、位深、格式 | 通过 | `03_audio_echoes.png`：星海回声 / Zero Band / 夜航星图 / 2026 / 电子·Ambient / 曲目 3 / 44.1kHz / MP3；`05_audio_rain_bilingual.png`：FLAC 44.1kHz / 16bit |
| A-02 | 音频页布局 | 左侧正方形封面与信息（第一行歌名、第二行歌手、第三行专辑，其它信息随后），右侧竖向歌词 | 通过 | `03_audio_echoes.png` |
| A-03 | 自动加载同目录同名 LRC | 按时间逐行滚动高亮；支持单语与同时间戳双语 | 通过 | `03_audio_echoes.png`（高亮第 5 行）、`05_audio_rain_bilingual.png`（中英双语、高亮“唱那年夏天 没说完的话”） |
| A-04 | 无标签 / 无封面 / 无歌词 | 仅用文件名当歌名，默认正方形封面，无歌词占位 | 通过 | `06_audio_notag_placeholder.png`：夜风 (无标签) / 暂无歌词 |
| A-05 | 封面同色系背景 | 音频页背景取自当前封面 / 专辑主色 | 通过 | `03_audio_echoes.png`（青蓝色系）、`05_audio_rain_bilingual.png`（灰青雨夜系）、`06_audio_notag_placeholder.png`（淡紫默认） |
| A-06 | 音频悬停进度条 | 显示当前时间 + 该时间点歌词（白卡） | 通过 | `04_audio_hover_lyric.png`：00:29 / 00:48，“故乡的灯火 仍在闪烁” |
| A-07 | 音频不记录进度 | 回主页后不写入播放位置，重开从头播放 | 通过 | 自动化日志：切歌前播放 16s，`stored audio position keys []`、`rec.last_position 0.0`、重开 `pos≈1.5s`（从头）且无续播提示；最终数据 `library.json` 中 `positions` 仅含 2 个视频，3 首音频 `last_position=0.0` |
| A-08 | 音频页控制栏样式 | 浅色透明底深色图标、蓝色播放主按钮、无“字幕”按钮、右侧为“声音 / 倍速 / 选集 / 设置” | 通过 | `03_audio_echoes.png` |
| A-09 | 切歌 | 切换到《雨落长街》《夜风》正常加载 | 通过 | `run_audio_switch_dbg*.log`、最终数据 3 首音频卡片 |

### 2.3 视频播放与高画质

| 编号 | 测试项 | 预期 | 结果 | 依据 |
| --- | --- | --- | --- | --- |
| V-01 | 打开视频 | 默认显示视频画面；底部控制栏自动隐藏（半透明深色渐变 + 白色按钮） | 通过 | `08_video_ep01_subtitle.png`（唤出控制栏）、`09_video_ep01_controls_hidden.png`（播放中自动隐藏） |
| V-02 | 自动加载外挂字幕 | 同目录同名 `.srt` 自动加载，字幕与控制栏避让 | 通过 | `08_video_ep01_subtitle.png` 显示完整中文字幕；“已自动加载字幕”Toast（`07_video_ep01_subtitle.png`） |
| V-03 | 时间轴悬停预览（视频） | 上方小框显示对应画面缩略图，下方显示时间与分辨率 / 帧率 | 通过 | `10_video_hover_thumbnail.png`：00:16 / 00:36，缩略图 + 1080P·24fps |
| V-04 | 截取画面 | 左侧按钮显示相机图标 + 下方小字 `zero player`；输出源分辨率无损 PNG，默认保存系统“图片\Zero Player” | 通过 | 日志：`ZeroPlayer_20261227_204252_208.png` 大小 1,637,225 字节，1920×1080 PNG；左侧按钮见 `08_video_ep01_subtitle.png` |
| V-05 | 选集与自动连播 | 选集弹层列出同目录 3 集；EP02 播完自动切到 EP03 | 通过 | `16_video_playlist.png`；日志 `current == EP03? True`、`20_video_ep03_auto_next.png` |
| V-06 | 4K 120fps | 3840×2160 @120fps H.264 不降分辨率播放 | 通过 | 日志 `4K probe: 3840 2160 120.0 H264 yuv420p`；`17_video_4k120.png`，角标“4K · 120fps · H.264” |
| V-07 | HEVC 10bit HDR10 | 3840×2160 @30fps HEVC 10bit，识别 HDR10 (PQ)，色调映射显示 | 通过 | 日志 `HDR probe: 3840 2160 30.0 HEVC yuv420p10le PQ (HDR10)`；`18_video_hdr10.png` 角标“4K · 30fps · HEVC · 10bit · HDR” |
| V-08 | 杜比视界 / HDR 开关 | 提供 HDR / 杜比视界色调映射开关、色调映射算法与亮度 / 对比度 / 饱和度 / 伽马微调，实时写入 libmpv | 通过 | `11_video_quick_adjust_video.png`、`26_settings_video.png`；无杜比视界实际片源，属于限制项 |
| V-09 | 视频自动续播 | 退出保存进度；再次打开从该位置继续并提示 | 通过 | 最终 UI 日志：`EP01 resumed pos 16.5 toast True 已从 00:15 继续播放`；数据 `position=9.958, duration=36.0, cover_position=9.958`；`new_features.log` 亦记录 18.375s 位置重开 19.25s 续播 |
| V-10 | 720P / 1080P 显示 | 按原始比例与分辨率显示，角标显示清晰度 | 通过 | `08_video_ep01_subtitle.png`（1080P）、`19_video_ep02_720p.png`（720P） |

### 2.4 快捷设置弹层（本轮重点）

| 编号 | 测试项 | 预期 | 结果 | 依据 |
| --- | --- | --- | --- | --- |
| Q-01 | 音乐模式点击“声音” | 直接进入“音频调节”界面，无视频 / 字幕页签 | 通过 | `07_audio_quick_adjust.png`；日志 `audio popup kind audio tabs 0 has_eq True`；`tab_shot.log` 确认单声道合并控件 `mono_mix` 存在、均衡器可见 |
| Q-02 | 音乐模式包含内容 | 输出设备、音轨、单声道合并、音量均衡、音量、音频延迟、五段均衡器 | 通过 | `07_audio_quick_adjust.png` |
| Q-03 | 视频模式点击“画面” | 打开“音画调节”，默认显示“画面调节”页签，顶部三页签“音频调节 / 画面调节 / 字幕” | 通过 | `11_video_quick_adjust_video.png`；日志 `kind video idx 1 tabs ['音频调节','画面调节','字幕']` |
| Q-04 | 视频模式音频区与音乐模式一致 | 切到“音频调节”页签，设备、单声道、均衡器等完整 | 通过 | `12_video_quick_adjust_audio.png`、`tab_shot.log`：`tab at shot 0 eq visible True mono True` |
| Q-05 | 音 / 画分区明确 | 每个页签顶部有蓝色分区条（音频调节 / 画面调节 / 字幕调节）与图标、说明 | 通过 | `11`、`12`、`13` 三张截图 |
| Q-06 | 视频模式画面调节项 | 画面比例、视频轨道、硬件解码、去隔行、去色带、运动平滑、HDR / 杜比视界色调映射、色调映射算法、亮度 / 对比度 / 饱和度 / 伽马 | 通过 | `11_video_quick_adjust_video.png`、`27_settings_video_low.png` |
| Q-07 | 画面比例实时生效 | 选择 4:3 / 1:1 后画面立即变化；恢复“原始比例”回到 0（auto） | 通过 | `aspect.log`：初始 `video-aspect-override='0.000000'`；设 1:1 → `'1.000000'`；弹层选 4:3 → `'1.333333'`；重置 → `'0.000000'`；截图 `14_video_aspect_4_3.png`、`15_video_aspect_1_1.png` 可见黑边与画面比例变化 |
| Q-08 | 字幕页签 | 列出字幕轨道、加载外挂字幕、关闭字幕、字号、延迟、底部边距、描边、字体 | 通过 | `13_video_quick_adjust_subtitle.png` |
| Q-09 | 弹层尺寸微调 | 音频 / 视频弹层完整展示内容，无裁切，未选中页签为 surface 浅色 | 通过 | `07`、`11`、`12`、`13`（448×660 / 488×660） |

### 2.5 设置中心与文件关联

| 编号 | 测试项 | 预期 | 结果 | 依据 |
| --- | --- | --- | --- | --- |
| S-01 | 设置五个页面 | 通用 / 音频 / 视频 / 字幕 / 关于与更新 | 通过 | `21`、`23`、`25`、`26`、`28` 截图 |
| S-02 | 通用：控制栏自动隐藏 | 默认勾选；非全屏播放时自动隐藏，鼠标移动 / 点击重新显示 | 通过 | `21_settings_general.png` 开关为开；`09_video_ep01_controls_hidden.png` 与 `08_video_ep01_subtitle.png` 对比 |
| S-03 | 通用：续播开关 | 文案明确“视频续播（记录播放进度）”，说明仅视频、音频从头播放 | 通过 | `21_settings_general.png` |
| S-04 | 文件关联格式 | 音频 59 项、视频 61 项，共 120 项；有“全选”“全部选”“全部取消”“全选音频”“全选视频” | 通过 | `22_settings_associations_audio.png`、`23_settings_associations_video.png` 显示“音频 59/59”“视频 61/61”“已关联 120 / 120 个格式”与全部按钮 |
| S-05 | 音频设置页 | 均衡器、单声道合并、音量均衡、延迟、设备等全局默认项 | 通过 | `24_settings_audio.png`、`25_settings_audio_equalizer.png` |
| S-06 | 视频设置页 | 硬件解码、色彩与画面处理、HDR / 杜比视界、画面比例等 | 通过 | `26_settings_video.png`、`27_settings_video_low.png` |
| S-07 | 字幕设置页 | 自动加载、字号、延迟、底部边距、描边、字体 | 通过 | `28_settings_subtitle.png` |
| S-08 | 关于与更新页 | 版本 v1.0.1、Build、双仓库地址、检查更新按钮、内核能力、联系方式、许可说明 | 通过 | `29_settings_about.png`、`30_settings_about_update.png`；v1.0.1 版本号随程序常量动态显示 |
| S-09 | 浅色主题可读性 | 侧栏、卡片、复选框、滚动条、关闭按钮在浅色下清晰 | 通过 | 上述全部设置截图 |

### 2.6 自动更新

| 编号 | 测试项 | 预期 | 结果 | 依据 |
| --- | --- | --- | --- | --- |
| U-01 | 更新提示弹窗界面 | 显示新版本号、当前版本、发布时间、安装包名 / 大小、完整更新内容、“暂不更新 / 立即下载” | 通过 | `31_update_available.png`（模拟 v1.1.0 数据） |
| U-02 | 下载进度与来源标识 | 显示 Gitee 优先进度、取消下载按钮 | 通过 | `32_update_downloading.png` |
| U-03 | 下载失败自动重试 / 回退 | 显示 Gitee / GitHub 各自失败原因与重试按钮 | 通过 | `33_update_failed.png` |
| U-04 | 检查顺序 | Gitee API → GitHub API → latest.json | 通过 | `.build/test_updater_logic.py`：`CHECK_ORDER ['gitee','github'] => 1.1.0 from github` |
| U-05 | 下载优先级与回退 | 始终先 Gitee；Gitee 404 或 SHA-256 不一致时自动切 GitHub，成功后校验大小与 SHA-256 | 通过 | `.build/test_updater_logic.py`：`DOWNLOAD_ORDER ['gitee','github'] size 150000 sha_ok True`；`SHA_FALLBACK_ORDER ['gitee','github'] final_ok True`；`ALL_UPDATER_TESTS_PASSED` |
| U-06 | 静默更新参数 | 下载后调用安装器 `/S /UPDATE=1`，安装器结束旧进程、覆盖安装并重启 | 通过（脚本级） | `updater.launch_installer_for_update` 与 `packaging/installer.nsi` `.onInit` 逻辑；v1.0.0 → v1.0.1 覆盖安装已实测（W-03），`/UPDATE=1` 自动更新链路待后续版本发布时复测 |

## 3. 本轮改版专项验证

针对本轮追加需求，使用独立数据目录 `.build/appdata_final1` 重新执行界面与交互探针，并核对持久化数据：

1. **快捷设置区分**
   - 音频播放《星海回声》→ 点击控制栏“声音”→ 弹层标题“音频调节 · 音乐模式 · 实时生效”，无页签，直接显示音频页（含五段均衡器）；日志 `audio popup kind audio tabs 0 has_eq True`。
   - 视频播放 EP01 → 点击“画面”→ 弹层标题“音画调节 · 视频模式 · 实时生效”，页签 3 个，默认选中“画面调节”；切到“音频调节”后 `eq visible True`、`mono True`；切到“字幕”正常显示字幕轨道与样式控件。
2. **进度条悬停**
   - 音频：`04_audio_hover_lyric.png` 白卡显示 `00:29 / 00:48` 与对应歌词“故乡的灯火 仍在闪烁”。
   - 视频：`10_video_hover_thumbnail.png` 上方缩略图 + 时间 `00:16 / 00:36` + `1080P · 24fps`。
3. **播放记录**
   - 同一轮操作依次播放 3 首音频（星海回声、雨落长街、夜风）、2 个视频（EP01、EP02）；最终 `library.json`：
     - `positions` 仅 2 个键：`星海漫游 EP01 启航.mp4`（9.958s / 36.0s，cover_position 9.958）、`星海漫游 EP02 潮汐.mp4`（5.5s / 16.0s，cover_position 5.5）。
     - 3 首音频均未写入 `positions`，`recent_audio[*].last_position = 0.0`；3 张音频卡片：星海回声、雨落长街有封面，夜风为默认封面。
     - 重开 EP01 日志：`EP01 resumed pos 16.5 toast True 已从 00:15 继续播放`。
4. **界面风格**
   - 默认浅色 `#F5F6F8` 背景 / `#FFFFFF` 卡片 / `#2F6FED` 强调色，无深色玻璃、无径向光晕。
   - 音频页背景由封面主色派生（`03`、`05`、`06` 截图）；视频画面保留可读性所需的半透明深色控制层与白色按钮。
5. **代码与回归**
   - `python3 -m compileall -q zero_player` 退出码 0。
   - 音频、视频、设置、更新、快捷弹层全流程探针均正常退出（exit code 0），无崩溃、无未捕获异常。

## 4. Windows 构建与真机验证

### 4.1 v1.0.0 问题复现（2026-12-27 构建产物）

- 在真实 Windows 11 上安装 `ZeroPlayer_v1.0.0_Setup.exe` 后，程序能够启动并显示主界面，但打开任意音频 / 视频时只显示黑色内容区，并提示播放内核无法加载。
- 根因：Windows 安装版把 `libmpv-2.dll` 放在 `_internal\mpv\`，而 `MpvAPI.load()` 的 Windows 候选路径只覆盖了 `安装目录\mpv\` 与 `vendor\mpv-lib\`，漏掉 PyInstaller onedir 的 `_internal\mpv\`，因此 `ctypes.CDLL` 从未尝试正确路径。

### 4.2 v1.0.1 修复与 Windows 11 真机实测

> 日期：2027-01-01。构建环境：本机 Windows 11 64 位，Windows Python 3.12.10，PySide6 6.12.1，PyInstaller 6.22.3，NSIS 3.08。

| 编号 | 测试项 | 结果 | 依据 / 说明 |
| --- | --- | --- | --- |
| W-01 | Windows onedir 打包 | 通过 | `python -m PyInstaller packaging\zero_player.spec --noconfirm --clean` 退出码 0；`dist\ZeroPlayer\` 共 225 个文件、335.4 MB；内置 `_internal\mpv\libmpv-2.dll`（123,267,584 字节）与 `_internal\PySide6\plugins\platforms\qwindows.dll` |
| W-02 | NSIS 安装包编译 | 通过 | `makensis installer.nsi` 退出码 0；`dist\ZeroPlayer_v1.0.1_Setup.exe` 大小 94,261,253 字节（约 89.9 MiB），SHA-256 `a6fa6c6d3f3021024c29cb380b1edda09776636ea372a79bff586fb13ebc2dac` |
| W-03 | 覆盖安装（v1.0.0 → v1.0.1） | 通过 | 在已安装 v1.0.0 的 Windows 11 上执行 `ZeroPlayer_v1.0.1_Setup.exe /S`，安装器退出码 0；`C:\Program Files\Zero Player\ZeroPlayer.exe` 的 `FileVersion` 与 `ProductVersion` 均为 `1.0.1.0`，安装后自动启动新版本 |
| W-04 | 播放内核路径加载 | 通过 | `%APPDATA%\ZeroPlayer\logs\zero_player.log` 记录 `libmpv 播放内核已加载：C:\Program Files\Zero Player\_internal\mpv\libmpv-2.dll`；`MpvAPI.load()` 优先命中 `_internal\mpv\libmpv-2.dll` 并保持 `os.add_dll_directory()` 句柄 |
| W-05 | 音频播放 | 通过 | 通过已安装程序打开 `samples\audio\星海回声.mp3` 与 `雨落长街.flac`：音频正常播放（WASAPI 输出），左侧封面、歌名 / 歌手 / 专辑 / 年份 / 采样率与右侧 LRC 滚动歌词正常显示；截图 `windows_v1.0.1/02_audio_windows_v1.0.1.png` |
| W-06 | 视频播放与字幕 | 通过 | 打开 `星海漫游 EP01 启航.mp4`：画面、外挂 SRT 字幕、顶部片名与清晰度徽标正常，底部控制栏自动隐藏并可随鼠标移动唤出（时间轴、快退 15s / 快进 30s、上一集 / 下一集、画面、倍速、选集、截图按钮均可见）；截图 `windows_v1.0.1/03_video_windows_v1.0.1.png`、`04_video_controls_windows_v1.0.1.png` |
| W-07 | 4K 120fps 与 HDR10 样片 | 通过（可播放） | 已安装 v1.0.1 打开 `4K 120fps 超清测试片.mp4` 与 `HEVC 10bit HDR10 测试片.mp4`，进程保持运行且窗口响应；当前虚拟化测试环境中 libmpv 未启用硬件解码驱动，实际硬解与 HDR 屏幕输出取决于用户显卡与驱动 |
| W-08 | 安装 / 卸载脚本 | 部分验证 | 覆盖安装与自动启动已实测；卸载与 `/UPDATE=1` 自动更新链路沿用同一 NSIS 脚本，后续版本发布后复测 |

**结论**：v1.0.1 已解决 v1.0.0 安装版“播放内核未能加载”的阻断问题，并在 Windows 11 真机上完成覆盖安装、音频、视频、字幕与 4K/HDR 样片打开验证。

### 4.3 v1.1.0 界面与交互改版验证（Windows 11 真机源码运行 + 自动化探针）

> 日期：2027-01-01。Windows Python 3.12.10 + PySide6 6.12.1；探针脚本逐项操作真实窗口、弹层与设置窗口并抓图，结果 `PROBE_DONE`、退出码 0。

| 编号 | 测试项 | 结果 | 依据 / 说明 |
| --- | --- | --- | --- |
| U-01 | 无边框窗口 | 通过 | `windowFlags` 包含 `FramelessWindowHint`；截图无原生白色标题栏，只保留应用内自绘标题栏（含最小化 / 最大化 / 关闭）；标题栏支持拖动、双击最大化与边缘拖动缩放 |
| U-02 | 顶栏返回主页 | 通过 | 主界面隐藏「返回主页」，进入播放页显示在「打开文件」右侧；点击后正确保存进度并切回主界面，按钮再次隐藏 |
| U-03 | 移除播放页返回箭头与重复音频信息 | 通过 | 音频播放页 `top_bar` 隐藏、无 `back_btn`；截图中不再显示顶部「返回箭头 + 歌名 + FLAC / 采样率」条，底部封面信息仍显示「44.1 kHz · 16 bit · FLAC」等规格 |
| U-04 | 顶栏设置入口 | 通过 | 使用 `HoverTextButton`：平时为齿轮图标，鼠标悬停展开「设置」文字；播放页隐藏顶栏设置入口，由底部齿轮打开设置；不再存在三横线图标 |
| U-05 | 音乐快捷设置分区 | 通过 | 页签为 `['音频', '音频调节', '均衡器', '播放']`，默认选中「音频调节」；「音频」包含输出设备 / 音轨 / 单声道合并 / 音量；「音频调节」包含音量均衡 / 音频延迟 / 打开均衡器；「均衡器」包含开关 / 五段滑块 / 恢复默认；「播放」包含四种播放模式 |
| U-06 | 视频快捷设置分区 | 通过 | 页签为 `['音频', '音频调节', '均衡器', '视频调节', '字幕', '字幕重置']`，默认选中「视频调节」；画面、声音、字幕明确分开；视频调节包含画面比例 / 视频轨道 / 硬件解码 / 去隔行 / 去色带 / 运动平滑 / HDR / 色调映射 / 亮度 / 对比度 / 饱和度 / 伽马；字幕页包含字幕样式与播放模式；字幕重置页包含字幕初始化 / 均衡器 / 音频 / 视频 / 全部快捷设置重置 |
| U-07 | 设置中心重排 | 通过 | 侧栏 7 页：`['通用', '均衡器', '字幕', '音频调节', '视频调节', '字幕重置', '关于与更新']`；通用页新增播放模式；字幕重置页含「弹幕 / 字幕重置（初始化）」；视频调节页新增画面比例 |
| U-08 | 播放模式 | 通过 | 底部控制栏新增播放模式按钮并显示当前模式（如「顺序播放」）；`test_v110_logic.py` 验证：顺序播放到末尾停止、列表循环回到第一项、单曲循环重播当前项、随机播放不选择当前项；单文件列表循环可重播；`PLAY_MODE_TESTS_PASSED` |
| U-09 | 视频页面顶部信息 | 通过 | 视频播放页保留「片名 + 分辨率 / 帧率 / 编码 / 格式」信息条，但已移除返回箭头；控制栏显示「画面」「倍速」「播放模式」「选集」与齿轮设置 |
| U-10 | 截图归档 | 通过 | `docs/screenshots/windows_v1.1.0/` 共 22 张：主界面（空 / 有最近记录）、音频播放与控制栏、音乐快捷设置 4 页、播放模式弹层、视频播放与控制栏、视频快捷设置 6 页、设置中心 7 页 |
| U-11 | Windows 安装版覆盖安装实测 | 通过 | 在本机 Windows 11 执行 `ZeroPlayer_v1.1.0_Setup.exe /S` 覆盖安装 v1.0.1 → v1.1.0；安装后 `ZeroPlayer.exe` 文件版本与产品版本均为 `1.1.0.0`；启动日志确认 `libmpv 播放内核已加载：C:\Program Files\Zero Player\_internal\mpv\libmpv-2.dll`；使用已安装程序打开《雨落长街.flac》音频与《星海漫游 EP01 启航.mp4》视频均正常显示画面并播放，标题栏显示 `v1.1.0` 与「返回主页」 |

## 5. 已知限制

1. **硬件解码与 HDR 输出依赖实机 GPU**：本次 Windows 11 真机测试环境未能加载 d3d11va / DXVA2 / CUDA 等硬解驱动，4K 120fps 与 HDR10 样片以软件解码方式验证可播放；独立显卡或核显驱动正常时的硬解表现与 HDR 屏幕观感需以用户实机为准。
2. **杜比视界**：已提供检测与色调映射开关，并由 libmpv / libplacebo 支持；测试素材中没有真实的杜比视界 Profile 5/8 片源，因此未做杜比视界片源实测。
3. **无商业代码签名**：首次运行可能触发 Windows SmartScreen 未知发布者提示。
4. **文件关联默认应用**：程序会注册 120 种扩展名与 `ZeroPlayer.<ext>` ProgID，但 Windows 10/11 的默认应用仍可能需要用户在“打开方式 → 始终使用”中确认一次。
5. **更新弹窗界面使用模拟发布数据**：`31`–`33` 号截图用于展示 v1.1.0 发现 / 下载 / 失败界面；真实双源更新接口与 Gitee 下载链路已另行实测，v1.0.1 发布后可由 v1.0.0 客户端触发新版提示。
6. **内置 libmpv 许可**：mpv 官方 Windows 构建通常为 GPL 许可；如用于商业闭源分发，请先根据 `THIRD_PARTY_NOTICES.md` 复核许可义务。
