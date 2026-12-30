// 豆芽 SDR 套件（安卓版）——主题色板与排版
package com.douya.sdr.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// 与桌面版 ui_theme.py 保持一致的深色/浅色两套配色
private val DarkScheme = darkColorScheme(
    primary = Color(0xFF3AA0FF),
    onPrimary = Color(0xFF00182E),
    secondary = Color(0xFF2ECC71),
    background = Color(0xFF0E1116),
    surface = Color(0xFF161B22),
    onBackground = Color(0xFFE6EDF3),
    onSurface = Color(0xFFE6EDF3),
    error = Color(0xFFE74C3C)
)

private val LightScheme = lightColorScheme(
    primary = Color(0xFF1F6FB2),
    onPrimary = Color(0xFFFFFFFF),
    secondary = Color(0xFF27AE60),
    background = Color(0xFFF6F8FA),
    surface = Color(0xFFFFFFFF),
    onBackground = Color(0xFF1B1F24),
    onSurface = Color(0xFF1B1F24),
    error = Color(0xFFC0392B)
)

/**
 * 全局主题。
 *
 * 默认跟随系统深浅色；用户可在设置页强制指定，调用时传入对应参数即可。
 */
@Composable
fun DouyaTheme(
    dark: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit
) {
    MaterialTheme(
        colorScheme = if (dark) DarkScheme else LightScheme,
        content = content
    )
}
