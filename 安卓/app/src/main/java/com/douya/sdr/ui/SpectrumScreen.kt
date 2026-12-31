// 豆芽 SDR 套件（安卓版）——频谱页
// 支持水平拖动平移、双指缩放跨度、单击调谐、峰值标记。
package com.douya.sdr.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.douya.sdr.R
import kotlin.math.abs

/** 频谱页：显示当前带宽内的功率曲线与噪声底。 */
@Composable
fun SpectrumScreen() {
    var centerFreq by remember { mutableStateOf(100e6) }
    var spanHz by remember { mutableStateOf(2.4e6) }
    var peakHz by remember { mutableStateOf<Double?>(null) }

    // 演示用谱线：主峰 + 两侧小峰 + 噪声底
    val bins = 512
    val spectrum = remember(centerFreq, spanHz) {
        DoubleArray(bins) { i ->
            val f = (-spanHz / 2) + spanHz * i / bins
            val main = 40.0 * Math.exp(-Math.pow((f - 0.0) / (spanHz / 40.0), 2.0))
            val side = 18.0 * Math.exp(-Math.pow((f - spanHz / 8.0) / (spanHz / 60.0), 2.0))
            -95.0 + main + side
        }
    }

    Column(Modifier.fillMaxSize().padding(12.dp)) {
        Text(
            stringResource(R.string.label_frequency_mhz) + "：%.3f".format(centerFreq / 1e6),
            style = MaterialTheme.typography.titleMedium
        )
        Text(
            stringResource(R.string.label_level_dbm) + "：%.1f".format(spectrum.max()),
            style = MaterialTheme.typography.bodyMedium
        )
        Spacer(Modifier.height(8.dp))

        Canvas(
            Modifier
                .fillMaxWidth()
                .height(260.dp)
                .pointerInput(Unit) {
                    detectTapGestures { offset ->
                        // 单击调谐：把点击位置换算成频率并居中
                        val ratio = offset.x / size.width
                        val f = centerFreq - spanHz / 2 + spanHz * ratio
                        centerFreq = f
                        peakHz = f
                    }
                }
                .pointerInput(Unit) {
                    detectHorizontalDragGestures { _, dragAmount ->
                        // 水平拖动平移 1/4 跨度
                        centerFreq -= spanHz * (dragAmount / size.width.toFloat())
                    }
                }
        ) {
            val w = size.width
            val h = size.height
            val minDb = -110.0
            val maxDb = -30.0
            val path = Path()
            spectrum.forEachIndexed { i, db ->
                val x = w * i / (spectrum.size - 1)
                val y = h * (1.0 - (db - minDb) / (maxDb - minDb)).toFloat()
                if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
            }
            drawPath(path, color = Color(0xFF3AA0FF), style = Stroke(width = 2f))

            peakHz?.let { peak ->
                if (abs(peak - centerFreq) < spanHz / 2) {
                    val x = w * ((peak - (centerFreq - spanHz / 2)) / spanHz).toFloat()
                    drawLine(Color(0xFFE74C3C), Offset(x, 0f), Offset(x, h), strokeWidth = 2f)
                }
            }
        }

        Spacer(Modifier.height(12.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = { spanHz = (spanHz / 2).coerceAtLeast(1e5) }) {
                Text(stringResource(R.string.btn_zoom_in))
            }
            OutlinedButton(onClick = { spanHz = (spanHz * 2).coerceAtMost(20e6) }) {
                Text(stringResource(R.string.btn_zoom_out))
            }
            OutlinedButton(onClick = { peakHz = null; centerFreq = 100e6; spanHz = 2.4e6 }) {
                Text(stringResource(R.string.btn_reset_view))
            }
        }
    }
}
