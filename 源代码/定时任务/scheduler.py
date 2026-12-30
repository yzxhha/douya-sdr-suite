# -*- coding: utf-8 -*-
"""定时任务调度：按时间窗自动扫描频率区间，检测到信号即联动录音/截图/日志。"""
import datetime as _dt
import json
import os
import threading
import time

from 通用 import logger, paths

_log = logger.get("sched")


class SchedulerTask:
    """一条定时任务。时间使用本地时间的 HH:MM，支持跨零点窗口。"""

    def __init__(self, name="新任务", start="00:00", end="23:59",
                 freq_start=144e6, freq_end=146e6, step=25000.0, dwell=2.0,
                 repeat="daily", enabled=True, record=True, task_id=None):
        self.id = task_id or ("task_%d" % (int(time.time() * 1000) % 1000000))
        self.name = name or "新任务"
        self.start = self._norm_time(start)
        self.end = self._norm_time(end)
        self.freq_start = float(freq_start)
        self.freq_end = float(freq_end)
        self.step = max(1000.0, float(step))
        self.dwell = max(0.2, float(dwell))
        self.repeat = repeat if repeat in ("daily", "once") else "daily"
        self.enabled = bool(enabled)
        self.record = bool(record)
        self.last_run = ""
        self.triggered = 0

    @staticmethod
    def _norm_time(text):
        try:
            parts = str(text or "").replace("：", ":").split(":")
            hh, mm = int(parts[0]), int(parts[1])
            if 0 <= hh < 24 and 0 <= mm < 60:
                return "%02d:%02d" % (hh, mm)
        except (IndexError, ValueError):
            pass
        return "00:00"

    def _minutes(self, text):
        hh, mm = [int(x) for x in text.split(":")]
        return hh * 60 + mm

    def in_window(self, now=None):
        """判断当前是否在任务时间窗内（支持跨零点）。"""
        now = now or _dt.datetime.now()
        cur = now.hour * 60 + now.minute
        start = self._minutes(self.start)
        end = self._minutes(self.end)
        if start <= end:
            return start <= cur < end
        return cur >= start or cur < end

    def frequency_list(self):
        """展开扫描频率点，最多 2000 个点防止失控。"""
        if self.freq_end <= self.freq_start:
            return [self.freq_start]
        count = int((self.freq_end - self.freq_start) // self.step) + 1
        count = min(count, 2000)
        return [self.freq_start + i * self.step for i in range(count)]

    def to_dict(self):
        return {"id": self.id, "name": self.name, "start": self.start, "end": self.end,
                "freq_start": self.freq_start, "freq_end": self.freq_end,
                "step": self.step, "dwell": self.dwell, "repeat": self.repeat,
                "enabled": self.enabled, "record": self.record,
                "last_run": self.last_run, "triggered": self.triggered}

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            return None
        return cls(name=data.get("name"), start=data.get("start"),
                   end=data.get("end"), freq_start=data.get("freq_start", 144e6),
                   freq_end=data.get("freq_end", 146e6), step=data.get("step", 25000),
                   dwell=data.get("dwell", 2.0), repeat=data.get("repeat", "daily"),
                   enabled=data.get("enabled", True), record=data.get("record", True),
                   task_id=data.get("id"))


class Scheduler:
    """任务集合与状态机。tick() 由主循环定期调用，便于测试注入时间。"""

    def __init__(self, path=None):
        self.path = path or os.path.join(paths.data_dir("scheduler"), "tasks.json")
        self.tasks = []
        self._lock = threading.RLock()
        self._active = {}
        self.events = []
        self.load()

    # ---------- 持久化 ----------
    def save(self):
        with self._lock:
            try:
                paths.ensure_dir(os.path.dirname(self.path))
                with open(self.path, "w", encoding="utf-8") as f:
                    json.dump([t.to_dict() for t in self.tasks], f,
                              ensure_ascii=False, indent=2)
                return True
            except OSError as exc:
                _log.warning("保存定时任务失败: %s", exc)
                return False

    def load(self):
        if not os.path.exists(self.path):
            return False
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as exc:
            _log.warning("读取定时任务失败: %s", exc)
            return False
        self.tasks = [SchedulerTask.from_dict(d) for d in data
                      if isinstance(d, dict)][:1000]
        self.tasks = [t for t in self.tasks if t is not None]
        return True

    # ---------- 增删 ----------
    def add(self, task):
        if not isinstance(task, SchedulerTask):
            raise TypeError("只能添加 SchedulerTask")
        with self._lock:
            self.tasks.append(task)
        self.save()
        return task

    def remove(self, task_id):
        with self._lock:
            before = len(self.tasks)
            self.tasks = [t for t in self.tasks if t.id != task_id]
            self._active.pop(task_id, None)
        self.save()
        return before != len(self.tasks)

    def get(self, task_id):
        for t in self.tasks:
            if t.id == task_id:
                return t
        return None

    # ---------- 状态机 ----------
    def tick(self, now=None):
        """推进状态机，返回本次事件列表。"""
        now = now or _dt.datetime.now()
        events = []
        with self._lock:
            for task in self.tasks:
                if not task.enabled:
                    if self._active.pop(task.id, None) is not None:
                        events.append({"type": "stop", "task": task.name, "id": task.id})
                    continue
                inside = task.in_window(now)
                running = self._active.get(task.id)
                if inside and not running:
                    self._active[task.id] = "scan"
                    task.last_run = now.strftime("%Y-%m-%d %H:%M:%S")
                    events.append({"type": "start", "task": task.name, "id": task.id,
                                   "freqs": task.frequency_list(),
                                   "record": task.record})
                elif not inside and running:
                    self._active.pop(task.id, None)
                    events.append({"type": "stop", "task": task.name, "id": task.id})
                    if task.repeat == "once":
                        task.enabled = False
                        self.save()
        self.events.extend(events)
        del self.events[:-200]
        return events

    def active_tasks(self):
        with self._lock:
            return [self.get(tid) for tid in self._active.keys()]

    def summary(self):
        return [{"id": t.id, "name": t.name, "窗口": "%s-%s" % (t.start, t.end),
                 "频率": "%s-%s" % (t.freq_start, t.freq_end),
                 "启用": t.enabled} for t in self.tasks]

    # ---------- 后台驱动 ----------
    def start_background(self, interval=10.0, on_event=None):
        """启动后台线程定期 tick；返回线程对象。"""
        stop = threading.Event()

        def _loop():
            while not stop.is_set():
                try:
                    for ev in self.tick():
                        if callable(on_event):
                            try:
                                on_event(ev)
                            except Exception as exc:
                                _log.warning("定时任务回调异常: %s", exc)
                except Exception as exc:
                    _log.warning("定时任务 tick 异常: %s", exc)
                stop.wait(interval)

        thread = threading.Thread(target=_loop, name="scheduler", daemon=True)
        thread.stop_flag = stop
        thread.start()
        return thread


def default_tasks():
    """首次启动时的示例任务（不自动启用，避免打扰）。"""
    return [
        SchedulerTask(name="业余卫星守听", start="08:00", end="09:00",
                      freq_start=145.8e6, freq_end=146.0e6, step=5000,
                      repeat="daily", enabled=False),
        SchedulerTask(name="航空频段扫描", start="12:00", end="13:00",
                      freq_start=118e6, freq_end=137e6, step=25000,
                      repeat="daily", enabled=False),
    ]
