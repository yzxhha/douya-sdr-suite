# -*- coding: utf-8 -*-
"""定时任务测试：时间窗、频率展开、持久化、tick 事件。"""

import datetime
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from 定时任务.scheduler import Scheduler, SchedulerTask, default_tasks  # noqa: E402


class TaskCase(unittest.TestCase):
    def test_time_norm(self):
        task = SchedulerTask(start="9:5", end="21:00")
        self.assertEqual(task.start, "09:05")
        self.assertEqual(task.end, "21:00")

    def test_window_normal(self):
        task = SchedulerTask(start="08:00", end="12:00")
        self.assertTrue(task.in_window(datetime.datetime(2026, 12, 30, 10, 0)))
        self.assertFalse(task.in_window(datetime.datetime(2026, 12, 30, 13, 0)))

    def test_window_cross_midnight(self):
        task = SchedulerTask(start="22:00", end="02:00")
        self.assertTrue(task.in_window(datetime.datetime(2026, 12, 30, 23, 30)))
        self.assertTrue(task.in_window(datetime.datetime(2026, 12, 30, 1, 30)))
        self.assertFalse(task.in_window(datetime.datetime(2026, 12, 30, 12, 0)))

    def test_frequency_list(self):
        task = SchedulerTask(freq_start=144e6, freq_end=144.1e6, step=25000)
        freqs = task.frequency_list()
        self.assertEqual(len(freqs), 5)
        self.assertAlmostEqual(freqs[1] - freqs[0], 25000)

    def test_frequency_list_capped(self):
        task = SchedulerTask(freq_start=0, freq_end=1766e6, step=1000)
        self.assertLessEqual(len(task.frequency_list()), 2000)

    def test_roundtrip_dict(self):
        task = SchedulerTask(name="气象传真", start="06:00", end="07:00",
                             freq_start=8.6e6, freq_end=8.6e6, step=5000)
        restored = SchedulerTask.from_dict(task.to_dict())
        self.assertEqual(restored.id, task.id)
        self.assertEqual(restored.name, "气象传真")
        self.assertAlmostEqual(restored.freq_start, 8.6e6)

    def test_default_tasks(self):
        tasks = default_tasks()
        self.assertTrue(tasks)
        for task in tasks:
            self.assertTrue(task.name)
            self.assertLessEqual(len(task.frequency_list()), 2000)


class SchedulerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="douya_sched_")
        self.path = os.path.join(self.tmp, "scheduler.json")

    def tearDown(self):
        for name in os.listdir(self.tmp):
            os.remove(os.path.join(self.tmp, name))
        os.rmdir(self.tmp)

    def test_add_remove_get(self):
        sch = Scheduler(path=self.path)
        task = SchedulerTask(name="测试任务", start="00:00", end="23:59")
        sch.add(task)
        self.assertIsNotNone(sch.get(task.id))
        self.assertTrue(sch.save())
        sch2 = Scheduler(path=self.path)
        sch2.load()
        self.assertIsNotNone(sch2.get(task.id))
        self.assertTrue(sch2.remove(task.id))
        self.assertIsNone(sch2.get(task.id))

    def test_add_rejects_non_task(self):
        sch = Scheduler(path=self.path)
        with self.assertRaises(TypeError):
            sch.add({"name": "字典不是任务"})
        self.assertEqual(len(sch.summary()), 0)

    def test_tick_start_stop(self):
        sch = Scheduler(path=self.path)
        task = SchedulerTask(name="全窗口", start="00:00", end="23:59")
        sch.add(task)
        ev1 = sch.tick(datetime.datetime(2026, 12, 30, 10, 0))
        self.assertEqual(len(ev1), 1)
        self.assertEqual(ev1[0]["type"], "start")
        self.assertEqual(len(ev1[0]["freqs"]), len(task.frequency_list()))
        ev2 = sch.tick(datetime.datetime(2026, 12, 30, 10, 1))
        self.assertEqual(ev2, [])
        # 23:59 已落在窗口之外（窗口为左闭右开），应产生 stop 事件
        ev3 = sch.tick(datetime.datetime(2026, 12, 30, 23, 59))
        self.assertEqual(len(ev3), 1)
        self.assertEqual(ev3[0]["type"], "stop")

    def test_tick_disabled(self):
        sch = Scheduler(path=self.path)
        sch.add(SchedulerTask(name="停用任务", enabled=False))
        self.assertEqual(sch.tick(datetime.datetime(2026, 12, 30, 10, 0)), [])

    def test_active_and_summary(self):
        sch = Scheduler(path=self.path)
        sch.add(SchedulerTask(name="活跃", start="00:00", end="23:59"))
        sch.tick(datetime.datetime(2026, 12, 30, 12, 0))
        self.assertEqual(len(sch.active_tasks()), 1)
        rows = sch.summary()
        self.assertEqual(rows[0]["name"], "活跃")
        self.assertIn("窗口", rows[0])

    def test_persisted_json_valid(self):
        sch = Scheduler(path=self.path)
        sch.add(SchedulerTask(name="中文任务"))
        sch.save()
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertIsInstance(data, list)


if __name__ == "__main__":
    unittest.main()
