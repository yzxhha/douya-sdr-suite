# 豆芽SDR套件（douya-sdr-suite）

一款**完全独立**的跨平台 SDR（软件定义无线电）全功能套件。Windows 桌面版与安卓版共享同一套 C 语言 DSP 核心与解码逻辑，功能覆盖并超越 SDRSharp、HDSDR、SDR++、SDRAngel、GQRX、CubicSDR 等主流软件的主要能力。

- 语言：仅简体中文与 English 两种（四级切换机制）
- 许可：MIT
- 仓库：<https://github.com/yzxhha/douya-sdr-suite>
- 版本：1.0.0

---

## 一、17 个功能模块

| # | 模块 | 说明 |
|---|------|------|
| 1 | 频谱显示 | FFT 频谱、五种平均、RBW/VBW、峰值搜索、滚轮缩放、拖动平移、框选放大、单击调谐、频段着色、快照对比 |
| 2 | 瀑布图 | 五种配色（hot/turbo/afmhot/viridis/plasma）、速度 1~100、深度 64~2048、点击调谐 |
| 3 | 解调 | WFM/NFM/AM/USB/LSB/CW/RTTY/RAW 八模式，带宽、音频低通/高通、静噪、AGC、自动陷波、增益 |
| 4 | S 表 | 条形与弧形双显示、峰值锁定、门限线、dBm 与 S 值换算 |
| 5 | 解码器 | RDS、POCSAG、ADS-B、ACARS、APRS、DCF77、气象传真（FAX）、DMR/P25/D-STAR 帧解析 |
| 6 | 录音与回放 | WAV 录音、播放、变速、进度拖动 |
| 7 | IQ 录制与回放 | `.cs16` 交织 IQ 落盘、元信息 JSON、频谱重绘、任意定位 |
| 8 | Q 语言 | 111 条 Q 码、中文/英文释义、反向推荐、收藏、HTML/PDF 导出 |
| 9 | 语音识别 | Whisper 本地转写，流式输出，日志保存 |
| 10 | 地图与覆盖圈 | 七图层、瓦片缓存、覆盖圈五色阶、用户位置标记、KML/GeoJSON 导出 |
| 11 | 卫星跟踪 | TLE 组管理、过境预报（含 J2 摄动）、自动调谐、自动 IQ 录制 |
| 12 | 信号热力图 | 时间-频率二维热度、PNG/HTML 导出、从 IQ 离线生成 |
| 13 | 音频增强 | 10 段均衡、压缩器、限幅器、降噪（谱减/维纳） |
| 14 | 定时任务 | 时间窗扫描、跨零点、每日/单次、持久化、后台 tick |
| 15 | 插件系统 | `plugin.json` 清单、受限 API、启用开关、插件市场 |
| 16 | 在线服务 | EiBi 频率表、呼号查询、TLE 更新、OpenSky、APRS.fi、时间、地图瓦片、版本检查、DMR ID |
| 17 | 设备与扫描 | 20 型 SDR 设备识别、热插拔、设备配置隔离、区间扫描（暂停/跳过弱信号） |

---

## 二、目录结构

```
douya-sdr-suite/
├── 源代码/                      # Python 桌面版源码（中文包名，直接 import）
│   ├── c核心/                   # 共享 C DSP 核心（dsp_core.c/h、Makefile）
│   ├── 通用/                    # 路径、配置、时间、日志
│   ├── locales/                 # 中英语言文件与 i18n 核心（各 473 键）
│   ├── dsp处理/                 # FFT、滤波、AGC、解调、降噪、C 桥接
│   ├── 音频增强/                # 均衡、压缩、限幅、噪声抑制
│   ├── sdr驱动/                 # 设备扫描、RTL-SDR、SoapySDR、模拟源、取数线程
│   ├── 解码器/                  # RDS/POCSAG/ADS-B/ACARS/APRS/DCF77/FAX/DMR
│   ├── q语言/                   # Q 码库与匹配器
│   ├── 语音识别/                # Whisper 封装
│   ├── 录音回放/                # WAV、IQ 录制与回放
│   ├── 地图/                    # 覆盖圈、定位、离线地图、飞机追踪
│   ├── 卫星/                    # 轨道推演与 TLE 更新
│   ├── 热力图/                  # 时间-频率热度生成
│   ├── 定时任务/                # 调度器
│   ├── 插件/                    # 插件加载器与管理器
│   ├── 在线服务/                # 各类在线数据源
│   └── 主程序/                  # 20 个界面文件 + 入口 main_windows.py
├── 安卓/                        # Kotlin + Compose 工程（JNI 调用同一份 C 核心）
├── 测试/                        # 11 个单元测试文件
├── 打包配置/                    # PyInstaller spec × 2、NSIS 脚本 × 2
├── 部署/                        # 一键构建、测试、推送脚本
├── 文档/                        # 本文件、英文 README、变更日志
└── 资源/                        # 图标（ico/png）
```

---

## 三、快速开始（Windows 桌面版）

```bat
pip install -r requirements.txt
cd 源代码
python 主程序\main_windows.py
```

也可指定语言启动：

```bat
python 主程序\main_windows.py --lang=en_US
```

首次启动会弹出语言选择对话框；之后可在「设置 → 常规 → 语言」随时切换。

### 编译 C DSP 核心

Windows（MinGW）：

```bat
cd 源代码\c核心
gcc -O2 -shared -o libdspcore.dll dsp_core.c
```

Linux / macOS：

```bash
cd 源代码/c核心 && make
```

未编译成功时，程序会自动退化为纯 Python/NumPy 实现，界面仍可正常使用。

### 打包成 exe 与安装包

```bat
pyinstaller --noconfirm 打包配置\build_exe_zh.spec
makensis 打包配置\installer_zh.nsi
```

产物在 `dist/`：单文件 `豆芽SDR套件.exe`，以及安装包 `豆芽SDR套件_安装程序_1.0.0.exe`。

---

## 四、安卓版

```bash
cd 安卓
./gradlew :app:assembleDebug          # 生成 APK
./gradlew connectedAndroidTest        # 真机/模拟器插桩测试
```

- 要求：Android Studio Hedgehog 及以上、Android SDK 34、NDK（CMake 3.22.1）
- `minSdk 24`，ABI：`arm64-v8a`、`armeabi-v7a`、`x86_64`
- CMake 直接引用 `源代码/c核心/dsp_core.c`，与桌面版**共用同一份 DSP 代码**
- JNI 桥接见 `安卓/app/src/main/cpp/jni_bridge.c`，Kotlin 封装见 `dsp/DspNative.kt`
- 五个 Compose 页面：频谱、瀑布、解调、解码、设置

---

## 五、测试

```bash
python -m unittest discover -s 测试 -v
```

或使用一键脚本：

```bash
python 部署/test_all.py -v
```

覆盖范围：

| 测试文件 | 覆盖内容 |
|----------|----------|
| test_dsp.py | FFT、滤波、AGC、解调、降噪、C 桥接一致性（23 项） |
| test_sdr.py | 设备库、识别、模拟源、管理器、取数线程 |
| test_decoder.py | 八类解码器的编码/解码往返与纠错 |
| test_iq.py | IQ 录制落盘、回放定位、频谱重绘 |
| test_heatmap.py | 热力图矩阵、时间分箱、PNG/HTML 导出 |
| test_plugin.py | 清单校验、合法/非法插件、启用开关 |
| test_coverage.py | 坐标校验、球面距离、自由空间损耗、覆盖圈导出 |
| test_scheduler.py | 时间窗（含跨零点）、频率展开、持久化、tick |
| test_locale.py | 中英键集合一致、切换生效、缺失键回落 |
| test_ui.py | 主题色板、频段表、扫描状态机、画布适配 |
| test_android.py | 安卓工程结构、JNI 符号一致、资源键对齐 |

> 说明：`test_ui.py` 只验证可无头运行的纯逻辑，不在测试中创建真实 Tk 窗口。

---

## 六、语言切换的四个层级

| 层级 | 生效范围 | 操作方式 |
|------|----------|----------|
| 1 | 首次启动 | 启动对话框选择，或 `--lang=zh_CN/en_US` 参数 |
| 2 | 应用内即时切换 | 菜单「语言」或「设置 → 常规」 |
| 3 | 配置文件持久化 | 写入 `config.json`，下次启动沿用 |
| 4 | 跟随系统 | 配置项 `ui.follow_system` 为真时读取系统 Locale |

所有 UI 文案统一走 `locales.language.t()`，切换时通过监听器重建菜单与标签页，不需要重启。

---

## 七、支持的 SDR 设备（20 型）

RTL-SDR Blog V3/V4、RTL2832U 通用棒、Airspy Mini/R2、Airspy HF+、HackRF One、SDRplay RSP1/RSP1A/RSP2/RSPdx、LimeSDR Mini/USB、ADALM-Pluto、bladeRF xA4/xA9、Funcube Dongle Pro+，以及内置模拟设备（无硬件时用于演示与自测）。

识别依据 USB VID:PID（`源代码/sdr驱动/device_scanner.py` 的 `DEVICE_DB`）。模拟设备保证没有硬件也能完整走通全部界面与解码流程。

---

## 八、常见问题

**频谱黑屏 / 没有曲线**
先确认左下角设备下拉框选中了设备并点了「启动」。无硬件时选「模拟SDR设备」即可看到演示信号。

**C 核心加载失败**
查看日志中的 `libdspcore` 加载信息。常见原因是未编译或架构不匹配；程序会自动退化到 Python 实现，功能不受影响但速度较慢。

**音频没有声音**
需要安装 `sounddevice` 并确保系统有可用输出设备；未安装时程序会自动降级为静音运行，界面右上角会提示。

**安卓 APK 装不上**
确认手机允许「安装未知来源应用」，且 CPU 架构在 `arm64-v8a`/`armeabi-v7a`/`x86_64` 之内。

**中文显示成方块**
Linux 下需安装中文字体（如 `fonts-noto-cjk`）；Windows 与安卓自带中文字体，不受影响。

---

## 九、许可与致谢

MIT License，见 `LICENSE`。C DSP 核心、Python 桌面版、Kotlin 安卓版均为本项目原创实现，不依赖任何第三方 SDR 应用的代码。
