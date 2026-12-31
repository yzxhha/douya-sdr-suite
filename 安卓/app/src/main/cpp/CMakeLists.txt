# 豆芽 SDR 套件（安卓版）——CMake 构建脚本
# 复用桌面版的 C DSP 核心源码（../../../源代码/c核心/dsp_core.c）
# 注意：CMake 只认 # 注释，不能用 //，否则配置阶段直接解析失败
cmake_minimum_required(VERSION 3.22.1)
project(douyasdr LANGUAGES C)

set(CMAKE_C_STANDARD 99)
set(CMAKE_C_FLAGS "${CMAKE_C_FLAGS} -O2 -Wall")

# 共享 DSP 核心：与 Windows 桌面版同一份源码
# 允许外部用 -DDOUYA_DSP_CORE_DIR=... 覆盖（CI 或 ASCII 路径构建时使用）
if(NOT DEFINED DOUYA_DSP_CORE_DIR)
    set(DOUYA_DSP_CORE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../../../../源代码/c核心")
endif()
set(DSP_CORE_DIR "${DOUYA_DSP_CORE_DIR}")

add_library(dspcore SHARED
        ${DSP_CORE_DIR}/dsp_core.c)
target_include_directories(dspcore PRIVATE ${DSP_CORE_DIR})
target_compile_options(dspcore PRIVATE -fPIC)

# JNI 桥接层
add_library(dspjni SHARED
        jni_bridge.c)
target_include_directories(dspjni PRIVATE ${DSP_CORE_DIR})
target_link_libraries(dspjni dspcore log)
