# Zero Player 播放器

<p>
  <img src="assets/zero_player.ico" width="72" alt="Zero Player 图标" align="left" hspace="12">
  <strong>Zero Player</strong> 是一款面向 Windows 10 / 11（64 位）的简约本地音视频播放器。<br>
  基于 <strong>libmpv + FFmpeg + PySide6</strong>，只有安装版，专注“打开即播、格式不挑、界面干净”。
</p>

<br clear="all">

- 最新版本：**v1.1.0**（2027-01-01）
- 安装包：`ZeroPlayer_v1.1.0_Setup.exe`
- 仓库地址：Gitee <https://gitee.com/zeroapp/zero-player> · GitHub <https://github.com/doubao30/zero-player>
- 联系邮箱：z18126222832@iCloud.com

## 下载与安装

前往 Release 页面下载 `ZeroPlayer_v1.1.0_Setup.exe`：

- Gitee：<https://gitee.com/zeroapp/zero-player/releases/download/v1.1.0/ZeroPlayer_v1.1.0_Setup.exe>
- GitHub：<https://github.com/doubao30/zero-player/releases/download/v1.1.0/ZeroPlayer_v1.1.0_Setup.exe>

双击安装包，按向导完成安装；从旧版本升级时直接覆盖安装即可，个人媒体库、播放记录与设置会保留。默认安装到 `C:\Program Files\Zero Player`，创建桌面与开始菜单快捷方式。仅支持 Windows 10 / 11 64 位，不提供便携版或其他系统版本。安装包暂未进行商业代码签名，SmartScreen 提示时请选择“更多信息 → 仍要运行”。

> v1.1.0 更新：无边框窗口与顶栏“返回主页”、精简音频页顶部重复信息、设置中心与快捷设置重排为「均衡器 / 字幕 / 音频调节 / 视频调节 / 字幕重置（初始化）」，并新增随机播放 / 单曲循环 / 顺序播放 / 列表循环四种播放模式。

## 界面预览

所有截图均由实际运行的 Zero Player 在 Windows 环境截取，完整合集见 [`docs/screenshots/`](docs/screenshots/)。

### Windows 真机实测（v1.1.0）

以下为 v1.1.0 在 Windows 上实际运行的新版界面（浅色主题展示）：

| 无边框主界面（顶栏齿轮设置） | 音频播放（顶栏返回主页，无重复信息条） |
| --- | --- |
| ![主界面](docs/screenshots/windows_v1.1.0/01_home_v1.1.0.png) | ![音频播放](docs/screenshots/windows_v1.1.0/02_audio_v1.1.0.png) |

| 视频控制栏（含播放模式按钮） | 音乐快捷设置 · 音频调节 |
| --- | --- |
| ![视频控制栏](docs/screenshots/windows_v1.1.0/08_video_v1.1.0.png) | ![音频调节](docs/screenshots/windows_v1.1.0/04_audio_quick_audio_adjust.png) |

| 音乐快捷设置 · 均衡器 | 音乐快捷设置 · 播放模式 |
| --- | --- |
| ![均衡器](docs/screenshots/windows_v1.1.0/05_audio_quick_equalizer.png) | ![播放模式](docs/screenshots/windows_v1.1.0/06_audio_quick_play_mode.png) |

| 视频快捷设置 · 视频调节（画面亮度等） | 视频快捷设置 · 字幕与播放模式 |
| --- | --- |
| ![视频调节](docs/screenshots/windows_v1.1.0/12_video_quick_video_adjust.png) | ![字幕与播放模式](docs/screenshots/windows_v1.1.0/13_video_quick_subtitle_playmode.png) |

| 视频快捷设置 · 字幕重置（初始化） | 设置中心 · 字幕重置（初始化） |
| --- | --- |
| ![快捷字幕重置](docs/screenshots/windows_v1.1.0/14_video_quick_subtitle_reset.png) | ![设置字幕重置](docs/screenshots/windows_v1.1.0/20_settings_subtitle_reset.png) |

| 设置中心 · 通用与播放模式 | 设置中心 · 视频调节 |
| --- | --- |
| ![设置通用](docs/screenshots/windows_v1.1.0/15_settings_general.png) | ![设置视频调节](docs/screenshots/windows_v1.1.0/19_settings_video.png) |

### 历史版本截图（v1.0.1 真机与旧版浅色自动化）

| 主界面（简约浅色 · 有内容） | 主界面（空） |
| --- | --- |
| ![主界面有内容](docs/screenshots/02_home_populated.png) | ![主界面空状态](docs/screenshots/01_home_empty.png) |

| 音频播放页（封面同色系背景） | 音频时间轴悬停：时间 + 歌词 |
| --- | --- |
| ![音频页](docs/screenshots/03_audio_echoes.png) | ![音频悬停歌词](docs/screenshots/04_audio_hover_lyric.png) |

| 双语 LRC 歌词（《雨落长街》） | 无标签 / 无封面（只显示文件名） |
| --- | --- |
| ![双语歌词](docs/screenshots/05_audio_rain_bilingual.png) | ![无标签音频](docs/screenshots/06_audio_notag_placeholder.png) |

| 视频播放：字幕 + 半透明控制栏 + 左侧截取画面 | 播放中控制栏自动隐藏 |
| --- | --- |
| ![视频播放](docs/screenshots/08_video_ep01_subtitle.png) | ![控制栏自动隐藏](docs/screenshots/09_video_ep01_controls_hidden.png) |

| 视频时间轴悬停：时间 + 上方缩略图 | 选集弹层 |
| --- | --- |
| ![视频缩略图预览](docs/screenshots/10_video_hover_thumbnail.png) | ![选集弹层](docs/screenshots/16_video_playlist.png) |

| 音乐模式快捷设置：直达“音频调节” | 视频模式快捷设置：默认“画面调节” |
| --- | --- |
| ![音乐快捷调节](docs/screenshots/07_audio_quick_adjust.png) | ![视频快捷调节](docs/screenshots/11_video_quick_adjust_video.png) |

| 视频模式 · 音频调节页签 | 视频模式 · 字幕页签 |
| --- | --- |
| ![视频模式音频调节](docs/screenshots/12_video_quick_adjust_audio.png) | ![视频模式字幕设置](docs/screenshots/13_video_quick_adjust_subtitle.png) |

| 画面比例 4:3（实时生效） | 画面比例 1:1（实时生效） |
| --- | --- |
| ![4:3 画面比例](docs/screenshots/14_video_aspect_4_3.png) | ![1:1 画面比例](docs/screenshots/15_video_aspect_1_1.png) |

| 4K 120fps 超清测试片 | HEVC 10bit HDR10 测试片 |
| --- | --- |
| ![4K 120fps](docs/screenshots/17_video_4k120.png) | ![HDR10](docs/screenshots/18_video_hdr10.png) |

| 设置 · 通用 | 设置 · 文件关联（音频 59 项 / 视频 61 项） |
| --- | --- |
| ![设置通用](docs/screenshots/21_settings_general.png) | ![文件关联](docs/screenshots/23_settings_associations_video.png) |

| 设置 · 音频与五段均衡器 | 设置 · 视频 |
| --- | --- |
| ![设置音频](docs/screenshots/25_settings_audio_equalizer.png) | ![设置视频](docs/screenshots/26_settings_video.png) |

| 设置 · 字幕 | 设置 · 关于与更新 |
| --- | --- |
| ![设置字幕](docs/screenshots/28_settings_subtitle.png) | ![设置关于](docs/screenshots/30_settings_about_update.png) |

| 自动更新：发现新版本 | 自动更新：优先 Gitee 下载 |
| --- | --- |
| ![发现新版本](docs/screenshots/31_update_available.png) | ![更新下载](docs/screenshots/32_update_downloading.png) |

> 更新弹窗截图使用模拟的 v1.2.0 发布数据展示“发现新版本 / 下载中 / 失败重试”界面状态，不代表已发布该版本。

## 功能特性

### 主界面与交互

- 双击直接打开媒体文件；没有打开文件时显示主界面。
- 主界面分“**最近打开音频：**”与“**最近打开视频：**”两个板块：音频卡片上方为正方形封面（无封面用默认正方形），下方为名称；视频卡片保持原始宽高比，优先显示原封面，没有封面时自动截取上次播放位置的画面作为封面。
- 无边框窗口，只保留应用内自绘标题栏（支持拖动、双击最大化、边缘拖动缩放），不再显示原生白色标题栏；右上角为齿轮设置入口，鼠标悬停展开显示“设置”，进入播放页后隐藏顶栏设置入口，由底部齿轮打开。
- 播放页顶栏在「打开文件」右侧提供「返回主页」按钮；音频页不再显示返回箭头和重复的顶部歌名 / 规格信息条。
- 默认简约浅色界面并跟随系统浅色 / 深色模式；音频页背景根据当前封面 / 专辑主色生成同色系渐变与柔光。

### 音频播放

- 自动读取 ID3 / FLAC / MP4 / OGG 等音频标签（歌名、歌手、专辑、年份、风格、曲目、采样率、位深、格式）及内嵌封面；无标签时仅用文件名，无封面时显示默认正方形。
- 左侧正方形封面 + 信息（第一行歌名、第二行歌手、第三行专辑，其后年份等其他信息）；右侧竖向滚动歌词。
- 自动搜索同目录同名 `.lrc`，支持单语与同时间戳双语歌词，按时间逐行高亮居中滚动；无 LRC 时不加载歌词并显示占位提示。
- 音频不记录播放进度，每次打开从头播放。

### 视频播放

- 自动搜索同目录同名外挂字幕（`.srt / .ass / .ssa / .vtt / .sup / .sub`），也支持内嵌字幕与手动加载；控制栏最左侧“字幕”方框按钮可切换 / 关闭。
- 自动记录播放进度：下次打开从上次位置继续并提示“已从 mm:ss 继续播放”；播放结束后按当前播放模式处理（随机播放 / 单曲循环 / 顺序播放 / 列表循环）。
- 控制栏默认自动隐藏（半透明深色底 + 白色按钮）：鼠标移动或点击屏幕重新显示；单击切换播放 / 暂停，双击切换全屏，右键打开菜单。
- 居中播放 / 暂停，两侧为上一集 / 下一集、快退 15 秒、快进 30 秒；右侧为“画面”“倍速”“播放模式”“选集”与设置。
- 四种播放模式：随机播放（当前文件夹列表内随机选择下一项且避免重复当前文件）、单曲循环、顺序播放、列表循环（当前文件夹内循环）。
- 倍速 0.5×–8.0× 连续无级调节。
- 左侧悬浮“截取画面”按钮（相机图标 + 下方小字 `zero player`），默认以无损 PNG 保存到系统“图片\Zero Player”，可选择是否包含字幕。
- 进度条悬停：视频在上方小框显示对应画面缩略图与时间、分辨率 / 帧率角标；音频显示当前时间，有歌词时同时显示该时间点歌词。

### 快捷调节弹层（音乐 / 视频模式分离）

- **四种播放模式**：随机播放、单曲循环、顺序播放、列表循环；音乐与视频快捷设置、完整设置中心均可切换，播放页底部控制栏直接显示当前模式。
- **音乐模式**：点击底部“声音”打开，页签为「音频 / 音频调节 / 均衡器 / 播放」，默认进入“音频调节”。
  - 音频：输出设备、音轨、单声道合并、音量。
  - 音频调节：音量均衡、音频延迟、五段均衡器摘要与入口。
  - 均衡器：启用开关、五段均衡器（60Hz / 230Hz / 910Hz / 3.6kHz / 14kHz）与恢复默认。
  - 播放：随机播放、单曲循环、顺序播放、列表循环。
- **视频模式**：点击底部“画面”打开，页签为「音频 / 音频调节 / 均衡器 / 视频调节 / 字幕 / 字幕重置」，默认进入“视频调节”；画面、声音、字幕与均衡器明确分开。
  - 音频 / 音频调节 / 均衡器：与音乐模式一致。
  - 视频调节：画面比例（原始比例、16:9、16:10、4:3、21:9、2.35:1、1:1、9:16）、视频轨道、硬件解码（自动 / D3D11VA / DXVA2 / NVDEC / 关闭等）、去隔行、去色带、运动平滑、HDR / 杜比视界色调映射、色调映射算法、亮度 / 对比度 / 饱和度 / 伽马微调与恢复默认。
  - 字幕：字幕轨道、加载外挂字幕、关闭字幕、字号、延迟、底部边距、描边粗细、字体、颜色、描边颜色，并可直接切换四种播放模式。
  - 字幕重置：一键执行字幕重置（初始化），以及分别重置均衡器、音频调节、视频调节或初始化全部快捷设置。

### 全格式与高画质

- 120 种扩展名（59 种音频 + 61 种视频），由 libmpv / FFmpeg 统一解封装与解码：MP3、FLAC、WAV、AAC、M4A、OGG、Opus、APE、WAVPack、DSF/DFF、MKV、MP4、MOV、AVI、WMV、FLV、WebM、TS、M2TS、RMVB 等。
- 支持 H.264、H.265 / HEVC（含 10bit）、AV1、VP9、MPEG-2/4、VC-1 等编码高码率文件。
- 按原始分辨率解码显示，不做额外压缩；实测 3840×2160 @ 120fps H.264 与 3840×2160 @ 30fps HEVC 10bit HDR10（PQ / HLG）播放与色调映射。
- 支持杜比视界（Dolby Vision）检测与色调映射开关；最终 HDR 观感取决于显卡、驱动与显示设备，默认映射到 SDR 显示。
- 硬件解码由 libmpv 配置，可按文件或全局在设置与快捷面板切换。

### 设置中心

七个页面：**通用 / 均衡器 / 字幕 / 音频调节 / 视频调节 / 字幕重置 / 关于与更新**。

- **通用**：非全屏时播放中自动隐藏控制栏（默认开启）；视频续播（仅视频）；记录最近打开的音视频；截图包含字幕、截图目录（默认 `图片\Zero Player`）；播放模式选择；文件关联：支持“全选 / 全部选 / 全部取消 / 全选音频 / 全选视频”和逐格式勾选（音频 59 种、视频 61 种），以当前用户 `HKCU` 方式写入“打开方式”，不抢占其他播放器默认地位。
- **均衡器**：独立五段均衡器页面，含启用开关、五段增益滑块与恢复默认提示。
- **字幕**：自动加载、字号、延迟、底部边距、描边、字体、颜色与描边颜色等全局默认值。
- **音频调节**：默认音量、启动播放、自动加载歌词、单声道合并、音量均衡、音频延迟、输出设备、默认倍速等全局默认值。
- **视频调节**：画面比例、硬件解码模式、去隔行、去色带、运动平滑、HDR / 杜比视界色调映射与色调映射算法。
- **字幕重置**：弹幕 / 字幕重置（初始化）、重置均衡器、重置音频调节、重置视频调节与恢复全部默认设置（初始化）。
- **关于与更新**：版本信息、内核能力、仓库地址、手动检查更新、许可与联系方式。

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

## 从源码运行与构建

### 运行环境

- Python 3.11 / 3.12（64 位）
- 依赖见 [`requirements.txt`](requirements.txt)：PySide6、mutagen、Pillow、requests、PyAV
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

- PyInstaller 生成 `dist\ZeroPlayer\`（onedir，入口 `main.py`，内置 `assets/` 与 `mpv\libmpv-2.dll`）。
- NSIS 生成 `dist\ZeroPlayer_v1.1.0_Setup.exe`；脚本支持静默安装 `/S` 与自动更新模式 `/S /UPDATE=1`。
- 版本号与版本资源需同步更新：`zero_player/__init__.py`、`packaging/version_info.txt`、`packaging/installer.nsi`、`CHANGELOG.md`、`README.md` 与 Release 说明。

### 目录结构

```
zero_player/            应用源码
  ui/                   界面：主题、主界面、播放页、弹层、设置、弹窗
  mpv_lib.py            libmpv 渲染与播放控制封装
  media.py              标签 / 封面 / 视频封面截帧 / 主色提取
  lrc.py                LRC 解析与歌词同步
  library.py            媒体库与播放记录
  updater.py            双仓库更新检查与 Gitee→GitHub 下载
  win_assoc.py          Windows 当前用户文件关联
  formats.py            音视频扩展名清单（59 + 61）
  playmode.py           四种播放模式定义与显示名称
assets/                 应用图标、Logo、安装器侧栏图、勾选资源
samples/                自制测试音频、视频、LRC 与字幕
scripts/make_assets.py  图标与安装器素材生成脚本
packaging/              PyInstaller spec、版本资源、NSIS 安装脚本
docs/                   测试报告与界面截图
```

## 测试与验证

- 在 Linux 无头 Xvfb 环境（1440×900，libmpv 系统库）完成自动化端到端测试：主页、音频标签 / 封面 / 双语歌词、视频 4K 120fps / HDR10、字幕自动加载、时间轴悬停缩略图与歌词、画面比例实时生效、视频续播与音频不记进度、快捷调节弹层模式区分、设置七页、播放模式与更新弹窗状态等。
- **Windows 真机验证（v1.1.0）**：在本机 Windows Python 3.12.10 + PySide6 6.12.1 环境实际运行新版界面并完成自动化探针验证：无边框窗口（无原生白标题栏）、顶栏「返回主页」、播放页隐藏顶栏设置按钮、音频页移除重复标题/规格条；音乐快捷设置 4 个页签与视频快捷设置 6 个页签正常切换；设置中心 7 个页面正常显示；四种播放模式、随机避免重复当前项、单曲重播、列表循环与顺序停止逻辑通过测试；音频与视频正常播放，控制栏含播放模式按钮。
- **Windows 11 真机历史验证（v1.0.1）**：实测覆盖安装 v1.0.0 → v1.0.1 退出码 0，日志确认从 `C:\Program Files\Zero Player\_internal\mpv\libmpv-2.dll` 成功加载播放内核；MP3 音频（封面、滚动歌词）与 H.264 视频（外挂字幕）正常播放，控制栏可唤出并自动隐藏；4K 120fps 与 HEVC 10bit HDR10 样片可正常打开并保持响应。旧版截图见 [`docs/screenshots/windows_v1.0.1/`](docs/screenshots/windows_v1.0.1/)，新版真机截图见 [`docs/screenshots/windows_v1.1.0/`](docs/screenshots/windows_v1.1.0/)。
- 硬件解码驱动在本次虚拟化测试环境中未能启用，实际硬解与 HDR 屏幕输出仍取决于用户的 Windows 显卡与驱动环境。
- 详细测试项目、结果与已知限制见 [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md)。

## 版本与更新日志

- 当前版本：**v1.1.0**（2027-01-01）
- 完整更新内容见 [`CHANGELOG.md`](CHANGELOG.md)
- Release 页面说明：<https://gitee.com/zeroapp/zero-player/releases> · <https://github.com/doubao30/zero-player/releases>

## 许可

- 本软件源码：MIT License，见 [`LICENSE`](LICENSE)
- 第三方组件：见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)
