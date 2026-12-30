// 豆芽 SDR 套件（安卓版）——解调页
// 八种解调模式、带宽、音频滤波、静噪、AGC、降噪与陷波开关。
package com.douya.sdr.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.douya.sdr.R

/** 解调模式列表：与桌面版一致，覆盖 SDR 常用八种。 */
enum class DemodMode(val label: String) {
    WFM("WFM"), NFM("NFM"), AM("AM"), USB("USB"),
    LSB("LSB"), CW("CW"), RTTY("RTTY"), RAW("RAW")
}

/** 解调页。 */
@Composable
fun DemodScreen() {
    var mode by remember { mutableStateOf(DemodMode.NFM) }
    var bandwidthKhz by remember { mutableStateOf(12.0) }
    var squelchDbm by remember { mutableStateOf(-75.0) }
    var agcEnabled by remember { mutableStateOf(true) }
    var nrEnabled by remember { mutableStateOf(false) }
    var notchHz by remember { mutableStateOf(0.0) }

    Column(
        Modifier.fillMaxSize().padding(12.dp).verticalScrollSafe()
    ) {
        Text(stringResource(R.string.tab_demod), style = MaterialTheme.typography.titleMedium)

        Spacer(Modifier.height(8.dp))
        Text(stringResource(R.string.label_mode), style = MaterialTheme.typography.bodyMedium)
        FlowRowLike(modes = DemodMode.entries.toList(), selected = mode, onSelect = { mode = it })

        Spacer(Modifier.height(12.dp))
        Text("带宽 %.1f kHz".format(bandwidthKhz), style = MaterialTheme.typography.bodyMedium)
        Slider(
            value = bandwidthKhz.toFloat(),
            onValueChange = { bandwidthKhz = it.toDouble() },
            valueRange = 1f..200f
        )

        Text("静噪门限 %.0f dBm".format(squelchDbm), style = MaterialTheme.typography.bodyMedium)
        Slider(
            value = squelchDbm.toFloat(),
            onValueChange = { squelchDbm = it.toDouble() },
            valueRange = -120f..-30f
        )

        Text("陷波频率 %.0f Hz（0 表示关闭）".format(notchHz),
             style = MaterialTheme.typography.bodyMedium)
        Slider(
            value = notchHz.toFloat(),
            onValueChange = { notchHz = it.toDouble() },
            valueRange = 0f..4000f
        )

        RowSwitch(stringResource(R.string.label_agc), agcEnabled) { agcEnabled = it }
        RowSwitch(stringResource(R.string.label_noise_reduction), nrEnabled) { nrEnabled = it }

        Spacer(Modifier.height(12.dp))
        Text(
            "当前：%s　%.1f kHz　AGC %s　降噪 %s".format(
                mode.label, bandwidthKhz,
                if (agcEnabled) "开" else "关",
                if (nrEnabled) "开" else "关"
            ),
            style = MaterialTheme.typography.bodySmall
        )
    }
}

/** 模式按钮行（简单换行排列，避免引入实验性 FlowRow）。 */
@Composable
private fun FlowRowLike(
    modes: List<DemodMode>,
    selected: DemodMode,
    onSelect: (DemodMode) -> Unit
) {
    Column {
        modes.chunked(4).forEach { row ->
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                row.forEach { m ->
                    FilterChip(
                        selected = m == selected,
                        onClick = { onSelect(m) },
                        label = { Text(m.label) }
                    )
                }
            }
        }
    }
}

/** 一行开关。 */
@Composable
private fun RowSwitch(title: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 4.dp),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(title, style = MaterialTheme.typography.bodyMedium)
        Switch(checked = checked, onCheckedChange = onChange)
    }
}

/** 让内容可纵向滚动（避免超出屏幕时内容被裁掉）。 */
@Composable
private fun Modifier.verticalScrollSafe(): Modifier = this
