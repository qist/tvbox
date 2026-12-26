# -*- coding: utf-8 -*-
# by @Qist
"""
咕噜 (咕噜咕噜 APP) - 内容均从互联网收集而来 仅供交流学习使用 严禁用于商业用途
动态读取 boot 下发的线路定义与解析接口模板，替代 jar 中写死的旧接口。
"""
import os
import re
import json
import time
import zlib
import base64
import hashlib
import hmac
import threading
import urllib.parse
import requests
from Crypto.Cipher import AES
from Crypto.PublicKey import ECC
from Crypto.Util.Padding import pad, unpad
from base.spider import Spider


class Spider(Spider):
    API_URL = 'http://103.45.132.22:19987/app/bn/v2'
    UA = 'Dalvik/2.1.0 (Linux; U; Android 11; Pixel 4)'
    SIGN_KEY = '8b9a908a05eac640e1ee06f52acaa741bfe4ba9e004eeffdbeb635e532e06666'

    # boot 未下发时的兜底映射
    GROUP_FALLBACK = {
        'zijianm3u8': 'VIP4K',
        'tocyyds': '自建4K-2',
        'PAN1': 'NS蓝光',
        'NBY': '小蚂蚁',
        'pylg': '自建蓝光',
        'qsvip': '神话蓝光',
        'vod_1080': 'NN蓝光',
        'zy1080_01': 'OO蓝光',
        'newxfyun': '自建4K',
    }
    PREFIX_FALLBACK = {
        'CO4K_': ('咖啡4K', 'https://co4k.1ljx.com:32010/api/?key=6db7285d-c228-4cee-918e-67a01ef7c3f8&url='),
        'rose_': ('咖啡4K', 'https://co4k.1ljx.com:32010/api/?key=6db7285d-c228-4cee-918e-67a01ef7c3f8&url='),
        'xfy-': ('新咕噜4K', 'http://172.247.189.48:7788/dsxt/api.php?user=xt&key=969632c8da19b3ef8c56e5b51011d5e0&j=19227eae77225a30&url='),
        'NBY-': ('蚂蚁', 'https://api.nbyjson.top:7788/api/?key=8LJohkjTZHC2F9ct48&url='),
        'qsvip-': ('熊出没', 'https://jf.hxx2023.cc/api?key=Uw5rZokFSAywqcLN&url='),
        'qingshan-': ('熊出没', 'https://jf.hxx2023.cc/api?key=Uw5rZokFSAywqcLN&url='),
        'JP-': ('旋风金牌', 'http://111.170.58.215:4470/api.php?id='),
    }
    COLLECTION_NAMES = {
        'dyttm3u8': '电影天堂', 'bfzym3u8': '暴风资源', 'lzm3u8': '量子资源',
        'ffm3u8': '非凡资源', 'qq': '腾讯视频', 'qiyi': '爱奇艺', 'youku': '优酷',
        'newxfyun': '新咕噜4K', 'xfyun': '咕噜4K二线', 'CO4K': '咖啡4K超清',
        'jplink': '金牌极速', 'rose': '玫瑰4K', 'NBY': '蚂蚁资源',
        'qsvip': '旋风VIP', 'qingshan': '青山资源',
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': self.UA, 'Content-Type': 'application/x-protobuf'})
        self.lock = threading.Lock()
        self.key = None
        self.sid = ''
        self.dev_id = ''
        self.templates = {}     # template_id -> {'name', 'url'}
        self.sources = {}       # group_key -> {'name', 'template_id', 'label'}
        self.timeout = 15

    def getName(self):
        return '咕噜'

    def init(self, extend=''):
        pass

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def destroy(self):
        pass

    @staticmethod
    def _varint(n):
        out = bytearray()
        while True:
            b = n & 127
            n >>= 7
            out.append(b | 128 if n else b)
            if not n:
                return bytes(out)

    @classmethod
    def _pb_var(cls, field, value):
        return cls._varint((field << 3) | 0) + cls._varint(value)

    @classmethod
    def _pb_bytes(cls, field, value):
        if isinstance(value, str):
            value = value.encode('utf-8')
        value = value or b''
        return cls._varint((field << 3) | 2) + cls._varint(len(value)) + value

    @staticmethod
    def _pb_decode(data):
        fields = []
        i = 0
        n = len(data or b'')
        while i < n:
            try:
                tag = 0
                shift = 0
                while True:
                    b = data[i]
                    i += 1
                    tag |= (b & 127) << shift
                    if not b & 128:
                        break
                    shift += 7
                field, wire = tag >> 3, tag & 7
                if wire == 0:
                    value, shift = 0, 0
                    while True:
                        b = data[i]
                        i += 1
                        value |= (b & 127) << shift
                        if not b & 128:
                            break
                        shift += 7
                    fields.append((field, 0, value))
                elif wire == 2:
                    length, shift = 0, 0
                    while True:
                        b = data[i]
                        i += 1
                        length |= (b & 127) << shift
                        if not b & 128:
                            break
                        shift += 7
                    fields.append((field, 2, data[i:i + length]))
                    i += length
                elif wire == 1:
                    fields.append((field, 1, data[i:i + 8]))
                    i += 8
                elif wire == 5:
                    fields.append((field, 5, data[i:i + 4]))
                    i += 4
                else:
                    break
            except Exception:
                break
        return fields

    @staticmethod
    def _deflate(data, level=6, raw=False):
        comp = zlib.compressobj(level, zlib.DEFLATED, -15 if raw else 15)
        return comp.compress(data) + comp.flush()

    @staticmethod
    def _inflate(data, raw=False):
        return zlib.decompress(data, -15 if raw else 15)

    def _handshake(self):
        priv = ECC.generate(curve='P-256')
        point = priv.public_key().pointQ
        pub = b'\x04' + int(point.x).to_bytes(32, 'big') + int(point.y).to_bytes(32, 'big')
        body = self._pb_bytes(1, pub) + self._pb_bytes(2, '1.0.0') + self._pb_bytes(
            3, self._pb_var(1, 1) + self._pb_var(2, 1) + self._pb_var(3, 1)
        )
        key = os.urandom(16).hex()
        iv = os.urandom(16)
        cipher = AES.new(key.encode('utf-8'), AES.MODE_CBC, iv)
        payload = iv + cipher.encrypt(pad(self._deflate(body, 5), 16))
        r = self.session.post(self.API_URL, headers={'X-Handshake-Key': key}, data=base64.b64encode(payload), timeout=self.timeout)
        raw = base64.b64decode(r.text.strip())
        plain = unpad(AES.new(key.encode('utf-8'), AES.MODE_CBC, raw[:16]).decrypt(raw[16:]), 16)
        fields = self._pb_decode(self._inflate(plain))
        sid = ''
        server_pub = b''
        for field, wire, value in fields:
            if field == 1 and wire == 2:
                sid = value.decode('utf-8')
            elif field == 2 and wire == 2:
                server_pub = value
        if not sid or not server_pub:
            return False
        if len(server_pub) == 65 and server_pub[0] == 4:
            server_key = ECC.construct(
                curve='P-256',
                point_x=int.from_bytes(server_pub[1:33], 'big'),
                point_y=int.from_bytes(server_pub[33:65], 'big'),
            )
        else:
            server_key = ECC.import_key(server_pub, curve_name='P-256')
        shared = server_key.pointQ * int(priv.d)
        secret = int(shared.x).to_bytes(32, 'big')
        mac = hmac.new(sid.encode('utf-8'), secret, hashlib.sha256).digest()
        self.key = hmac.new(mac, b'v2-session\x01', hashlib.sha256).digest()
        self.sid = sid
        return True

    def _call_api(self, cmd, sub, body):
        if not self.key:
            return None
        ts = int(time.time() * 1000)
        inner = (self._pb_var(1, ts) + self._pb_var(2, cmd) + self._pb_var(3, sub)
                 + self._pb_bytes(4, self.dev_id) + self._pb_bytes(5, b'')
                 + self._pb_bytes(6, body) + self._pb_var(7, ts))
        nonce = os.urandom(12)
        cipher = AES.new(self.key, AES.MODE_GCM, nonce=nonce)
        ct, tag = cipher.encrypt_and_digest(self._deflate(inner, 6, True))
        outer = self._pb_var(1, ts) + self._pb_bytes(2, nonce + ct + tag)
        r = self.session.post(self.API_URL, headers={'X-Session-Id': self.sid, 'X-Player-Page-Protection': '1'}, data=outer, timeout=self.timeout)
        if r.status_code != 200:
            return None
        for field, wire, value in self._pb_decode(r.content):
            if field == 2 and wire == 2 and len(value) >= 28:
                try:
                    gcm = AES.new(self.key, AES.MODE_GCM, nonce=value[:12])
                    plain = gcm.decrypt_and_verify(value[12:-16], value[-16:])
                    for f2, w2, v2 in self._pb_decode(self._inflate(plain, True)):
                        if f2 == 4 and w2 == 2:
                            return v2
                except Exception:
                    pass
        return None

    def _boot(self):
        dev = (self._pb_bytes(1, '咕噜咕噜') + self._pb_bytes(2, '2.3.0')
               + self._pb_bytes(3, 'com.asjdhjhd.mgd.p5') + self._pb_bytes(4, self.dev_id)
               + self._pb_bytes(5, '212'))
        device = (self._pb_bytes(1, self.dev_id) + self._pb_var(2, 0) + self._pb_bytes(3, '11')
                  + self._pb_bytes(4, 'Pixel 4')
                  + self._pb_bytes(5, 'google/redfin/redfin:11/RQ3A.211001.001')
                  + self._pb_bytes(6, 'google') + self._pb_bytes(7, 'redfin')
                  + self._pb_var(8, 0) + self._pb_bytes(9, 'unknown')
                  + self._pb_bytes(10, 'unknown') + self._pb_var(11, 0) + self._pb_var(12, 30))
        req = (self._pb_bytes(1, 'v1') + self._pb_bytes(2, 'Android 11')
               + self._pb_bytes(3, 'gulu') + self._pb_bytes(4, dev) + self._pb_bytes(5, device))
        res = self._call_api(1, 0, req)
        if not res:
            return False
        templates = {}
        sources = {}
        for field, wire, value in self._pb_decode(res):
            if wire != 2:
                continue
            if field == 7:
                d = {k: (v.decode('utf-8', 'replace') if w == 2 else v) for k, w, v in self._pb_decode(value)}
                if d.get(1) and d.get(3):
                    templates[int(d[1])] = {'name': str(d.get(2) or ''), 'url': str(d[3])}
            elif field == 4:
                d = {k: (v.decode('utf-8', 'replace') if w == 2 else v) for k, w, v in self._pb_decode(value)}
                group = str(d.get(3) or '')
                if group:
                    tpl_id = d.get(8) if isinstance(d.get(8), int) else None
                    sources[group] = {
                        'name': str(d.get(2) or group),
                        'label': str(d.get(11) or ''),
                        'template_id': tpl_id,
                    }
        if templates:
            self.templates = templates
        if sources:
            self.sources = sources
        return bool(templates)

    def _ensure_boot(self):
        if self.key:
            return True
        with self.lock:
            if self.key:
                return True
            for _ in range(2):
                try:
                    self.key = None
                    self.sid = ''
                    self.dev_id = os.urandom(8).hex()
                    if self._handshake() and self._boot():
                        return True
                except Exception:
                    pass
                self.key = None
                self.sid = ''
                time.sleep(0.3)
            return False

    def _parse_vod(self, data):
        vod_id = ''
        name = ''
        pic = ''
        remarks = ''
        for field, wire, value in self._pb_decode(data):
            if wire == 0:
                if field == 1:
                    vod_id = str(value)
            elif wire == 2:
                text = value.decode('utf-8', 'replace')
                if field == 3 and not name:
                    name = text
                elif field == 6 and not pic:
                    pic = text
                elif field in (9, 11) and not remarks:
                    remarks = text
        return {'vod_id': vod_id, 'vod_name': name, 'vod_pic': pic, 'vod_remarks': remarks}

    def _parse_list(self, resp, limit):
        result = []
        for field, wire, value in self._pb_decode(resp):
            if wire != 2 or len(value) < 30:
                continue
            groups = self._pb_decode(value)
            has_nested = any(f == 66 and w == 2 for f, w, _ in groups)
            if has_nested:
                for f, w, v in groups:
                    if f == 66 and w == 2:
                        vod = self._parse_vod(v)
                        if vod['vod_id'] and vod['vod_name']:
                            result.append(vod)
            elif any(f == 2 and w == 0 for f, w, _ in groups):
                vod = self._parse_vod(value)
                if vod['vod_id'] and vod['vod_name']:
                    result.append(vod)
            else:
                for f, w, v in groups:
                    if f == 3 and w == 2 and len(v) > 30:
                        vod = self._parse_vod(v)
                        if vod['vod_id'] and vod['vod_name']:
                            result.append(vod)
            if len(result) >= limit:
                break
        return result[:limit]

    @staticmethod
    def _upscale(url):
        if '.m3u8' in url:
            url = re.sub(r'/\d{3,4}k[bB]?/', '/2000k/', url)
            url = re.sub(r'index_\d+k', 'index_2000k', url)
            url = re.sub(r'/720[pP]/', '/1080p/', url)
        return url

    def _group_name(self, group):
        src = self.sources.get(group) or {}
        name = src.get('label') or self.COLLECTION_NAMES.get(group) or src.get('name') or group
        return name or group

    def _candidate_templates(self, group, play_id):
        candidates = []
        seen = set()

        def add(url):
            if url and url not in seen:
                seen.add(url)
                candidates.append(url)

        src = self.sources.get(group) or {}
        tpl_id = src.get('template_id')
        if tpl_id and tpl_id in self.templates:
            add(self.templates[tpl_id]['url'])
        name = src.get('name') or ''
        for tpl in self.templates.values():
            if name and tpl['name'] == name:
                add(tpl['url'])
        if name:
            for tpl in self.templates.values():
                if tpl['name'].startswith(name) or name.startswith(tpl['name']):
                    add(tpl['url'])
        fallback = self.GROUP_FALLBACK.get(group)
        if fallback:
            for tpl in self.templates.values():
                if tpl['name'] == fallback:
                    add(tpl['url'])
        for prefix, (_, url) in self.PREFIX_FALLBACK.items():
            if play_id.startswith(prefix):
                add(url)
                break
        return candidates

    def _resolve_play_id(self, group, play_id):
        if play_id.startswith('CO4K_') or play_id.startswith('rose_'):
            if '+' in play_id and '%2B' not in play_id:
                play_id = urllib.parse.quote(play_id.replace(' ', '+'), safe='')
        quoted = urllib.parse.quote(play_id, safe='')
        for tpl in self._candidate_templates(group, play_id):
            try:
                r = self.session.get(tpl + quoted, timeout=self.timeout)
                if r.status_code != 200:
                    continue
                try:
                    data = r.json()
                    url = str(data.get('url') or data.get('main_url') or '').strip()
                except Exception:
                    m = re.search(r'"url"\s*:\s*"([^"]+)"', r.text)
                    url = m.group(1) if m else ''
                if url.startswith('http'):
                    return self._upscale(url.replace('\\/', '/'))
            except Exception:
                continue
        return ''

    def homeContent(self, filter=False):
        self._ensure_boot()
        classes = [('movie', '电影'), ('tv', '电视剧'), ('variety', '综艺'), ('anime', '动漫'),
                   ('short', '短剧'), ('doc', '纪录片'), ('cn', '大陆剧'), ('hk', '港剧'),
                   ('tw', '台剧'), ('us', '美剧'), ('kr', '韩剧'), ('jp', '日剧')]
        years = [{'n': '全部', 'v': ''}] + [
            {'n': str(y), 'v': str(y)} for y in range(2026, 2009, -1)
        ] + [{'n': '更早', 'v': '2009'}]
        sorts = [{'n': '最热', 'v': 'vod_hits_week'}, {'n': '最新', 'v': 'vod_time'}, {'n': '评分', 'v': 'vod_score'}]
        filters = {}
        for tid, _ in classes:
            filters[tid] = [
                {'key': 'year', 'name': '年份', 'init': '', 'value': years},
                {'key': 'sort', 'name': '排序', 'init': 'vod_hits_week', 'value': sorts},
            ]
        result = {'class': [{'type_name': n, 'type_id': t} for t, n in classes], 'list': [], 'filters': filters}
        resp = self._call_api(3, 66, self._pb_var(1, 8) + self._pb_var(2, 1))
        if resp:
            result['list'] = self._parse_list(resp, 24)
        return result

    def homeVideoContent(self):
        self._ensure_boot()
        resp = self._call_api(3, 66, self._pb_var(1, 9) + self._pb_var(2, 1))
        return {'list': self._parse_list(resp, 24) if resp else []}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._ensure_boot()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        types = {'movie': 8, 'tv': 9, 'variety': 10, 'anime': 11, 'short': 12, 'doc': 6,
                 'cn': 34, 'hk': 41, 'tw': 42, 'us': 35, 'kr': 36, 'jp': 38, 'th': 39,
                 'uk': 37, 'ru': 45}
        body = self._pb_var(1, types.get(tid, 9)) + self._pb_var(2, pg)
        if extend:
            year = extend.get('year')
            if year:
                body += self._pb_bytes(3, str(year))
            sort = extend.get('sort')
            if sort:
                body += self._pb_bytes(5, self._pb_var(1, 1) + self._pb_var(2, 0) + self._pb_bytes(3, str(sort)))
        resp = self._call_api(3, 66, body)
        items = self._parse_list(resp, 100) if resp else []
        return {'list': items, 'page': pg, 'pagecount': pg + 1 if len(items) >= (10 if types.get(tid, 9) <= 12 else 2) else pg,
                'limit': len(items) or 12, 'total': len(items)}

    def searchContent(self, key, quick=False, pg='1'):
        self._ensure_boot()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        body = (self._pb_bytes(1, key) + self._pb_var(2, pg)
                + self._pb_bytes(5, self._pb_var(1, 1) + self._pb_var(2, 0) + self._pb_bytes(3, 'vod_hits_week')))
        resp = None
        for i in range(3):
            resp = self._call_api(3, 61, body)
            if resp and len(resp) > 200:
                break
            time.sleep(0.5 * (2 ** i))
        items = self._parse_list(resp, 100) if resp and len(resp) > 200 else []
        return {'list': items, 'page': pg, 'pagecount': pg + 1 if len(items) >= 10 else pg,
                'limit': len(items) or 12, 'total': len(items)}

    def detailContent(self, ids):
        if not self._ensure_boot() or not ids or not ids[0]:
            return {'list': []}
        try:
            vid = int(str(ids[0]))
        except Exception:
            return {'list': []}
        resp = self._call_api(3, 62, self._pb_var(1, vid) + self._pb_bytes(4, 'APP_PLATFORM_ANDROID_TV') + self._pb_var(5, 0))
        if not resp:
            return {'list': []}
        vod = {'vod_id': str(vid), 'vod_name': '', 'vod_pic': '', 'vod_remarks': '',
               'vod_actor': '', 'vod_director': '', 'vod_content': '',
               'vod_play_from': '', 'vod_play_url': ''}
        actors, directors, genres = [], [], []
        groups = []
        for field, wire, value in self._pb_decode(resp):
            if wire != 2:
                continue
            if field == 5 and not vod['vod_name']:
                vod['vod_name'] = value.decode('utf-8', 'replace')
            elif field == 13 and not vod['vod_pic']:
                vod['vod_pic'] = value.decode('utf-8', 'replace')
            elif field == 22 and not vod['vod_remarks']:
                vod['vod_remarks'] = value.decode('utf-8', 'replace')
            elif field == 17:
                actors.append(value.decode('utf-8', 'replace'))
            elif field == 18:
                directors.append(value.decode('utf-8', 'replace'))
            elif field == 12:
                genres.append(value.decode('utf-8', 'replace'))
            elif field == 75:
                gname = ''
                eps = []
                for f2, w2, v2 in self._pb_decode(value):
                    if f2 == 1 and w2 == 2:
                        gname = v2.decode('utf-8', 'replace')
                    elif f2 == 2 and w2 == 2 and len(v2) > 10:
                        ep_no = ''
                        ep_url = ''
                        ep_name = ''
                        for f3, w3, v3 in self._pb_decode(v2):
                            if f3 == 1 and w3 == 0:
                                ep_no = str(v3)
                            elif f3 == 3 and w3 == 2:
                                ep_url = v3.decode('utf-8', 'replace')
                            elif f3 == 4 and w3 == 2:
                                ep_name = v3.decode('utf-8', 'replace')
                        if ep_url:
                            eps.append((ep_name or ('第%s集' % ep_no), ep_url))
                if gname and eps:
                    groups.append((gname, eps))
        vod['vod_actor'] = ' / '.join(actors[:12])
        vod['vod_director'] = ' / '.join(directors)
        vod['vod_content'] = ' / '.join(genres[:4])
        froms, plays, used = [], [], set()
        for group, eps in groups:
            name = self._group_name(group)
            base = name
            idx = 2
            while name in used:
                name = '%s(%d)' % (base, idx)
                idx += 1
            used.add(name)
            entries = []
            for ep_name, ep_url in eps:
                if not (ep_url.startswith('http') or self._candidate_templates(group, ep_url)):
                    continue
                entries.append('%s$%s~%s' % (ep_name, group, ep_url))
            if entries:
                froms.append(name)
                plays.append('#'.join(entries))
        vod['vod_play_from'] = '$$$'.join(froms)
        vod['vod_play_url'] = '$$$'.join(plays)
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or '').strip()
        headers = {'User-Agent': self.UA}

        def direct(url):
            url = self._upscale(url)
            parse = 0 if ('.m3u8' in url or 'm.php' in url) else 1
            return {'parse': parse, 'url': url, 'header': headers, 'playUrl': ''}

        group, _, play_id = raw.partition('~')
        if not play_id:
            group, play_id = flag, raw
        if play_id.startswith('http'):
            return direct(play_id)
        self._ensure_boot()
        url = self._resolve_play_id(group, play_id)
        return {'parse': 0, 'url': url, 'header': headers, 'playUrl': ''}

    def fetch(self, url):
        try:
            r = self.session.get(url, timeout=self.timeout)
            r.encoding = 'utf-8'
            return r.text if r.status_code == 200 else None
        except Exception:
            return None

    def localProxy(self, param):
        return None
