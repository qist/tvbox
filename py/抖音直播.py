#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 抖音直播：ttwid 匿名注册 + 本机身份持久化 + 分区页/播放地址缓存
import json
import os
import re
import tempfile
import threading
import time

import requests

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36")
HEADERS = {
    "User-Agent": UA,
    "Referer": "https://live.douyin.com/",
}
TIMEOUT = 15

CATEGORIES = [
    ("1", "推荐"), ("105", "舞蹈"), ("102", "音乐"), ("101", "聊天"),
    ("103", "游戏"), ("104", "二次元"), ("106", "文化"), ("107", "生活"),
    ("108", "运动"), ("1010045", "王者荣耀"), ("1010032", "和平精英"),
    ("1010017", "无畏契约"), ("1010003", "CSGO"), ("1011032", "三角洲行动"),
    ("1010014", "英雄联盟"), ("1010146", "QQ飞车端游"), ("1010042", "火影忍者手游"),
    ("1010055", "金铲铲之战"),
]
QUALITY_NAME = {"FULL_HD1": "原画", "HD1": "高清", "SD1": "标清", "SD2": "流畅"}

_STATE_DIR = None
_STATE_LOCK = threading.Lock()
_IDENTITY = "douyin_identity.json"
_CACHE = "douyin_cache.json"
_CACHE_TTL = 6 * 3600
_FILES_ROOTS = (
    "/data/user/0/com.fongmi.android.tv/files",
    "/data/data/com.fongmi.android.tv/files",
    "/data/user/0/com.fongmi.android.tv332/files",
    "/data/data/com.fongmi.android.tv332/files",
    "/data/user/0/com.fongmi.android.oktv/files",
    "/data/data/com.fongmi.android.oktv/files",
)


def _state_dir():
    global _STATE_DIR
    if _STATE_DIR and os.path.isdir(_STATE_DIR):
        return _STATE_DIR
    for root in _FILES_ROOTS:
        try:
            path = os.path.join(root, "live_state")
            os.makedirs(path, exist_ok=True)
            probe = os.path.join(path, ".w")
            with open(probe, "wb") as fh:
                fh.write(b"1")
            os.remove(probe)
            _STATE_DIR = path
            return path
        except Exception:
            continue
    _STATE_DIR = tempfile.gettempdir()
    return _STATE_DIR


def _read_json(name, default):
    try:
        with open(os.path.join(_state_dir(), name), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def _write_json(name, data):
    try:
        path = os.path.join(_state_dir(), name)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def _cache_get(key, ttl):
    with _STATE_LOCK:
        data = _read_json(_CACHE, {})
        item = data.get(key)
        if isinstance(item, list) and len(item) == 2 and time.time() - item[0] < ttl:
            return item[1]
    return None


def _cache_put(key, value):
    with _STATE_LOCK:
        data = _read_json(_CACHE, {})
        now = time.time()
        data = {k: v for k, v in data.items()
                if isinstance(v, list) and len(v) == 2 and now - v[0] < _CACHE_TTL}
        data[key] = [now, value]
        _write_json(_CACHE, data)


def _clean(text):
    return re.sub(r"<[^>]+>", "", str(text or "")).strip()


class Spider(_BaseSpider):
    def getName(self):
        return "抖音直播"

    def init(self, extend=""):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)
        self._ident = None

    # ---------- 匿名注册 / 身份持久化 ----------
    def _identity(self, force=False):
        if self._ident and not force:
            return self._ident
        if not force:
            with _STATE_LOCK:
                data = _read_json(_IDENTITY, {})
            if data.get("ttwid") and time.time() - float(data.get("ts") or 0) < 7 * 86400:
                self.s.cookies.set("ttwid", data["ttwid"], domain=".douyin.com", path="/")
                self._ident = data
                return data
        try:
            self.s.get("https://live.douyin.com/", timeout=TIMEOUT)
            ttwid = self.s.cookies.get("ttwid")
            if ttwid:
                data = {"ttwid": ttwid, "ts": time.time()}
                _write_json(_IDENTITY, data)
                self._ident = data
                return data
        except Exception:
            pass
        self._ident = {}
        return {}

    def _enter(self, rid):
        params = {
            "aid": 6383, "app_name": "douyin_web", "live_id": 1,
            "device_platform": "web", "language": "zh-CN", "enter_from": "web_live",
            "cookie_enabled": "true", "screen_width": 1920, "screen_height": 1080,
            "browser_language": "zh-CN", "browser_platform": "Win32",
            "browser_name": "Chrome", "browser_version": "136.0.0.0",
            "web_rid": rid,
        }
        for attempt in range(2):
            self._identity(force=attempt > 0)
            try:
                r = self.s.get("https://live.douyin.com/webcast/room/web/enter/",
                               params=params, timeout=TIMEOUT)
                if r.status_code == 200 and r.content:
                    return r.json()
            except Exception:
                pass
        return {}

    # ---------- 列表 ----------
    def _rooms(self, cat, page):
        key = "list:%s" % cat
        cached = _cache_get(key, 90)
        if cached:
            return cached
        try:
            r = self.s.get("https://live.douyin.com/category/" + str(cat), timeout=TIMEOUT)
            r.encoding = "utf-8"
            html = r.text.replace('\\"', '"').replace('\\/', '/').replace('\\u0026', '&')
        except Exception:
            html = ""
        out = []
        marks = list(re.finditer(r'"web_rid":"(\d+)"', html))
        for i, m in enumerate(marks):
            rid = m.group(1)
            start = marks[i - 1].end() if i else max(0, m.start() - 8000)
            before = html[start:m.start()]
            after = html[m.end():marks[i + 1].start() if i + 1 < len(marks) else m.end() + 12000]
            titles = re.findall(r'"title":"([^"]{0,100})"', before)
            nicks = re.findall(r'"nickname":"([^"]{0,60})"', before)
            covers = re.findall(r'"cover":"(https?://[^"]+)"', after)
            name = _clean(titles[-1]) if titles else ""
            nick = _clean(nicks[-1]) if nicks else ""
            out.append({
                "vod_id": rid,
                "vod_name": name or nick or rid,
                "vod_pic": covers[0].replace("&amp;", "&") if covers else "",
                "vod_remarks": nick,
            })
        if out:
            _cache_put(key, out)
        return out

    def homeContent(self, filter):
        return {"class": [{"type_id": i, "type_name": n} for i, n in CATEGORIES],
                           "list": []}

    def homeVideoContent(self):
        return {"list": self._rooms("1", 1)}

    def categoryContent(self, tid, pg, filter, extend):
        out = self._rooms(str(tid), 1)
        return {"page": 1, "pagecount": 1, "limit": len(out),
                           "total": len(out), "list": out}

    # ---------- 详情 / 播放 ----------
    def _play_lines(self, rid, room=None):
        cached = _cache_get("play:%s" % rid, 120)
        if cached:
            return cached
        if room is None:
            j = self._enter(rid)
            rooms = (j.get("data") or {}).get("data") or []
            room = rooms[0] if rooms else {}
        if str(room.get("status")) != "2":
            return []
        stream = room.get("stream_url") or {}
        flv = stream.get("flv_pull_url") or {}
        lines = []
        seen = set()
        for key in ("FULL_HD1", "HD1", "SD1", "SD2"):
            url = (flv.get(key) or "").replace("http://", "https://", 1)
            if url and url not in seen:
                seen.add(url)
                lines.append((QUALITY_NAME.get(key, key), url))
        if not lines:
            hls = stream.get("hls_pull_url_map") or {}
            for key in ("FULL_HD1", "HD1", "SD1", "SD2"):
                url = (hls.get(key) or "").replace("http://", "https://", 1)
                if url and url not in seen:
                    seen.add(url)
                    lines.append((QUALITY_NAME.get(key, key), url))
        if lines:
            _cache_put("play:%s" % rid, lines)
        return lines

    def detailContent(self, ids):
        rid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        j = self._enter(rid)
        data = j.get("data") or {}
        rooms = data.get("data") or []
        room = rooms[0] if rooms else {}
        live = str(room.get("status")) == "2"
        cover = room.get("cover") or {}
        if isinstance(cover, dict):
            urls = cover.get("url_list") or []
            pic = urls[0] if urls else ""
        else:
            pic = str(cover or "")
        lines = self._play_lines(rid, room) if live else []
        play = "#".join("%s$%s@%s@%s" % (name, rid, name, url) for name, url in lines)
        vod = {
            "vod_id": rid,
            "vod_name": _clean(room.get("title")) or rid,
            "vod_pic": pic,
            "vod_content": (data.get("user") or {}).get("nickname") or ("" if live else "当前未开播"),
            "vod_play_from": "抖音直播",
            "vod_play_url": play,
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        rid, name, url = str(id), "", ""
        parts = rid.split("@")
        if len(parts) == 3:
            rid, name, url = parts
        expire = 0
        q = re.search(r"[?&]expire=(\d+)", url)
        if q:
            expire = int(q.group(1))
        if not url or expire < time.time() + 60:
            lines = self._play_lines(rid)
            if lines:
                for qname, qurl in lines:
                    if qname == name or not url:
                        url = qurl
                        break
                url = url or lines[0][1]
        return {
            "parse": 0,
            "jx": 0,
            "url": url,
            "header": {
                "User-Agent": UA,
                "Referer": "https://live.douyin.com/",
            },
        }

    def searchContent(self, key, quick, pg="1"):
        return {"page": 1, "pagecount": 1, "limit": 0, "total": 0, "list": []}

    def localProxy(self, param):
        return [404, "text/plain", b""]
