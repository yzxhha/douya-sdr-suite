# -*- coding: utf-8 -*-
"""解码器测试：RDS、POCSAG、ADS-B、ACARS、APRS、DCF77、气象传真、DMR。"""

import datetime
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from 解码器 import rds_decoder, pocsag_decoder, adsb_decoder, acars_decoder  # noqa: E402
from 解码器 import aprs_decoder, dcf77_decoder, weather_fax, dmr_decoder  # noqa: E402


def _bits_of_bytes(data, bit_order="msb"):
    bits = []
    for byte in data:
        if isinstance(byte, str):
            byte = ord(byte)
        for k in range(7, -1, -1) if bit_order == "msb" else range(8):
            bits.append((byte >> k) & 1)
    return bits


class RDSCase(unittest.TestCase):
    def test_build_block_shape(self):
        block = rds_decoder.build_block("A", 0x1234)
        self.assertEqual(len(block), 26)
        self.assertTrue(all(b in (0, 1) for b in block))
        # 不同校验偏移构造出的块，低 10 位必须互不相同（说明偏移字生效）
        words = set()
        for offset in ("A", "B", "C", "D"):
            word = 0
            for b in rds_decoder.build_block(offset, 0x1234):
                word = (word << 1) | b
            words.add(word & 0x3FF)
        self.assertEqual(len(words), 4)

    def test_ps_decoding(self):
        dec = rds_decoder.RDSDecoder()
        for segment_bits in rds_decoder.encode_ps(0x1234, "DOUYA FM", pty=3):
            dec.feed_bits(segment_bits)
        self.assertEqual(dec.station_name, "DOUYA FM")
        self.assertEqual(dec.pi, 0x1234)
        self.assertEqual(dec.pty, 3)

    def test_radiotext(self):
        dec = rds_decoder.RDSDecoder()
        for segment_bits in rds_decoder.encode_radiotext(0x4321, "WELCOME "):
            dec.feed_bits(segment_bits)
        self.assertIn("WELCOME", dec.text)

    def test_pty_text_bilingual(self):
        self.assertEqual(rds_decoder.pty_text(1, "zh"), "新闻")
        self.assertNotEqual(rds_decoder.pty_text(1, "en"), "新闻")


class POCSAGCase(unittest.TestCase):
    def test_codeword_syndrome(self):
        word = pocsag_decoder.make_codeword(True, 0x12345)
        flag, data, ok = pocsag_decoder.decode_codeword(word)
        self.assertTrue(ok)
        self.assertEqual(flag, 1)
        self.assertEqual(data, 0x12345)

    def test_decode_message(self):
        decoder = pocsag_decoder.POCSAGDecoder(baud=1200)
        bits = pocsag_decoder.build_batch(1234567, "HELLO WORLD")
        decoder.feed_bits(bits)
        msg = decoder.last
        self.assertIsNotNone(msg)
        self.assertIn("HELLO", msg.get("text", ""))

    def test_one_bit_error_corrected(self):
        decoder = pocsag_decoder.POCSAGDecoder(baud=1200)
        bits = list(pocsag_decoder.build_batch(7654321, "ERROR FIX"))
        bits[100] ^= 1
        decoder.feed_bits(bits)
        self.assertIsNotNone(decoder.last)
        self.assertEqual(decoder.last.get("text"), "ERROR FIX")


class ADSBCase(unittest.TestCase):
    def test_parity(self):
        msg = adsb_decoder.build_df17(0x4840D6, tc=4, me_payload_bits=0)
        self.assertTrue(adsb_decoder.parity_ok(msg))

    def test_callsign_decode(self):
        callsign = "CCA1234"
        payload = 0
        charset = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ#####_###############0123456789######"
        bits = []
        for ch in callsign.ljust(8, "_"):
            bits.extend(adsb_decoder.int_to_bits(charset.index(ch), 6))
        # 56 位 ME：TC=4 占 55..51，分类 50..48，呼号字符 47..0
        me = 0
        me |= (4 << 51)
        me |= (0 << 48)
        for i, bit in enumerate(bits[:48]):
            me |= int(bit) << (47 - i)
        me_payload = 0
        for i, bit in enumerate(bits[:48]):
            me_payload |= int(bit) << (47 - i)
        msg = adsb_decoder.build_df17(0xA12345, 4, me_payload)
        dec = adsb_decoder.ADSBDecoder()
        dec.feed_int(msg)
        rows = dec.snapshot()
        self.assertTrue(rows)
        self.assertEqual(rows[0]["callsign"], callsign)

    def test_cpr_global_position(self):
        lat, lon = 39.9, 116.4
        even = adsb_decoder.encode_cpr(lat, lon, odd=False)
        odd = adsb_decoder.encode_cpr(lat, lon, odd=True)
        res = adsb_decoder.decode_cpr_global(even[0], even[1], odd[0], odd[1], latest_odd=False)
        self.assertAlmostEqual(res[0], lat, delta=0.05)
        self.assertAlmostEqual(res[1], lon, delta=0.05)

    def test_altitude_decode(self):
        # Q=1 的 1216 编码：高度 = N*25 - 1000
        alt_bits = [0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 0, 1]
        value = adsb_decoder.ADSBDecoder._decode_altitude(alt_bits)
        self.assertIsNotNone(value)
        self.assertEqual(value, -775)


class ACARSCase(unittest.TestCase):
    def test_parity(self):
        for byte in (byte for byte in range(256) if bin(byte).count("1") % 2 == 1):
            self.assertTrue(acars_decoder.odd_parity_ok(byte))
            break
        self.assertFalse(acars_decoder.odd_parity_ok(0x03))

    def test_frame_decode(self):
        frame = acars_decoder.build_frame(registration="B-1234", flight="CA1234",
                                          label="H1", text="测试报文")
        dec = acars_decoder.ACARSDecoder()
        dec.feed_bytes(frame)
        rec = dec.last
        self.assertIsNotNone(rec)
        self.assertIn("CA1234", rec.get("flight", ""))

    def test_text_conversion(self):
        self.assertEqual(acars_decoder.to_text([0x48, 0x45, 0x4C, 0x4C, 0x4F]), "HELLO")


class APRSCase(unittest.TestCase):
    def test_crc16(self):
        data = b"123456789"
        self.assertEqual(aprs_decoder.crc16_x25(data) ^ 0xFFFF, 0x6F91)

    def test_position_decode(self):
        frame = aprs_decoder.build_ax25(payload=aprs_decoder.build_position_payload(
            39.9, 116.4, comment="douya test"))
        dec = aprs_decoder.APRSDecoder()
        dec.feed_bytes(frame)
        rec = dec.last
        self.assertIsNotNone(rec)
        self.assertAlmostEqual(rec["lat"], 39.9, delta=0.1)
        self.assertAlmostEqual(rec["lon"], 116.4, delta=0.1)

    def test_bit_stuff_roundtrip(self):
        bits = [1, 1, 1, 1, 1, 0, 1, 0, 1, 1, 0]
        stuffed = aprs_decoder.bit_stuff(bits)
        self.assertEqual(aprs_decoder.bit_unstuff(stuffed), bits)


class DCF77Case(unittest.TestCase):
    def test_encode_decode_minute(self):
        dt = datetime.datetime(2026, 12, 30, 10, 21, tzinfo=datetime.timezone.utc)
        bits = dcf77_decoder.encode_minute(dt)
        self.assertEqual(len(bits), 59)
        dec = dcf77_decoder.DCF77Decoder()
        now = dec.decode_minute(bits)
        self.assertIsNotNone(now)
        self.assertTrue(now["parity_ok"])
        self.assertEqual(now["minute"], 21)
        self.assertEqual(now["hour"], 10)
        self.assertEqual(now["day"], 30)
        self.assertEqual(now["month"], 12)


class WeatherFaxCase(unittest.TestCase):
    def test_tone_level(self):
        sr = 22050
        t = np.arange(sr) / sr
        audio = np.sin(2 * np.pi * 1500 * t)
        self.assertGreater(weather_fax.measure_tone_level(audio, sr, 1500), 0.5)
        self.assertLess(weather_fax.measure_tone_level(audio, sr, 3000), 0.2)

    def test_decode_image(self):
        audio = weather_fax.build_test_signal(sample_rate=22050, lpm=1200, lines=6)
        dec = weather_fax.FAXDecoder(sample_rate=22050, lpm=1200)
        image = dec.decode(audio)
        self.assertEqual(image.ndim, 2)
        self.assertGreater(image.shape[0], 5)


class DMRCase(unittest.TestCase):
    def test_slot_type(self):
        bits = dmr_decoder.build_slot_type_bits(0b1000)
        dec = dmr_decoder.DMRDecoder()
        name, value = dec.slot_type(bits)
        self.assertEqual(value, 0b1000)
        self.assertIn(name, ("voice", "voice_lc", "unknown", "data", "csbk", "mbc"))

    def test_voice_codec_missing(self):
        dec = dmr_decoder.DMRDecoder()
        if not dec.codec_available:
            with self.assertRaises(dmr_decoder.VoiceCodecMissing):
                dec.decode_voice([0] * 49)


if __name__ == "__main__":
    unittest.main()
