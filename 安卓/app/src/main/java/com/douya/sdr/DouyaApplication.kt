// 豆芽 SDR 套件（安卓版）——应用级单例
// 语言切换与全局配置需要稳定的 Application 引用。
package com.douya.sdr

import android.app.Application

/** 应用级单例，供语言切换与全局配置读取。 */
class DouyaApplication : Application() {

    override fun onCreate() {
        super.onCreate()
        instance = this
    }

    companion object {
        /** 全局唯一实例；未初始化时抛异常以便尽早暴露问题。 */
        lateinit var instance: DouyaApplication
            private set
    }
}
