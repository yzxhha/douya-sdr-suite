# -*- coding: utf-8 -*-
"""语音识别面板（Whisper 本地调用）。

- 选择模型 tiny / base / small / medium；
- 可调推理线程数；
- 启动后以流式方式接收 whisper.cpp 的输出，逐行追加到文本框；
- 自动保存识别日志。
"""

import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from locales.language import t
from 语音识别 import whisper_wrapper
from 通用 import paths
from 通用.logger import get


class VoicePanel(ttk.Frame):
    """语音识别面板。"""

    def __init__(self, master, controller=None, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.controller = controller
        self.engine = None
        self.log = get("voice")
        self._build()
        self.refresh_status()

    def _build(self):
        ttk.Label(self, text=t("panel.voice"), style="Title.TLabel").pack(anchor="w", padx=6, pady=(4, 2))
        row1 = ttk.Frame(self, style="TPanel.TFrame")
        row1.pack(fill="x", padx=6)
        ttk.Label(row1, text=t("voice.model"), style="Panel.TLabel").pack(side="left")
        self.model_var = tk.StringVar(value="base")
        ttk.Combobox(row1, textvariable=self.model_var, values=whisper_wrapper.MODELS,
                     width=7, state="readonly").pack(side="left", padx=3)
        ttk.Label(row1, text=t("voice.threads"), style="Panel.TLabel").pack(side="left", padx=(8, 0))
        self.threads_var = tk.StringVar(value="4")
        ttk.Spinbox(row1, from_=1, to=32, textvariable=self.threads_var, width=4).pack(side="left", padx=3)
        self.lang_var = tk.StringVar(value="auto")
        ttk.Combobox(row1, textvariable=self.lang_var, values=("auto", "zh", "en"),
                     width=6, state="readonly").pack(side="left", padx=3)

        row2 = ttk.Frame(self, style="TPanel.TFrame")
        row2.pack(fill="x", padx=6, pady=3)
        ttk.Button(row2, text=t("btn.start"), command=self.start, width=8).pack(side="left")
        ttk.Button(row2, text=t("btn.stop"), command=self.stop, width=8).pack(side="left", padx=3)
        ttk.Button(row2, text=t("btn.save_log"), command=self.save_log, width=9).pack(side="left")
        self.status = ttk.Label(row2, text="", style="Panel.TLabel")
        self.status.pack(side="right")

        self.text = tk.Text(self, height=10, wrap="word", bg="#232428", fg="#e6e6e6",
                            insertbackground="#e6e6e6", relief="flat",
                            font=("Microsoft YaHei UI", 9))
        self.text.pack(fill="both", expand=True, padx=6, pady=3)
        self.hint = ttk.Label(self, text=t("voice.hint"), style="Panel.TLabel", wraplength=380)
        self.hint.pack(anchor="w", padx=6, pady=(0, 4))

    # ------------------------------------------------------------ 状态
    def refresh_status(self):
        """查询 whisper.cpp 与模型文件是否就绪。"""
        status = whisper_wrapper.status()
        if status.get("available"):
            self.status.configure(text=t("voice.ready") % status.get("binary", ""))
        else:
            self.status.configure(text=t("voice.unavailable"))

    def _model_path(self):
        return whisper_wrapper.model_path(self.model_var.get())

    # ------------------------------------------------------------ 控制
    def start(self):
        """选择音频文件后在后台线程中启动一次转录。"""
        name = self.model_var.get()
        model = whisper_wrapper.model_path(name)
        if not model or not os.path.isfile(model):
            messagebox.showwarning(t("common.warning"), t("voice.model_missing") % name)
            return
        wav = filedialog.askopenfilename(title=t("panel.voice"),
                                         filetypes=[("WAV", "*.wav"), ("所有文件", "*.*")],
                                         initialdir=paths.data_dir("record"))
        if not wav:
            return
        try:
            self.engine = whisper_wrapper.WhisperEngine(model=name,
                                                       threads=int(self.threads_var.get() or 4),
                                                       language=self.lang_var.get())
        except whisper_wrapper.WhisperUnavailable as exc:
            messagebox.showerror(t("common.error"), str(exc))
            return
        except Exception as exc:
            self.log.error("启动语音识别失败: %s", exc)
            messagebox.showerror(t("common.error"), str(exc))
            return
        self.status.configure(text=t("voice.running"))
        engine = self.engine

        def _worker():
            """后台线程执行转写，避免界面卡死；结果通过回调回主线程。"""
            try:
                engine.transcribe(wav, on_line=self.append_line)
                self.status_update(t("voice.ready") % "")
            except whisper_wrapper.WhisperUnavailable as exc:
                self.status_update(str(exc))
            except Exception as exc:
                self.log.error("语音识别失败: %s", exc)
                self.status_update(str(exc))

        threading.Thread(target=_worker, name="whisper", daemon=True).start()

    def status_update(self, text):
        """线程安全地更新状态标签。"""
        self.after(0, lambda: self.status.configure(text=text))

    def stop(self):
        """停止转录并回收子进程。"""
        if self.engine is not None:
            try:
                self.engine.stop()
            except Exception as exc:
                self.log.debug("停止语音识别异常: %s", exc)
        self.engine = None
        self.status.configure(text=t("voice.stopped"))

    def append_line(self, line):
        """流式回调，切回主线程写控件。"""
        self.after(0, lambda: self._append(line))

    def _append(self, line):
        self.text.insert("end", str(line) + "\n")
        self.text.see("end")
        if self.controller is not None:
            try:
                self.controller.log_transcript(str(line))
            except Exception:
                pass

    def save_log(self, path=None):
        """保存识别文本日志。"""
        content = self.text.get("1.0", "end").strip()
        if not content:
            return None
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".txt",
                                                filetypes=[("TXT", "*.txt")],
                                                initialdir=paths.data_dir())
            if not path:
                return None
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content + "\n")
        return path
