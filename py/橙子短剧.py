import base64
import json
import random
import re
import string
import sys
import time

try:
    from urllib.parse import quote, unquote, urlencode
except Exception:
    from urllib import quote, urlencode
    unquote = None

try:
    import requests as _requests
except Exception:
    _requests = None

try:
    sys.path.append("..")
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        def getProxyUrl(self):
            return ""

        def localProxy(self, param=None, *args, **kwargs):
            return [404, "text/plain", b"", None]

        def init(self, extend=""):
            return self

        def destroy(self):
            return None


_UA = "okhttp/4.12.0"

# API 主机池（三台实测均可用，按序回退）
_HOSTS = [
    "https://api.cztvapp.com",
    "https://6qj9trdku.cdsa3az.com",
    "https://ozz416s12.czfxa.com",
]

# /dramas 的 sort 只接受这四个值（服务端白名单）
_SORTS = [("latest", "最新"), ("hot", "最热"), ("recommend", "推荐"), ("shuffle", "随机")]
_DEF_SORT = "latest"
FILTER_GROUPS = [{"key": "rq", "name": "排序", "value": [{"n": n, "v": v} for v, n in _SORTS]}]
FILTER_KEYS = ["rq"]

_PAGE = 30          # /dramas 单页上限实测 30
_GOSSIP_PAGE = 10   # 吃瓜游标步长

# 模块级状态：token / 分类 / 吃瓜元数据 在 homeContent、detailContent、playerContent 之间共享
_G = {"host": 0, "tok": "", "exp": 0, "iid": "", "cats": None, "gmeta": dict(),
      "dmeta": dict(), "home": None, "home_ts": 0}


def _b64e(o):
    try:
        raw = json.dumps(o, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")
    except Exception:
        return ""


def _b64d(s):
    try:
        s = str(s or "")
        s += "=" * (-len(s) % 4)
        return json.loads(base64.urlsafe_b64decode(s).decode("utf-8", "ignore"))
    except Exception:
        return None


def _dur(sec):
    try:
        sec = int(sec or 0)
    except Exception:
        return ""
    if sec <= 0:
        return ""
    return "%02d:%02d" % (sec // 60, sec % 60)


class Spider(_BaseSpider):

    def __init__(self, *args, **kwargs):
        try:
            _BaseSpider.__init__(self)
        except Exception:
            pass
        self.site = "https://czfxa.com"
        self.name = "橙子短剧"
        self.header = {
            "User-Agent": _UA,
            "Referer": self.site + "/",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept": "application/json",
        }
        self.headers = self.header
        try:
            _sess = _requests.Session() if _requests is not None else None
        except Exception:
            _sess = None
        self.s = self.session = self.sess = _sess
        self._extend = {}
        self.use_proxy = False

    # ---------------- 基础设施 ----------------

    def _host(self):
        try:
            return _HOSTS[_G["host"] % len(_HOSTS)]
        except Exception:
            return _HOSTS[0]

    def _rotate(self):
        _G["host"] = (_G["host"] + 1) % len(_HOSTS)

    def _iid(self):
        if not _G["iid"]:
            _G["iid"] = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(24))
        return _G["iid"]

    def _http(self, url, method="GET", body=None, timeout=10, auth=True):
        h = {"User-Agent": _UA, "Accept": "application/json"}
        if body is not None:
            h["Content-Type"] = "application/json"
        if auth and _G["tok"]:
            h["Authorization"] = "Bearer " + _G["tok"]
        data = None
        if body is not None:
            try:
                data = json.dumps(body).encode("utf-8")
            except Exception:
                data = None
        if self.s is not None:
            try:
                r = self.s.request(method, url, headers=h, data=data, timeout=timeout)
                if r.status_code:
                    return r.status_code, r.text or ""
            except Exception:
                pass
        try:
            import urllib.error
            import urllib.request
            req = urllib.request.Request(url, data=data, headers=h, method=method)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    return resp.status, resp.read().decode("utf-8", "ignore")
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode("utf-8", "ignore")
        except Exception:
            return 0, ""

    def _login(self):
        body = {"install_id": self._iid(), "platform": "android"}
        for _ in range(len(_HOSTS)):
            st, t = self._http(self._host() + "/api/v1/auth/guest", "POST", body, auth=False)
            if st == 200 and t:
                try:
                    o = json.loads(t)
                    d = o.get("data") or {}
                    if o.get("code") == 0 and d.get("access_token"):
                        _G["tok"] = d["access_token"]
                        try:
                            _G["exp"] = time.time() + int(d.get("access_expires_in") or 900) - 60
                        except Exception:
                            _G["exp"] = time.time() + 600
                        return True
                except Exception:
                    pass
            self._rotate()
        return False

    def _api(self, path, params=None, method="GET", body=None):
        for _ in range(3):
            if not _G["tok"] or time.time() >= _G["exp"]:
                if not self._login():
                    return None
            url = self._host() + "/api/v1" + path
            if params:
                try:
                    q = urlencode(dict((k, v) for k, v in params.items() if v is not None))
                except Exception:
                    q = ""
                if q:
                    url += ("&" if "?" in url else "?") + q
            st, t = self._http(url, method, body)
            if st == 401:
                _G["tok"] = ""
                _G["exp"] = 0
                continue
            if st == 0 or st >= 500:
                self._rotate()
                continue
            try:
                return json.loads(t)
            except Exception:
                return None
        return None

    # ---------------- 数据映射 ----------------

    def _vod(self, d):
        if not isinstance(d, dict):
            return None
        vid = str(d.get("id") or "")
        if not vid:
            return None
        pic = d.get("cover_url") or d.get("cover_thumb_url") or d.get("landscape_url") or ""
        cnt = 0
        for k in ("published_episode_count", "total_episodes"):
            try:
                cnt = int(d.get(k) or 0)
            except Exception:
                cnt = 0
            if cnt:
                break
        rem = ("%d集" % cnt) if cnt else ""
        if str(d.get("serial_status") or "") == "completed":
            rem = (rem + " 完结").strip()
        try:
            dm = _G["dmeta"]
            if len(dm) > 600:
                dm.clear()
            tg = " / ".join([str(t.get("name")) for t in (d.get("tags") or []) if t.get("name")])
            ct = str(((d.get("category") or {}).get("name")) or "")
            dm[vid] = {"t": d.get("title") or "", "c": pic, "r": rem,
                       "s": str(d.get("description") or ""), "g": ct, "k": tg}
        except Exception:
            pass
        return {"vod_id": vid, "vod_name": d.get("title") or "", "vod_pic": pic, "vod_remarks": rem}

    def _gvod(self, d):
        if not isinstance(d, dict):
            return None
        pid = str(d.get("id") or "")
        if not pid:
            return None
        try:
            _G["gmeta"][pid] = {
                "t": d.get("title") or "",
                "c": d.get("cover_url") or "",
                "d": d.get("duration") or 0,
                "p": d.get("publisher") or "",
            }
        except Exception:
            pass
        return {
            "vod_id": "g." + pid,
            "vod_name": d.get("title") or "",
            "vod_pic": d.get("cover_url") or "",
            "vod_remarks": _dur(d.get("duration")),
        }

    # ---------------- 分类 ----------------

    def _home_data(self, force=False):
        now = time.time()
        try:
            if not force and _G["home"] and now - float(_G["home_ts"] or 0) < 300:
                return _G["home"]
        except Exception:
            pass
        o = self._api("/home")
        d = (o or {}).get("data") or {}
        if d:
            _G["home"] = d
            _G["home_ts"] = now
            return d
        return _G["home"] or {}

    def _cats(self):
        if _G["cats"]:
            return _G["cats"]
        out = [{"type_id": "all", "type_name": "全部"}]
        items = self._home_data().get("categories") or []
        if not items:
            o2 = self._api("/categories")
            items = ((o2 or {}).get("data") or {}).get("items") or []
        for c in items:
            cid = str(c.get("id") or "")
            nm = c.get("name") or ""
            if cid and nm:
                out.append({"type_id": cid, "type_name": nm})
        out.append({"type_id": "gossip", "type_name": "吃瓜视频"})
        _G["cats"] = out
        return out

    # ---------------- 首页 ----------------

    def homeContent(self, filter=None):
        cats = self._cats()
        lst = []
        seen = set()
        for m in (self._home_data().get("modules") or []):
            for d in (m.get("items") or []):
                v = self._vod(d)
                if v and v["vod_id"] not in seen:
                    seen.add(v["vod_id"])
                    lst.append(v)
        if len(lst) < 12:
            o2 = self._api("/dramas", {"page": 1, "page_size": _PAGE, "sort": _DEF_SORT})
            for d in (((o2 or {}).get("data") or {}).get("items") or []):
                v = self._vod(d)
                if v and v["vod_id"] not in seen:
                    seen.add(v["vod_id"])
                    lst.append(v)
        out = {"class": cats, "list": lst}
        if cats:
            out["filters"] = dict((c["type_id"], FILTER_GROUPS) for c in cats)
        return out

    def homeVideoContent(self):
        return {"list": self.homeContent().get("list") or []}

    # ---------------- 分类列表 ----------------

    def _rq_of(self, extend):
        if isinstance(extend, dict):
            v = str(extend.get("rq") or "").strip().lower()
            if v in [x[0] for x in _SORTS]:
                return v
        return _DEF_SORT

    def _gossip_cursor(self, pg):
        off = max(0, (pg - 1) * _GOSSIP_PAGE)
        return _b64e({"o": off, "t": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())})

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        t = str(tid or "").strip()

        if t == "gossip":
            o = self._api("/gossip/feed", {"cursor": self._gossip_cursor(pg)})
            d = (o or {}).get("data") or {}
            items = d.get("items") or []
            lst = []
            for x in items:
                v = self._gvod(x)
                if v:
                    lst.append(v)
            nxt = d.get("next_cursor")
            pc = pg + 1 if (nxt and items) else pg
            return {"list": lst, "page": pg, "pagecount": pc, "limit": _GOSSIP_PAGE, "total": pc * _GOSSIP_PAGE}

        params = {"page": pg, "page_size": _PAGE, "sort": self._rq_of(extend)}
        if t and t != "all":
            params["category_id"] = t
        o = self._api("/dramas", params)
        d = (o or {}).get("data") or {}
        lst = []
        for x in (d.get("items") or []):
            v = self._vod(x)
            if v:
                lst.append(v)
        total = 0
        try:
            total = int(d.get("total") or 0)
        except Exception:
            total = 0
        pc = (total + _PAGE - 1) // _PAGE if total else pg
        if pc > 200:
            pc = 200
        if pc < pg:
            pc = pg
        return {"list": lst, "page": pg, "pagecount": pc, "limit": _PAGE, "total": total or len(lst)}

    # ---------------- 详情 ----------------

    def _eps(self, did):
        out = []
        for p in range(1, 6):
            o = self._api("/dramas/" + did + "/episodes", {"page": p, "page_size": 100})
            d = (o or {}).get("data") or {}
            items = d.get("items") or []
            if not items:
                break
            for e in items:
                try:
                    num = int(e.get("episode_number") or 0)
                except Exception:
                    num = 0
                eid = str(e.get("id") or "")
                if eid:
                    out.append((num, eid))
            try:
                total = int(d.get("total") or 0)
            except Exception:
                total = 0
            if total and len(out) >= total:
                break
        return out

    def _gmeta(self, pid):
        m = _G["gmeta"].get(pid)
        if m:
            return m
        for p in range(1, 5):
            o = self._api("/gossip/feed", {"cursor": self._gossip_cursor(p)})
            for x in (((o or {}).get("data") or {}).get("items") or []):
                self._gvod(x)
            m = _G["gmeta"].get(pid)
            if m:
                return m
        o = self._api("/gossip/hot")
        for x in (((o or {}).get("data") or {}).get("items") or []):
            self._gvod(x)
        return _G["gmeta"].get(pid) or {}

    def detailContent(self, ids, *args, **kwargs):
        vid = ids
        if isinstance(ids, (list, tuple)):
            vid = ids[0] if ids else ""
        vid = str(vid or "").strip()
        if not vid:
            return {"list": []}

        if vid.startswith("g."):
            pid = vid[2:]
            if not pid:
                return {"list": []}
            meta = self._gmeta(pid)
            desc = "吃瓜短视频"
            if meta.get("p"):
                desc = "发布：%s" % meta.get("p")
            return {"list": [{
                "vod_id": vid,
                "vod_name": meta.get("t") or "吃瓜视频",
                "vod_pic": meta.get("c") or "",
                "vod_content": desc,
                "vod_remarks": _dur(meta.get("d")),
                "vod_play_from": self.name,
                "vod_play_url": "正片$gp_" + pid,
            }]}

        # 列表侧已缓存标题/封面/简介 → 详情只补一次分集请求（省一跳）
        cached = _G["dmeta"].get(vid) or {}
        info = None
        if not cached:
            o = self._api("/dramas/" + vid)
            if o and o.get("code") == 0:
                info = o.get("data") or {}
        eps = self._eps(vid)
        if not eps:
            return {"list": []}
        eps.sort()
        play = "#".join("第%d集$%s" % (n if n else i + 1, eid) for i, (n, eid) in enumerate(eps))
        cnt = len(eps)
        rem = ("%d集" % cnt) if cnt else ""
        title = cached.get("t") or ""
        pic = cached.get("c") or ""
        desc = cached.get("s") or ""
        tags = cached.get("k") or ""
        cat = cached.get("g") or ""
        if info is not None:
            title = info.get("title") or title
            pic = info.get("cover_url") or info.get("cover_thumb_url") or pic
            desc = str(info.get("description") or "").strip()
            tags = " / ".join([str(t.get("name")) for t in (info.get("tags") or []) if t.get("name")])
            cat = str(((info.get("category") or {}).get("name")) or "")
            if str(info.get("serial_status") or "") == "completed":
                rem = (rem + " 完结").strip()
        extra = " | ".join([x for x in [cat, tags, rem] if x])
        if extra:
            desc = (desc + "\n\n" + extra).strip() if desc else extra
        return {"list": [{
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": pic,
            "vod_content": desc,
            "vod_remarks": rem,
            "vod_play_from": self.name,
            "vod_play_url": play,
        }]}

    # ---------------- 搜索 ----------------

    def searchContent(self, key, quick=False, pg="1"):
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": _PAGE, "total": 0}
        if " " in kw:
            kw = kw.split()[0]
        try:
            p = max(1, int(pg or 1))
        except Exception:
            p = 1
        o = self._api("/dramas", {"q": kw, "page": p, "page_size": _PAGE, "sort": _DEF_SORT})
        d = (o or {}).get("data") or {}
        lst = []
        for x in (d.get("items") or []):
            v = self._vod(x)
            if v:
                lst.append(v)
        total = 0
        try:
            total = int(d.get("total") or 0)
        except Exception:
            total = 0
        pc = (total + _PAGE - 1) // _PAGE if total else 1
        if pc < 1:
            pc = 1
        if p > pc:
            return {"list": [], "page": p, "pagecount": pc, "limit": _PAGE, "total": total}
        return {"list": lst, "page": p, "pagecount": pc, "limit": _PAGE, "total": total or len(lst)}

    # ---------------- 播放 ----------------

    def _needs_proxy(self, url):
        st, t = self._http(url, timeout=10, auth=False)
        if st != 200 or not t:
            return False
        for line in t.split("\n"):
            ln = line.strip()
            if not ln:
                continue
            if ln.startswith("#EXT-X-KEY") or ln.startswith("#EXT-X-MAP"):
                if 'URI="' in ln:
                    u = ln.split('URI="', 1)[1].split('"', 1)[0]
                    if u and not u.startswith("http"):
                        return True
                continue
            if ln.startswith("#"):
                continue
            if not ln.startswith("http"):
                return True
        return False

    def playerContent(self, flag, ids, vipFlags=None, *args, **kwargs):
        u = ids
        if isinstance(ids, (list, tuple)):
            u = ids[0] if ids else ""
        u = str(u or "").strip()
        if "$" in u:
            u = u.split("$")[-1].strip()
        hdr = {"User-Agent": _UA}
        if not u:
            return {"parse": 0, "url": "", "header": hdr}
        if u.startswith("http"):
            return {"parse": 0, "url": u, "header": hdr}

        if u.startswith("gp_"):
            o = self._api("/gossip/posts/" + u[3:] + "/play", method="POST", body={})
        else:
            o = self._api("/playback/episodes/" + u)
        purl = str(((o or {}).get("data") or {}).get("playback_url") or "")
        if not purl:
            return {"parse": 0, "url": "", "header": hdr}
        if self.use_proxy:
            try:
                if self._needs_proxy(purl):
                    return {"parse": 0,
                            "url": "proxy://do=m3u8&url=" + quote(purl, safe=""),
                            "format": "application/vnd.apple.mpegurl",
                            "header": hdr}
            except Exception:
                pass
        return {"parse": 0, "url": purl, "header": hdr}

    def _rewrite_m3u8(self, url):
        st, t = self._http(url, timeout=10, auth=False)
        if st != 200 or not t:
            return ""
        base = url.rsplit("/", 1)[0] + "/"
        m = re.match(r"(https?://[^/]+)", url)
        origin = m.group(1) if m else ""
        out = []
        for line in t.split("\n"):
            ln = line.strip()
            if not ln:
                out.append("")
                continue
            if ln.startswith("#EXT-X-KEY") or ln.startswith("#EXT-X-MAP"):
                if 'URI="' in ln:
                    u = ln.split('URI="', 1)[1].split('"', 1)[0]
                    if u and not u.startswith("http"):
                        nu = (origin + u) if u.startswith("/") else (base + u)
                        ln = ln.replace('URI="' + u + '"', 'URI="' + nu + '"')
                out.append(ln)
                continue
            if ln.startswith("#"):
                out.append(ln)
                continue
            if ln.startswith("http"):
                out.append(ln)
            elif ln.startswith("/"):
                out.append(origin + ln)
            else:
                out.append(base + ln)
        return "\n".join(out)

    def localProxy(self, param=None, *args, **kwargs):
        u = param.get("url", "") if isinstance(param, dict) else ""
        do = param.get("do", "") if isinstance(param, dict) else ""
        if not u:
            return [403, "text/plain", b"", None]
        if unquote is not None:
            try:
                u = unquote(u)
            except Exception:
                pass
        if do == "m3u8" or ".m3u8" in u:
            txt = self._rewrite_m3u8(u)
            if txt:
                return [200, "application/vnd.apple.mpegurl", txt, None]
            return [404, "text/plain", b"", None]
        st, t = self._http(u, timeout=10, auth=False)
        if st == 200 and t:
            return [200, "application/octet-stream", t.encode("utf-8", "ignore"), None]
        return [403, "text/plain", b"", None]

    # ---------------- 契约 ----------------

    def getDependence(self):
        return []

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        if not url:
            return False
        u = str(url).lower()
        return u.endswith((".m3u8", ".mp4", ".flv", ".mkv", ".ts", ".avi")) or "m3u8" in u

    def init(self, extend=""):
        self._extend = {}
        if isinstance(extend, dict):
            self._extend = extend
        elif isinstance(extend, str) and extend.strip():
            try:
                e = json.loads(extend)
                if isinstance(e, dict):
                    self._extend = e
            except Exception:
                pass
        self.use_proxy = str(self._extend.get("m3u8") or "").lower() in ("proxy", "local", "1", "true")
        return self

    def action(self, action):
        return ""

    def destroy(self):
        return None
