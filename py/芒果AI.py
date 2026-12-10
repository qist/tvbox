#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================
# TVBox Python 爬虫 · 芒果AI短剧(mangguoai) v1.0.0
# 入口: https://g5h6i7j8.mangguoai2.cc/topic/?https://g5h6i7j8.fffqqq197.cc/
# 兼容: TVBox / 影视仓 / FongMi / WebHomeTV / PeekPro
# 依赖: 无（纯标准库，自带 gzip 解压）
# ============================================================
# 【站点结构】苹果CMS v10，85TUBE 模板
#   根  /            入口选择页（三个按钮靠 JS 跳 /topic/）
#   首页 /topic/     真实首页，52 个分类 + 各分类前 24 条
#   列表 /vodtype/{id}.html        分页 /vodtype/{id}-{pg}.html（24 条/页）
#   详情 /voddetail/{id}.html      h1.text 标题 / img.video-img 封面 / .badge 更新
#   播放 /vodplay/{id}-{sid}-{nid}.html → player_aaaa JSON
#   搜索 /vodsearch/-------------.html?wd={kw}
# 【两个必须处理的点】
#   1) 服务端强制 gzip：带 Accept-Encoding: gzip 时返回 1f 8b 原始压缩体，
#      urllib 不会自动解压，必须本地 gzip.decompress。不带编码则拿到的是
#      未解压字节流，直接当文本会全乱码 —— 前一版就是卡在这里。
#   2) 播放页 player_aaaa.encrypt=1，url 字段是 URL 编码的 m3u8
#      （%68%74%74%70%73%3A%2F%2F…），要 unquote 一次才是真地址。
#   3) 站点路径不带 /topic 前缀：/topic/ 只是首页，分类/详情都在根。
# 【坑】
#   域名带随机前缀（g5h6i7j8.），换域名用 extend 覆盖。
# ============================================================
import sys
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

import gzip
import html as _html
import json
import re
import ssl
import time
import urllib.parse
import urllib.request
import zlib
from collections import OrderedDict


# ============================================================
# CONFIG
# ============================================================
HOME = "https://g5h6i7j8.mangguoai2.cc"
HOME_PATH = "/topic/"
NAME = "芒果AI短剧"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36")
TIMEOUT = 20

FALLBACK_CATES = [
    ("87", "AI短剧"), ("88", "国产自拍"), ("89", "主播网红"), ("90", "欧美精品"),
    ("91", "日本无码"), ("6", "麻豆视频"), ("7", "91制片厂"), ("8", "天美传媒"),
    ("9", "蜜桃传媒"), ("10", "皇家华人"), ("11", "星空传媒"), ("12", "精东影业"),
]

try:
    _SSL_CTX = ssl.create_default_context()
    _SSL_CTX.check_hostname = False
    _SSL_CTX.verify_mode = ssl.CERT_NONE
except Exception:
    _SSL_CTX = None


# ============================================================
# 抓取（带 gzip 解压）
# ============================================================
def _fetch(path, timeout=TIMEOUT, referer=None):
    url = path if path.startswith("http") else HOME + path
    hdr = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept-Encoding": "gzip",
        "Upgrade-Insecure-Requests": "1",
        "Referer": referer or (HOME + HOME_PATH),
    }
    req = urllib.request.Request(url, headers=hdr)
    kw = {"timeout": timeout}
    if _SSL_CTX is not None and url.lower().startswith("https"):
        kw["context"] = _SSL_CTX
    with urllib.request.urlopen(req, **kw) as r:
        raw = r.read()
        enc = (r.headers.get("content-encoding") or "").lower()
    if "gzip" in enc or raw[:2] == b"\x1f\x8b":
        try:
            raw = gzip.decompress(raw)
        except Exception:
            try:
                raw = zlib.decompress(raw)
            except Exception:
                pass
    for e in ("utf-8", "gbk"):
        try:
            return raw.decode(e)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def _txt(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", s or "", flags=re.S)
    s = re.sub(r"<[^>]+>", "", s)
    return _html.unescape(s).strip()


class _Lru(object):
    def __init__(self, maxsize=128, ttl=1200):
        self.maxsize, self.ttl = maxsize, ttl
        self._d = OrderedDict()

    def get(self, k, d=None):
        it = self._d.get(k)
        if not it:
            return d
        v, ts = it
        if time.time() - ts > self.ttl:
            self._d.pop(k, None)
            return d
        self._d.move_to_end(k)
        return v

    def set(self, k, v):
        self._d[k] = (v, time.time())
        self._d.move_to_end(k)
        while len(self._d) > self.maxsize:
            self._d.popitem(last=False)


# ============================================================
# 解析
# ============================================================
def parse_list(html):
    out, seen = [], set()
    for m in re.finditer(r"<li>(.*?)</li>", html, re.S):
        blk = m.group(1)
        a = re.search(r'href="/voddetail/(\d+)\.html"', blk)
        if not a:
            continue
        vid = a.group(1)
        if vid in seen:
            continue
        pic = ""
        for pat in (r'data-src="([^"]+)"', r'data-original="([^"]+)"',
                    r'<img[^>]+src="(https?://[^"]+)"'):
            mm = re.search(pat, blk)
            if mm and mm.group(1).strip() and "loading.gif" not in mm.group(1):
                pic = mm.group(1).strip()
                break
        name = ""
        h2 = re.search(r"<h2[^>]*>(.*?)</h2>", blk, re.S)
        if h2:
            name = _txt(h2.group(1))
        if not name:
            alt = re.search(r'alt="([^"]+)"', blk)
            if alt:
                name = _txt(alt.group(1))
        if not name:
            continue
        badge = re.search(r'<span class="badge">(.*?)</span>', blk, re.S)
        seen.add(vid)
        out.append({
            "vod_id": vid,
            "vod_name": name[:120],
            "vod_pic": pic,
            "vod_remarks": _txt(badge.group(1))[:20] if badge else "",
        })
    return out


def parse_episodes(html, vid):
    groups = {}
    for m in re.finditer(r'/vodplay/(\d+)-(\d+)-(\d+)\.html', html):
        if m.group(1) != vid:
            continue
        groups.setdefault(m.group(2), set()).add(m.group(3))
    lines = []
    for sid in sorted(groups.keys(), key=lambda x: int(x)):
        nids = sorted(groups[sid], key=lambda x: int(x))
        lines.append([("第%02d集" % (i + 1), "%s-%s-%s" % (vid, sid, n))
                      for i, n in enumerate(nids)])
    return lines


# ============================================================
# Spider
# ============================================================
class Spider(_BaseSpider):

    def __init__(self):
        self._cates = []
        self._home = None
        self._dcache = _Lru(150, 1800)
        self._pcache = _Lru(200, 900)
        self._warm = 0.0

    # ---------- 生命周期 ----------
    def init(self, extend=""):
        global HOME
        try:
            if extend:
                s = extend.strip()
                if s.startswith("{"):
                    cfg = json.loads(s)
                    if cfg.get("base"):
                        HOME = str(cfg["base"]).rstrip("/")
                elif s.startswith("http"):
                    HOME = s.rstrip("/")
        except Exception:
            pass
        try:
            self._warmup()
        except Exception:
            pass
        return ""

    def getName(self):
        return NAME

    def isVideoFormat(self, url):
        u = url or ""
        return ".m3u8" in u or ".mp4" in u

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    # ---------- 分类 ----------
    def _warmup(self):
        if self._cates and time.time() - self._warm < 3600:
            return
        cates, seen = [], set()
        try:
            home = _fetch(HOME_PATH)
            for m in re.finditer(
                    r'href="/vodtype/(\d+)\.html"[^>]*>(.*?)</a>', home, re.S):
                tid, name = m.group(1), _txt(m.group(2))
                if not name or len(name) > 12 or tid in seen:
                    continue
                seen.add(tid)
                cates.append((tid, name))
        except Exception:
            pass
        if not cates:
            cates = list(FALLBACK_CATES)
        self._cates = cates
        self._warm = time.time()

    def homeContent(self, filter1=1):
        try:
            self._warmup()
        except Exception:
            pass
        out = {"class": [{"type_id": k, "type_name": v} for k, v in self._cates]}
        try:
            hv = self.homeVideoContent()
            if hv.get("list"):
                out["list"] = hv["list"]
        except Exception:
            pass
        return out

    def homeVideoContent(self):
        if self._home:
            return {"list": self._home}
        try:
            vods = parse_list(_fetch(HOME_PATH))
        except Exception:
            vods = []
        if len(vods) < 8 and self._cates:
            try:
                vods += parse_list(_fetch("/vodtype/%s.html" % self._cates[0][0]))
            except Exception:
                pass
        self._home = vods[:60]
        return {"list": self._home}

    # ---------- 分类列表 ----------
    def categoryContent(self, tid, pg=1, filter1=1, extend=None):
        tid = str(tid or "").strip()
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        if not tid:
            tid = self._cates[0][0] if self._cates else "87"
        path = "/vodtype/%s.html" % tid if page <= 1 else "/vodtype/%s-%d.html" % (tid, page)
        try:
            html = _fetch(path)
        except Exception:
            return {"list": [], "page": page, "pagecount": page, "limit": 24, "total": 0}
        vods = parse_list(html)
        nums = [int(x) for x in re.findall(r"/vodtype/%s-(\d+)\.html" % re.escape(tid), html)]
        pc = max(nums) if nums else 0
        if not pc:
            pc = (page + 1) if len(vods) >= 24 else page
        return {"list": vods, "page": page, "pagecount": min(max(pc, page), 5000),
                "limit": len(vods) or 24, "total": 0}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        vid = str(ids[0]) if ids else ""
        m = re.search(r"(\d+)", vid)
        if not m:
            return {"list": []}
        vid = m.group(1)
        cached = self._dcache.get(vid)
        if cached:
            return cached
        try:
            html = _fetch("/voddetail/%s.html" % vid)
        except Exception:
            return {"list": []}

        title = ""
        h1 = re.search(r'<h1[^>]*class="[^"]*text[^"]*"[^>]*>(.*?)</h1>', html, re.S)
        if h1:
            title = _txt(h1.group(1))
        if not title:
            tt = re.search(r"<title>(.*?)</title>", html, re.S)
            if tt:
                title = re.split(r"详情介绍|在线观看", _txt(tt.group(1)))[0].strip()
        if not title:
            return {"list": []}

        pic = ""
        pm = re.search(r'<img[^>]+class="[^"]*video-img[^"]*"[^>]+(?:data-src|src)="([^"]+)"', html)
        if not pm:
            pm = re.search(r'<img[^>]+(?:data-src|src)="(https?://[^"]+\.(?:jpg|png|webp)[^"]*)"', html)
        if pm:
            pic = _html.unescape(pm.group(1))

        badge = re.search(r'<span class="badge">(.*?)</span>', html, re.S)
        content = ""
        cm = re.search(r'class="[^"]*(?:desc|intro|content)[^"]*"[^>]*>(.*?)</div>', html, re.S)
        if cm:
            content = _txt(cm.group(1))

        eps_lines = parse_episodes(html, vid)
        if not eps_lines:
            eps_lines = [[("第01集", "%s-1-1" % vid)]]

        d = {
            "vod_id": vid,
            "vod_name": title[:120],
            "vod_pic": pic,
            "type_name": "",
            "vod_remarks": _txt(badge.group(1))[:20] if badge else "",
            "vod_content": content or title,
            "vod_play_from": "$$$".join("线路%d" % (i + 1) for i in range(len(eps_lines))),
            "vod_play_url": "$$$".join(
                "#".join("%s$%s" % (n, t) for n, t in line) for line in eps_lines),
        }
        out = {"list": [d]}
        self._dcache.set(vid, out)
        return out

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        tok = str(id or "").strip()
        if tok.startswith("http"):
            return {"parse": 0, "playUrl": "", "url": tok,
                    "header": {"User-Agent": UA}}
        cached = self._pcache.get(tok)
        if cached is not None:
            return cached
        m = re.match(r"^(\d+)-(\d+)-(\d+)$", tok)
        if not m:
            return {"parse": 1, "playUrl": "", "url": "",
                    "header": {"User-Agent": UA}, "msg": "播放参数异常"}
        vid, sid, nid = m.group(1), m.group(2), m.group(3)
        path = "/vodplay/%s-%s-%s.html" % (vid, sid, nid)
        url = ""
        for attempt in range(2):
            try:
                html = _fetch(path, referer=HOME + "/voddetail/%s.html" % vid)
                mm = re.search(r"player_aaaa\s*=\s*(\{.*?\})\s*;?\s*</script>", html, re.S)
                if not mm:
                    mm = re.search(r"player_aaaa\s*=\s*(\{.*?\});", html, re.S)
                if mm:
                    try:
                        j = json.loads(mm.group(1))
                    except Exception:
                        j = {}
                    raw = str(j.get("url") or "")
                    if raw:
                        # encrypt=1 时 url 是 URL 编码的 m3u8
                        url = urllib.parse.unquote(raw) if "%" in raw else raw
                        if not url.startswith("http"):
                            url = urllib.parse.unquote(url)
                if url:
                    break
            except Exception:
                pass
            if attempt == 0:
                time.sleep(0.4)
        if not url.startswith("http"):
            return {"parse": 1, "playUrl": "", "url": "",
                    "header": {"User-Agent": UA}, "msg": "该集需要解析或已失效"}
        out = {"parse": 0, "playUrl": "", "url": url,
               "header": {"User-Agent": UA, "Referer": HOME + "/"}}
        self._pcache.set(tok, out)
        return out

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        kw = (key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}
        path = "/vodsearch/-------------%d---.html" % max(page, 1)
        url = path + "?wd=" + urllib.parse.quote(kw)
        try:
            html = _fetch(url)
        except Exception:
            return {"list": [], "page": page, "pagecount": page, "limit": 0, "total": 0}
        vods = parse_list(html)
        nums = [int(x) for x in re.findall(r"/vodsearch/[^\"']*?-(\d+)---\.html", html)]
        pc = max(nums) if nums else 0
        if not pc:
            pc = (page + 1) if len(vods) >= 24 else page
        return {"list": vods, "page": page, "pagecount": min(max(pc, page), 200),
                "limit": len(vods) or 24, "total": 0}

    def searchContentPage(self, key, quick=False, pg="1"):
        return self.searchContent(key, quick, pg)


# ============================================================
# TVBox 模块级入口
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


# ============================================================
# 自测
# ============================================================
if __name__ == "__main__":
    sp = _ensure()
    print("== init ==")
    sp.init()
    print("名称:", sp.getName(), "| 站点:", HOME)
    hc = sp.homeContent()
    print("分类:", len(hc["class"]), [c["type_name"] for c in hc["class"]][:8])
    hv = sp.homeVideoContent()
    print("首页:", len(hv["list"]))
    for v in hv["list"][:3]:
        print("   ", v["vod_id"], v["vod_name"][:24], "|", v["vod_remarks"], "|", v["vod_pic"][:52])
    tid = hc["class"][0]["type_id"]
    cat = sp.categoryContent(tid, 1)
    print("分类", tid, ":", len(cat["list"]), "pagecount", cat["pagecount"],
          [v["vod_name"][:14] for v in cat["list"][:2]])
    cat2 = sp.categoryContent(tid, 2)
    print("第2页:", len(cat2["list"]))
    sr = sp.searchContent("短剧", False, "1")
    print("搜索短剧:", len(sr["list"]), [v["vod_name"][:16] for v in sr["list"][:3]])
    if cat["list"]:
        det = sp.detailContent([cat["list"][0]["vod_id"]])
        if det["list"]:
            d = det["list"][0]
            print("详情:", d["vod_name"][:24], "|", d["vod_remarks"], "|",
                  d["vod_play_url"][:60])
            pl = sp.playerContent(d["vod_play_from"].split("$$$")[0],
                                  d["vod_play_url"].split("$$$")[0].split("$")[-1])
            print("播放:", pl.get("url", "")[:110], "| parse", pl["parse"])
