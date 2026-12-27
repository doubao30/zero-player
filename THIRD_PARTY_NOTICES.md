# 第三方组件与许可说明

Zero Player 播放器（以下简称“本软件”）自身源码以 MIT License 发布，见根目录 `LICENSE`。
本软件在运行与分发时使用或捆绑以下第三方组件，其著作权归各自作者所有：

| 组件 | 用途 | 主要许可 |
| --- | --- | --- |
| Qt 6 / PySide6 | 图形界面与窗口控件 | LGPL-3.0（部分模块为 GPL-3.0） |
| libmpv / mpv | 播放内核、解码、渲染、字幕与音轨 | GPL-2.0-or-later（mpv 默认构建） |
| FFmpeg（随 libmpv 动态链接） | 音视频解封装、解码、滤镜、色彩管理 | LGPL-2.1-or-later（本软件使用的构建启用了 GPL 组件时以 GPL 为准） |
| libplacebo | GPU 渲染、HDR / 杜比视界色调映射 | LGPL-2.1-or-later |
| PyAV | 媒体信息探测与内嵌图片读取 | BSD-3-Clause |
| mutagen | 音频标签与封面读取 | GPL-2.0-or-later |
| Pillow | 封面与缩略图处理 | MIT-CMU |
| requests | 检查更新与下载 | Apache-2.0 |
| PyInstaller | Windows 可执行文件打包 | GPL-2.0-or-later（含 bootloader 例外） |
| NSIS | Windows 安装程序生成 | zlib / LGPL-2.1 |
| fonts / 示例素材 | 测试用示例音视频、封面与截图 | 本项目自制，仅用于测试展示 |

说明：

1. 本软件通过动态链接库（`mpv/libmpv-2.dll`、Qt/PySide6 动态库）调用上述组件；安装目录中的 `libmpv-2.dll` 来自官方 mpv Windows 构建（mpv-win64），其完整许可文本与源码获取方式随附于 mpv 官方项目：
   - mpv：<https://github.com/mpv-player/mpv>
   - FFmpeg：<https://ffmpeg.org/legal.html>
   - libplacebo：<https://code.videolan.org/videolan/libplacebo>
2. 本软件未修改 libmpv、FFmpeg、Qt 或 PySide6 的源代码。
3. 正式公开发布时，可在 Release 区域同时附带本说明以及对应第三方构建的许可文本；如用于商业分发，请自行复核各组件构建选项与许可义务（尤其为 GPL 构建的 libmpv）。
4. 本软件目前未进行商业代码签名；Windows SmartScreen 的“未知发布者”提示不影响程序功能。
