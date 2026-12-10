#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import re
import json
import ssl
import base64
import threading
import time
import urllib.parse
from urllib.parse import urlparse, urlencode, urlsplit, urlunsplit

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object
    _HAS_BASE = False
else:
    _HAS_BASE = True


ROOT = "https://ts7v.yjyrdzu2p1.pro:8869"   # 入口根域（仅用于解析动态子域）
API = "/v2m"                                # API baseurl
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

_SESSION = None
_SESSION_LOCK = threading.Lock()


def _get_session():
    global _SESSION
    if _SESSION is not None:
        return _SESSION
    with _SESSION_LOCK:
        if _SESSION is None:
            import requests as _rq
            from requests.adapters import HTTPAdapter
            s = _rq.Session()
            ad = HTTPAdapter(pool_connections=20, pool_maxsize=20,
                             max_retries=0)
            s.mount("https://", ad)
            s.mount("http://", ad)
            _SESSION = s
    return _SESSION


PIC_DEKEY = 0x88           # 站点 XOR 密钥（common.js 里写作 "0x88"）
PIC_W = 300                # 缩略图宽（0 = 不缩放）
PIC_H = 169                # 缩略图高
PIC_Q = 62                 # JPEG 质量
PIC_CACHE_MAX = 400        # 内存缓存条数
PIC_WORKERS = 10           # 封面并发线程数（实测 10 最优，过高被图片域限速）
PIC_TIMEOUT = 4            # ★ 单张封面超时(秒)：不能用通用 25s，否则一张慢图
                           #   占住线程池把整页拖到十几秒
PIC_RETRY = 1              # ★ 失败重试次数（换连接重来，慢图常能救回）

# ★ 播放预热（v1.5）：首连冷启动是「点一下黑屏、再点就好」的主因。
#   只对【无签名直链】做轻量预连接（Range 0-0 + 短超时），目的：
#   ① 热 DNS（OS 级缓存与播放器共享）→ 播放器首连少一次解析耗时；
#   ② 首连即失败的直链直接排到次位，避免把坏首地址交给壳导致黑屏。
#   带 t= 签名的 sl 不探测——探测会消耗极短的签名时效窗口，反而更黑。
PLAY_WARM = True
PLAY_WARM_TIMEOUT = 3.0

# ★ 播放结果短缓存（v1.6）：同一 vid 在 TTL 内重复点开直接返回上次地址，
#   让「首点超时黑屏 → 再点就能看」的第二次成为瞬时命中。
#   TTL 取 90s：短于多数站点签名窗口，避免用到过期签名。
PLAY_CACHE_TTL = 90
PLAY_CACHE_MAX = 30

PLAY_HOSTS = ["mc.cxdyfgs.com:15610"]
DEAD_PLAY_HOSTS = (
    "t1.jlyuan1.com",      # TLS 直接断开
    "c1.laiyaby.com",      # DNS 已指 127.0.0.1
    "ix.yehi.live",        # 403 防盗链
    "23.226.188.186",      # 旧源，连接失败
)

_pic_cache = {}
_pic_lock = threading.Lock()


def _unxor(data):
    """逐字节 XOR 0x88 → 真 JPEG 字节流。"""
    try:
        return bytes(b ^ PIC_DEKEY for b in data)
    except Exception:
        return b""


def _sniff_mime(data):
    """
    按魔数判断真实图片格式。
    ★ 修复（v1.4）：站点并非只发 JPEG —— 实测 AI换脸分类有 11 张 PNG，
      旧代码只认 ffd8（JPEG），这些 PNG 全部被判为"解密失败"而丢弃，
      表现就是"AI换脸好多图片不显示"。
    """
    if data[:2] == b"\xff\xd8":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] == b"\x00\x00\x01\x00":
        return "image/x-icon"
    return ""


def _to_data_uri(img_bytes):
    """
    图片字节 → data URI。
    统一用 PIL 重编码为 JPEG 小图（PNG/GIF/WEBP 都能被 PIL 打开并转换），
    PIL 不可用时退回原字节并【按真实格式给 MIME】，避免 MIME 与实际不符。
    """
    mime = _sniff_mime(img_bytes) or "image/jpeg"
    raw = img_bytes
    if PIC_W:
        try:
            from PIL import Image
            import io as _io
            im = Image.open(_io.BytesIO(img_bytes))
            im = im.convert("RGB").resize((PIC_W, PIC_H), Image.LANCZOS)
            buf = _io.BytesIO()
            im.save(buf, "JPEG", quality=PIC_Q, optimize=True)
            raw = buf.getvalue()
            mime = "image/jpeg"      # 已重编码为 JPEG，MIME 随之更新
        except Exception:
            pass
    return "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode("ascii"))


def _is_signed(url):
    """粗略判断是否带短时效签名（t= / sign= / token / exp），这类不预热。"""
    if not url:
        return False
    u = url.lower()
    return ("t=" in u) and (("sign" in u) or ("token" in u) or ("exp" in u))


def _clean(s):
    if not s:
        return ""
    return re.sub(r"\s+", " ", str(s)).strip()


class Spider(_BaseSpider):

    def getName(self):
        return "ts7v"

    def init(self, extend=""):
        # ★ v1.6：动态子域缓存 + 锁。_cached_host 一旦解析成功长期复用，
        #   避免「点卡片直接播放」时还要现场解析 host 而超时黑屏。
        self._cached_host = ""
        self._host_lock = threading.Lock()
        self._play_cache = {}                 # vid -> (ts, ret)
        self._play_lock = threading.Lock()
        self.header = {
            "User-Agent": UA,
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": ROOT + "/",
        }
        self._lock = threading.Lock()
        # ★ 开机预热：App 启动/首次进首页时就把动态子域解析好并放入连接池，
        #   这样之后每一次播放都能直接命中缓存 host，首点即播。
        try:
            self._resolve_host()
        except Exception:
            pass

    # ---------- 自带 HTTP：requests 优先，urllib 兜底，关证书，跟随重定向 ----------
    def _http(self, url, method="GET", data=None, headers=None, timeout=25):
        hd = dict(self.header)
        if headers:
            hd.update(headers)
        # 优先 requests（真实壳与沙箱通常可用）
        try:
            import requests as _rq
            # ★ 复用全局 Session（v1.3 提速核心）
            #   直接 requests.get/post 会【每次新建 TCP+TLS 连接】：实测拉图
            #   耗时与张数无关（20张5.07s / 60张5.11s）、与图片大小也无关
            #   （160x90 与 300x169 都是 5.0s）—— 说明 5 秒全是握手开销，
            #   60 张图 = 60 次 TLS 握手。改用共享连接池后只需少量握手。
            s = _get_session()
            if method.upper() == "POST":
                r = s.post(url, data=data or {}, headers=hd, timeout=timeout,
                           verify=False, allow_redirects=True)
            else:
                r = s.get(url, headers=hd, timeout=timeout, verify=False,
                          allow_redirects=True)
            return r.status_code, r.content, r.url
        except Exception:
            pass
        # urllib 兜底（标准库必有）
        try:
            import urllib.request
            if method.upper() == "POST":
                body = urlencode(data or {}).encode("utf-8")
                req = urllib.request.Request(url, data=body, headers=hd)
            else:
                req = urllib.request.Request(url, headers=hd)
            with urllib.request.urlopen(req, timeout=timeout,
                                        context=_SSL_CTX) as resp:
                return resp.status, resp.read(), resp.geturl()
        except Exception:
            return 0, b"", url

    # ---------- 解析动态子域：GET 根域跟随重定向拿最终 netloc ----------
    #  ★ v1.6：结果做【单例缓存】。此前每次 host 为空都要现场请求一次根域
    #    （数十 ms~数秒），而「点卡片直接播放」路径下壳给 playerContent 的
    #    超时极短，这次解析没回来就判失败 → 首点黑屏、再点（host 已缓存）刚好。
    #    现在解析一次后长期复用，只有当请求真失败时才重新解析。
    #  ★ v1.6.1 真凶修复：旧代码把校验写成 `"yjyrdzu2p1" in net`，
    #    但实测根域会重定向到一个【随机前缀】的新子域（例如
    #    ts7v.yjyrdzu2p1.pro → ft4h.yhizl3php1.pro），新子域根本不含
    #    "yjyrdzu2p1"，于是校验失败、退回硬编码入口域 ts7v.yjyrdzu2p1.pro。
    #    而入口域是会过期/被回收的，首发请求打到它 → 慢/失败 → 首点黑屏；
    #    再点时 _api 已刷新过一次 host、拿到了能用的新子域 → 就播了。
    #    修法：不再写死关键字，凡是从根域重定向出来的合法主机一律采纳。
    _HOST_RE = re.compile(r"^[A-Za-z0-9._-]+(:\d+)?$")
    _BAD_HOSTS = ("yjyrdzu2p1.pro", )   # 仅当它是“入口域本身”时才不优选

    def _resolve_host(self):
        with self._host_lock:
            if self._cached_host:
                return self._cached_host
        st, body, final = self._http(ROOT + "/", "GET")
        net = ""
        if final:
            n = urlparse(final).netloc
            # ★ 宽松校验：只要是形如 host[:port] 的合法 netloc 就采纳，
            #   不再要求包含某个写死的关键字。
            if n and self._HOST_RE.match(n):
                net = n
        if not net:
            net = urlparse(ROOT).netloc
        with self._host_lock:
            self._cached_host = net
        return net

    def _refresh_host(self):
        """强制丢弃缓存并重新解析（仅在请求确实失败时调用）。"""
        with self._host_lock:
            self._cached_host = ""
        return self._resolve_host()

    # ---------- API 封装：带 host 重试 ----------
    def _api(self, api, data=None):
        last = None
        tried = set()
        for attempt in range(4):
            host = self._resolve_host()
            # ★ v1.6.1：重试时必须真正换到别的域，否则重复打同一个失效域
            if host in tried and attempt < 3:
                host = self._refresh_host()
            tried.add(host)
            url = "https://%s%s%s" % (host, API, api)
            st, body, _ = self._http(
                url, "POST", data,
                {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
            if st == 200 and body:
                try:
                    return json.loads(body.decode("utf-8", "ignore"))
                except Exception:
                    last = None
            # 失败（含被中转/子域失效）→ 强制刷新 host 重试
            self._refresh_host()
        return last

    # ---------- 封面：解密后转 data URI（修复1） ----------
    def _pic(self, v):
        """
        ★ 根治方案（v2.0）：改为 TVBox 本地代理模式（对齐正常源 DramaRush 的做法）。

        旧实现的问题：在 homeContent 里【同步】下载 60 张密文 + XOR 解密 +
        PIL 转码 + base64 内联，全部压在壳的单线程脚本引擎上 → 进首页/翻页
        卡死甚至死机。

        新实现：这里【只拼一个本地代理 URL，零网络请求、零转码】：
            http://127.0.0.1:9978/proxy?do=py&url=<原图地址(已编码)>
        壳渲染列表时自己异步请求该 URL，进程内回调 localProxy()，
        由 localProxy 完成「拉密文 → XOR 解密 → PIL 压缩 → 返回 JPEG 字节」。
        重活被壳按需、异步地分摊，不再阻塞首页。
        """
        enc = _clean(v.get("encryptUrl")) or _clean(v.get("url"))
        if not enc:
            return ""
        try:
            proxy = self.getProxyUrl()
        except Exception:
            proxy = ""
        if not proxy:
            proxy = "http://127.0.0.1:9978/proxy"
        # 铁律：壳的 getProxyUrl() 已含 do=py 路由，只能追加 & 参数，不能覆盖
        if "do=" not in proxy:
            sep0 = "&" if "?" in proxy else "?"
            proxy = "%s%sdo=py" % (proxy, sep0)
        sep = "&" if "?" in proxy else "?"
        return "%s%surl=%s" % (proxy, sep, urllib.parse.quote(enc, safe=""))

    def localProxy(self, param):
        """
        TVBox 本地图片代理：拉密文 → XOR 0x88 解密 → PIL 压缩 → 返回 JPEG 字节。
        签名对齐 TVBox 协议：返回 [status, mime, bytes]。
        """
        try:
            url = ""
            if isinstance(param, dict):
                url = param.get("url") or param.get("path") or ""
            else:
                t = str(param)
                if "url=" in t:
                    url = t.split("url=", 1)[1].split("&")[0]
                elif "path=" in t:
                    url = t.split("path=", 1)[1].split("&")[0]
            url = urllib.parse.unquote(url)
            if not url:
                return [404, "text/plain", b""]

            raw = b""
            res = self._http(url, "GET", timeout=PIC_TIMEOUT)
            if res and res[0] == 200 and res[1]:
                raw = res[1]
            if not raw:
                return [404, "text/plain", b""]

            # 站点图片是 XOR 0x88 密文，先解密
            dec = _unxor(raw)
            if not (len(dec) > 8 and _sniff_mime(dec)):
                return [404, "text/plain", b""]

            # PIL 压缩；不可用/失败则回传原字节（壳仍能显示）
            try:
                from PIL import Image
                import io as _io
                im = Image.open(_io.BytesIO(dec))
                if im.mode in ("RGBA", "P", "LA"):
                    bg = Image.new("RGB", im.size, (255, 255, 255))
                    if im.mode == "P":
                        im = im.convert("RGBA")
                    bg.paste(im, mask=im.split()[-1] if im.mode == "RGBA" else None)
                    im = bg
                elif im.mode != "RGB":
                    im = im.convert("RGB")
                if max(im.size) > PIC_W:
                    im.thumbnail((PIC_W, PIC_W), Image.LANCZOS)
                buf = _io.BytesIO()
                im.save(buf, format="JPEG", quality=PIC_Q, optimize=True)
                return [200, "image/jpeg", buf.getvalue()]
            except Exception:
                mime = _sniff_mime(dec) or "image/jpeg"
                return [200, mime, dec]
        except Exception:
            return [404, "text/plain", b""]

    # ---------- 去重取前 N 条（供预热与出卡片共用，保证两者一致） ----------
    def _dedup(self, items, n):
        picked, seen = [], set()
        for v in items or []:
            vid = v.get("id")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            picked.append(v)
            if n and len(picked) >= n:
                break
        return picked

    def _warm_pics(self, items):
        # ★ v2.0 不再预热：封面改由壳按需异步走 localProxy，无需脚本预拉。
        return

    # ---------- 卡片去重收集 ----------
    def _add_card(self, v, cards, seen):
        vid = v.get("id")
        if not vid or vid in seen:
            return
        seen.add(vid)
        cards.append({
            "vod_id": str(vid),
            "vod_name": _clean(v.get("title")),
            "vod_pic": self._pic(v),
        })

    # ---------- 首页：分类树 + 列表 ----------
    def homeContent(self, filter):
        j = self._api("/home/index/a.jsn")
        classes, cards, seen = [], [], set()
        pool = []
        if j:
            for c in j.get("category", []) or []:
                cid = c.get("cid")
                name = _clean(c.get("name"))
                # ★ 跳过外链型分类（如「一键脱衣」cid=8）：link_url 指向外部
                #   APP，本身没有视频数据，点进去必然是空白页。
                if c.get("link_url"):
                    continue
                if cid and name:
                    classes.append({"type_id": str(cid), "type_name": name})
            for fld in ("today_new", "hot_list", "yuan_chuang"):
                pool.extend(j.get(fld, []) or [])
            for blk in j.get("home_list", []) or []:
                pool.extend(blk.get("videoList", []) or [])
        # ★ 先去重取满 60 条再预热 —— 旧写法预热 pool[:60] 却遍历全部 137 条
        #   去凑卡片，导致 pool[60:] 那些图没被预热、走了 _pic() 的串行拉取，
        #   首页因此多花好几秒。现在预热的就是最终要显示的这 60 条。
        picked = self._dedup(pool, 60)
        for v in picked:
            self._add_card(v, cards, seen)
        return {"class": classes, "list": cards, "filters": {}}

    def homeVideoContent(self):
        j = self._api("/home/index/a.jsn")
        cards, seen = [], set()
        pool = []
        if j:
            for fld in ("today_new", "hot_list", "yuan_chuang"):
                pool.extend(j.get(fld, []) or [])
            for blk in j.get("home_list", []) or []:
                pool.extend(blk.get("videoList", []) or [])
        picked = self._dedup(pool, 60)
        for v in picked:
            self._add_card(v, cards, seen)
        return {"list": cards}

    # ---------- 分类列表 ----------
    def categoryContent(self, tid, pg, filter, extend):
        try:
            cid = int(tid)
        except Exception:
            cid = 0
        try:
            page = int(pg)
        except Exception:
            page = 1
        j = self._api("/category", {"category_id": cid, "page": page, "favOrder": ""})
        out, pagecount, total = [], 1, 0
        if j and isinstance(j.get("data"), dict):
            d = j["data"]
            items = d.get("data") or []
            self._warm_pics(items)
            for v in items:
                out.append({
                    "vod_id": str(v.get("id")),
                    "vod_name": _clean(v.get("title")),
                    "vod_pic": self._pic(v),
                })
            pagecount = d.get("last_page", 1) or 1
            total = d.get("total", len(out)) or len(out)
        return {"list": out, "page": page, "pagecount": pagecount,
                "limit": len(out) or 20, "total": total}

    # ---------- 详情（播放地址存 vid，播放时实时取 sl） ----------
    def detailContent(self, ids):
        try:
            if isinstance(ids, str):
                ids = [ids]
            vid = str(ids[0]) if ids else ""
            if not vid:
                return {"list": []}
            j = self._api("/videoplay", {"vid": vid})
            v = (j or {}).get("video", {}) if j else {}
            pic = self._pic(v)
            title = _clean(v.get("title"))
            desc = _clean(v.get("tagNames") or v.get("remarks"))
            return {"list": [{
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_content": desc,
                "vod_play_from": "ts7v",
                "vod_play_url": "HD$%s" % vid,
            }]}
        except Exception:
            return {"list": []}

    # ---------- 播放预热（v1.5）：无签名直链轻量预连接，热 DNS + 连通校验 ----------
    def _warm_url(self, url):
        """
        对【无签名直链】做一次轻量预连接，仅用于热 DNS + 连通校验。
        返回 True 表示该直链首连可达（让播放器少一次解析/握手）；
        返回 False 表示首连即失败（将被排到次位兜底，而不是直接交给壳黑屏）。
        带 t= 签名的 sl 不探测——探测会消耗极短的签名时效窗口，反而更黑。
        """
        if not url or _is_signed(url):
            return True  # 签名地址：不探测，直接视为可用
        try:
            st, _, _ = self._http(url, "GET", timeout=PLAY_WARM_TIMEOUT,
                                  headers={"Range": "bytes=0-0",
                                           "User-Agent": UA})
            # 206/200/416 都算“首连可达”；4xx/5xx/超时算失败
            if st in (200, 206, 416, 301, 302, 307, 308):
                return True
        except Exception:
            return False
        return False

    # ---------- 播放：实时取 sl，死 CDN 改写（修复2） ----------
    #  ★ 为什么不做探测：sl 的 t= 就是【签发时间】，时效窗口很短。
    #    若在这里先发一次探测请求（死域要 3.3s 才超时），等壳真正拉流时
    #    签名可能已失效，表现就是"点了没反应/很多播不了"。
    #    故这里只做纯字符串替换，立即返回；换域后签名依然有效。
    #  ★ 地址顺序：实测许多壳拿到首地址失败后【不会自动重试次地址】，
    #    所以把可用率最高的 self_cdn_path（无签名直链）放首位。
    def playerContent(self, flag, id, vipFlags):
        try:
            vid = str(id)
            if "$" in vid:
                vid = vid.split("$", 1)[1]
            if not vid.isdigit():
                return {"parse": 0, "playUrl": "", "url": ""}

            # ★ v1.6 关键修复：「点卡片直接播放」时壳给的 playerContent
            #   超时极短，而这里要实时请求 /videoplay 拿签名。若同一 vid 在
            #   短时间内被再次点开（用户手动重点的第二次），直接命中缓存
            #   瞬时返回 —— 这正是「再点就能看」在代码侧可复用的窗口。
            now = time.time()
            with self._play_lock:
                hit = self._play_cache.get(vid)
                if hit and now - hit[0] < PLAY_CACHE_TTL:
                    return hit[1]

            j = self._api("/videoplay", {"vid": vid})
            v = (j or {}).get("video", {}) if j else {}
            sl = _clean(v.get("sl"))
            scp = _clean(v.get("self_cdn_path"))
            cands = []
            if scp:
                cands.append(scp)                 # ① 首选：无签名直链，最稳
            if sl:
                p = urlsplit(sl)
                dead = any(p.netloc.startswith(d) for d in DEAD_PLAY_HOSTS)
                if dead:
                    for h in PLAY_HOSTS:          # ② 死域 → 换域，path/sign/t 保留
                        cands.append(urlunsplit((p.scheme or "https", h, p.path,
                                                 p.query, "")))
                else:
                    cands.append(sl)              # ③ 原域存活 → 原样
            uniq = []
            for u in cands:
                if u and u not in uniq:
                    uniq.append(u)
            if not uniq:
                return {"parse": 0, "playUrl": "", "url": ""}

            # ★ 播放预热（v1.5）：只对无签名直链做轻量预连接（热 DNS + 连通
            #   校验），把【首连即通】的直链排到最前；带签名的 sl 不探测、不挪位。
            if PLAY_WARM:
                healthy, rest = [], []
                for u in uniq:
                    if self._warm_url(u):
                        healthy.append(u)
                    else:
                        rest.append(u)            # 首连失败：仍保留作兜底，仅后置
                if healthy:
                    uniq = healthy + rest

            # ★ v1.7 关键修复（OK 系壳 / Failure from system 的真正病根）：
            #   1) 不再返回 "header" 键。OK 系壳会把带 header 的结果判为
            #      「需要交给外部播放器」，从而 startActivityForResult 拉起
            #      外部应用 —— Android 高版本拒绝后台启动 Activity，表现就是
            #      「Failure from system」弹框 + 黑屏。去掉它即走原生内部播放。
            #   2) 只返回【单个】最可靠地址。OK 系虽支持 # 多地址，但一旦
            #      首个地址是换域改写的死链，其兜底逻辑会再次触发外部调起。
            #      单地址最兼容，且把可用率最高的 self_cdn_path 放首位。
            best = uniq[0]
            ret = {"parse": 0, "playUrl": "", "url": best}
            with self._play_lock:
                if len(self._play_cache) > PLAY_CACHE_MAX:
                    self._play_cache.clear()
                self._play_cache[vid] = (now, ret)
            return ret
        except Exception:
            return {"parse": 0, "playUrl": "", "url": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        kw = _clean(key)
        if not kw:
            return {"list": []}
        try:
            page = int(pg)
        except Exception:
            page = 1
        j = self._api("/home/search", {"keyword": kw, "page": page})
        out, seen = [], set()
        if j:
            items = j.get("data") or []
            if isinstance(items, dict):
                items = items.get("data") or []
            self._warm_pics(items)
            for v in items:
                vid = v.get("id")
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                out.append({
                    "vod_id": str(vid),
                    "vod_name": _clean(v.get("title")),
                    "vod_pic": self._pic(v),
                })
        return {"list": out}


_spider = None
_spider_lock = threading.Lock()


def _get_spider():
    global _spider
    if _spider is None:
        with _spider_lock:
            if _spider is None:
                _spider = Spider()
                _spider.init("")
    return _spider


def getName():
    return _get_spider().getName()


def init(extend=""):
    return _get_spider().init(extend)


def homeContent(filter):
    return _get_spider().homeContent(filter)


def homeVideoContent():
    return _get_spider().homeVideoContent()


def categoryContent(tid, pg, filter, extend):
    return _get_spider().categoryContent(tid, pg, filter, extend)


def detailContent(ids):
    return _get_spider().detailContent(ids)


def playerContent(flag, id, vipFlags):
    return _get_spider().playerContent(flag, id, vipFlags)


def searchContent(key, quick, pg="1"):
    return _get_spider().searchContent(key, quick, pg)


def localProxy(param):
    """★ TVBox 本地代理入口（模块级，壳按此名回调）。"""
    return _get_spider().localProxy(param)


def isVideoFormat(url):
    return bool(url and any(x in url for x in (".m3u8", ".mp4", ".ts")))


def manualVideoCheck():
    return False


def destroy():
    pass


if __name__ == "__main__":
    import time
    s = _get_spider()
    t0 = time.time()

    print("=== homeContent ===")
    hc = s.homeContent(True)
    print("分类数:", len(hc.get("class") or []), " 首页卡片:", len(hc.get("list") or []))
    for c in (hc.get("class") or [])[:15]:
        print("   %-6s %s" % (c["type_id"], c["type_name"]))

    if hc.get("list"):
        print("\n首页样例:")
        for v in hc["list"][:3]:
            print("   %s | 封面:%s" % (v["vod_name"][:30], (v["vod_pic"][:50] or "(无)")))

    print("\n=== categoryContent ===")
    if hc.get("class"):
        cid = hc["class"][0]["type_id"]
        r = s.categoryContent(cid, "1", True, {})
        print("   cid=%s -> %d 条, pagecount=%s" % (cid, len(r["list"]), r.get("pagecount")))

    print("\n=== detailContent + playerContent ===")
    if hc.get("list"):
        vid = hc["list"][0]["vod_id"]
        d = s.detailContent([vid])
        if d["list"]:
            v = d["list"][0]
            pc = s.playerContent("", v["vod_play_url"], [])
            print("   标题:", v["vod_name"][:30])
            print("   封面:", (v["vod_pic"][:50] or "(无)"))
            print("   播放vid:", v["vod_play_url"].split("$", 1)[1])
            print("   playerContent 返回 url:", (pc.get("url") or "")[:70])
            print("   parse:", pc.get("parse"))

    print("\n=== searchContent(巨乳) ===")
    sr = s.searchContent("巨乳", False, "1")
    print("   搜索结果:", len(sr.get("list") or []), "条")

    print("\n耗时 %.1fs" % (time.time() - t0))
