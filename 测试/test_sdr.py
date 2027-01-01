# -*- coding: utf-8 -*-
"""SDR 驱动测试：设备数据库、枚举、模拟源、设备管理器与取数线程。"""

import os
import sys
import time
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from sdr驱动 import device_scanner  # noqa: E402
from sdr驱动.device_manager import DeviceManager, StreamWorker  # noqa: E402
from sdr驱动.mock_source import MockSource, default_mock  # noqa: E402
from sdr驱动.source_base import SdrError  # noqa: E402


class ScannerCase(unittest.TestCase):
    def test_device_database_size(self):
        """支持设备数量必须与 README 表格一致（32 款内置型号）。"""
        self.assertEqual(len(device_scanner.DEVICE_DB), device_scanner.SUPPORTED_DEVICE_COUNT)
        self.assertEqual(device_scanner.SUPPORTED_DEVICE_COUNT, 32)

    def test_identify_rtlsdr(self):
        info = device_scanner.identify(0x0BDA, 0x2838, "Generic RTL2832U")
        self.assertIsNotNone(info)
        self.assertIn("RTL", info.name)

    def test_identify_unknown(self):
        info = device_scanner.identify(0xDEAD, 0xBEEF, "Unknown")
        self.assertIsNone(info)

    def test_identify_generic_fallback(self):
        """库里没有的 VID/PID，只要产品名像 SDR 就应识别为通用设备。"""
        info = device_scanner.identify_generic(0x1111, 0x2222, "MySDR Receiver")
        self.assertIsNotNone(info)
        self.assertEqual(info.driver, "auto")
        self.assertEqual(device_scanner.identify_generic(0x1111, 0x2222, "USB Keyboard"), None)

    def test_network_device(self):
        dev = device_scanner.network_device("192.168.1.20", 1234)
        self.assertEqual(dev.driver, "rtl_tcp")
        self.assertEqual(dev.key, "rtl_tcp-192.168.1.20:1234")
        self.assertEqual(dev.interface, "network")

    def test_mock_device_fields(self):
        dev = device_scanner.mock_device()
        self.assertTrue(dev.mock)
        self.assertEqual(dev.driver, "mock")
        self.assertIn("mock", dev.key)
        self.assertGreater(dev.freq[1], dev.freq[0])

    def test_scan_includes_mock(self):
        devices = device_scanner.scan_devices(include_mock=True)
        self.assertTrue(any(d.mock for d in devices))

    def test_scan_without_mock(self):
        """无真实硬件时不应凭空造出模拟设备，但仍保留固定的网络入口。"""
        devices = device_scanner.scan_devices(usb_entries=[], include_mock=False)
        self.assertFalse(any(d.mock for d in devices))
        self.assertTrue(all(d.driver == "rtl_tcp" for d in devices))

    def test_scan_with_fake_usb(self):
        entry = {"vid": 0x1D50, "pid": 0x6089, "product": "HackRF One", "serial": "X1"}
        devices = device_scanner.scan_devices(usb_entries=[entry], include_mock=False)
        real = [d for d in devices if d.driver != "rtl_tcp"]
        self.assertEqual(len(real), 1)
        self.assertIn("HackRF", real[0].name)

    def test_describe_environment(self):
        env = device_scanner.describe_environment()
        self.assertEqual(env["device_count"], 32)
        self.assertEqual(env["supports"], 32)
        self.assertIn("platform", env)


class MockSourceCase(unittest.TestCase):
    def test_read_returns_complex(self):
        src = default_mock()
        src.open()
        block = src.read_samples(4096)
        self.assertEqual(block.size, 4096)
        self.assertTrue(np.iscomplexobj(block))
        src.close()

    def test_continuous_phase(self):
        """连续读取时相位必须连续，否则频谱会出现断点。"""
        src = default_mock(center_freq=100e6)
        src.open()
        a = src.read_samples(1024)
        b = src.read_samples(1024)
        all_iq = np.concatenate([a, b])
        spec = np.abs(np.fft.fftshift(np.fft.fft(all_iq)))
        # 若有相位跳变，谱会明显扩散
        self.assertGreater(np.max(spec), 10 * np.median(spec))
        src.close()

    def test_close_then_read_raises(self):
        src = MockSource()
        with self.assertRaises(SdrError):
            src.read_samples(128)

    def test_set_gain_and_rate(self):
        src = MockSource()
        src.open()
        self.assertTrue(src.set_sample_rate(1024000))
        self.assertAlmostEqual(src.sample_rate, 1024000)
        lo, hi, step = src.gain_range()
        self.assertLess(lo, hi)
        self.assertTrue(src.set_gain(hi))
        src.close()


class DeviceManagerCase(unittest.TestCase):
    def test_open_close(self):
        manager = DeviceManager()
        info = device_scanner.mock_device()
        src = manager.open(info)
        self.assertIsNotNone(src)
        self.assertTrue(src.is_open)
        manager.close()
        self.assertIsNone(manager.current)

    def test_profile_isolation(self):
        """不同设备各自保存配置，切换设备不丢参数。"""
        from 通用.config_store import ConfigStore
        tmp = os.path.join(os.path.dirname(__file__), "_tmp_cfg.json")
        cfg = ConfigStore(path=tmp)
        cfg.load()
        manager = DeviceManager(cfg)
        manager.open(device_scanner.mock_device())
        manager.current.set_center_freq(433e6)
        manager.save_current()
        saved = cfg.device_section(device_scanner.mock_device().key)
        self.assertAlmostEqual(float(saved.get("last_frequency", 0)), 433e6)
        manager.close()
        manager.close()
        if os.path.exists(tmp):
            os.remove(tmp)

    def test_stream_worker(self):
        src = default_mock()
        src.open()
        worker = StreamWorker(src, block_size=1024, queue_depth=2)
        worker.start()
        block = worker.get_block(timeout=2.0)
        self.assertIsNotNone(block)
        self.assertEqual(len(block), 1024)
        worker.stop()
        self.assertFalse(worker.is_running)
        src.close()

    def test_check_once_without_device(self):
        manager = DeviceManager()
        events = manager.check_once()
        self.assertIsInstance(events, list)


if __name__ == "__main__":
    unittest.main()
