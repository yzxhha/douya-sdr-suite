// 豆芽 SDR 套件（安卓版）——解码页
// 展示 RDS、POCSAG、ADS-B、ACARS、APRS、DCF77 等解码结果，支持类型筛选。
package com.douya.sdr.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.douya.sdr.R

/** 单条解码结果。 */
data class DecoderRecord(
    val time: String,
    val type: String,
    val call: String,
    val content: String
)

/** 解码页。 */
@Composable
fun DecoderScreen() {
    val all = remember {
        listOf(
            DecoderRecord("10:21:03", "RDS", "—", "PI=1234 PS=DOUYA FM PTY=新闻"),
            DecoderRecord("10:21:15", "POCSAG", "1234560", "HELLO WORLD"),
            DecoderRecord("10:22:01", "ADS-B", "CCA1234", "高度 29400 ft 速度 420 kt"),
            DecoderRecord("10:22:40", "ACARS", "CA1234", ".POSITION 39.9N 116.4E"),
            DecoderRecord("10:23:12", "APRS", "N0CALL", "39.900N/116.400E douya test"),
            DecoderRecord("10:23:59", "DCF77", "—", "2026-12-30 10:21 UTC 校验通过")
        )
    }
    val types = remember { listOf("全部") + all.map { it.type }.distinct() }
    var filter by remember { mutableStateOf("全部") }
    var keyword by remember { mutableStateOf("") }

    val shown = all.filter {
        (filter == "全部" || it.type == filter) &&
            (keyword.isBlank() || it.content.contains(keyword, true) ||
                it.call.contains(keyword, true))
    }

    Column(Modifier.fillMaxSize().padding(12.dp)) {
        Text(stringResource(R.string.tab_decoder), style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(8.dp))

        OutlinedTextField(
            value = keyword,
            onValueChange = { keyword = it },
            label = { Text(stringResource(R.string.label_search)) },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true
        )

        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            types.take(4).forEach { type ->
                FilterChip(
                    selected = filter == type,
                    onClick = { filter = type },
                    label = { Text(type) }
                )
            }
        }

        Spacer(Modifier.height(8.dp))
        Text(
            stringResource(R.string.status_decoder_count) + "：" + shown.size,
            style = MaterialTheme.typography.bodySmall
        )

        LazyColumn(Modifier.fillMaxSize().padding(top = 8.dp)) {
            if (shown.isEmpty()) {
                item {
                    Text(stringResource(R.string.status_decoder_idle),
                         style = MaterialTheme.typography.bodyMedium)
                }
            }
            items(shown) { record ->
                Column(
                    Modifier
                        .fillMaxWidth()
                        .background(MaterialTheme.colorScheme.surface)
                        .padding(8.dp)
                ) {
                    Row(horizontalArrangement = Arrangement.SpaceBetween,
                        modifier = Modifier.fillMaxWidth()) {
                        Text(record.time, fontSize = 12.sp, color = Color(0xFF8B949E))
                        Text(record.type, fontSize = 12.sp, color = MaterialTheme.colorScheme.primary)
                    }
                    Text(record.call, fontSize = 13.sp)
                    Text(record.content, fontSize = 13.sp, fontFamily = FontFamily.Monospace)
                }
                Spacer(Modifier.height(4.dp))
            }
        }
    }
}
