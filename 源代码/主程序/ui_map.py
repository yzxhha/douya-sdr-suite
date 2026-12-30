# -*- coding: utf-8 -*-
"""地图与定位面板。

- 底图：优先使用本地缓存的 OSM 瓦片，无缓存时退化为经纬网格；
- 叠加图层：ADS-B 飞机、AIS 船舶、APRS 台站、业余信标、探空气球、卫星轨迹、VOR 方位线；
- 信号覆盖圈：按当前信号强度估算半径并以半透明圆显示，可手动改写半径；
- 用户定位：点击地图设置接收机坐标，作为覆盖圈圆心与距离计算基准；
- 支持导出 KML / GeoJSON。
"""

import io
import math
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import numpy as np
from matplotlib.figure import Figure

from 主程序.plot_canvas import embed_canvas
from matplotlib.patches import Circle

from locales.language import t
from 地图 import map_offline
from 地图.coverage_circle import CoverageCircle, color_for_radius, export_geojson, export_kml
from 地图.user_location import ReceiverLocation, haversine
from 主程序.ui_theme import palette

LAYER_META = {
    "adsb": {"label": "map.overlay.adsb", "color": "#4da3ff", "marker": "^"},
    "ais": {"label": "map.overlay.ais", "color": "#2ecc71", "marker": "s"},
    "aprs": {"label": "map.overlay.aprs", "color": "#f1c40f", "marker": "o"},
    "beacon": {"label": "map.overlay.beacon", "color": "#e67e22", "marker": "D"},
    "balloon": {"label": "map.overlay.balloon", "color": "#ffffff", "marker": "*"},
    "satellite": {"label": "map.overlay.satellite", "color": "#00d1d1", "marker": "P"},
    "vor": {"label": "map.overlay.vor", "color": "#9b59b6", "marker": "X"},
}


class MapPanel(ttk.Frame):
    """地图面板。"""

    def __init__(self, master, controller=None, config=None, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.controller = controller
        self.config_store = config
        self.colors = palette("dark")
        self.location = ReceiverLocation()
        self.circles = []
        self.features = []
        self.layer_vars = {}
        self._placeholder = None
        self._build()
        if config is not None:
            self._load_receiver(config)

    def _build(self):
        bar = ttk.Frame(self, style="TPanel.TFrame")
        bar.pack(fill="x", padx=6, pady=(4, 2))
        ttk.Label(bar, text=t("map.base_layer"), style="Panel.TLabel").pack(side="left")
        self.base_var = tk.StringVar(value="osm")
        base_box = ttk.Combobox(bar, textvariable=self.base_var,
                                values=("osm", "satellite", "terrain"), width=10, state="readonly")
        base_box.pack(side="left", padx=3)
        base_box.bind("<<ComboboxSelected>>", lambda e: self.redraw())
        ttk.Label(bar, text=t("map.radius_m"), style="Panel.TLabel").pack(side="left", padx=(8, 0))
        self.radius_var = tk.StringVar(value="")
        entry = ttk.Entry(bar, textvariable=self.radius_var, width=8)
        entry.pack(side="left", padx=2)
        entry.bind("<Return>", lambda e: self.apply_radius())
        ttk.Button(bar, text=t("btn.set_my_location"), command=self.toggle_pick,
                   width=12).pack(side="left", padx=3)
        ttk.Button(bar, text=t("btn.export_kml"), command=self.export_kml_file, width=10).pack(side="right")
        ttk.Button(bar, text=t("btn.export_geojson"), command=self.export_geojson_file,
                   width=10).pack(side="right", padx=3)

        layers = ttk.Frame(self, style="TPanel.TFrame")
        layers.pack(fill="x", padx=6)
        for key in map_offline.OVERLAY_LAYERS:
            var = tk.BooleanVar(value=(key == "adsb"))
            self.layer_vars[key] = var
            ttk.Checkbutton(layers, text=t(LAYER_META[key]["label"]), variable=var,
                            command=self._sync_layers).pack(side="left", padx=1)

        self.figure = Figure(figsize=(5.2, 3.6), dpi=96)
        self.figure.patch.set_facecolor(self.colors["bg"])
        self.ax = self.figure.add_subplot(111)
        self.ax.set_facecolor(self.colors["panel_alt"])
        self.ax.set_xlabel(t("map.longitude"))
        self.ax.set_ylabel(t("map.latitude"))
        self.canvas = embed_canvas(self.figure, self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=6, pady=3)
        self.canvas.mpl_connect("button_press_event", self._on_click)
        self.status = ttk.Label(self, text="", style="Panel.TLabel")
        self.status.pack(anchor="w", padx=6)
        self.pick_mode = False
        self.redraw()

    # ------------------------------------------------------------ 坐标
    def _load_receiver(self, config):
        try:
            lat = float(config.get("receiver.lat", 39.9042))
            lon = float(config.get("receiver.lon", 116.4074))
            self.location.set(lat, lon, save=False)
        except Exception:
            self.location.set(39.9042, 116.4074, save=False)
        self.redraw()
        self._update_status()

    def set_location(self, lat, lon, persist=True):
        """设置接收机位置并刷新显示。"""
        try:
            self.location.set(lat, lon, save=persist)
        except ValueError as exc:
            messagebox.showerror(t("common.error"), str(exc))
            return False
        if persist and self.config_store is not None:
            self.config_store.update({"receiver": {"lat": float(lat), "lon": float(lon)}})
            self.config_store.save()
        self.redraw()
        self._update_status()
        return True

    def _update_status(self):
        lat, lon = self.location.lat, self.location.lon
        self.status.configure(text="%s %.4f, %.4f" % (t("map.my_location"), lat, lon))

    def toggle_pick(self):
        """切换"点选定位"模式。"""
        self.pick_mode = not self.pick_mode
        self.status.configure(text=t("map.click_to_set") if self.pick_mode else
                              "%s %.4f, %.4f" % (t("map.my_location"), self.location.lat, self.location.lon))

    def _on_click(self, event):
        if event.inaxes is not self.ax or event.xdata is None:
            return
        if event.button == 1 and self.pick_mode:
            self.set_location(event.ydata, event.xdata)
            self.pick_mode = False
        elif event.button == 3:
            self._nearest_tune(event.ydata, event.xdata)

    def _nearest_tune(self, lat, lon):
        """右键把最近的信号源频率调谐到设备。"""
        best = None
        best_d = None
        for feat in self.features:
            if "freq" not in feat:
                continue
            d = haversine(lat, lon, feat.get("lat", 0), feat.get("lon", 0))
            if best_d is None or d < best_d:
                best, best_d = feat, d
        if best is not None and self.controller is not None:
            self.controller.tune(float(best["freq"]))

    # ------------------------------------------------------------ 图层同步
    def _sync_layers(self):
        if self.controller is not None:
            for key, var in self.layer_vars.items():
                self.controller.set_layer_enabled(key, bool(var.get()))
        self.redraw()

    def set_features(self, features):
        """接收控制器推送的叠加要素。"""
        self.features = list(features or [])
        self.after(0, self.redraw)

    # ------------------------------------------------------------ 覆盖圈
    def add_circle(self, dbm, freq, name=None):
        """根据信号强度新增一个覆盖圈。"""
        circle = CoverageCircle.from_signal(self.location.lat, self.location.lon, dbm, freq,
                                            label=name or (t("coverage.auto") + " %.1f dBm" % float(dbm)))
        self.circles.append(circle)
        self.redraw()
        return circle

    def clear_circles(self):
        self.circles = []
        self.redraw()

    def apply_radius(self):
        """把输入框里的半径（公里）应用到最近一个覆盖圈。"""
        text = (self.radius_var.get() or "").strip()
        if not text or not self.circles:
            return
        try:
            km = float(text)
        except ValueError:
            return
        self.circles[-1].set_radius(km * 1000.0)
        self.redraw()

    def circles_payload(self):
        return [c.to_geojson() for c in self.circles]

    def export_kml_file(self, path=None):
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".kml",
                                                filetypes=[("KML", "*.kml")])
            if not path:
                return None
        try:
            return export_kml(self.circles, path)
        except Exception as exc:
            messagebox.showerror(t("common.error"), str(exc))
        return None

    def export_geojson_file(self, path=None):
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".geojson",
                                                filetypes=[("GeoJSON", "*.geojson")])
            if not path:
                return None
        try:
            return export_geojson(self.circles, path)
        except Exception as exc:
            messagebox.showerror(t("common.error"), str(exc))
        return None

    # ------------------------------------------------------------ 绘制
    def redraw(self):
        """重绘底图、覆盖圈与叠加要素。"""
        self.ax.clear()
        colors = self.colors
        self.ax.set_facecolor(colors["panel_alt"])
        lat, lon = self.location.lat, self.location.lon
        span = 2.5
        self.ax.set_xlim(lon - span, lon + span)
        self.ax.set_ylim(lat - span * 0.7, lat + span * 0.7)
        self.ax.grid(True, color=colors["grid"], linewidth=0.4, alpha=0.6)
        self.ax.set_aspect(1.0 / max(math.cos(math.radians(lat)), 1e-6))
        # 底图瓦片（仅使用缓存，不触网）
        try:
            self._draw_cached_tiles(lon, lat, span)
        except Exception:
            pass
        # 覆盖圈
        for circle in self.circles:
            radius_deg = circle.radius_m / 111320.0
            if radius_deg <= 0:
                continue
            patch = Circle((circle.lon, circle.lat), radius_deg,
                           facecolor=circle.color, edgecolor=circle.color,
                           alpha=0.28, linewidth=1.0)
            self.ax.add_patch(patch)
            self.ax.text(circle.lon, circle.lat + radius_deg, circle.radius_text(),
                         ha="center", va="bottom", fontsize=7, color=circle.color)
        # 叠加要素
        for key in map_offline.OVERLAY_LAYERS:
            if not self.layer_vars[key].get():
                continue
            meta = LAYER_META[key]
            for feat in self.features:
                if feat.get("kind") != key:
                    continue
                fx, fy = feat.get("lon"), feat.get("lat")
                if fx is None or fy is None:
                    continue
                self.ax.plot([fx], [fy], marker=meta["marker"], markersize=4,
                             color=meta["color"], linestyle="none")
                label = feat.get("label")
                if label:
                    self.ax.annotate(label, (fx, fy), fontsize=6, color=colors["fg_dim"],
                                     xytext=(3, 3), textcoords="offset points")
        # 用户位置
        self.ax.plot([lon], [lat], marker="^", markersize=9, color=colors["bad"])
        self.ax.annotate(t("map.my_location"), (lon, lat), fontsize=8, color=colors["bad"],
                         xytext=(6, -12), textcoords="offset points")
        self.canvas.draw_idle()

    def _draw_cached_tiles(self, lon, lat, span):
        """把缓存瓦片贴到图上；无缓存时静默跳过。"""
        zoom = 10
        cache = map_offline.TileCache()
        if cache.cached_tile_count() == 0:
            return
        x0, y0 = map_offline.lonlat_to_tile(lon - span, lat + span * 0.7, zoom)
        x1, y1 = map_offline.lonlat_to_tile(lon + span, lat - span * 0.7, zoom)
        for tx in range(int(x0), int(x1) + 1):
            for ty in range(int(y0), int(y1) + 1):
                if not cache.has_tile(zoom, tx, ty):
                    continue
                data = cache.get_tile(zoom, tx, ty)
                if not data:
                    continue
                img = _decode_tile(data)
                if img is None:
                    continue
                left, top = map_offline.tile_to_lonlat(tx, ty, zoom)
                right, bottom = map_offline.tile_to_lonlat(tx + 1, ty + 1, zoom)
                self.ax.imshow(img, extent=[left, right, bottom, top], aspect="auto", zorder=0)

    def apply_colors(self, colors):
        self.colors = colors
        self.redraw()


def _decode_tile(data):
    """把瓦片图片解码成 RGB 数组；PIL 不可用时返回 None。"""
    try:
        from PIL import Image
        return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
    except Exception:
        return None
