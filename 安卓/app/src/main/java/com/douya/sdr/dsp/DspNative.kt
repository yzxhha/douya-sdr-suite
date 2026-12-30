// 豆芽 SDR 套件（安卓版）——JNI 桥接的 Kotlin 侧封装
// 说明：所有 DSP 运算最终由 libdspcore.so 完成，与 Windows 桌面版共享同一份 C 代码。
package com.douya.sdr.dsp

/**
 * 原生 DSP 库封装。
 *
 * 方法命名与 C 侧 JNI 函数一一对应：
 * nativeVersion / nativeSpectrumDb / nativeQuadratureDemod / nativeEnvelope / nativeAgc
 */
object DspNative {

    @Volatile
    private var loaded = false

    private var loadError: String? = null

    /** 尝试加载原生库；失败时记录原因，界面改用纯 Kotlin 兜底实现。 */
    fun ensureLoaded(): Boolean {
        if (loaded) return true
        return try {
            System.loadLibrary("dspcore")
            System.loadLibrary("dspjni")
            loaded = true
            true
        } catch (e: UnsafeLinkError) {
            loadError = e.message ?: "原生库加载失败"
            false
        } catch (e: Throwable) {
            loadError = e.message ?: "原生库加载失败"
            false
        }
    }

    fun isLoaded(): Boolean = loaded

    fun errorMessage(): String? = loadError

    /** 原生库版本号，例如 "1.0.0"。 */
    fun version(): String = if (loaded) nativeVersion() else "不可用"

    /**
     * 计算功率谱（dB）。
     * @param iq 交错排列的 I/Q 浮点数组，长度为 2*N
     * @param fftSize FFT 点数，必须是 2 的幂
     * @param windowType 0=矩形 1=汉宁 2=汉明 3=布莱克曼
     */
    fun spectrumDb(iq: FloatArray, fftSize: Int, windowType: Int = 1): FloatArray =
        if (loaded) nativeSpectrumDb(iq, fftSize, windowType) else FloatArray(fftSize) { -120f }

    /** 正交解调，返回单位化的瞬时频率（atan2/π）。 */
    fun quadratureDemod(iq: FloatArray): FloatArray =
        if (loaded) nativeQuadratureDemod(iq) else FloatArray(iq.size / 2)

    /** 包络检波（AM）。 */
    fun envelope(iq: FloatArray): FloatArray =
        if (loaded) nativeEnvelope(iq) else FloatArray(iq.size / 2)

    /** 自动增益控制，返回放大后的样本。 */
    fun agc(iq: FloatArray, target: Float): FloatArray =
        if (loaded) nativeAgc(iq, target) else iq.copyOf()

    // ---------- 原生方法声明 ----------
    private external fun nativeVersion(): String
    private external fun nativeSpectrumDb(iq: FloatArray, fftSize: Int, windowType: Int): FloatArray
    private external fun nativeQuadratureDemod(iq: FloatArray): FloatArray
    private external fun nativeEnvelope(iq: FloatArray): FloatArray
    private external fun nativeAgc(iq: FloatArray, target: Float): FloatArray
}
