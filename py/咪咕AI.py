#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================
# TVBox py 爬虫 · 咪咕AI（0pc2j05v.miguai01.top）v1.0.0
# 站点: https://0pc2j05v.miguai01.top/
# 兼容: TVBox / 影视仓 / FongMi / WebHomeTV / PeekPro
# 纯标准库：urllib + re，无第三方依赖
# ============================================================
# 【站点形态】MacCMS 改皮（nginx + 51.la 统计），三处特点：
#   1) 首页被包了一层：页面本体只是一个
#        var Words = "<整页 HTML 的 urlencode>";
#      外加 %uXXXX 转义，必须 unquote + %u→chr 还原后再解析。
#      分类页 / 详情页 / 播放页 都是明文，不用还原。
#   2) 路由沿用 maccms：
#        /index.php/vod/type/id/<cid>.html            分类第 1 页
#        /index.php/vod/type/id/<cid>/page/<n>.html   分类翻页
#        /index.php/vod/detail/id/<vid>.html          详情（含分集 <li> 链接）
#        /index.php/vod/play/id/<vid>/sid/<s>/nid/<e>.html  播放页
#        /index.php/vod/search.html?wd=<kw>           搜索
#        /index.php/vod/search/page/<n>/wd/<kw>.html  搜索翻页
#   3) 播放地址直接写在播放页：
#        <mark id="bfz" data-user-name="第01集$https://…/index.m3u8">
#      该 m3u8 是 master，唯一子清单是相对路径（/2026…/2548kb/hls/index.m3u8），
#      子清单里的分片是 bf.modujx17.com 的绝对地址。本文件会把 master
#      解析成子清单的绝对地址再交给播放器，避免壳不认相对 URI。
# 【没有可用 JSON 接口】/api.php/provide/vod/ 返回空，只能抓 HTML。
# ============================================================
import sys

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

import re
import time
import ssl
import threading
import urllib.request
import urllib.parse
import urllib.error
from collections import OrderedDict

PLAY_FROM = "咪咕AI"

HOST = "https://0pc2j05v.miguai01.top"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36")
TIMEOUT = 25

CATS = [
    ("20", "AI短剧"), ("21", "AI色剧"), ("29", "AI换脸"), ("1", "麻豆传媒"),
    ("22", "精品国产"), ("23", "中文字幕"), ("24", "女优明星"), ("25", "日本无码"),
    ("26", "强奸乱伦"), ("27", "制服诱惑"), ("28", "国产主播"), ("30", "SM调教"),
    ("31", "网红头条"), ("32", "日本有码"), ("33", "网曝黑料"),
]

_SSL_CTX = None
try:
    _SSL_CTX = ssl.create_default_context()
    _SSL_CTX.check_hostname = False
    _SSL_CTX.verify_mode = ssl.CERT_NONE
except Exception:
    _SSL_CTX = None

_OPENER = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=_SSL_CTX) if _SSL_CTX
    else urllib.request.HTTPSHandler())


def _fetch(path, referer=None, timeout=TIMEOUT):
    url = path if path.startswith("http") else HOST + path
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": referer or (HOST + "/"),
    })
    with _OPENER.open(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _decode_page(t):
    """还原 var Words = '<urlencode>' 包装的首页（含 %uXXXX 转义）"""
    m = re.search(r'var\s+Words\s*=\s*"([^"]+)"', t or "")
    if not m:
        return t or ""
    s = urllib.parse.unquote(m.group(1))
    s = re.sub(r"%u([0-9A-Fa-f]{4})", lambda x: chr(int(x.group(1), 16)), s)
    return s


def _unesc(s):
    """个别页面标题仍是 %uXXXX 形式，统一还原"""
    s = s or ""
    if "%u" in s:
        s = re.sub(r"%u([0-9A-Fa-f]{4})", lambda x: chr(int(x.group(1), 16)), s)
    if "%" in s:
        try:
            s = urllib.parse.unquote(s)
        except Exception:
            pass
    return s


def _txt(v):
    return re.sub(r"\s+", " ", _unesc(str(v or ""))).strip()


def _fix_pic(p):
    p = (p or "").strip()
    if not p:
        return ""
    if p.startswith("//"):
        return "https:" + p
    if p.startswith("/"):
        return HOST + p
    return p


class _Lru(object):
    def __init__(self, maxsize=128, ttl=600):
        self.maxsize = maxsize
        self.ttl = ttl
        self._d = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key, default=None):
        with self._lock:
            it = self._d.get(key)
            if not it:
                return default
            val, ts = it
            if self.ttl and time.time() - ts > self.ttl:
                self._d.pop(key, None)
                return default
            self._d.move_to_end(key)
            return val

    def set(self, key, value):
        with self._lock:
            self._d[key] = (value, time.time())
            self._d.move_to_end(key)
            while len(self._d) > self.maxsize:
                self._d.popitem(last=False)


# ============================================================
# 解析
# ============================================================
_CARD_RE = re.compile(r'<a class="ss" href="/index\.php/vod/detail/id/(\d+)\.html">(.*?)</a>', re.S)
_IMG_RE = re.compile(r'<img[^>]*data-src="([^"]+)"')
_CITE_RE = re.compile(r"<cite[^>]*>(.*?)</cite>", re.S)
_PLAY_RE = re.compile(r'href="/index\.php/vod/play/id/(\d+)/sid/(\d+)/nid/(\d+)\.html"[^>]*>([^<]*)<')
_MARK_RE = re.compile(r'data-user-name="([^"]*)"')
_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
_NAME_RE = re.compile(r"片名：\s*([^<]+)<")


def parse_cards(html):
    out, seen = [], set()
    for m in _CARD_RE.finditer(html or ""):
        vid, block = m.group(1), m.group(2)
        if vid in seen:
            continue
        img = _IMG_RE.search(block)
        cites = _CITE_RE.findall(block)
        name = _txt(cites[0]) if cites else ""
        if not name:
            alt = re.search(r'alt="([^"]*)"', block)
            name = _txt(alt.group(1)) if alt else ""
        if not name:
            continue
        seen.add(vid)
        out.append({
            "vod_id": vid,
            "vod_name": name[:120],
            "vod_pic": _fix_pic(img.group(1) if img else ""),
            "vod_remarks": _txt(cites[1])[:10] if len(cites) > 1 else "",
        })
    return out


def parse_pager(html, cid):
    nums = [int(x) for x in re.findall(r"/vod/type/id/%s/page/(\d+)\.html" % re.escape(str(cid)),
                                      html or "")]
    return max(nums) if nums else 1


def parse_detail(html):
    """详情页 → 标题 / 分集 [(vid,sid,nid,label)] / 首个 m3u8"""
    title = ""
    m = _NAME_RE.search(html or "")
    if m:
        title = _txt(m.group(1))
    if not title:
        m = _TITLE_RE.search(html or "")
        if m:
            title = re.split(r"\s*[-_|]\s*咪咕AI", _txt(m.group(1)))[0].strip()

    eps, seen = [], set()
    for vid, sid, nid, label in _PLAY_RE.findall(html or ""):
        key = (int(sid), int(nid))
        if key in seen:
            continue
        seen.add(key)
        eps.append((vid, int(sid), int(nid), _txt(label)))
    eps.sort(key=lambda x: (x[1], x[2]))

    m3u8 = ""
    m = _MARK_RE.search(html or "")
    if m:
        val = _txr(m.group(1))
        if "#" in val:
            val = val.split("#")[0]
        if "$" in val:
            val = val.split("$", 1)[1]
        m3u8 = val.strip()
    return {"title": title, "eps": eps, "m3u8": m3u8}


def _txr(v):
    return _unesc(str(v or "")).strip()


def resolve_media(master_url):
    """master m3u8 → 唯一子清单的绝对地址；失败则原样返回"""
    try:
        txt = _fetch(master_url, referer=HOST + "/", timeout=20)
    except Exception:
        return master_url
    if "#EXT-X-STREAM-INF" not in txt:
        return master_url
    for line in txt.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        return urllib.parse.urljoin(master_url, s)
    return master_url


# ============================================================
# Spider
# ============================================================
class Spider(_BaseSpider):

    def __init__(self):
        self._c_detail = _Lru(80, 1200)
        self._c_play = _Lru(160, 600)
        self._c_home = _Lru(4, 300)
        self._covers = _Lru(400, 3600)

    # ---------- 生命周期 ----------
    def init(self, extend=""):
        self._extend = extend
        return ""

    def getName(self):
        return PLAY_FROM

    def isVideoFormat(self, url):
        u = url or ""
        return ".m3u8" in u or ".mp4" in u

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    # ---------- 首页 ----------
    def homeContent(self, filter1=1):
        return {"class": [{"type_id": k, "type_name": v} for k, v in CATS]}

    def homeVideoContent(self):
        hit = self._c_home.get("home")
        if hit:
            return {"list": hit}
        vods = []
        try:
            html = _decode_page(_fetch("/"))
            vods = parse_cards(html)
        except Exception:
            vods = []
        if len(vods) < 20:
            try:
                more = parse_cards(_fetch("/index.php/vod/type/id/20.html"))
                seen = set(v["vod_id"] for v in vods)
                vods.extend([v for v in more if v["vod_id"] not in seen])
            except Exception:
                pass
        for v in vods:
            if v.get("vod_pic"):
                self._covers.set(v["vod_id"], v["vod_pic"])
        vods = vods[:60]
        self._c_home.set("home", vods)
        return {"list": vods}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg=1, filter1=1, extend=None):
        cid = str(tid or "1").strip() or "1"
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        path = "/index.php/vod/type/id/%s.html" % cid if page <= 1 \
            else "/index.php/vod/type/id/%s/page/%d.html" % (cid, page)
        try:
            html = _fetch(path)
        except Exception:
            html = ""
        vods = parse_cards(html)
        for v in vods:
            if v.get("vod_pic"):
                self._covers.set(v["vod_id"], v["vod_pic"])
        pages = parse_pager(html, cid) if html else page
        return {
            "list": vods,
            "page": page,
            "pagecount": max(1, pages),
            "limit": len(vods) or 16,
            "total": pages * 16,
        }

    # ---------- 详情 ----------
    def detailContent(self, ids):
        vid = re.sub(r"\D", "", str(ids[0])) if ids else ""
        if not vid:
            return {"list": []}
        hit = self._c_detail.get(vid)
        if hit:
            return hit
        try:
            html = _fetch("/index.php/vod/detail/id/%s.html" % vid)
        except Exception:
            return {"list": []}
        d = parse_detail(html)
        if not d["title"]:
            return {"list": []}

        parts = []
        for i, (v, s, n, label) in enumerate(d["eps"]):
            name = label or ("第%02d集" % (i + 1))
            parts.append("%s$%s-%d-%d" % (name, v, s, n))
        if not parts:
            parts.append("正片$%s-1-1" % vid)

        cover = self._covers.get(vid, "")
        out = {"list": [{
            "vod_id": vid,
            "vod_name": d["title"][:120],
            "vod_pic": cover,
            "vod_remarks": ("共%d集" % len(parts)) if len(parts) > 1 else "",
            "vod_content": d["title"],
            "vod_play_from": PLAY_FROM,
            "vod_play_url": "#".join(parts),
        }]}
        self._c_detail.set(vid, out)
        return out

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        tok = str(id or "").strip()
        hdr = {"User-Agent": UA, "Referer": HOST + "/"}
        m = re.match(r"^(\d+)-(\d+)-(\d+)$", tok)
        if not m:
            if tok.startswith("http"):
                return {"parse": 0, "playUrl": "", "url": tok, "header": hdr}
            return {"parse": 1, "playUrl": "", "url": "", "header": hdr,
                    "msg": "播放参数无效"}
        vid, sid, nid = m.group(1), m.group(2), m.group(3)

        hit = self._c_play.get(tok)
        if hit:
            return hit

        try:
            html = _fetch("/index.php/vod/play/id/%s/sid/%s/nid/%s.html" % (vid, sid, nid),
                          referer=HOST + "/index.php/vod/detail/id/%s.html" % vid)
        except Exception:
            return {"parse": 1, "playUrl": "", "url": "", "header": hdr,
                    "msg": "播放页读取失败"}
        url = parse_detail(html).get("m3u8") or ""
        if not url:
            return {"parse": 1, "playUrl": "", "url": "", "header": hdr,
                    "msg": "该集暂无播放地址"}
        try:
            media = resolve_media(url)
        except Exception:
            media = url
        out = {"parse": 0, "playUrl": "", "url": media, "header": hdr}
        self._c_play.set(tok, out)
        return out

    def localProxy(self, param):
        return [404, "text/plain", b""]

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        kw = (key or "").strip()
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 16, "total": 0}
        q = urllib.parse.quote(kw)
        path = "/index.php/vod/search.html?wd=%s" % q if page <= 1 \
            else "/index.php/vod/search/page/%d/wd/%s.html" % (page, q)
        try:
            html = _fetch(path)
        except Exception:
            html = ""
        vods = parse_cards(html)
        for v in vods:
            if v.get("vod_pic"):
                self._covers.set(v["vod_id"], v["vod_pic"])
        nums = [int(x) for x in re.findall(r"/vod/search/page/(\d+)/wd/", html or "")] or [1]
        pages = max(1, max(nums))
        return {
            "list": vods,
            "page": page,
            "pagecount": pages,
            "limit": len(vods) or 16,
            "total": pages * 16,
        }

    def searchContentPage(self, key, quick=False, pg="1"):
        return self.searchContent(key, quick, pg)


# ============================================================
# 模块级入口
# ============================================================
_SP = None
_SP_T = 0.0


def _ensure():
    global _SP, _SP_T
    if _SP is None or time.time() - _SP_T > 8 * 3600:
        _SP = Spider()
        _SP_T = time.time()
    return _SP


def init(ext=""):
    return _ensure().init(ext)


def getName():
    return _ensure().getName()


def homeContent(filter1=1):
    return _ensure().homeContent(filter1)


def homeVideoContent():
    return _ensure().homeVideoContent()


def categoryContent(tid, pg=1, filter1=1, extend=None):
    return _ensure().categoryContent(tid, pg, filter1, extend)


def detailContent(ids):
    return _ensure().detailContent(ids)


def playerContent(flag, id, vipFlags=None):
    return _ensure().playerContent(flag, id, vipFlags)


def searchContent(key, quick=0, pg="1"):
    return _ensure().searchContent(key, quick, pg)


def searchContentPage(key, quick=0, pg="1"):
    return _ensure().searchContentPage(key, quick, pg)


def localProxy(param):
    return _ensure().localProxy(param)


# ============================================================
# 自测
# ============================================================
def _unit():
    ok = 0
    html = ('<a class="ss" href="/index.php/vod/detail/id/45345.html">'
            '<figure><img class="lazyload" data-src="https://a/b.jpg" alt="X"></figure>'
            '<cite>糖心探花%u5C11%E5%A6%87</cite><cite>2026-12-04</cite></a>'
            '<a class="ss" href="/index.php/vod/detail/id/45287.html">'
            '<figure><img data-src="/p.jpg"></figure><cite>东京牛头人</cite></a>')
    cards = parse_cards(html)
    assert len(cards) == 2, cards
    assert cards[0]["vod_id"] == "45345"
    assert cards[0]["vod_name"] == "糖心探花少妇", cards[0]
    assert cards[0]["vod_pic"] == "https://a/b.jpg"
    assert cards[0]["vod_remarks"] == "2026-12-04"
    assert cards[1]["vod_pic"] == HOST + "/p.jpg"
    ok += 6

    assert parse_pager('<a href="/index.php/vod/type/id/1/page/311.html">311</a>', "1") == 311
    assert parse_pager("", "1") == 1
    ok += 2

    det = ('<title>某某片-咪咕AI</title>'
           '<mark id="bfz" data-user-name="第01集$https://x/1.m3u8#第02集$https://x/2.m3u8"></mark>'
           '<a href="/index.php/vod/play/id/9/sid/1/nid/1.html">第01集</a>'
           '<a href="/index.php/vod/play/id/9/sid/1/nid/2.html">第02集</a>')
    d = parse_detail(det)
    assert d["title"] == "某某片", d
    assert len(d["eps"]) == 2 and d["eps"][1][2] == 2
    assert d["m3u8"] == "https://x/1.m3u8", d["m3u8"]
    ok += 3

    wrapped = 'var Words="%3Ctitle%3E%u54AA%3C%2Ftitle%3E";'
    assert "咪" in _decode_page(wrapped)
    ok += 1

    m = re.match(r"^(\d+)-(\d+)-(\d+)$", "9-1-2")
    assert m.group(1) == "9" and m.group(3) == "2"
    ok += 1

    c = _Lru(2, 0.05)
    c.set("a", 1)
    assert c.get("a") == 1
    time.sleep(0.1)
    assert c.get("a") is None
    ok += 2
    print("unit ok: %d assertions" % ok)


def _selftest():
    sp = _ensure()
    sp.init()
    print("name:", sp.getName())
    print("class:", [(c["type_id"], c["type_name"]) for c in sp.homeContent()["class"]][:6])
    hv = sp.homeVideoContent()
    print("home:", len(hv["list"]))
    for v in hv["list"][:3]:
        print("  ", v["vod_id"], v["vod_name"][:18], v["vod_pic"][:50])
    for tid in ("21", "1"):
        c1 = sp.categoryContent(tid, 1)
        c2 = sp.categoryContent(tid, 2)
        print("cate %-3s total=%s pagecount=%s p1=%s p2=%s" % (
            tid, c1["total"], c1["pagecount"],
            c1["list"][0]["vod_id"] if c1["list"] else "-",
            c2["list"][0]["vod_id"] if c2["list"] else "-"))
    row = sp.detailContent(["45286"])["list"][0]
    print("detail:", row["vod_name"][:20], row["vod_remarks"], "|", row["vod_play_url"][:60])
    toks = row["vod_play_url"].split("#")
    for t in (toks[0], toks[-1]):
        pl = sp.playerContent(row["vod_play_from"], t.split("$", 1)[1])
        print("play %-10s parse=%s %s" % (t.split("$", 1)[0], pl["parse"],
                                          (pl.get("url") or pl.get("msg"))[:70]))
    sr = sp.searchContent("熟女", False, "1")
    print("search: total=%s pagecount=%s first=%s" % (
        sr["total"], sr["pagecount"], sr["list"][0]["vod_name"][:16] if sr["list"] else "-"))


if __name__ == "__main__":
    if "--unit" in sys.argv:
        _unit()
    else:
        _selftest()
