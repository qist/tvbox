# -*- coding: utf-8 -*-
# 36直播 (api.hclyz.com:81) 
# 结构: /mf/json.txt 平台列表(130个) -> /mf/<address> 主播列表(zhubo: title/img/address FLV流)
# 分类: 全部平台 + 每个平台一个分类(主播卡片带封面); 详情单线直播; 搜索平台名+主播名
import json
import ssl
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        pass


class Spider(_BaseSpider):
    searchable = 1
    quickSearch = 1
    filterable = 1
    changeable = 1

    HOST = "http://api.hclyz.com:81"
    UA = "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"

    def __init__(self):
        self.session = None
        self._platforms = None
        self._platforms_ts = 0
        self._anchors = {}
        self._search_cache = {}

    # ---------- 协议面 ----------
    def init(self, extend=""):
        try:
            ext = (extend or "").strip()
            if ext.startswith("http"):
                self.HOST = ext.rstrip("/")
        except Exception:
            pass
        return None

    def getName(self):
        return "36直播"

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return None

    def close(self):
        return None

    def getDependence(self):
        return []

    def proxy(self, param):
        return None

    def localProxy(self, param):
        return None

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        def _noop(*args, **kwargs):
            return {}
        return _noop

    # ---------- 网络 ----------
    def _get_session(self):
        if requests is None:
            return None
        if self.session is None:
            self.session = requests.Session()
            self.session.headers.update({
                "User-Agent": self.UA,
                "Accept": "application/json,text/plain,*/*",
                "Accept-Encoding": "gzip, deflate",
            })
        return self.session

    def _fetch(self, url):
        sess = self._get_session()
        if sess is not None:
            try:
                r = sess.get(url, timeout=10)
                r.encoding = "utf-8"
                return r.text
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, headers={"User-Agent": self.UA})
            ctx = ssl._create_unverified_context()
            with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception:
            return ""

    def _fetch_json(self, url):
        text = self._fetch(url)
        if not text:
            return {}
        try:
            return json.loads(text)
        except Exception:
            return {}

    # ---------- 数据 ----------
    def _get_platforms(self):
        now = time.time()
        if self._platforms is not None and now - self._platforms_ts < 300:
            return self._platforms
        data = self._fetch_json(self.HOST + "/mf/json.txt")
        plats = data.get("pingtai") or []
        plats = [p for p in plats if p.get("address") and p.get("title")]
        if plats:
            self._platforms = plats
            self._platforms_ts = now
        return self._platforms or []

    def _get_anchors(self, address):
        now = time.time()
        cached = self._anchors.get(address)
        if cached and now - cached[0] < 120:
            return cached[1]
        data = self._fetch_json(self.HOST + "/mf/" + address)
        anchors = data.get("zhubo") or []
        anchors = [a for a in anchors if a.get("address")]
        self._anchors[address] = (now, anchors)
        return anchors

    def _platform_card(self, p):
        return {
            "vod_id": "plat###" + p["address"] + "###" + p["title"],
            "vod_name": p["title"],
            "vod_pic": p.get("xinimg", ""),
            "vod_remarks": str(p.get("Number", "")) + "个主播",
        }

    def _anchor_card(self, plat_title, a):
        return {
            "vod_id": "live###" + plat_title + "###" + a.get("title", "") + "###" + a["address"],
            "vod_name": a.get("title", "主播"),
            "vod_pic": a.get("img", ""),
            "vod_remarks": plat_title + " · 直播中",
        }

    def _diag(self, msg):
        return {"class": [{"type_id": "all", "type_name": "全部平台"}],
                "list": [{"vod_id": "diag", "vod_name": msg, "vod_pic": "", "vod_remarks": "诊断"}]}

    # ---------- 入口 ----------
    def homeContent(self, filter=False):
        try:
            plats = self._get_platforms()
            if not plats:
                return self._diag("平台列表为空，站点可能暂时不可达")
            classes = [{"type_id": "all", "type_name": "全部平台"}]
            for p in plats:
                classes.append({"type_id": "plat:" + p["address"], "type_name": p["title"]})
            return {"class": classes, "list": [self._platform_card(p) for p in plats[:60]]}
        except Exception as e:
            return self._diag("homeContent error: " + str(e))

    def homeVideoContent(self):
        try:
            plats = self._get_platforms()
            return {"list": [self._platform_card(p) for p in plats[:60]]}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            pg = int(pg or 1)
            plats = self._get_platforms()
            if tid == "all" or not tid:
                page_size = 60
                total = len(plats)
                chunk = plats[(pg - 1) * page_size: pg * page_size]
                return {"list": [self._platform_card(p) for p in chunk],
                        "page": pg, "pagecount": (total + page_size - 1) // page_size,
                        "limit": page_size, "total": total}
            address = tid[5:] if tid.startswith("plat:") else tid
            plat_title = ""
            for p in plats:
                if p["address"] == address:
                    plat_title = p["title"]
                    break
            anchors = self._get_anchors(address)
            page_size = 60
            total = len(anchors)
            chunk = anchors[(pg - 1) * page_size: pg * page_size]
            return {"list": [self._anchor_card(plat_title, a) for a in chunk],
                    "page": pg, "pagecount": max(1, (total + page_size - 1) // page_size),
                    "limit": page_size, "total": total}
        except Exception as e:
            return {"list": [{"vod_id": "diag", "vod_name": "categoryContent error: " + str(e),
                              "vod_pic": "", "vod_remarks": "诊断"}],
                    "page": 1, "pagecount": 1, "limit": 1, "total": 1}

    def detailContent(self, ids):
        try:
            vid = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
            parts = vid.split("###")
            if parts[0] == "plat" and len(parts) >= 3:
                address, plat_title = parts[1], parts[2]
                anchors = self._get_anchors(address)
                eps = []
                for a in anchors:
                    name = (a.get("title") or "主播").replace("#", " ").replace("$", " ")
                    eps.append(name + "$" + a["address"])
                vod = {
                    "vod_id": vid,
                    "vod_name": plat_title,
                    "vod_pic": anchors[0].get("img", "") if anchors else "",
                    "vod_remarks": str(len(anchors)) + "个主播",
                    "vod_content": plat_title + " 直播平台，选主播播放",
                    "vod_play_from": "直播",
                    "vod_play_url": "#".join(eps),
                }
                return {"list": [vod]}
            if parts[0] == "live" and len(parts) >= 4:
                plat_title, name, url = parts[1], parts[2], "###".join(parts[3:])
                vod = {
                    "vod_id": vid,
                    "vod_name": name,
                    "vod_pic": "",
                    "vod_remarks": plat_title + " · 直播中",
                    "vod_content": plat_title + " · " + name,
                    "vod_play_from": "直播",
                    "vod_play_url": url,
                }
                return {"list": [vod]}
            return {"list": [{"vod_id": vid, "vod_name": "未知条目", "vod_pic": "",
                              "vod_remarks": "", "vod_play_from": "直播", "vod_play_url": ""}]}
        except Exception as e:
            return {"list": [{"vod_id": "diag", "vod_name": "detailContent error: " + str(e),
                              "vod_pic": "", "vod_remarks": "诊断",
                              "vod_play_from": "直播", "vod_play_url": ""}]}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            key = (key or "").strip()
            if not key:
                return {"list": []}
            now = time.time()
            cached = self._search_cache.get(key)
            if cached and now - cached[0] < 60:
                return {"list": cached[1]}
            plats = self._get_platforms()
            results = []
            for p in plats:
                if key in p["title"]:
                    results.append(self._platform_card(p))
            # 主播名搜索: 并行拉全部平台(有缓存)
            def fetch_plat(p):
                return p, self._get_anchors(p["address"])
            with ThreadPoolExecutor(max_workers=16) as ex:
                for p, anchors in ex.map(fetch_plat, plats):
                    for a in anchors:
                        if key in (a.get("title") or ""):
                            results.append(self._anchor_card(p["title"], a))
                            if len(results) >= 100:
                                break
                    if len(results) >= 100:
                        break
            self._search_cache[key] = (now, results)
            return {"list": results}
        except Exception as e:
            return {"list": [{"vod_id": "diag", "vod_name": "searchContent error: " + str(e),
                              "vod_pic": "", "vod_remarks": "诊断"}]}

    def playerContent(self, flag, id, vipFlags=None):
        try:
            url = str(id or "")
            # 壳子可能传整行 集名$地址
            if "$" in url and not url.startswith("http"):
                head, _, tail = url.partition("$")
                if "=" not in head and "&" not in head:
                    url = tail
            if url.startswith("live###"):
                url = url.split("###")[-1]
            return {
                "parse": 0,
                "playUrl": "",
                "url": url,
                "header": {"User-Agent": self.UA},
            }
        except Exception:
            return {"parse": 0, "playUrl": "", "url": str(id or ""), "header": {}}


_spider = Spider()

def init(extend=""):
    return _spider.init(extend)

def homeContent(filter=False):
    return _spider.homeContent(filter)

def homeVideoContent():
    return _spider.homeVideoContent()

def categoryContent(tid, pg, filter=False, extend=None):
    return _spider.categoryContent(tid, pg, filter, extend)

def detailContent(ids):
    return _spider.detailContent(ids)

def searchContent(key, quick=False, pg="1"):
    return _spider.searchContent(key, quick, pg)

def playerContent(flag, id, vipFlags=None):
    return _spider.playerContent(flag, id, vipFlags)
