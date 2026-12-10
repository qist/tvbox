#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================
# TVBox py 爬虫 · 西瓜短剧（ktotezdj）v1.1.0
# 站点: https://xiguaai.net  （同一套源站的备用域名见 HOSTS）
# 兼容: TVBox / 影视仓 / FongMi / WebHomeTV / PeekPro
# 纯标准库：urllib + http.cookiejar + ssl，无第三方依赖
# ============================================================
# 【为什么主域名是 xiguaai.net 而不是 eojj.ktotezdj.cc】
#   eojj/rtlu 挂在 CloudFront 上，边缘缓存对 /api/videos/category/<slug>
#   和 /api/search 忽略 query string：带 page=2 也只拿到 page=1 的缓存体，
#   翻页/搜索直接失效。xiguaai.net 是同一套后端但没有这层缓存，
#   page、q 原样透传，实测 page=2/3 与搜索 254 条全部正常。
#
# 【站点结构】
#   /video/<id>/ 播放页被边缘层 302 成死循环（非 JS 客户端拿不到），
#   但同源 JSON API 全通：
#     GET  /api/home                              首页区块
#     GET  /api/videos/category/<slug>?page=N     分类分页
#          slug: ai-duanju / ai-manju / ai-mogai / ai-xiguayuanchuang
#     GET  /api/search?q=<kw>&type=video&page=N   搜索（带 pagination）
#     GET  /api/videos/<id>                       详情 + episodes[].ep_num
#     POST /api/videos/<id>/episodes/<ep>/playback  分集取址（body {}）
#     POST /api/videos/<id>/playback                整片取址
# 【鉴权】
#   取址必须带 Cookie _USER_TOKEN_；匿名返回 {"status":0,"msg":"播放参数无效"}。
#   注册接口无验证码：用户名英文数字、密码字母+数字≥6 即可；账号自动生成
#   并落盘到临时目录，下次直接登录复用。
# 【播放链路】
#   playback → data.streams.main = 已签名 m3u8（auth_key 在 query 里），
#   清单内 KEY/分片均为绝对地址、同样带 auth_key，播放器直连即可，
#   不需要本地代理；header 补 UA / Referer（CDN 不校验 x-cdn-auth，带上无害）。
# ============================================================
import sys

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

import os
import re
import json
import time
import ssl
import socket
import base64
import random
import string
import tempfile
import threading
import urllib.request
import urllib.parse
import urllib.error
import http.cookiejar
from collections import OrderedDict

PLAY_FROM = "西瓜短剧"

# ---------------- 配置 ----------------
HOST = "https://xiguaai.net"
HOSTS = [
    HOST,
    "https://eojj.ktotezdj.cc",
    "https://rtlu.ktotezdj.cc",
]
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36")
IMG_BASE = "https://pic.qnlycc.cn"
PAGE_SIZE = 20
TIMEOUT = 20
ACCT_FILE = os.path.join(tempfile.gettempdir(), "tvbox_xigua_ktotezdj.json")

CATES = OrderedDict([
    ("ai-duanju", "AI成人短剧"),
    ("ai-manju", "AI成人漫剧"),
    ("ai-mogai", "AI魔改"),
    ("ai-xiguayuanchuang", "西瓜原创"),
])

_SSL_CTX = None
try:
    _SSL_CTX = ssl.create_default_context()
    _SSL_CTX.check_hostname = False
    _SSL_CTX.verify_mode = ssl.CERT_NONE
except Exception:
    _SSL_CTX = None


def _open(req, timeout=TIMEOUT, opener=None):
    kw = {"timeout": timeout}
    if opener is not None:
        return opener.open(req, **kw)
    if _SSL_CTX is not None:
        kw["context"] = _SSL_CTX
    return urllib.request.urlopen(req, **kw)


def _fix_pic(p):
    p = (p or "").strip()
    if not p:
        return ""
    if p.startswith("//"):
        return "https:" + p
    if p.startswith("/"):
        return IMG_BASE + p
    return p


def _txt(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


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
# 会话：Cookie + 账号（自动注册 / 登录 / 过期重登）
# ============================================================
class _Sess(object):

    def __init__(self, host=HOST):
        self.host = host.rstrip("/")
        self.cj = http.cookiejar.CookieJar()
        hs = [urllib.request.HTTPCookieProcessor(self.cj)]
        hs.append(urllib.request.HTTPSHandler(context=_SSL_CTX) if _SSL_CTX
                  else urllib.request.HTTPSHandler())
        self.opener = urllib.request.build_opener(*hs)
        self.user = ""
        self.pwd = ""
        self.logged_at = 0.0
        self.lock = threading.Lock()
        self._load_acct()

    # ---------- 账号持久化 ----------
    def _load_acct(self):
        try:
            with open(ACCT_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and d.get("username") and d.get("password"):
                self.user, self.pwd = d["username"], d["password"]
        except Exception:
            pass

    def _save_acct(self):
        try:
            with open(ACCT_FILE, "w", encoding="utf-8") as f:
                json.dump({"host": self.host, "username": self.user,
                           "password": self.pwd, "at": int(time.time())}, f)
        except Exception:
            pass

    # ---------- HTTP ----------
    def _headers(self, extra=None):
        h = {
            "User-Agent": UA,
            "Accept": "application/json, text/html, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Origin": self.host,
            "Referer": self.host + "/",
        }
        if extra:
            h.update(extra)
        return h

    def call(self, path, method="GET", body=None):
        url = path if path.startswith("http") else self.host + path
        data = None
        hdr = self._headers()
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdr["Content-Type"] = "application/json"
            hdr["Accept"] = "application/json"
            method = "POST"
        req = urllib.request.Request(url, data=data, headers=hdr, method=method)
        with _open(req, TIMEOUT, self.opener) as r:
            txt = r.read().decode("utf-8", "replace")
        try:
            return json.loads(txt)
        except Exception:
            return {"status": 0, "msg": "bad json", "_raw": txt[:200]}

    # ---------- 账号 ----------
    @staticmethod
    def _rand_acct():
        u = "xh" + "".join(random.choice(string.ascii_lowercase + string.digits)
                           for _ in range(10))
        p = "Xh" + "".join(random.choice(string.digits) for _ in range(6)) + "a9"
        return u, p

    def register(self):
        u, p = self._rand_acct()
        try:
            r = self.call("/api/account/registerByPassword", body={
                "username": u, "password": p, "confirm_password": p})
        except Exception:
            return False
        if isinstance(r, dict) and r.get("status") == 1:
            self.user, self.pwd = u, p
            self._save_acct()
            self.logged_at = time.time()
            return True
        return False

    def login(self, force=False):
        with self.lock:
            if not force and self.logged_at and time.time() - self.logged_at < 6 * 3600:
                return True
            if self.user and self.pwd:
                try:
                    r = self.call("/api/account/loginByPassword", body={
                        "username": self.user, "password": self.pwd})
                except Exception:
                    r = {}
                if isinstance(r, dict) and r.get("status") == 1:
                    self.logged_at = time.time()
                    return True
            self.logged_at = 0.0
            if self.register():
                return True
            time.sleep(0.6)
            return self.register()

    def ensure(self):
        if not self.logged_at:
            return self.login()
        return True

    # ---------- 播放 ----------
    def playback(self, vid, ep=0):
        self.ensure()
        for attempt in range(2):
            path = ("/api/videos/%s/episodes/%d/playback" % (vid, ep)) if ep \
                else ("/api/videos/%s/playback" % vid)
            try:
                r = self.call(path, body={})
            except Exception:
                r = {}
            d = (r or {}).get("data")
            if isinstance(d, dict) and d.get("streams"):
                return d
            if attempt == 0:
                self.login(force=True)
        return {}

    def switch_host(self):
        try:
            i = HOSTS.index(self.host)
        except ValueError:
            i = 0
        self.host = HOSTS[(i + 1) % len(HOSTS)].rstrip("/")
        self.cj.clear()
        self.logged_at = 0.0
        return self.login(force=True)


# ============================================================
# Spider
# ============================================================
# ============================================================
# AES-128 解密（T-table 版，纯标准库）
# ============================================================
def _build_tables():
    sbox = bytearray(256)
    # 用有限域运算生成 sbox，避免抄表出错
    def xt(a):
        return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else (a << 1) & 0xFF

    def mul(a, b):
        r = 0
        while b:
            if b & 1:
                r ^= a
            a = xt(a)
            b >>= 1
        return r

    # 标准 sbox 生成：乘法逆元 + 仿射变换
    inv = [0] * 256
    for i in range(1, 256):
        for j in range(1, 256):
            if mul(i, j) == 1:
                inv[i] = j
                break
    for i in range(256):
        x = inv[i]
        s = x
        for _ in range(4):
            x = ((x << 1) | (x >> 7)) & 0xFF
            s ^= x
        s ^= 0x63
        sbox[i] = s & 0xFF
    inv_sbox = bytearray(256)
    for i, v in enumerate(sbox):
        inv_sbox[v] = i

    def td(byte, a0, a1, a2, a3):
        w = (mul(byte, a0) << 24) | (mul(byte, a1) << 16) | (mul(byte, a2) << 8) | mul(byte, a3)
        return w & 0xFFFFFFFF

    td0 = [0] * 256
    td1 = [0] * 256
    td2 = [0] * 256
    td3 = [0] * 256
    for i in range(256):
        b = inv_sbox[i]
        w = td(b, 14, 9, 13, 11)
        td0[i] = w
        td1[i] = ((w >> 8) | (w << 24)) & 0xFFFFFFFF
        td2[i] = ((w >> 16) | (w << 16)) & 0xFFFFFFFF
        td3[i] = ((w >> 24) | (w << 8)) & 0xFFFFFFFF
    return bytes(sbox), bytes(inv_sbox), td0, td1, td2, td3


SBOX, INV_SBOX, TD0, TD1, TD2, TD3 = _build_tables()

def _mul_table(n):
    out = [0] * 256
    for i in range(256):
        r, a, b = 0, i, n
        while b:
            if b & 1:
                r ^= a
            a = ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else (a << 1) & 0xFF
            b >>= 1
        out[i] = r
    return out


M9, M11, M13, M14 = _mul_table(9), _mul_table(11), _mul_table(13), _mul_table(14)


def _expand_key(key):
    w = [int.from_bytes(key[i * 4:i * 4 + 4], "big") for i in range(4)]
    rcon = 1
    for i in range(4, 44):
        t = w[i - 1]
        if i % 4 == 0:
            t = ((t << 8) | (t >> 24)) & 0xFFFFFFFF
            t = (SBOX[(t >> 24) & 0xFF] << 24) | (SBOX[(t >> 16) & 0xFF] << 16) | \
                (SBOX[(t >> 8) & 0xFF] << 8) | SBOX[t & 0xFF]
            t ^= rcon << 24
            rcon = ((rcon << 1) ^ 0x1B) & 0xFF if rcon & 0x80 else (rcon << 1) & 0xFF
        w.append((w[i - 4] ^ t) & 0xFFFFFFFF)
    return w


def _inv_mix_word(w):
    """InvMixColumns 作用在一个 32 位列字上（等价逆密码的解密密钥表要用）"""
    a0 = (w >> 24) & 0xFF
    a1 = (w >> 16) & 0xFF
    a2 = (w >> 8) & 0xFF
    a3 = w & 0xFF
    b0 = M14[a0] ^ M11[a1] ^ M13[a2] ^ M9[a3]
    b1 = M9[a0] ^ M14[a1] ^ M11[a2] ^ M13[a3]
    b2 = M13[a0] ^ M9[a1] ^ M14[a2] ^ M11[a3]
    b3 = M11[a0] ^ M13[a1] ^ M9[a2] ^ M14[a3]
    return (b0 << 24) | (b1 << 16) | (b2 << 8) | b3


def _decrypt_schedule(key):
    """等价逆密码：中间轮密钥先过一遍 InvMixColumns，T 表才成立"""
    w = _expand_key(key)
    dk = list(w)
    for r in range(1, 10):
        for c in range(4):
            dk[r * 4 + c] = _inv_mix_word(w[r * 4 + c])
    return dk


def _decrypt_block(block, rk):
    s0 = int.from_bytes(block[0:4], "big") ^ rk[40]
    s1 = int.from_bytes(block[4:8], "big") ^ rk[41]
    s2 = int.from_bytes(block[8:12], "big") ^ rk[42]
    s3 = int.from_bytes(block[12:16], "big") ^ rk[43]
    for rnd in range(9, 0, -1):
        r = rnd * 4
        t0 = TD0[(s0 >> 24) & 0xFF] ^ TD1[(s3 >> 16) & 0xFF] ^ TD2[(s2 >> 8) & 0xFF] ^ TD3[s1 & 0xFF] ^ rk[r]
        t1 = TD0[(s1 >> 24) & 0xFF] ^ TD1[(s0 >> 16) & 0xFF] ^ TD2[(s3 >> 8) & 0xFF] ^ TD3[s2 & 0xFF] ^ rk[r + 1]
        t2 = TD0[(s2 >> 24) & 0xFF] ^ TD1[(s1 >> 16) & 0xFF] ^ TD2[(s0 >> 8) & 0xFF] ^ TD3[s3 & 0xFF] ^ rk[r + 2]
        t3 = TD0[(s3 >> 24) & 0xFF] ^ TD1[(s2 >> 16) & 0xFF] ^ TD2[(s1 >> 8) & 0xFF] ^ TD3[s0 & 0xFF] ^ rk[r + 3]
        s0, s1, s2, s3 = t0, t1, t2, t3
    out = bytearray(16)
    for i, (a, b, c, d) in enumerate(((s0, s3, s2, s1), (s1, s0, s3, s2),
                                      (s2, s1, s0, s3), (s3, s2, s1, s0))):
        v = (INV_SBOX[(a >> 24) & 0xFF] << 24) | (INV_SBOX[(b >> 16) & 0xFF] << 16) | \
            (INV_SBOX[(c >> 8) & 0xFF] << 8) | INV_SBOX[d & 0xFF]
        v ^= rk[i]
        out[i * 4:i * 4 + 4] = v.to_bytes(4, "big")
    return bytes(out)


def aes_cbc_decrypt(data, key, iv):
    rk = _decrypt_schedule(key)
    out = bytearray()
    prev = iv
    n = len(data) - len(data) % 16
    for i in range(0, n, 16):
        blk = data[i:i + 16]
        dec = _decrypt_block(blk, rk)
        out += bytes(a ^ b for a, b in zip(dec, prev))
        prev = blk
    return bytes(out)


# ============================================================
# 封面解密 / 本地图片代理
#   pic.qnlycc.cn 上的封面是 AES-128-CBC（NoPadding）密文，
#   密钥来自站点前端 plugins/crypto-image-protocol.js：
#     decryptKey = f5d965df75336270   decryptIV = 97b60394abc2fbe1
#   TVBox 不会解密，这里起一个 127.0.0.1 小服务：取回密文 → 解密 → 按图片返回。
#   解密后的首字节即 jpg/png/webp 魔数，长度与密文一致（NoPadding）。
# ============================================================
IMG_KEY = b"f5d965df75336270"
IMG_IV = b"97b60394abc2fbe1"


def _img_mime(b):
    if b[:2] == b"\xff\xd8":
        return "image/jpeg"
    if b[:4] == b"\x89PNG":
        return "image/png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    if b[:3] == b"GIF":
        return "image/gif"
    return "image/jpeg"


def _decrypt_cover(raw):
    """AES-128-CBC / NoPadding；失败原样返回"""
    try:
        return aes_cbc_decrypt(raw, IMG_KEY, IMG_IV)
    except Exception:
        return raw


class _ImgProxy(object):
    def __init__(self):
        self.sock = None
        self.port = 0
        self.cache = OrderedDict()
        self.lock = threading.Lock()

    def start(self):
        if self.sock is not None:
            return self.port
        for p in range(37960, 37999):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(("127.0.0.1", p))
                s.listen(64)
            except Exception:
                try:
                    s.close()
                except Exception:
                    pass
                continue
            self.sock, self.port = s, p
            threading.Thread(target=self._loop, daemon=True).start()
            return p
        return 0

    def url_for(self, cover):
        if not cover:
            return ""
        if "qnlycc.cn" not in cover:
            return cover
        port = self.start()
        if not port:
            return ""
        tok = base64.urlsafe_b64encode(cover.encode()).decode().rstrip("=")
        return "http://127.0.0.1:%d/i/%s" % (port, tok)

    def _loop(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except Exception:
                time.sleep(0.2)
                continue
            try:
                threading.Thread(target=self._handle, args=(conn,), daemon=True).start()
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass

    def _handle(self, conn):
        try:
            conn.settimeout(15)
            buf = b""
            while b"\r\n\r\n" not in buf:
                ch = conn.recv(2048)
                if not ch:
                    return
                buf += ch
                if len(buf) > 16384:
                    return
            line = buf.split(b"\r\n", 1)[0].decode("latin-1")
            parts = line.split()
            if len(parts) < 2:
                return
            m = re.match(r"^/i/([A-Za-z0-9_\-=]+)$", parts[1].split("?")[0])
            if not m:
                self._send(conn, "text/plain", b"404", 404)
                return
            tok = m.group(1) + "=" * (-len(m.group(1)) % 4)
            try:
                url = base64.urlsafe_b64decode(tok).decode("utf-8")
            except Exception:
                self._send(conn, "text/plain", b"bad token", 400)
                return
            data, mime = self._load(url)
            if not data:
                self._send(conn, "text/plain", b"fail", 502)
                return
            self._send(conn, mime, data, 200)
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _load(self, url):
        with self.lock:
            hit = self.cache.get(url)
            if hit:
                self.cache.move_to_end(url)
                return hit
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/*"})
            with _open(req, timeout=TIMEOUT) as r:
                raw = r.read()
        except Exception:
            return b"", ""
        if raw[:2] != b"\xff\xd8" and raw[:4] != b"\x89PNG":
            raw = _decrypt_cover(raw)
        out = (raw, _img_mime(raw))
        with self.lock:
            self.cache[url] = out
            self.cache.move_to_end(url)
            while len(self.cache) > 200:
                self.cache.popitem(last=False)
        return out

    @staticmethod
    def _send(conn, ctype, body, code):
        head = ("HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\n"
                "Access-Control-Allow-Origin: *\r\nConnection: close\r\n\r\n"
                % (code, "OK" if code == 200 else "ERR", ctype, len(body)))
        try:
            conn.sendall(head.encode() + body)
        except Exception:
            pass


_IMGS = _ImgProxy()


def _cover(p):
    """封面走本地代理：qnlycc 上的图是 AES-CBC 密文，需解密后再给播放器"""
    return _IMGS.url_for(_fix_pic(p))


class Spider(_BaseSpider):

    def __init__(self):
        self._sess = None
        self._c_detail = _Lru(60, 1200)
        self._c_play = _Lru(120, 600)
        self._c_home = _Lru(4, 300)
        self._warmed = False

    # ---------- 生命周期 ----------
    def init(self, extend=""):
        self._extend = extend
        # 后台预热账号，避免首次点播卡在注册
        try:
            threading.Thread(target=self._warm, daemon=True).start()
        except Exception:
            pass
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

    def _s(self):
        if self._sess is None:
            self._sess = _Sess(HOST)
        return self._sess

    def _warm(self):
        if self._warmed:
            return
        self._warmed = True
        try:
            self._s().ensure()
        except Exception:
            pass

    def _api(self, path):
        """GET 一个 API；被边缘缓存污染或报错时换镜像域名重试一次"""
        try:
            r = self._s().call(path)
        except Exception:
            try:
                self._s().switch_host()
                r = self._s().call(path)
            except Exception:
                return {}
        if not isinstance(r, dict):
            return {}
        if r.get("status") == 0 and r.get("msg") and not r.get("data"):
            try:
                self._s().switch_host()
                r2 = self._s().call(path)
                if isinstance(r2, dict) and r2.get("status") == 1:
                    return r2
            except Exception:
                pass
        return r

    # ---------- 映射 ----------
    @staticmethod
    def _fmt(it, cate=""):
        if not isinstance(it, dict):
            return None
        vid = it.get("id") or it.get("video_id")
        name = _txt(it.get("title") or it.get("name"))
        if not vid or not name:
            return None
        try:
            eps = int(it.get("episode_count") or it.get("total_episodes") or 0)
        except Exception:
            eps = 0
        if eps:
            remark = ("全%d集" % eps) if it.get("is_finished") in (True, 1) \
                else ("更新至%d集" % eps)
        else:
            remark = _txt(it.get("badge"))[:16]
        out = {
            "vod_id": str(vid),
            "vod_name": name[:120],
            "vod_pic": _cover(it.get("cover") or it.get("image") or ""),
            "vod_remarks": remark,
        }
        tags = it.get("tags")
        if isinstance(tags, list) and tags:
            out["vod_class"] = ",".join(str(x) for x in tags[:4])
        if cate:
            out["type_name"] = cate
        return out

    def _fmt_list(self, items, cate=""):
        out, seen = [], set()
        for it in items or []:
            v = self._fmt(it, cate)
            if not v or v["vod_id"] in seen:
                continue
            seen.add(v["vod_id"])
            out.append(v)
        return out

    @staticmethod
    def _pageinfo(d):
        pg = (d or {}).get("pagination") or {}
        try:
            total = int(pg.get("total") or 0)
            pages = int(pg.get("pages") or 0)
            size = int(pg.get("size") or PAGE_SIZE)
        except Exception:
            return 0, 0, PAGE_SIZE
        return total, pages, size

    # ---------- 首页 ----------
    def homeContent(self, filter1=1):
        return {"class": [{"type_id": k, "type_name": v} for k, v in CATES.items()]}

    def homeVideoContent(self):
        hit = self._c_home.get("home")
        if hit:
            return {"list": hit}
        vods = []
        d = (self._api("/api/home") or {}).get("data") or {}
        for b in d.get("banners") or []:
            if isinstance(b, dict) and b.get("video_id"):
                vods.append({"id": b.get("video_id"), "title": b.get("title") or "",
                             "cover": b.get("image") or b.get("image_mobile") or ""})
        for key in ("featured", "latest"):
            vods.extend(d.get(key) or [])
        for sec in d.get("cate_rec") or []:
            if isinstance(sec, dict):
                for it in sec.get("videos") or []:
                    if isinstance(it, dict) and not it.get("title"):
                        it = dict(it)
                        it["title"] = it.get("name") or ""
                    vods.append(it)
        out = self._fmt_list([x for x in vods if isinstance(x, dict)])[:60]
        self._c_home.set("home", out)
        return {"list": out}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg=1, filter1=1, extend=None):
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        slug = str(tid or "").strip()
        if slug not in CATES:
            slug = list(CATES.keys())[0]
        r = self._api("/api/videos/category/%s?page=%d" % (slug, page))
        d = (r or {}).get("data") or {}
        items = d.get("items") or []
        total, pages, size = self._pageinfo(d)
        vods = self._fmt_list(items, CATES.get(slug, ""))
        return {
            "list": vods,
            "page": page,
            "pagecount": max(1, pages or (total + size - 1) // size),
            "limit": size,
            "total": total or len(vods),
        }

    # ---------- 详情 ----------
    def detailContent(self, ids):
        vid = re.sub(r"\D", "", str(ids[0])) if ids else ""
        if not vid:
            return {"list": []}
        hit = self._c_detail.get(vid)
        if hit:
            return hit
        d = (self._api("/api/videos/%s" % vid) or {}).get("data")
        if not isinstance(d, dict) or not d.get("id"):
            return {"list": []}

        parts = []
        for e in d.get("episodes") or []:
            if not isinstance(e, dict):
                continue
            try:
                no = int(e.get("ep_num") or 0)
            except Exception:
                no = 0
            if no <= 0:
                continue
            parts.append("第%02d集$%s:%d" % (no, vid, no))
        if not parts:
            parts.append("正片$%s:0" % vid)

        tags = d.get("tags") or []
        author = d.get("author") or {}
        out = {"list": [{
            "vod_id": vid,
            "vod_name": _txt(d.get("title")),
            "vod_pic": _cover(d.get("cover") or ""),
            "type_name": ",".join(str(x) for x in tags[:4]) if isinstance(tags, list) else "",
            "vod_year": str(d.get("created_at") or "")[:4],
            "vod_actor": _txt(author.get("name") if isinstance(author, dict) else "")[:40],
            "vod_remarks": ("全%d集" % len(parts)) if d.get("is_finished") in (True, 1)
                           else ("更新至%d集" % len(parts)),
            "vod_content": _txt(d.get("description"))[:800] or "暂无简介",
            "vod_play_from": PLAY_FROM,
            "vod_play_url": "#".join(parts),
        }]}
        self._c_detail.set(vid, out)
        return out

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        tok = str(id or "").strip()
        hdr = {"User-Agent": UA, "Referer": self._s().host + "/"}
        vid, ep = "", 0
        m = re.match(r"^(\d+):(\d+)$", tok)
        if m:
            vid, ep = m.group(1), int(m.group(2))
        elif re.match(r"^\d+$", tok):
            vid, ep = tok, 0
        elif tok.startswith("http"):
            return {"parse": 0, "playUrl": "", "url": tok, "header": hdr}
        else:
            return {"parse": 1, "playUrl": "", "url": "", "header": hdr,
                    "msg": "播放参数无效"}

        hit = self._c_play.get(tok)
        if hit:
            return hit

        d = self._s().playback(vid, ep)
        url = ""
        if isinstance(d, dict):
            streams = d.get("streams") or {}
            url = streams.get("main") or streams.get("hevc") or streams.get("preview") or ""
            if not url:
                vids = d.get("videos") or []
                if vids and isinstance(vids, list):
                    url = (vids[0] or {}).get("url") or ""
            cdn = d.get("cdn") or {}
            if cdn.get("authKey") and cdn.get("authValue"):
                hdr[cdn["authKey"]] = cdn["authValue"]
        if not url:
            return {"parse": 1, "playUrl": "", "url": "", "header": hdr,
                    "msg": "取址失败，重试一次即可"}
        out = {"parse": 0, "playUrl": "", "url": url, "header": hdr}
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
            return {"list": [], "page": 1, "pagecount": 1, "limit": PAGE_SIZE, "total": 0}
        path = "/api/search?q=%s&type=video&page=%d" % (urllib.parse.quote(kw), page)
        r = self._api(path)
        d = (r or {}).get("data")
        if isinstance(d, list):
            d = {"items": d}
        d = d or {}
        items = d.get("items") or []
        total, pages, size = self._pageinfo(d)
        vods = self._fmt_list(items)
        return {
            "list": vods,
            "page": page,
            "pagecount": max(1, pages or (total + size - 1) // size),
            "limit": size,
            "total": total or len(vods),
        }

    def searchContentPage(self, key, quick=False, pg="1"):
        return self.searchContent(key, quick, pg)


# ============================================================
# 模块级入口（TVBox 两种加载方式都兼容）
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
    assert _fix_pic("") == ""
    assert _fix_pic("//cdn/x.jpg") == "https://cdn/x.jpg"
    assert _fix_pic("/u/c.png") == IMG_BASE + "/u/c.png"
    assert _fix_pic("https://a/b.png") == "https://a/b.png"
    ok += 4

    assert _txt(" a\n  b ") == "a b"
    ok += 1

    sp = Spider()
    v = sp._fmt({"id": 1, "title": " 测试  片名 ", "cover": "/u/c.png",
                 "episode_count": 3, "is_finished": True, "tags": ["a", "b"]})
    assert v["vod_id"] == "1" and v["vod_name"] == "测试 片名"
    assert v["vod_remarks"] == "全3集"
    assert v["vod_pic"].startswith("http://127.0.0.1:") and "/i/" in v["vod_pic"]
    assert v["vod_class"] == "a,b"
    v2 = sp._fmt({"id": 2, "title": "x", "episode_count": 5, "is_finished": 0})
    assert v2["vod_remarks"] == "更新至5集"
    assert sp._fmt({"id": None, "title": "y"}) is None
    ok += 5

    assert Spider._pageinfo({"pagination": {"total": 668, "pages": 34, "size": 20}}) == (668, 34, 20)
    assert Spider._pageinfo({}) == (0, 0, PAGE_SIZE)
    ok += 2

    m = re.match(r"^(\d+):(\d+)$", "8688:2")
    assert m.group(1) == "8688" and int(m.group(2)) == 2
    m2 = re.match(r"^(\d+)$", "8688")
    assert m2 and m2.group(1) == "8688"
    ok += 2

    c = _Lru(2, 0.05)
    c.set("a", 1)
    assert c.get("a") == 1
    time.sleep(0.1)
    assert c.get("a") is None
    c.set("x", 1)
    c.set("y", 2)
    c.set("z", 3)
    assert c.get("x") is None and c.get("z") == 3
    ok += 3

    u, p = _Sess._rand_acct()
    assert re.fullmatch(r"[a-z0-9_]{8,20}", u)
    assert re.search(r"[A-Za-z]", p) and re.search(r"\d", p) and len(p) >= 6
    ok += 1
    print("unit ok: %d assertions" % ok)


def _selftest():
    sp = _ensure()
    sp.init()
    print("name:", sp.getName(), "| host:", sp._s().host)
    hc = sp.homeContent()
    print("class:", [(c["type_id"], c["type_name"]) for c in hc["class"]])
    hv = sp.homeVideoContent()
    print("home:", len(hv["list"]))
    for v in hv["list"][:3]:
        print("  ", v["vod_id"], v["vod_name"][:20], v["vod_remarks"])
    for tid in ("ai-duanju", "ai-manju"):
        c1 = sp.categoryContent(tid, 1)
        c2 = sp.categoryContent(tid, 2)
        print("cate %s: total=%s pagecount=%s p1=%s p2=%s" % (
            tid, c1["total"], c1["pagecount"],
            c1["list"][0]["vod_id"] if c1["list"] else "-",
            c2["list"][0]["vod_id"] if c2["list"] else "-"))
    first = sp.categoryContent("ai-duanju", 1)["list"]
    if first:
        row = sp.detailContent([first[0]["vod_id"]])["list"][0]
        print("detail:", row["vod_name"][:20], "|", row["vod_play_url"][:60])
        toks = row["vod_play_url"].split("#")
        for t in (toks[0], toks[-1]):
            pl = sp.playerContent(row["vod_play_from"], t.split("$")[-1])
            print("play %-6s parse=%s %s" % (t.split("$")[0], pl["parse"],
                                             (pl.get("url") or pl.get("msg"))[:70]))
    sr = sp.searchContent("熟女", False, "1")
    sr2 = sp.searchContent("熟女", False, "2")
    print("search 熟女: total=%s pagecount=%s p1=%s p2=%s" % (
        sr["total"], sr["pagecount"],
        sr["list"][0]["vod_name"][:12] if sr["list"] else "-",
        sr2["list"][0]["vod_name"][:12] if sr2["list"] else "-"))


if __name__ == "__main__":
    if "--unit" in sys.argv:
        _unit()
    else:
        _selftest()
