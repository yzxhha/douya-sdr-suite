# -*- coding: utf-8 -*-
"""定时任务面板。

任务按闹钟方式管理：名称、时段、频率区间、步进、驻留时间、是否录音。
到点后由主窗口的定时器调用 Scheduler.tick()，事件通过回调交给控制器执行。
"""

import tkinter as tk
from tkinter import ttk, messagebox

from locales.language import t
from 定时任务.scheduler import Scheduler, SchedulerTask


class SchedulerPanel(ttk.Frame):
    """定时任务面板。"""

    def __init__(self, master, controller=None, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.controller = controller
        self.scheduler = Scheduler()
        self._build()
        self.refresh()

    def _build(self):
        ttk.Label(self, text=t("sched.title"), style="Title.TLabel").pack(anchor="w", padx=6, pady=(4, 2))
        bar = ttk.Frame(self, style="TPanel.TFrame")
        bar.pack(fill="x", padx=6)
        self.name_var = tk.StringVar(value=t("sched.add"))
        ttk.Entry(bar, textvariable=self.name_var, width=10).pack(side="left")
        self.start_var = tk.StringVar(value="00:00")
        ttk.Entry(bar, textvariable=self.start_var, width=6).pack(side="left", padx=2)
        self.end_var = tk.StringVar(value="23:59")
        ttk.Entry(bar, textvariable=self.end_var, width=6).pack(side="left")
        ttk.Label(bar, text=t("label.start_freq"), style="Panel.TLabel").pack(side="left", padx=(6, 0))
        self.f0_var = tk.StringVar(value="144.000M")
        ttk.Entry(bar, textvariable=self.f0_var, width=9).pack(side="left", padx=2)
        ttk.Label(bar, text=t("label.stop_freq"), style="Panel.TLabel").pack(side="left")
        self.f1_var = tk.StringVar(value="146.000M")
        ttk.Entry(bar, textvariable=self.f1_var, width=9).pack(side="left", padx=2)
        ttk.Label(bar, text=t("sched.step"), style="Panel.TLabel").pack(side="left", padx=(6, 0))
        self.step_var = tk.StringVar(value="25k")
        ttk.Entry(bar, textvariable=self.step_var, width=6).pack(side="left", padx=2)
        ttk.Button(bar, text=t("btn.add"), command=self.add_task, width=6).pack(side="left", padx=3)

        self.tree = ttk.Treeview(self, columns=("name", "time", "range", "step", "rec"),
                                 show="headings", height=8)
        for col, key, width in (("name", "label.name", 90), ("time", "sched.time", 90),
                                ("range", "sched.range", 170), ("step", "sched.step", 60),
                                ("rec", "sched.record", 50)):
            self.tree.heading(col, text=t(key))
            self.tree.column(col, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=6, pady=3)
        self.tree.bind("<Double-1>", lambda e: self.toggle_enabled())

        bottom = ttk.Frame(self, style="TPanel.TFrame")
        bottom.pack(fill="x", padx=6, pady=3)
        ttk.Button(bottom, text=t("btn.remove"), command=self.remove_task, width=7).pack(side="left")
        self.record_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(bottom, text=t("sched.record"), variable=self.record_var).pack(side="left", padx=6)
        self.status = ttk.Label(bottom, text=t("sched.empty"), style="Panel.TLabel")
        self.status.pack(side="right")

    # ------------------------------------------------------------ 增删
    def add_task(self):
        """把界面上的参数变成任务对象。"""
        from 通用.timeutil import parse_frequency
        try:
            f0 = parse_frequency(self.f0_var.get())
            f1 = parse_frequency(self.f1_var.get())
            step = parse_frequency(self.step_var.get())
        except Exception as exc:
            messagebox.showerror(t("common.error"), str(exc))
            return None
        if f1 <= f0 or step <= 0:
            messagebox.showerror(t("common.error"), t("error.limit"))
            return None
        task = SchedulerTask(name=self.name_var.get() or t("sched.add"),
                             start=self.start_var.get(), end=self.end_var.get(),
                             freq_start=f0, freq_end=f1, step=step,
                             record=bool(self.record_var.get()))
        self.scheduler.add(task)
        self.scheduler.save()
        self.refresh()
        return task

    def remove_task(self):
        sel = self.tree.selection()
        if not sel:
            return False
        task_id = sel[0]
        self.scheduler.remove(task_id)
        self.scheduler.save()
        self.refresh()
        return True

    def toggle_enabled(self):
        sel = self.tree.selection()
        if not sel:
            return False
        task = self.scheduler.get(sel[0])
        if task is None:
            return False
        task.enabled = not task.enabled
        self.scheduler.save()
        self.refresh()
        return True

    def refresh(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for task in self.scheduler.tasks:
            self.tree.insert("", "end", iid=task.id,
                             values=(task.name if task.enabled else "(%s) %s" % (t("common.off"), task.name),
                                     "%s-%s" % (task.start, task.end),
                                     "%.3f-%.3f" % (task.freq_start / 1e6, task.freq_end / 1e6),
                                     "%.0f" % task.step,
                                     t("common.yes") if task.record else t("common.no")))
        self.status.configure(text=(t("sched.empty") if not self.scheduler.tasks
                                    else "%d" % len(self.scheduler.tasks)))

    # ------------------------------------------------------------ 运行期
    def tick(self, now=None):
        """由主窗口每分钟调用，返回本次触发的事件列表。"""
        events = self.scheduler.tick(now)
        for ev in events:
            if self.controller is not None:
                self.controller.on_schedule_event(ev)
        if events:
            self.refresh()
        return events
