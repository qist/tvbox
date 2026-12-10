# -*- coding: utf-8 -*-
"""
橙果短剧 11.rcaxjbslz.cc(官网 chengguodj.com)—— TVBox 爬虫源
================================================================
实勘(2026-12-02):
- 站点: Nuxt SSR + 站内 API(api2.chengguodj.com), 短剧 12338 部, 30 条/页, 412 页。
- API 一律 POST, 请求体可为空 {}(未签名亦放行, 六端点实测), 响应信封
  {errcode, timestamp, data, sign}, data 为 AES-128-CBC 加密的 JSON。
  密钥 key="2acf7e91e9864673" iv="1c29882d3ddfcfd6" padding=Pkcs7(站内 JS 默认值);
  sign=MD5(SHA256(排序 k=v 串 + sign_key)), sign_key="5589d41f92a597d016b037ac37db243d"。
- 列表: POST /api/v1/dramas?page=&line=&tag=&status=&sort=(hot/new/fav)。
  分类: 5 条内容线 yuanchuang/aiduanju/zhenren/mogai/manju + 15 个题材 tag。
- 详情: POST /api/v1/dramas/{slug} -> episodes[] 全集列表(集号/播放路由)。
- 单集: POST /api/v1/dramas/{slug}/episodes/{ep} -> media.source_url 直链 m3u8
  (hls.ohjzmm.cn, auth_key 时效签名, playerContent 现取现用, 不可缓存)。
  清单为 AES-128 加密 HLS(#EXT-X-KEY, 分片 host 每次轮换), 壳播放器原生支持。
- 搜索: POST /api/v1/search?q=&page= -> data.dramas[], 分页只有 has_more。
- 首页: POST /api/v1/home -> hot 12 条 + 5 频道各 12 条。
- 封面: pic.mmgbaa.cn 直链返回 AES-128-CBC 密文(cover.encrypted=true),
  媒体密钥 key="f5d965df75336270" iv="97b60394abc2fbe1", 解密后为真 JPEG。
  vod_pic 一律走 127.0.0.1:9978 壳代理, localProxy 抓取后解密回真图字节。
播放实测(2026-12-02 沙箱):
- 《我的岳母苏沛真》dj-5a952e2b 第 1 集: ffprobe h264 720x1248 + aac,
  ffmpeg 解 3 秒退出 0; 第 35 集(末集): h264 480x836 + aac, ffmpeg 退出 0。
"""
import re
import json
import hashlib
import base64
import time
import ssl
import urllib.parse
import urllib.request

try:
    from base.spider import Spider
except Exception:
    class Spider(object):
        pass

try:
    import requests
    _HAS_REQUESTS = True
except Exception:
    requests = None
    _HAS_REQUESTS = False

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

def _is_img(data):
    if not data or len(data) < 4:
        return False
    return (data[:2] == b'\xff\xd8' or data[:8] == b'\x89PNG\r\n\x1a\n'
            or data[:4] == b'GIF8' or (data[:4] == b'RIFF' and data[8:12] == b'WEBP'))

# ==================== 站点配置 ====================
SITE_URL = "https://11.rcaxjbslz.cc"
API_BASES = ["https://api2.chengguodj.com", "https://jg-cgdj.yvyjdhr.com"]
API_KEY = "2acf7e91e9864673"
API_IV = "1c29882d3ddfcfd6"
SIGN_KEY = "5589d41f92a597d016b037ac37db243d"
MEDIA_KEY = "f5d965df75336270"
MEDIA_IV = "97b60394abc2fbe1"

_MOBILE_UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"

# 内容线(2026-12-02 API filter_options 实测)
LINES = [
    ("yuanchuang", "橙果原创"),
    ("aiduanju", "AI短剧"),
    ("zhenren", "真人短剧"),
    ("mogai", "AI魔改"),
    ("manju", "AI漫剧"),
]
_LINE_NAMES = dict(LINES)

# 题材 tag(2026-12-02 API filter_options 实测, 顺序按 sort_order)
TAGS = [
    ("tag", "甜宠恋爱"),
    ("xuanhuan", "古装玄幻"),
    ("tag-d2d363", "乱伦精选"),
    ("nixi", "屌丝逆袭"),
    ("chuanyue", "穿越重生"),
    ("tag-06118f", "虐恋情深"),
    ("fuchou", "复仇翻盘"),
    ("tianchong", "霸总激情"),
    ("xuanyi", "惊悚悬疑"),
    ("zhanshen", "末世生存"),
    ("tag-88650e", "战神归来"),
    ("tag-474939", "网红明星"),
    ("dushi", "都市邻里"),
    ("tag-c83717", "校园恋爱"),
    ("tag-120544", "天菜男同"),
]


def _api_sign(env):
    """响应验签: 排序 k=v(除 sign/_ver, data 内空格转 +) + sign_key -> SHA256 -> MD5。"""
    items = []
    for k, v in env.items():
        if k in ('sign', '_ver') or v is None:
            continue
        items.append((k, v))
    items.sort(key=lambda kv: kv[0])
    parts = []
    for k, v in items:
        s = str(v)
        if k == 'data':
            s = s.replace(' ', '+')
        parts.append('%s=%s' % (k, s))
    raw = '&'.join(parts) + SIGN_KEY
    return hashlib.md5(hashlib.sha256(raw.encode('utf-8')).hexdigest().encode('utf-8')).hexdigest()


class Spider(Spider):
    name = "橙果短剧"
    searchable = 1
    quickSearch = 1
    filterable = 1
    changeable = 1

    # 搜索缓存(类级, 壳可能多次实例化 Spider)
    _SEARCH_CACHE = {}
    _SEARCH_CACHE_TTL = 60

    headers = {
        "User-Agent": _MOBILE_UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept-Encoding": "gzip, deflate",
        "Referer": SITE_URL + "/",
        "Origin": SITE_URL,
        "Connection": "keep-alive",
    }

    play_headers = {
        "User-Agent": _MOBILE_UA,
        "Referer": SITE_URL + "/",
        "Accept": "*/*",
    }

    def __init__(self):
        # xhamster 教训: session/host/cdata 必须在 __init__ 预置为 None,
        # 懒取用 is None 判断, __getattr__ 对 _ 开头名字直接 raise。
        self.session = None
        self.host = None
        self.cdata = None
        self._transport = 'requests' if _HAS_REQUESTS else 'urllib'
        self._api_base = None
        self._img_cache = {}
        self._cookies = ""
        # 跨页去重: 记每个分类筛选组合上一页的 vod_id, 翻页时过滤重复项
        self._cat_pagemark = {}
        try:
            super().__init__()
        except Exception:
            pass

    def _get_session(self):
        if self.session is None:
            s = requests.Session()
            s.headers.update(self.headers)
            self.session = s
        return self.session

    def _merge_cookies(self, pairs):
        """合并 k=v 串进 self._cookies。"""
        try:
            cur = {}
            for kv in self._cookies.split('; '):
                if '=' in kv:
                    k, v = kv.split('=', 1)
                    cur[k.strip()] = v
            for kv in pairs:
                if '=' in kv:
                    k, v = kv.split('=', 1)
                    cur[k.strip()] = v
            if cur:
                self._cookies = '; '.join('%s=%s' % (k, v) for k, v in cur.items())
        except Exception:
            pass

    def _harvest_cookies(self, resp):
        """从响应收 Set-Cookie(requests 与 urllib 通用)。"""
        try:
            pairs = []
            if hasattr(resp, 'cookies') and resp.cookies:
                for c in resp.cookies:
                    pairs.append('%s=%s' % (c.name, c.value))
            hdrs = getattr(resp, 'headers', None)
            if hdrs is not None:
                if hasattr(hdrs, 'get_all'):
                    for r in hdrs.get_all('Set-Cookie') or []:
                        pairs.append(r.split(';')[0])
                elif hdrs.get('Set-Cookie'):
                    pairs.append(hdrs.get('Set-Cookie').split(';')[0])
            if pairs:
                self._merge_cookies(pairs)
        except Exception:
            pass

    # ==================== 传输层 ====================
    def _post(self, url, timeout=15):
        """POST 空 JSON 体 {}, 返回 (status, bytes)。requests 优先, urllib 兜底。"""
        body = b'{}'
        headers = dict(self.headers)
        headers['Content-Type'] = 'application/json'
        if self._cookies:
            headers['Cookie'] = self._cookies
        if self._transport == 'requests':
            try:
                r = self._get_session().post(url, data=body, headers=headers,
                                             timeout=timeout, verify=False)
                self._harvest_cookies(r)
                return r.status_code, r.content
            except Exception:
                pass
        try:
            ctx = ssl._create_unverified_context()
            req = urllib.request.Request(url, data=body, headers=headers, method='POST')
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                self._harvest_cookies(resp)
                return resp.status, resp.read()
        except Exception:
            return 0, b''

    def _fetch_bytes(self, url, timeout=15):
        """GET 取字节(封面用)。requests 优先, urllib 兜底。"""
        headers = dict(self.headers)
        headers['Accept'] = 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8'
        if self._cookies:
            headers['Cookie'] = self._cookies
        if self._transport == 'requests':
            try:
                r = self._get_session().get(url, headers=headers, timeout=timeout, verify=False)
                if r.status_code == 200 and r.content:
                    self._harvest_cookies(r)
                    return r.content
            except Exception:
                pass
        try:
            ctx = ssl._create_unverified_context()
            req = urllib.request.Request(url, headers=headers, method='GET')
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                self._harvest_cookies(resp)
                return resp.read()
        except Exception:
            return b''

    # ==================== API 层 ====================
    def _api(self, path):
        """调站内 API, 返回解密后信封内 data 字段(dict)或 None。
        两个 API 域名轮换; 响应验签失败或 success=false 视为失败换下一个。"""
        for base in API_BASES:
            try:
                status, raw = self._post(base + path, timeout=15)
                if status != 200 or not raw:
                    continue
                env = json.loads(raw.decode('utf-8', 'ignore'))
                if not isinstance(env, dict) or not isinstance(env.get('data'), str):
                    continue
                if env.get('sign') and _api_sign(env) != env.get('sign'):
                    continue
                pt = _aes_cbc_decrypt_str(env['data'], API_KEY, API_IV)
                payload = json.loads(pt)
                if not isinstance(payload, dict):
                    continue
                if payload.get('success') is False:
                    continue
                self._api_base = base
                if 'data' in payload:
                    return payload['data']
                return payload
            except Exception:
                continue
        return None

    # ==================== 数据整形 ====================
    def _proxy_base_url(self):
        """代理 base 每次现取 getProxyUrl(), 不缓存。"""
        base = ''
        try:
            fn = getattr(self, 'getProxyUrl', None)
            if callable(fn):
                base = fn() or ''
        except Exception:
            base = ''
        if not base or '://' not in base:
            base = 'http://127.0.0.1:9978/proxy?do=py'
        return base.rstrip('&').rstrip('?')

    def _pic_url(self, url, encrypted=True):
        """加密封面走 9978 壳代理; 明文封面直接回原址。"""
        if not url or not url.startswith('http'):
            return url or ''
        if not encrypted:
            return url
        base = self._proxy_base_url()
        sep = '' if base.endswith('&') or base.endswith('?') else '&'
        b64 = base64.urlsafe_b64encode(url.encode('utf-8')).decode('utf-8')
        return base + sep + 'type=cgcover&url=' + b64

    @staticmethod
    def _b64_to_url(s):
        s = (s or '').strip()
        if not s:
            return ''
        if s.startswith('http'):
            return s
        t = urllib.parse.unquote(s)
        if t.startswith('http'):
            return t
        for fn in (base64.urlsafe_b64decode, base64.b64decode):
            try:
                return fn(t + '=' * (-len(t) % 4)).decode('utf-8')
            except Exception:
                continue
        return ''

    def _card(self, item):
        """列表/搜索/首页条目 -> vod 卡片。"""
        if not isinstance(item, dict):
            return None
        slug = str(item.get('slug') or '')
        if not slug:
            return None
        title = (item.get('title') or '').strip()
        cover = item.get('cover')
        if isinstance(cover, dict):
            pic = cover.get('url') or ''
            enc = bool(cover.get('encrypted'))
        elif isinstance(cover, str):
            pic = cover
            enc = bool(item.get('cover_encrypted'))
        else:
            pic = ''
            enc = False
        total = item.get('total_episodes') or item.get('total_episode_count') or 0
        try:
            total = int(total)
        except Exception:
            total = 0
        latest = item.get('latest_episode_number') or item.get('play_episode_number') or total
        try:
            latest = int(latest)
        except Exception:
            latest = 0
        status = item.get('serial_status') or item.get('status') or ''
        if status == 'completed' or (total and latest and latest >= total):
            remarks = '已完结'
        elif latest:
            remarks = '更新至%s集' % latest
        else:
            remarks = ''
        line = item.get('line') or item.get('channel') or {}
        if isinstance(line, dict):
            line_name = line.get('name') or ''
        elif isinstance(line, str):
            line_name = _LINE_NAMES.get(line, line)
        else:
            line_name = ''
        return {
            'vod_id': slug,
            'vod_name': title,
            'vod_pic': self._pic_url(pic, enc),
            'vod_remarks': remarks,
            'vod_type': line_name,
        }

    def _list_page(self, pg, line, tag, sort, status):
        """分类列表一页, 返回 (items, pagecount, total)。"""
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        q = '/api/v1/dramas?page=%d&sort=%s' % (pg, sort or 'hot')
        if line:
            q += '&line=' + urllib.parse.quote(line)
        if tag:
            q += '&tag=' + urllib.parse.quote(tag)
        if status:
            q += '&status=' + urllib.parse.quote(status)
        data = self._api(q)
        if not isinstance(data, dict):
            return [], 1, 0
        items = []
        for it in data.get('items') or []:
            c = self._card(it)
            if c:
                items.append(c)
        # 全家桶跨页去重: 翻页时过滤掉上一页已出现的项(只对 pg>1 生效)
        mark_key = (line, tag, sort, status)
        if pg > 1:
            prev = self._cat_pagemark.get(mark_key, set())
            if prev:
                items = [c for c in items if c['vod_id'] not in prev]
        self._cat_pagemark[mark_key] = set(c['vod_id'] for c in items)
        pag = data.get('pagination') or {}
        try:
            total_pages = int(pag.get('total_pages') or 1)
        except Exception:
            total_pages = 1
        try:
            total = int(pag.get('total') or 0)
        except Exception:
            total = 0
        return items, max(total_pages, 1), total

    def _diag_list(self, where, err):
        return {'list': [{'vod_id': 'diag', 'vod_name': '【橙果短剧】%s失败: %s' % (where, err),
                          'vod_pic': '', 'vod_remarks': '请返回重试'}],
                'page': 1, 'pagecount': 1, 'limit': 30, 'total': 0}

    def _classes(self):
        classes = [{'type_id': 'all', 'type_name': '全部'}]
        for code, nm in LINES:
            classes.append({'type_id': 'line:' + code, 'type_name': nm})
        for slug, nm in TAGS:
            classes.append({'type_id': 'tag:' + slug, 'type_name': nm})
        return classes

    def _filters(self):
        groups = [
            {'key': 'sort', 'name': '排序', 'value': [
                {'n': '最热', 'v': 'hot'},
                {'n': '最新', 'v': 'new'},
                {'n': '追剧最多', 'v': 'fav'},
            ]},
            {'key': 'status', 'name': '状态', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '连载中', 'v': 'ongoing'},
                {'n': '已完结', 'v': 'completed'},
            ]},
        ]
        return {c['type_id']: groups for c in self._classes()}

    # ==================== 壳入口 ====================
    def homeContent(self, filter=False):
        try:
            data = self._api('/api/v1/home')
            items = []
            seen = set()
            if isinstance(data, dict):
                hot = data.get('hot') or {}
                for it in hot.get('items') or []:
                    c = self._card(it)
                    if c and c['vod_id'] not in seen:
                        seen.add(c['vod_id'])
                        items.append(c)
                for sec in data.get('channel_sections') or []:
                    for it in sec.get('items') or []:
                        c = self._card(it)
                        if c and c['vod_id'] not in seen:
                            seen.add(c['vod_id'])
                            items.append(c)
            if not items:
                items = self._list_page(1, '', '', 'hot', '')[0]
            result = {'class': self._classes(), 'list': items}
            if filter:
                result['filters'] = self._filters()
            return result
        except Exception as e:
            d = self._diag_list('首页', e)
            d['class'] = self._classes()
            return d

    def homeVideoContent(self):
        try:
            data = self._api('/api/v1/home')
            items = []
            if isinstance(data, dict):
                for it in (data.get('hot') or {}).get('items') or []:
                    c = self._card(it)
                    if c:
                        items.append(c)
            if not items:
                items = self._list_page(1, '', '', 'hot', '')[0]
            return {'list': items}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            sort = 'hot'
            status = ''
            if isinstance(extend, dict):
                sort = extend.get('sort') or sort
                status = extend.get('status') or status
            line = ''
            tag = ''
            tid = str(tid or 'all')
            if tid.startswith('line:'):
                line = tid[5:]
            elif tid.startswith('tag:'):
                tag = tid[4:]
            try:
                pg_i = int(pg)
            except Exception:
                pg_i = 1
            items, pagecount, total = self._list_page(pg_i, line, tag, sort, status)
            return {'list': items, 'page': pg_i, 'pagecount': pagecount,
                    'limit': 30, 'total': total}
        except Exception as e:
            return self._diag_list('分类', e)

    def searchContent(self, key, quick=False, pg="1"):
        try:
            key = (key or '').strip()
            if not key:
                return {'list': []}
            try:
                pg_i = int(pg)
            except Exception:
                pg_i = 1
            cache_key = '%s|%s' % (key, pg_i)
            now = time.time()
            hit = self._SEARCH_CACHE.get(cache_key)
            if hit and now - hit[0] < self._SEARCH_CACHE_TTL:
                return hit[1]
            data = self._api('/api/v1/search?q=%s&page=%d' % (urllib.parse.quote(key), pg_i))
            items = []
            has_more = False
            if isinstance(data, dict):
                for it in data.get('dramas') or []:
                    c = self._card(it)
                    if c:
                        items.append(c)
                pag = data.get('pagination') or {}
                has_more = bool(pag.get('dramas_has_more'))
            result = {'list': items, 'page': pg_i,
                      'pagecount': pg_i + 1 if has_more else pg_i,
                      'limit': 30, 'total': len(items)}
            self._SEARCH_CACHE[cache_key] = (now, result)
            return result
        except Exception:
            return {'list': []}

    def detailContent(self, ids):
        try:
            slug = ''
            if isinstance(ids, (list, tuple)) and ids:
                slug = str(ids[0])
            elif isinstance(ids, str):
                slug = ids
            if not slug:
                return {'list': []}
            data = self._api('/api/v1/dramas/' + urllib.parse.quote(slug))
            if not isinstance(data, dict) or not data.get('episodes'):
                return {'list': [{'vod_id': slug, 'vod_name': slug, 'vod_pic': '',
                                  'vod_content': '详情接口未返回剧集, 请返回重试。',
                                  'vod_play_from': '橙果短剧',
                                  'vod_play_url': '重试$%s@@@1' % slug}]}
            title = data.get('title') or ''
            intro = data.get('intro') or ''
            cover = data.get('cover') or {}
            if isinstance(cover, dict):
                pic = cover.get('url') or ''
                enc = bool(cover.get('encrypted'))
            elif isinstance(cover, str):
                pic = cover
                enc = bool(data.get('cover_encrypted'))
            else:
                pic = ''
                enc = False
            channel = data.get('channel') or {}
            line_name = channel.get('name') if isinstance(channel, dict) else ''
            eps = data.get('episodes') or []
            eps_sorted = sorted([e for e in eps if isinstance(e, dict) and e.get('number')],
                                key=lambda e: e.get('number') or 0)
            total = data.get('total_episode_count') or len(eps_sorted)
            latest = eps_sorted[-1].get('number') if eps_sorted else total
            status = data.get('serial_status') or ''
            if status == 'completed':
                remarks = '已完结'
            elif latest:
                remarks = '更新至%s集' % latest
            else:
                remarks = ''
            pub = str(data.get('published_at') or '')
            year = pub[:4] if len(pub) >= 4 and pub[:4].isdigit() else ''
            play_url = '#'.join('第%s集$%s@@@%s' % (e.get('number'), slug, e.get('number'))
                                for e in eps_sorted)
            vod = {
                'vod_id': slug,
                'vod_name': title,
                'vod_pic': self._pic_url(pic, enc),
                'vod_type': line_name,
                'vod_year': year,
                'vod_remarks': remarks,
                'vod_content': intro,
                'vod_play_from': '橙果短剧',
                'vod_play_url': play_url,
            }
            return {'list': [vod]}
        except Exception:
            return {'list': []}

    def playerContent(self, flag, id, vipFlags=None):
        try:
            raw = str(id or '')
            slug, ep = raw, '1'
            if '@@@' in raw:
                slug, ep = raw.split('@@@', 1)
            elif '###' in raw:
                slug, ep = raw.split('###', 1)
            slug = slug.strip()
            try:
                ep = str(int(ep))
            except Exception:
                ep = '1'
            web_url = '%s/play/%s/%s' % (SITE_URL, slug, ep)
            if not slug:
                return {'parse': 1, 'playUrl': '', 'url': '',
                        'format': 'application/x-mpegURL', 'header': dict(self.play_headers)}
            # auth_key 时效签名, 每次播放现取现用, 不缓存
            data = self._api('/api/v1/dramas/%s/episodes/%s' % (urllib.parse.quote(slug), ep))
            url = ''
            if isinstance(data, dict):
                media = data.get('media') or {}
                url = (media.get('source_url') or '').strip()
            if url.startswith('http'):
                return {'parse': 0, 'playUrl': url, 'url': url,
                        'format': 'application/x-mpegURL', 'header': dict(self.play_headers),
                        'size': 0, 'ratio': 100}
            # 取流失败: 回落站内播放页, 壳嗅探 WebView 可播
            return {'parse': 1, 'playUrl': web_url, 'url': web_url,
                    'format': 'application/x-mpegURL', 'header': dict(self.play_headers)}
        except Exception:
            return {'parse': 1, 'playUrl': '', 'url': '',
                    'format': 'application/x-mpegURL', 'header': dict(self.play_headers)}

    # ==================== 封面代理 ====================
    def localProxy(self, param):
        """封面代理: param 多形态全解(dict/JSON/query/裸 b64/裸 URL)。
        抓 pic.mmgbaa.cn 密文 -> 非标准图则 AES-128-CBC(媒体密钥)解密 -> 回真图字节。
        成功 [200, mime, bytes]; 失败 [302, 'image/jpeg', None, {'Location': 原址}]。"""
        url = ''
        if isinstance(param, dict):
            raw = param.get('url') or ''
            if isinstance(raw, list):
                raw = raw[0] if raw else ''
            if raw:
                url = self._b64_to_url(str(raw))
        elif isinstance(param, str) and param:
            s = param.strip()
            if s.startswith('{'):
                try:
                    obj = json.loads(s)
                    raw = obj.get('url') or ''
                    if isinstance(raw, list):
                        raw = raw[0] if raw else ''
                    if raw:
                        url = self._b64_to_url(str(raw))
                except Exception:
                    url = ''
            else:
                m = re.search(r'url=([^&]+)', s)
                if m:
                    url = self._b64_to_url(urllib.parse.unquote(m.group(1)))
                if not url:
                    url = self._b64_to_url(s)
        if not url.startswith('http'):
            return [404, 'text/plain', b'no url']
        hit = self._img_cache.get(url)
        if hit:
            return [200, hit[0], hit[1]]
        raw = self._fetch_bytes(url)
        if not raw:
            return [302, 'image/jpeg', None, {'Location': url}]
        data = raw
        if not _is_img(data):
            try:
                dec = _aes_cbc_decrypt_bytes(data, MEDIA_KEY, MEDIA_IV)
            except Exception:
                dec = b''
            if _is_img(dec):
                data = dec
            else:
                return [302, 'image/jpeg', None, {'Location': url}]
        mime = 'image/jpeg'
        if data[:8] == b'\x89PNG\r\n\x1a\n':
            mime = 'image/png'
        elif data[:4] == b'GIF8':
            mime = 'image/gif'
        elif data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            mime = 'image/webp'
        if len(self._img_cache) > 200:
            self._img_cache.clear()
        self._img_cache[url] = (mime, data)
        return [200, mime, data]

    def proxy(self, param):
        return self.localProxy(param)

    # ==================== 壳协议面 ====================
    def init(self, extend=""):
        return {}

    def getName(self):
        return self.name

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        try:
            if self.session is not None and hasattr(self.session, 'close'):
                self.session.close()
        except Exception:
            pass
        self.session = None
        return {}

    def close(self):
        return self.destroy()

    def getDependence(self):
        return {}

    def __getattr__(self, name):
        # _ 开头直接 raise(防 xhamster 式懒建误判); get 前缀仅映射真实存在的方法;
        # 其余未知方法抛 AttributeError(壳探测用)。
        if name.startswith('_'):
            raise AttributeError(name)
        if name.startswith('get') and len(name) > 3 and name[3].isupper():
            target = name[3:]
            try:
                attr = object.__getattribute__(self, target)
            except AttributeError:
                attr = None
            if attr is not None:
                return attr
        raise AttributeError(name)


_spider = None


def _get_spider():
    global _spider
    if _spider is None:
        _spider = Spider()
    return _spider


# ==================== 模块级函数(双命名兼容) ====================
def init(extend=''):
    return _get_spider().init(extend)


def getName():
    return _get_spider().getName()


def isVideoFormat(url):
    return False


def manualVideoCheck():
    return False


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


def homeContent(filter=False):
    return _get_spider().homeContent(filter)


def homeVideoContent():
    return _get_spider().homeVideoContent()


def categoryContent(tid, pg, filter=False, extend=None):
    return _get_spider().categoryContent(tid, pg, filter, extend)


def detailContent(ids):
    return _get_spider().detailContent(ids)


def searchContent(key, quick=False, pg="1"):
    return _get_spider().searchContent(key, quick, pg)


def playerContent(flag, id, vipFlags=None):
    return _get_spider().playerContent(flag, id, vipFlags)


# ---- get 前缀别名 ----
def getHome(filter=False):
    return _get_spider().homeContent(filter)


def getHomeVod():
    return _get_spider().homeVideoContent()


def getCategory(tid, pg="1", filter=False, extend=None):
    return _get_spider().categoryContent(tid, pg, filter, extend)


def getDetail(ids):
    return _get_spider().detailContent(ids)


def getSearch(key, quick=False, pg="1"):
    return _get_spider().searchContent(key, quick, pg)


def getPlay(flag, id, vipFlags=None):
    return _get_spider().playerContent(flag, id, vipFlags)
