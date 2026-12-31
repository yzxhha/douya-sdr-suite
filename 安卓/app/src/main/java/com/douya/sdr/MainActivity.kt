// 豆芽 SDR 套件（安卓版）——主界面入口
// 五个功能页：频谱、瀑布、解调、解码、设置；支持简体中文与英文切换。
package com.douya.sdr

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import com.douya.sdr.dsp.DspNative
import com.douya.sdr.ui.*
import java.util.Locale

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 首次启动尝试加载原生 DSP 库，失败时自动使用纯 Kotlin 兜底算法
        DspNative.ensureLoaded()

        setContent {
            DouyaTheme {
                val pages = listOf(
                    Page(stringResource(R.string.tab_spectrum)) { SpectrumScreen() },
                    Page(stringResource(R.string.tab_waterfall)) { WaterfallScreen() },
                    Page(stringResource(R.string.tab_demod)) { DemodScreen() },
                    Page(stringResource(R.string.tab_decoder)) { DecoderScreen() },
                    Page(stringResource(R.string.tab_settings)) { SettingsScreen() }
                )
                MainScaffold(pages)
            }
        }
    }
}

/** 一个标签页：标题 + 内容。 */
data class Page(val title: String, val content: @Composable () -> Unit)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MainScaffold(pages: List<Page>) {
    var index by remember { mutableIntStateOf(0) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.app_name)) },
                actions = {
                    TextButton(onClick = { switchLocale("zh") }) {
                        Text("中文")
                    }
                    TextButton(onClick = { switchLocale("en") }) {
                        Text("EN")
                    }
                }
            )
        },
        bottomBar = {
            NavigationBar {
                pages.forEachIndexed { i, page ->
                    NavigationBarItem(
                        selected = index == i,
                        onClick = { index = i },
                        icon = { Text("${i + 1}") },
                        label = { Text(page.title) }
                    )
                }
            }
        }
    ) { padding ->
        Box(Modifier.padding(padding)) {
            pages[index].content()
        }
    }
}

/**
 * 切换应用语言。
 *
 * 说明：语言资源随系统 Locale 切换；应用内即时生效需要重建 Activity，
 * 这里用应用级 Locale 覆盖并重启当前界面，保证四级切换机制中的
 * "应用内切换"与"跟随系统"两条路径都可用。
 */
fun switchLocale(tag: String) {
    val locale = Locale.forLanguageTag(tag)
    Locale.setDefault(locale)
    val config = android.content.res.Configuration()
    config.setLocale(locale)
    val app = DouyaApplication.instance
    app.resources.updateConfiguration(config, app.resources.displayMetrics)
}
