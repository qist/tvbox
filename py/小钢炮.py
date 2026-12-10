#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================
# TVBox Python 爬虫 · 小钢炮(xgh63k) v1.0.0
# 兼容: TVBox / 影视仓 / FongMi / WebHomeTV(默影视) / PeekPro
# 零第三方依赖: PoW 求解 / XOR 解密 / HLS 代理重写 均为纯 Python 标准库
# ============================================================
# 【站点结构】
#   站点: https://xgh.xgh63k.com:52000  （Vue3 SPA + 独立 API）
#   API : 同域 /api/v2/home/public/...  （公开接口，无需登录）
#   Cookie 由 API 网关持有，非浏览器环境直接在站点根提供
# ============================================================
# 【反爬三道关】
#   1) PoW 挑战: 首页常返回"正在验证浏览器…"页，内含加密配置数组
#      - 数组 = base64(配置JSON) XOR key，格式 ["<b64>","<key>"]
#      - token = base64url(JSON).签名，取第一段 base64url 解码得 seed
#      - 求最小 n 使 fnv1a(seed + "|" + n) 前 difficulty 位为 0
#      - 表单 POST __viewChallenge={token,proof,meta,path,key} 到 /home
#      - 成功后网关下发 vv_challenge cookie，后续请求带 cookie 即可
#   2) 响应加密: {"code":200,"data":"<b64url>","key":"<32位>"}
#      → data 做 base64url 解码，再与 key 逐字节 XOR，即明文 JSON
#   3) 播放鉴权: /api/v2/home/user/video/play/url 需 accessToken
#      → 游客指纹登录 /api-user/v2/login/fingerprint 自动获取
# ============================================================
# 【播放链路】(2026-11-30 修复)
#   play/url 返回 masterUrl(_play?cdnId=0&variant=master)
#   ⚠ 站点已不再接受 cdnId=0：清单必须带真实线路 id（/api/v2/home/public/cdn/index）
#     并从站点配置 videoUrlCdns(/api/v2/home/public/aed/site/channel) 的域名取，
#     主域取清单一律返回 {"code":50,"message":"数据不存在"}
#   → 本源自动取线路 id + CDN 域名组合重试，取到清单后整体交给 localProxy
#   → 子清单里分片是 CDN 绝对地址，KEY 是相对地址且带 AES-128
#   → 本源把清单改写为绝对地址，KEY/分片由内嵌 HTTP 服务转发并补鉴权头
# ============================================================
import sys
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

import json
import base64
import time
import re
import ssl
import socket
import urllib.request
import urllib.parse
import http.cookiejar
import threading
from collections import OrderedDict

# ---------------- 配置 ----------------
HOST = "https://xgh.xgh63k.com:52000"
SITE = HOST
CHANNEL = "llrsdh"                    # 站点渠道编码（首页 _CHANNEL_DATA）
# 封面/图标的 CDN 前缀（.enc 文件加 .js 后缀可拿到明文图片）
IMG_BASE = "https://nsdt.xn--54qp12amjan80d.cn/bucket-01"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36")
PAGE_SIZE = 20
TIMEOUT = 20

try:
    _SSL_CTX = ssl.create_default_context()
    _SSL_CTX.check_hostname = False
    _SSL_CTX.verify_mode = ssl.CERT_NONE
except Exception:
    _SSL_CTX = None


def _open(req, timeout=TIMEOUT, opener=None):
    kwargs = {"timeout": timeout}
    if opener is not None:
        # OpenerDirector.open 不接受 context，HTTPSHandler 已带 ssl 上下文
        return opener.open(req, **kwargs)
    if _SSL_CTX is not None:
        kwargs["context"] = _SSL_CTX
    return urllib.request.urlopen(req, **kwargs)


# ============================================================
# 纯 Python 工具
# ============================================================
def _fnv1a(s):
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return "%08x" % h


def _b64d(s):
    s = s.replace("-", "+").replace("_", "/")
    s += "=" * (-len(s) % 4)
    return base64.b64decode(s)


def _xor_decrypt(data_b64, key):
    raw = _b64d(data_b64)
    kb = key.encode("utf-8")
    if not kb:
        return raw
    return bytes(raw[i] ^ kb[i % len(kb)] for i in range(len(raw)))


def _fix_pic(p):
    """把封面转成可直接出图的地址。
    站点封面是 .enc 加密文件：加 .js 后缀（即 .enc.js）由图片 CDN 返回明文 JPEG。
    """
    p = (p or "").strip()
    if not p:
        return ""
    if p.startswith("//"):
        p = "https:" + p
    if p.startswith("/"):
        p = IMG_BASE + p
    if ".enc" in p and not p.endswith(".js"):
        p = p + ".js"
    return p



# ============================================================
# 内嵌播放代理：壳只拿一个固定 http 地址，清单/KEY/分片由本进程转发
# ============================================================
_PLAY_HTTP = {}
_PLAY_LOCK = threading.Lock()
_PLAY_SRV = {"sock": None, "port": 0}


def _play_put(token, item):
    with _PLAY_LOCK:
        _PLAY_HTTP[token] = item
        # 只保留最近 40 条
        if len(_PLAY_HTTP) > 40:
            for k in list(_PLAY_HTTP.keys())[:-40]:
                _PLAY_HTTP.pop(k, None)


def _play_get(token):
    with _PLAY_LOCK:
        return _PLAY_HTTP.get(token)


def _pick_port():
    for p in range(37910, 37990):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", p))
            s.listen(64)
            return s, p
        except Exception:
            try:
                s.close()
            except Exception:
                pass
    return None, 0


def _ensure_httpd(dns_import=None):
    """dns_import: 可选，宿主提供的 make_response 模块；没有就用内置 HTTP 头"""
    if _PLAY_SRV["sock"] is not None:
        return _PLAY_SRV["port"]
    sock, port = _pick_port()
    if not sock:
        return 0
    _PLAY_SRV["sock"] = sock
    _PLAY_SRV["port"] = port

    def loop():
        while True:
            try:
                conn, _addr = sock.accept()
            except Exception:
                time.sleep(0.2)
                continue
            try:
                threading.Thread(target=_handle, args=(conn, dns_import)).start()
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass

    threading.Thread(target=loop, daemon=True).start()
    return port


def _handle(conn, ext):
    try:
        conn.settimeout(20)
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = conn.recv(4096)
            if not chunk:
                return
            buf += chunk
            if len(buf) > 65536:
                return
        line = buf.split(b"\r\n", 1)[0].decode("latin-1")
        parts = line.split()
        if len(parts) < 2:
            return
        path = parts[1]
        path = path.split("?")[0]
        m = re.match(r"^/play/([0-9a-zA-Z_\-]+)/(.+)$", path)
        if not m:
            _send(conn, "text/plain", b"404", 404, ext)
            return
        token, sub = m.group(1), m.group(2)
        item = _play_get(token)
        if not item:
            _send(conn, "text/plain", b"expired", 404, ext)
            return

        if sub == "index.m3u8":
            body = item["m3u8"].encode()
            _send(conn, "application/vnd.apple.mpegurl", body, 200, ext)
            return
        if sub == "key":
            url = item.get("key")
            if not url:
                _send(conn, "application/octet-stream", b"", 404, ext)
                return
            data = _fetch(url, item["headers"], 16)
            _send(conn, "application/octet-stream", data, 200 if data else 502, ext)
            return
        mm = re.match(r"^seg/(\d+)$", sub)
        if mm:
            i = int(mm.group(1))
            segs = item.get("segs") or []
            if i >= len(segs):
                _send(conn, "text/plain", b"no seg", 404, ext)
                return
            data = _fetch(segs[i], item["headers"], None)
            _send(conn, "video/mp2t", data, 200 if data else 502, ext)
            return
        _send(conn, "text/plain", b"404", 404, ext)
    except Exception:
        pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _fetch(url, headers, n):
    try:
        req = urllib.request.Request(url, headers=headers or {})
        kw = {"timeout": 25}
        if url.lower().startswith("https") and _SSL_CTX is not None:
            kw["context"] = _SSL_CTX
        with urllib.request.urlopen(req, **kw) as r:
            return r.read(n) if n else r.read()
    except Exception:
        return b""


def _send(conn, ctype, body, code, ext):
    try:
        if ext is not None:
            conn.sendall(ext.make_response(body, code, ctype))
            return
    except Exception:
        pass
    reason = "OK" if code == 200 else "Error"
    head = ("HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\n"
            "Access-Control-Allow-Origin: *\r\nConnection: close\r\n\r\n"
            % (code, reason, ctype, len(body)))
    try:
        conn.sendall(head.encode() + body)
    except Exception:
        pass


def _start_httpd():
    return _ensure_httpd()


class _LruCache(object):
    def __init__(self, maxsize=128, ttl=300):
        self.maxsize = maxsize
        self.ttl = ttl
        self._d = OrderedDict()

    def get(self, key, default=None):
        it = self._d.get(key)
        if not it:
            return default
        val, ts = it
        if time.time() - ts > self.ttl:
            self._d.pop(key, None)
            return default
        self._d.move_to_end(key)
        return val

    def set(self, key, value):
        self._d[key] = (value, time.time())
        self._d.move_to_end(key)
        while len(self._d) > self.maxsize:
            self._d.popitem(last=False)


# ============================================================
# 网关客户端：PoW 过验证 + 解密响应 + 游客登录
# ============================================================
class _Client(object):

    def __init__(self, host=HOST):
        self.host = host.rstrip("/")
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj),
            urllib.request.HTTPSHandler(context=_SSL_CTX) if _SSL_CTX else urllib.request.HTTPSHandler())
        self.verified_at = 0.0
        self.access = ""
        self.refresh = ""
        self.token_exp = 0.0
        self.lock_ts = 0.0
        # 视频清单 CDN 域名 / 线路 id（站点已不接受 cdnId=0）
        self._cdn_bases = []      # videoUrlCdns
        self._cdn_ids = []        # cdn/index 的线路 id，默认线路排最前
        self._cdn_pick = None     # 最近一次成功的 (base, id) 组合
        self._cdn_ts = 0.0

    # ---------- 基础请求 ----------
    def _headers(self, extra=None, auth=False):
        h = {
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Origin": self.host,
            "Referer": self.host + "/home",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        if auth and self.access:
            h["Authorization"] = "Bearer " + self.access
        if extra:
            h.update(extra)
        return h

    def _get_text(self, path, timeout=TIMEOUT, retry=2):
        last = None
        url = path if path.startswith("http") else self.host + path
        for _ in range(retry + 1):
            try:
                req = urllib.request.Request(url, headers=self._headers())
                with _open(req, timeout, self.opener) as r:
                    return r.read().decode("utf-8", "replace")
            except Exception as e:
                last = e
                try:
                    if isinstance(e, urllib.error.HTTPError) and e.code in (404, 403):
                        time.sleep(0.8)
                except Exception:
                    pass
                time.sleep(0.8)
        raise last

    def _post_form(self, path, data, timeout=TIMEOUT, retry=2):
        body = urllib.parse.urlencode(data).encode("utf-8")
        last = None
        for _ in range(retry + 1):
            try:
                req = urllib.request.Request(
                    self.host + path, data=body, method="POST",
                    headers=self._headers({"Content-Type": "application/x-www-form-urlencoded"}))
                with _open(req, timeout, self.opener) as r:
                    return r.read().decode("utf-8", "replace")
            except Exception as e:
                last = e
                time.sleep(0.8)
        raise last

    # ---------- PoW ----------
    @staticmethod
    def _is_challenge(html):
        if not html:
            return False
        head = html[:900]
        return ("正在验证" in head) or ("_view/challenge" in html) or ("__viewChallenge" in html)

    @staticmethod
    def _solve_challenge(html):
        m = re.search(r"<script>(.*?)</script>", html, re.S)
        if not m:
            return None
        script = m.group(1)
        m2 = re.search(r'=\s*\[\s*"([A-Za-z0-9+/=\-_]+)"\s*,\s*"([^"]*)"\s*\]', script)
        if not m2:
            return None
        try:
            raw = _b64d(m2.group(1))
            key = m2.group(2)
            if not isinstance(raw, bytes):
                return None
            txt = bytes(raw[i] ^ ord(key[i % len(key)]) for i in range(len(raw))).decode("utf-8", "replace")
            arr = json.loads(txt)
            if isinstance(arr, list) and arr and isinstance(arr[0], dict):
                return arr[0]
        except Exception:
            return None
        return None

    def _do_pow(self, cfg):
        tok = cfg.get("token") or ""
        p0 = tok.split(".")[0]
        try:
            meta_obj = json.loads(_b64d(p0).decode("utf-8", "replace"))
        except Exception:
            return False
        seed = str(meta_obj.get("seed") or "")
        diff = int(meta_obj.get("difficulty") or 3)
        maxi = int(meta_obj.get("maxIterations") or 2000000)
        target = "0" * diff
        proof = None
        for i in range(min(maxi, 5000000)):
            if _fnv1a(seed + "|" + str(i))[:diff] == target:
                proof = i
                break
        if proof is None:
            return False
        meta = {
            "ua": UA,
            "lang": "zh-CN",
            "tz": "Asia/Shanghai",
            "screen": "1920x1080",
            "webdriver": False,
            "framed": False,
        }
        keyv = _fnv1a("|".join([tok, meta["ua"], meta["lang"], meta["tz"],
                                meta["screen"], str(proof)]))
        payload = json.dumps({
            "token": tok,
            "proof": proof,
            "meta": meta,
            "path": cfg.get("returnPath") or "/home",
            "key": keyv,
        }, ensure_ascii=False, separators=(",", ":"))
        ret = self._post_form(cfg.get("returnPath") or "/home", {"__viewChallenge": payload})
        return not self._is_challenge(ret)

    def ensure(self, force=False):
        if not force and self.verified_at and time.time() - self.verified_at < 1200:
            return True
        # 防并发风暴
        if time.time() - self.lock_ts < 20 and self.verified_at:
            return True
        try:
            html = self._get_text("/home")
            if not self._is_challenge(html):
                self.verified_at = time.time()
                return True
            for _ in range(2):
                cfg = self._solve_challenge(html)
                if not cfg:
                    break
                if self._do_pow(cfg):
                    self.verified_at = time.time()
                    self.lock_ts = time.time()
                    return True
                html = self._get_text("/home")
                if not self._is_challenge(html):
                    self.verified_at = time.time()
                    return True
        except Exception:
            pass
        return bool(self.verified_at)

    # ---------- 响应解密 ----------
    @staticmethod
    def _unwrap(txt):
        try:
            j = json.loads(txt)
        except Exception:
            return None
        if not isinstance(j, dict):
            return j
        d = j.get("data")
        k = j.get("key")
        if isinstance(d, str) and isinstance(k, str) and k:
            try:
                return json.loads(_xor_decrypt(d, k).decode("utf-8", "replace"))
            except Exception:
                return j
        if d is None:
            return j
        return d

    def api(self, path, query=None, method="GET", body=None, retry=2):
        self.ensure()
        url = path if path.startswith("http") else self.host + path
        if query:
            clean = {k: v for k, v in query.items() if v is not None and v != ""}
            if clean:
                url += ("&" if "?" in url else "?") + urllib.parse.urlencode(clean)
        data = None
        hdr = self._headers()
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdr["Content-Type"] = "application/json"
            method = "POST"
        last = None
        for attempt in range(retry + 1):
            try:
                req = urllib.request.Request(url, data=data, headers=hdr, method=method)
                with _open(req, timeout=TIMEOUT, opener=self.opener) as r:
                    txt = r.read().decode("utf-8", "replace")
                obj = self._unwrap(txt)
                if isinstance(obj, dict) and obj.get("code") == 403:
                    # 验证失效，重来
                    self.ensure(force=True)
                    continue
                return obj if obj is not None else {}
            except Exception as e:
                last = e
                try:
                    if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403):
                        self.ensure(force=True)
                except Exception:
                    pass
                time.sleep(0.8)
        return {"_error": str(last) if last else "request failed"}

    # ---------- 游客登录 ----------
    def login(self, force=False):
        if not force and self.access and time.time() < self.token_exp:
            return self.access
        self.ensure()
        fp = "%032x" % (int(time.time() * 1000) ^ 0x9E3779B97F4A7C15)
        r = self.api("/api-user/v2/login/fingerprint", method="POST",
                     body={"channel": CHANNEL, "fingerPrint": fp})
        if isinstance(r, dict) and r.get("accessToken"):
            self.access = r["accessToken"]
            self.refresh = r.get("refreshToken") or ""
            self.token_exp = time.time() + 1500
            return self.access
        return ""

    def user_api(self, path, query=None, method="GET", body=None, retry=1):
        for attempt in range(retry + 1):
            tk = self.login(force=(attempt > 0))
            if not tk:
                continue
            url = self.host + path
            if query:
                clean = {k: v for k, v in query.items() if v is not None and v != ""}
                if clean:
                    url += "?" + urllib.parse.urlencode(clean)
            data = None
            hdr = self._headers({"Authorization": "Bearer " + tk})
            if body is not None:
                data = json.dumps(body, ensure_ascii=False).encode("utf-8")
                hdr["Content-Type"] = "application/json"
                method = "POST"
            try:
                req = urllib.request.Request(url, data=data, headers=hdr, method=method)
                with _open(req, timeout=TIMEOUT, opener=self.opener) as r:
                    txt = r.read().decode("utf-8", "replace")
                obj = self._unwrap(txt)
                if isinstance(obj, dict) and obj.get("code") == 401:
                    self.token_exp = 0.0
                    continue
                return obj if obj is not None else {}
            except Exception:
                time.sleep(0.6)
        return {}

    # ---------- 播放清单 ----------
    def cdn_info(self, force=False):
        """拉取视频清单可用的 CDN 域名与线路 id（30 分钟缓存）"""
        if not force and self._cdn_ts and time.time() - self._cdn_ts < 1800:
            return
        bases, ids = [], []
        try:
            cfg = self.api("/api/v2/home/public/aed/site/channel", {"channel": CHANNEL})
            for u in (cfg.get("videoUrlCdns") or []) if isinstance(cfg, dict) else []:
                u = str(u or "").strip().rstrip("/")
                if u.startswith("http") and u not in bases:
                    bases.append(u)
        except Exception:
            pass
        try:
            r = self.api("/api/v2/home/public/cdn/index", {"channel": CHANNEL})
            lst = (r.get("list") or []) if isinstance(r, dict) else []
            lst = sorted(lst, key=lambda x: 0 if x.get("isDefault") else 1)
            for ln in lst:
                cid = ln.get("id")
                if cid is not None and str(cid) not in ids:
                    ids.append(str(cid))
        except Exception:
            pass
        if bases and ids:
            self._cdn_bases, self._cdn_ids = bases[:6], ids[:4]
            self._cdn_ts = time.time()

    def _manifest_urls(self, api_path):
        """站点已不接受 cdnId=0：生成 CDN 域名×线路 id 的候选清单地址，原地址兜底"""
        urls = []
        parts = urllib.parse.urlsplit(api_path)
        path = api_path
        if parts.scheme:
            path = parts.path + (("?" + parts.query) if parts.query else "")
        is_hls = "hls/m3u8/" in path or path.rstrip("/").endswith("_play") \
            or ".m3u8" in path
        need_id = is_hls and (
            not parts.scheme
            or not re.search(r"cdnId=[^&]", path)
            or bool(re.search(r"cdnId=0(&|$)", path)))
        if need_id and self._cdn_bases and self._cdn_ids:
            combos = []
            if self._cdn_pick and self._cdn_pick[0] in self._cdn_bases \
                    and self._cdn_pick[1] in self._cdn_ids:
                combos.append(self._cdn_pick)
            for b in self._cdn_bases:
                for cid in self._cdn_ids:
                    if (b, cid) not in combos:
                        combos.append((b, cid))
            for b, cid in combos[:8]:
                if "cdnId=" in path:
                    u = b + re.sub(r"cdnId=[^&]*", "cdnId=" + cid, path)
                else:
                    u = b + path + ("&" if "?" in path else "?") + "cdnId=" + cid
                if u not in urls:
                    urls.append(u)
        u0 = api_path if api_path.startswith("http") else self.host + api_path
        if u0 not in urls:
            urls.append(u0)
        return urls

    def fetch_manifest_ex(self, api_path):
        """拉取 m3u8 明文，返回 (文本, 实际成功地址)；站点要求真实 cdnId + CDN 域名"""
        self.ensure()
        self.cdn_info()
        urls = self._manifest_urls(api_path)
        for attempt in range(2):
            tk = self.login(force=(attempt > 0))
            hdr = self._headers(auth=bool(tk))
            for u in urls:
                try:
                    req = urllib.request.Request(u, headers=hdr)
                    with _open(req, timeout=TIMEOUT, opener=self.opener) as r:
                        txt = r.read().decode("utf-8", "replace")
                    if txt.lstrip().startswith("#EXTM3U"):
                        mb = re.match(r"(https?://[^/]+)", u)
                        mc = re.search(r"cdnId=([^&]+)", u)
                        if mb and mc:
                            self._cdn_pick = (mb.group(1), mc.group(1))
                        return txt, u
                except Exception:
                    pass
            if attempt == 0:
                # 缓存可能过期，强制刷新线路再试一轮
                if time.time() - self._cdn_ts > 300:
                    self.cdn_info(force=True)
                    urls = self._manifest_urls(api_path)
                time.sleep(0.5)
        return "", (urls[-1] if urls else api_path)

    def fetch_manifest(self, api_path):
        txt, _u = self.fetch_manifest_ex(api_path)
        return txt

    def absolutize_manifest_text(self, api_path):
        """返回改写后的清单文本（KEY/分片均为绝对地址），失败返回空串"""
        txt, url = self.fetch_manifest_ex(api_path)
        if not txt:
            return ""
        lines = [l for l in txt.replace("\r", "").split("\n") if l.strip()]
        if any(l.upper().startswith("#EXT-X-STREAM-INF") for l in lines):
            pairs = []
            for i, l in enumerate(lines):
                if l.upper().startswith("#EXT-X-STREAM-INF"):
                    bw = 0
                    m = re.search(r"BANDWIDTH=(\d+)", l)
                    if m:
                        bw = int(m.group(1))
                    nxt = ""
                    for k in range(i + 1, len(lines)):
                        if not lines[k].startswith("#"):
                            nxt = lines[k].strip()
                            break
                    if nxt:
                        pairs.append((bw, self._abs_url(url, nxt)))
            if not pairs:
                return ""
            pairs.sort(key=lambda x: -x[0])
            sub = pairs[0][1]
            sub_txt = self.fetch_manifest(sub)
            if not sub_txt:
                return ""
            return self._rewrite_media(sub, sub_txt)
        return self._rewrite_media(url, txt)

    @staticmethod
    def _abs_url(base, ref):
        if not ref:
            return ""
        if ref.startswith("http"):
            return ref
        return urllib.parse.urljoin(base, ref)

    def absolutize_manifest(self, api_path):
        """返回改写后的清单文本（KEY/分片均为绝对地址），失败返回空串"""
        return self.absolutize_manifest_text(api_path)

    def _rewrite_media(self, base, txt):
        """媒体清单：EXT-X-KEY / EXT-X-MAP / 分片全部转绝对地址"""
        out = []
        for raw in txt.replace("\r", "").split("\n"):
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                def _rep(mo):
                    return 'URI="%s"' % self._abs_url(base, mo.group(1))
                line = re.sub(r'URI="([^"]+)"', _rep, line)
                out.append(line)
            else:
                out.append(self._abs_url(base, line))
        return "\n".join(out) + "\n"


# ============================================================
# Spider
# ============================================================
class Spider(_BaseSpider):

    def __init__(self):
        self._cli = None
        self._types = OrderedDict()
        self._filters = {}
        self._short_cates = []
        self._series_cates = []
        self._novel_cates = []
        self._home_vods = None
        self._detail_cache = _LruCache(maxsize=80, ttl=1200)
        self._play_cache = _LruCache(maxsize=120, ttl=600)
        self._manifest_cache = _LruCache(maxsize=120, ttl=900)
        self._warm_ts = 0.0

    # ---------- 生命周期 ----------
    def init(self, extend=""):
        self._extend = extend
        try:
            self._warmup()
        except Exception:
            pass
        return ""

    def getName(self):
        return "小钢炮"

    def isVideoFormat(self, url):
        return ".m3u8" in (url or "") or ".mp4" in (url or "")

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    # ---------- 客户端 ----------
    def _client(self):
        if self._cli is None:
            self._cli = _Client()
        return self._cli

    # ---------- 数据映射 ----------
    @staticmethod
    def _thumb(it):
        return _fix_pic(it.get("thumb") or "")

    def _fmt_item(self, it):
        # 列表接口: id = 视频主键，mediaId = 推荐位主键（不可用于详情/播放）
        # 首页区块: 两者都可能有，优先 id
        vid = it.get("id") or it.get("mediaId")
        title = it.get("title") or ""
        remark = it.get("classifyTitles") or it.get("labelTitles") or ""
        name = title
        # 站点标题自带番号/前缀噪音，这里只做轻量清理
        name = re.sub(r"\s+", " ", name).strip()
        out = {
            "vod_id": str(vid) if vid else str(it.get("id") or ""),
            "vod_name": name[:120],
            "vod_pic": self._thumb(it),
            "vod_remarks": remark.split(",")[0][:20] if remark else "",
        }
        if it.get("classifyTitles"):
            out["vod_class"] = it["classifyTitles"]
        if it.get("author"):
            out["vod_actor"] = str(it["author"])[:40]
        return out

    def _fmt_list(self, items):
        out = []
        seen = set()
        for it in items or []:
            try:
                v = self._fmt_item(it)
            except Exception:
                continue
            if not v.get("vod_id") or not v.get("vod_name"):
                continue
            if v["vod_id"] in seen:
                continue
            seen.add(v["vod_id"])
            out.append(v)
        return out

    # ---------- 预热：分类表 ----------
    def _warmup(self):
        if self._types and time.time() - self._warm_ts < 3600:
            return
        types = OrderedDict()
        filters = {}
        try:
            r = self._client().api("/api/v2/home/public/video/cate/list",
                                   {"type": "long"})
            for c in (r.get("list") or []) if isinstance(r, dict) else []:
                cid = c.get("id")
                name = c.get("title")
                if cid is None or not name:
                    continue
                types[str(cid)] = name
        except Exception:
            pass

        if not types:
            types = OrderedDict([
                ("1", "黑料"), ("2", "国产"), ("3", "AV无码"), ("4", "传媒"),
                ("5", "欧美"), ("6", "AI换脸"), ("7", "动漫"), ("8", "三级"),
                ("9", "AV中字"), ("10", "探花"), ("11", "麻豆"),
            ])

        # 短视频（独立内容池，站点首页“短视频”入口）
        try:
            r = self._client().api("/api/v2/home/public/video/cate/list",
                                   {"type": "short"})
            for c in (r.get("list") or []) if isinstance(r, dict) else []:
                cid, name = c.get("id"), c.get("title")
                if cid is None or not name:
                    continue
                key = "s%s" % cid
                types[key] = name
                self._short_cates.append(str(cid))
        except Exception:
            pass

        # AI 短剧（按剧集聚合，一集一个播放条目）
        try:
            r = self._client().api("/api/v2/home/public/video/cate/list",
                                   {"type": "series"})
            for c in (r.get("list") or []) if isinstance(r, dict) else []:
                cid, name = c.get("id"), c.get("title")
                if cid is None or not name:
                    continue
                types["d%s" % cid] = name
                self._series_cates.append(str(cid))
        except Exception:
            pass

        # 小说（可读文本，按章节给出）
        try:
            r = self._client().api("/api/v2/home/public/novel/cate/list",
                                   {"type": "novel"})
            lst = (r.get("list") or []) if isinstance(r, dict) else []
            lst = sorted(lst, key=lambda x: x.get("id") or 0)
            for c in lst[:12]:
                cid, name = c.get("id"), c.get("title")
                if cid is None or not name:
                    continue
                types["n%s" % cid] = "小说·" + name
                self._novel_cates.append(str(cid))
            if lst:
                types["nhot"] = "小说·热门"
        except Exception:
            pass

        sort_opts = [{"n": "最近更新", "v": "last"},
                     {"n": "最多播放", "v": "hot"},
                     {"n": "精选", "v": "good"},
                     {"n": "推荐", "v": "recommended"}]
        for tid in list(types.keys()) + ["0"]:
            if tid.startswith("n"):
                continue
            filters[tid] = [{"key": "sort", "name": "排序", "value": sort_opts}]

        self._types = types
        self._filters = filters
        self._warm_ts = time.time()

    # ---------- 首页 ----------
    def homeContent(self, filter1=1):
        try:
            self._warmup()
        except Exception:
            pass
        cls = [{"type_id": k, "type_name": v} for k, v in self._types.items()]
        out = {"class": cls}
        if self._filters:
            out["filters"] = dict(self._filters)
        # 顺带塞首页视频，避免部分壳只读 homeContent
        try:
            hv = self.homeVideoContent()
            if hv.get("list"):
                out["list"] = hv["list"]
        except Exception:
            pass
        return out

    def homeVideoContent(self):
        if self._home_vods:
            return {"list": self._home_vods}
        vods = []
        cli = self._client()
        # 1) 首页区块（该接口偶发返回空数组，重试两次）
        for _ in range(3):
            try:
                r = cli.api("/api/v2/home/public/video/home/index",
                            {"channel": CHANNEL, "videoType": "long"})
                for sec in (r.get("list") or []) if isinstance(r, dict) else []:
                    vods.extend(sec.get("list") or [])
            except Exception:
                pass
            if len(vods) >= 12:
                break
            time.sleep(0.6)
        # 2) 兜底：最近更新
        if len(vods) < 12:
            for cat_id in ("1", "2"):
                try:
                    r = cli.api("/api/v2/home/public/video/list", {
                        "page": 1, "limit": 24, "type": "cate",
                        "typeId": int(cat_id), "videoType": "long"})
                    vods.extend((r.get("list") or []) if isinstance(r, dict) else [])
                except Exception:
                    pass
                if len(vods) >= 36:
                    break
        self._home_vods = self._fmt_list(vods)[:60]
        return {"list": self._home_vods}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg=1, filter1=1, extend=None):
        if isinstance(extend, str):
            try:
                extend = json.loads(extend) if extend.strip() else {}
            except Exception:
                extend = {}
        extend = extend or {}
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        sort = (extend.get("sort") or "last").strip()
        tid = str(tid or "0").strip()
        # 短视频分类：s<id>
        if tid.startswith("s"):
            q = {"page": page, "limit": PAGE_SIZE, "type": "cate",
                 "typeId": int(tid[1:] or 0), "videoType": "short"}
            if sort in ("hot", "good", "last"):
                q["sort"] = "hoted" if sort == "hot" else sort
            r = self._client().api("/api/v2/home/public/video/list", q)
            lst = (r.get("list") or []) if isinstance(r, dict) else []
            total = (r.get("total") or 0) if isinstance(r, dict) else 0
            vods = self._fmt_list(lst)
            pc = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE) if total else page + 1
            return {"list": vods, "page": page,
                    "pagecount": min(pc, 5000), "limit": PAGE_SIZE,
                    "total": total or len(vods)}
        # AI 短剧：d<id>
        if tid.startswith("d"):
            r = self._client().api("/api/v2/home/public/video/series/list",
                                   {"page": page, "limit": PAGE_SIZE,
                                    "listType": "cate",
                                    "listTypeId": int(tid[1:] or 0)})
            lst = (r.get("list") or []) if isinstance(r, dict) else []
            total = (r.get("total") or 0) if isinstance(r, dict) else 0
            vods = []
            for it in lst:
                if not isinstance(it, dict):
                    continue
                iid = it.get("id")
                if not iid:
                    continue
                vods.append({
                    "vod_id": "d%s" % iid,
                    "vod_name": it.get("title") or "",
                    "vod_pic": self._thumb(it),
                    "vod_remarks": ("共%s集" % it.get("episodeCount")) if it.get("episodeCount") else (it.get("lastUpdateChapter") or ""),
                })
            pc = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE) if total else page + 1
            return {"list": vods, "page": page,
                    "pagecount": min(pc, 5000), "limit": PAGE_SIZE,
                    "total": total or len(vods)}
        # 小说：n<id> 或 nhot
        if tid.startswith("n"):
            if tid == "nhot":
                q = {"page": page, "limit": PAGE_SIZE, "listType": "hot"}
            else:
                q = {"page": page, "limit": PAGE_SIZE, "listType": "cate",
                     "listTypeId": int(tid[1:] or 0)}
            r = self._client().api("/api/v2/home/public/novel/list", q)
            lst = (r.get("list") or []) if isinstance(r, dict) else []
            if not lst and tid == "nhot":
                r = self._client().api("/api/v2/home/public/novel/list",
                                       {"page": page, "limit": PAGE_SIZE,
                                        "listType": "last"})
                lst = (r.get("list") or []) if isinstance(r, dict) else []
            total = (r.get("total") or 0) if isinstance(r, dict) else 0
            vods = []
            for it in lst:
                if not isinstance(it, dict) or not it.get("id"):
                    continue
                vods.append({
                    "vod_id": "n%s" % it["id"],
                    "vod_name": it.get("title") or "",
                    "vod_pic": self._thumb(it),
                    "vod_remarks": ("漫画·" if it.get("type") == "cartoon" else "小说·") + (it.get("lastUpdateChapter") or it.get("cateName") or ""),
                })
            pc = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE) if total else page + 1
            return {"list": vods, "page": page,
                    "pagecount": min(pc, 5000), "limit": PAGE_SIZE,
                    "total": total or len(vods)}

        try:
            type_id = int(tid)
        except Exception:
            type_id = 0
        if type_id <= 0:
            q = {"page": page, "limit": PAGE_SIZE, "type": sort if sort in ("hot", "good", "last") else "last",
                 "typeId": 0, "videoType": "long"}
        else:
            q = {"page": page, "limit": PAGE_SIZE, "type": "cate",
                 "typeId": type_id, "videoType": "long"}
            if sort in ("hot", "good", "last"):
                q["sort"] = sort + "ed" if sort == "hot" else sort
        r = self._client().api("/api/v2/home/public/video/list", q)
        lst = (r.get("list") or []) if isinstance(r, dict) else []
        total = (r.get("total") or 0) if isinstance(r, dict) else 0
        vods = self._fmt_list(lst)
        # 分类接口 sort 不生效时按区间放大
        pagecount = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE) if total else page + 1
        return {
            "list": vods,
            "page": page,
            "pagecount": min(pagecount, 5000),
            "limit": PAGE_SIZE,
            "total": total or len(vods),
        }

    # ---------- 详情 ----------
    def detailContent(self, ids):
        vid = str(ids[0]) if ids else ""
        if not vid:
            return {"list": []}
        cached = self._detail_cache.get(vid)
        if cached:
            return cached

        # 短剧（系列）前缀 d
        if vid.startswith("d") and vid[1:].isdigit():
            sd = self._client().api("/api/v2/home/public/video/series/detail",
                                    {"id": int(vid[1:])})
            if isinstance(sd, dict) and sd.get("id"):
                return self._series_detail(sd)
            return {"list": []}
        # 小说前缀 n
        if vid.startswith("n") and vid[1:].isdigit():
            return self._novel_detail(vid[1:])

        cli = self._client()
        detail = cli.api("/api/v2/home/public/video/long/detail", {"id": vid})
        if not isinstance(detail, dict) or detail.get("code") or not detail.get("id"):
            # 可能传的是剧集 ID（短剧）：试剧集详情
            sd = cli.api("/api/v2/home/public/video/series/detail", {"id": vid})
            if isinstance(sd, dict) and sd.get("id"):
                return self._series_detail(sd)
            return {"list": []}

        # 站点一个视频只有一集，播放主键就是详情返回的 id
        play_id = detail.get("id") or vid
        play_url = "第01集$%s" % play_id
        d = {
            "vod_id": vid,
            "vod_name": detail.get("title") or "",
            "vod_pic": self._thumb(detail),
            "type_name": detail.get("classifyTitles") or detail.get("labelTitles") or "",
            "vod_year": str(detail.get("createdAt") or "")[:4],
            "vod_actor": detail.get("actor") or detail.get("author") or "",
            "vod_director": detail.get("author") or "",
            "vod_area": detail.get("cateName") or "",
            "vod_lang": "中文字幕",
            "vod_remarks": detail.get("labelTitles") or detail.get("classifyTitles") or "",
            "vod_content": (detail.get("content") or detail.get("intro") or "暂无简介").strip(),
            "vod_play_from": "小钢炮",
            "vod_play_url": play_url,
        }

        # 相关推荐
        try:
            r = cli.api("/api/v2/home/public/video/related", {"id": vid})
            related = self._fmt_list((r.get("list") or []) if isinstance(r, dict) else [])[:12]
            if not isinstance(related, list):
                related = []
        except Exception:
            related = []
        d["vod_douban_score"] = str(detail.get("point") or "")
        out = {"list": [d]}
        if related:
            out["list"].extend([])  # 保持单条，相关推荐由壳端渲染
        self._detail_cache.set(vid, out)
        return out

    def _series_detail(self, sd):
        sid = sd.get("id")
        cli = self._client()
        play_url = ""
        eps = []
        page = 1
        while page <= 10:
            r = cli.api("/api/v2/home/public/video/series/episode/list",
                        {"pid": sid, "page": page, "limit": 100})
            lst = (r.get("list") or []) if isinstance(r, dict) else []
            if not lst:
                break
            eps.extend(lst)
            total = (r.get("total") or 0) if isinstance(r, dict) else 0
            if len(eps) >= total or len(lst) < 100:
                break
            page += 1
        parts = []
        for i, ep in enumerate(eps):
            vid = ep.get("videoId")
            if not vid:
                continue
            no = ep.get("episodeNo") or (i + 1)
            parts.append("第%02d集$%s" % (int(no), vid))
        play_url = "#".join(parts)
        d = {
            "vod_id": str(sid),
            "vod_name": sd.get("title") or "",
            "vod_pic": self._thumb(sd),
            "type_name": sd.get("cateName") or "短剧",
            "vod_remarks": "更新至%d集" % len(parts) if parts else "",
            "vod_actor": sd.get("actor") or "",
            "vod_content": (sd.get("intro") or "暂无简介").strip(),
            "vod_play_from": "小钢炮",
            "vod_play_url": play_url,
        }
        out = {"list": [d]}
        self._detail_cache.set(str(sid), out)
        return out

    # ---------- 小说详情 ----------
    def _novel_detail(self, nid):
        cli = self._client()
        d0 = cli.api("/api/v2/home/public/novel/detail", {"pid": int(nid)})
        if not isinstance(d0, dict) or not d0.get("id"):
            d0 = cli.api("/api/v2/home/public/novel/detail", {"id": int(nid)})
        if not isinstance(d0, dict) or not d0.get("id"):
            return {"list": []}
        chs = []
        page = 1
        while page <= 30:
            r = cli.api("/api/v2/home/public/novel/chapter/list",
                        {"pid": int(nid), "page": page, "limit": 200})
            lst = (r.get("list") or []) if isinstance(r, dict) else []
            if not lst:
                break
            chs.extend(lst)
            total = (r.get("total") or 0) if isinstance(r, dict) else 0
            if total and len(chs) >= total:
                break
            if len(lst) < 200:
                break
            page += 1
        # 章节接口是倒序返回，阅读顺序要正序
        try:
            chs = sorted(chs, key=lambda c: c.get("id") or 0)
        except Exception:
            pass
        parts = []
        for i, ch in enumerate(chs):
            cid = ch.get("id")
            href = ch.get("href") or ""
            if not cid or not href:
                continue
            title = (ch.get("title") or ("第%d章" % (i + 1))).replace("#", " ").replace("$", " ")
            parts.append("%s$nb:%s:%s" % (title, cid, href))
        out = {"list": [{
            "vod_id": "n%s" % nid,
            "vod_name": d0.get("title") or "",
            "vod_pic": self._thumb(d0),
            "type_name": "小说·" + (d0.get("cateName") or ""),
            "vod_year": str(d0.get("lastUpdateAt") or "")[:4],
            "vod_actor": d0.get("author") or "",
            "vod_remarks": ("完结" if d0.get("pubStatus") == "finish" else "连载中") + (" · %d章" % len(parts) if parts else ""),
            "vod_content": (d0.get("intro") or "暂无简介").strip(),
            "vod_play_from": "小钢炮小说",
            "vod_play_url": "#".join(parts),
        }]}
        self._detail_cache.set("n%s" % nid, out)
        return out

    # ---------- 小说正文 ----------
    def _novel_text(self, token):
        # token: "nb:<chapterId>:<href>"
        href = token.split(":", 2)[2] if token.count(":") >= 2 else ""
        if not href:
            return ""
        url = (IMG_BASE + href if href.startswith("/") else href) + ".b64"
        try:
            raw = self._client()._get_text(url, 20, 1)
        except Exception:
            return ""
        try:
            txt = _b64d("".join(raw.split())).decode("utf-8", "replace")
        except Exception:
            txt = ""
        return txt.strip()

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        tok = str(id or "").strip()
        if tok.startswith("nb:"):
            txt = self._novel_text(tok)
            if txt:
                return {"parse": 0, "playUrl": "", "url": "",
                        "content": txt, "header": {"User-Agent": UA}}
            return {"parse": 1, "playUrl": "", "url": "",
                    "header": {"User-Agent": UA}, "msg": "章节正文读取失败"}
        if tok.startswith("http"):
            return {"parse": 0, "playUrl": "", "url": tok,
                    "header": {"User-Agent": UA}}
        cached = self._play_cache.get(tok)
        if cached is not None:
            return cached

        cli = self._client()
        try:
            r = cli.user_api("/api/v2/home/user/video/play/url", {"id": tok})
        except Exception:
            r = {}
        if not isinstance(r, dict) or not r.get("masterUrl"):
            return {"parse": 1, "playUrl": "", "url": "",
                    "header": {"User-Agent": UA}, "msg": "该视频暂不可播放（可能需付费或已下架）"}

        master = r.get("masterUrl")
        play = r.get("p720Url") or r.get("p480Url") or master
        self._manifest_cache.set(tok, {"master": master, "play": play})

        hdr = {"User-Agent": UA, "Referer": SITE + "/home", "Origin": SITE}

        # 壳的 localProxy 中转地址（兜底）
        proxy_url = "%s/localProxy?p=manifest&u=%s" % (
            _proxy_entry(), urllib.parse.quote(
                base64.urlsafe_b64encode(play.encode()).decode(), safe=""))

        # 首选：内嵌本地 HTTP 服务。清单/KEY/分片全部由本机转发，
        # 壳只需按普通 m3u8 播放，不受壳对清单解析/KEY 拉取的兼容性影响。
        try:
            direct = cli.absolutize_manifest(play)
        except Exception:
            direct = ""
        if direct:
            port = _start_httpd()
            if port:
                try:
                    tok2 = "%x" % (abs(hash(tok)) & 0x7FFFFFFF)
                    item = {"m3u8": self._localize(direct, tok2, port),
                            "headers": hdr}
                    k = re.search(r'#EXT-X-KEY[^\n]*URI="([^"]+)"', direct)
                    item["key"] = k.group(1) if k else ""
                    item["segs"] = [l.strip() for l in direct.splitlines()
                                    if l.strip().startswith("http")]
                    _play_put(tok2, item)
                    out = {"parse": 0, "playUrl": "",
                           "url": "http://127.0.0.1:%d/play/%s/index.m3u8" % (port, tok2),
                           "header": hdr}
                    self._play_cache.set(tok, out)
                    return out
                except Exception:
                    pass

        # 次选：整段改写后的清单当 url 直接返回
        if direct and self._probe_playable(direct, hdr):
            out = {"parse": 0, "playUrl": "", "url": direct, "header": hdr}
            self._play_cache.set(tok, out)
            return out

        # 末选：localProxy 实时重写清单
        out = {"parse": 0, "playUrl": "", "url": proxy_url, "header": hdr}
        self._play_cache.set(tok, out)
        return out

    @staticmethod
    def _localize(m3u8, token, port):
        """把媒体清单的 KEY 和分片指向本机代理"""
        base = "http://127.0.0.1:%d/play/%s/" % (port, token)
        out = []
        n = 0
        for raw in m3u8.splitlines():
            ln = raw.strip()
            if not ln:
                continue
            if ln.startswith("#EXT-X-KEY"):
                ln = re.sub(r'URI="[^"]+"', 'URI="%skey"' % base, ln)
                out.append(ln)
            elif ln.startswith("#"):
                out.append(ln)
            else:
                out.append("%sseg/%d" % (base, n))
                n += 1
        return "\n".join(out) + "\n"

    def _probe_playable(self, m3u8_text, hdr):
        """验证改写后的清单：KEY 与首个分片能否直接取到（决定能否脱离 localProxy）"""
        if not m3u8_text:
            return False
        key = ""
        seg = ""
        for line in m3u8_text.splitlines():
            s = line.strip()
            if not key and s.startswith("#EXT-X-KEY") and "URI=" in s:
                m = re.search(r'URI="([^"]+)"', s)
                if m:
                    key = m.group(1)
            elif s.startswith("http") and not seg:
                seg = s
        for target in (key, seg):
            if not target:
                continue
            try:
                req = urllib.request.Request(target, headers=hdr)
                with _open(req, 15) as r:
                    r.read(64)
            except Exception:
                return False
        return bool(seg)

    # ---------- 代理 ----------
    def localProxy(self, param):
        try:
            if isinstance(param, str):
                param = dict(urllib.parse.parse_qsl(param))
            param = param or {}
            kind = (param.get("p") or param.get("type") or "").strip()
            raw = (param.get("u") or param.get("url") or "").strip()
            if not raw:
                return [404, "text/plain", b""]
            try:
                api_path = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8")
            except Exception:
                api_path = urllib.parse.unquote(raw)
            if not api_path.startswith("/") and not api_path.startswith("http"):
                api_path = "/" + api_path

            if kind in ("manifest", "m3u8", ""):
                cli = self._client()
                txt, real = cli.fetch_manifest_ex(api_path)
                if not txt:
                    return [502, "text/plain", b"manifest fetch failed"]
                body = cli._rewrite_media(real, txt)
                return [200, "application/vnd.apple.mpegurl", body.encode("utf-8")]

            if kind == "key":
                data = self._fetch_key(api_path)
                return [200, "application/octet-stream", data]
        except Exception as e:
            return [500, "text/plain", str(e).encode("utf-8")]
        return [404, "text/plain", b""]

    def _abs(self, path):
        if path.startswith("http"):
            return path
        if path.startswith("//"):
            return "https:" + path
        if path.startswith("/"):
            return SITE + path
        return SITE + "/" + path

    def _rewrite_manifest(self, txt, base_path):
        """把 KEY / 相对 URI 全部改成绝对地址；KEY 走本地代理以便注入鉴权头"""
        key_cache = {}

        def repl_key(m):
            uri = m.group(1)
            full = self._abs(uri)
            if full in key_cache:
                return 'URI="%s"' % key_cache[full]
            enc = base64.urlsafe_b64encode(full.encode()).decode()
            local = "%s/localProxy?p=key&u=%s" % (_proxy_entry(), urllib.parse.quote(enc, safe=""))
            key_cache[full] = local
            return 'URI="%s"' % local

        lines = []
        for ln in txt.splitlines():
            s = ln.strip()
            if s.startswith("#EXT-X-KEY") and "URI=" in s:
                ln = re.sub(r'URI="([^"]+)"', repl_key, ln)
            elif s and not s.startswith("#EF"):
                if not s.startswith("#"):
                    ln = self._abs(s)
            lines.append(ln)
        return "\n".join(lines) + "\n"

    def _fetch_key(self, full_url):
        cli = self._client()
        tk = cli.login()
        hdr = {"User-Agent": UA, "Referer": SITE + "/home", "Origin": SITE}
        if tk:
            hdr["Authorization"] = "Bearer " + tk
        for _ in range(2):
            try:
                req = urllib.request.Request(full_url, headers=hdr)
                with _open(req, timeout=TIMEOUT, opener=cli.opener) as r:
                    data = r.read()
                if len(data) == 16:
                    return data
                # 有些情况返回 JSON {"key":"..."}
                try:
                    j = json.loads(data.decode("utf-8", "replace"))
                    for k in ("key", "data", "url"):
                        if isinstance(j.get(k), str) and len(j[k]) == 16:
                            return j[k].encode("latin-1")
                except Exception:
                    pass
                if data:
                    return data
            except Exception:
                pass
            tk = cli.login(force=True)
            if tk:
                hdr["Authorization"] = "Bearer " + tk
        return b""

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        kw = (key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": PAGE_SIZE, "total": 0}
        cli = self._client()
        r = cli.api("/api/v2/home/public/video/search",
                    {"keyword": kw, "page": page, "limit": PAGE_SIZE})
        lst = (r.get("list") or []) if isinstance(r, dict) else []
        total = (r.get("total") or 0) if isinstance(r, dict) else 0
        vods = self._fmt_list(lst)

        # 短剧也一起搜
        if page == 1:
            try:
                rs = cli.api("/api/v2/home/public/video/series/search",
                             {"keyword": kw, "page": 1, "limit": 10})
                for it in (rs.get("list") or []) if isinstance(rs, dict) else []:
                    vid = it.get("id")
                    if not vid:
                        continue
                    vods.append({
                        "vod_id": "d%s" % vid,
                        "vod_name": (it.get("title") or "")[:120],
                        "vod_pic": _fix_pic(it.get("thumb") or ""),
                        "vod_remarks": "短剧·%s集" % (it.get("episodeCount") or ""),
                    })
            except Exception:
                pass
            # 小说
            try:
                rn = cli.api("/api/v2/home/public/novel/search",
                             {"keyword": kw, "page": 1, "limit": 10})
                for it in (rn.get("list") or []) if isinstance(rn, dict) else []:
                    nid = it.get("id")
                    if not nid:
                        continue
                    vods.append({
                        "vod_id": "n%s" % nid,
                        "vod_name": (it.get("title") or "")[:120],
                        "vod_pic": _fix_pic(it.get("thumb") or ""),
                        "vod_remarks": "小说·" + (it.get("cateName") or ""),
                    })
            except Exception:
                pass

        pagecount = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE) if total else page + 1
        return {
            "list": vods,
            "page": page,
            "pagecount": min(pagecount, 200),
            "limit": PAGE_SIZE,
            "total": total or len(vods),
        }

    def searchContentPage(self, key, quick=False, pg="1"):
        return self.searchContent(key, quick, pg)


# ============================================================
# 代理入口
# ============================================================
_PROXY_ENTRY = "http://127.0.0.1:9978/proxy"


def _proxy_entry():
    global _PROXY_ENTRY
    try:
        sp = globals().get("_SP")
        if sp is not None:
            pu = getattr(sp, "proxyUrl", None) or getattr(sp, "proxy_url", None)
            if pu and isinstance(pu, str):
                base = pu.rstrip("/")
                if base.endswith("/proxy"):
                    return base
                return base + "/proxy"
    except Exception:
        pass
    return _PROXY_ENTRY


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


def localProxy(param):
    return _ensure().localProxy(param)


# ============================================================
# 自测
# ============================================================
if __name__ == "__main__":
    import sys as _sys
    sp = _ensure()
    print("== init ==")
    sp.init()
    print(sp.getName())
    hc = sp.homeContent()
    print("分类:", [(c["type_id"], c["type_name"]) for c in hc["class"]])
    hv = sp.homeVideoContent()
    print("首页条数:", len(hv["list"]))
    for v in hv["list"][:3]:
        print("  ", v["vod_id"], v["vod_name"][:30], v["vod_pic"][:60])
    cat = sp.categoryContent("1", 1, True, {"sort": "last"})
    print("分类1:", cat["total"], len(cat["list"]))
    for v in cat["list"][:3]:
        print("  ", v["vod_id"], v["vod_name"][:30])
    if cat["list"]:
        d = None
        for _v in cat["list"][:5]:
            det = sp.detailContent([_v["vod_id"]])
            if det.get("list"):
                d = det["list"][0]
                break
        if d:
            print("详情:", d["vod_name"][:30], "|", d["vod_play_url"][:60])
            pl = sp.playerContent("小钢炮", d["vod_play_url"].split("$")[-1])
            print("播放:", json.dumps(pl, ensure_ascii=False)[:300])
    sr = sp.searchContent("素人", False, "1")
    print("搜索素人:", sr["total"], len(sr["list"]))
    for v in sr["list"][:3]:
        print("  ", v["vod_id"], v["vod_name"][:30])
