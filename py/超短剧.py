# coding: utf-8
# 超短剧 (tvriyv.shanekids.com) —— AI 生成成人短剧聚合站 T3(type=3) 爬虫源
#
# 站点现状（2026-12-03 实测）：
#   · SSR HTML 列表/详情，/explore 分页 30/页，分页盒形如 <span>1 / 80</span>
#   · 播放必须走 POST /api/play：返回相对地址 /p/<剧>/<集>/<view>/playlist.m3u8
#     并下发一条 HttpOnly 的 vid cookie，该地址不带 cookie 直接 403 not unlocked
#   · 匿名限 2 集/会话（第 3 集返回 403 anonymous_limit），换新会话即重置
#   · 解锁后的列表里分片是绝对地址 stream.megafile.media/m/<id>/segN.ts
#     CDN 目录本身是公开的：把 <id> 反推成 /m/<id>/playlist.m3u8 即免鉴权可播
#
# 因此播放策略：每次取链开一个全新会话（绕 2 集限制）→ 拿 src + cookie 读列表
#   → 从分片 URL 反推公开 CDN 目录 → 交给播放器一个不带任何鉴权的地址。
import sys, re, json, uuid

from urllib.parse import quote

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def log(self, *a, **k):
            pass

# ============ 换站只改这两行 ============
SITE_NAME = "超短剧"
HOST = "https://tvriyv.shanekids.com"
# =======================================

UA = "Mozilla/5.0 (Linux; Android 14; 22127RK46C/Pixel5) Chrome/120 Mobile"

# 站点导航上的真实标签（2026-12-03 从 /explore 的 chip 区抓取，30 个）
# 首页会顺带用真实页面刷新一次，站点改标签这里不会失效
TAGS = ["都市", "现代", "高颜值", "熟女", "大男主", "乱伦", "后宫", "古风", "校园",
        "绿帽", "剧情", "奇幻", "职场", "大女主", "甜宠", "脑洞", "逆袭", "系统",
        "男同", "穿越", "禁忌", "母子", "玄幻", "虐恋", "仙侠", "犯罪", "乡村",
        "sm", "ntr", "超能力"]

TIMEOUT = 15


class Spider(BaseSpider):
    def __init__(self):
        self.host = HOST
        self.headers = {
            "User-Agent": UA,
            "Referer": HOST + "/",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        self._tags = None
        self._classes = None
        self._build_classes()

    # ---------- 基础 ----------
    def getName(self):
        return SITE_NAME

    def getDependence(self):
        return []

    def init(self, extend=""):
        self.extend = extend or ""

    def isVideoFormat(self, url):
        u = str(url or "").lower()
        return (u.endswith(".m3u8") or u.endswith(".mp4") or ".m3u8" in u
                or "megafile.media" in u)

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def _build_classes(self):
        tags = self._tags or TAGS
        cs = [{"type_id": "explore", "type_name": "最新"}]
        for t in tags:
            cs.append({"type_id": "tag:" + t, "type_name": t})
        self._classes = cs
        return cs

    # ---------- 网络（自带会话，不依赖宿主 fetch） ----------
    def _new_session(self):
        """每个会话独立 cookie 罐子。播放取链必须一集一会话，否则撞 2 集上限。"""
        try:
            import requests
            return ("requests", requests.Session())
        except Exception:
            import urllib.request, http.cookiejar
            cj = http.cookiejar.CookieJar()
            op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
            return ("urllib", op)

    def _sess_get(self, sess, url, headers=None, timeout=None):
        kind, s = sess
        h = dict(self.headers)
        if headers:
            h.update(headers)
        t = timeout or TIMEOUT
        try:
            if kind == "requests":
                r = s.get(url, headers=h, timeout=t, allow_redirects=True)
                return r.status_code, r.text or ""
            req = urllib.request.Request(url, headers=h)
            r = s.open(req, timeout=t)
            return getattr(r, "status", 200), r.read().decode("utf-8", "ignore")
        except Exception as e:
            code = getattr(e, "code", 0)
            body = ""
            try:
                body = e.read().decode("utf-8", "ignore")
            except Exception:
                pass
            if not code:
                self.log({"get": type(e).__name__, "url": url[:80]})
            return code, body

    def _sess_post_json(self, sess, url, payload, headers=None, timeout=None):
        kind, s = sess
        h = dict(self.headers)
        h["Content-Type"] = "application/json"
        if headers:
            h.update(headers)
        body = json.dumps(payload).encode("utf-8")
        t = timeout or TIMEOUT
        try:
            if kind == "requests":
                r = s.post(url, data=body, headers=h, timeout=t)
                return r.status_code, r.text or ""
            import urllib.request, urllib.error
            req = urllib.request.Request(url, data=body, headers=h, method="POST")
            r = s.open(req, timeout=t)
            return getattr(r, "status", 200), r.read().decode("utf-8", "ignore")
        except Exception as e:
            code = getattr(e, "code", 0)
            txt = ""
            try:
                txt = e.read().decode("utf-8", "ignore")
            except Exception:
                pass
            if not code:
                self.log({"post": type(e).__name__})
            return code, txt

    def _cookie_header(self, sess):
        kind, s = sess
        try:
            if kind == "requests":
                return "; ".join("%s=%s" % (k, v) for k, v in s.cookies.get_dict().items())
            cj = None
            for h in s.handlers:
                if hasattr(h, "cookiejar"):
                    cj = h.cookiejar
                    break
            if cj is None:
                return ""
            return "; ".join("%s=%s" % (c.name, c.value) for c in cj)
        except Exception:
            return ""

    def _get(self, url, headers=None):
        sess = self._new_session()
        st, txt = self._sess_get(sess, url, headers=headers)
        if st != 200:
            self.log({"get_fail": st, "url": url[:90]})
            return ""
        return txt or ""

    # ---------- 解析 ----------
    @staticmethod
    def _pager(html):
        """返回 (当前页, 总页, 总条数或 None)。分页盒：<span>1 / 80</span>"""
        if not html:
            return 0, 0, None
        cur = total = 0
        m = re.search(r'<div class="pager">(.*?)</div>', html, re.S)
        scope = m.group(1) if m else html
        mp = re.search(r'<span>\s*(\d+)\s*/\s*(\d+)\s*</span>', scope)
        if mp:
            cur, total = int(mp.group(1)), int(mp.group(2))
        tot = None
        mr = re.search(r'result-line">[^<]*?共\s*<b>\s*(\d+)\s*</b>', html, re.S)
        if mr:
            tot = int(mr.group(1))
        return cur, total, tot

    def _parse_cards(self, html):
        vods = []
        if not html:
            return vods
        for m in re.finditer(
                r'<a\s+class="card"\s+href="/drama/([A-Za-z0-9_\-]+)"([^>]*)>(.*?)</a>',
                html, re.S):
            slug, attrs, inner = m.group(1), m.group(2), m.group(3)
            mt = re.search(r'title="([^"]*)"', attrs)
            title = (mt.group(1).strip() if mt else "")
            if not title:
                mt = re.search(r'class="card-title">\s*([^<]+?)\s*<', inner)
                title = mt.group(1).strip() if mt else slug
            mp = re.search(r'<img[^>]+src="([^"]+)"', inner)
            pic = mp.group(1) if mp else ""
            me = re.search(r'class="card-eps">\s*([^<]*?)\s*<', inner)
            eps = me.group(1).strip() if me else ""
            mb = re.search(r'class="card-brief">\s*([^<]*?)\s*<', inner)
            brief = mb.group(1).strip() if mb else ""
            vods.append({
                "vod_id": slug,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": eps,
                "vod_content": brief,
            })
        # 同 id 只留一次（搜索页同一条会渲染多个指向同一 id 的锚点）
        seen, out = set(), []
        for v in vods:
            if v["vod_id"] in seen:
                continue
            seen.add(v["vod_id"])
            out.append(v)
        return out

    # ---------- 首页 ----------
    def homeContent(self, filter):
        return {"class": self._build_classes(), "filters": {}}

    def getHomeContent(self, filter):
        return self.homeContent(filter)

    def homeVideoContent(self):
        html = self._get(self.host + "/explore?page=1")
        # 顺手用真实页面刷新标签，站点改标签也不受影响
        try:
            chips = re.findall(r'<a class="chip[^"]*" href="/tag/([^"]+)">([^<]+)</a>', html)
            tags = []
            for enc, name in chips:
                nm = name.strip()
                if nm and nm not in tags:
                    tags.append(nm)
            if tags and tags != self._tags:
                self._tags = tags
                self._build_classes()
        except Exception:
            pass
        return {"list": self._parse_cards(html)}

    def getHomeVideoContent(self):
        return self.homeVideoContent()

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        tid = str(tid or "explore")

        if tid.startswith("tag:"):
            tag = tid[4:]
            url = "%s/tag/%s?page=%d" % (self.host, quote(tag), page)
        else:
            url = "%s/explore?page=%d" % (self.host, page)

        html = self._get(url)
        vods = self._parse_cards(html)
        cur, total_pages, total_items = self._pager(html)

        if total_pages <= 0:
            # 分页盒缺失时的保守判断：有满页就允许下一页
            total_pages = page + 1 if len(vods) >= 30 else page
        # 越界页：站点仍渲染 81/80，按总页收敛
        if page > total_pages:
            vods = []
        pagecount = max(total_pages, 1)
        if total_items is not None:
            total = total_items
        else:
            total = pagecount * 30 if pagecount else len(vods)
        return {
            "list": vods,
            "page": page,
            "pagecount": pagecount,
            "limit": len(vods) or 30,
            "total": total,
        }

    def getCategoryContent(self, tid, pg, filter, extend):
        return self.categoryContent(tid, pg, filter, extend)

    # ---------- 详情 ----------
    @staticmethod
    def _norm_ids(ids):
        if ids is None:
            return ""
        if isinstance(ids, (list, tuple)):
            if not ids:
                return ""
            ids = ids[0]
        if isinstance(ids, bytes):
            ids = ids.decode("utf-8", errors="ignore")
        return str(ids).strip()

    def detailContent(self, ids):
        vid = self._norm_ids(ids)
        if not vid:
            return {"list": []}
        slug = vid.split("|")[0]
        html = self._get(self.host + "/drama/" + slug)
        if not html:
            return self._skeleton(vid)

        name = ""
        m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
        if m:
            name = re.sub(r'<[^>]+>', '', m.group(1)).strip()
        if not name:
            m = re.search(r'<meta property="og:title" content="([^"]*)"', html)
            if m:
                name = re.sub(r'\s*-.*$', '', m.group(1)).strip()
        pic = ""
        m = re.search(r'<meta property="og:image" content="([^"]*)"', html)
        if m:
            pic = m.group(1)
        desc = ""
        m = re.search(r'<meta name="description" content="([^"]*)"', html)
        if m:
            desc = m.group(1)
        did = ""
        m = re.search(r'data-drama-id="(\d+)"', html)
        if m:
            did = m.group(1)

        # 集号：优先选集区按钮；退路是 player-data 里的 seq 列表
        seqs = sorted({int(x) for x in re.findall(r'data-seq="(\d+)"', html)})
        if not seqs:
            m = re.search(r'<script id="player-data"[^>]*>(.*?)</script>', html, re.S)
            if m:
                try:
                    arr = json.loads(m.group(1).strip())
                    seqs = sorted({int(o.get("seq")) for o in arr
                                   if isinstance(o, dict) and str(o.get("seq", "")).isdigit()})
                except Exception:
                    seqs = []
        if not seqs or not did:
            return self._skeleton(vid, name, pic, desc)

        parts = ["第%d集$%s|%s|%d" % (i, slug, did, sq) for i, sq in enumerate(seqs, 1)]
        return {"list": [{
            "vod_id": vid,
            "vod_name": name or "未知标题",
            "vod_pic": pic or "",
            "vod_remarks": (desc[:30] if desc else ""),
            "vod_content": desc or "",
            "vod_play_from": "默认",
            "vod_play_url": "默认$" + "#".join(parts),
        }]}

    def _skeleton(self, vid, name="", pic="", desc=""):
        pid = str(vid).split("|")[0]
        return {"list": [{
            "vod_id": vid, "vod_name": name or "未知标题", "vod_pic": pic or "",
            "vod_remarks": "", "vod_content": desc or "",
            "vod_play_from": "默认", "vod_play_url": "默认$第1集$" + pid,
        }]}

    def getDetailContent(self, ids):
        return self.detailContent(ids)

    # ---------- 搜索（站内单页，但结果总数是真的） ----------
    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 30, "total": 0}
        html = self._get("%s/search?q=%s" % (self.host, quote(kw)))
        vods = self._parse_cards(html)
        _cur, _tp, tot = self._pager(html)
        return {"list": vods, "page": 1, "pagecount": 1,
                "limit": len(vods) or 30, "total": tot if tot is not None else len(vods)}

    def searchContentPage(self, key, quick, pg="1"):
        return self.searchContent(key, quick, pg)

    def getSearchContent(self, key, quick, pg="1"):
        return self.searchContent(key, quick, pg)

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        if "$" in raw:
            raw = raw.rsplit("$", 1)[-1]
        hdr = {"User-Agent": UA}

        if raw.startswith("http"):
            return {"parse": 0, "url": raw, "header": hdr}

        parts = raw.split("|")
        if len(parts) >= 3:
            slug, did, seq = parts[0], parts[1], parts[2]
        elif len(parts) == 2:
            slug, did, seq = "", parts[0], parts[1]
        else:
            return {"parse": 1, "url": self.host + "/drama/" + raw, "header": hdr}

        res = self._resolve(did, seq, slug)
        if res.get("url"):
            return {"parse": 0, "url": res["url"], "header": res.get("header") or hdr}
        return {"parse": 1, "url": self.host + "/drama/" + (slug or str(did)), "header": hdr}

    def _resolve(self, did, seq, slug=""):
        """取一集的可用播放地址。优先返回免鉴权的公开 CDN 列表。"""
        for attempt in (1, 2):
            # 每集开全新会话：匿名限 2 集是按会话算的，换会话即重置
            sess = self._new_session()
            payload = {"drama_id": int(did), "seq": int(seq), "view": uuid.uuid4().hex}
            ref = {"Referer": self.host + "/drama/" + (slug or str(did))}
            st, txt = self._sess_post_json(sess, self.host + "/api/play", payload, headers=ref)
            try:
                d = json.loads(txt or "{}")
            except Exception:
                d = {}

            if not d.get("ok"):
                err = str(d.get("error") or "")
                self.log({"play_fail": st, "err": err[:60]})
                # anonymous_limit / 会话异常：换个新会话再来一次
                if attempt == 1 and (err == "anonymous_limit" or st == 403):
                    continue
                return {}

            src = str(d.get("src") or "").strip()
            if not src:
                return {}
            if not src.startswith("http"):
                src = self.host + "/" + src.lstrip("/")

            st2, body = self._sess_get(sess, src)
            if st2 == 200:
                pub = self._derive_public(body)
                if pub:
                    pst, ptxt = self._sess_get(self._new_session(), pub)
                    if pst == 200 and "#EXTM3U" in (ptxt or ""):
                        return {"url": pub, "header": {"User-Agent": UA}}
                # 公开目录推不出来：退回带 cookie 的原地址
                ck = self._cookie_header(sess)
                h = {"User-Agent": UA}
                if ck:
                    h["Cookie"] = ck
                    h["Referer"] = self.host + "/"
                return {"url": src, "header": h}
            # 列表取不到，也只能把原地址交出去
            ck = self._cookie_header(sess)
            h = {"User-Agent": UA}
            if ck:
                h["Cookie"] = ck
            return {"url": src, "header": h}
        return {}

    @staticmethod
    def _derive_public(playlist_text):
        """从绝对分片地址反推公开 CDN 目录 → /m/<id>/playlist.m3u8"""
        for line in (playlist_text or "").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r'(https?://[^/]+)/(.+)/[^/]+\.(?:ts|m4s|mp4|aac|m4a)(?:\?.*)?$', line)
            if m:
                return "%s/%s/playlist.m3u8" % (m.group(1), m.group(2))
        return ""

    def getPlayerContent(self, flag, id, vipFlags):
        return self.playerContent(flag, id, vipFlags)

    def localProxy(self, param):
        return None
