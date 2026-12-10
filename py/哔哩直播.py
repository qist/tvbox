#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 哔哩哔哩直播：匿名指纹注册 + 本机身份持久化 + 列表/播放地址缓存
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
    "Referer": "https://live.bilibili.com/",
    "Origin": "https://live.bilibili.com",
}
API_LIVE = "https://api.live.bilibili.com"
API_WEB = "https://api.bilibili.com"
TIMEOUT = 10

_STATE_DIR = None
_STATE_LOCK = threading.Lock()
_IDENTITY = "bili_identity.json"
_IDENTITY_TTL = 7 * 86400
_CACHE = "bili_cache.json"
_CACHE_TTL = 6 * 3600
_URL_TTL = 600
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


def _strip(text):
    return re.sub(r"<[^>]+>", "", str(text or "")).strip()


def _pic(url):
    url = str(url or "")
    return "https:" + url if url.startswith("//") else url


class Spider(_BaseSpider):
    def getName(self):
        return "哔哩直播"

    def init(self, extend=""):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)

    # ---------- 匿名注册 / 身份持久化 ----------
    def _identity(self):
        cached = _cache_get("identity", _CACHE_TTL)
        if cached:
            return cached
        data = _read_json(_IDENTITY, {})
        if data.get("buvid3") and time.time() - float(data.get("ts") or 0) < _IDENTITY_TTL:
            _cache_put("identity", data)
            return data
        data = self._register()
        if data:
            _write_json(_IDENTITY, data)
            _cache_put("identity", data)
        return data or {}

    def _register(self):
        try:
            r = self.s.get(API_WEB + "/x/frontend/finger/spi", timeout=TIMEOUT)
            j = r.json()
            if j.get("code") == 0:
                d = j.get("data") or {}
                if d.get("b_3"):
                    return {"buvid3": d.get("b_3"), "buvid4": d.get("b_4") or "", "ts": time.time()}
        except Exception:
            pass
        return {}

    def _cookies(self):
        ident = self._identity()
        cookie = "buvid3=%s" % ident.get("buvid3", "")
        if ident.get("buvid4"):
            cookie += "; buvid4=%s" % ident.get("buvid4")
        return cookie

    def _get(self, url, params=None, retry=True):
        headers = dict(HEADERS, Cookie=self._cookies())
        try:
            r = self.s.get(url, params=params, headers=headers, timeout=TIMEOUT)
            j = r.json()
            code = j.get("code")
            if code in (-352, -412, -401) and retry:
                _write_json(_IDENTITY, {})
                _cache_put("identity", {})
                return self._get(url, params, False)
            if code == 0:
                return j.get("data") or {}
        except Exception:
            pass
        return {}

    # ---------- 列表 ----------
    def _areas(self):
        cached = _cache_get("areas", 86400)
        if cached:
            return cached
        data = self._get(API_LIVE + "/room/v1/area/getList")
        out = []
        for item in data if isinstance(data, list) else []:
            try:
                out.append({"id": str(item.get("id")), "name": str(item.get("name"))})
            except Exception:
                continue
        if out:
            _cache_put("areas", out)
        return out

    def _room_list(self, parent_id, page):
        key = "list:%s:%s" % (parent_id, page)
        cached = _cache_get(key, 60)
        if cached:
            return cached
        data = self._get(API_LIVE + "/room/v1/area/getRoomList", {
            "parent_area_id": parent_id, "area_id": 0, "page": page,
            "page_size": 30, "sort_type": "online",
        })
        out = []
        for it in data if isinstance(data, list) else []:
            rid = str(it.get("roomid") or it.get("room_id") or "")
            if not rid:
                continue
            out.append({
                "vod_id": rid,
                "vod_name": _strip(it.get("title")) or _strip(it.get("uname")) or rid,
                "vod_pic": _pic(it.get("cover") or it.get("user_cover")),
                "vod_remarks": "👁%s %s" % (it.get("online", ""), _strip(it.get("area_name"))),
            })
        _cache_put(key, out)
        return out

    def homeContent(self, filter):
        classes = [{"type_id": "0", "type_name": "推荐"}]
        classes += [{"type_id": a["id"], "type_name": a["name"]} for a in self._areas()]
        return {"class": classes, "list": []}

    def homeVideoContent(self):
        return {"list": self._room_list("0", 1)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        out = self._room_list(str(tid), pg)
        return {"page": pg, "pagecount": pg + 1, "limit": len(out),
                           "total": len(out), "list": out}

    # ---------- 详情 / 播放 ----------
    def _play_url(self, rid, qn=10000):
        key = "play:%s:%s" % (rid, qn)
        cached = _cache_get(key, 120)
        if cached:
            return cached
        data = self._get(API_LIVE + "/room/v1/Room/playUrl", {
            "cid": rid, "qn": qn, "platform": "web",
        })
        durl = data.get("durl") or []
        if durl:
            url = durl[0].get("url") or ""
            if url:
                _cache_put(key, url)
                return url
        return ""

    def detailContent(self, ids):
        rid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        info = self._get(API_LIVE + "/room/v1/Room/get_info", {"room_id": rid})
        name = _strip(info.get("title")) or rid
        live = str(info.get("live_status")) == "1"
        play = self._play_url(rid) if live else ""
        vod = {
            "vod_id": rid,
            "vod_name": name,
            "vod_pic": info.get("user_cover") or info.get("keyframe") or "",
            "vod_content": _strip(info.get("description")) or ("" if live else "当前未开播"),
            "vod_play_from": "哔哩直播",
            "vod_play_url": ("原画$%s|10000|%s" % (rid, play)) if play else "",
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        rid, qn, url = str(id), "10000", ""
        parts = rid.split("|")
        if len(parts) == 3:
            rid, qn, url = parts
        url = self._play_url(rid, qn) or url
        return {
            "parse": 0,
            "jx": 0,
            "url": url,
            "header": {
                "User-Agent": UA,
                "Referer": "https://live.bilibili.com/",
                "Origin": "https://live.bilibili.com",
            },
        }

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg or 1)
        ck = "search:%s:%s" % (key, pg)
        cached = _cache_get(ck, 60)
        if cached is not None:
            out = cached
        else:
            data = self._get(API_WEB + "/x/web-interface/search/type", {
                "search_type": "live_room", "keyword": key, "page": pg,
            })
            out = []
            for it in (data.get("result") or []):
                rid = str(it.get("roomid") or "")
                if not rid:
                    continue
                out.append({
                    "vod_id": rid,
                    "vod_name": _strip(it.get("title")) or rid,
                    "vod_pic": _pic(it.get("cover") or it.get("user_cover")),
                    "vod_remarks": "👁%s %s" % (it.get("online", ""), _strip(it.get("uname"))),
                })
            _cache_put(ck, out)
        return {"page": pg, "pagecount": pg + 1, "limit": len(out),
                           "total": len(out), "list": out}

    def localProxy(self, param):
        return [404, "text/plain", b""]
