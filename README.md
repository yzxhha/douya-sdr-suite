# 豆芽SDR套件 · douya-sdr-suite

一款**完全独立**的跨平台 SDR（软件定义无线电）全功能套件。Windows 桌面版与安卓版共享同一套 C 语言 DSP 核心与解码逻辑，功能覆盖并超越 SDRSharp、HDSDR、SDR++、SDRAngel、GQRX、CubicSDR 的主要能力。

![版本](https://img.shields.io/badge/version-1.0.2-blue)
![许可](https://img.shields.io/badge/license-MIT-green)
![语言](https://img.shields.io/badge/language-中文%20%7C%20English-lightgrey)
![测试](https://img.shields.io/badge/tests-151%20passed-brightgreen)

- 语言：仅简体中文与 English（四级切换）
- 许可：MIT
- 平台：Windows 桌面版（Python 3.10+ / tkinter + matplotlib）、安卓版（Kotlin + Jetpack Compose + JNI）

## 下载即用：exe 与 APK

已经打包好的两个成品程序都在 [Releases](https://github.com/yzxhha/douya-sdr-suite/releases/latest) 里，**无需安装 Python、无需编译，下载后直接运行**：

| 平台 | 程序 | 文件名 | 说明 |
|------|------|--------|------|
| Windows 10/11 x64 | **桌面版 exe** | `douya-sdr-suite-1.0.2-windows-x64.exe` | 单文件免安装，约 73 MB，双击启动即出主界面；内置 Python 运行时与全部依赖，可加 `--lang=en_US` 切英文 |
| Android 7.0+（API 24+） | **安卓版 APK** | `douya-sdr-suite-1.0.2-android.apk` | 约 18 MB，支持 arm64-v8a / armeabi-v7a / x86_64，传手机点开安装即用（debug 签名，安装时允许“未知来源”） |

> 两个程序共用同一份 C 语言 DSP 核心与解码逻辑：桌面版走 `libdspcore`，安卓版通过 JNI 加载 `libdspcore.so`。

## 1.0.2 界面与设备改动（本次重点）

- **按钮更好点**：启动 / 停止 / 扫描 / 设备四个主按钮加大加高（最小点击高度约 34px），"启动"用高对比底色；设备按钮常驻工具栏，不用先翻菜单。
- **面板不再被裁切**：左栏改为可滚动容器（鼠标停在哪都能滚），窗口尺寸按内容与屏幕取折中并限制最小尺寸；右栏 11 个功能页改为"下拉选择 + ◀ ▶ 箭头"，彻底避免标签条把后几个页面挤没。每个功能页再套一层滚动容器：内容比侧栏宽/高时自动出现横竖滚动条，装得下时滚动条自动隐藏，**任何参数都不会被窗口边缘吃掉**。
- **频谱/瀑布铺满整块画布**：修掉了 matplotlib 画布不随窗口缩放的老问题——缩放时按真实像素重算图幅并重绘，画布底色跟随主题，不再出现白色方块或边缘留白。
- **空频谱不再是一块白板**：首屏画出噪底 + 操作提示"点工具栏「设备」选择设备，或按「启动」开始接收"，坐标轴自动避让标签。
- **设备识别扩到 32 款内置型号**：RTL-SDR 全系（含 Nooelec、Terrratec）、Airspy / HF+ / HF+ Discovery、HackRF One / PortaPack、SDRplay RSP 系列、LimeSDR、ADALM-PLUTO、bladeRF、Funcube、Ettus USRP B200/B210、SoftRock、FX2/FX3 采样器。
- **认不出的也不丢**：VID/PID 未收录但产品名带 SDR/RTL/HackRF/Airspy… 的设备，自动归为"通用 SDR 设备"，交给 SoapySDR 尝试打开。
- **Windows 真实枚举**：通过系统 PnP 设备库（WMI `Win32_PnPEntity`）读取 USB VID/PID，插上就能看见，不必先装 libusb。
- **网络无线电（RTL-TCP）**：设备管理器里"网络设备"可填任意 `host:port`，把树莓派、安卓手机或远端服务器上的 rtl_tcp 接进来当本地 SDR 用。

![主界面 1.0.2](文档/截图/主界面_1.0.2.png)

## 网络无线电怎么用

1. 远端机器装好 rtl_tcp 并启动，例如 `rtl_tcp -a 0.0.0.0 -p 1234`；
2. 豆芽里点工具栏「设备」→「网络设备」→ 填 IP 与端口（默认 1234）→ 连接；
3. 频谱/瀑布/解调全部照常工作，数据走 TCP，本机不需要任何驱动。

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
| 17 | 设备与扫描 | 32 款内置型号 + 通用设备兜底 + RTL-TCP 网络无线电、热插拔、设备配置隔离、区间扫描 |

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
