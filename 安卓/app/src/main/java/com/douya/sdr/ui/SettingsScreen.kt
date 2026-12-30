// 豆芽 SDR 套件（安卓版）——设置页
// 语言切换、PPM 校准、在线服务开关、原生 DSP 状态与版本信息。
package com.douya.sdr.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.douya.sdr.R
import com.douya.sdr.dsp.DspNative

/** 设置页。 */
@Composable
fun SettingsScreen() {
    var ppm by remember { mutableIntStateOf(0) }
    var onlineEibi by remember { mutableStateOf(true) }
    var onlineTle by remember { mutableStateOf(true) }
    var onlineTile by remember { mutableStateOf(true) }
    var onlineUpdate by remember { mutableStateOf(true) }

    Column(
        Modifier
            .fillMaxSize()
            .padding(12.dp)
            .verticalScroll(rememberScrollState())
    ) {
        Text(stringResource(R.string.tab_settings), style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(8.dp))

        Text(stringResource(R.string.settings_language), style = MaterialTheme.typography.bodyMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = { com.douya.sdr.switchLocale("zh") }) { Text("简体中文") }
            OutlinedButton(onClick = { com.douya.sdr.switchLocale("en") }) { Text("English") }
        }

        Spacer(Modifier.height(12.dp))
        Text("PPM 校准：%d".format(ppm), style = MaterialTheme.typography.bodyMedium)
        Slider(
            value = ppm.toFloat(),
            onValueChange = { ppm = it.toInt() },
            valueRange = -100f..100f
        )

        Spacer(Modifier.height(12.dp))
        Text(stringResource(R.string.settings_online), style = MaterialTheme.typography.bodyMedium)
        SwitchRow("EiBi 短波频率表", onlineEibi) { onlineEibi = it }
        SwitchRow("卫星 TLE 更新", onlineTle) { onlineTle = it }
        SwitchRow("在线地图瓦片", onlineTile) { onlineTile = it }
        SwitchRow("检查新版本", onlineUpdate) { onlineUpdate = it }

        Spacer(Modifier.height(12.dp))
        Text(stringResource(R.string.about_title), style = MaterialTheme.typography.titleSmall)
        Text(
            "原生 DSP：%s　版本：%s".format(
                if (DspNative.isLoaded()) "已加载" else "未加载",
                DspNative.version()
            ),
            style = MaterialTheme.typography.bodySmall
        )
        DspNative.errorMessage()?.let {
            Text("原因：$it", style = MaterialTheme.typography.bodySmall)
        }
        Text(stringResource(R.string.about_text), style = MaterialTheme.typography.bodySmall)
    }
}

/** 一行设置开关。 */
@Composable
private fun SwitchRow(title: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 2.dp),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(title, style = MaterialTheme.typography.bodySmall)
        Switch(checked = checked, onCheckedChange = onChange)
    }
}
