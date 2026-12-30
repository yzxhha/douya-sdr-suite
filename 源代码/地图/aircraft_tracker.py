# -*- coding: utf-8 -*-
"""地图目标跟踪：ADS-B 飞机、AIS 船舶、APRS 台站统一维护带拖尾的航迹。"""
import time


class TrackTarget:
    """一个地图目标（飞机/船舶/台站）。"""

    __slots__ = ("ident", "kind", "lat", "lon", "alt", "speed", "heading",
                 "label", "trail", "updated", "extra")

    def __init__(self, ident, kind, lat, lon, label="", alt=None, speed=None,
                 heading=None):
        self.ident = str(ident)
        self.kind = kind
        self.lat = float(lat)
        self.lon = float(lon)
        self.alt = alt
        self.speed = speed
        self.heading = heading
        self.label = label or self.ident
        self.trail = []
        self.updated = time.time()
        self.extra = {}

    def update(self, lat, lon, alt=None, speed=None, heading=None, label=None, trail_max=30):
        self.lat = float(lat)
        self.lon = float(lon)
        if alt is not None:
            self.alt = alt
        if speed is not None:
            self.speed = speed
        if heading is not None:
            self.heading = heading
        if label:
            self.label = label
        self.trail.append((self.lat, self.lon))
        del self.trail[:-trail_max]
        self.updated = time.time()

    def to_dict(self):
        return {"ident": self.ident, "kind": self.kind, "lat": self.lat,
                "lon": self.lon, "alt": self.alt, "speed": self.speed,
                "heading": self.heading, "label": self.label,
                "trail": self.trail[-10:]}


class AircraftTracker:
    """统一跟踪器：喂入不同来源的报文，输出地图要素。"""

    def __init__(self, trail_max=30, expire_seconds=300):
        self.targets = {}
        self.trail_max = int(trail_max)
        self.expire_seconds = float(expire_seconds)

    def update_from_adsb(self, rec):
        """输入 ADS-B 解码记录（含 icao/lat/lon/altitude_ft/callsign）。"""
        if not isinstance(rec, dict):
            return None
        lat, lon = rec.get("lat"), rec.get("lon")
        if lat is None or lon is None:
            return None
        ident = str(rec.get("icao") or rec.get("ident") or "")
        if not ident:
            return None
        target = self.targets.get(ident)
        label = rec.get("callsign") or ident
        alt = rec.get("altitude_ft")
        speed = rec.get("speed_kt")
        heading = rec.get("track_deg")
        if target is None:
            target = TrackTarget(ident, "aircraft", lat, lon, label=label, alt=alt,
                                 speed=speed, heading=heading)
            target.extra["icao"] = ident
            self.targets[ident] = target
        else:
            target.update(lat, lon, alt, speed, heading, label, self.trail_max)
        return target

    def update_from_opensky(self, states):
        """OpenSky API 的 state vectors：每项是数组，按官方字段顺序解析。"""
        count = 0
        for s in (states or []):
            try:
                icao = s[0]
                callsign = (s[1] or "").strip()
                lon = s[5]
                lat = s[6]
                alt = s[13] if len(s) > 13 else s[7]
                speed = s[9]
                heading = s[10]
            except (IndexError, TypeError):
                continue
            if lat is None or lon is None:
                continue
            rec = {"icao": icao, "callsign": callsign, "lat": lat, "lon": lon,
                   "altitude_ft": (alt * 3.28084) if alt else None,
                   "speed_kt": speed, "track_deg": heading}
            if self.update_from_adsb(rec):
                count += 1
        return count

    def update_from_ais(self, rec):
        """AIS 报文：mmsi/lat/lon/sog/cog/name。"""
        if not isinstance(rec, dict):
            return None
        lat, lon = rec.get("lat"), rec.get("lon")
        if lat is None or lon is None:
            return None
        ident = str(rec.get("mmsi") or "")
        if not ident:
            return None
        target = self.targets.get(ident)
        if target is None:
            target = TrackTarget(ident, "vessel", lat, lon,
                                 label=rec.get("name") or ident,
                                 speed=rec.get("sog"), heading=rec.get("cog"))
            self.targets[ident] = target
        else:
            target.update(lat, lon, None, rec.get("sog"), rec.get("cog"),
                          rec.get("name"), self.trail_max)
        return target

    def update_from_aprs(self, rec):
        if not isinstance(rec, dict):
            return None
        lat, lon = rec.get("lat"), rec.get("lon")
        if lat is None or lon is None:
            return None
        ident = str(rec.get("source") or "")
        if not ident:
            return None
        target = self.targets.get(ident)
        if target is None:
            target = TrackTarget(ident, "station", lat, lon, label=ident)
            target.extra["comment"] = rec.get("comment", "")
            self.targets[ident] = target
        else:
            target.update(lat, lon, label=ident, trail_max=self.trail_max)
        return target

    def expire(self, now=None):
        """清理超时目标，返回被删除的标识列表。"""
        now = now or time.time()
        dead = [k for k, v in self.targets.items() if now - v.updated > self.expire_seconds]
        for k in dead:
            del self.targets[k]
        return dead

    def by_kind(self, kind):
        return [t for t in self.targets.values() if t.kind == kind]

    def to_features(self, kinds=None):
        """转成地图要素列表（含拖尾）。"""
        out = []
        for t in self.targets.values():
            if kinds and t.kind not in kinds:
                continue
            item = t.to_dict()
            item["trail"] = list(t.trail)
            out.append(item)
        return out

    def to_geojson(self):
        feats = []
        for item in self.to_features():
            feats.append({"type": "Feature",
                          "properties": {"ident": item["ident"], "label": item["label"],
                                         "kind": item["kind"], "alt": item["alt"],
                                         "speed": item["speed"], "heading": item["heading"]},
                          "geometry": {"type": "Point",
                                       "coordinates": [item["lon"], item["lat"]]}})
        return {"type": "FeatureCollection", "features": feats}
