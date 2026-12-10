# -*- coding: utf-8 -*-
"""
野果短剧（ygdj27.com）· TVBox / FongMi / 影视仓 Python 站源 v1.0  (2026-11-22)
============================================================================
协议还原（HAR 级，全部线上验证）：
  1. 传输：POST https://<host>/api.php/api/<route>，Content-Type form-urlencoded
  2. 公共参数（缺一个都可能 参数错误）：
       bundleId=com.pwa.mater  version=1.3.2  oauth_type=web  language=zh
       via=pwa  oauth_id=trace_id=7d05538c4b8a5e74e82f93c0dab0163c  token=
  3. 响应：{"errcode":0,"timestamp":...,"data":"<base64>","sign":"<md5(sha256(..))>"}
     data 是 AES-128-CBC / PKCS7 密文：
       key = 2acf7e91e9864673   iv = 1c29882d3ddfcfd6
     解开后是 {"data":... , "status":1, "msg":"ok", "crypt":true, ...}
     前端还有 media_key=f5d965df75336270 / media_iv=97b60394abc2fbe1，只用于图片与
     分片二进制，文本接口不需要。
  4. 接口：
       /api/home/homePage      → {top_list:[..], modules:{list:[{id,title,items[]}]}}
       /api/theater/exploreList{page,limit,theme,setting,background,time,recommend}
                               → {total,list[],filters[{key,title,options[]}]}
       /api/theater/tagList   {tag,page,limit} → {total,total_pages,list[]}
       /api/theater/videoRank {page,limit,rank=week|month}
       /api/search/result     {keyword,page,limit} → {total,list[]}
       /api/playlet/detail    {video_id} → episodes[{id,sort,title,access}]
       /api/playlet/play      {episode_id,video_id} → video_url(m3u8+auth_key)
                                                        video_url_h265 / episodeAll[]
  5. 播放：video_url 就是带 auth_key 的 m3u8，parse=0 直出；auth_key 有时效，
     所以 vod_play_url 里存 "集id|剧id"，点播时再换链，不留过期地址。

零第三方依赖：AES 纯 Python（装了 cryptography / pycryptodome 会自动走 C 实现）。
冒烟：python3 yeguo_duanju.py            # 首页/分类/详情/播放 全链路，打印真实回包
      python3 yeguo_duanju.py --selftest # AES 对拍（离线）
      python3 yeguo_duanju.py --search=乱伦
"""
import base64
import collections
import concurrent.futures
import hashlib
import http.client
import http.server
import json
import os
import ssl
import sys
import threading
import time
import urllib.parse

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

try:                                     # 有就用 C 实现，手机端快 30 倍
    from cryptography.hazmat.primitives.ciphers import (
        Cipher as _Cipher, algorithms as _Alg, modes as _Modes)
except Exception:
    _Cipher = None
try:
    from Crypto.Cipher import AES as _PYAES
except Exception:
    _PYAES = None


# ============================== ⓪ 配置 ==============================
class CFG(object):
    NAME = '野果短剧'
    # 主站 + 备用镜像（同一个后端，镜像走 Cloudflare，主站被墙时自动切）
    HOSTS = ('https://ygdj27.com', 'https://874262.wbwoysui.cc')
    API_PATH = '/api.php'
    UA = ('Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36')
    TIMEOUT = 15
    CONNECT_TIMEOUT = 3             # 连接阶段单独限时：镜像被墙时不必按读超时干等
    RETRY = 1                       # 同 host 只补一次，剩下交给换线路
    REQ_MIN_INTERVAL = 0.05

    # ---- 播放加速：m3u8 交给本地 HLS 中转（预取 + 解密 + 秒开） ----
    # 纯 Python AES 解一片 1.7MB 要 8 秒以上，比播放器自己解还慢，这种壳直接走直连
    M3U_PROXY = (_Cipher is not None or _PYAES is not None)
    M3U_PREFETCH = 3                # 每次向前预取几片
    M3U_CACHE = 20                  # 内存里留几片解密后的 ts（一片约 1~2MB）

    # 响应解密：AES-128-CBC / PKCS7
    KEY = b'2acf7e91e9864673'
    IV = b'1c29882d3ddfcfd6'
    # 封面：pic.biacea.cn 返回的是 AES-128-CBC 密文（前端 DecryptImageBuffer 才还原），
    # 直接把 URL 交给播放器只会得到一张裂图，所以本地起代理边下边解。
    MEDIA_KEY = b'f5d965df75336270'
    MEDIA_IV = b'97b60394abc2fbe1'
    IMG_PROXY = True
    IMG_PREFETCH = 12               # 列表出来先把前 N 张解好，滑动不再等
    IMG_MEM = 12                    # 内存里留几张（1MB/张，别贪）
    IMG_DISK_MB = 120               # 磁盘缓存上限，超了按 mtime 删最旧

    COMMON = {
        'bundleId': 'com.pwa.mater',
        'version': '1.3.2',
        'oauth_type': 'web',
        'language': 'zh',
        'via': 'pwa',
        'oauth_id': '7d05538c4b8a5e74e82f93c0dab0163c',
        'trace_id': '7d05538c4b8a5e74e82f93c0dab0163c',
        'token': '',
    }

    PAGE_SIZE = 24
    TAGS = ('乱伦', '人妻', '绿帽', 'NTR', '偷窥', '调教',
            '禁忌', '乡村', '凌辱', '出轨', '换妻', '催眠')
    CACHE = {'home': (300, 4), 'explore': (180, 8), 'cat': (180, 64),
             'dtl': (600, 64), 'play': (90, 128), 'srh': (120, 32)}


# ============================== ① 纯 Python AES-CBC ==============================
def _xtime(a):
    return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1) & 0xff


def _build_tables():
    exp, log = [0] * 510, [0] * 256
    x = 1
    for i in range(255):
        exp[i], log[x] = x, i
        x ^= _xtime(x)                    # ×3，3 是 GF(2^8)* 的生成元
    for i in range(255, 510):
        exp[i] = exp[i - 255]

    def rotl(v, n):
        return ((v << n) | (v >> (8 - n))) & 0xff

    sbox, rsbox = [0] * 256, [0] * 256
    for a in range(1, 256):
        inv = exp[(255 - log[a]) % 255]
        sbox[a] = (inv ^ rotl(inv, 1) ^ rotl(inv, 2) ^ rotl(inv, 3) ^
                   rotl(inv, 4) ^ 0x63) & 0xff
    sbox[0] = 0x63
    for i, v in enumerate(sbox):
        rsbox[v] = i

    def gmul(a, b):
        p = 0
        for _ in range(8):
            if b & 1:
                p ^= a
            a = _xtime(a)
            b >>= 1
        return p

    m9 = [gmul(i, 9) for i in range(256)]
    m11 = [gmul(i, 11) for i in range(256)]
    m13 = [gmul(i, 13) for i in range(256)]
    m14 = [gmul(i, 14) for i in range(256)]
    rcon = [0] * 16
    v = 1
    for i in range(1, 16):
        rcon[i] = v
        v = _xtime(v)
    return sbox, rsbox, (m9, m11, m13, m14), rcon


_SBOX, _RSBOX, (_M9, _M11, _M13, _M14), _RCON = _build_tables()
_KEYS = {}
_KLK = threading.Lock()


def _expand_key(key):
    w = _KEYS.get(key)
    if w is not None:
        return w
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = [_SBOX[b] for b in t[1:] + t[:1]]
            t[0] ^= _RCON[i // nk]
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    with _KLK:
        if len(_KEYS) > 16:
            _KEYS.clear()
        _KEYS[key] = (w, nr)
    return w, nr


def _dec_block(blk, w, nr):
    s = [[blk[r + 4 * c] for c in range(4)] for r in range(4)]
    for c in range(4):
        k = w[nr * 4 + c]
        for r in range(4):
            s[r][c] ^= k[r]
    for rnd in range(nr - 1, 0, -1):
        s[1] = s[1][-1:] + s[1][:-1]
        s[2] = s[2][-2:] + s[2][:-2]
        s[3] = s[3][-3:] + s[3][:-3]
        for r in range(4):
            s[r] = [_RSBOX[b] for b in s[r]]
        base = rnd * 4
        for c in range(4):
            k = w[base + c]
            for r in range(4):
                s[r][c] ^= k[r]
        for c in range(4):
            a0, a1, a2, a3 = s[0][c], s[1][c], s[2][c], s[3][c]
            s[0][c] = _M14[a0] ^ _M11[a1] ^ _M13[a2] ^ _M9[a3]
            s[1][c] = _M9[a0] ^ _M14[a1] ^ _M11[a2] ^ _M13[a3]
            s[2][c] = _M13[a0] ^ _M9[a1] ^ _M14[a2] ^ _M11[a3]
            s[3][c] = _M11[a0] ^ _M13[a1] ^ _M9[a2] ^ _M14[a3]
    s[1] = s[1][-1:] + s[1][:-1]
    s[2] = s[2][-2:] + s[2][:-2]
    s[3] = s[3][-3:] + s[3][:-3]
    for r in range(4):
        s[r] = [_RSBOX[b] for b in s[r]]
    for c in range(4):
        k = w[c]
        for r in range(4):
            s[r][c] ^= k[r]
    return bytes(s[r][c] for c in range(4) for r in range(4))


def _cbc_decrypt(key, iv, data):
    if _Cipher is not None:
        d = _Cipher(_Alg.AES(key), _Modes.CBC(iv)).decryptor()
        return d.update(data) + d.finalize()
    if _PYAES is not None:
        return _PYAES.new(key, _PYAES.MODE_CBC, iv).decrypt(data)
    w, nr = _expand_key(key)
    out = bytearray()
    prev = iv
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        dec = _dec_block(blk, w, nr)
        out += bytes(a ^ b for a, b in zip(dec, prev))
        prev = blk
    return bytes(out)


def _pkcs7_unpad(b):
    if not b:
        return b
    p = b[-1]
    if 1 <= p <= 16 and b[-p:] == bytes([p]) * p:
        return b[:-p]
    return b


def decrypt_payload(b64):
    """响应 data 字段 → 明文 dict。失败返回 {}。"""
    s = str(b64 or '').replace(' ', '+').strip()
    if not s:
        return {}
    try:
        raw = base64.b64decode(s + '=' * (-len(s) % 4))
        raw = raw[:len(raw) // 16 * 16]
        txt = _pkcs7_unpad(_cbc_decrypt(CFG.KEY, CFG.IV, raw))
        return json.loads(txt.decode('utf-8'))
    except Exception as e:
        _log('解密失败:', type(e).__name__, e)
        return {}


# ============================== ② 传输 / 协议 ==============================
def _log(*a):
    try:
        print('[yeguo]', *a)
    except Exception:
        pass


_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE


class _Resp(object):
    def __init__(self, status, body):
        self.status = int(status or 0)
        self.body = body or b''

    @property
    def text(self):
        try:
            return self.body.decode('utf-8')
        except Exception:
            return self.body.decode('gbk', 'replace')


_IMG_MAGIC = {b'\x89PNG\r\n\x1a\n': 'image/png', b'\xff\xd8\xff': 'image/jpeg',
             b'GIF8': 'image/gif', b'RIFF': 'image/webp'}


def _img_kind(b):
    for m, ct in _IMG_MAGIC.items():
        if b[:len(m)] == m:
            return ct
    return ''


def _b64u(txt):
    return base64.urlsafe_b64encode(txt.encode()).decode().rstrip('=')


def _unb64u(tok):
    try:
        return base64.urlsafe_b64decode(tok + '=' * (-len(tok) % 4)).decode()
    except Exception:
        return ''


class ImgProxy(object):
    """127.0.0.1 小 HTTP 服务：拉密文封面 → 解密 → 交给播放器，带内存+磁盘缓存。"""

    def __init__(self):
        self.port = 0
        self._srv = None
        self._mem = {}
        self._lk = threading.Lock()
        self._started = False

    # ---- 取图：远端 → 解密 → 缓存 ----
    def fetch(self, url):
        key = hashlib.sha1(url.encode()).hexdigest()
        with self._lk:
            hit = self._mem.get(key)
        if hit:
            return hit
        path = os.path.join(_cache_dir(), 'img', key[:2], key)
        try:
            with open(path, 'rb') as f:
                data = f.read()
            if data:
                self._remember(key, data)
                return data
        except Exception:
            pass
        u = urllib.parse.urlsplit(url)
        if not u.hostname:
            return b''
        conn = None
        try:
            conn = http.client.HTTPSConnection(u.hostname, timeout=CFG.TIMEOUT,
                                               context=_CTX)
            conn.request('GET', u.path + ('?' + u.query if u.query else ''),
                         headers={'User-Agent': CFG.UA,
                                  'Referer': (CFG.HOSTS[0] + '/'),
                                  'Accept': 'image/*,*/*'})
            r = conn.getresponse()
            raw = r.read()
        except Exception as e:
            _log('取封面失败', u.hostname, type(e).__name__)
            return b''
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        if r.status != 200 or not raw:
            return b''
        data = raw
        if not _img_kind(data):                       # 密文才解，明文图直接放行
            body = raw[:len(raw) // 16 * 16]
            data = _pkcs7_unpad(_cbc_decrypt(CFG.MEDIA_KEY, CFG.MEDIA_IV, body))
            if not _img_kind(data):
                _log('封面解密后不是图片', url[-40:])
                return b''
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + '.%d.tmp' % os.getpid()
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, path)
        except Exception:
            pass
        self._remember(key, data)
        if not hasattr(self, '_n'):
            self._n = 0
        self._n += 1
        if self._n % 20 == 0:
            threading.Thread(target=self._gc_img, daemon=True).start()
        return data

    def _remember(self, key, data):
        with self._lk:
            if len(self._mem) >= CFG.IMG_MEM:
                self._mem.pop(next(iter(self._mem)))
            self._mem[key] = data

    def _gc_img(self):
        """封面单张 ~1MB，翻几页就能吃掉几百兆，超上限按最旧删。"""
        root = os.path.join(_cache_dir(), 'img')
        try:
            files = []
            total = 0
            for d, _, fs in os.walk(root):
                for f in fs:
                    p = os.path.join(d, f)
                    try:
                        st = os.stat(p)
                    except Exception:
                        continue
                    files.append((st.st_mtime, st.st_size, p))
                    total += st.st_size
            limit = CFG.IMG_DISK_MB * 1024 * 1024
            if total <= limit:
                return
            files.sort()
            for _, size, p in files:
                try:
                    os.remove(p)
                    total -= size
                except Exception:
                    pass
                if total <= limit * 0.8:
                    break
        except Exception:
            pass

    # ---- 预热：列表出来就把前 N 张解好，滑动时不再等 ----
    def warm(self, urls):
        urls = [u for u in (urls or []) if u][:CFG.IMG_PREFETCH]

        def run():
            # 串行 12 张要 5 秒左右，并发 4 路后首屏封面基本同时到位
            pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
            try:
                for u in urls:
                    pool.submit(self.fetch, u)
            except Exception:
                pass
            finally:
                pool.shutdown(wait=False)
        try:
            threading.Thread(target=run, daemon=True).start()
        except Exception:
            pass

    # ---- 服务 ----
    def start(self):
        if self._started or not CFG.IMG_PROXY:
            return self.port
        self._started = True
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def do_GET(self):
                self._serve(False)

            def do_HEAD(self):
                self._serve(True)

            def _serve(self, head_only):
                tok = self.path.split('?')[0].rsplit('/', 1)[-1]
                url = _unb64u(tok)
                data = outer.fetch(url) if url else b''
                if not data:
                    self.send_response(404)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                ct = _img_kind(data) or 'application/octet-stream'
                self.send_response(200)
                self.send_header('Content-Type', ct)
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'public, max-age=86400')
                self.end_headers()
                if not head_only:
                    try:
                        self.wfile.write(data)
                    except Exception:
                        pass

        try:
            srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            srv.daemon_threads = True
            self._srv = srv
            self.port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            _log('封面代理 127.0.0.1:%d' % self.port)
        except Exception as e:
            _log('封面代理启动失败:', e)
            self.port = 0
        return self.port

    def url(self, origin):
        if not origin:
            return ''
        if not CFG.IMG_PROXY or not self.port:
            return origin
        return 'http://127.0.0.1:%d/c/%s' % (self.port, _b64u(origin))


class M3uProxy(object):
    """本地 HLS 中转：改写 m3u8、AES-128 分片解密、按序并发预取。

    上游链路是 m3u8 → key → 逐片 ts（每片 AES-128-CBC）。播放器按序拉，首片要等
    key 往返 + 下载 + 解密，中途一片慢就整段卡。这里把解析、取 key、解密、预取全搬到
    本地：playerContent 阶段就备好 playlist 与前几片，播放器请求哪片立刻返回，同时后台
    按序预取后面几片，起播与拖动都不用再等外网。
    """

    def __init__(self, refresh=None):
        self.port = 0
        self._srv = None
        self._pl = {}
        self._seg = collections.OrderedDict()
        self._key = {}
        self._flight = {}
        self._lk = threading.Lock()
        self._pool = None
        self._refresh = refresh
        self._started = False
        self._seq = 0

    # ---- 上游抓取 ----
    def _get(self, url, timeout=None, referer=None):
        conn = None
        try:
            u = urllib.parse.urlsplit(url)
            if u.scheme not in ('http', 'https') or not u.hostname:
                return 0, b''
            t = timeout or CFG.TIMEOUT
            port = u.port or (443 if u.scheme == 'https' else 80)
            if u.scheme == 'https':
                conn = http.client.HTTPSConnection(u.hostname, port, timeout=t, context=_CTX)
            else:
                conn = http.client.HTTPConnection(u.hostname, port, timeout=t)
            path = (u.path or '/') + ('?' + u.query if u.query else '')
            hh = {'User-Agent': CFG.UA, 'Accept': '*/*'}
            if referer:
                hh['Referer'] = referer
            conn.request('GET', path, headers=hh)
            r = conn.getresponse()
            return int(r.status), r.read()
        except Exception as e:
            _log('HLS 取流失败', type(e).__name__, str(e)[:60])
            return 0, b''
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    @staticmethod
    def _attrs(line):
        out = {}
        cur = ''
        quote = False
        for ch in line:
            if ch == '"':
                quote = not quote
                cur += ch
            elif ch == ',' and not quote:
                if '=' in cur:
                    k, v = cur.split('=', 1)
                    out[k.strip().upper()] = v.strip().strip('"')
                cur = ''
            else:
                cur += ch
        if '=' in cur:
            k, v = cur.split('=', 1)
            out[k.strip().upper()] = v.strip().strip('"')
        return out

    @staticmethod
    def _iv(text):
        t = str(text or '').strip().lower()
        if t.startswith('0x'):
            t = t[2:]
        if not t:
            return None
        try:
            return bytes.fromhex(t.rjust(32, '0')[-32:])
        except Exception:
            return None

    def _parse(self, body, base):
        segs, key_uri, key_iv = [], '', None
        seq, dur, endlist, master = 0, 0.0, False, False
        for line in body.splitlines():
            s = line.strip()
            if not s:
                continue
            up = s.upper()
            if up.startswith('#EXT-X-STREAM-INF'):
                master = True
            elif up.startswith('#EXT-X-MEDIA-SEQUENCE:'):
                try:
                    seq = int(s.split(':', 1)[1].strip())
                except Exception:
                    seq = 0
            elif up.startswith('#EXT-X-KEY:'):
                a = self._attrs(s.split(':', 1)[1])
                if (a.get('METHOD') or '').upper() == 'AES-128' and a.get('URI'):
                    key_uri = urllib.parse.urljoin(base, a['URI'])
                    key_iv = self._iv(a.get('IV'))
                else:
                    key_uri, key_iv = '', None
            elif up.startswith('#EXTINF:'):
                try:
                    dur = float(s.split(':', 1)[1].split(',')[0])
                except Exception:
                    dur = 0.0
            elif up.startswith('#EXT-X-ENDLIST'):
                endlist = True
            elif not s.startswith('#'):
                segs.append([urllib.parse.urljoin(base, s), dur, key_uri, key_iv])
                dur = 0.0
        return {'segs': segs, 'seq': seq, 'endlist': endlist, 'master': master}

    # ---- key / 分片 ----
    def _key_of(self, uri):
        if not uri:
            return b''
        with self._lk:
            hit = self._key.get(uri)
        if hit:
            return hit
        st, body = self._get(uri, timeout=min(CFG.TIMEOUT, 6))
        if st != 200 or len(body) < 16:
            return b''
        key = bytes(body[:16])
        with self._lk:
            self._key[uri] = key
        return key

    def _seg_data(self, token, idx):
        with self._lk:
            pl = self._pl.get(token)
        if not pl or idx < 0 or idx >= len(pl['segs']):
            return b''
        ck = '%s|%d' % (token, idx)
        with self._lk:
            hit = self._seg.get(ck)
            if hit is not None:
                self._seg.move_to_end(ck)
                return hit
            event = self._flight.get(ck)
            leader = event is None
            if leader:
                event = threading.Event()
                self._flight[ck] = event
        if not leader:
            event.wait(25)
            with self._lk:
                return self._seg.get(ck) or b''
        try:
            url, _dur, key_uri, iv = pl['segs'][idx]
            key = self._key_of(key_uri)
            st, body = self._get(url, timeout=min(CFG.TIMEOUT, 12), referer=pl.get('ref'))
            if st != 200 or not body:
                # auth_key 过期就是这个表现：重取播放地址，把新 playlist 换进同一 token
                if self._refresh is not None:
                    try:
                        self._refresh(token)
                        with self._lk:
                            pl = self._pl.get(token) or pl
                        url, _dur, key_uri, iv = pl['segs'][idx]
                        key = self._key_of(key_uri)
                        st, body = self._get(url, timeout=min(CFG.TIMEOUT, 12),
                                             referer=pl.get('ref'))
                    except Exception:
                        body = b''
            if st != 200 or not body:
                _log('HLS 分片失败', idx, st)
                return b''
            if key and len(body) >= 16:
                if iv is None:
                    iv = (int(pl.get('seq') or 0) + idx).to_bytes(16, 'big')
                plain = _pkcs7_unpad(_cbc_decrypt(key, iv, body[:len(body) // 16 * 16]))
                if plain:
                    body = plain
            with self._lk:
                self._seg[ck] = body
                while len(self._seg) > CFG.M3U_CACHE:
                    self._seg.popitem(last=False)
            return body
        except Exception as e:
            _log('HLS 分片异常', idx, type(e).__name__)
            return b''
        finally:
            with self._lk:
                self._flight.pop(ck, None)
            event.set()

    def _prefetch(self, token, start, n=None):
        if self._pool is None:
            return
        n = CFG.M3U_PREFETCH if n is None else n
        for i in range(int(start), int(start) + int(n)):
            try:
                self._pool.submit(self._seg_data, token, i)
            except Exception:
                return

    def _gc(self):
        now = time.time()
        with self._lk:
            for k in [k for k, v in self._pl.items() if now - float(v.get('t') or 0) > 7200]:
                self._pl.pop(k, None)
            while len(self._pl) > 8:
                self._pl.pop(next(iter(self._pl)), None)

    # ---- 对外：给一个 m3u8，换成本地 m3u8 ----
    def add(self, url, ep='', vid=''):
        if not CFG.M3U_PROXY or not self.port:
            return url
        try:
            self._gc()
            # 抓 playlist 给短超时：这里是 playerContent 的同步路径，网络抖动时
            # 宁可立刻回落原链，也不能让播放器等满 15 秒（原版只要 400ms）
            st, body = self._get(url, timeout=min(CFG.TIMEOUT, 4))
            if st != 200 or not body:
                _log('HLS playlist 抓取失败，走原链', st)
                return url
            pl = self._parse(body.decode('utf-8', 'replace'), url)
            if pl['master'] or not pl['segs']:
                return url                       # 主列表/异常结构：不代理，交回原链
            pl.update({'url': url, 'ep': str(ep or ''), 'vid': str(vid or ''),
                       'ref': CFG.HOSTS[0] + '/', 't': time.time()})
            with self._lk:
                self._seq += 1
                token = '%08x%04x' % (int(time.time()) & 0xFFFFFFFF, self._seq & 0xFFFF)
                self._pl[token] = pl
            # 只抢首片：首片独占带宽才能最快出声，后面的等播放器开口再补
            self._prefetch(token, 0, 1)
            return 'http://127.0.0.1:%d/p/%s.m3u8' % (self.port, token)
        except Exception as e:
            _log('HLS 代理失败，回落原链', type(e).__name__)
            return url

    def _playlist_text(self, token):
        with self._lk:
            pl = self._pl.get(token)
        if not pl or not pl.get('segs'):
            return b''
        segs = pl['segs']
        dur = 4.0
        for item in segs:
            try:
                dur = max(dur, float(item[1] or 0))
            except Exception:
                continue
        out = ['#EXTM3U', '#EXT-X-VERSION:3', '#EXT-X-PLAYLIST-TYPE:VOD',
               '#EXT-X-TARGETDURATION:%d' % max(1, int(round(dur))),
               '#EXT-X-MEDIA-SEQUENCE:%d' % int(pl.get('seq') or 0)]
        for i, item in enumerate(segs):
            out.append('#EXTINF:%.3f,' % float(item[1] or dur))
            out.append('http://127.0.0.1:%d/s/%s/%d.ts' % (self.port, token, i))
        out.append('#EXT-X-ENDLIST')
        return ('\n'.join(out) + '\n').encode('utf-8')

    # ---- 本地服务 ----
    def start(self):
        if self._started or not CFG.M3U_PROXY:
            return self.port
        self._started = True
        self._pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=6, thread_name_prefix='yg-hls')
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def do_GET(self):
                self._serve()

            def do_HEAD(self):
                self._serve()

            def do_OPTIONS(self):
                self.send_response(204)
                self.send_header('Access-Control-Allow-Origin', '*')
                self.send_header('Access-Control-Allow-Methods', 'GET, HEAD, OPTIONS')
                self.send_header('Access-Control-Allow-Headers', 'Range, Content-Type')
                self.send_header('Content-Length', '0')
                self.end_headers()

            def _send(self, code, ctype, body=b'', extra=None):
                self.send_response(code)
                self.send_header('Content-Type', ctype)
                self.send_header('Access-Control-Allow-Origin', '*')
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                if self.command != 'HEAD' and body:
                    try:
                        self.wfile.write(body)
                    except Exception:
                        pass

            def _serve(self):
                parts = [x for x in self.path.split('?')[0].split('/') if x]
                if not parts:
                    self._send(404, 'text/plain')
                    return
                if parts[0] == 'p' and parts[-1].endswith('.m3u8'):
                    body = outer._playlist_text(parts[-1][:-5])
                    if not body:
                        self._send(404, 'text/plain')
                        return
                    self._send(200, 'application/vnd.apple.mpegurl', body)
                    return
                if parts[0] == 's' and len(parts) >= 3 and parts[-1].endswith('.ts'):
                    token = parts[-2]
                    try:
                        idx = int(parts[-1][:-3])
                    except Exception:
                        self._send(404, 'text/plain')
                        return
                    body = outer._seg_data(token, idx)
                    if not body:
                        self._send(404, 'text/plain')
                        return
                    outer._prefetch(token, idx + 1)      # 播放器往后走，后面几片提前备好
                    self._send(200, 'video/mp2t', body, {'Cache-Control': 'no-store'})
                    return
                self._send(404, 'text/plain')

        for _ in range(3):
            try:
                srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
                srv.daemon_threads = True
                self._srv = srv
                self.port = srv.server_address[1]
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                _log('HLS 代理 127.0.0.1:%d' % self.port)
                break
            except Exception as e:
                _log('HLS 代理启动失败', type(e).__name__)
                self.port = 0
        return self.port


class Api(object):
    """POST /api.php/api/...，自动在 HOSTS 之间切换，响应统一解密。"""

    def __init__(self):
        self.host = None
        self._last = 0.0
        self._lk = threading.Lock()
        self._fail = {}
        self._conns = {}

    # ---- 长连接：握手一次省 1.2s（实测首包 1994ms → 复用 811ms）----
    def _conn(self, hostname):
        # 每线程一条长连接：http.client 的连接不是线程安全的，共享会让并发退化成排队
        key = (hostname, threading.get_ident())
        c = self._conns.get(key)
        if c is None:
            c = http.client.HTTPSConnection(hostname, timeout=CFG.CONNECT_TIMEOUT,
                                            context=_CTX)
            try:
                c.connect()                      # 连接阶段只等 CONNECT_TIMEOUT
                if c.sock is not None:
                    c.sock.settimeout(CFG.TIMEOUT)   # 之后读写仍给足 TIMEOUT
            except Exception:
                try:
                    c.close()
                except Exception:
                    pass
                raise
            self._conns[key] = c
        return c

    def _drop(self, hostname):
        c = self._conns.pop((hostname, threading.get_ident()), None)
        if c is not None:
            try:
                c.close()
            except Exception:
                pass

    def _throttle(self):
        gap = CFG.REQ_MIN_INTERVAL - (time.time() - self._last)
        if gap > 0:
            time.sleep(gap)
        self._last = time.time()

    def raw(self, route, params=None, host=None):
        root = (host or self.host or CFG.HOSTS[0]).rstrip('/')
        base = root + CFG.API_PATH
        q = dict(CFG.COMMON)
        q.update(params or {})
        body = urllib.parse.urlencode(q).encode()
        hh = {'User-Agent': CFG.UA,
              'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
              'Accept': 'application/json, text/plain, */*',
              'Origin': root,
              'Referer': root + '/',
              'Connection': 'keep-alive'}
        u = urllib.parse.urlsplit(base)
        hostname = u.hostname
        path = u.path + route
        last = None
        for attempt in range(CFG.RETRY + 1):
            self._throttle()
            try:
                conn = self._conn(hostname)
                conn.request('POST', path, body=body, headers=hh)
                r = conn.getresponse()
                data = r.read()
                status = r.status
                if r.will_close:
                    self._drop(hostname)
                return _Resp(status, data)
            except Exception as e:
                last = e
                self._drop(hostname)
                if attempt < CFG.RETRY:      # 连接被服务端关掉是常态，立刻重连别睡
                    continue
        _log('请求失败', route, type(last).__name__, last)
        return _Resp(0, b'')

    def call(self, route, params=None):
        hosts = ([self.host] if self.host else []) + \
                [h for h in CFG.HOSTS if h != self.host]
        for h in hosts:
            if self._fail.get(h, 0) > time.time():
                continue
            r = self.raw(route, params, host=h)
            if r.status != 200 or not r.body:
                self._fail[h] = time.time() + 60
                continue
            try:
                j = json.loads(r.text)
            except Exception:
                self._fail[h] = time.time() + 60
                continue
            if self.host != h:
                _log('线路切到', h)
                self.host = h
            inner = decrypt_payload(j.get('data')) if isinstance(j.get('data'), str) else j
            if not inner:
                return {'status': 0, 'msg': 'decrypt failed', 'data': None}
            return inner
        _log('所有线路都不可用', route)
        return {'status': 0, 'msg': 'no host', 'data': None}

    def data(self, route, params=None):
        """返回内层 data；status!=1 时返回 None 并记 msg。"""
        j = self.call(route, params)
        if j.get('status') not in (1, True):
            msg = str(j.get('msg') or '')
            if msg and msg != 'ok':
                _log(route, 'status=%s' % j.get('status'), msg)
            return None
        d = j.get('data')
        return d if d is not None else {}


# ============================== ③ 缓存 ==============================
class TTLCache(object):
    def __init__(self, ttl=60, cap=64):
        self.ttl, self.cap = ttl, cap
        self._d = {}
        self._lk = threading.Lock()

    def get(self, k):
        with self._lk:
            hit = self._d.get(k)
            if hit and time.time() - hit[0] < self.ttl:
                return hit[1]
        return None

    def put(self, k, v):
        with self._lk:
            if len(self._d) >= self.cap:
                self._d.pop(next(iter(self._d)))
            self._d[k] = (time.time(), v)

    def drop(self):
        with self._lk:
            self._d.clear()


_CDIR = {'p': None}


def _cache_dir():
    if _CDIR['p']:
        return _CDIR['p']
    for c in (os.path.join(os.path.dirname(os.path.abspath(__file__)), '.cache'),
              os.path.join('/tmp', 'yeguo_cache')):
        try:
            os.makedirs(c, exist_ok=True)
            _CDIR['p'] = c
            return c
        except Exception:
            continue
    _CDIR['p'] = '/tmp'
    return _CDIR['p']


def _disk_get(name):
    try:
        with open(os.path.join(_cache_dir(), name), 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def _disk_put(name, v):
    try:
        p = os.path.join(_cache_dir(), name)
        tmp = p + '.%d.tmp' % os.getpid()
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(v, f, ensure_ascii=False)
        os.replace(tmp, p)
    except Exception:
        pass


# ============================== ④ 工具 ==============================
def _s(v):
    return ' '.join(str(v if v is not None else '').replace('\u00a0', ' ')
                    .replace('$', ' ').replace('#', ' ').split()).strip()


def _vod(it, pic=None):
    vid = it.get('video_id') or it.get('id') or ''
    cover = str(it.get('cover') or '')
    badge = it.get('app_badge')
    rem = _s(badge.get('text')) if isinstance(badge, dict) else ''
    if not rem:
        rem = _s(it.get('serialize_status_text'))
    return {
        'vod_id': str(vid),
        'vod_name': _s(it.get('title')),
        'vod_pic': (pic or (lambda u: u))(cover),
        'vod_remarks': rem,
        'vod_year': '',
    }


# ============================== ⑤ 站源 ==============================
class Spider(BaseSpider):
    name = CFG.NAME

    def __init__(self):
        self.api = Api()
        self.img = ImgProxy()
        self.m3u = M3uProxy(refresh=self._hls_refresh)
        self.c = {k: TTLCache(v[0], v[1]) for k, v in CFG.CACHE.items()}

    def pic(self, url):
        return self.img.url(str(url or ''))

    # ---------------- TVBox 接口 ----------------
    def getName(self):
        return CFG.NAME

    def getDependence(self):
        return []

    def setExtendInfo(self, extend):
        pass

    def init(self, extend=''):
        if isinstance(extend, str) and extend.strip().startswith('{'):
            try:
                ext = json.loads(extend)
                h = str(ext.get('host') or '').strip()
                if h:
                    CFG.HOSTS = (h.rstrip('/'),) + tuple(
                        x for x in CFG.HOSTS if x != h.rstrip('/'))
            except Exception:
                pass
        self.api.host = CFG.HOSTS[0]
        self.img.start()
        self.m3u.start()
        self._race_host()
        _log('init', CFG.HOSTS[0], 'AES后端', 'cryptography' if _Cipher else
             ('pycryptodome' if _PYAES else 'python'),
             'HLS代理' if self.m3u.port else 'HLS直连')
        return None

    def _race_host(self):
        """并行探两个镜像，谁先回包用谁：主站被墙时不必每次请求都等超时。"""
        def probe(h):
            try:
                r = self.api.raw('/api/home/homePage', {}, host=h)
                if r.status == 200 and r.body:
                    return h
            except Exception:
                pass
            return ''

        hosts = [h for h in CFG.HOSTS if h]
        if len(hosts) < 2:
            return
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=len(hosts))
        futs = []
        try:
            futs = [pool.submit(probe, h) for h in hosts]
            # 首屏只肯等这 2.5 秒：能立刻选出快线路就选，选不出就照旧用默认 host
            for fut in concurrent.futures.as_completed(futs, timeout=2.5):
                try:
                    h = fut.result()
                except Exception:
                    h = ''
                if h:
                    if self.api.host != h:
                        self.api.host = h
                        _log('线路竞速选中', h)
                    for f in futs:
                        f.cancel()
                    break
        except Exception:
            pass
        finally:
            pool.shutdown(wait=False)

    def _hls_refresh(self, token):
        """分片 403（auth_key 过期）时重取播放地址，把新 playlist 塞回同一个 token。"""
        try:
            with self.m3u._lk:
                pl = dict(self.m3u._pl.get(token) or {})
            ep, vid = str(pl.get('ep') or ''), str(pl.get('vid') or '')
            if not ep or not vid:
                return
            d = self.api.data('/api/playlet/play',
                              {'episode_id': ep, 'video_id': vid}) or {}
            url = str(d.get('video_url') or d.get('video_url_h265') or '')
            if not url:
                return
            st, body = self.m3u._get(url)
            if st != 200 or not body:
                return
            new = self.m3u._parse(body.decode('utf-8', 'replace'), url)
            if new['master'] or not new['segs']:
                return
            with self.m3u._lk:
                cur = self.m3u._pl.get(token)
                if not cur:
                    return
                cur['segs'] = new['segs']
                cur['seq'] = new['seq']
                cur['url'] = url
                cur['t'] = time.time()
                for k in [k for k in self.m3u._seg if str(k).startswith(token + '|')]:
                    self.m3u._seg.pop(k, None)
                self.m3u._key.clear()
            _log('HLS 已刷新', token)
        except Exception as e:
            _log('HLS 刷新失败', type(e).__name__)

    # ---------------- 首页 ----------------
    def homeContent(self, filter=False):
        hit = self.c['home'].get('res')
        if hit:
            if not (hit.get('filters') or {}).get('explore'):
                f = self.c['explore'].get('filters') or _disk_get('yeguo_filters.json')
                if f:                       # 筛选项晚到就补挂上去
                    hit = dict(hit)
                    fl = dict(hit.get('filters') or {})
                    fl['explore'] = f
                    hit['filters'] = fl
                    self.c['home'].put('res', hit)
            return hit
        # 首页与筛选项并行发出：串行时多付一个 RTT（实测 ~450ms）
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        f_home = pool.submit(self.api.data, '/api/home/homePage')
        f_filt = pool.submit(self._filters)
        try:
            home = f_home.result() or {}
        except Exception:
            home = {}
        try:
            fexp = f_filt.result() or []
        except Exception:
            fexp = []
        pool.shutdown(wait=False)

        classes = [{'type_id': 'explore', 'type_name': '全部'},
                   {'type_id': 'rank', 'type_name': '榜单'}]
        mods = (home.get('modules') or {}).get('list') or []
        for m in mods:
            if m.get('id') is not None and m.get('title'):
                classes.append({'type_id': 'mod:%s' % m.get('id'),
                                'type_name': _s(m.get('title'))})
        for t in CFG.TAGS:
            classes.append({'type_id': 'tag:%s' % t, 'type_name': t})

        filters = {'rank': [{'key': 'rank', 'name': '周期',
                             'value': [{'n': '周榜', 'v': 'week'},
                                       {'n': '月榜', 'v': 'month'}]}]}
        if fexp:
            filters['explore'] = fexp

        top = home.get('top_list') or []
        res = {'class': classes,
               'list': [_vod(x, self.pic) for x in top],
               'filters': filters}
        self.img.warm([x.get('cover') for x in top])
        self.c['home'].put('res', res)
        return res

    def homeVideoContent(self):
        return {'list': self.homeContent(False).get('list') or []}

    # ---------------- 筛选项（后台加载，不占首页 RTT）----------------
    def _filters(self):
        hit = self.c['explore'].get('filters')
        if hit is not None:
            return hit
        saved = _disk_get('yeguo_filters.json')
        if saved:
            self.c['explore'].put('filters', saved)
            return saved
        self._bg_filters()          # 首次（无落盘）同步拉一次，之后永远走缓存
        return self.c['explore'].get('filters') or []

    def _bg_filters(self):
        try:
            ex = self.api.data('/api/theater/exploreList',
                               {'page': 1, 'limit': CFG.PAGE_SIZE}) or {}
            out = []
            for g in (ex.get('filters') or []):
                opts = [{'n': _s(o.get('name')), 'v': str(o.get('value'))}
                        for o in (g.get('options') or [])]
                if g.get('key') and opts:
                    out.append({'key': g['key'], 'name': _s(g.get('title')),
                                'value': [{'n': '全部', 'v': ''}] + opts})
            if out:
                self.c['explore'].put('filters', out)
                _disk_put('yeguo_filters.json', out)
            if ex.get('list'):
                self.c['explore'].put('page1', ex)
        except Exception as e:
            _log('筛选项加载失败', e)

    # ---------------- 分类 ----------------
    def _mod_items(self, mid):
        home = self.api.data('/api/home/homePage') or {}
        for m in ((home.get('modules') or {}).get('list') or []):
            if str(m.get('id')) == str(mid):
                return m.get('items') or []
        return []

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or 'explore')
        pg = str(pg or '1')
        ext = extend if isinstance(extend, dict) else {}
        if isinstance(extend, str) and extend.strip().startswith('{'):
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        key = '%s|%s|%s' % (tid, pg, json.dumps(ext, sort_keys=True))
        hit = self.c['cat'].get(key)
        if hit:
            return hit

        pagecount, total = 9999, 0
        if tid.startswith('mod:'):
            items = self._mod_items(tid[4:])
            self.img.warm([x.get('cover') for x in items])
            res = {'list': [_vod(x, self.pic) for x in items], 'page': 1,
                   'pagecount': 1, 'limit': len(items) or 1, 'total': len(items)}
            self.c['cat'].put(key, res)
            return res
        if tid == 'rank':
            params = {'page': pg, 'limit': CFG.PAGE_SIZE,
                      'rank': ext.get('rank') or 'week'}
            d = self.api.data('/api/theater/videoRank', params) or {}
        elif tid.startswith('tag:'):
            params = {'tag': tid[4:], 'page': pg, 'limit': CFG.PAGE_SIZE}
            d = self.api.data('/api/theater/tagList', params) or {}
            total = int(d.get('total') or 0)
            pagecount = int(d.get('total_pages') or 0) or \
                max(1, (total + CFG.PAGE_SIZE - 1) // CFG.PAGE_SIZE)
        else:
            params = {'page': pg, 'limit': CFG.PAGE_SIZE}
            for k in ('theme', 'setting', 'background', 'time', 'recommend'):
                v = ext.get(k)
                if v not in (None, '', '0'):
                    params[k] = v
            d = self.api.data('/api/theater/exploreList', params) or {}
            total = int(d.get('total') or 0)
            pagecount = max(1, (total + CFG.PAGE_SIZE - 1) // CFG.PAGE_SIZE)

        raw = d.get('list') or []
        lst = [_vod(x, self.pic) for x in raw]
        self.img.warm([x.get('cover') for x in raw])
        res = {'list': lst, 'page': int(pg),
               'pagecount': int(d.get('total_pages') or pagecount),
               'limit': CFG.PAGE_SIZE, 'total': total or int(d.get('total') or 0)}
        self.c['cat'].put(key, res)
        return res

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids or '')
        vid = vid.split('$$$')[0].split('|')[0].strip()
        key = 'd|%s' % vid
        hit = self.c['dtl'].get(key)
        if hit:
            return hit
        d = self.api.data('/api/playlet/detail', {'video_id': vid}) or {}
        title = _s(d.get('title'))
        eps = d.get('episodes') or []
        names, urls = [], []
        for i, e in enumerate(eps):
            en = _s(e.get('title'))
            if en.startswith(title):
                en = en[len(title):].strip()
            names.append(en or ('第%s集' % (e.get('sort') or i + 1)))
            urls.append('%s|%s' % (e.get('id'), vid))
        if not urls:                          # 详情没给集就退回最新一集
            latest = d.get('current_episode_id') or d.get('continue_episode_id')
            if latest:
                names, urls = ['正片'], ['%s|%s' % (latest, vid)]
        tags = d.get('tags') or []
        vod = {
            'vod_id': vid,
            'vod_name': title,
            'vod_pic': self.pic(d.get('cover')),
            'type_name': ' / '.join(_s(t) for t in tags[:3]),
            'vod_year': '',
            'vod_area': '',
            'vod_remarks': _s(d.get('serialize_status_text')),
            'vod_actor': ', '.join(_s(a.get('name') if isinstance(a, dict) else a)
                                   for a in (d.get('actor_list') or [])[:6]),
            'vod_director': '',
            'vod_content': _s(d.get('description')),
            'vod_play_from': '野果' if urls else '',
            'vod_play_url': '#'.join('%s$%s' % (n, u) for n, u in zip(names, urls)),
        }
        res = {'list': [vod]}
        self.c['dtl'].put(key, res)
        self._prefetch_ep(urls[:1])
        return res

    def _prefetch_ep(self, items):
        """详情页就把首集地址与 HLS 备好：点播放不再等取链那 400ms。"""
        if not items:
            return
        ep, _, vid = str(items[0]).partition('|')
        if not ep or not vid:
            return

        def run():
            try:
                ck = 'p|%s|%s' % (ep, vid)
                url = self.c['play'].get(ck)
                if not url:
                    d = self.api.data('/api/playlet/play',
                                      {'episode_id': ep, 'video_id': vid}) or {}
                    url = str(d.get('video_url') or d.get('video_url_h265') or '')
                    if not url:
                        return
                    self.c['play'].put(ck, url)
                if self.m3u.port:
                    self.m3u.add(url, ep, vid)
            except Exception:
                pass
        try:
            threading.Thread(target=run, daemon=True, name='yg-pre').start()
        except Exception:
            pass

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick=False, pg='1'):
        pg = str(pg or '1')
        ck = 's|%s|%s' % (key, pg)
        hit = self.c['srh'].get(ck)
        if hit:
            return hit
        d = self.api.data('/api/search/result',
                          {'keyword': key, 'page': pg, 'limit': CFG.PAGE_SIZE}) or {}
        raw = d.get('list') or []
        res = {'list': [_vod(x, self.pic) for x in raw]}
        self.img.warm([x.get('cover') for x in raw])
        self.c['srh'].put(ck, res)
        return res

    # ---------------- 播放 ----------------
    def playerContent(self, flag, pid, vipFlags):
        raw = str(pid or '').strip()
        ep, _, vid = raw.partition('|')
        hdr = {'User-Agent': CFG.UA, 'Referer': CFG.HOSTS[0] + '/'}
        ck = 'p|%s' % raw
        url = self.c['play'].get(ck) or ''
        if not url:
            d = self.api.data('/api/playlet/play',
                              {'episode_id': ep, 'video_id': vid}) or {}
            url = str(d.get('video_url') or d.get('video_url_h265') or '')
            if not url and d.get('episodeAll'):
                url = str((d['episodeAll'] or [{}])[0].get('video_url') or '')
            if not url:
                _log('取播放地址失败 ep=%s vid=%s' % (ep, vid))
                return {'parse': 1, 'playUrl': '', 'url': '', 'header': hdr}
            self.c['play'].put(ck, url)
        # m3u8 进本地中转：playlist 与首片在这里就备好，播放器一连上直接起播
        local = url
        try:
            local = self.m3u.add(url, ep, vid)
        except Exception:
            local = url
        return {'parse': 0, 'playUrl': '', 'url': local, 'header': hdr,
                'format': 'application/vnd.apple.mpegurl'}


# ============================== ⑥ 自检 / 冒烟 ==============================
def _selftest():
    ok = [0, 0]

    def chk(name, cond, extra=''):
        ok[0 if cond else 1] += 1
        print('%-30s %-4s %s' % (name, 'PASS' if cond else 'FAIL', extra))

    # FIPS-197 C.1：AES-128 单块解密向量
    key = bytes(range(16))
    ct = bytes.fromhex('69c4e0d86a7b0430d8cdb78070b4c55a')
    pt = bytes.fromhex('00112233445566778899aabbccddeeff')
    w, nr = _expand_key(key)
    chk('AES-128 单块向量', _dec_block(ct, w, nr) == pt)
    chk('S 盒自检', _SBOX[0] == 0x63 and _SBOX[0x53] == 0xed and _RSBOX[0x63] == 0)

    iv = bytes(range(16, 32))
    plain = b'{"code":0,"msg":"\xe9\x87\x8e\xe6\x9e\x9c"}' * 3
    pad = 16 - len(plain) % 16
    padded = plain + bytes([pad]) * pad
    if _Cipher is not None:
        e = _Cipher(_Alg.AES(key), _Modes.CBC(iv)).encryptor()
        blob = e.update(padded) + e.finalize()
    else:
        blob = padded
    got = _pkcs7_unpad(_cbc_decrypt(key, iv, blob))
    chk('CBC+PKCS7 往返', got == plain)
    chk('本机 AES 后端', True, 'cryptography' if _Cipher else
        ('pycryptodome' if _PYAES else 'python'))
    print('\n自检：%d 通过 / %d 失败' % (ok[0], ok[1]))
    return 0 if ok[1] == 0 else 1


def _local_get(url, t=20):
    u = urllib.parse.urlsplit(url)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=t)
    c.request('GET', u.path)
    r = c.getresponse()
    b = r.read()
    ct = r.getheader('Content-Type')
    c.close()
    return r.status, ct, b


def _probe(search=''):
    sp = Spider()
    sp.init('{}')
    t0 = time.time()
    hc = sp.homeContent(False)
    print('首页：分类 %d，列表 %d，%.0f ms' %
          (len(hc.get('class') or []), len(hc.get('list') or []),
           (time.time() - t0) * 1000))
    for c in (hc.get('class') or [])[:12]:
        print('   %-18s %s' % (c['type_id'], c['type_name']))

    if hc['list']:
        pic = hc['list'][0]['vod_pic']
        t0 = time.time()
        st, ct, body = _local_get(pic)
        print('封面 %s\n   %s %s %dB %.0f ms magic=%s' %
              (pic[:70], st, ct, len(body), (time.time() - t0) * 1000,
               body[:4].hex()))
        t0 = time.time()
        st, ct, body = _local_get(pic)
        print('   二次(缓存) %s %dB %.0f ms' % (st, len(body), (time.time() - t0) * 1000))

    t0 = time.time()
    cc = sp.categoryContent('explore', '1', False, {})
    print('分类 全部 p1：%d 条 total=%s %.0f ms' %
          (len(cc['list']), cc.get('total'), (time.time() - t0) * 1000))
    for v in cc['list'][:3]:
        print('   %-24s %s %s' % (v['vod_name'][:24], v['vod_id'], v['vod_remarks']))

    tc = sp.categoryContent('tag:乱伦', '1', False, {})
    print('标签 乱伦 p1：%d 条 total=%s' % (len(tc['list']), tc.get('total')))

    vid = (cc['list'] or [{}])[0].get('vod_id')
    if vid:
        t0 = time.time()
        dt = sp.detailContent([vid])
        v = dt['list'][0]
        eps = (v.get('vod_play_url') or '').count('#') + 1
        print('详情 %s：%s 集=%d %.0f ms' % (vid, v['vod_name'][:20], eps,
                                          (time.time() - t0) * 1000))
        first = (v.get('vod_play_url') or '').split('#')[0]
        if first:
            p = sp.playerContent('野果', first.split('$')[-1], [])
            print('首集：parse=%s url=%s' % (p.get('parse'), str(p.get('url'))[:110]))
    if search:
        t0 = time.time()
        sr = sp.searchContent(search, False, '1')
        print('搜索「%s」：%d 条 %.0f ms' % (search, len(sr['list']),
                                        (time.time() - t0) * 1000))
        for v in sr['list'][:3]:
            print('   %-24s %s' % (v['vod_name'][:24], v['vod_id']))


if __name__ == '__main__':
    argv = sys.argv[1:]
    kv = {}
    for a in argv:
        if a.startswith('--') and '=' in a:
            k, v = a[2:].split('=', 1)
            kv[k] = v
    if '--selftest' in argv:
        raise SystemExit(_selftest())
    _probe(kv.get('search', ''))
