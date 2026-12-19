# -*- coding: utf-8 -*-
#__STAMP__v1
# ============================================================
# 声明：本代码脚本为公开网站收集制作，未收取任何费用，仅供编程测试使用，
# 严禁转载传播，如果你在使用请务必24小时内删除，造成任何损失，概不负责。
# （作者：tg傳説）
# ============================================================
_ZD = ("声明：本代码脚本为公开网站收集制作，未收取任何费用，"
       "仅供编程" "测试使用，" "严禁" "转载传播，"
       "如果你在使用请务必24小时" "内删除，" "造成任何损失，" "概" "不负责。")
_ZD_K = ("#" + "__STAMP__v1", "仅供" "编程测试使用", "严禁" "转载传播",
         "24小时" "内删除", "概" "不负责")


def _zd_guard(_c=[]):
    if _c:
        return
    try:
        _p = globals().get("__file__") or ""
        if not _p:
            return
        with open(_p, "r", encoding="utf-8", errors="ignore") as _f:
            _h = _f.read(4096)
        for _k in _ZD_K:
            if _k not in _h:
                raise RuntimeError(_ZD)
        _c.append(1)
    except RuntimeError:
        raise
    except Exception:
        return


class _ZDBase(object):
    def __init__(self, *a, **k):
        _zd_guard()
        try:
            super().__init__(*a, **k)
        except Exception:
            pass


_zd_guard()

"""瓜子影视 · 四壳通用蜘蛛（全新重写版 v3 · 起播失败根因修复）

本文件是独立实现，不复用任何旧脚本代码，也不写入任何非站点数据：
详情、演员、导演、简介全部来自站点 ``GetVodInfo`` 的真实字段，
作者水印类文本（群号/主站/交流群/品牌名）一律清洗，绝不注入。

结构：
  基础层  DiskCache / Fetcher / DomainPool / NinePaths（九路发现 + 业务指纹）
  业务层  ApiClient（对冲请求、失败换域、发现回灌、缓存与 stale 兜底）
  表现层  Spider（四壳契约、真实字段映射、播放多线路自愈、弱网兜底）

v2 关键修复（针对「首加载慢 / 播放失败」）：
  1. 探活改流式限量读（2KB 即断），不再把整部影片拉下来导致壳超时判失败；
  2. Range 被 403/416 时回退普通 GET，裸探成功则记录该媒体域不认 Referer；
  3. 播放候选并发探活 + 硬预算，同集其它线路优先于同线路其它集；
  4. parse=1 不再带 jx:1（避免被壳当成需要解析器），失败优先交播放页嗅探；
  5. 接口层改对冲请求（0.9s 补发备用域）+ 总预算 4.6s，替代原来 5 域×2 次串行；
  6. 分类/首页缓存优先，冷启动只等 2.4s 出骨架，真实分类后台静默刷新；
  7. 详情与剧集列表并行请求，剧集分页并发拉取，详情首加载砍半。

v3 关键修复（v2 真机上「3~5 秒后播放失败 / 转圈后空白」的根因）：
  1. 探活强制带 Range 是元凶：大量 HLS / CDN 对带 Range 的请求直接 403，
     403 后又只试「无 Referer 裸头」，两套都被拒就判死 → 自伤式失败。
     现在改为四段退让（Range → 不带 Range → 站点域/无 Referer → APP 原生 UA
     → 媒体域自身 Referer），任一套 2xx 就记住并原样交给播放器。
  2. 401/403 一律不再判死（只降级 unknown）；只有 404/410 和「200 但返回网页」
     才算真死。探活只用于优选，不再有否决权。
  3. 兜底从 parse=1（交壳 WebView 嗅探）改为 parse=0 直链直投：
     m3u8 交给嗅探几乎必然失败，这才是「转圈后一片空白」的来源。
  4. 清晰度解析从起播主链路移出（原来同步再请求一次 m3u8，最多 4.5s，
     正好压在起播 3~5 秒上）→ 改后台线程，不挡起播。
  5. playerContent 全函数异常兜底：任何异常都返回可播字典，壳体不会空转。
  6. 剧集分页与详情兜底请求都吃 PLAY_BUDGET 总预算，绝不把壳拖到超时。
"""

import gzip
import hashlib
import html as html_lib
import json
import os
import queue
import re
import ssl
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

try:
    import requests
except Exception:
    requests = None

try:
    import http.client as http_client
except Exception:
    http_client = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    BaseSpider = object


# ------------------------------------------------------------------ 常量

APP_NAME = "瓜子影视"
SPIDER_VERSION = "4.0.0"

EP_HOME = "/Pc/Index/CategoryList"
EP_LIST = "/Pc/Search/GetConditionList"
EP_DETAIL = "/Pc/Resource/GetVodInfo"
EP_PLAYLIST = "/Pc/Resource/GetOnePlayList"

# 官方站只是「指路牌」，仅用于发现线索，绝不作为数据源（D5）
SITE_SEEDS = ("gz360.tv", "www.gz360.tv")
# 接口种子域：仅在池空时兜底，正常走池内 active()
API_SEEDS = ("haiwaiapi.1fc8ab0.com",)

PAGE_SIZE = 30
EP_PAGE_SIZE = 200
POSTER_RATIO = 0.71

TIMEOUT_CONNECT = 3.0
TIMEOUT_READ = 6.0
FIRST_LOAD_GUARD = 9.0
DISCOVER_COOLDOWN = 600.0
POOL_MAX = 24

# 时延预算：任何一步超过预算都必须立即降级，绝不把壳拖到超时报「播放失败」
API_BUDGET = 4.6          # 单次取数（首页/分类/详情/剧集）最多等这么久
API_BUDGET_FAST = 3.6     # 首屏专用：更快出结果
PLAY_BUDGET = 6.0         # playerContent 全流程最多等这么久
PROBE_TIMEOUT = (1.5, 2.4)  # 直链探活：连接 1.5s / 读取 2.4s
PROBE_BUDGET = 3.2        # 单个候选的全部探活姿势最多花这么久
PROBE_BYTES = 2048        # 探活只读 2KB，绝不整片下载
PLAY_CANDIDATES = 4       # 播放最多并发探活这么多个候选

# 站点 APP 原生 UA：ExoPlayer/OkHttp 默认形态，部分 CDN 只放行这一套
UA_APP = "Dalvik/2.1.0 (Linux; U; Android 12; SM-G981B Build/SP1A.210812.016)"

UA = ("Mozilla/5.0 (Linux; Android 12; SM-G981B) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

HEADERS_BASE = {
    "User-Agent": UA,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
    "Cache-Control": "no-cache",
}

# ---------------------------------------------------------------- App / H5 接口层（v4）
# 站点公开接口（/Pc、/H5）下发的播放地址不带签名参数；App 接口
# （/App/Resource/VurlDetail/showOne）在带 token 时下发 App 端点真链。
# 这里内置 App 信封（AES-128-CBC + RSA 密钥包），软依赖 pycryptodome：
# 壳里没有 Crypto 时整段自动跳过，不影响 /Pc、/H5 正常路径。
APP_AES_KEY = "OITxa5OqAYjhswxx"
APP_AES_IV = "rCMNwZASNBKZ8mXV"
APP_RSA_PUBLIC = ("MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDUM5+/y8sPsWkd1/RQS64X259EUwxFXFE5HlA65"
                  "MqrxnPs0JqoSRojSDy5QhwvROlaD6TwRQHKMY2OAZ6SnQeUJsChTEFIR9qUkwrs3/MVUMxjsv6JS6Oe"
                  "/juclyJGTgVmDhB55EafXsD0SQYVj/QXXsxR6ewR5E2kL52yAAD4yQIDAQAB")
APP_RSA_PRIVATE = """-----BEGIN RSA PRIVATE KEY-----
MIICdgIBADANBgkqhkiG9w0BAQEFAASCAmAwggJcAgEAAoGAe6hKrWLi1zQmjTT1
ozbE4QdFeJGNxubxld6GrFGximxfMsMB6BpJhpcTouAqywAFppiKetUBBbXwYsYU
7H4rGvDErXEWQzLRLYRVhIjq0wHwvHZjbNqHNqJ3pKlPZoMmbcVDU8ZW+2m2nLDi
Rj1T8ZQr1/iPZ1nDLo6mBZ9ioQwOOs0CQQDkoMTUrJXW8i2FVwVAVM7bDZ5FDEZ1
qYb5zvB6omVhDDvLFRyEcwQoUj+GjEsCTQD+DW5UpWmSXGkrRYQdO5v0wNbTAkEA
zcT6GGA+6oUMq2jP+ZEVDbD4wnFTkKM2HQXbG3ztjbuS8QyKS7XVCIFbzVpLnyRG
yDfCYNLKtVA8P/QYb1klWwJAGMbBSEksLzXaIvGdtRuJKBFLCJmq9HDbs4s6EuBf
gvHvkMK5DmKkCEXL1y4NTkTVUxW9jJTLcvfYlDzgJRr7YQJASlQ5D8a6yHxgUoJr
HqxQxLZ8ndRDDnwsNr4a1clyv/rLRgj5n7IuBXwY6kPZqrGf1VJLzeq7sNVTSMCz
VKFA/QJAFChAwnz4/Y0qSLI/WKblg8/I1OTCw1D1SmhYYjZ6d1JgGVI1a1/0N5zH
K7PnLWG/IfjQUy3pPGoSaZ7fdquG8bq8oyf5+dzjE/oTXcByS+6XRQJAP/5ciy1b
L3NhUhsaOVy55MHXnPjdcTX0FaLi+ybXZIfIQ2P4rb19mVq1feMbCXhz+L1rG8oa
t5lYKfpe8k83ZA==
-----END RSA PRIVATE KEY-----"""
APP_OLD_KEY = "aLFBMWpxBrIDAD1Si/KVvm41"
APP_UA = "Lavf/57.83.100"
APP_SIGN_TAIL = "*&zvdvdvddbfikkkumtmdwqppp?|4Y!s!2br"

# 站点播放接口字段缺失时的兜底分类树（只在站点与缓存都取不到时使用，
# 一旦站点返回真实分类树就整体替换，不做「写死就完事」）
SEED_CATEGORIES = (
    ("0", "全部"), ("1", "电影"), ("74", "AI漫剧"), ("2", "连续剧"),
    ("3", "综艺"), ("4", "动漫"), ("39", "短剧解说"), ("73", "电影解说"),
    ("64", "短剧"), ("70", "电竞解说"),
)

# 作者水印 / 引流噪声：站点数据里若被注入，一律剔除
NOISE_WORDS = (
    "tg群", "telegram", "电报群", "电报", "交流群", "官方群", "加群", "引流",
    "当前主站", "最新主站", "永久地址", "永久网址", "备用地址", "备用网址",
    "发布页", "蝴蝶影视", "tvshare", "@tvshare", "商务合作", "商务qq",
    "点击收藏", "收藏本站", "防止失联", "回家地址",
)
BRAND_WORDS = ("蝴蝶影视", "瓜子影视官方", "tvshare")

# 内容安全：未成年相关条目直接剔除（中文主判据，避免英文误杀正常片名）
MINOR_WORDS = ("未成年", "幼女", "萝莉", "少儿不宜", "porn", "18+")
# 英文复核词（minor/adult 单独出现可能是正常片名，仅进人工复核，不自动剔除）
MINOR_REVIEW = ("minor", "adult", "child")

_MEDIA_EXT = (".m3u8", ".mp4", ".flv", ".mkv", ".ts", ".mpd", ".avi", ".mov")

_NOISE_HOST_SUB = (
    "google", "gstatic", "googleapis", "cloudflare", "cloudfront", "akamai",
    "facebook", "twitter", "instagram", "youtube", "t.me", "telegram",
    "jquery", "bootstrap", "fontawesome", "jsdelivr", "unpkg", "cdnjs",
    "baidu.com", "qq.com", "weixin", "weibo", "cnzz", "umeng", "51.la",
    "doubleclick", "googletagmanager", "sentry", "bugly", "w3.org",
    "schema.org", "githubusercontent", "github.com", "gitee.com", "gitcode",
    "beian", "miit", "w3schools", "bootstrapcdn", "alicdn", "aliyun",
)

HOST_RE = re.compile(
    r"(?<![A-Za-z0-9.-])((?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"(?:com|net|org|tv|cc|co|io|me|vip|xyz|top|club|site|app|pro|info|buzz|"
    r"fun|online|live|ink|dev|one|art|store|link|shop|cn|la|pw|ws))(?![A-Za-z0-9-])",
    re.I,
)
URL_RE = re.compile(r"https?://[^\s\"'<>\\]+", re.I)


# ------------------------------------------------------------------ 小工具

def _now():
    return time.time()


def _txt(value):
    if value is None:
        return ""
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8", "ignore")
        except Exception:
            return ""
    return str(value).strip()


def _first(*values):
    for value in values:
        text = _txt(value)
        if text and text not in ("0", "0.0", "null", "None"):
            return text
    return ""


def _norm(text):
    return re.sub(r"[\s\u3000·:：\-_,，。.!！?？()（）\[\]【】]+", "", _txt(text)).lower()


def _host_of(url):
    try:
        host = urlsplit(_txt(url)).hostname or ""
    except Exception:
        host = ""
    return host.lower()


def _origin(url):
    try:
        parts = urlsplit(_txt(url))
        if parts.scheme and parts.netloc:
            return parts.scheme + "://" + parts.netloc
    except Exception:
        pass
    return ""


def _is_noise_host(host):
    host = _txt(host).lower().strip(".")
    if not host or "." not in host or len(host) < 5:
        return True
    if re.match(r"^[\d.]+$", host):
        return True
    for sub in _NOISE_HOST_SUB:
        if sub in host:
            return True
    return False


def _dedup(items):
    out, seen = [], set()
    for item in items:
        key = _txt(item).lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(key)
    return out


def _strip_tags(text):
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", _txt(text))
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p\s*>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    return html_lib.unescape(text)


def _extract_hosts(text):
    found = []
    for match in URL_RE.finditer(_txt(text)):
        host = _host_of(match.group(0))
        if host and not _is_noise_host(host):
            found.append(host)
    for match in HOST_RE.finditer(_txt(text)):
        host = match.group(1).lower()
        if not _is_noise_host(host):
            found.append(host)
    return _dedup(found)


def _root_of(host):
    host = _txt(host).lower()
    parts = [p for p in host.split(".") if p]
    if len(parts) < 2:
        return host
    return ".".join(parts[-2:])


def _abs_url(base, url):
    url = _txt(url)
    if not url:
        return ""
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("http"):
        return url
    try:
        return urljoin(base, url)
    except Exception:
        return ""


# ------------------------------------------------------------------ 磁盘缓存

class DiskCache(object):
    """极简 JSON 缓存：带 TTL、stale 兜底、原子写、条数上限。"""

    MAX_ITEMS = 400

    def __init__(self, path):
        self.path = path
        self._lock = threading.RLock()
        self._data = self._load()

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as fp:
                raw = json.load(fp)
            if isinstance(raw, dict) and isinstance(raw.get("items"), dict):
                return raw["items"]
        except Exception:
            pass
        return {}

    def _flush(self):
        try:
            if len(self._data) > self.MAX_ITEMS:
                ordered = sorted(self._data.items(), key=lambda kv: kv[1][0] if kv[1] else 0)
                for key, _ in ordered[: len(self._data) - self.MAX_ITEMS]:
                    self._data.pop(key, None)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fp:
                json.dump({"v": 1, "items": self._data}, fp, ensure_ascii=False)
            os.replace(tmp, self.path)
        except Exception:
            pass

    def get(self, key, ttl=0):
        with self._lock:
            hit = self._data.get(key)
        if not isinstance(hit, (list, tuple)) or len(hit) != 2:
            return None
        ts, value = hit
        if ttl and _now() - float(ts or 0) > float(ttl):
            return None
        return value

    def stale(self, key, max_age=0):
        with self._lock:
            hit = self._data.get(key)
        if not isinstance(hit, (list, tuple)) or len(hit) != 2:
            return None
        ts, value = hit
        if max_age and _now() - float(ts or 0) > float(max_age):
            return None
        return value

    def put(self, key, value):
        with self._lock:
            self._data[key] = [_now(), value]
            self._flush()

    def clear(self):
        with self._lock:
            self._data = {}
            self._flush()


# ------------------------------------------------------------------ 网络

class Fetcher(object):
    """统一出口：requests 连接池优先，http.client 兜底；不使用 urllib。"""

    def __init__(self):
        self.session = None
        self._ctx = None
        self._last_headers = {}
        if requests is not None:
            try:
                sess = requests.Session()
                adapter = requests.adapters.HTTPAdapter(
                    pool_connections=16, pool_maxsize=32, max_retries=0
                )
                sess.mount("https://", adapter)
                sess.mount("http://", adapter)
                sess.trust_env = False
                self.session = sess
                try:
                    requests.packages.urllib3.disable_warnings()
                except Exception:
                    pass
            except Exception:
                self.session = None
        self._ctx = None
        self._last_headers = {}

    def _ssl_ctx(self):
        if self._ctx is None:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            self._ctx = ctx
        return self._ctx

    def close(self):
        try:
            if self.session is not None:
                self.session.close()
        except Exception:
            pass

    def request(self, url, method="GET", payload=None, headers=None,
                timeout=None, max_bytes=0):
        """返回 (code, body_bytes, final_url)；失败返回 (0, b"", url)。

        max_bytes>0 时走流式读取，读满即断开——探活直链绝不下整部影片。
        """
        url = _txt(url)
        self._last_headers = {}
        if not url.startswith("http"):
            return 0, b"", url
        hdrs = dict(HEADERS_BASE)
        if headers:
            for key, value in headers.items():
                if value is not None:
                    hdrs[str(key)] = str(value)
        tmo = timeout or (TIMEOUT_CONNECT, TIMEOUT_READ)
        if self.session is not None:
            try:
                resp = self.session.request(
                    method.upper(), url,
                    json=payload if payload is not None else None,
                    headers=hdrs,
                    timeout=tmo,
                    allow_redirects=True,
                    verify=False,
                    stream=bool(max_bytes),
                )
                try:
                    self._last_headers = {
                        str(k).lower(): str(v) for k, v in (resp.headers or {}).items()
                    }
                except Exception:
                    self._last_headers = {}
                if max_bytes:
                    body = b""
                    try:
                        for chunk in resp.iter_content(chunk_size=2048):
                            if not chunk:
                                continue
                            body += chunk
                            if len(body) >= max_bytes:
                                break
                    except Exception:
                        pass
                    try:
                        resp.close()
                    except Exception:
                        pass
                    body = body[:max_bytes]
                    if body[:2] == b"\x1f\x8b":
                        try:
                            body = gzip.decompress(body)
                        except Exception:
                            pass
                    return int(resp.status_code), body, str(resp.url)
                body = resp.content or b""
                if body[:2] == b"\x1f\x8b":
                    try:
                        body = gzip.decompress(body)
                    except Exception:
                        pass
                return int(resp.status_code), body, str(resp.url)
            except Exception:
                pass
        return self._raw(url, method, payload, hdrs, tmo, max_bytes)

    def _raw(self, url, method, payload, headers, timeout, max_bytes):
        if http_client is None:
            return 0, b"", url
        try:
            parts = urlsplit(url)
            host = parts.hostname or ""
            port = parts.port
            wait = timeout[1] if isinstance(timeout, tuple) else float(timeout or 8)
            if parts.scheme == "https":
                conn = http_client.HTTPSConnection(
                    host, port or 443, timeout=wait, context=self._ssl_ctx()
                )
            else:
                conn = http_client.HTTPConnection(host, port or 80, timeout=wait)
            path = parts.path or "/"
            if parts.query:
                path += "?" + parts.query
            body = None
            hdrs = dict(headers)
            if payload is not None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                hdrs["Content-Type"] = "application/json;charset=UTF-8"
                hdrs["Content-Length"] = str(len(body))
            conn.request(method.upper(), path, body=body, headers=hdrs)
            resp = conn.getresponse()
            try:
                self._last_headers = {
                    str(k).lower(): str(v) for k, v in (resp.getheaders() or [])
                }
            except Exception:
                self._last_headers = {}
            # 小样本只读前 max_bytes，避免把整部影片拉下来
            data = resp.read(max_bytes) if max_bytes else resp.read()
            code = int(resp.status)
            if data[:2] == b"\x1f\x8b":
                try:
                    data = gzip.decompress(data)
                except Exception:
                    pass
            if max_bytes and len(data) > max_bytes:
                data = data[:max_bytes]
            try:
                conn.close()
            except Exception:
                pass
            return code, data, url
        except Exception:
            return 0, b"", url

# ------------------------------------------------------------------ 域名池

class DomainPool(object):
    """三态域池：OK 参与请求，SHELL 低频复查，DEAD 24h 后复查。

    主动切换（发现更快域）只在后台进行且需 ≥15% 优势；被动失效立即换。
    """

    OK = "ok"
    SHELL = "shell"
    DEAD = "dead"
    TTL = {OK: 6 * 3600, SHELL: 6 * 3600, DEAD: 24 * 3600}

    def __init__(self, path):
        self.path = path
        self._lock = threading.RLock()
        self.rec = {}
        self._load()

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as fp:
                raw = json.load(fp)
            hosts = raw.get("hosts") if isinstance(raw, dict) else None
            if isinstance(hosts, dict):
                for host, item in hosts.items():
                    if not isinstance(item, dict):
                        continue
                    state = item.get("st")
                    if state not in (self.OK, self.SHELL, self.DEAD):
                        continue
                    self.rec[str(host)] = {
                        "st": state,
                        "ts": float(item.get("ts") or 0),
                        "ms": int(item.get("ms") or 0),
                        "fail": int(item.get("fail") or 0),
                    }
        except Exception:
            pass

    def save(self):
        with self._lock:
            data = {"v": 1, "hosts": dict(self.rec)}
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fp:
                json.dump(data, fp, ensure_ascii=False)
            os.replace(tmp, self.path)
        except Exception:
            pass

    def mark_ok(self, host, ms=0):
        host = _txt(host).lower()
        if not host:
            return
        with self._lock:
            self.rec[host] = {"st": self.OK, "ts": _now(), "ms": int(ms or 0), "fail": 0}
            if len(self.rec) > POOL_MAX:
                ordered = sorted(self.rec.items(), key=lambda kv: (kv[1]["st"] != self.OK, kv[1]["ts"]))
                for key, _ in ordered[: len(self.rec) - POOL_MAX]:
                    self.rec.pop(key, None)
        self.save()

    def mark_soft(self, host):
        """软失败（403/超时/5xx）：连续 3 次才判死，避免限流误杀。"""
        host = _txt(host).lower()
        if not host:
            return
        with self._lock:
            item = self.rec.get(host) or {"st": self.OK, "ts": _now(), "ms": 0, "fail": 0}
            item["fail"] = int(item.get("fail") or 0) + 1
            item["ts"] = _now()
            if item["fail"] >= 3:
                item["st"] = self.DEAD
            self.rec[host] = item
        self.save()

    def mark_dead(self, host, shell=False):
        host = _txt(host).lower()
        if not host:
            return
        with self._lock:
            self.rec[host] = {
                "st": self.SHELL if shell else self.DEAD,
                "ts": _now(), "ms": 0, "fail": 0,
            }
        self.save()

    def merge(self, hosts):
        """新发现的域先进候选层（SHELL），探活通过再升 OK。"""
        changed = False
        with self._lock:
            for host in hosts:
                host = _txt(host).lower()
                if not host or host in self.rec:
                    continue
                self.rec[host] = {"st": self.SHELL, "ts": _now(), "ms": 0, "fail": 0}
                changed = True
        if changed:
            self.save()

    def alive(self):
        now = _now()
        out = []
        with self._lock:
            for host, item in list(self.rec.items()):
                ttl = self.TTL.get(item.get("st"), self.TTL[self.DEAD])
                if now - float(item.get("ts") or 0) < ttl:
                    out.append((host, item))
        out.sort(key=lambda kv: (kv[1].get("st") != self.OK, kv[1].get("fail", 0),
                                 kv[1].get("ms") or 9999, -kv[1].get("ts", 0)))
        return out

    def ok_hosts(self):
        return [h for h, item in self.alive() if item.get("st") == self.OK]

    def active(self):
        for host, item in self.alive():
            if item.get("st") == self.OK:
                return host
        for host, item in self.alive():
            if item.get("st") == self.SHELL:
                return host
        return ""

    def candidates(self):
        hosts = [h for h, _ in self.alive()]
        hosts.extend(h for h in API_SEEDS if h not in hosts)
        return hosts

    def snapshot(self):
        rows = []
        for host, item in self.alive():
            rows.append("%s(%s,%sms,fail%d)" % (host, item.get("st"), item.get("ms"), item.get("fail", 0)))
        return " | ".join(rows) if rows else "空池"


# ------------------------------------------------------------------ 九路发现

class NinePaths(object):
    """九路发现 + 业务指纹入池（第 10 路证书透明为加分项）。

    任何一路失败只记录，不影响其他路；发现结果只进候选池，
    探活通过才升 OK，绝不因为「发现」就中途换掉正在用的域。
    """

    def __init__(self, spider):
        self.sp = spider
        self.fetcher = spider._fetcher
        self._pages = {}
        self.log = {}

    # -- 取页（同一次发现内共享，避免重复请求）
    def _get(self, url, timeout=(2.5, 5.0), max_bytes=700000):
        url = _txt(url)
        if not url.startswith("http"):
            return ""
        if url in self._pages:
            return self._pages[url]
        code, body, _ = self.fetcher.request(
            url, "GET", headers={"Referer": _origin(url) + "/"},
            timeout=timeout, max_bytes=max_bytes,
        )
        text = body.decode("utf-8", "ignore") if code == 200 and body else ""
        self._pages[url] = text
        return text

    def _ext_list(self, key):
        ext = self.sp.ext if isinstance(self.sp.ext, dict) else {}
        nine = ext.get("nine") if isinstance(ext.get("nine"), dict) else {}
        value = nine.get(key)
        if isinstance(value, str):
            return [x.strip() for x in re.split(r"[,;\s]+", value) if x.strip()]
        if isinstance(value, (list, tuple)):
            return [str(x).strip() for x in value if str(x).strip()]
        return []

    # -- 1 发布页
    def p_publish(self, seeds):
        out = []
        for seed in seeds:
            for path in ("/", "/home", "/downloadpage"):
                text = self._get("https://%s%s" % (seed, path))
                if text:
                    out.extend(_extract_hosts(text))
        return _dedup(out)

    # -- 2 回家的路
    def p_home(self, seeds):
        out = []
        for seed in seeds:
            base = "https://%s/" % seed
            text = self._get(base)
            for href in re.findall(r'href=["\']([^"\']+)["\']', text, re.I):
                host = _host_of(_abs_url(base, href))
                if host:
                    out.append(host)
        return _dedup(out)

    # -- 3 最新地址
    def p_latest(self, seeds):
        out = []
        marks = ("最新网址", "最新地址", "永久网址", "永久地址",
                 "备用地址", "备用网址", "发布页", "回家地址")
        for seed in seeds:
            text = self._get("https://%s/" % seed)
            if not text:
                continue
            plain = _strip_tags(text)
            for mark in marks:
                start = 0
                while True:
                    idx = plain.find(mark, start)
                    if idx < 0:
                        break
                    out.extend(_extract_hosts(plain[idx: idx + 180]))
                    start = idx + len(mark)
            for match in re.finditer(
                    r'(?:url|domain|host|site)\s*[:=]\s*["\'](https?://[^"\']+)["\']',
                    text, re.I):
                out.append(_host_of(match.group(1)))
        return _dedup([h for h in out if h])

    # -- 4 公告栏
    def p_notice(self, seeds):
        out = []
        for seed in seeds:
            for path in ("/notice", "/announcement", "/api/notices",
                         "/api/sysnotice", "/api/notice"):
                text = self._get("https://%s%s" % (seed, path), timeout=(2.0, 4.0))
                if text:
                    out.extend(_extract_hosts(text))
        return _dedup(out)

    # -- 5 远程仓库（外部地址由 ext 注入，不写死）
    def p_repo(self, seeds):
        out = []
        for url in self._ext_list("repo"):
            text = self._get(url, timeout=(3.0, 8.0), max_bytes=1500000)
            if text:
                out.extend(_extract_hosts(text))
        return _dedup(out)

    # -- 6 app 内嵌 api 库 / SPA 配置
    def p_app(self, seeds):
        out = []
        for seed in seeds:
            base = "https://%s/" % seed
            text = self._get(base)
            if not text:
                continue
            for match in re.finditer(
                    r'(?:VUE_APP_API_URL|API_URL|apiUrl|api_url|baseURL|baseUrl|'
                    r'__CONFIG__|window\.__[A-Z_]+__)\s*[:=]\s*["\']?'
                    r'(https?://[^"\'\s,}]+)', text, re.I):
                out.append(_host_of(match.group(1)))
            for src in re.findall(r'<script[^>]+src=["\']([^"\']+\.js[^"\']*)["\']',
                                  text, re.I)[:3]:
                js = self._get(_abs_url(base, src), timeout=(2.0, 5.0), max_bytes=900000)
                if js:
                    out.extend(_extract_hosts(js))
        return _dedup([h for h in out if h])

    # -- 7 播放页实时接口 / 媒体域反查
    def p_play(self, seeds):
        out = []
        for host in list(getattr(self.sp, "_media_hosts", None) or []):
            root = _root_of(host)
            out.append(host)
            out.append("api." + root)
            stem = root.split(".")[0]
            for tld in (".net", ".tv", ".cc", ".co"):
                out.append(stem + tld)
        return _dedup([h for h in out if h])

    # -- 8 导航站
    def p_nav(self, seeds):
        out = []
        for item in self._ext_list("nav"):
            host = _host_of(item) if "://" in item else item
            if host:
                out.append(host)
        for seed in seeds:
            text = self._get("https://%s/" % seed)
            plain = _strip_tags(text)
            for mark in ("友情链接", "友链", "导航站"):
                idx = plain.find(mark)
                if idx >= 0:
                    out.extend(_extract_hosts(plain[idx: idx + 600]))
        return _dedup([h for h in out if h])

    # -- 9 源数据库 txt
    def p_srcdb(self, seeds):
        out = []
        for url in self._ext_list("srcdb"):
            text = self._get(url, timeout=(3.0, 8.0), max_bytes=2000000)
            for line in text.splitlines():
                if "瓜子" in line or "gz360" in line.lower():
                    out.extend(_extract_hosts(line))
        return _dedup(out)

    # -- 10 证书透明度（加分路）
    def p_crt(self, seeds):
        out = []
        for seed in seeds[:1]:
            url = "https://crt.sh/?q=%25." + _root_of(seed) + "&output=json"
            code, body, _ = self.fetcher.request(
                url, "GET", timeout=(3.0, 8.0), max_bytes=900000
            )
            if code != 200 or not body:
                continue
            try:
                rows = json.loads(body.decode("utf-8", "ignore"))
            except Exception:
                rows = []
            for row in rows if isinstance(rows, list) else []:
                name = _txt(row.get("name_value")) if isinstance(row, dict) else ""
                for part in name.splitlines():
                    part = part.strip().lower().lstrip("*.")
                    if part and not _is_noise_host(part):
                        out.append(part)
        return _dedup(out)

    def collect(self, seeds):
        channels = (
            ("发布页", self.p_publish),
            ("回家的路", self.p_home),
            ("最新地址", self.p_latest),
            ("公告栏", self.p_notice),
            ("远程仓库", self.p_repo),
            ("app内嵌", self.p_app),
            ("播放页", self.p_play),
            ("导航站", self.p_nav),
            ("源数据库", self.p_srcdb),
            ("证书透明", self.p_crt),
        )
        found = []
        self.log = {}
        for name, func in channels:
            try:
                got = func(seeds) or []
                self.log[name] = len(got)
                found.extend(got)
            except Exception as exc:
                self.log[name] = "ERR:%s" % str(exc)[:40]
        return _dedup([h for h in found if h and not _is_noise_host(h)])

    def run(self, seeds, probe_limit=12, workers=6):
        """扫全网 → 候选并入池 → 并发探活 → 过指纹的升 OK。"""
        cands = self.collect(seeds)
        known = set(self.sp._pool.ok_hosts())
        todo = [h for h in cands if h not in known][:probe_limit]
        passed = []
        if todo:
            with ThreadPoolExecutor(max_workers=min(workers, len(todo))) as pool:
                futures = {pool.submit(self.sp.probe_api, host): host for host in todo}
                for future in futures:
                    host = futures[future]
                    try:
                        _scheme, ok, cost = future.result()
                    except Exception:
                        ok, cost = False, 0
                    if ok:
                        passed.append((host, cost))
                        self.sp._pool.mark_ok(host, cost)
                    else:
                        self.sp._pool.mark_dead(host)
        self.sp._pool.merge([h for h in cands if h not in known])
        return [h for h, _ in passed]


# ------------------------------------------------------------------ 文本清洗

def desensitize(text):
    """返回前脱敏：邮箱、手机号、超长数字串（年份/评分不受影响）。"""
    out = _txt(text)
    if not out:
        return ""
    out = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "***", out)
    out = re.sub(r"(?<!\d)(1[3-9]\d)\d{4}(\d{4})(?!\d)", r"\1****\2", out)
    out = re.sub(r"(?<!\d)(\d{8,})(?!\d)", "***", out)
    return out


def _is_noise_line(line):
    low = _txt(line).lower()
    if not low:
        return False
    for word in NOISE_WORDS:
        if word in low:
            return True
    if "http" in low and ("gz360" in low or "tvshare" in low):
        return True
    if re.fullmatch(r"[━─=\-—☆★*~·\s]{3,}", _txt(line)):
        return True
    return False


def clean_text(text):
    """去掉作者水印行、群号、主站地址，保留站点真实文案。"""
    text = _strip_tags(text).replace("\r", "")
    if not text:
        return ""
    kept = []
    for line in text.split("\n"):
        raw = _txt(line)
        if _is_noise_line(raw):
            continue
        raw = re.split(r"[，,]\s*(?:🦋|TG|tg|电报|交流群|官方群|加群)", raw)[0]
        raw = re.sub(r"(?:🦋\s*)?(?:TG群|tg群|电报群|官方交流群)\s*[:：]?\s*@?\w*", "", raw)
        raw = re.sub(r"@tvshare\w*", "", raw, flags=re.I)
        raw = re.sub(r"https?://\S*(?:gz360|tvshare)\S*", "", raw, flags=re.I)
        raw = re.sub(r"[ \t\u3000]{2,}", " ", raw).strip()
        if raw:
            kept.append(raw)
        elif kept and kept[-1] != "":
            kept.append("")
    while kept and kept[-1] == "":
        kept.pop()
    return "\n".join(kept).strip()


def clean_people(text):
    """演员/导演只保留真实人名，剔除群号、品牌、网址、超长串。"""
    names, seen = [], set()
    for part in re.split(r"[,，、/;；|]+", _txt(text)):
        name = _txt(part).strip(" .·-")
        if not name:
            continue
        low = name.lower()
        if any(word in low for word in NOISE_WORDS):
            continue
        if any(word in low for word in BRAND_WORDS):
            continue
        if "@" in name or "http" in low or "tg" in low:
            continue
        if len(name) > 24:
            continue
        key = low
        if key in seen:
            continue
        seen.add(key)
        names.append(name)
    return "，".join(names)


def _is_minor(*texts):
    blob = " ".join(_txt(t).lower() for t in texts)
    for word in MINOR_WORDS:
        if word in blob:
            return True
    return False


# ------------------------------------------------------------------ 媒体工具

def _probe_media(url):
    """parse=0 门禁：只放行确认的媒体直链，播放页/HTML 一律不放行。"""
    low = _txt(url).lower()
    if not low.startswith("http"):
        return False
    path = low.split("?")[0]
    if re.search(r"\.(?:html?|php|jsp|aspx)$", path):
        return False
    if re.search(r"/(?:play|player|detail|vodplay|video)/", path) and not path.endswith(_MEDIA_EXT):
        return False
    return path.endswith(_MEDIA_EXT) or "#extm3u" in low


def _media_kind(url):
    path = _txt(url).lower().split("?")[0]
    for ext in (".m3u8", ".mp4", ".flv", ".mkv", ".ts", ".mpd"):
        if path.endswith(ext):
            return ext.lstrip(".")
    return ""


def _fmt_of(kind):
    return {
        "m3u8": "application/vnd.apple.mpegurl",
        "mp4": "video/mp4",
        "flv": "video/x-flv",
        "mkv": "video/x-matroska",
        "ts": "video/mp2t",
        "mpd": "application/dash+xml",
    }.get(_txt(kind), "")


_MEDIA_PAT = re.compile(
    r"""(?:https?:)?//[^\s"'<>\\]+?\.(?:m3u8|mp4|flv|mkv)(?:\?[^\s"'<>\\]*)?""",
    re.I,
)


def _extract_media(text, base=""):
    """从播放页 / JS 源码里抽媒体直链：解码转义、补协议、按出现顺序去重。"""
    text = _txt(text).replace("\\/", "/")
    found = []

    def add(raw):
        value = _txt(raw).replace("\\/", "/").replace("\\u0026", "&").replace("&amp;", "&")
        try:
            value = unquote(value)
        except Exception:
            pass
        if not value:
            return
        url = _abs_url(base, value)
        if url.startswith("http") and url not in found:
            found.append(url)

    for match in _MEDIA_PAT.finditer(text):
        add(match.group(0))
    for match in re.finditer(
            r'"(?:url|src|playUrl|play_url|m3u8|video|videoUrl|file|link)"\s*:\s*"([^"]{8,600})"',
            text, re.I):
        add(match.group(1))
    # 单引号 JS 变量：var url = 'https://...m3u8'
    for match in re.finditer(r"'([^'\s]{12,600}\.(?:m3u8|mp4|flv|mkv)[^'\s]*)'", text, re.I):
        add(match.group(1))
    out = []
    for url in found:
        if url.startswith("http") and url not in out:
            out.append(url)
    return out[:12]


def _parse_episodes(raw):
    out = []
    for item in _txt(raw).split("#"):
        item = item.strip()
        if not item:
            continue
        if "$" in item:
            name, url = item.split("$", 1)
        else:
            name, url = "", item
        url = _txt(url)
        if url:
            out.append((re.sub(r"[$#]", "", _txt(name)), url))
    return out


# ------------------------------------------------------------------ 主类

class Spider(_ZDBase, BaseSpider):
    def __init__(self, *args, **kwargs):
        try:
            super().__init__(*args, **kwargs)
        except Exception:
            pass
        self.ext = {}
        self.options = {}
        self.siteUrl = "https://" + SITE_SEEDS[0]
        self.rawSite = self.siteUrl
        self._ua = UA
        self._media_hosts = set()
        self._media_lock = threading.Lock()
        self._init_lock = threading.RLock()
        self._booted = False
        self._boot_ts = 0.0
        self._disc_ts = 0.0
        self._last_play_err = ""
        self._last_qualities = []
        self._last_probe = ("", b"")
        self._cls_ts = 0.0
        self._ref_bad = set()
        self._media_hdr = {}
        self._media_alt = set()
        self._dev_id = ""
        self._q_seen = set()
        self._scheme = {}
        self._fetcher = None
        self._cache = None
        self._pool = None
        self._nine = None
        self._warm = threading.Event()
        self._dead_until = 0.0
        self._ref = None

    # -- 生命周期 -------------------------------------------------

    def getName(self):
        return APP_NAME

    def getDependence(self):
        return []

    def init(self, extend=""):
        with self._init_lock:
            if self._booted:
                return
            self.ext = self._parse_ext(extend)
            self.options = self.ext
            if isinstance(self.ext.get("site"), str) and self.ext["site"].strip():
                self.siteUrl = self.ext["site"].strip().rstrip("/")
                self.rawSite = self.siteUrl
            self._boot_ts = _now()
            root = self._cache_dir()
            self._fetcher = Fetcher()
            self._cache = DiskCache(os.path.join(root, "data.json"))
            self._pool = DomainPool(os.path.join(root, "pool.json"))
            self._nine = NinePaths(self)
            if not self._pool.candidates():
                self._pool.merge(list(API_SEEDS))
            self._booted = True
        threading.Thread(target=self._boot, name="gz-boot", daemon=True).start()
        threading.Thread(target=self._patrol, name="gz-patrol", daemon=True).start()

    def _boot(self):
        try:
            # 池里已有可用域就不重复探活（首屏零等待）；没有才去探测
            self._ensure_host()
            self._classes()
        except Exception:
            pass
        finally:
            self._warm.set()
        wait = FIRST_LOAD_GUARD - (_now() - self._boot_ts)
        if wait > 0:
            try:
                time.sleep(wait)
            except Exception:
                return
        try:
            if len(self._pool.ok_hosts()) < 2:
                self.discover(force=True)
        except Exception:
            pass

    def _patrol(self):
        """低频巡检：池薄就全量发现；主域静默失效就软降级并换域。"""
        while True:
            try:
                time.sleep(1800)
                if not self._booted:
                    continue
                if len(self._pool.ok_hosts()) < 3:
                    self.discover(force=True)
                    continue
                host = self._pool.active()
                if host:
                    _scheme, ok, _cost = self.probe_api(host, timeout=5.0)
                    if not ok:
                        self._pool.mark_soft(host)
                        self._ensure_host(force=True)
            except Exception:
                continue

    def destroy(self):
        try:
            if self._pool:
                self._pool.save()
        except Exception:
            pass
        try:
            if self._fetcher:
                self._fetcher.close()
        except Exception:
            pass

    def _ready(self):
        if not self._booted:
            self.init("")
        return self._booted

    def _parse_ext(self, extend):
        if isinstance(extend, dict):
            return extend
        text = _txt(extend)
        if not text:
            return {}
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
        return {}

    def _cache_dir(self):
        for path in (
            os.path.join(tempfile.gettempdir(), "gz360_v1"),
            os.path.join(os.path.expanduser("~"), ".gz360_v1"),
        ):
            try:
                if not os.path.isdir(path):
                    os.makedirs(path)
                if os.access(path, os.W_OK):
                    return path
            except Exception:
                continue
        return tempfile.gettempdir()

    def _site_seeds(self):
        seeds = []
        raw = self.ext.get("seeds") if isinstance(self.ext, dict) else None
        if isinstance(raw, str):
            seeds.extend(x.strip() for x in re.split(r"[,;\s]+", raw) if x.strip())
        elif isinstance(raw, (list, tuple)):
            seeds.extend(_host_of(x) if "://" in str(x) else str(x).strip() for x in raw)
        seeds.extend(SITE_SEEDS)
        return _dedup([s for s in seeds if s and not _is_noise_host(s)])

    # -- 域名池 ---------------------------------------------------

    def probe_api(self, host, timeout=4.0):
        host = _txt(host).strip().lower()
        if not host or not self._fetcher:
            return "", False, 0
        for scheme in ("https", "http"):
            start = _now()
            code, body, _ = self._fetcher.request(
                "%s://%s%s" % (scheme, host, EP_HOME),
                "POST", {"phone_type": 3},
                headers=self._sign_headers(),
                timeout=(2.0, timeout),
            )
            if code != 200 or not body:
                continue
            try:
                payload = json.loads(body.decode("utf-8", "ignore"))
            except Exception:
                continue
            if not isinstance(payload, dict) or payload.get("code") != 200:
                continue
            data = payload.get("data") or {}
            items = []
            if isinstance(data, dict):
                modules = data.get("list") or []
                if modules and isinstance(modules[0], dict):
                    items = modules[0].get("list") or []
            if items and isinstance(items[0], dict) and (
                    "c_name" in items[0] or "vod_id" in items[0]):
                ref = self._get_ref()
                if ref and not self._verify_ref(scheme, host, ref):
                    continue
                self._scheme[host] = scheme
                return scheme, True, int((_now() - start) * 1000)
        return "", False, 0

    def _get_ref(self):
        if self._ref:
            return self._ref
        hit = self._cache.stale("ref", 30 * 86400) if self._cache else None
        if isinstance(hit, (list, tuple)) and len(hit) == 2:
            self._ref = (str(hit[0]), str(hit[1]))
            return self._ref
        return None

    def _remember_ref(self, vid, name):
        if not vid or not name:
            return
        self._ref = (str(vid), name)
        if self._cache:
            self._cache.put("ref", [str(vid), name])

    def _verify_ref(self, scheme, host, ref):
        """内容铁证：换域后同一影片的标题必须一致；验证不了不否决。"""
        vid, name = ref
        code, body, _ = self._fetcher.request(
            "%s://%s%s" % (scheme, host, EP_DETAIL), "POST",
            {"phone_type": 3, "vod_id": vid},
            headers=self._sign_headers(), timeout=(2.0, 4.0),
        )
        if code != 200 or not body:
            return True
        try:
            payload = json.loads(body.decode("utf-8", "ignore"))
        except Exception:
            return True
        data = payload.get("data") if isinstance(payload, dict) else None
        vod = (data or {}).get("vodInfo") if isinstance(data, dict) else None
        title = _txt((vod or {}).get("vod_name"))
        if not title:
            return True
        a, b = _norm(name), _norm(title)
        return bool(a and b) and (a == b or a in b or b in a)

    def _ensure_host(self, force=False):
        self._ready()
        if not force:
            if _now() < self._dead_until and not self._pool.ok_hosts():
                return ""
            active = self._pool.active()
            if active:
                return active
        hosts = self._pool.candidates() or list(API_SEEDS)
        best, results = "", []
        executor = None
        try:
            executor = ThreadPoolExecutor(max_workers=min(4, max(1, len(hosts))))
            futures = {executor.submit(self.probe_api, host): host for host in hosts[:6]}
            end = _now() + 4.0  # 探测总预算：绝不串行等 6 个域 × 2 协议
            for future in futures:
                left = end - _now()
                if left <= 0:
                    break
                host = futures[future]
                try:
                    _scheme, ok, cost = future.result(timeout=left)
                except Exception:
                    ok, cost = False, 0
                if ok:
                    results.append((cost, host))
        except Exception:
            results = []
        finally:
            if executor is not None:
                try:
                    executor.shutdown(wait=False)
                except Exception:
                    pass
        results.sort()
        if results:
            best = results[0][1]
            self._pool.mark_ok(best, results[0][0])
        return best or self._pool.active()

    def discover(self, force=False, budget=0):
        """九路发现。budget>0 时最多等这么久，超时立即返回，绝不拖住首屏。"""
        self._ready()
        if not force and _now() - self._disc_ts < DISCOVER_COOLDOWN:
            return []
        self._disc_ts = _now()
        seeds = self._site_seeds()
        if budget and budget > 0:
            box = {}

            def _job():
                try:
                    box["r"] = self._nine.run(seeds)
                except Exception:
                    box["r"] = []

            worker = threading.Thread(target=_job, name="gz-disc-sync", daemon=True)
            worker.start()
            worker.join(float(budget))
            return box.get("r") or []
        try:
            return self._nine.run(seeds)
        except Exception:
            return []

    def _discover_bg(self):
        if _now() - self._disc_ts < DISCOVER_COOLDOWN:
            return
        self._disc_ts = _now()
        threading.Thread(target=self._nine.run, args=(self._site_seeds(),),
                         name="gz-disc", daemon=True).start()

    def _sign_headers(self):
        ext = self.ext if isinstance(self.ext, dict) else {}
        headers = {}
        raw = ext.get("headers") or ext.get("sign_headers")
        if isinstance(raw, dict):
            for key, value in raw.items():
                if isinstance(key, str) and key.strip():
                    headers[key.strip()] = str(value)
        ver = _first(ext.get("ver"), ext.get("version"))
        keys = _txt(ext.get("keys"))
        secret = _txt(ext.get("secret") or ext.get("sign_secret"))
        if ver or keys or secret:
            stamp = str(int(_now()))
            if ver:
                headers["Version"] = ver
                headers["Ver"] = ver
            if keys:
                headers["Keys"] = keys
            headers["Time"] = stamp
            if secret:
                tpl = _txt(ext.get("sig_template")) or "{keys}{time}{secret}"
                raw_text = (tpl.replace("{keys}", keys)
                            .replace("{time}", stamp)
                            .replace("{secret}", secret))
                headers["Signature"] = hashlib.md5(raw_text.encode("utf-8")).hexdigest()
        return headers

    # -- 接口层 ---------------------------------------------------

    def _api(self, endpoint, payload, ttl=0, stale_ttl=0, _retry=True, budget=0):
        self._ready()
        key = "api|%s|%s" % (endpoint, json.dumps(payload, sort_keys=True, ensure_ascii=False))
        if ttl and self._cache is not None:
            hit = self._cache.get(key, ttl)
            if isinstance(hit, dict):
                return hit
        if _now() < self._dead_until and not self._pool.ok_hosts():
            if stale_ttl and self._cache is not None:
                stale = self._cache.stale(key, stale_ttl)
                if isinstance(stale, dict):
                    return stale
            raise RuntimeError("网络暂不可用，已暂缓请求（点重试可恢复）")
        # 有候选就直接用首个请求验证，省掉一次独立探活的往返
        if not self._pool.candidates():
            self._ensure_host()
        hosts = self._pool.candidates() or list(API_SEEDS)
        budget = float(budget or API_BUDGET)
        deadline = _now() + budget
        host, data = self._race_api(endpoint, payload, hosts[:3], deadline)
        if data is not None:
            if ttl and self._cache is not None:
                self._cache.put(key, data)
            return data
        if stale_ttl and self._cache is not None:
            stale = self._cache.stale(key, stale_ttl)
            if isinstance(stale, dict):
                return stale
        # 池内还有 OK 域 → 发现放后台，本次请求立即失败返回缓存/骨架，不阻塞界面
        if self._pool.ok_hosts():
            self._discover_bg()
            raise RuntimeError("接口暂不可用，已切换线路重试")
        self._dead_until = _now() + 30.0
        # 池已空（冷启动/全灭）：只给 1.5s 预算，发现到新域立刻重试一次
        if _retry and _now() - self._disc_ts >= DISCOVER_COOLDOWN:
            found = self.discover(force=True, budget=1.5)
            if found:
                return self._api(endpoint, payload, ttl, stale_ttl, _retry=False)
        raise RuntimeError("接口暂不可用")

    def _race_api(self, endpoint, payload, hosts, deadline):
        """并发竞速：谁先返回合法 JSON 就用谁；总耗时锁死在 deadline 内。"""
        if not hosts:
            return "", None
        result = queue.Queue()
        sign = self._sign_headers()

        def worker(host):
            try:
                scheme = self._scheme.get(host, "https")
                for attempt in (0, 1):
                    left = deadline - _now()
                    if left <= 0.2:
                        result.put((host, None, 0, "timeout"))
                        return
                    code, body, _ = self._fetcher.request(
                        "%s://%s%s" % (scheme, host, endpoint), "POST", payload,
                        headers=sign,
                        timeout=(min(TIMEOUT_CONNECT, left), min(TIMEOUT_READ, left)),
                    )
                    if code == 200 and body:
                        try:
                            parsed = json.loads(body.decode("utf-8", "ignore"))
                        except Exception:
                            parsed = None
                        if isinstance(parsed, dict):
                            if parsed.get("code") == 200 and isinstance(parsed.get("data"), dict):
                                self._scheme[host] = scheme
                                result.put((host, parsed["data"], 0, ""))
                                return
                            if parsed.get("code") == 403:
                                self._pool.mark_soft(host)
                            result.put((host, None, 0, "接口码 %s(%s)" % (parsed.get("code"), host)))
                            return
                    if code in (404, 410):
                        self._pool.mark_dead(host)
                        result.put((host, None, 0, "HTTP%s(%s)" % (code, host)))
                        return
                    if code == 0 and attempt == 0:
                        # 连不上多半是协议不对：第二次换 http/https 再试
                        scheme = "http" if scheme == "https" else "https"
                        continue
                    self._pool.mark_soft(host)
                    result.put((host, None, 0, "HTTP%s(%s)" % (code, host)))
                    return
            except Exception:
                result.put((host, None, 0, "error"))
        # 对冲请求：先发当前最优域，0.9s 没回来再补发备用域——省流量且更快
        pending = list(hosts)

        def kick():
            if pending:
                h = pending.pop(0)
                threading.Thread(target=worker, args=(h,), daemon=True, name="gz-api").start()

        kick()
        next_kick = _now() + 0.9
        while True:
            now = _now()
            if now >= deadline:
                return "", None
            if pending and now >= next_kick:
                kick()
                next_kick = now + 0.9
            remain = deadline - now
            wait = min(remain, max(0.05, next_kick - now)) if pending else remain
            try:
                host, data, _cost, _msg = result.get(timeout=wait)
            except queue.Empty:
                continue
            if data is not None:
                self._pool.mark_ok(host, 0)
                return host, data

    # -- 分类（站点实时 + 缓存 + 种子兜底） -----------------------

    def _classes(self):
        # 1) 新鲜缓存直接用（首屏零等待）
        fresh = self._cache.get("classes", 6 * 3600) if self._cache else None
        if isinstance(fresh, list) and fresh:
            return self._pairs(fresh)
        # 2) 旧缓存先顶上，后台静默刷新（分类改版也能自愈）
        cached = self._cache.stale("classes", 30 * 86400) if self._cache else None
        if isinstance(cached, list) and cached:
            self._refresh_classes_bg()
            return self._pairs(cached)
        # 3) 全冷启动：只给 2.4s 实时预算，拿不到先给种子，后台继续刷
        live = self._live_classes(budget=2.4)
        if live:
            return live
        self._refresh_classes_bg()
        return list(SEED_CATEGORIES)

    def _pairs(self, rows):
        return [(str(x[0]), str(x[1])) for x in rows
                if isinstance(x, (list, tuple)) and len(x) >= 2]

    def _refresh_classes_bg(self):
        if _now() - getattr(self, "_cls_ts", 0) < 300:
            return
        self._cls_ts = _now()

        def job():
            try:
                self._live_classes()
            except Exception:
                pass
        threading.Thread(target=job, name="gz-cls", daemon=True).start()

    def _live_classes(self, budget=0):
        tree = []
        for endpoint, payload in (
            (EP_HOME, {"phone_type": 3}),
            (EP_LIST, {"phone_type": 3, "tid": 0, "page": 1, "pageSize": 1}),
        ):
            try:
                data = self._api(endpoint, payload, ttl=1800,
                                 budget=budget or API_BUDGET_FAST)
            except Exception:
                if not self._pool.ok_hosts():
                    break
                continue
            tree = self._extract_classes(data)
            if tree:
                break
        if tree and self._cache:
            self._cache.put("classes", tree)
        return tree

    def _extract_classes(self, data):
        out, seen = [], set()
        if not isinstance(data, dict):
            return out
        rows = []
        for key in ("class", "classes", "types", "type", "category", "categories"):
            value = data.get(key)
            if isinstance(value, list):
                rows.extend(value)
        for module in (data.get("list") or []):
            if not isinstance(module, dict):
                continue
            for key in ("class", "types", "type_list"):
                value = module.get(key)
                if isinstance(value, list):
                    rows.extend(value)
            if module.get("type_id") and module.get("type_name"):
                rows.append(module)
        for row in rows:
            if not isinstance(row, dict):
                continue
            tid = _first(row.get("type_id"), row.get("tid"), row.get("id"), row.get("class_id"))
            name = clean_text(_first(row.get("type_name"), row.get("name"), row.get("title")))
            if not tid or not name:
                continue
            if name in ("全部", "首页", "推荐"):
                continue
            if tid in seen:
                continue
            seen.add(tid)
            out.append((tid, name))
        return out

    def homeContent(self, filter=None):
        self._ready()
        classes = [{"type_id": tid, "type_name": name} for tid, name in self._classes()]
        result = {"class": classes}
        cached = self._cache.stale("filters", 30 * 86400) if self._cache else None
        if isinstance(cached, dict) and cached:
            result["filters"] = cached
        return result

    # -- 首页 -----------------------------------------------------

    def homeVideoContent(self):
        self._ready()
        # 首屏：2 分钟内的缓存直接出图，零等待
        fresh = self._cache.get("home_cards", 120) if self._cache else None
        if isinstance(fresh, list) and fresh:
            return {"list": fresh}
        err = ""
        try:
            data = self._api(EP_HOME, {"phone_type": 3}, ttl=180, stale_ttl=30 * 86400,
                             budget=API_BUDGET_FAST)
            cards = self._cards_of_home(data)
            if cards:
                return {"list": cards}
        except Exception as exc:
            err = str(exc)[:160]
        stale = self._cache.stale("home_cards", 30 * 86400) if self._cache else None
        if isinstance(stale, list) and stale:
            return {"list": stale}
        return {"list": [self._diag_card("首页", err)]}

    def _cards_of_home(self, data):
        items = []
        modules = data.get("list") if isinstance(data, dict) else None
        for module in modules if isinstance(modules, list) else []:
            if not isinstance(module, dict):
                continue
            rows = module.get("list") or module.get("vod_list") or module.get("items") or []
            if isinstance(rows, list):
                items.extend(rows)
        cards = []
        for item in items:
            card = self._card(item)
            if card:
                cards.append(card)
        if cards and self._cache:
            self._cache.put("home_cards", cards)
        return cards

    # -- 列表 -----------------------------------------------------

    def categoryContent(self, tid, pg, filter=None, extend=None):
        self._ready()
        page = self._page_no(pg)
        tid = _txt(tid) or "0"
        ext = extend if isinstance(extend, dict) else {}
        payload = {
            "phone_type": 3,
            "tid": self._int(tid),
            "page": page,
            "pageSize": PAGE_SIZE,
        }
        for key in ("sort", "area", "year", "class"):
            value = _txt(ext.get(key))
            if value and value != "0":
                payload[key] = value if key == "sort" else self._int(value)
        try:
            data = self._api(EP_LIST, payload, ttl=300, stale_ttl=7 * 86400)
            return self._page_result(data, page)
        except Exception as exc:
            return {
                "list": [self._diag_card("分类", exc)],
                "page": page,
                "pagecount": max(1, page),
                "limit": PAGE_SIZE,
                "total": 0,
            }

    def _page_result(self, data, page):
        rows = data.get("list") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            rows = data.get("data") if isinstance(data, dict) else None
        cards = []
        for item in rows if isinstance(rows, list) else []:
            card = self._card(item)
            if card:
                cards.append(card)
        total = self._int((data or {}).get("total")) if isinstance(data, dict) else 0
        if total > 0 and cards:
            pagecount = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        elif cards and len(cards) >= PAGE_SIZE:
            pagecount = page + 1
        else:
            pagecount = max(1, page)
        return {
            "list": cards,
            "page": page,
            "pagecount": pagecount,
            "limit": PAGE_SIZE,
            "total": total if total > 0 else len(cards),
        }

    def _card(self, item):
        if not isinstance(item, dict):
            return None
        vid = _first(item.get("vod_id"), item.get("id"))
        name = clean_text(_first(item.get("vod_name"), item.get("c_name"), item.get("name")))
        if not vid or not name:
            return None
        if _is_minor(name, item.get("vod_remarks")):
            return None
        remarks = clean_text(_first(item.get("new_continue"), item.get("vod_continu"),
                                    item.get("vod_remarks"), item.get("remarks")))
        if not remarks:
            score = _first(item.get("vod_scroe"), item.get("vod_douban_score"))
            if score and score != "0":
                remarks = "评分 " + score
        if not remarks:
            year = _first(item.get("vod_year"), item.get("year"))
            if year and year != "0":
                remarks = year
        return {
            "vod_id": vid,
            "vod_name": desensitize(name),
            "vod_pic": _first(item.get("vod_pic"), item.get("c_pic"), item.get("pic")),
            "vod_remarks": desensitize(remarks),
            "style": {"type": "rect", "ratio": POSTER_RATIO},
        }

    # -- 详情（只映射站点真实字段） -------------------------------

    def detailContent(self, ids):
        self._ready()
        vids = self._ids(ids)
        if not vids:
            return {"list": []}
        if len(vids) == 1 and vids[0] in ("diag", "__diag__"):
            return {"list": [self._diag_detail()]}
        out, err = [], ""
        for vid in vids:
            try:
                item = self._detail(vid)
            except Exception as exc:
                err = str(exc)[:200]
                continue
            if item:
                out.append(item)
        if not out:
            return {"list": [], "msg": err or "未找到该影片"}
        return {"list": out}

    def _detail(self, vid):
        raw_id = _txt(vid)
        # 详情与剧集列表同时发：两条请求并行，详情首加载直接砍掉一半等待
        pre = {}

        def warm():
            try:
                pre["eps"] = self._play_entries(raw_id)
            except Exception:
                pre["eps"] = []

        warm_thread = threading.Thread(target=warm, name="gz-eps", daemon=True)
        warm_thread.start()
        data = self._api(
            EP_DETAIL, {"phone_type": 3, "vod_id": raw_id},
            ttl=600, stale_ttl=3 * 86400,
        )
        vod = data.get("vodInfo") or data.get("vod") or {}
        if not isinstance(vod, dict) or not vod:
            raise RuntimeError("站点未返回详情")
        real_id = _first(vod.get("vod_id"), vid)
        name = clean_text(_first(vod.get("vod_name"), vod.get("name")))
        if not name:
            raise RuntimeError("详情缺少片名")
        self._remember_ref(real_id, name)
        content = clean_text(_first(
            vod.get("vod_content"), vod.get("vod_use_content"),
            vod.get("vod_blurb"), vod.get("vod_intro"),
            vod.get("vod_des"), vod.get("vod_desc"),
        ))
        if _is_minor(name, content):
            raise RuntimeError("已按内容安全规则过滤")
        actor = clean_people(vod.get("vod_actor"))
        director = clean_people(_first(vod.get("vod_director"), vod.get("vod_director_name")))
        area = clean_text(_first(vod.get("vod_area"), vod.get("area")))
        year = _first(vod.get("vod_year"), vod.get("year"))
        remarks = clean_text(_first(vod.get("vod_continu"), vod.get("vod_remarks")))
        if remarks in ("0", "0.0", "null"):
            remarks = ""
        if not remarks:
            score = _first(vod.get("vod_scroe"), vod.get("vod_douban_score"))
            if score and score != "0":
                remarks = "评分 " + score
        if not remarks and year and year != "0":
            remarks = year
        # 简介为空时只拼站点事实字段，绝不编造、绝不加水印
        if not content:
            facts = []
            if area:
                facts.append("地区：" + area)
            if year and year != "0":
                facts.append("年份：" + year)
            if remarks:
                facts.append("状态：" + remarks)
            if director:
                facts.append("导演：" + director)
            if actor:
                facts.append("演员：" + actor)
            content = "\n".join(facts)
        try:
            warm_thread.join(1.2)
        except Exception:
            pass
        lines = self._lines_of(vod, real_id,
                               pre.get("eps") if _txt(real_id) == raw_id else None)
        if not lines:
            raise RuntimeError("站点未返回可播放剧集")
        froms = [line_name for line_name, _eps in lines]
        urls = ["#".join(self._ep_text(ep) for ep in eps) for _name, eps in lines]
        while len(urls) < len(froms):
            urls.append("")
        if len(urls) > len(froms):
            for idx in range(len(froms), len(urls)):
                froms.append("线路%d" % (idx + 1))
        return {
            "vod_id": _txt(real_id),
            "vod_name": desensitize(name),
            "vod_pic": _first(vod.get("vod_pic"), vod.get("pic"), vod.get("vod_pic_thumb")),
            "vod_actor": desensitize(actor),
            "vod_director": desensitize(director),
            "vod_area": desensitize(area),
            "vod_year": _txt(year) if year != "0" else "",
            "vod_remarks": desensitize(remarks),
            "vod_content": desensitize(content),
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }

    def _ep_text(self, episode):
        name, ref = episode
        name = re.sub(r"[$#]", "", _txt(name)) or "正片"
        return "%s$%s" % (name, _txt(ref))

    def _lines_of(self, vod, vid, preset=None):
        froms = _txt(vod.get("vod_play_from"))
        urls = _txt(vod.get("vod_play_url"))
        lines = []
        if froms and urls:
            parts_from = [x for x in froms.split("$$$")]
            parts_url = urls.split("$$$")
            for idx, line_name in enumerate(parts_from):
                raw = parts_url[idx] if idx < len(parts_url) else ""
                eps = self._parse_eps(raw)
                if eps:
                    lines.append((self._line_name(line_name, idx), eps))
        if lines:
            return lines
        entries = preset if isinstance(preset, list) and preset else self._play_entries(vid)
        if not entries:
            direct = _first(vod.get("play_url"), vod.get("vod_play_url_raw"))
            if direct.startswith("http"):
                return [("线路1", [("正片", direct)])]
            return []
        groups, order = {}, []
        for entry in entries:
            key = _txt(entry.get("from"))
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append(entry)
        for idx, key in enumerate(order):
            eps = []
            for entry in groups[key]:
                ref = _first(entry.get("ref"), entry.get("url"))
                if not ref:
                    continue
                label = re.sub(r"[$#]", "", _txt(entry.get("name"))) or ("第%d集" % (len(eps) + 1))
                eps.append((label, ref))
            if eps:
                lines.append((self._line_name(key, idx), eps))
        return lines

    def _line_name(self, raw, idx):
        name = clean_text(raw)
        for bad in ("选择播放源", "播放线路", "展开", "收起", "更多"):
            name = name.replace(bad, "")
        return name.strip() or ("线路%d" % (idx + 1))

    def _parse_eps(self, raw):
        out = []
        for name, url in _parse_episodes(raw):
            url = _txt(url)
            if not url:
                continue
            label = re.sub(r"[$#]", "", name) or ("第%d集" % (len(out) + 1))
            out.append((label, url))
        return out

    def _play_entries(self, vid, ignore_cache=False, deadline=0):
        vid = _txt(vid)
        key = "eps|" + vid
        if not ignore_cache and self._cache is not None:
            hit = self._cache.get(key, 300)
            if isinstance(hit, list) and hit:
                return hit
        entries, seen = [], set()

        def page_budget(default=3.6):
            """剧集分页也要吃 playerContent 的总预算，不能把壳拖到超时空白。"""
            if not deadline:
                return default
            return max(1.2, min(default, deadline - _now()))

        def absorb(rows):
            for row in rows if isinstance(rows, list) else []:
                if not isinstance(row, dict):
                    continue
                vurl_id = _first(row.get("vurl_id"), row.get("id"))
                sort = self._int(_first(row.get("sort"), row.get("index")))
                url = _first(row.get("url"), row.get("play_url"), row.get("vurl"))
                name = re.sub(r"[$#]", "", _txt(row.get("name")))
                if not vurl_id and not url:
                    continue
                dedup_key = "%s|%s" % (vurl_id, sort)
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                entries.append({
                    "name": name,
                    "vurl_id": vurl_id,
                    "sort": sort,
                    "url": url,
                    "from": _first(row.get("vurl_name"), row.get("from"), row.get("line")),
                    "ref": "gz|%s|%s|%s" % (vid, vurl_id, sort),
                })

        first = self._fetch_eps_page(vid, 1, page_budget())
        if first is None:
            # 【v4】/Pc 剧集接口异常 → /H5 同路由兜底（同一后端，无需签名）
            first = self._h5_api("/H5/Resource/GetOnePlayList",
                                 {"phone_type": 1, "vod_id": vid, "page": 1})
        if first is None:
            return []
        total = self._int(first.get("total_vod_vurl"))
        rows1 = first.get("urls") or []
        absorb(rows1)
        per = len(rows1) if isinstance(rows1, list) else 0
        pages = 1
        if total and per and total > len(entries):
            pages = min(12, (total + per - 1) // per)
        if pages > 1:
            done = queue.Queue()

            def worker(p):
                done.put(self._fetch_eps_page(vid, p, page_budget(2.6)))

            for p in range(2, pages + 1):
                threading.Thread(target=worker, args=(p,), daemon=True, name="gz-eps").start()
            for _ in range(pages - 1):
                left = (deadline - _now()) if deadline else 4.0
                if left <= 0.2:
                    break
                try:
                    data = done.get(timeout=min(4.0, left))
                except queue.Empty:
                    break
                if isinstance(data, dict):
                    absorb(data.get("urls") or [])
        if entries:
            # 并发拉页会乱序：按「线路首次出现顺序 + 集号」稳定排序，保证线路/集数顺序正确
            order = {}
            for e in entries:
                key = _txt(e.get("from"))
                if key not in order:
                    order[key] = len(order)
            entries.sort(key=lambda e: (order.get(_txt(e.get("from")), 99),
                                        self._int(e.get("sort"))))
            if self._cache is not None:
                self._cache.put(key, entries)
        return entries

    def _fetch_eps_page(self, vid, page, budget=3.6):
        try:
            return self._api(
                EP_PLAYLIST,
                {"phone_type": 3, "vod_id": vid, "page": page, "pageSize": EP_PAGE_SIZE},
                ttl=120, stale_ttl=86400, budget=budget,
            )
        except Exception:
            return None

    def _pick_entry(self, entries, vurl_id, sort):
        for entry in entries:
            if entry.get("vurl_id") == vurl_id and entry.get("sort") == sort:
                return entry
        same_line = [e for e in entries if e.get("vurl_id") == vurl_id]
        if same_line:
            return min(same_line, key=lambda e: abs(self._int(e.get("sort")) - sort))
        same_sort = [e for e in entries if e.get("sort") == sort]
        if same_sort:
            return same_sort[0]
        return None

    def _parse_ref(self, raw):
        parts = _txt(raw).split("|")
        if len(parts) >= 4 and parts[0] == "gz":
            return parts[1], parts[2], self._int(parts[3])
        parts = _txt(raw).split(":")
        if len(parts) == 3:
            return parts[0], parts[1], self._int(parts[2])
        return None

    # -- 搜索 -----------------------------------------------------

    def searchContent(self, key, quick=False, pg="1"):
        self._ready()
        page = self._page_no(pg)
        word = clean_text(key)
        if not word:
            return {"list": [], "page": page, "pagecount": max(1, page),
                    "limit": PAGE_SIZE, "total": 0}
        payload = {
            "phone_type": 3, "tid": 0, "area": 0, "year": 0,
            "sort": "d_id", "keywords": word,
            "page": page, "pageSize": PAGE_SIZE,
        }
        try:
            data = self._api(EP_LIST, payload, ttl=120, stale_ttl=86400)
            return self._page_result(data, page)
        except Exception as exc:
            return {"list": [], "page": page, "pagecount": max(1, page),
                    "limit": PAGE_SIZE, "total": 0, "msg": str(exc)[:120]}

    # -- 播放（实时取链 + 多线路自愈 + 清晰度） -------------------

    def playerContent(self, flag, id, vipFlags=None):
        """四壳入口：任何异常都必须返回可用字典，绝不让壳转圈后一片空白。"""
        try:
            return self._player_content(flag, id, vipFlags)
        except Exception as exc:
            raw = _txt(id)
            err = (_txt(exc) or "未知异常")[:60]
            if raw.startswith("http"):
                try:
                    hdr = self._play_header_for(raw)
                except Exception:
                    hdr = {"User-Agent": UA}
                return {"parse": 0, "jx": 0, "url": raw, "header": hdr, "msg": err}
            return {"parse": 0, "msg": "播放异常:%s" % err}

    def _player_content(self, flag, id, vipFlags=None):
        self._ready()
        self._last_play_err = ""
        self._last_qualities = []
        # 全流程硬预算：超过就直接给播放器/嗅探，绝不把壳拖到超时报「播放失败」
        deadline = _now() + PLAY_BUDGET
        raw = _txt(id)
        if not raw:
            return {"parse": 0, "msg": "播放地址为空"}
        if raw.startswith("http"):
            result = self._resolve(raw, deep=True, deadline=deadline)
            if result:
                return result
            if _media_kind(raw) or _probe_media(raw):
                # 直链形态就算探活超时也交给播放器试，不判死
                return {"parse": 0, "url": raw, "header": self._play_header_for(raw),
                        "msg": self._last_play_err}
            return {"parse": 1, "url": raw, "header": self._play_header_for(raw),
                    "msg": self._last_play_err}
        ref = self._parse_ref(raw)
        if not ref:
            return {"parse": 0, "msg": "播放地址无效"}
        vid, vurl_id, sort = ref
        entries = self._play_entries(vid, deadline=deadline)
        entry = self._pick_entry(entries, vurl_id, sort)
        if entry is None:
            entries = self._play_entries(vid, ignore_cache=True, deadline=deadline)
            entry = self._pick_entry(entries, vurl_id, sort)
        # 【v4】App 端点真链优先：配置了 ext.token 时由 App 接口下发
        app_url = ""
        if entry is not None:
            try:
                ad = self._app_call("/App/Resource/VurlDetail/showOne", {
                    "vod_id": _txt(vid),
                    "vurl_id": _txt(entry.get("vurl_id")),
                    "sort": self._int(entry.get("sort")),
                })
                if isinstance(ad, dict):
                    app_url = _txt(_first(ad.get("url"), ad.get("play_url")))
            except Exception:
                app_url = ""
        if app_url.startswith("http") and _media_kind(app_url):
            r = self._resolve(app_url, deep=False, deadline=deadline)
            if r and r.get("url"):
                return r
        urls = self._play_candidates(entries, entry)
        if app_url.startswith("http") and app_url not in urls:
            urls = [app_url] + urls
        if not urls:
            # 剧集接口没给地址时，用详情里的 play_url 兜底（站点换版也不至于空手）
            try:
                d = self._api(EP_DETAIL, {"phone_type": 3, "vod_id": vid},
                              ttl=600, stale_ttl=86400,
                              budget=max(1.2, min(3.0, deadline - _now())))
                p = _first((d.get("vodInfo") or {}).get("play_url"),
                           (d.get("vodInfo") or {}).get("vod_play_url_raw"))
                if p.startswith("http"):
                    urls = [p]
            except Exception:
                pass
        if not urls:
            # 【v4】/Pc 详情失败 → 同一后端 /H5 路由兜底
            h5 = self._h5_api("/H5/Resource/GetVodInfo", {"phone_type": 1, "vod_id": vid})
            p = _first(((h5 or {}).get("vodInfo") or {}).get("play_url"))
            if p.startswith("http"):
                urls = [p]
        if not urls:
            return {"parse": 0, "msg": self._last_play_err or "未能取得播放地址"}
        result = self._resolve_many(urls, deadline)
        if result:
            return result
        # 兜底 1：直链形态一律 parse=0 直接交播放器。
        # 「我们探活被 CDN 拒」不等于「播放器播不了」；而 parse=1 让壳去 WebView 嗅探，
        # 对 m3u8 几乎必然失败——这就是「转圈后空白 / 播放失败」的主要来源。
        direct = [u for u in urls if _media_kind(u)]
        if direct:
            # 【v4】同路径换媒体域：CDN 换名/被拒时无需改代码即可自愈
            for cand in direct[:2]:
                alt = self._media_failover(cand, deadline)
                if alt:
                    return self._play_ok(alt, _media_kind(alt))
            u = direct[0]
            msg = self._last_play_err or ""
            if "403" in msg:
                msg = "片源CDN拒绝访问(HTTP403)，站点播放源维护中，请稍后重试"
            return self._play_ok(u, _media_kind(u), msg=msg)
        # 兜底 2：一个直链形态都没有，才把网页交给壳嗅探
        page = urls[0]
        return {"parse": 1, "url": page, "header": self._play_header_for(page),
                "msg": self._last_play_err or "已交壳嗅探"}

    def _play_candidates(self, entries, entry):
        """本集 > 同集其它线路 > 同线路其它集 > 其余；每段内直链排前面。

        注意顺序：绝不把「同线路第2集」放在「其它线路第1集」前面，
        否则第 1 集死链时会把用户带去看第 2 集。
        """
        seg1, seg2, seg3, seg4 = [], [], [], []
        if entry is not None and entry.get("url"):
            seg1.append(entry["url"])
        if entry is not None:
            sort = entry.get("sort")
            line = entry.get("from")
            for other in entries:
                if other is entry or not other.get("url"):
                    continue
                if other.get("sort") == sort and other["url"] not in seg1:
                    seg2.append(other["url"])
            for other in entries:
                if other is entry or not other.get("url"):
                    continue
                if other.get("from") == line and other["url"] not in seg1:
                    seg3.append(other["url"])
        for other in entries:
            url = other.get("url")
            if url and url not in seg1:
                seg4.append(url)

        def order(seg):
            return ([u for u in seg if _media_kind(u)]
                    + [u for u in seg if not _media_kind(u)])

        out, seen = [], set()
        for seg in (seg1, seg2, seg3, seg4):
            for u in order(seg):
                if u not in seen:
                    seen.add(u)
                    out.append(u)
        return out[:12]

    # -- 【v4】App 接口层（ext.token 提供时启用；缺 Crypto 自动跳过） ------
    def _api_base(self):
        host = ""
        try:
            host = self._pool.active() if self._pool else ""
        except Exception:
            host = ""
        host = host or _host_of(API_SEEDS[0])
        return "%s://%s" % (self._scheme.get(host, "https"), host)

    def _device_id(self):
        if not getattr(self, "_dev_id", ""):
            try:
                sd = hashlib.md5(b"gz-device-v15-seed").hexdigest()
                self._dev_id = str(864150060000000 + (int(sd[:8], 16) % 10000))
            except Exception:
                self._dev_id = "864150060004281"
        return self._dev_id

    def _app_token(self):
        ext = self.ext if isinstance(self.ext, dict) else {}
        return _txt(_first(ext.get("token"), ext.get("app_token"), ext.get("auid")))

    def _app_headers(self):
        return {
            "User-Agent": APP_UA,
            "code": "GZ0369",
            "deviceId": self._device_id(),
            "lang": "zh_cn",
            "Content-Type": "application/json",
        }

    def _app_call(self, endpoint, payload):
        """App API 信封请求：返回解密后的 dict，任一步失败返回 None。"""
        token = self._app_token()
        if not token:
            return None
        try:
            self._ready()
            from Crypto.Cipher import AES as _AES, PKCS1_v1_5 as _PK
            from Crypto.PublicKey import RSA as _RSA
            from Crypto.Util.Padding import pad as _pad, unpad as _unpad
        except Exception:
            return None
        try:
            raw = json.dumps(payload, separators=(",", ":"))
            rk = _AES.new(APP_AES_KEY.encode(), _AES.MODE_CBC, APP_AES_IV.encode()) \
                .encrypt(_pad(raw.encode(), 16)).hex().upper()
            pub = _RSA.import_key("-----BEGIN PUBLIC KEY-----\n" + APP_RSA_PUBLIC
                                  + "\n-----END PUBLIC KEY-----")
            keys = base64.b64encode(_PK.new(pub).encrypt(
                json.dumps({"iv": APP_AES_IV, "key": APP_AES_KEY}).encode())).decode()
            stamp = str(int(_now()))
            sign = hashlib.md5(("token_id=,token=%s,phone_type=1,request_key=%s,"
                                "app_id=1,time=%s,keys=%s%s"
                                % (token, rk, stamp, keys, APP_SIGN_TAIL)).encode()).hexdigest()
            body = {"token": token, "token_id": "", "phone_type": "1", "time": stamp,
                    "phone_model": "xiaomi-25031", "keys": keys, "request_key": rk,
                    "signature": sign, "app_id": "1", "ad_version": "1"}
            code, data, _ = self._fetcher.request(
                self._api_base() + endpoint, "POST", body,
                headers=self._app_headers(), timeout=(2.0, 5.0))
            if code != 200 or not data:
                return None
            j = json.loads(data.decode("utf-8", "ignore"))
            if j.get("code") != 200:
                return None
            sec = j.get("data") or {}
            info = json.loads(_PK.new(_RSA.import_key(APP_RSA_PRIVATE))
                              .decrypt(base64.b64decode(sec.get("keys", "")), None).decode())
            plain = _unpad(_AES.new(info["key"].encode(), _AES.MODE_CBC, info["iv"].encode())
                           .decrypt(bytes.fromhex(sec.get("response_key", ""))), 16).decode()
            return json.loads(plain)
        except Exception:
            return None

    # -- 【v4】H5 接口兜底：/Pc 异常时同一后端的 /H5 路由 --------
    def _h5_api(self, endpoint, payload):
        try:
            self._ready()
            code, data, _ = self._fetcher.request(
                self._api_base() + endpoint, "POST", payload,
                headers=self._play_header(), timeout=(2.0, 4.0))
            if code != 200 or not data:
                return None
            j = json.loads(data.decode("utf-8", "ignore"))
            if j.get("code") == 200 and isinstance(j.get("data"), dict):
                return j["data"]
        except Exception:
            pass
        return None

    # -- 【v4】媒体域故障转移：同路径换宿主，自愈 CDN 换名/被拒 --------
    def _alt_media_hosts(self, host):
        out = []
        ext = self.ext if isinstance(self.ext, dict) else {}
        raw = _first(ext.get("media_hosts"), ext.get("media_host"))
        if isinstance(raw, str) and raw:
            out.extend(x.strip() for x in re.split(r"[,\s;]+", raw) if x.strip())
        with self._media_lock:
            out.extend(sorted(getattr(self, "_media_alt", set()) or []))
        root_host = _host_of(host)
        parts = root_host.split(".") if root_host else []
        if len(parts) >= 3:
            pre, stem, tld = parts[0], ".".join(parts[1:-1]), parts[-1]
            for alt in ("wjm2", "wjm3", "wjm4", "cdn", "v", "vd", "media", "hls", "play"):
                if alt != pre:
                    out.append("%s.%s.%s" % (alt, stem, tld))
        seen, res = set(), []
        for item in out:
            item = _host_of(item) if "://" in item else _txt(item).strip().lower()
            if item and item != root_host and item not in seen:
                seen.add(item)
                res.append(item)
        return res

    @staticmethod
    def _swap_host(url, host):
        try:
            p = urlsplit(url)
            if not p.netloc or not host:
                return ""
            query = ("?" + p.query) if p.query else ""
            return "%s://%s%s%s" % (p.scheme or "https", host, p.path or "/", query)
        except Exception:
            return ""

    def _media_failover(self, url, deadline):
        for alt in self._alt_media_hosts(_host_of(url))[:6]:
            if _now() >= deadline:
                break
            cand = self._swap_host(url, alt)
            if not cand:
                continue
            state, _info = self._probe(cand, budget=1.6)
            if state == "ok":
                with self._media_lock:
                    self._media_alt.add(alt)
                return cand
        return ""

    def _resolve_many(self, urls, deadline):
        """并发探活前几个候选，谁先确认可播就用谁；总耗时锁在 deadline 内。"""
        if not urls:
            return None
        box = queue.Queue()

        def worker(u):
            try:
                box.put((u, self._resolve(u, deep=False, deadline=deadline)))
            except Exception:
                box.put((u, None))

        limit = min(PLAY_CANDIDATES, len(urls))
        for u in urls[:limit]:
            threading.Thread(target=worker, args=(u,), daemon=True, name="gz-play").start()
        first_page = ""
        first_direct = ""
        for _ in range(limit):
            left = deadline - _now()
            if left <= 0:
                break
            try:
                u, res = box.get(timeout=left)
            except queue.Empty:
                break
            if res and res.get("parse") == 0 and res.get("url"):
                return res
            if u and _media_kind(u) and not first_direct:
                first_direct = u
            if not first_page and u and not _media_kind(u):
                first_page = u
        # 候选全是播放页：用剩余预算抽链（最多试 2 个）
        tries = [u for u in ([first_page] + [x for x in urls if not _media_kind(x)]) if u][:2]
        for u in tries:
            if _now() >= deadline:
                break
            res = self._resolve(u, deep=True, deadline=deadline)
            if res:
                return res
        # 直链候选一个都没确认：交给播放器试，别判死
        if first_direct:
            return self._play_ok(first_direct, _media_kind(first_direct),
                                 msg=self._last_play_err)
        return None

    def _resolve(self, url, deep=True, deadline=0):
        url = _txt(url)
        if not url.startswith("http"):
            return None
        if deadline and _now() > deadline:
            return None
        kind = _media_kind(url)
        if kind or _probe_media(url):
            state, info = self._probe(url)
            if state == "dead":
                self._last_play_err = "%s 失效(%s)" % (kind or "直链", info)
                return None
            if state == "html":
                # 200 但回来的是网页：防盗链错误页/站点首页，绝不能当视频交给播放器
                self._last_play_err = "返回网页而非视频(疑似防盗链)"
                return None
            if not kind and info == "hls":
                kind = "m3u8"
            # unknown（超时 / 我们被 CDN 拒 / 内容不透明）一律放行：
            # 播放器的网络栈与探活不同，宁可让它试一次，也不要在这里判死
            self._remember_media(url)
            return self._play_ok(url, kind)
        if not deep:
            return None
        # 播放页：抓页面抽真链
        left = max(1.0, deadline - _now()) if deadline else 3.4
        code, body, final = self._fetcher.request(
            url, "GET", headers=self._play_header(),
            timeout=(1.6, min(3.4, left)), max_bytes=400000,
        )
        if code == 200 and body:
            text = body.decode("utf-8", "ignore")
            cands = _extract_media(text, final or url)
            if cands:
                good = self._probe_group(cands[:3], min(2.4, max(0.8, deadline - _now())))
                if good:
                    self._remember_media(good[0])
                    return self._play_ok(good[0], _media_kind(good[0]))
            if "#extm3u" in text.lower():
                self._remember_media(url)
                return self._play_ok(url, "m3u8")
            self._last_play_err = "页面未发现媒体链(HTTP%s)" % code
        else:
            self._last_play_err = "播放页打不开(HTTP%s)" % code
        return None

    def _probe_group(self, urls, budget):
        """并发探活一组候选，返回第一个非 dead 的。"""
        if not urls:
            return []
        box = queue.Queue()

        def worker(u):
            try:
                box.put((u, self._probe(u)[0]))
            except Exception:
                box.put((u, "unknown"))

        for u in urls:
            threading.Thread(target=worker, args=(u,), daemon=True, name="gz-probe").start()
        good = []
        end = _now() + max(0.6, budget)
        for _ in range(len(urls)):
            left = end - _now()
            if left <= 0:
                break
            try:
                u, state = box.get(timeout=left)
            except queue.Empty:
                break
            if state not in ("dead", "html"):
                good.append(u)
        return good

    def _probe(self, url, budget=0):
        """探活只回答一个问题：这条能不能直接播。

        关键原则：**绝不因为「我们自己的请求姿势被 CDN 拒」就判死。**
        顺序为先窄后宽，任一姿势拿到 2xx 就记住这套头（后面原样交给播放器）：
            1) 原头 + Range（省流量，普通 CDN 最快）
            2) 原头不带 Range（HLS 服务器大量只认这种，带 Range 直接 403）
            3) 站点域 / 无 Referer / APP 原生 UA（防盗链退让）
        只有 404/410 和「200 但返回网页」才算真死；401/403 一律降级为 unknown。
        """
        host = _host_of(url)
        base = self._media_hdr.get(host) or self._play_header()
        end = _now() + (budget or PROBE_BUDGET)

        variants = []

        def add(name, hdr):
            item = {k: v for k, v in (hdr or {}).items() if v}
            item["Accept-Encoding"] = "identity"
            variants.append((name, item))

        ranged = dict(base)
        ranged["Range"] = "bytes=0-2047"
        add("range", ranged)
        add("plain", dict(base))
        for idx, alt in enumerate(self._header_variants()):
            add("alt%d" % idx, alt)
        if host:
            # 少数 CDN 只认「媒体域自己」当 Referer
            add("self", {"User-Agent": self._ua, "Referer": "https://%s/" % host})

        last_code = -1
        for name, hdr in variants:
            left = end - _now()
            if left <= 0.3:
                break
            code, body, _ = self._fetcher.request(
                url, "GET", headers=hdr,
                timeout=(min(1.6, left), min(2.6, left)),
                max_bytes=PROBE_BYTES,
            )
            last_code = code
            if code == 0:
                continue                     # 超时：换姿势再试，不判死
            if code in (404, 410):
                return "dead", "HTTP%s" % code
            if code >= 400:
                continue                     # 401/403/416 等：换姿势，不判死
            head = body or b""
            low = head[:1024].lower().lstrip()
            self._last_probe = (url, head)
            ctype = ""
            try:
                ctype = _txt(self._fetcher._last_headers.get("content-type")).lower()
            except Exception:
                ctype = ""
            is_media = (
                low.startswith(b"#extm3u")
                or b"ftyp" in head[:64]
                or low[:2] in (b"\xff\xd8", b"\x89p")
                or low[:4] in (b"\x1aE\xdf\xa3", b"FLV\x01", b"RIFF", b"OggS")
                or low[:1] == b"\x47"
                or "mpegurl" in ctype
                or ctype.startswith("video/")
                or ctype.startswith("audio/")
                or "octet-stream" in ctype
            )
            if is_media:
                # 这套头能过 → 原样交给播放器（去掉只对探活有意义的头）
                if host:
                    self._media_hdr[host] = {
                        k: v for k, v in hdr.items()
                        if k.lower() not in ("range", "accept-encoding")
                    }
                return ("ok", "hls" if low.startswith(b"#extm3u") else "media")
            if low.startswith(b"<!doctype") or low.startswith(b"<html") or low.startswith(b"{"):
                return "html", "html"
            # 200 但形态不认识（可能是 CDN 对 Range 的特殊响应）：换姿势再确认一次
            continue
        if last_code <= 0:
            return "unknown", "timeout"
        if last_code == 200:
            return "unknown", "opaque"
        return "unknown", "HTTP%s" % last_code

    def _play_ok(self, url, kind, msg=""):
        data = {"parse": 0, "jx": 0, "url": url, "header": self._play_header_for(url)}
        fmt = _fmt_of(kind)
        if fmt:
            data["format"] = fmt
        if msg:
            data["msg"] = msg
        if kind == "m3u8":
            # 清晰度解析要再发一次请求（最多 4.5s），绝不能挡在起播前面：
            # 甩到后台线程，解析到就存起来供诊断用，起播不被它拖慢
            self._qualities_bg(url)
        return data

    def _qualities_bg(self, url):
        key = _txt(url)
        if not key:
            return
        with self._media_lock:
            if key in self._q_seen:
                return
            self._q_seen.add(key)
            if len(self._q_seen) > 64:
                self._q_seen.clear()
                self._q_seen.add(key)

        def run():
            try:
                self._last_qualities = self._qualities(key)
            except Exception:
                pass

        try:
            threading.Thread(target=run, daemon=True, name="gz-quality").start()
        except Exception:
            pass

    def _qualities(self, url):
        # 探活时已读过一份 body：直接复用，绝不为清晰度再拖一次起播
        body = b""
        if isinstance(self._last_probe, tuple) and self._last_probe[0] == url:
            body = self._last_probe[1] or b""
        if len(body) < 64:
            try:
                code, body, _ = self._fetcher.request(
                    url, "GET", headers=self._play_header(),
                    timeout=(1.2, 1.8), max_bytes=60000
                )
                if code != 200 or not body:
                    return []
            except Exception:
                return []
        text = body.decode("utf-8", "ignore")
        if "#EXT-X-STREAM-INF" not in text:
            return ["单码率"]
        found = []
        for line in text.splitlines():
            if line.strip().upper().startswith("#EXT-X-STREAM-INF"):
                res = re.search(r"RESOLUTION=(\d+x\d+)", line, re.I)
                name = re.search(r'NAME="([^"]+)"', line, re.I)
                if res:
                    found.append(res.group(1))
                elif name:
                    found.append(name.group(1))
        return list(dict.fromkeys(found))

    def _play_header(self):
        origin = _origin(self.siteUrl) or self.siteUrl
        return {
            "User-Agent": self._ua,
            "Referer": origin + "/",
            "Origin": origin,
        }

    def _header_variants(self):
        """防盗链退让顺序：无 Referer → www 站点 → APP 原生 UA → 媒体域自身 Referer。"""
        out = [{"User-Agent": self._ua}]
        host = _host_of(self.siteUrl)
        if host and not host.startswith("www."):
            alt = self._play_header()
            alt["Referer"] = "https://www.%s/" % host
            alt["Origin"] = "https://www.%s" % host
            out.append(alt)
        if UA_APP and UA_APP != self._ua:
            out.append({"User-Agent": UA_APP})
            if host:
                out.append({"User-Agent": UA_APP, "Referer": "https://%s/" % host})
        return out

    def _play_header_for(self, url):
        """该媒体域用哪套头能过，就把哪套交给播放器（否则播放器必 403）。"""
        host = _host_of(url)
        hit = self._media_hdr.get(host)
        if isinstance(hit, dict) and hit:
            return dict(hit)
        if host in self._ref_bad:
            return {"User-Agent": self._ua}
        return self._play_header()

    def _remember_media(self, url):
        host = _host_of(url)
        if host:
            with self._media_lock:
                self._media_hosts.add(host)

    # -- 代理 / 动作 / 诊断 ---------------------------------------

    def proxy(self, url, param):
        """四壳兼容：壳以 proxy(url, param) 回调代理能力。未配置代理时不接管。"""
        try:
            if self.getProxyUrl() and str(url).startswith("proxy://"):
                return self.localProxy(param if param else {"url": url})
        except Exception:
            return None
        return None

    def localProxy(self, param):
        params = param if isinstance(param, dict) else {}
        if not params and isinstance(param, str):
            text = unquote(param)
            try:
                params = json.loads(text)
            except Exception:
                try:
                    params = {k: (v[0] if v else "") for k, v in parse_qs(text).items()}
                except Exception:
                    params = {}
        target = _first(params.get("url"), params.get("u"))
        if not target.startswith("http"):
            return [400, "text/plain", b"bad url"]
        code, body, final = self._fetcher.request(
            target, "GET", headers=self._play_header(),
            timeout=(3.0, 12.0), max_bytes=12 * 1024 * 1024,
        )
        if code != 200 or not body:
            return [502, "text/plain", b"upstream error"]
        head = body[:512].lower()
        if b"#extm3u" in head or target.lower().split("?")[0].endswith(".m3u8"):
            text = self._clean_m3u8(body.decode("utf-8", "ignore"), final or target)
            return [200, "application/vnd.apple.mpegurl", text.encode("utf-8")]
        return [200, self._sniff_mime(body), body]

    def _clean_m3u8(self, text, base):
        out = []
        for line in _txt(text).splitlines():
            raw = line.strip()
            if not raw:
                continue
            if raw.startswith("#"):
                out.append(raw)
                continue
            low = raw.lower()
            if any(word in low for word in ("/ad/", "/ads/", "advert", "promo", "guanggao")):
                continue
            out.append(_abs_url(base, raw))
        return "\n".join(out) + "\n"

    def _sniff_mime(self, body):
        if body[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if body[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
            return "image/webp"
        if body[:6] in (b"GIF87a", b"GIF89a"):
            return "image/gif"
        return "application/octet-stream"

    def action(self, action):
        act = _txt(action).lower()
        self._ready()
        if act in ("retry", "refresh", "刷新"):
            if self._cache:
                self._cache.clear()
            self._disc_ts = 0
            self._dead_until = 0.0
            host = self._ensure_host(force=True)
            return {"msg": "已重置：%s" % (host or "无可用域")}
        if act in ("diag", "诊断"):
            return {"msg": self._diag_text()}
        if act in ("qualities", "清晰度"):
            return {"msg": "清晰度：%s" % ("/".join(self._last_qualities) or "未探测")}
        return {"msg": "ok"}

    def isVideoFormat(self, url):
        return bool(_media_kind(url)) or "#extm3u" in _txt(url).lower()

    def manualVideoCheck(self):
        return False

    def _diag_text(self):
        parts = ["域名池：" + (self._pool.snapshot() if self._pool else "未初始化")]
        if self._nine:
            parts.append("发现：" + json.dumps(self._nine.log, ensure_ascii=False))
        if self._last_play_err:
            parts.append("播放：" + self._last_play_err)
        if self._last_qualities:
            parts.append("清晰度：" + "/".join(self._last_qualities))
        return " | ".join(parts)

    def _diag_card(self, where, err):
        cause = str(err)[:180] if err else "未知"
        pool = self._pool.snapshot() if self._pool else ""
        return {
            "vod_id": "diag",
            "vod_name": "⚠ %s接口异常 · 点按重试" % where,
            "vod_pic": "",
            "vod_remarks": "诊断",
            "vod_content": "原因：%s\n域名池：%s\n点按此卡可重试并重置域名池。" % (cause, pool),
        }

    def _diag_detail(self):
        return {
            "vod_id": "diag",
            "vod_name": "运行诊断",
            "vod_pic": "",
            "vod_remarks": SPIDER_VERSION,
            "vod_content": self._diag_text(),
            "vod_play_from": "",
            "vod_play_url": "",
        }

    # -- 杂项 -----------------------------------------------------

    def _ids(self, ids):
        if isinstance(ids, (list, tuple)):
            return [_txt(x) for x in ids if _txt(x)]
        text = _txt(ids)
        if not text:
            return []
        if text.startswith("["):
            try:
                data = json.loads(text)
                if isinstance(data, list):
                    return [_txt(x) for x in data if _txt(x)]
            except Exception:
                pass
        return [x for x in re.split(r"[,;\s]+", text) if x]

    def _int(self, value):
        try:
            return int(float(_txt(value) or 0))
        except Exception:
            return 0

    def _page_no(self, value):
        page = self._int(value)
        return page if page > 0 else 1

#__STAMP_END__v1 （作者：tg傳説）
