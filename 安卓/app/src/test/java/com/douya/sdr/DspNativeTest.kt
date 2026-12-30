// 豆芽 SDR 套件（安卓版）——JVM 单元测试
// 不加载原生库，只校验桥接封装的降级行为与返回长度约定。
package com.douya.sdr

import com.douya.sdr.dsp.DspNative
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DspNativeTest {

    @Test
    fun loadFailureIsReported() {
        // JVM 测试环境中没有 .so 文件，ensureLoaded 应返回 false 且不抛异常
        val loaded = DspNative.ensureLoaded()
        if (!loaded) {
            assertTrue("加载失败时必须给出原因", DspNative.errorMessage() != null)
            assertFalse(DspNative.isLoaded())
        }
    }

    @Test
    fun spectrumLengthMatchesFftSize() {
        val iq = FloatArray(2048)
        val out = DspNative.spectrumDb(iq, 1024, 1)
        assertEquals(1024, out.size)
    }

    @Test
    fun demodLengthIsHalfOfInput() {
        val iq = FloatArray(1024)
        assertEquals(512, DspNative.quadratureDemod(iq).size)
        assertEquals(512, DspNative.envelope(iq).size)
    }

    @Test
    fun agcKeepsLength() {
        val iq = FloatArray(1024) { 0.5f }
        assertEquals(1024, DspNative.agc(iq, 1.0f).size)
    }
}
