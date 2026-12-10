# -*- coding: utf-8 -*-
# by @Qist
"""
金陵点播（Python 版）

- 注册信息（设备 MAC）与登录信息（AppToken / accesstoken）持久化到本机可写缓存目录，
  进程重启不丢设备身份；token 到期自动重新登录（getAppToken），
  播放遇到鉴权失效（code != A000000）也强制重登再试一次。
- 列表 / 详情 / 搜索 / 播放地址全走内存 TTL 缓存（红果短剧.py 同款结构：
  字典存 (ts, val)，_trim_store 超量丢最旧，长稳进程不会涨内存）。
- 播放地址：gitv_vod/{base64(相对 m3u8)}?token=... 一次 base64 即可；
"""
import base64
import json
import os
import random
import tempfile
import threading
import time
from urllib.parse import quote

import requests

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        import sys as _sys
        _sys.path.append("..")
        from base.spider import Spider as _BaseSpider
    except Exception:
        class _BaseSpider(object):
            pass


_NAME = "金陵 • 影视"
_PLAY_FROM = "金陵点播"

_HOST = "http://slave-jscnshijietv.baron.com.cn"
_VOD = "https://jsrh-dispatcher-vod-jscnshijietv.baron.com.cn"
_AUTH_URL = "https://auth-user.hbcatv.cn/v1/getAppToken"
# checksum 对应固定 payload，上游校验的就是这一对，别动
_AUTH_PAYLOAD = '{"partnerCode":"HBCN","timestamp":"1775566152"}'
_AUTH_CHECKSUM = "1ccb711b767a29c6b823d66c19d9ad64"

_UA = ("Dalvik/2.1.0 (Linux; U; Android 12; 25129SU68C Build/c47db82.0) "
       "TVMiddleware/v2.0.0-20250507163214 (smarttv2ProxyAp_jscn)")
_HEADERS = {"User-Agent": _UA, "Charset": "UTF-8", "Connection": "Keep-Alive"}

# 游客 accesstoken（列表/详情/搜索用）
_GUEST_ACCESSTOKEN = ("R6AF902C1U309C8015K0IFFFFFFFFPD2DCM2FAF49CV20A34Z4E265W18E811D69F8356EA")

_PLAY_QUERY = ("?token=%s&roProductDevice=25129SU68C&platform=VOD&gAreaId=CHN"
               "&gAppChannel=JSRHYW&partnerCode=JSRH&gSoftTermId=SDK"
               "&gManufacturer=Xiaomi&gModel=25129SU68C&gMac=%s&gStbId=DEFAULT"
               "&gOsType=android&gOsVersion=12&gApiLevel=32&gAppVersionCode=1255"
               "&gAppVersionName=1.2.55&gDowngrade=NONEMERGENCY&area=0")

_CLASSES = [
    ("2026", "电影"),
    ("2105", "电视剧"),
    ("1517", "综艺"),
    ("5549", "儿童"),
    ("1516", "动漫"),
]

_FILTERS = {
    "2026": [
        {"key": "mode", "name": "分类", "value": [
            {"n": "全部", "v": "2026"}, {"n": "战争", "v": "2099"}, {"n": "动作", "v": "2093"},
            {"n": "犯罪", "v": "2096"}, {"n": "科幻", "v": "2100"}, {"n": "悬疑", "v": "2097"},
            {"n": "喜剧", "v": "2092"}, {"n": "爱情", "v": "2094"}, {"n": "惊悚", "v": "2095"},
            {"n": "剧情", "v": "2102"}, {"n": "动画", "v": "2101"}, {"n": "经典", "v": "5430"},
            {"n": "冒险", "v": "2103"}, {"n": "历史", "v": "2098"}, {"n": "港片", "v": "2091"}]},
    ],
    "2105": [
        {"key": "mode", "name": "分类", "value": [
            {"n": "全部", "v": "2105"}, {"n": "新上线", "v": "5326"}, {"n": "微剧场", "v": "5494"},
            {"n": "战争", "v": "3265"}, {"n": "穿越", "v": "5618"}, {"n": "仙侠", "v": "5619"},
            {"n": "刑侦", "v": "3266"}, {"n": "悬疑", "v": "3267"}, {"n": "都市", "v": "3268"},
            {"n": "家庭", "v": "3269"}, {"n": "爱情", "v": "3270"}, {"n": "古装", "v": "3639"},
            {"n": "年代", "v": "3272"}, {"n": "海外", "v": "2136"}, {"n": "港剧", "v": "3273"}]},
    ],
    "1517": [
        {"key": "mode", "name": "分类", "value": [
            {"n": "全部", "v": "1517"}, {"n": "新上线", "v": "5730"}, {"n": "奔跑吧", "v": "5731"},
            {"n": "真人秀", "v": "5732"}, {"n": "短视频", "v": "5733"}, {"n": "趣味少儿", "v": "5765"},
            {"n": "体育赛事", "v": "5678"}, {"n": "旅行美食", "v": "5734"}, {"n": "专享独播", "v": "2056"},
            {"n": "游戏推理", "v": "2027"}, {"n": "舞台竞演", "v": "5069"}, {"n": "恋爱磕糖", "v": "5070"},
            {"n": "生活玩乐", "v": "5072"}, {"n": "晚会曲艺", "v": "5073"}]},
    ],
    "5549": [
        {"key": "mode", "name": "分类", "value": [
            {"n": "全部", "v": "5549"}, {"n": "奶龙佩奇", "v": "5551"}, {"n": "益智", "v": "5552"},
            {"n": "真人玩具", "v": "5553"}, {"n": "搞笑", "v": "5554"}, {"n": "冒险", "v": "5555"},
            {"n": "汽车", "v": "5556"}, {"n": "恐龙", "v": "5557"}, {"n": "魔法", "v": "5558"},
            {"n": "宠物", "v": "5559"}, {"n": "儿歌", "v": "5560"}]},
    ],
    "1516": [
        {"key": "mode", "name": "分类", "value": [
            {"n": "全部", "v": "1516"}, {"n": "小品锤锤", "v": "5588"}, {"n": "搞笑", "v": "5074"},
            {"n": "游戏改", "v": "5589"}, {"n": "科幻", "v": "5134"}, {"n": "热血", "v": "2109"},
            {"n": "玄幻", "v": "5590"}, {"n": "奇幻", "v": "2112"}, {"n": "推理", "v": "5591"},
            {"n": "冒险", "v": "2110"}, {"n": "日常", "v": "5592"}]},
    ],
}


def _trim_store(store, cap=64):
    """常驻进程的字典裁剪：超量丢最旧（红果短剧.py 同款，dict 保序）。"""
    try:
        while len(store) > cap:
            store.pop(next(iter(store)))
    except Exception:
        pass


# ======================== 注册 / 登录信息 ========================

_STORE_DIR = None
_AUTH_LOCK = threading.Lock()
_AUTH_LOADED = [False]
_AUTH_STATE = {"token": "", "accesstoken": _GUEST_ACCESSTOKEN,
               "mac": "", "period": 7200, "ts": 0.0}


def _store_dir():
    """注册/登录信息落盘目录：优先 App 可写缓存目录，兜底临时目录/当前目录。"""
    global _STORE_DIR
    if _STORE_DIR and os.path.isdir(_STORE_DIR):
        return _STORE_DIR
    candidates = []
    for root in (
        "/data/user/0/com.fongmi.android.oktv/cache",
        "/data/data/com.fongmi.android.oktv/cache",
        "/data/user/0/com.fongmi.android.tv/cache",
        "/data/data/com.fongmi.android.tv/cache",
        "/sdcard/Android/data/com.fongmi.android.oktv/cache",
        "/sdcard/Android/data/com.fongmi.android.tv/cache",
    ):
        candidates.append(os.path.join(root, "jsdb_auth"))
    try:
        candidates.append(os.path.join(tempfile.gettempdir(), "jsdb_auth"))
    except Exception:
        pass
    try:
        candidates.append(os.path.join(os.getcwd(), "jsdb_auth"))
    except Exception:
        pass
    for path in candidates:
        try:
            os.makedirs(path, exist_ok=True)
            test = os.path.join(path, ".w")
            with open(test, "wb") as fh:
                fh.write(b"1")
            os.remove(test)
            _STORE_DIR = path
            return path
        except Exception:
            continue
    try:
        _STORE_DIR = tempfile.mkdtemp(prefix="jsdb_auth_")
    except Exception:
        _STORE_DIR = ""
    return _STORE_DIR


def _auth_store_path():
    try:
        d = _store_dir()
        return os.path.join(d, "auth.json") if d else ""
    except Exception:
        return ""


def _gen_mac():
    """随机 MAC（注册设备身份），与 js 同款取值范围。"""
    return ":".join("%02X" % random.randint(16, 255) for _ in range(6))


def _load_auth_store():
    """把上次的注册/登录信息读回来：MAC 不变，token 还没到期就先用。"""
    try:
        path = _auth_store_path()
        if path and os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                if data.get("mac"):
                    _AUTH_STATE["mac"] = str(data["mac"])
                if data.get("accesstoken"):
                    _AUTH_STATE["accesstoken"] = str(data["accesstoken"])
                _AUTH_STATE["token"] = str(data.get("token") or "")
                _AUTH_STATE["period"] = int(data.get("period") or 7200)
                _AUTH_STATE["ts"] = float(data.get("ts") or 0)
    except Exception:
        pass


def _save_auth_store():
    try:
        path = _auth_store_path()
        if not path:
            return
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"mac": _AUTH_STATE["mac"],
                       "accesstoken": _AUTH_STATE["accesstoken"],
                       "token": _AUTH_STATE["token"],
                       "period": _AUTH_STATE["period"],
                       "ts": _AUTH_STATE["ts"]}, fh, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def _auth_login():
    """登录换新 token（getAppToken）。成功返回 True。"""
    try:
        r = requests.post(_AUTH_URL, data=_AUTH_PAYLOAD, headers={
            "checksum": _AUTH_CHECKSUM,
            "Content-Type": "application/json",
        }, timeout=10)
        data = (r.json().get("data") or {})
        token = str(data.get("token") or "")
        if token:
            _AUTH_STATE["token"] = token
            _AUTH_STATE["period"] = int(data.get("period") or 7200)
            _AUTH_STATE["ts"] = time.time()
            if not _AUTH_STATE["mac"]:
                _AUTH_STATE["mac"] = _gen_mac()
            _save_auth_store()
            return True
    except Exception:
        pass
    return False


def get_auth(force=False):
    """取认证信息：period-300s 内直接用缓存；到期 / 强制就重新登录。

    登录失败时保留旧 token 兜底（js 同款），播放侧还有失效重登重试。
    """
    with _AUTH_LOCK:
        if not _AUTH_LOADED[0]:
            _AUTH_LOADED[0] = True
            _load_auth_store()
        if not _AUTH_STATE["mac"]:
            _AUTH_STATE["mac"] = _gen_mac()
        ttl = max(60.0, float(_AUTH_STATE["period"]) - 300.0)
        if (not force) and _AUTH_STATE["token"] and (time.time() - _AUTH_STATE["ts"]) < ttl:
            return _AUTH_STATE
        _auth_login()
        return _AUTH_STATE


def _auth_fresh():
    try:
        with _AUTH_LOCK:
            ttl = max(60.0, float(_AUTH_STATE["period"]) - 300.0)
            return bool(_AUTH_STATE["token"]) and (time.time() - _AUTH_STATE["ts"]) < ttl
    except Exception:
        return False


# ======================== 请求 + 内存缓存 ========================

_LIST_CACHE = {}     # url -> (ts, json)
_DETAIL_CACHE = {}   # seriesid -> (ts, json)
_SEARCH_CACHE = {}   # (kw, pg) -> (ts, json)
_PLAY_CACHE = {}     # 相对 m3u8 -> (ts, 播放地址)


def _get_json(url, cache, ttl):
    """GET JSON，带 TTL 内存缓存；失败只短缓存 60s，不顶满 TTL。"""
    hit = cache.get(url)
    now = time.time()
    if hit and now - hit[0] < ttl:
        return hit[1]
    out = {}
    try:
        r = requests.get(url, headers=_HEADERS, timeout=10)
        if r.status_code == 200:
            j = r.json()
            if isinstance(j, dict):
                out = j
    except Exception:
        out = {}
    if out:
        cache[url] = (now, out)
    else:
        cache[url] = (now - ttl + 60.0, out)
    _trim_store(cache, cap=64)
    return out


def _fetch_list(label, pg, pagenum=15):
    at = get_auth().get("accesstoken") or _GUEST_ACCESSTOKEN
    url = (_HOST + "/homed/program/get_list?postersize=240x300&pageidx=%d"
           "&additive_sort=2&isdesc=0&pagenum=%d&templatekey=list_15&label=%s&accesstoken=%s"
           % (max(1, int(pg or 1)), pagenum, str(label), at))
    return _get_json(url, _LIST_CACHE, 600)


def _remarks(it):
    """js 同款：desc = 国家 + 年份。"""
    out = "%s%s" % (str(it.get("country") or ""), str(it.get("year") or ""))
    return out.strip()


def _item(it):
    poster = ""
    p = it.get("poster")
    if isinstance(p, dict):
        poster = str(p.get("default") or "")
    return {
        "vod_id": str(it.get("series_id") or it.get("id") or ""),
        "vod_name": str(it.get("name") or ""),
        "vod_pic": poster,
        "vod_remarks": _remarks(it),
    }


def _ep_url(ep):
    """从 extend_content 挖相对 m3u8 路径（/videos[0].url 优先，退回 url）。"""
    try:
        ec = json.loads(ep.get("extend_content") or "{}")
        vids = ec.get("videos") or []
        if vids and isinstance(vids[0], dict):
            u = str(vids[0].get("url") or "")
            if u:
                return u
        return str(ec.get("url") or "")
    except Exception:
        return ""


def _resolve_play(ep_path):
    """相对 m3u8 → 真实播放地址；鉴权失效强制重登再试一次。"""
    ep = str(ep_path or "").strip()
    if not ep:
        return ""
    if ep.startswith("http"):
        return ep
    hit = _PLAY_CACHE.get(ep)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    enc = base64.b64encode(ep.encode("utf-8")).decode("ascii")
    url = ""
    for i in range(2):
        auth = get_auth(force=(i == 1))
        q = _PLAY_QUERY % (auth.get("token") or "", auth.get("mac") or "")
        try:
            r = requests.get(_VOD + "/gitv_vod/" + enc + q, headers=_HEADERS, timeout=12)
            j = r.json()
            code = str(j.get("code") or "")
            if code == "A000000":
                url = str((((j.get("data") or {}).get("playinfo") or {}).get("playurl")) or "")
                break
            if not code or code in ("", "-1"):
                break   # 网络级失败，重登没意义
        except Exception:
            break
    if url:
        _PLAY_CACHE[ep] = (time.time(), url)
        _trim_store(_PLAY_CACHE, cap=64)
    return url


# ======================== Spider ========================

class Spider(_BaseSpider):

    def getName(self):
        return _NAME

    def init(self, extend=""):
        # 读回注册/登录信息；token 快过期或没有就后台悄悄登录，不挡 init
        try:
            with _AUTH_LOCK:
                if not _AUTH_LOADED[0]:
                    _AUTH_LOADED[0] = True
                    _load_auth_store()
            if not _auth_fresh():
                threading.Thread(target=get_auth, args=(True,), daemon=True).start()
        except Exception:
            pass
        return None

    def isVideoFormat(self, url):
        u = str(url or "").lower()
        return ".m3u8" in u or ".mp4" in u

    def manualVideoCheck(self):
        return False

    def homeContent(self, filter):
        result = {"class": [], "list": []}
        for tid, name in _CLASSES:
            result["class"].append({"type_id": tid, "type_name": name})
        if filter:
            result["filters"] = {tid: _FILTERS.get(tid, []) for tid, _n in _CLASSES}
        home = _fetch_list("2026", 1, 20)
        result["list"] = [_item(x) for x in (home.get("list") or []) if _item(x)["vod_id"]]
        return result

    def homeVideoContent(self):
        home = _fetch_list("2026", 1, 20)
        return {"list": [_item(x) for x in (home.get("list") or []) if _item(x)["vod_id"]]}

    def categoryContent(self, tid, pg, filter, extend):
        label = str(tid)
        try:
            if isinstance(extend, dict) and extend.get("mode"):
                label = str(extend.get("mode"))
            elif isinstance(extend, str) and extend.strip():
                ext = json.loads(extend)
                if isinstance(ext, dict) and ext.get("mode"):
                    label = str(ext.get("mode"))
        except Exception:
            pass
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        j = _fetch_list(label, page, 15)
        rows = []
        seen = set()
        for x in (j.get("list") or []):
            it = _item(x)
            if it["vod_id"] and it["vod_name"] and it["vod_id"] not in seen:
                seen.add(it["vod_id"])
                rows.append(it)
        try:
            total = int(j.get("total") or 0)
        except Exception:
            total = 0
        pagecount = max(1, -(-total // 15)) if total > 0 else 999
        return {"list": rows, "page": page, "pagecount": pagecount,
                "limit": len(rows), "total": total}

    def detailContent(self, ids):
        try:
            sid = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        except Exception:
            return {"list": []}
        at = get_auth().get("accesstoken") or _GUEST_ACCESSTOKEN
        url = (_HOST + "/media/series/get_info?pageidx=1&isdesc=2&pagenum=1000"
               "&seriesid=%s&accesstoken=%s" % (quote(sid), at))
        j = _get_json(url, _DETAIL_CACHE, 1800)
        name = str(j.get("series_name") or "")
        if not name:
            return {"list": []}
        vod = {
            "vod_id": sid,
            "vod_name": name,
            "type_name": str(j.get("content_type_name") or ""),
            "vod_actor": str(j.get("actors") or ""),
            "vod_director": str(j.get("director") or ""),
            "vod_year": str(j.get("year") or ""),
            "vod_content": str(j.get("series_desc") or j.get("abstract") or ""),
            "vod_remarks": "",
        }
        try:
            score = j.get("score")
            score = int(score) if score not in (None, "") else 0
            vod["vod_remarks"] = ("%.1f分" % (score / 10.0)) if score >= 10 else (str(score) if score else "")
        except Exception:
            vod["vod_remarks"] = ""
        # 海报：详情自带就用，退回 str_series_id 后 9 位拼路径（js 同款）
        pic = ""
        p = j.get("poster")
        if isinstance(p, dict):
            pic = str(p.get("default") or "")
        if not pic:
            last9 = str(j.get("str_series_id") or sid)[-9:]
            pic = "%s/poster/movie/%s/320x400_1.jpg" % (_HOST, last9)
        vod["vod_pic"] = pic
        eps = j.get("video_list") or []
        play = []
        multi = len(eps) > 1
        for ep in eps:
            if not isinstance(ep, dict):
                continue
            if multi:
                title = "第%s集" % str(ep.get("series_idx") or len(play) + 1)
            else:
                title = "正片"
            play.append(title + "$" + _ep_url(ep))
        vod["vod_play_from"] = _PLAY_FROM
        vod["vod_play_url"] = "#".join(play)
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": page}
        ck = (kw, page)
        hit = _SEARCH_CACHE.get(ck)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        at = get_auth().get("accesstoken") or _GUEST_ACCESSTOKEN
        url = (_HOST + "/search/search_by_keyword?pageidx=%d&label=439&listtype=0"
               "&pagenum=20&keyword=%s&matchingtype=2&templatekey=search_4&accesstoken=%s"
               % (page, quote(kw), at))
        j = _get_json(url, _SEARCH_CACHE, 300)
        rows = []
        seen = set()
        for x in (j.get("list") or []):
            it = _item(x)
            if it["vod_id"] and it["vod_name"] and it["vod_id"] not in seen:
                seen.add(it["vod_id"])
                rows.append(it)
        result = {"list": rows, "page": page}
        _SEARCH_CACHE[ck] = (time.time(), result)
        _trim_store(_SEARCH_CACHE, cap=64)
        return result

    def playerContent(self, flag, id, vipFlags=None):
        # id = 详情里存的相对 m3u8 路径；这里换成真实播放地址（鉴权失效自动重登重试）
        playurl = _resolve_play(str(id or ""))
        return {
            "parse": 0,
            "playUrl": "",
            "url": playurl,
            "header": dict(_HEADERS),
        }
