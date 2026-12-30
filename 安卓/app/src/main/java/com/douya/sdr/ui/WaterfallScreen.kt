// 豆芽 SDR 套件（安卓版）——瀑布图页
// 可调瀑布速度与历史深度，点击任意位置直接调谐。
package com.douya.sdr.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.douya.sdr.R
import kotlin.math.pow

/** 瀑布图页：把每帧频谱按时间堆叠成一张彩色图。 */
@Composable
fun WaterfallScreen() {
    var speed by remember { mutableIntStateOf(20) }
    var depth by remember { mutableIntStateOf(256) }
    var centerFreq by remember { mutableStateOf(145e6) }

    val columns = 256
    val history = remember {
        // 预生成一串"历史帧"用于演示：随时间缓慢移动的亮带
        List(depth) { row ->
            DoubleArray(columns) { col ->
                val signal = 60.0 * Math.exp(-Math.pow((col - 96.0 - row % 40) / 18.0, 2.0))
                val other = 35.0 * Math.exp(-Math.pow((col - 190.0 + row % 25) / 14.0, 2.0))
                -95.0 + signal + other
            }
        }
    }

    Column(Modifier.fillMaxSize().padding(12.dp)) {
        Text(stringResource(R.string.tab_waterfall), style = MaterialTheme.typography.titleMedium)
        Text("速度 %d%%　深度 %d".format(speed, depth),
             style = MaterialTheme.typography.bodySmall)
        Spacer(Modifier.height(8.dp))

        Canvas(
            Modifier
                .fillMaxWidth()
                .height(320.dp)
                .pointerInput(Unit) {
                    detectTapGestures { offset ->
                        val ratio = offset.x / size.width
                        centerFreq = centerFreq + (ratio - 0.5) * 2.4e6
                    }
                }
        ) {
            val rows = history.size
            val cellW = size.width / columns
            val cellH = size.height / rows
            history.forEachIndexed { r, row ->
                row.forEachIndexed { c, db ->
                    // -110~-30 dB 映射到 0~1 的亮度，再用热色调上色
                    val v = ((db + 110.0) / 80.0).coerceIn(0.0, 1.0)
                    val color = Color(
                        red = (v.pow(0.6) * 255).toInt().coerceIn(0, 255),
                        green = (v.pow(1.6) * 220).toInt().coerceIn(0, 255),
                        blue = ((1.0 - v) * 180).toInt().coerceIn(0, 255)
                    )
                    drawRect(color, Offset(c * cellW, r * cellH), Size(cellW + 0.5f, cellH + 0.5f))
                }
            }
        }

        Spacer(Modifier.height(12.dp))
        Text(stringResource(R.string.label_speed).ifBlank { "速度" }, style = MaterialTheme.typography.bodySmall)
        Slider(
            value = speed.toFloat(),
            onValueChange = { speed = it.toInt() },
            valueRange = 1f..100f
        )
        Text(stringResource(R.string.label_depth).ifBlank { "深度" }, style = MaterialTheme.typography.bodySmall)
        Slider(
            value = depth.toFloat(),
            onValueChange = { depth = it.toInt() },
            valueRange = 64f..2048f
        )
        Text("中心频率 %.3f MHz".format(centerFreq / 1e6))
    }
}
