# Zero Player 播放器

<p>
  <img src="assets/zero_player.ico" width="72" alt="Zero Player 图标" align="left" hspace="12">
  <strong>Zero Player</strong> 是一款面向 Windows 10 / 11（64 位）的简约本地音视频播放器。<br>
  基于 <strong>libmpv + FFmpeg + PySide6</strong>，只有安装版，专注“打开即播、格式不挑、界面干净”，并适配 Windows 任务栏媒体控制、Windows 10 音量弹窗与 Windows 11 快捷设置。
</p>

<br clear="all">

- 最新版本：**v1.3.0**（2027-01-01）
- 安装包：`ZeroPlayer_v1.3.0_Setup.exe`
- 仓库地址：Gitee <https://gitee.com/zeroapp/zero-player> · GitHub <https://github.com/doubao30/zero-player>
- 联系邮箱：z18126222832@iCloud.com

## 下载与安装

前往 Release 页面下载 `ZeroPlayer_v1.3.0_Setup.exe`：

- Gitee：<https://gitee.com/zeroapp/zero-player/releases/download/v1.3.0/ZeroPlayer_v1.3.0_Setup.exe>
- GitHub：<https://github.com/doubao30/zero-player/releases/download/v1.3.0/ZeroPlayer_v1.3.0_Setup.exe>

双击安装包，按向导完成安装；从旧版本升级时直接覆盖安装即可，个人媒体库、播放记录与设置会保留（文件关联列表会自动合并为完整格式清单）。默认安装到 `C:\Program Files\Zero Player`，创建桌面与开始菜单快捷方式。仅支持 Windows 10 / 11 64 位，不提供便携版或其他系统版本。安装包暂未进行商业代码签名，SmartScreen 提示时请选择“更多信息 → 仍要运行”。

> v1.3.0 更新：音频与视频统一强制自动隐藏底部控制栏并移除设置中的开关（播放与暂停都会自动隐藏，鼠标移动或点击屏幕立即显示）；支持的音视频格式从 120 种扩充到 157 种（74 种音频 + 83 种视频），参考 PotPlayer 常见关联格式；音频歌词改为逐行平滑放大与高亮（不再逐字跳动），当前句以封面同色系放大显示，切行滚动更顺滑、过渡更柔和。

## 界面预览

所有截图均由实际运行的 Zero Player 在 Windows 环境截取，完整合集见 [`docs/screenshots/`](docs/screenshots/)。

### Windows 真机实测（v1.3.0）

以下为 v1.3.0 在 Windows 10 上实际运行的界面（浅色主题展示）：

| 音频控制栏自动隐藏（播放中，鼠标静止） | 移动鼠标后控制栏半透明显示 |
| --- | --- |
| ![音频控制栏自动隐藏](docs/screenshots/windows_v1.3.0/02_audio_controls_auto_hidden.jpg) | ![音频控制栏显示](docs/screenshots/windows_v1.3.0/03_audio_controls_visible.jpg) |

| 暂停时短暂显示控制栏 | 歌词切行过渡（整行平滑放大 / 上一行缩小） |
| --- | --- |
| ![暂停时控制栏](docs/screenshots/windows_v1.3.0/04_audio_paused_controls.jpg) | ![歌词过渡](docs/screenshots/windows_v1.3.0/06_audio_lyrics_transition.jpg) |

| 当前歌词句放大并高亮（封面同色系） | 歌词整页效果 |
| --- | --- |
| ![歌词当前句放大](docs/screenshots/windows_v1.3.0/07_audio_lyrics_line_active.jpg) | ![歌词整页](docs/screenshots/windows_v1.3.0/08_audio_lyrics_full_page.jpg) |

| 设置 · 通用（已移除自动隐藏开关） | 设置 · 文件关联（157 个格式） |
| --- | --- |
| ![设置通用](docs/screenshots/windows_v1.3.0/09_settings_general_no_autohide_switch.jpg) | ![设置文件关联](docs/screenshots/windows_v1.3.0/10_settings_associations_157_formats.jpg) |

| 视频控制栏自动隐藏 | 视频控制栏显示（半透明底 + 白色按钮） |
| --- | --- |
| ![视频自动隐藏](docs/screenshots/windows_v1.3.0/12_video_controls_auto_hidden.jpg) | ![视频控制栏显示](docs/screenshots/windows_v1.3.0/13_video_controls_visible.jpg) |

| 主界面 | 设置 · 关于与更新（v1.3.0） |
| --- | --- |
| ![主界面](docs/screenshots/windows_v1.3.0/01_home_v1.3.0.jpg) | ![关于与更新](docs/screenshots/windows_v1.3.0/11_settings_about_v1.3.0.jpg) |

### 历史版本截图

- v1.2.0：音量按钮与滑块、QQ 音乐风格播放模式、逐字歌词、分栏快捷设置、Windows 任务栏 / SMTC 集成，见 [`docs/screenshots/windows_v1.2.0/`](docs/screenshots/windows_v1.2.0/)，对应说明保留在 [`docs/RELEASE_NOTES_v1.2.0.md`](docs/RELEASE_NOTES_v1.2.0.md)。
- v1.1.0 / v1.0.1：见 [`docs/screenshots/windows_v1.1.0/`](docs/screenshots/windows_v1.1.0/) 与 [`docs/screenshots/windows_v1.0.1/`](docs/screenshots/windows_v1.0.1/)。

## 功能特性

### 主界面与窗口

- 双击直接打开媒体文件；没有打开文件时显示主界面。
- 主界面分“**最近打开音频：**”与“**最近打开视频：**”两个板块：音频卡片上方为正方形封面（无封面用默认正方形），下方为名称；视频卡片保持原始宽高比，优先显示原封面，没有封面时自动截取上次播放位置的画面作为封面。
- 无边框窗口，只保留应用内自绘标题栏（支持拖动、双击最大化、边缘拖动缩放），不再显示原生白色标题栏；右上角为齿轮设置入口，鼠标悬停展开显示“设置”，进入播放页后隐藏顶栏设置入口，由底部齿轮打开。
- 播放页顶栏在「打开文件」右侧提供「返回主页」按钮；音频页不显示返回箭头和重复的顶部歌名 / 规格信息条。
- 默认简约界面并跟随系统浅色 / 深色模式；音频页背景根据当前封面 / 专辑主色生成同色系渐变与柔光。

### 音频播放与歌词

- 自动读取 ID3 / FLAC / MP4 / OGG 等音频标签（歌名、歌手、专辑、年份、风格、曲目、采样率、位深、格式）及内嵌封面；无标签时仅用文件名，无封面时显示默认正方形。
- 左侧正方形封面 + 信息（第一行歌名、第二行歌手、第三行专辑，其后年份等其他信息）；右侧竖向滚动歌词。
- 自动搜索同目录同名 `.lrc`，支持单语与同时间戳双语歌词；增强型 LRC 的逐字时间标签会被正常解析为纯文本，不再逐字跳动。
- **逐行平滑放大**：整行到达时间点后由 17px 平滑放大到 27px 并以封面背景同色系高亮，约 0.42 秒缓出过渡；上一行同时平滑缩小淡出，切行滚动使用 760ms InOutCubic 缓动；翻译行同步放大并高亮。
- 音频不记录播放进度，每次打开从头播放。
- 布局规则：有歌词时左侧封面 / 信息、右侧歌词（无封面时左侧显示默认封面）；**无封面且无歌词时封面与歌曲信息整体居中显示**。

### 视频播放与控制栏

- 自动搜索同目录同名外挂字幕（`.srt / .ass / .ssa / .vtt / .sup / .sub`），也支持内嵌字幕与手动加载；控制栏最左侧“字幕”方框按钮可切换 / 关闭。
- 自动记录播放进度：下次打开从上次位置继续并提示“已从 mm:ss 继续播放”；播放结束后按当前播放模式处理。
- **底部控制栏强制自动隐藏**：音频与视频统一生效，播放与暂停状态都会在鼠标静止约 2.8 秒后淡出，不提供关闭开关；移动鼠标或点击屏幕立即显示，鼠标停在控制栏上时保持显示。全屏同样自动隐藏。
- 鼠标交互：单击切换播放 / 暂停，双击切换全屏，右键打开菜单；控制栏为半透明深色底，仅按钮与文字为白色。
- 控制栏布局：左侧「音量」「快退 15 秒」，中间「上一集 / 播放暂停 / 下一集」，右侧「播放模式」「快进 30 秒」；右边区域另有“音频 / 画面”“倍速”“选集”与设置。
- **音量按钮（触屏适配）**：点击一次静音并在按钮上方弹出紧凑音量滑块（230×52），拖动滑块可实时调节音量并自动解除静音；再次点击音量按钮取消静音。
- **四种播放模式**：随机播放（交叉双箭头）、单曲循环（带 1 的循环箭头）、顺序播放（列表箭头）、列表循环（循环箭头）；点击控制栏图标弹出 222×64 的紧凑小窗，只显示四个图标，刚好框住内容，不遮挡画面。
- 倍速 0.5×–8.0× 连续无级调节；倍速弹窗精简为 400×288。
- 左侧悬浮“截取画面”按钮（相机图标 + 下方小字 `zero player`），默认以无损 PNG 保存到系统“图片\Zero Player”，可选择是否包含字幕。
- 进度条悬停：视频在上方小框显示对应画面缩略图与时间、分辨率 / 帧率角标；音频显示当前时间，有歌词时同时显示该时间点歌词。

### 快捷设置（播放页弹层）

- **音乐模式快捷设置**：点击底部“音频”打开单页「音频」，把音频、音频调节与均衡器合并为一块，默认直接显示并实时生效：
  - 输出与声道：输出设备、音轨、单声道合并；
  - 响度与延迟：音量均衡（EBU R128）、音频延迟；
  - 五段均衡器：60Hz / 230Hz / 910Hz / 3.6kHz / 14kHz，**默认开启**，0 dB 等同于原声，调整即生效；
  - 不再重复显示音量滑块，统一使用控制栏音量按钮；底部提供“重置音频设置”。
- **视频模式快捷设置**：点击底部“画面”打开「音画设置」，页签为「音频 / 画面 / 字幕」三个独立选项卡：
  - 音频：与音乐模式完全相同的音频 + 音频调节 + 均衡器合并页，底部有“重置音频设置”；
  - 画面：画面比例（原始比例、16:9、16:10、4:3、21:9、2.35:1、1:1、9:16）、视频轨道、硬件解码、去隔行、去色带、运动平滑、HDR / 杜比视界色调映射、色调映射算法、亮度 / 对比度 / 饱和度 / 伽马微调，底部有“重置画面设置”；
  - 字幕：字幕轨道、加载 / 关闭字幕、字号、延迟、底部边距、描边粗细、字体、颜色、描边颜色，底部有“重置字幕设置”；
  - 不再为初始化和重置单独建立页签，快捷弹层中也不提供“初始化全部”；全部初始化操作只放在完整设置中心。
- 每个小窗宽度 432 并随当前页内容自动调整高度（最大约 590），避免占用过多画面。

### Windows 10 / 11 系统集成

- **任务栏悬停信息与缩略图工具栏**：播放音频或视频时，窗口标题与任务栏缩略图提示更新为“当前标题 - 歌手 / 信息 · Zero Player”；鼠标悬停任务栏图标，缩略图下方提供上一首、播放 / 暂停、下一首快捷按钮。
- **任务栏播放进度**：通过 `ITaskbarList3::SetProgressValue / SetProgressState` 在任务栏图标上显示播放进度，播放为绿色进度条，暂停时变为暂停状态；返回主页时清除进度。
- **Windows 10 音量弹窗**：通过 SMTC 发布当前音频的标题、歌手、专辑、封面、播放状态与时间轴，调节系统音量时左上角音量弹窗右侧显示正在播放的内容与封面，并可直接控制上一首 / 播放暂停 / 下一首。
- **Windows 11 快捷设置（Win+A）**：使用同一套 SMTC 媒体会话，Windows 11 快捷设置顶部媒体卡片可显示标题、歌手、封面、进度条和播放控制，并支持系统媒体键与在系统界面中拖动进度。
- **视频也可作为媒体会话**：打开视频时同样发布标题、规格信息、封面（优先原封面，没有封面时后台截取当前画面）与时间轴。
- 任务栏与系统媒体集成基于 Windows 10 / 11 原生接口，在非 Windows 环境或组件不可用时自动降级为空操作，不影响播放器其他功能。

### 全格式与高画质

- **157 种扩展名（74 种音频 + 83 种视频）**，参考 PotPlayer 常见关联格式并结合内置 libmpv / FFmpeg 的解封装、解码能力整理：
  - 音频：MP3、FLAC、WAV、Wave64、AAC、M4A / M4B / M4P、OGG、OGA、Opus、APE、WavPack、TTA、TAK、DSF / DFF、AC-3、E-AC-3、DTS / DTS-HD、TrueHD、MKA、CAF、AU、ADTS、M4A 等；
  - 视频：MP4、MKV、MOV、AVI、WMV、ASF、FLV、F4V、WebM、MPG / MPEG、VOB、TS / M2TS / MTS / M2T、3GP / 3G2、OGV / OGM、RM / RMVB、MXF、DV、NUT、WTV、DVR-MS、Y4M、IVF、H.264 / H.265(HEVC) / AV1 / VP9 裸流等。
- 支持 H.264、H.265 / HEVC（含 10bit）、AV1、VP9、MPEG-2/4、VC-1 等编码高码率文件。
- 按原始分辨率解码显示，不做额外压缩；实测 3840×2160 @ 120fps H.264 与 3840×2160 @ 30fps HEVC 10bit HDR10（PQ / HLG）播放与色调映射。
- 支持杜比视界（Dolby Vision）检测与色调映射开关；最终 HDR 观感取决于显卡、驱动与显示设备，默认映射到 SDR 显示。
- 少数依赖 PotPlayer 私有解码器或商业授权解码器的格式变体（例如部分 RealAudio 变体、部分 DTS-HD 扩展或加密封装）不在 FFmpeg 开源解码范围内，能否播放取决于内置 FFmpeg 是否包含对应解码器；遇到不支持的编码时播放器会给出打开失败提示，不会崩溃。
- 硬件解码由 libmpv 配置，可按文件或全局在设置与快捷面板切换。

### 设置中心

七个页面：**通用 / 均衡器 / 字幕 / 音频调节 / 视频调节 / 字幕重置 / 关于与更新**。

- **通用**：视频续播（仅视频）；记录最近打开的音视频；截图包含字幕、截图目录（默认 `图片\Zero Player`）；四种播放模式选择；文件关联支持“全选 / 全部选 / 全部取消 / 全选音频 / 全选视频”和逐格式勾选（**音频 74 种、视频 83 种，共 157 种**），以当前用户 `HKCU` 方式写入“打开方式”，不抢占其他播放器默认地位。底部控制栏自动隐藏已改为固定行为，不再提供开关。
- **均衡器**：独立五段均衡器页面，默认开启，无启用开关；60Hz / 230Hz / 910Hz / 3.6kHz / 14kHz 五段增益与恢复默认。
- **字幕**：自动加载、字号、延迟、底部边距、描边、字体、颜色与描边颜色等全局默认值。
- **音频调节**：输出设备、单声道合并、音量均衡、音频延迟、默认倍速等全局默认值；当前音量统一由播放页音量按钮 / 滑块调节并自动保存。
- **视频调节**：画面比例、硬件解码模式、去隔行、去色带、运动平滑、HDR / 杜比视界色调映射与色调映射算法。
- **字幕重置**：字幕重置（初始化）、重置均衡器、重置音频调节、重置视频调节与恢复全部默认设置（初始化）。
- **关于与更新**：版本信息、Windows 任务栏与系统媒体集成说明、内核能力、仓库地址、手动检查更新、许可与联系方式。

### 自动检查更新

- 每次启动在后台检查两个仓库的最新 Release，按语义化版本比较；有新版本时弹出提示窗口，展示版本号、发布时间、安装包名 / 大小与完整更新内容，询问是否更新。
- 检查顺序：Gitee API → GitHub API → GitHub `latest.json` 静态地址。
- 下载顺序：**优先 Gitee，失败自动切换 GitHub**；显示进度、支持取消与重试；下载完成后校验文件大小与 SHA-256。
- 下载完成后调用安装包静默更新：`ZeroPlayer_vX.Y.Z_Setup.exe /S /UPDATE=1`，安装器结束旧进程、覆盖安装并自动启动新版本。
- 每次发布新版本都会在 Release 说明中写明更新内容，并同步 `CHANGELOG.md` 与仓库内 `latest.json`。

## 系统要求

- Windows 10 或 Windows 11，64 位（x64）
- 支持 OpenGL 3.3 及以上的显卡与驱动（推荐支持 D3D11 硬件解码的显卡以流畅播放 4K 120fps）
- 约 350 MB 磁盘空间（安装后占用随系统组件略有浮动）
- 仅提供安装版；不提供 Windows 7/8、macOS、Linux 或便携版
- Windows 任务栏与系统媒体集成需要 Windows 10 / 11 自带的 WinRT 媒体接口；安装包已内置所需组件

## 从源码运行与构建

### 运行环境

- Python 3.11 / 3.12（64 位）
- 依赖见 [`requirements.txt`](requirements.txt)：PySide6、mutagen、Pillow、requests、PyAV；Windows 另需 `winrt-runtime`、`winrt-Windows.Media.Playback`、`winrt-Windows.Media`、`winrt-Windows.Media.Core`、`winrt-Windows.Storage.Streams`、`winrt-Windows.Foundation`、`winrt-Windows.Foundation.Collections`
- 播放内核：`mpv/libmpv-2.dll`（Windows）或系统 `libmpv.so.1`（Linux 测试环境）

### 源码运行

```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
# 将 libmpv-2.dll 放到 vendor\mpv-lib\libmpv-2.dll
python main.py
```

`vendor/` 目录不提交到 Git（含 100 MB 以上的 `libmpv-2.dll`），请从 mpv 官方 Windows 构建（mpv-win64 / libmpv）获取 `libmpv-2.dll` 并放到 `vendor/mpv-lib/libmpv-2.dll`。Linux 开发测试时可安装系统 `libmpv2` 并使用 `xvfb-run` 无头运行测试探针。

### Windows 打包与安装包

```powershell
pip install pyinstaller
pyinstaller packaging\zero_player.spec --noconfirm --clean
makensis packaging\installer.nsi
```

- PyInstaller 生成 `dist\ZeroPlayer\`（onedir，入口 `main.py`，内置 `assets/`、`mpv\libmpv-2.dll` 与 WinRT 媒体组件）。
- NSIS 生成 `dist\ZeroPlayer_v1.3.0_Setup.exe`；脚本支持静默安装 `/S` 与自动更新模式 `/S /UPDATE=1`。
- 版本号与版本资源需同步更新：`zero_player/__init__.py`、`packaging/version_info.txt`、`packaging/installer.nsi`、`CHANGELOG.md`、`README.md` 与 Release 说明。

### 目录结构

```
zero_player/            应用源码
  ui/                   界面：主题、主界面、播放页、弹层、设置、弹窗
  mpv_lib.py            libmpv 渲染与播放控制封装
  media.py              标签 / 封面 / 视频封面截帧 / 主色提取
  lrc.py                LRC 解析与歌词时间轴
  library.py            媒体库与播放记录
  updater.py            双仓库更新检查与 Gitee→GitHub 下载
  win_assoc.py          Windows 当前用户文件关联
  windows_integration.py Windows 任务栏缩略图按钮、进度条与 SMTC 系统媒体集成
  formats.py            音视频扩展名清单（74 + 83 = 157）
  playmode.py           四种播放模式定义、图标与显示名称
assets/                 应用图标、Logo、安装器侧栏图、任务栏按钮图标等
samples/                自制测试音频、视频、LRC 与字幕
scripts/make_assets.py  图标与安装器素材生成脚本
packaging/              PyInstaller spec、版本资源、NSIS 安装脚本
docs/                   测试报告与界面截图
```

## 测试与验证

- **Windows 真机验证（v1.3.0）**：在本机 Windows 10 64 位、Python 3.12.10 + PySide6 6.12.1 环境运行源码自动化探针 `probe_v130.py`（退出码 0），逐项验证：
  - 音频播放中控制栏自动隐藏、移动鼠标/触发活动后显示、鼠标停回内容区后再次自动隐藏；暂停时短暂显示随后同样自动隐藏；视频播放与暂停同样自动隐藏；
  - 设置中心通用页已无“非全屏时自动隐藏控制栏”开关，默认设置与配置迁移后不再存在 `auto_hide_controls` 项；旧版 `schema=1` 文件关联自动合并为 157 个格式；
  - 文件关联页显示“已关联 157 / 157 个格式”“音频 74 / 74”“视频 83 / 83”；
  - 歌词为整行平滑放大：当前句 `17px → 27px`、约 0.42 秒缓出；切行滚动 760ms InOutCubic；捕获到过渡中间态（新句强调度约 0.47 时上一行同步缩小淡出），不再逐字高亮；
  - 用 ffmpeg 生成 34 个真实媒体文件（覆盖 3GP、AC-3、ADTS、AU、AVI、CAF、DTS、E-AC-3、F4V、FLV、H.264/H.265 裸流、IVF、M2TS、M4B、M4P、M4V、MKA、MKV、MOV、MPG、NUT、OGA、OGV、Opus、TS、TTA、VOB、Wave64、WAVE、WebM、WMV、WV、Y4M 等），逐个用播放器打开并确认开始播放，34 / 34 通过；
  - 设置中心 7 页正常、关于页显示 Version 1.3.0 / Build 2027.01.01；版本递增并同步 CHANGELOG、README、Release 说明。
- **Windows 真机历史验证（v1.2.0）**：任务栏缩略图按钮、任务栏进度、SMTC 会话元数据 / 封面 / 时间轴、音量按钮与滑块、QQ 音乐风格播放模式、分栏快捷设置、逐字歌词与无封面无歌词居中布局（v1.3.0 已将逐字歌词改为逐行平滑放大）。
- **Windows 真机历史验证（v1.1.0 / v1.0.1）**：无边框窗口、返回主页、顶栏齿轮设置、快捷设置与设置中心重排、四种播放模式逻辑；覆盖安装与内置 libmpv 加载；4K 120fps 与 HEVC 10bit HDR10 样片播放。
- 硬件解码驱动在虚拟化测试环境中未能启用，实际硬解与 HDR 屏幕输出仍取决于用户的 Windows 显卡与驱动环境。
- 详细测试项目、结果与已知限制见 [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md)。

## 版本与更新日志

- 当前版本：**v1.3.0**（2027-01-01）
- 完整更新内容见 [`CHANGELOG.md`](CHANGELOG.md)
- Release 页面说明：<https://gitee.com/zeroapp/zero-player/releases> · <https://github.com/doubao30/zero-player/releases>

## 许可

- 本软件源码：MIT License，见 [`LICENSE`](LICENSE)
- 第三方组件：见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)
