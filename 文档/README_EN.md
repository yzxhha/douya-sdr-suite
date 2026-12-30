# Douya SDR Suite (douya-sdr-suite)

A **fully standalone** cross-platform SDR (software-defined radio) suite. The Windows desktop build and the Android build share one C DSP core and one decoder layer, covering and extending the main capabilities of SDRSharp, HDSDR, SDR++, SDRAngel, GQRX and CubicSDR.

- Languages: Simplified Chinese and English only (four-level switching)
- License: MIT
- Repository: <https://github.com/yzxhha/douya-sdr-suite>
- Version: 1.0.0

---

## 1. The 17 feature modules

| # | Module | Highlights |
|---|--------|------------|
| 1 | Spectrum display | FFT spectrum, five averaging modes, RBW/VBW, peak search, wheel zoom, drag pan, box zoom, click-to-tune, band shading, snapshot compare |
| 2 | Waterfall | Five color maps (hot/turbo/afmhot/viridis/plasma), speed 1–100, depth 64–2048, click-to-tune |
| 3 | Demodulation | WFM/NFM/AM/USB/LSB/CW/RTTY/RAW, bandwidth, audio LP/HP, squelch, AGC, auto notch, gain |
| 4 | S-meter | Bar and arc display, peak hold, threshold line, dBm↔S-unit conversion |
| 5 | Decoders | RDS, POCSAG, ADS-B, ACARS, APRS, DCF77, weather FAX, DMR/P25/D-STAR frame parsing |
| 6 | Audio record/playback | WAV record, playback, speed change, seek |
| 7 | IQ record/playback | `.cs16` interleaved IQ, JSON metadata, spectrum rebuild, arbitrary seek |
| 8 | Q-codes | 111 entries, Chinese/English meanings, reverse lookup, favorites, HTML/PDF export |
| 9 | Speech recognition | Local Whisper transcription, streaming output, log saving |
| 10 | Map & coverage | Seven layers, tile cache, five-tier coverage rings, receiver marker, KML/GeoJSON export |
| 11 | Satellite tracking | TLE groups, pass prediction with J2 perturbation, auto tune, auto IQ recording |
| 12 | Signal heatmap | Time-frequency heat map, PNG/HTML export, offline generation from IQ |
| 13 | Audio enhancement | 10-band EQ, compressor, limiter, spectral-subtraction/Wiener noise reduction |
| 14 | Scheduler | Time-window scanning, midnight crossover, daily/once, persistence, background tick |
| 15 | Plugin system | `plugin.json` manifest, restricted API, enable toggles, plugin market |
| 16 | Online services | EiBi schedule, callsign lookup, TLE update, OpenSky, APRS.fi, world time, map tiles, update check, DMR ID |
| 17 | Devices & scanning | 20 device types, hot-plug, per-device profiles, range scan with pause/skip |

---

## 2. Directory layout

```
douya-sdr-suite/
├── 源代码/                # Python desktop source (Chinese package names)
│   ├── c核心/             # Shared C DSP core (dsp_core.c/h, Makefile)
│   ├── 通用/              # Paths, config, time, logging
│   ├── locales/           # zh_CN / en_US JSON (473 keys each) + i18n core
│   ├── dsp处理/           # FFT, filters, AGC, demod, noise reduction, C bridge
│   ├── 音频增强/          # EQ, compressor, limiter, noise suppression
│   ├── sdr驱动/           # Device scan, RTL-SDR, SoapySDR, mock source, stream worker
│   ├── 解码器/            # RDS/POCSAG/ADS-B/ACARS/APRS/DCF77/FAX/DMR
│   ├── q语言/             # Q-code database and matcher
│   ├── 语音识别/          # Whisper wrapper
│   ├── 录音回放/          # WAV and IQ record/playback
│   ├── 地图/              # Coverage rings, location, offline map, aircraft tracker
│   ├── 卫星/              # Orbit propagation and TLE updates
│   ├── 热力图/            # Time-frequency heat map
│   ├── 定时任务/          # Scheduler
│   ├── 插件/              # Plugin loader and manager
│   ├── 在线服务/          # Online data sources
│   └── 主程序/            # 20 UI modules + main_windows.py
├── 安卓/                  # Kotlin + Compose project (JNI over the same C core)
├── 测试/                  # 11 unit-test files
├── 打包配置/              # PyInstaller specs ×2, NSIS scripts ×2
├── 部署/                  # Build, test and push scripts
├── 文档/                  # This file, Chinese README, changelog
└── 资源/                  # Icons (ico/png)
```

---

## 3. Quick start (Windows desktop)

```bat
pip install -r requirements.txt
cd 源代码
python 主程序\main_windows.py
```

Force a language at startup:

```bat
python 主程序\main_windows.py --lang=en_US
```

A language chooser appears on first run; afterwards use **Settings → General → Language**.

### Build the C DSP core

Windows (MinGW):

```bat
cd 源代码\c核心
gcc -O2 -shared -o libdspcore.dll dsp_core.c
```

Linux / macOS:

```bash
cd 源代码/c核心 && make
```

If the library is missing or fails to load, the app silently falls back to the pure Python/NumPy path — everything still works, just slower.

### Package an exe and installer

```bat
pyinstaller --noconfirm 打包配置\build_exe_en.spec
makensis 打包配置\installer_en.nsi
```

Artifacts land in `dist/`: single-file `DouyaSDRSuite.exe` and `DouyaSDRSuite_Setup_1.0.0.exe`.

---

## 4. Android build

```bash
cd 安卓
./gradlew :app:assembleDebug
./gradlew connectedAndroidTest
```

- Requires Android Studio Hedgehog+, SDK 34, NDK with CMake 3.22.1
- `minSdk 24`; ABIs: `arm64-v8a`, `armeabi-v7a`, `x86_64`
- CMake consumes `源代码/c核心/dsp_core.c` directly — **the same DSP code as desktop**
- JNI bridge: `安卓/app/src/main/cpp/jni_bridge.c`; Kotlin wrapper: `dsp/DspNative.kt`
- Five Compose pages: Spectrum, Waterfall, Demod, Decoders, Settings

---

## 5. Tests

```bash
python -m unittest discover -s 测试 -v
```

or:

```bash
python 部署/test_all.py -v
```

Coverage: DSP (23 cases), device layer, eight decoders, IQ record/playback, heatmap, plugins, coverage circles, scheduler, i18n key parity, headless UI logic, Android project structure/JNI symbol matching.

> `test_ui.py` only exercises headless logic and never creates a real Tk window.

---

## 6. Four-level language switching

| Level | Scope | How |
|-------|-------|-----|
| 1 | First launch | Startup dialog, or `--lang=zh_CN/en_US` |
| 2 | Live switch | Menu "Language" or Settings → General |
| 3 | Persisted | Written to `config.json`, reused next start |
| 4 | Follow system | When `ui.follow_system` is true, read the OS locale |

Every UI string goes through `locales.language.t()`; switching rebuilds menus and tabs via listeners, no restart needed.

---

## 7. Supported devices (20 types)

RTL-SDR Blog V3/V4, generic RTL2832U dongles, Airspy Mini/R2, Airspy HF+, HackRF One, SDRplay RSP1/RSP1A/RSP2/RSPdx, LimeSDR Mini/USB, ADALM-Pluto, bladeRF xA4/xA9, Funcube Dongle Pro+, plus a built-in mock device for demos and self-tests.

Matching is by USB VID:PID (see `DEVICE_DB` in `源代码/sdr驱动/device_scanner.py`). The mock device lets you walk through every screen and decoder with no hardware.

---

## 8. FAQ

**Blank spectrum** — make sure a device is selected and "Start" was pressed; without hardware pick the mock device.

**C core fails to load** — check the log for `libdspcore`; usually it is not compiled or built for the wrong architecture. The Python fallback keeps everything functional.

**No audio** — install `sounddevice` and make sure an output device exists; otherwise the app runs silently by design.

**APK will not install** — allow "unknown sources" and confirm your CPU ABI is among the built ones.

**CJK shows as boxes** — on Linux install a CJK font (`fonts-noto-cjk`); Windows and Android ship with them.

---

## 9. License

MIT — see `LICENSE`. The C DSP core, the Python desktop build and the Kotlin Android build are original work and contain no code from third-party SDR applications.
