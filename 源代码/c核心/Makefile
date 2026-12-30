# douya-sdr-suite C 语言 DSP 核心构建脚本
# 用法：make            编译 Linux/Android 可用的 libdspcore.so
#       make windows    交叉编译 Windows 可用的 dsp_core.dll（需要 mingw-w64）
#       make clean      清理构建产物

CC      ?= gcc
CFLAGS  ?= -O2 -fPIC -Wall -Wextra -std=c99
LDFLAGS ?= -lm -shared

TARGET  ?= libdspcore.so
SRC      = dsp_core.c
OBJ      = dsp_core.o

all: $(TARGET)

$(OBJ): $(SRC) dsp_core.h
	$(CC) $(CFLAGS) -c $(SRC) -o $(OBJ)

$(TARGET): $(OBJ)
	$(CC) $(OBJ) -o $(TARGET) $(LDFLAGS)

windows:
	@command -v x86_64-w64-mingw32-gcc >/dev/null 2>&1 || \
		(echo "未找到 x86_64-w64-mingw32-gcc，请先安装 mingw-w64" && exit 1)
	x86_64-w64-mingw32-gcc -O2 -Wall -std=c99 -shared $(SRC) \
		-o dsp_core.dll -lm

clean:
	rm -f $(OBJ) $(TARGET) dsp_core.dll

.PHONY: all windows clean
