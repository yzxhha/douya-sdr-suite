# -*- coding: utf-8 -*-
"""卫星追踪：TLE 解析、开普勒轨道推演、过境预报与自动调谐联动。"""
import datetime as _dt
import math

MU_KM3_S2 = 398600.4418
EARTH_RADIUS_KM = 6371.0
EARTH_ROTATION = 86164.0905  # 恒星日秒数


def parse_tle(text):
    """解析两行式轨道根数；输入可以是 2 行或 3 行（含名称）。"""
    if not text:
        return None
    lines = [ln.rstrip() for ln in str(text).replace("\r", "").split("\n") if ln.strip()]
    name = ""
    if len(lines) >= 3 and not lines[0].startswith("1 "):
        name = lines[0].strip()
        lines = lines[1:]
    if len(lines) < 2 or not lines[0].startswith("1"):
        return None
    l1, l2 = lines[0], lines[1]
    try:
        epoch_year = int(l1[18:20])
        epoch_year += 2000 if epoch_year < 57 else 1900
        epoch_day = float(l1[20:32])
        inclination = float(l2[8:16])
        raan = float(l2[17:25])
        ecc = float("0." + l2[26:33].strip())
        argp = float(l2[34:42])
        mean_anomaly = float(l2[43:51])
        mean_motion = float(l2[52:63])
        norad = l1[2:7].strip()
    except (ValueError, IndexError):
        return None
    return {
        "name": name or ("NORAD %s" % norad),
        "norad": norad,
        "epoch_year": epoch_year,
        "epoch_day": epoch_day,
        "inclination": inclination,
        "raan": raan,
        "eccentricity": ecc,
        "arg_perigee": argp,
        "mean_anomaly": mean_anomaly,
        "mean_motion": mean_motion,
        "line1": l1,
        "line2": l2,
        "epoch": epoch_to_datetime(epoch_year, epoch_day),
    }


def epoch_to_datetime(year, day_of_year):
    """TLE 历元（年 + 小数日）转 UTC 时间。"""
    base = _dt.datetime(year, 1, 1, tzinfo=_dt.timezone.utc)
    return base + _dt.timedelta(days=float(day_of_year) - 1.0)


def _solve_kepler(mean_anomaly, ecc):
    """牛顿迭代求偏近点角。"""
    m = math.fmod(mean_anomaly, 2.0 * math.pi)
    e = max(0.0, min(0.9999, float(ecc)))
    ea = m if e < 0.8 else math.pi
    for _ in range(20):
        f = ea - e * math.sin(ea) - m
        fp = 1.0 - e * math.cos(ea)
        if abs(fp) < 1e-12:
            break
        step = f / fp
        ea -= step
        if abs(step) < 1e-10:
            break
    return ea


def _gmst(dt):
    """格林尼治平恒星时（弧度）。"""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_dt.timezone.utc)
    jd = (dt - _dt.datetime(2000, 1, 1, 12, tzinfo=_dt.timezone.utc)).total_seconds() / 86400.0
    deg = 280.46061837 + 360.98564736629 * jd
    return math.radians(deg % 360.0)


class SatelliteTracker:
    """给定 TLE 与观测点，计算任意时刻的方位角/仰角/距离与过境窗口。"""

    def __init__(self, observer_lat=39.9042, observer_lon=116.4074, observer_alt_m=0.0):
        self.lat = float(observer_lat)
        self.lon = float(observer_lon)
        self.alt_m = float(observer_alt_m)
        self.tle = None

    def set_observer(self, lat, lon, alt_m=0.0):
        self.lat = float(lat)
        self.lon = float(lon)
        self.alt_m = float(alt_m or 0.0)

    def set_tle(self, tle_text):
        tle = parse_tle(tle_text)
        if tle is None:
            raise ValueError("TLE 数据格式无法解析")
        self.tle = tle
        return tle

    def _position_eci(self, when):
        """返回 ECI 坐标（km）与地心距。"""
        tle = self.tle or {}
        n_rad_s = float(tle["mean_motion"]) * 2.0 * math.pi / 86400.0
        a = (MU_KM3_S2 / (n_rad_s ** 2)) ** (1.0 / 3.0)
        e = float(tle["eccentricity"])
        epoch = tle["epoch"]
        if when.tzinfo is None:
            when = when.replace(tzinfo=_dt.timezone.utc)
        dt_s = (when - epoch).total_seconds()
        # J2 长期摄动：升交点赤经与近地点幅值的缓慢进动，显著提升多日预报精度
        inc0 = math.radians(float(tle["inclination"]))
        p_semi = a * (1.0 - e * e)
        j2 = 0.00108262998905
        ratio = (EARTH_RADIUS_KM / p_semi) ** 2
        raan_dot = -1.5 * n_rad_s * j2 * ratio * math.cos(inc0)
        argp_dot = 0.75 * n_rad_s * j2 * ratio * (5.0 * math.cos(inc0) ** 2 - 1.0)
        m_dot = n_rad_s * (1.0 + 1.5 * j2 * ratio * math.sqrt(1.0 - e * e)
                           * (1.0 - 1.5 * math.sin(inc0) ** 2))
        m = math.radians(float(tle["mean_anomaly"])) + m_dot * dt_s
        ea = _solve_kepler(m, e)
        nu = 2.0 * math.atan2(math.sqrt(1.0 + e) * math.sin(ea / 2.0),
                              math.sqrt(1.0 - e) * math.cos(ea / 2.0))
        r = a * (1.0 - e * math.cos(ea))
        xp, yp = r * math.cos(nu), r * math.sin(nu)
        inc = inc0
        raan = math.radians(float(tle["raan"])) + raan_dot * dt_s
        argp = math.radians(float(tle["arg_perigee"])) + argp_dot * dt_s
        cos_o, sin_o = math.cos(raan), math.sin(raan)
        cos_i, sin_i = math.cos(inc), math.sin(inc)
        cos_w, sin_w = math.cos(argp), math.sin(argp)
        x = (cos_o * cos_w - sin_o * sin_w * cos_i) * xp + \
            (-cos_o * sin_w - sin_o * cos_w * cos_i) * yp
        y = (sin_o * cos_w + cos_o * sin_w * cos_i) * xp + \
            (-sin_o * sin_w + cos_o * cos_w * cos_i) * yp
        z = (sin_w * sin_i) * xp + (cos_w * sin_i) * yp
        return x, y, z, r

    def _topocentric(self, when):
        """返回方位角/仰角/斜距（度、度、公里）。"""
        x, y, z, r = self._position_eci(when)
        theta = _gmst(when)
        xe = x * math.cos(theta) + y * math.sin(theta)
        ye = -x * math.sin(theta) + y * math.cos(theta)
        ze = z
        lat = math.radians(self.lat)
        lon = math.radians(self.lon)
        obs_r = (EARTH_RADIUS_KM + self.alt_m / 1000.0)
        ox = obs_r * math.cos(lat) * math.cos(lon)
        oy = obs_r * math.cos(lat) * math.sin(lon)
        oz = obs_r * math.sin(lat)
        dx, dy, dz = xe - ox, ye - oy, ze - oz
        # ENU 变换
        east = -math.sin(lon) * dx + math.cos(lon) * dy
        north = -math.sin(lat) * math.cos(lon) * dx - math.sin(lat) * math.sin(lon) * dy + \
            math.cos(lat) * dz
        up = math.cos(lat) * math.cos(lon) * dx + math.cos(lat) * math.sin(lon) * dy + \
            math.sin(lat) * dz
        rng = math.sqrt(east ** 2 + north ** 2 + up ** 2)
        el = math.degrees(math.atan2(up, math.sqrt(east ** 2 + north ** 2)))
        az = math.degrees(math.atan2(east, north)) % 360.0
        sub_lat = math.degrees(math.atan2(ze, math.sqrt(xe ** 2 + ye ** 2)))
        sub_lon = math.degrees(math.atan2(ye, xe))
        return {"az": az, "el": el, "range_km": rng,
                "sub_lat": sub_lat, "sub_lon": sub_lon, "alt_km": r - EARTH_RADIUS_KM}

    def look_angles(self, when=None):
        if self.tle is None:
            raise ValueError("尚未设置 TLE")
        when = when or _dt.datetime.now(_dt.timezone.utc)
        info = self._topocentric(when)
        info["above_horizon"] = info["el"] > 0.0
        info["time"] = when
        return info

    def predict_passes(self, start=None, hours=24.0, min_elevation=0.0,
                       step_seconds=30.0):
        """扫描未来一段时间，返回过境列表（按 AOS 排序）。"""
        if self.tle is None:
            raise ValueError("尚未设置 TLE")
        start = start or _dt.datetime.now(_dt.timezone.utc)
        if start.tzinfo is None:
            start = start.replace(tzinfo=_dt.timezone.utc)
        step = float(step_seconds)
        total = int(float(hours) * 3600.0 / step)
        passes = []
        current = None
        for i in range(total + 1):
            when = start + _dt.timedelta(seconds=i * step)
            info = self._topocentric(when)
            if info["el"] >= float(min_elevation):
                if current is None:
                    current = {"aos": when, "max_el": info["el"], "max_el_time": when,
                               "az_aos": info["az"]}
                if info["el"] > current["max_el"]:
                    current["max_el"] = info["el"]
                    current["max_el_time"] = when
                    current["az_max"] = info["az"]
                current["los"] = when
                current["az_los"] = info["az"]
            else:
                if current is not None:
                    current["duration_s"] = (current["los"] - current["aos"]).total_seconds()
                    passes.append(current)
                    current = None
        if current is not None:
            current["duration_s"] = (current["los"] - current["aos"]).total_seconds()
            passes.append(current)
        for p in passes:
            p.setdefault("az_max", p.get("az_aos", 0.0))
        return passes

    def next_pass(self, hours=24.0, min_elevation=10.0):
        passes = self.predict_passes(hours=hours, min_elevation=min_elevation)
        return passes[0] if passes else None

    def auto_tune_frequency(self, pass_info, downlink_hz):
        """过境期间的建议调谐动作：返回是否应当切频。"""
        if not pass_info or downlink_hz <= 0:
            return None
        if pass_info.get("max_el", 0.0) < 5.0:
            return None
        return {"freq": float(downlink_hz), "at": pass_info.get("aos")}
