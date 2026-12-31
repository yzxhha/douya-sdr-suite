# 豆芽SDR套件 · douya-sdr-suite

一款**完全独立**的跨平台 SDR（软件定义无线电）全功能套件。Windows 桌面版与安卓版共享同一套 C 语言 DSP 核心与解码逻辑，功能覆盖并超越 SDRSharp、HDSDR、SDR++、SDRAngel、GQRX、CubicSDR 的主要能力。

![版本](https://img.shields.io/badge/version-1.0.1-blue)
![许可](https://img.shields.io/badge/license-MIT-green)
![语言](https://img.shields.io/badge/language-中文%20%7C%20English-lightgrey)
![测试](https://img.shields.io/badge/tests-149%20passed-brightgreen)

- 语言：仅简体中文与 English（四级切换）
- 许可：MIT
- 平台：Windows 桌面版（Python 3.10+ / tkinter + matplotlib）、安卓版（Kotlin + Jetpack Compose + JNI）

## 下载即用：exe 与 APK

已经打包好的两个成品程序都在 [Releases](https://github.com/yzxhha/douya-sdr-suite/releases/latest) 里，**无需安装 Python、无需编译，下载后直接运行**：

| 平台 | 程序 | 直接下载 | 大小 | 说明 |
|------|------|----------|------|------|
| Windows 10/11 x64 | **桌面版 exe** | [douya-sdr-suite-1.0.1-windows-x64.exe](https://github.com/yzxhha/douya-sdr-suite/releases/download/v1.0.1/douya-sdr-suite-1.0.1-windows-x64.exe) | 72.8 MB | 单文件免安装，双击启动即出主界面；内置 Python 运行时与全部依赖，可加 `--lang=en_US` 切英文 |
| Android 7.0+（API 24+） | **安卓版 APK** | [douya-sdr-suite-1.0.1-android.apk](https://github.com/yzxhha/douya-sdr-suite/releases/download/v1.0.1/douya-sdr-suite-1.0.1-android.apk) | 18.3 MB | 支持 arm64-v8a / armeabi-v7a / x86_64，传手机点开安装即用（debug 签名，安装时允许“未知来源”） |

- exe SHA-256：`df8868e43f3cf2c020ae0908939ba8a38efcbf3e5fbb293352995fb896da6319`
- APK SHA-256：`988307626ba31aeb0a33a27aea34119ae3dfe386c4195bc6c56969a253c01e22`

> 两个程序共用同一份 C 语言 DSP 核心与解码逻辑：桌面版走 `libdspcore`，安卓版通过 JNI 加载 `libdspcore.so`。

## 17 个功能模块

| # | 模块 | 核心能力 |
|---|------|----------|
| 1 | 频谱显示 | FFT 频谱、五种平均、RBW/VBW、峰值搜索、滚轮缩放、拖动平移、框选放大、单击调谐、频段着色 |
| 2 | 瀑布图 | 五种配色、速度 1~100、深度 64~2048、点击调谐 |
| 3 | 解调 | WFM/NFM/AM/USB/LSB/CW/RTTY/RAW，带宽、音频滤波、静噪、AGC、自动陷波 |
| 4 | S 表 | 条形与弧形双显示、峰值锁定、门限线、dBm↔S 值 |
| 5 | 解码器 | RDS、POCSAG、ADS-B、ACARS、APRS、DCF77、气象传真、DMR/P25/D-STAR |
| 6 | 录音与回放 | WAV 录制、播放、变速、进度拖动 |
| 7 | IQ 录制与回放 | `.cs16` 落盘、元信息 JSON、频谱重绘、任意定位 |
| 8 | Q 语言 | 111 条 Q 码、中英释义、反向推荐、收藏、HTML/PDF 导出 |
| 9 | 语音识别 | 本地 Whisper 转写、流式输出、日志保存 |
| 10 | 地图与覆盖圈 | 七图层、瓦片缓存、五色阶覆盖圈、KML/GeoJSON 导出 |
| 11 | 卫星跟踪 | TLE 管理、过境预报（含 J2 摄动）、自动调谐、自动 IQ 录制 |
| 12 | 信号热力图 | 时间-频率热度、PNG/HTML 导出、从 IQ 离线生成 |
| 13 | 音频增强 | 10 段均衡、压缩器、限幅器、谱减/维纳降噪 |
| 14 | 定时任务 | 时间窗扫描、跨零点、每日/单次、持久化、后台 tick |
| 15 | 插件系统 | `plugin.json` 清单、受限 API、启用开关、插件市场 |
| 16 | 在线服务 | EiBi、呼号查询、TLE、OpenSky、APRS.fi、世界时间、地图瓦片、版本检查、DMR ID |
| 17 | 设备与扫描 | 20 型设备识别、热插拔、设备配置隔离、区间扫描 |

## 快速开始

```bash
pip install -r requirements.txt
cd 源代码
python 主程序/main_windows.py            # 可加 --lang=en_US 指定英文
```

编译 C DSP 核心（Windows 用 MinGW，Linux/macOS 用 make）：

```bash
cd 源代码/c核心 && make                  # 输出 libdspcore.so / libdspcore.dll
```

安卓版（需要 JDK 17 + Android SDK 34 + NDK 26.1.10909125 + CMake 3.22.1 + Gradle 8.7，
仓库未附带 gradle wrapper；**工程路径不要含中文**，否则 AGP 会直接拒绝构建）：

```bash
cd 安卓 && gradle :app:assembleDebug     # 产物：app/build/outputs/apk/debug/app-debug.apk
gradle connectedAndroidTest              # 真机插桩测试
```

## 测试

```bash
python -m unittest discover -s 测试 -v   # 149 项，覆盖 DSP、驱动、解码、录放、地图、定时、i18n、UI 逻辑、安卓工程
python 部署/test_all.py -v
```

## 目录

```
源代码/     桌面版 Python 源码（c核心/通用/locales/dsp处理/解码器/主程序 …）
安卓/       Kotlin + Compose 工程与 JNI 桥接（复用 源代码/c核心/dsp_core.c）
测试/       11 个测试文件
打包配置/   PyInstaller spec ×2、NSIS 安装脚本 ×2
部署/       一键构建、一键测试、推送 GitHub、Whisper 模型下载
文档/       README.md（详细中文）、README_EN.md（English）、CHANGELOG.md
资源/       make_icon.py（生成 ico/png 图标）
```

## 更多文档

- 详细中文说明：[文档/README.md](文档/README.md)
- English documentation: [文档/README_EN.md](文档/README_EN.md)
- 变更日志：[文档/CHANGELOG.md](文档/CHANGELOG.md)

## 许可

MIT License，见 [LICENSE](LICENSE)。
