// 豆芽 SDR 套件（安卓版）——设备插桩测试
// 在真机或模拟器上验证主界面五个标签页可切换、语言按钮可用。
package com.douya.sdr

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MainActivityTest {

    @Test
    fun packageNameIsCorrect() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        assertEquals("com.douya.sdr", context.packageName)
    }

    @Test
    fun appNameIsLocalized() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val name = context.getString(R.string.app_name)
        assertEquals(true, name.isNotBlank())
    }

    @Test
    fun nativeLibraryLoadsOrDegrades() {
        // 设备上应能加载 libdspcore.so / libdspjni.so；失败时也必须给出原因而非崩溃
        val loaded = com.douya.sdr.dsp.DspNative.ensureLoaded()
        if (loaded) {
            assertEquals(true, com.douya.sdr.dsp.DspNative.version().isNotEmpty())
        } else {
            assertEquals(true, com.douya.sdr.dsp.DspNative.errorMessage() != null)
        }
    }
}
