# -*- coding: utf-8 -*-
"""中英文语音识别：调用本地 whisper.cpp，流式捕获输出，不联网。"""
import os
import re
import shutil
import subprocess
import threading

from 通用 import logger, paths

_log = logger.get("voice")

_LINE_RE = re.compile(r"^\[[\d:.\->\s]+\]\s*(.*)$")


class WhisperUnavailable(RuntimeError):
    """找不到 whisper.cpp 可执行文件或模型时抛出。"""


class WhisperWrapper:
    """whisper.cpp 的进程封装，支持流式输出与中断。"""

    MODELS = ("tiny", "base", "small", "medium")

    def __init__(self, binary="", model="base", threads=4, language="auto"):
        self.binary = binary or self._discover_binary()
        self.model = model if model in self.MODELS else "base"
        self.threads = max(1, int(threads or 1))
        self.language = language or "auto"
        self._proc = None
        self._lock = threading.Lock()
        self.lines = []

    # ---------- 发现资源 ----------
    @staticmethod
    def _discover_binary():
        env = os.environ.get("DOUYA_WHISPER_BIN", "")
        if env and os.path.exists(env):
            return env
        for name in ("whisper-cli", "whisper-cli.exe", "main", "main.exe", "whisper"):
            found = shutil.which(name)
            if found:
                return found
        for name in ("whisper-cli", "whisper-cli.exe", "main.exe", "main"):
            candidate = os.path.join(paths.resource_dir(), name)
            if os.path.exists(candidate):
                return candidate
        return ""

    def available(self):
        return bool(self.binary) and os.path.exists(self.binary)

    def model_path(self):
        candidates = [
            os.path.join(paths.resource_dir(), "whisper-ggml-%s.bin" % self.model),
            os.path.join(paths.resource_dir(), "ggml-%s.bin" % self.model),
            os.path.join(paths.resource_dir(), "models", "ggml-%s.bin" % self.model),
        ]
        for c in candidates:
            if os.path.exists(c):
                return c
        return ""

    def status(self):
        return {"binary": self.binary, "binary_ok": self.available(),
                "model": self.model, "model_path": self.model_path(),
                "model_ok": bool(self.model_path())}

    # ---------- 转写 ----------
    def transcribe(self, wav_path, on_line=None, timeout=None):
        """转写 WAV 文件；on_line 会在每条输出到达时被调用（流式）。

        返回完整文本。失败时抛 WhisperUnavailable 并带上原因。
        """
        if not self.available():
            raise WhisperUnavailable("未找到 whisper.cpp 可执行文件，请先下载并放到 资源/ 目录")
        if not wav_path or not os.path.exists(wav_path):
            raise WhisperUnavailable("音频文件不存在: %s" % wav_path)
        model = self.model_path()
        if not model:
            raise WhisperUnavailable("缺少模型文件 whisper-ggml-%s.bin" % self.model)
        cmd = [self.binary, "-m", model, "-f", wav_path, "-t", str(self.threads)]
        if self.language and self.language != "auto":
            cmd += ["-l", self.language]
        try:
            with self._lock:
                self._proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", bufsize=1)
            chunks = []
            buffer = []
            for raw in self._iter_lines(self._proc.stdout):
                line = raw.rstrip("\n")
                if not line:
                    continue
                buffer.append(line)
                match = _LINE_RE.match(line)
                text = match.group(1).strip() if match else line.strip()
                if text and not text.startswith("whisper_"):
                    if on_line:
                        try:
                            on_line(text)
                        except Exception as exc:
                            _log.warning("转写回调异常: %s", exc)
                    chunks.append(text)
            code = self._proc.wait(timeout=timeout)
            if code not in (0, None) and not chunks:
                raise WhisperUnavailable("whisper.cpp 返回错误码 %s: %s"
                                         % (code, " / ".join(buffer[-3:])))
            with self._lock:
                self.lines.extend(chunks)
                self._proc = None
            return " ".join(chunks).strip()
        except (OSError, ValueError) as exc:
            with self._lock:
                self._proc = None
            raise WhisperUnavailable("启动 whisper.cpp 失败: %s" % exc) from exc

    @staticmethod
    def _iter_lines(stream):
        if stream is None:
            return
        for line in iter(stream.readline, ""):
            yield line
        stream.close()

    def stop(self):
        with self._lock:
            if self._proc is not None:
                try:
                    self._proc.terminate()
                except OSError:
                    pass
                self._proc = None

    def save_log(self, text, name=None):
        """把识别结果写入文本日志，返回路径。"""
        name = name or ("voice_%s.txt" % __import__("time").strftime("%Y%m%d_%H%M%S"))
        path = os.path.join(paths.data_dir("voice"), name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text or "")
        return path

# ---------------------------------------------------------------- 模块级 API
# 界面层（ui_voice）按模块级函数调用，这里提供与类方法等价的便捷入口，
# 使 "from 语音识别 import whisper_wrapper" 后可直接使用 MODELS/status/model_path。
MODELS = WhisperWrapper.MODELS


def status():
    """返回 whisper.cpp 与模型文件的就绪状态（供界面显示）。"""
    wrapper = WhisperWrapper()
    info = wrapper.status()
    info["available"] = info["binary_ok"]
    return info


def model_path(name="base"):
    """按模型名返回本地模型文件路径，找不到时返回空字符串。"""
    return WhisperWrapper(model=name).model_path()


class WhisperEngine(WhisperWrapper):
    """界面层引擎：在 WhisperWrapper 之上把音频路径改为可选参数。"""

    def transcribe(self, wav_path=None, on_line=None, timeout=None):
        if not wav_path:
            raise WhisperUnavailable("请先选择要识别的音频文件")
        return WhisperWrapper.transcribe(self, wav_path, on_line=on_line, timeout=timeout)
