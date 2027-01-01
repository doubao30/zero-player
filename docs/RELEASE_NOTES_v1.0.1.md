## Zero Player v1.0.1

Windows 10 / 11 64 位安装版修复更新。

### 修复与改进

- **修复打开文件提示“播放内核未能加载”**：Windows 安装版的 `libmpv-2.dll` 位于程序目录 `_internal\mpv\`，旧版搜索路径漏掉了该目录；现已优先加载 `_internal\mpv\libmpv-2.dll`，同时兼容 `mpv\` 与源码 `vendor\mpv-lib\`。
- **修复 DLL 依赖目录句柄未保持**：保存 `os.add_dll_directory()` 返回的句柄，避免被回收后依赖库搜索失效。
- **增强诊断日志**：成功加载时记录实际 DLL 路径，失败时把详细原因写入 `%APPDATA%\ZeroPlayer\logs\zero_player.log`。
- 版本号同步升级为 v1.0.1（应用内、exe 版本资源、安装程序与仓库 Release）。

### 验证

- 已在 Windows 11 真机上完成覆盖安装、启动、MP3 / FLAC 音频播放（封面、标签与滚动歌词）、H.264 视频与 SRT 字幕播放、控制栏唤出与自动隐藏测试。
- 4K 120fps 与 HEVC 10bit HDR10 样片可正常打开并保持响应。

### 安装

- 下载 `ZeroPlayer_v1.0.1_Setup.exe` 覆盖安装即可，原有媒体库、播放记录与设置会保留。
- 安装包 SHA-256: a6fa6c6d3f3021024c29cb380b1edda09776636ea372a79bff586fb13ebc2dac
