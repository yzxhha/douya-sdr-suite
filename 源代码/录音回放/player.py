# -*- coding: utf-8 -*-
"""音频回放：WAV 文件播放，sounddevice 不可用时给出明确错误而不是静默失败。"""
import threading

import numpy as np

from 录音回放.recorder import read_wav
from 通用 import logger

_log = logger.get("io.player")


class PlayerUnavailable(RuntimeError):
    """音频输出设备或 sounddevice 不可用。"""


class AudioPlayer:
    """WAV 回放器，支持后台播放与停止。"""

    def __init__(self, device=None):
        self.device = device
        self._thread = None
        self._stop = threading.Event()
        self.playing = False
        self.last_error = None

    def available(self):
        try:
            import sounddevice  # noqa: F401
            return True
        except Exception:
            return False

    def play(self, path, blocking=False, speed=1.0):
        """播放 WAV 文件；speed 只支持 1.0（变速请用 IQ 回放）。"""
        data, rate = read_wav(path)
        if data is None or rate <= 0:
            raise PlayerUnavailable("音频文件不可用: %s" % path)
        try:
            import sounddevice as sd
        except Exception as exc:
            raise PlayerUnavailable("未安装 sounddevice，无法播放音频") from exc
        self._stop.clear()
        self.playing = True

        def _run():
            try:
                sd.play(data.astype(np.float32), rate, device=self.device)
                sd.wait()
            except Exception as exc:
                self.last_error = str(exc)
                _log.warning("音频播放失败: %s", exc)
            finally:
                self.playing = False

        if blocking:
            _run()
        else:
            self._thread = threading.Thread(target=_run, name="audio-play", daemon=True)
            self._thread.start()
        return True

    def stop(self):
        self._stop.set()
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass
        self.playing = False
        return True
