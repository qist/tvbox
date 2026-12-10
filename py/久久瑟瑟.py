# -*- coding: utf-8 -*-
"""
久久瑟瑟 (iegeewiet-4mag.hscwang26y2m.xyz/jlhs) —— 全家桶模板 TVBox 蜘蛛
站: MacCMS, 入口 /jlhs, 分类 /vodtype/{id}/, 分页 /vodtype/{id}-{pg}.html,
    详情 /voddetail/{id}/, 播放 /vodplay/{id}-1-1/, 搜索 /vodsearch/{key}-------------.html
播放: player_aaaa encrypt:0 明文 m3u8 (98jpm3u8.vip), 分段 .ts (98cdn.vip),
    AES-128 标准 HLS (key 98cdn.vip, IV 全零), 壳播放器原生支持, 直链即可, 无需代理重写。
    沙箱实测: ffmpeg 解 12 秒退出 0, ffprobe h264 406x720 + aac。
分类: 站内 59 类全量接入 (萝莉少女/童颜巨乳按规则保留)。
验证: 沙箱壳序 (init/getName/home/分类/搜索/详情/播放) 均实测; 设备 verdict 为准。
本机流服务 + 服务端解密 (KEY 改 NONE, 分段服务端 AES-128-CBC 解密后当明文 TS 回); destroy 不停服。
"""
import re
import json
import base64
import html
import time
import urllib.parse

try:
    import threading
    import socket
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    _HAS_HTTP = True
except Exception:
    _HAS_HTTP = False
    threading = None
    socket = None
    BaseHTTPRequestHandler = object
    ThreadingHTTPServer = object

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        def __init__(self, *a, **k):
            pass
        def getProxyUrl(self):
            return "http://127.0.0.1:9978/proxy?do=py"

UA = "Mozilla/5.0 (Linux; Android 10; NOH-AN01) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
HOST = "https://iegeewiet-4mag.hscwang26y2m.xyz"
ENTRY = HOST + "/jlhs"

# 站内 59 分类 (名, id)
CATEGORIES = [
    ("视频一区", "45"), ("AI短剧", "63"), ("国产精品", "49"), ("日本无码", "50"),
    ("欧美极品", "53"), ("中文字幕", "52"), ("动漫精品", "54"), ("淫欲痴女", "55"),
    ("精品日韩", "51"), ("视频二区", "46"), ("偷拍偷窥", "57"), ("性感人妻", "61"),
    ("网红主播", "64"), ("三级伦理", "62"), ("童颜巨乳", "58"), ("明星换脸", "517"),
    ("SM变态", "56"), ("女优明星", "59"), ("视频三区", "47"), ("国产自拍", "66"),
    ("剧情解说", "68"), ("网曝黑料", "71"), ("萝莉少女", "73"), ("同性世界", "70"),
    ("制服诱惑", "69"), ("网曝吃瓜", "67"), ("门事件", "72"), ("麻豆传媒", "202"),
    ("天美传媒", "205"), ("果冻传媒", "206"), ("91制片厂", "207"), ("蜜桃传媒", "208"),
    ("精东影业", "209"), ("皇家华人", "210"), ("星空传媒", "223"), ("夢乃愛華", "401"),
    ("波多野结衣", "402"), ("河北彩花", "404"), ("桃乃木香奈", "409"), ("相澤南", "412"),
    ("Miru", "414"), ("木下日葵", "419"), ("明里紬", "429"), ("200GANA", "301"),
    ("300MIUM", "302"), ("300MAAN", "308"), ("300NTK", "309"), ("336KNB", "313"),
    ("AARM", "329"), ("DVAJ", "345"), ("MUDR", "326"), ("91沈先生", "501"),
    ("文轩探花", "502"), ("千人斩", "503"), ("李寻欢探花", "509"), ("酒店", "513"),
    ("小宝寻花", "514"), ("午夜寻花", "515"), ("91系列", "516"),
]


def _b64u(s):
    return base64.urlsafe_b64encode(s.encode("utf-8")).decode("ascii").rstrip("=")


def _b64d_u(s):
    try:
        s = (s or "").strip()
        s += "=" * (-len(s) % 4)
        return base64.urlsafe_b64decode(s).decode("utf-8", "ignore")
    except Exception:
        return ""


# ==================== 纯 Python AES-128-CBC(无 Crypto 时兜底) ====================
def _aes_bytes2matrix(data):
    return [list(data[i:i+4]) for i in range(0, 16, 4)]

def _aes_matrix2bytes(matrix):
    return bytes(sum(matrix, []))

def _aes_split_blocks(data, block_size=16):
    return [data[i:i+block_size] for i in range(0, len(data), block_size)]

def _aes_xor_bytes(a, b):
    return bytes(i ^ j for i, j in zip(a, b))

def _aes_unpad(data):
    pad = data[-1]
    if 1 <= pad <= 16:
        return data[:-pad]
    return data

_AES_SBOX = bytes([
    0x63,0x7C,0x77,0x7B,0xF2,0x6B,0x6F,0xC5,0x30,0x01,0x67,0x2B,0xFE,0xD7,0xAB,0x76,
    0xCA,0x82,0xC9,0x7D,0xFA,0x59,0x47,0xF0,0xAD,0xD4,0xA2,0xAF,0x9C,0xA4,0x72,0xC0,
    0xB7,0xFD,0x93,0x26,0x36,0x3F,0xF7,0xCC,0x34,0xA5,0xE5,0xF1,0x71,0xD8,0x31,0x15,
    0x04,0xC7,0x23,0xC3,0x18,0x96,0x05,0x9A,0x07,0x12,0x80,0xE2,0xEB,0x27,0xB2,0x75,
    0x09,0x83,0x2C,0x1A,0x1B,0x6E,0x5A,0xA0,0x52,0x3B,0xD6,0xB3,0x29,0xE3,0x2F,0x84,
    0x53,0xD1,0x00,0xED,0x20,0xFC,0xB1,0x5B,0x6A,0xCB,0xBE,0x39,0x4A,0x4C,0x58,0xCF,
    0xD0,0xEF,0xAA,0xFB,0x43,0x4D,0x33,0x85,0x45,0xF9,0x02,0x7F,0x50,0x3C,0x9F,0xA8,
    0x51,0xA3,0x40,0x8F,0x92,0x9D,0x38,0xF5,0xBC,0xB6,0xDA,0x21,0x10,0xFF,0xF3,0xD2,
    0xCD,0x0C,0x13,0xEC,0x5F,0x97,0x44,0x17,0xC4,0xA7,0x7E,0x3D,0x64,0x5D,0x19,0x73,
    0x60,0x81,0x4F,0xDC,0x22,0x2A,0x90,0x88,0x46,0xEE,0xB8,0x14,0xDE,0x5E,0x0B,0xDB,
    0xE0,0x32,0x3A,0x0A,0x49,0x06,0x24,0x5C,0xC2,0xD3,0xAC,0x62,0x91,0x95,0xE4,0x79,
    0xE7,0xC8,0x37,0x6D,0x8D,0xD5,0x4E,0xA9,0x6C,0x56,0xF4,0xEA,0x65,0x7A,0xAE,0x08,
    0xBA,0x78,0x25,0x2E,0x1C,0xA6,0xB4,0xC6,0xE8,0xDD,0x74,0x1F,0x4B,0xBD,0x8B,0x8A,
    0x70,0x3E,0xB5,0x66,0x48,0x03,0xF6,0x0E,0x61,0x35,0x57,0xB9,0x86,0xC1,0x1D,0x9E,
    0xE1,0xF8,0x98,0x11,0x69,0xD9,0x8E,0x94,0x9B,0x1E,0x87,0xE9,0xCE,0x55,0x28,0xDF,
    0x8C,0xA1,0x89,0x0D,0xBF,0xE6,0x42,0x68,0x41,0x99,0x2D,0x0F,0xB0,0x54,0xBB,0x16,
])

_AES_INV_SBOX = bytes([
    0x52,0x09,0x6A,0xD5,0x30,0x36,0xA5,0x38,0xBF,0x40,0xA3,0x9E,0x81,0xF3,0xD7,0xFB,
    0x7C,0xE3,0x39,0x82,0x9B,0x2F,0xFF,0x87,0x34,0x8E,0x43,0x44,0xC4,0xDE,0xE9,0xCB,
    0x54,0x7B,0x94,0x32,0xA6,0xC2,0x23,0x3D,0xEE,0x4C,0x95,0x0B,0x42,0xFA,0xC3,0x4E,
    0x08,0x2E,0xA1,0x66,0x28,0xD9,0x24,0xB2,0x76,0x5B,0xA2,0x49,0x6D,0x8B,0xD1,0x25,
    0x72,0xF8,0xF6,0x64,0x86,0x68,0x98,0x16,0xD4,0xA4,0x5C,0xCC,0x5D,0x65,0xB6,0x92,
    0x6C,0x70,0x48,0x50,0xFD,0xED,0xB9,0xDA,0x5E,0x15,0x46,0x57,0xA7,0x8D,0x9D,0x84,
    0x90,0xD8,0xAB,0x00,0x8C,0xBC,0xD3,0x0A,0xF7,0xE4,0x58,0x05,0xB8,0xB3,0x45,0x06,
    0xD0,0x2C,0x1E,0x8F,0xCA,0x3F,0x0F,0x02,0xC1,0xAF,0xBD,0x03,0x01,0x13,0x8A,0x6B,
    0x3A,0x91,0x11,0x41,0x4F,0x67,0xDC,0xEA,0x97,0xF2,0xCF,0xCE,0xF0,0xB4,0xE6,0x73,
    0x96,0xAC,0x74,0x22,0xE7,0xAD,0x35,0x85,0xE2,0xF9,0x37,0xE8,0x1C,0x75,0xDF,0x6E,
    0x47,0xF1,0x1A,0x71,0x1D,0x29,0xC5,0x89,0x6F,0xB7,0x62,0x0E,0xAA,0x18,0xBE,0x1B,
    0xFC,0x56,0x3E,0x4B,0xC6,0xD2,0x79,0x20,0x9A,0xDB,0xC0,0xFE,0x78,0xCD,0x5A,0xF4,
    0x1F,0xDD,0xA8,0x33,0x88,0x07,0xC7,0x31,0xB1,0x12,0x10,0x59,0x27,0x80,0xEC,0x5F,
    0x60,0x51,0x7F,0xA9,0x19,0xB5,0x4A,0x0D,0x2D,0xE5,0x7A,0x9F,0x93,0xC9,0x9C,0xEF,
    0xA0,0xE0,0x3B,0x4D,0xAE,0x2A,0xF5,0xB0,0xC8,0xEB,0xBB,0x3C,0x83,0x53,0x99,0x61,
    0x17,0x2B,0x04,0x7E,0xBA,0x77,0xD6,0x26,0xE1,0x69,0x14,0x63,0x55,0x21,0x0C,0x7D,
])

_AES_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)

def _aes_xtime(a):
    return (((a << 1) ^ 0x1B) & 0xFF) if (a & 0x80) else (a << 1)

def _aes_mix_single_column(a):
    t = a[0] ^ a[1] ^ a[2] ^ a[3]
    u = a[0]
    a[0] ^= t ^ _aes_xtime(a[0] ^ a[1])
    a[1] ^= t ^ _aes_xtime(a[1] ^ a[2])
    a[2] ^= t ^ _aes_xtime(a[2] ^ a[3])
    a[3] ^= t ^ _aes_xtime(a[3] ^ u)

def _aes_inv_mix_columns(s):
    for i in range(4):
        u = _aes_xtime(_aes_xtime(s[i][0] ^ s[i][2]))
        v = _aes_xtime(_aes_xtime(s[i][1] ^ s[i][3]))
        s[i][0] ^= u
        s[i][1] ^= v
        s[i][2] ^= u
        s[i][3] ^= v
    _aes_mix_single_column(s[0])
    _aes_mix_single_column(s[1])
    _aes_mix_single_column(s[2])
    _aes_mix_single_column(s[3])

class _PureAES:
    def __init__(self, master_key):
        self.n_rounds = 10
        self._key_matrices = self._expand_key(master_key)

    def _expand_key(self, master_key):
        key_columns = _aes_bytes2matrix(master_key)
        i = 1
        while len(key_columns) < 44:
            word = list(key_columns[-1])
            if len(key_columns) % 4 == 0:
                word.append(word.pop(0))
                word = [_AES_SBOX[b] for b in word]
                word[0] ^= _AES_RCON[i - 1]
                i += 1
            word = _aes_xor_bytes(word, key_columns[-4])
            key_columns.append(word)
        return [key_columns[4*i:4*(i+1)] for i in range(len(key_columns) // 4)]

    def _decrypt_block(self, ciphertext):
        assert len(ciphertext) == 16
        state = _aes_bytes2matrix(ciphertext)
        self._add_round_key(state, self._key_matrices[-1])
        self._inv_shift_rows(state)
        self._inv_sub_bytes(state)
        for i in range(self.n_rounds - 1, 0, -1):
            self._add_round_key(state, self._key_matrices[i])
            _aes_inv_mix_columns(state)
            self._inv_shift_rows(state)
            self._inv_sub_bytes(state)
        self._add_round_key(state, self._key_matrices[0])
        return _aes_matrix2bytes(state)

    def _add_round_key(self, s, k):
        for i in range(4):
            for j in range(4):
                s[i][j] ^= k[i][j]

    def _inv_shift_rows(self, s):
        s[0][1], s[1][1], s[2][1], s[3][1] = s[3][1], s[0][1], s[1][1], s[2][1]
        s[0][2], s[1][2], s[2][2], s[3][2] = s[2][2], s[3][2], s[0][2], s[1][2]
        s[0][3], s[1][3], s[2][3], s[3][3] = s[1][3], s[2][3], s[3][3], s[0][3]

    def _inv_sub_bytes(self, s):
        for i in range(4):
            for j in range(4):
                s[i][j] = _AES_INV_SBOX[s[i][j]]

    def decrypt_cbc(self, ciphertext, iv):
        ciphertext = base64.b64decode(ciphertext) if isinstance(ciphertext, str) else ciphertext
        iv = iv if isinstance(iv, bytes) else iv.encode('utf-8')
        blocks = []
        previous = iv
        for block in _aes_split_blocks(ciphertext):
            blocks.append(_aes_xor_bytes(previous, self._decrypt_block(block)))
            previous = block
        return _aes_unpad(b''.join(blocks))

try:
    from Crypto.Cipher import AES as _CryptoAES
    from Crypto.Util.Padding import unpad as _crypto_unpad
    _HAS_CRYPTO = True
except Exception:
    _CryptoAES = None
    _HAS_CRYPTO = False

def _aes_cbc_decrypt_bytes(data, key, iv):
    """AES-128-CBC 解密, 返回 bytes(去 Pkcs7 填充)。data 可为 bytes 或 base64 str。"""
    if isinstance(data, str):
        data = base64.b64decode(data.replace(' ', '+'))
    key_b = key.encode('utf-8') if isinstance(key, str) else key
    iv_b = iv.encode('utf-8') if isinstance(iv, str) else iv
    if _HAS_CRYPTO:
        cipher = _CryptoAES.new(key_b, _CryptoAES.MODE_CBC, iv_b)
        return _crypto_unpad(cipher.decrypt(data), 16)
    return _PureAES(key_b).decrypt_cbc(data, iv_b)

def _aes_cbc_decrypt_str(data, key, iv):
    return _aes_cbc_decrypt_bytes(data, key, iv).decode('utf-8')

def _aes_cbc_decrypt_raw(data, key, iv):
    """AES-128-CBC 解密(不去填充, 供 HLS 分片服务端解密用; 长度非 16 倍数时只解完整块)。"""
    key_b = key if isinstance(key, bytes) else key.encode('utf-8')
    iv_b = iv if isinstance(iv, bytes) else iv.encode('utf-8')
    n = len(data) - (len(data) % 16)
    data = data[:n]
    if not data:
        return b''
    if _HAS_CRYPTO:
        return _CryptoAES.new(key_b, _CryptoAES.MODE_CBC, iv_b).decrypt(data)
    aes = _PureAES(key_b)
    out = []
    prev = iv_b
    for block in _aes_split_blocks(data):
        out.append(_aes_xor_bytes(prev, aes._decrypt_block(block)))
        prev = block
    return b''.join(out)

class _ProxyHandler(BaseHTTPRequestHandler):
    """本机流服务: 重写 m3u8, 把 .jpg 分段改走 .ts, key 也代理。"""
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/octet-stream"):
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            if body:
                self.wfile.write(body)
        except Exception:
            pass

    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            sp = getattr(self.server, "spider_ref", None)
            if sp is None:
                self._send(500, b"")
                return
            if parsed.path == "/play.m3u8":
                m3u8_url = _b64d_u((qs.get("url") or [""])[0])
                ref = (qs.get("ref") or [""])[0]
                referer = _b64d_u(ref) if ref else ""
                text = sp._fetch_text(m3u8_url, referer)
                if text is None:
                    self._send(502, b"")
                    return
                # 取 key 并缓存 (供分段服务端解密用)
                try:
                    ku = sp._extract_key_url(text, m3u8_url)
                    if ku:
                        kb = sp._fetch_bytes(ku, None)
                        if kb and len(kb) == 16:
                            sp._hls_key = kb
                            sp._hls_key_url = ku
                except Exception:
                    pass
                body = sp._local_rewrite_m3u8(text, m3u8_url).encode("utf-8")
                self._send(200, body, "application/vnd.apple.mpegurl")
            elif parsed.path.startswith("/seg/") and parsed.path.endswith(".ts"):
                seg_url = _b64d_u((qs.get("u") or [""])[0])
                data = sp._fetch_bytes(seg_url, self.headers.get("Range"))
                if data is None:
                    self._send(502, b"")
                    return
                # 服务端解密: 非 TS (无 0x47) 且有 key, AES-128-CBC 解密 (IV 全零) 后当明文回
                try:
                    key = getattr(sp, "_hls_key", None)
                    if key and len(data) >= 16 and data[0] != 0x47:
                        dec = _aes_cbc_decrypt_raw(data, key, b"\x00" * 16)
                        if dec and dec[0] == 0x47:
                            data = dec
                except Exception:
                    pass
                self._send(200, data, "video/mp2t")
            elif parsed.path == "/key":
                key_url = _b64d_u((qs.get("u") or [""])[0])
                data = sp._fetch_bytes(key_url, None)
                if data is None:
                    self._send(502, b"")
                    return
                self._send(200, data, "application/octet-stream")
            else:
                self._send(404, b"")
        except Exception:
            try:
                self._send(500, b"")
            except Exception:
                pass


def _clean(s):
    if not s:
        return ""
    s = html.unescape(s)
    s = s.replace("\xa0", " ").replace("\u3000", " ")
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _abs_url(u):
    if not u:
        return ""
    u = u.strip()
    if u.startswith("http"):
        return u
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("/"):
        return HOST + u
    return HOST + "/" + u


class Spider(_BaseSpider):
    searchable = 1
    quickSearch = 1
    filterable = 1
    changeable = 1

    def __init__(self):
        self.session = None
        self.host = HOST
        self.cdata = None
        self._last_err = ""
        self._proxy_url = None
        self._proxy_server = None
        self._hls_key = None
        self._hls_key_url = ""
        self._last_err = ""
        self._search_cache = {}
        self._search_cache_t = 0

    # ---------------- 协议面 ----------------
    def init(self, extend=""):
        try:
            if isinstance(extend, str) and extend:
                try:
                    self.cdata = json.loads(extend)
                except Exception:
                    self.cdata = None
        except Exception:
            pass
        return {"code": 0, "msg": "ok"}

    def getName(self):
        return "久久瑟瑟"

    def isVideoFormat(self, url):
        if not url:
            return False
        u = url.lower()
        return u.endswith(".m3u8") or u.endswith(".mp4") or ".m3u8?" in u or ".mp4?" in u

    def manualVideoCheck(self):
        return True

    def destroy(self):
        try:
            if self.session is not None:
                self.session.close()
        except Exception:
            pass
        self.session = None
        return True

    def close(self):
        return self.destroy()

    def getDependence(self):
        return []

    def proxy(self, param):
        return [404, "text/plain", b""]

    def localProxy(self, param):
        return [404, "text/plain", b""]

    def __getattr__(self, name):
        raise AttributeError(name)

    # ---------------- 传输 ----------------
    def _headers(self, referer=None):
        h = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }
        if referer:
            h["Referer"] = referer
        return h

    def _sess(self):
        if self.session is None:
            if requests is not None:
                s = requests.Session()
                s.headers.update(self._headers())
                self.session = s
            else:
                self.session = False
        return self.session if self.session else None

    def _fetch(self, url, referer=None, timeout=20):
        try:
            s = self._sess()
            if s:
                r = s.get(url, headers=self._headers(referer), timeout=timeout, verify=False)
                if r.status_code == 200:
                    return r.text
                self._last_err = "HTTP %s" % r.status_code
                return None
            import ssl
            import urllib.request
            ctx = ssl._create_unverified_context()
            req = urllib.request.Request(url, headers=self._headers(referer))
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception as e:
            self._last_err = str(e)[:100]
            return None

    # ---------------- 解析 ----------------
    # ---------------- 本机流服务 ----------------
    def _fetch_text(self, url, referer=None, timeout=20):
        try:
            s = self._sess()
            if s:
                r = s.get(url, headers=self._headers(referer), timeout=timeout, verify=False)
                if r.status_code == 200:
                    return r.text
                return None
            import ssl
            import urllib.request
            ctx = ssl._create_unverified_context()
            req = urllib.request.Request(url, headers=self._headers(referer))
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception:
            return None

    def _fetch_bytes(self, url, range_hdr=None, timeout=30):
        # requests 优先; urllib 遇 IncompleteRead 取 partial 再 Range 续取
        try:
            s = self._sess()
            if s:
                h = self._headers()
                if range_hdr:
                    h["Range"] = range_hdr
                r = s.get(url, headers=h, timeout=timeout, verify=False)
                if r.status_code in (200, 206):
                    return r.content
                return None
            import ssl
            import urllib.request
            import http.client
            ctx = ssl._create_unverified_context()
            h = self._headers()
            if range_hdr:
                h["Range"] = range_hdr
            req = urllib.request.Request(url, headers=h)
            try:
                with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                    return resp.read()
            except http.client.IncompleteRead as e:
                part = e.partial or b""
                try:
                    h2 = dict(h)
                    h2["Range"] = "bytes=%d-" % len(part)
                    req2 = urllib.request.Request(url, headers=h2)
                    with urllib.request.urlopen(req2, timeout=timeout, context=ctx) as resp2:
                        return part + resp2.read()
                except Exception:
                    return part or None
        except Exception:
            return None

    def _local_rewrite_m3u8(self, text, base_url):
        # 本机服务重写: KEY 改 NONE (分段服务端解密后当明文回), 分段改 /seg/<n>.ts?u=<b64>
        base = self._ensure_proxy() or ""
        out = []
        n = 0
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("#EXT-X-KEY"):
                out.append("#EXT-X-KEY:METHOD=NONE")
            elif s and not s.startswith("#"):
                seg_url = urllib.parse.urljoin(base_url, s)
                out.append("%s/seg/%05d.ts?u=%s" % (base, n, _b64u(seg_url)))
                n += 1
            else:
                out.append(line)
        return "\n".join(out) + "\n"

    def _local_play_url(self, m3u8_url, referer):
        # 本机流服务地址 (v7: 回归本机服务, 壳 9978 代理设备端不通)
        base = self._ensure_proxy()
        if not base:
            return m3u8_url
        ref = ("&ref=" + _b64u(referer)) if referer else ""
        return "%s/play.m3u8?url=%s%s" % (base, _b64u(m3u8_url), ref)

    def _extract_key_url(self, text, base_url):
        # 从 m3u8 里取第一个 AES-128 的 key 地址 (相对地址按 m3u8 地址补全)
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("#EXT-X-KEY") and "AES-128" in s:
                m = re.search(r'URI="([^"]+)"', s)
                if m:
                    return urllib.parse.urljoin(base_url, m.group(1))
        return ""

    def _ensure_proxy(self):
        if getattr(self, "_proxy_url", None):
            return self._proxy_url
        if not _HAS_HTTP:
            return None
        for port in range(18080, 18130):
            try:
                srv = ThreadingHTTPServer(("127.0.0.1", port), _ProxyHandler)
                srv.spider_ref = self
                t = threading.Thread(target=srv.serve_forever, daemon=True)
                t.start()
                self._proxy_server = srv
                self._proxy_url = "http://127.0.0.1:%d" % port
                return self._proxy_url
            except Exception:
                continue
        return None


    def _parse_list(self, html_text):
        # 卡片: <li><a class="thumbnail" href="/voddetail/{id}/" title="..."><img src/data-original alt="...">
        # 先切 <a class="thumbnail" ...>...</a> 块, 再在块内分别取 title/alt 与图 (避免非贪婪可选组吞属性)
        out = []
        seen = set()
        for m in re.finditer(r'<a class="thumbnail" href="(/voddetail/\d+/)"(.*?)</a>', html_text, re.S):
            href, block = m.group(1), m.group(2)
            vid = re.search(r"/voddetail/(\d+)/", href)
            if not vid:
                continue
            vid = vid.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            # 标题: a 标签 title 优先, 否则 img alt
            tm = re.search(r'title="([^"]*)"', m.group(0))
            name = _clean(tm.group(1)) if tm else ""
            if not name:
                am = re.search(r'alt="([^"]*)"', block)
                name = _clean(am.group(1)) if am else ""
            if not name:
                continue
            # 封面: img data-original 优先, 否则 src
            pic = ""
            pm = re.search(r'data-original="([^"]+)"', block)
            if pm:
                pic = pm.group(1)
            else:
                sm = re.search(r'src="([^"]+)"', block)
                if sm:
                    pic = sm.group(1)
            pic = _abs_url(pic)
            if "placeholder" in pic or "loading" in pic or "lazy" in pic:
                pic = ""
            out.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": "",
            })
        return out

    def _diag(self, where):
        return [{
            "vod_id": "diag:%s" % where,
            "vod_name": "取数失败: %s (%s)" % (where, self._last_err or "站不可达"),
            "vod_pic": "",
            "vod_remarks": "请检查网络后重试",
        }]

    # ---------------- 壳子入口 ----------------
    def homeContent(self, filter=False):
        cats = [{"type_id": tid, "type_name": name} for name, tid in CATEGORIES]
        html_text = self._fetch(ENTRY, referer=HOST + "/")
        if not html_text:
            return {"code": 0, "msg": "ok", "class": cats, "list": self._diag("首页")}
        lst = self._parse_list(html_text)
        if not lst:
            lst = self._diag("首页解析为空")
        return {"code": 0, "msg": "ok", "class": cats, "list": lst}

    def homeVideo(self):
        return self.homeContent(False)

    def categoryContent(self, tid, pg, filter=False, extend=None):
        tid = str(tid)
        pg = int(pg) if str(pg).isdigit() else 1
        if pg <= 1:
            url = "%s/vodtype/%s/" % (HOST, tid)
        else:
            url = "%s/vodtype/%s-%s.html" % (HOST, tid, pg)
        html_text = self._fetch(url, referer=ENTRY)
        if not html_text:
            return {"code": 0, "msg": "ok", "page": pg, "pagecount": 1, "limit": 20, "total": 0, "list": self._diag("分类%s" % tid)}
        lst = self._parse_list(html_text)
        if not lst:
            return {"code": 0, "msg": "ok", "page": pg, "pagecount": 1, "limit": 20, "total": 0, "list": self._diag("分类%s解析为空" % tid)}
        return {"code": 0, "msg": "ok", "page": pg, "pagecount": 9999, "limit": 20, "total": 9999, "list": lst}

    def detailContent(self, ids, **kwargs):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids)
        vid = re.sub(r"\D", "", vid)
        if not vid:
            return {"code": 0, "msg": "ok", "list": []}
        if vid.startswith("diag:"):
            return {"code": 0, "msg": "ok", "list": []}
        url = "%s/voddetail/%s/" % (HOST, vid)
        html_text = self._fetch(url, referer=ENTRY)
        if not html_text:
            return {"code": 0, "msg": "ok", "list": [{
                "vod_id": vid, "vod_name": vid, "vod_pic": "",
                "vod_play_from": "在线播放",
                "vod_play_url": "播放$%s/vodplay/%s-1-1/" % (HOST, vid),
                "vod_content": "详情取数失败: %s" % (self._last_err or "站不可达"),
            }]}
        m = re.search(r"<h1[^>]*>(.*?)</h1>", html_text, re.S)
        name = _clean(m.group(1)) if m else vid
        pic = ""
        pm = re.search(r'(https://[^"\']+/upload/vod/[^"\']+\.(?:jpg|jpeg|png|webp))', html_text)
        if pm:
            pic = pm.group(1)
        # 分类名
        type_name = ""
        tm = re.search(r'<a href="/vodtype/\d+/"[^>]*>([^<]{1,20})</a>', html_text)
        if tm:
            type_name = _clean(tm.group(1))
        return {"code": 0, "msg": "ok", "list": [{
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "type_name": type_name,
            "vod_play_from": "在线播放",
            "vod_play_url": "播放$%s/vodplay/%s-1-1/" % (HOST, vid),
            "vod_content": name,
        }]}

    def searchContent(self, key, quick=False, pg="1"):
        key = (key or "").strip()
        if not key:
            return {"code": 0, "msg": "ok", "page": 1, "pagecount": 1, "limit": 20, "total": 0, "list": []}
        pg = int(pg) if str(pg).isdigit() else 1
        cache_key = "%s|%s" % (key, pg)
        now = time.time()
        if cache_key in self._search_cache and now - self._search_cache_t < 60:
            return self._search_cache[cache_key]
        q = urllib.parse.quote(key)
        url = "%s/vodsearch/%s-------------.html" % (HOST, q)
        html_text = self._fetch(url, referer=ENTRY)
        if not html_text:
            return {"code": 0, "msg": "ok", "page": pg, "pagecount": 1, "limit": 20, "total": 0, "list": self._diag("搜索")}
        lst = self._parse_list(html_text)
        res = {"code": 0, "msg": "ok", "page": pg, "pagecount": 9999, "limit": 20, "total": 9999, "list": lst}
        self._search_cache = {cache_key: res}
        self._search_cache_t = now
        return res

    def playerContent(self, flag, id, vipFlags=None):
        # 壳子可能传整行原样: 先抽 http 地址或剥 名$ 前缀
        pid = (id or "").strip()
        mhttp = re.search(r"https?://[^\s\"'#]+", pid)
        if mhttp and ("$" in pid):
            pid = mhttp.group(0)
        elif "$" in pid:
            head, _, tail = pid.partition("$")
            if "=" not in head and "&" not in head and "||" not in head:
                pid = tail.strip()
        if pid.startswith("diag:"):
            return {"parse": 0, "playUrl": "", "url": "", "header": {"User-Agent": UA}}
        play_url = pid if pid.startswith("http") else _abs_url(pid)
        html_text = self._fetch(play_url, referer=ENTRY)
        if not html_text:
            return {"parse": 1, "playUrl": "", "url": play_url, "header": {"User-Agent": UA}}
        # 1) player_aaaa (花括号配对取 JSON)
        pa = None
        m = re.search(r"player_aaaa\s*=\s*\{", html_text)
        if m:
            start = m.end() - 1
            depth = 0
            in_str = False
            esc = False
            end = -1
            for i in range(start, len(html_text)):
                ch = html_text[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                else:
                    if ch == '"':
                        in_str = True
                    elif ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            end = i + 1
                            break
            if end > start:
                try:
                    pa = json.loads(html_text[start:end])
                except Exception:
                    pa = None
        if isinstance(pa, dict):
            try:
                enc = int(pa.get("encrypt", 0) or 0)
                raw = (pa.get("url") or "").strip()
                if raw:
                    if enc == 1:
                        raw = urllib.parse.unquote(raw)
                    elif enc == 2:
                        try:
                            raw = urllib.parse.unquote(base64.b64decode(raw).decode("utf-8", "ignore"))
                        except Exception:
                            try:
                                raw = base64.b64decode(urllib.parse.unquote(raw)).decode("utf-8", "ignore")
                            except Exception:
                                pass
                    raw = raw.strip()
                    if raw:
                        raw = _abs_url(raw)
                        # v4: 本机流服务 + 服务端解密 (播放器不再取 key, 只收明文 TS)
                        return {"parse": 0, "playUrl": "", "url": self._local_play_url(raw, play_url), "header": {"User-Agent": UA}}
            except Exception:
                pass
        # 2) 页内直链
        for mm in re.finditer(r"https?://[^\s\"'<>]+\.(?:m3u8|mp4)(?:[?#][^\s\"'<>]*)?", html_text):
            u = mm.group(0).rstrip(".,;")
            if "player" not in u.lower() and "dplayer" not in u.lower():
                return {"parse": 0, "playUrl": "", "url": self._local_play_url(u, play_url), "header": {"User-Agent": UA}}
        # 3) 兜底嗅探
        return {"parse": 1, "playUrl": "", "url": play_url, "header": {"User-Agent": UA}}


# 模块级转发 (双兼容)
_spider = None


def _get_spider():
    global _spider
    if _spider is None:
        _spider = Spider()
    return _spider


def init(extend=""):
    return _get_spider().init(extend)


def getName():
    return _get_spider().getName()


def homeContent(filter=False):
    return _get_spider().homeContent(filter)


def homeVideo():
    return _get_spider().homeVideo()


def categoryContent(tid, pg, filter=False, extend=None):
    return _get_spider().categoryContent(tid, pg, filter, extend)


def detailContent(ids, **kwargs):
    return _get_spider().detailContent(ids, **kwargs)


def searchContent(key, quick=False, pg="1"):
    return _get_spider().searchContent(key, quick, pg)


def playerContent(flag, id, vipFlags=None):
    return _get_spider().playerContent(flag, id, vipFlags)


def destroy():
    return _get_spider().destroy()


def close():
    return _get_spider().close()


def getDependence():
    return _get_spider().getDependence()


def proxy(param):
    return _get_spider().proxy(param)


def localProxy(param):
    return _get_spider().localProxy(param)
