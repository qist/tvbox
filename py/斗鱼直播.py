#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 斗鱼直播：匿名设备标识持久化 + getH5PlayV1 纯 Python 签名 + 播放地址缓存
import hashlib
import json
import os
import tempfile
import threading
import time
import uuid

import requests

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

UA = "Mozilla/5.0"
HEADERS = {
    "User-Agent": UA,
    "Referer": "https://www.douyu.com/",
}
TIMEOUT = 10

_STATE_DIR = None
_STATE_LOCK = threading.Lock()
_IDENTITY = "douyu_identity.json"
_CACHE = "douyu_cache.json"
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


def _md5(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()


class Spider(_BaseSpider):
    def getName(self):
        return "斗鱼直播"

    def init(self, extend=""):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)

    # ---------- 匿名设备标识 ----------
    def _did(self):
        with _STATE_LOCK:
            data = _read_json(_IDENTITY, {})
            did = str(data.get("did") or "")
            if len(did) == 32:
                return did
            did = uuid.uuid4().hex
            _write_json(_IDENTITY, {"did": did, "ts": time.time()})
            return did

    # ---------- 列表 ----------
    def _categories(self):
        cached = _cache_get("cates", 86400)
        if cached:
            return cached
        try:
            r = self.s.get("https://m.douyu.com/api/cate/list", timeout=TIMEOUT)
            data = r.json().get("data") or {}
            items = [c for c in (data.get("cate2Info") or [])
                     if c.get("shortName") and c.get("cate2Name")]
            items.sort(key=lambda c: int(c.get("count") or 0), reverse=True)
            out = [{"type_id": str(c["shortName"]), "type_name": str(c["cate2Name"])}
                   for c in items[:28]]
        except Exception:
            out = []
        if out:
            _cache_put("cates", out)
        return out

    def _rooms(self, tid, page):
        key = "list:%s:%s" % (tid, page)
        cached = _cache_get(key, 60)
        if cached:
            return cached
        url = "https://m.douyu.com/api/room/list?page=%d&type=%s" % (page, tid)
        out = []
        try:
            data = self.s.get(url, timeout=TIMEOUT).json().get("data") or {}
            for it in data.get("list") or []:
                rid = str(it.get("rid") or "")
                if not rid:
                    continue
                out.append({
                    "vod_id": rid,
                    "vod_name": str(it.get("roomName") or "").replace("&nbsp;", " ").strip() or rid,
                    "vod_pic": it.get("roomSrc") or it.get("verticalSrc") or "",
                    "vod_remarks": "🔥%s %s" % (it.get("hn", ""), it.get("nickname", "")),
                })
        except Exception:
            pass
        _cache_put(key, out)
        return out

    def homeContent(self, filter):
        classes = self._categories()
        if not classes:
            classes = [{"type_id": "LOL", "type_name": "英雄联盟"},
                       {"type_id": "wzry", "type_name": "王者荣耀"},
                       {"type_id": "TVgame", "type_name": "主机游戏"}]
        return {"class": classes, "list": []}

    def homeVideoContent(self):
        return {"list": self._rooms("", 1)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        out = self._rooms(str(tid), pg)
        return {"page": pg, "pagecount": pg + 1, "limit": len(out),
                           "total": len(out), "list": out}

    # ---------- 详情 / 播放 ----------
    def _room_info(self, rid):
        try:
            data = self.s.get("https://www.douyu.com/betard/" + rid, timeout=TIMEOUT).json()
            return data.get("room") or {}
        except Exception:
            return {}

    def _encryption(self):
        try:
            r = self.s.get("https://www.douyu.com/wgapi/livenc/liveweb/websec/getEncryption",
                           params={"did": self._did()}, timeout=TIMEOUT)
            data = r.json().get("data") or {}
            if data.get("key") and data.get("enc_data"):
                return data
        except Exception:
            pass
        return {}

    def _play_url(self, rid, rate="0"):
        cached = _cache_get("play:%s" % rid, 120)
        if cached:
            return cached
        enc = self._encryption()
        if not enc:
            return ""
        ts = str(int(time.time()))
        sign_str = "" if str(enc.get("is_special")) == "1" else str(rid) + ts
        auth = str(enc.get("rand_str") or "")
        try:
            rounds = max(0, int(enc.get("enc_time") or 0))
        except Exception:
            rounds = 0
        for _ in range(rounds):
            auth = _md5(auth + str(enc.get("key")))
        auth = _md5(auth + str(enc.get("key")) + sign_str)
        body = {
            "enc_data": enc.get("enc_data"), "tt": ts, "did": self._did(),
            "auth": auth, "cdn": "", "rate": str(rate),
            "hevc": "0", "fa": "0", "ive": "0",
        }
        try:
            data = self.s.post("https://www.douyu.com/lapi/live/getH5PlayV1/" + str(rid),
                               data=body, timeout=TIMEOUT).json().get("data") or {}
        except Exception:
            return ""
        base = str(data.get("rtmp_url") or "").rstrip("/")
        live = str(data.get("rtmp_live") or "")
        if base and live:
            url = base + "/" + live
            _cache_put("play:%s" % rid, url)
            return url
        return ""

    def detailContent(self, ids):
        rid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        room = self._room_info(rid)
        name = str(room.get("room_name") or room.get("owner_name") or rid)
        live = str(room.get("show_status")) == "1"
        play = self._play_url(rid) if live else ""
        vod = {
            "vod_id": rid,
            "vod_name": name,
            "vod_pic": room.get("room_pic") or "",
            "vod_content": "" if live else "当前未开播",
            "vod_play_from": "斗鱼直播",
            "vod_play_url": ("原画$%s@0@%s" % (rid, play)) if play else "",
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        rid, rate, url = str(id), "0", ""
        parts = rid.split("@")
        if len(parts) == 3:
            rid, rate, url = parts
        url = self._play_url(rid, rate) or url
        return {
            "parse": 0,
            "jx": 0,
            "url": url,
            "header": {
                "User-Agent": UA,
                "Referer": "https://www.douyu.com/",
            },
        }

    def searchContent(self, key, quick, pg="1"):
        return {"page": 1, "pagecount": 1, "limit": 0, "total": 0, "list": []}

    def localProxy(self, param):
        return [404, "text/plain", b""]
