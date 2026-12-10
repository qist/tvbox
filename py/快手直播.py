#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 快手直播：匿名会话 + 本机状态缓存 + 多清晰度直连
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
    "Referer": "https://live.kuaishou.com/",
}
TIMEOUT = 15
QUALITY_NAME = {"BLUE_RAY": "蓝光", "HIGH": "超清", "STANDARD": "高清", "LOW": "流畅"}

_STATE_DIR = None
_STATE_LOCK = threading.Lock()
_CACHE = "kuaishou_cache.json"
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


def _state(html):
    marker = "window.__INITIAL_STATE__"
    pos = html.find(marker)
    if pos < 0:
        return {}
    text = html[pos:]
    text = text[text.find("=") + 1:].lstrip()
    try:
        obj, _ = json.JSONDecoder().raw_decode(re.sub(r"\bundefined\b", "null", text))
        return obj
    except Exception:
        return {}


def _representations(play_urls):
    groups = []
    if isinstance(play_urls, dict):
        for key in ("h264", "hevc"):
            group = play_urls.get(key)
            reps = ((group or {}).get("adaptationSet") or {}).get("representation") or []
            if reps:
                groups = [group]
                break
    elif isinstance(play_urls, list):
        groups = play_urls
    out = []
    for group in groups:
        reps = ((group or {}).get("adaptationSet") or {}).get("representation") or []
        for rep in reps:
            if rep.get("url"):
                out.append(rep)
    return out


class Spider(_BaseSpider):
    def getName(self):
        return "快手直播"

    def init(self, extend=""):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)

    # ---------- 列表 ----------
    def _home_streams(self):
        cached = _cache_get("home", 60)
        if cached:
            return cached
        out = []
        try:
            r = self.s.get("https://live.kuaishou.com/", timeout=TIMEOUT)
            r.encoding = "utf-8"
            state = _state(r.text)
            for it in ((state.get("home") or {}).get("homeLiveStream") or []):
                author = it.get("author") or {}
                aid = str(author.get("id") or "")
                if not aid:
                    continue
                out.append({
                    "vod_id": aid,
                    "vod_name": str(it.get("caption") or author.get("name") or aid),
                    "vod_pic": it.get("poster") or "",
                    "vod_remarks": "%s %s" % (author.get("name", ""), it.get("watchingCount", "")),
                })
        except Exception:
            pass
        if out:
            _cache_put("home", out)
        return out

    def homeContent(self, filter):
        return {"class": [{"type_id": "hot", "type_name": "热门直播"}], "list": []}

    def homeVideoContent(self):
        return {"list": self._home_streams()}

    def categoryContent(self, tid, pg, filter, extend):
        out = self._home_streams()
        return {"page": 1, "pagecount": 1, "limit": len(out),
                           "total": len(out), "list": out}

    # ---------- 详情 / 播放 ----------
    def _room(self, author_id):
        cached = _cache_get("room:%s" % author_id, 120)
        if cached:
            return cached
        data = {}
        try:
            r = self.s.get("https://live.kuaishou.com/u/" + str(author_id), timeout=TIMEOUT)
            r.encoding = "utf-8"
            state = _state(r.text)
            pl = ((state.get("liveroom") or {}).get("playList") or [])
            if pl:
                room = pl[0]
                ls = room.get("liveStream") or {}
                author = room.get("author") or {}
                reps = _representations(ls.get("playUrls"))
                lines = []
                seen = set()
                for rep in reps:
                    url = rep.get("url")
                    if not url or url in seen:
                        continue
                    name = str(rep.get("name") or QUALITY_NAME.get(str(rep.get("qualityType"))) or "原画")
                    seen.add(url)
                    lines.append([name, url])
                    if len(lines) >= 3:
                        break
                hls = ls.get("hlsPlayUrl")
                if hls:
                    # 页面偶尔把 "&tsc=origin" 拼成 "sidc=207211tsc=origin"
                    hls = re.sub(r"(\d)tsc=origin", r"\1&tsc=origin", hls)
                if hls and hls not in seen:
                    lines.append(["HLS", hls])
                data = {
                    "live": str(room.get("isLiving")) == "True" or bool(lines),
                    "name": str(author.get("name") or "") or str(author_id),
                    "pic": ls.get("poster") or (author.get("avatar") or ""),
                    "game": str((room.get("gameInfo") or {}).get("name") or ""),
                    "lines": lines,
                }
        except Exception:
            pass
        if data.get("lines"):
            _cache_put("room:%s" % author_id, data)
        return data

    def detailContent(self, ids):
        aid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        info = self._room(aid)
        lines = info.get("lines") or []
        play = "#".join("%s$%s@%s@%s" % (name, aid, name, url) for name, url in lines)
        vod = {
            "vod_id": aid,
            "vod_name": info.get("name") or aid,
            "vod_pic": info.get("pic") or "",
            "vod_content": info.get("game") or "",
            "vod_play_from": "快手直播",
            "vod_play_url": play,
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        aid, name, url = str(id), "", ""
        parts = aid.split("@")
        if len(parts) == 3:
            aid, name, url = parts
        if not url:
            lines = (self._room(aid) or {}).get("lines") or []
            for qname, qurl in lines:
                if qname == name or not url:
                    url = qurl
                    break
            url = url or (lines[0][1] if lines else "")
        return {
            "parse": 0,
            "jx": 0,
            "url": url,
            "header": {
                "User-Agent": UA,
                "Referer": "https://live.kuaishou.com/",
            },
        }

    def searchContent(self, key, quick, pg="1"):
        return {"page": 1, "pagecount": 1, "limit": 0, "total": 0, "list": []}

    def localProxy(self, param):
        return [404, "text/plain", b""]
