#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 虎牙直播：多线路探测 + 播放地址缓存 + 本机状态持久化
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

UA = "Mozilla/5.0"
HEADERS = {
    "User-Agent": UA,
    "Referer": "https://www.huya.com/",
    "Origin": "https://www.huya.com",
}
TIMEOUT = 10

CATEGORIES = [
    ("8", "娱乐"),
    ("1", "网游"),
    ("2", "单机"),
    ("3", "手游"),
]

_STATE_DIR = None
_STATE_LOCK = threading.Lock()
_CACHE = "huya_cache.json"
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


class Spider(_BaseSpider):
    def getName(self):
        return "虎牙直播"

    def init(self, extend=""):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)

    def _get(self, url):
        try:
            r = self.s.get(url, timeout=TIMEOUT)
            if r.status_code == 200:
                return r.text
        except Exception:
            pass
        return ""

    def _card(self, it):
        rid = str(it.get("profileRoom") or it.get("roomId") or "")
        name = it.get("introduction") or it.get("nick") or rid
        return {
            "vod_id": rid,
            "vod_name": name,
            "vod_pic": it.get("screenshot") or "",
            "vod_remarks": "👁" + str(it.get("totalCount", "")) + " " + str(it.get("nick", "")),
            "vod_content": "",
        }

    def homeContent(self, filter):
        return {"class": [{"type_id": i, "type_name": n} for i, n in CATEGORIES],
                           "list": []}

    def homeVideoContent(self):
        return {"list": self._rooms("8", 1)}

    def _rooms(self, tid, pg):
        key = "list:%s:%s" % (tid, pg)
        cached = _cache_get(key, 60)
        if cached is not None:
            return cached
        url = ("https://www.huya.com/cache.php?m=LiveList&do=getLiveListByPage"
               "&gameId=%s&tagAll=0&page=%d" % (tid, pg))
        text = self._get(url)
        items = []
        try:
            items = json.loads(text).get("data", {}).get("datas") or []
        except Exception:
            pass
        out = [self._card(it) for it in items if it.get("profileRoom")]
        _cache_put(key, out)
        return out

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        out = self._rooms(tid, pg)
        return {"page": pg, "pagecount": pg + 1, "limit": len(out),
                "total": len(out), "list": out}

    def _room_page(self, rid):
        cached = _cache_get("room:%s" % rid, 120)
        if cached:
            return cached
        html = self._get("https://www.huya.com/" + str(rid))
        if html:
            _cache_put("room:%s" % rid, html)
        return html

    def detailContent(self, ids):
        rid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        html = self._room_page(rid)
        name = ""
        m = re.search(r"<title>([^<]+)</title>", html)
        if m:
            name = m.group(1).replace("-虎牙直播", "").split("_")[0].strip()
        pic = ""
        m = re.search(r'"screenshot"\s*:\s*"([^"]+)"', html)
        if m:
            pic = m.group(1).replace("\\/", "/")
        vod = {
            "vod_id": rid,
            "vod_name": name or rid,
            "vod_pic": pic,
            "vod_content": "",
            "vod_play_from": "虎牙",
            "vod_play_url": "原画$" + rid,
        }
        return {"list": [vod]}

    def _play_url(self, rid):
        cached = _cache_get("play:%s" % rid, 120)
        if cached:
            return cached
        html = self._room_page(rid)
        if not html:
            return ""
        urls = re.findall(r'"sFlvUrl"\s*:\s*"([^"]*)"', html)
        names = re.findall(r'"sStreamName"\s*:\s*"([^"]*)"', html)
        suffix = re.findall(r'"sFlvUrlSuffix"\s*:\s*"([^"]*)"', html)
        antis = re.findall(r'"sFlvAntiCode"\s*:\s*"([^"]*)"', html)
        if not urls or not names or not antis:
            return ""
        cands = []
        for i, u in enumerate(urls):
            if i >= len(names) or i >= len(antis):
                break
            if "hs.flv" in u:
                continue
            sfx = suffix[i] if i < len(suffix) else "flv"
            anti = antis[i].replace("\\u0026", "&").replace("\\/", "/")
            cands.append("%s/%s.%s?%s" % (u, names[i], sfx, anti))
        if not cands:
            return ""
        cands.sort(key=lambda x: (0 if "txdirect" in x else 1 if "al.flv" in x else 2))
        for url in cands:
            try:
                r = self.s.get(url, headers=dict(HEADERS, Range="bytes=0-0"),
                               timeout=6, stream=True, allow_redirects=True)
                ct = r.headers.get("content-type", "")
                code = r.status_code
                r.close()
                if code == 200 and ("video" in ct or "flv" in ct):
                    _cache_put("play:%s" % rid, url)
                    return url
            except Exception:
                pass
        return cands[0]

    def playerContent(self, flag, id, vipFlags):
        rid = str(id)
        m = re.match(r"https?://www\.huya\.com/(\d+)", rid)
        if m:
            rid = m.group(1)
        url = self._play_url(rid)
        return {
            "parse": 0,
            "jx": 0,
            "url": url,
            "header": {
                "User-Agent": UA,
                "Referer": "https://www.huya.com/",
                "Origin": "https://www.huya.com",
            },
        }

    def searchContent(self, key, quick, pg="1"):
        ck = "search:%s" % key
        cached = _cache_get(ck, 60)
        if cached is not None:
            out = cached
        else:
            url = ("https://search.cdn.huya.com/?m=Search&do=getSearchContent&q=%s"
                   "&uid=0&v=4&typ=-5&livestate=0&rows=40&start=0"
                   % requests.utils.quote(key))
            text = self._get(url)
            out = []
            try:
                items = json.loads(text).get("response", {}).get("3", {}).get("docs") or []
                for it in items:
                    rid = str(it.get("game_privateHost") or it.get("game_channel") or "")
                    if not rid or rid == "0":
                        continue
                    out.append({
                        "vod_id": rid,
                        "vod_name": re.sub(r"<[^>]+>", "",
                                           it.get("game_introduction") or it.get("game_nick") or rid),
                        "vod_pic": it.get("game_screenshot") or it.get("game_imgUrl") or "",
                        "vod_remarks": it.get("game_nick") or it.get("gameName") or "",
                    })
            except Exception:
                pass
            _cache_put(ck, out)
        return {"page": 1, "pagecount": 1, "limit": len(out),
                           "total": len(out), "list": out}

    def localProxy(self, param):
        return [404, "text/plain", b""]
