# -*- coding: utf-8 -*-
# by @Qist
"""
懂片帝 (dongpian9.com) - AI找片/片单与播放 内容均从互联网收集而来 仅供交流学习使用 严禁用于商业用途
"""
import re
import time
import json
import secrets
import hashlib
import hmac
import urllib.parse
import requests
from base.spider import Spider


class Spider(Spider):
    def getName(self):
        return '懂片帝'

    def __init__(self):
        self.host = 'https://dongpian9.com'
        self.sign_key = b'8b9a908a05eac640e1ee06f52acaa741bfe4ba9e004eeffdbeb635e532e06666'
        self.header = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'application/json',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Origin': self.host,
            'Referer': self.host + '/',
        }
        self.timeout = 20
        self.session = requests.Session()
        self.session.headers.update(self.header)
        self.classes = [
            ('电影', 'movie'),
            ('电视剧', 'series'),
            ('动漫', 'anime'),
            ('综艺', 'variety'),
            ('短剧', 'short_drama'),
        ]
        self.kind_names = {
            'movie': '电影',
            'series': '电视剧',
            'anime': '动漫',
            'variety': '综艺',
            'short_drama': '短剧',
        }

    def init(self, extend=""):
        ext = (extend or '').strip().rstrip('/')
        if ext.startswith('http'):
            self.host = ext
            self.header['Origin'] = self.host
            self.header['Referer'] = self.host + '/'
            self.session.headers.update(self.header)

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def destroy(self):
        pass

    def _host_name(self):
        return urllib.parse.urlparse(self.host).netloc

    def _signed_headers(self, method, full_path):
        ts = str(int(time.time() * 1000))
        nonce = secrets.token_hex(16)
        msg = f'{method}\n{full_path}\n{ts}\n{nonce}'
        sig = hmac.new(self.sign_key, msg.encode('utf-8'), hashlib.sha256).hexdigest()
        return {
            'X-AI-Movie-Site-Host': self._host_name(),
            'x-ai-movie-timestamp': ts,
            'x-ai-movie-nonce': nonce,
            'x-ai-movie-signature': sig,
        }

    def _signed_get(self, path, params=None):
        if params:
            pairs = [(k, str(v)) for k, v in params.items() if v is not None and str(v) != '']
            full_path = path + '?' + urllib.parse.urlencode(pairs)
        else:
            full_path = path
        for _ in range(3):
            try:
                r = self.session.get(self.host + full_path, headers=self._signed_headers('GET', full_path), timeout=self.timeout)
                if r.status_code == 200:
                    data = r.json()
                    if data is not None:
                        return data
            except Exception:
                pass
            time.sleep(0.4)
        return None

    def _signed_post(self, path, body):
        payload = json.dumps(body, separators=(',', ':'), ensure_ascii=False)
        for _ in range(3):
            try:
                headers = self._signed_headers('POST', path)
                headers['Content-Type'] = 'application/json'
                r = self.session.post(self.host + path, data=payload.encode('utf-8'), headers=headers, timeout=self.timeout)
                if r.status_code in (200, 201):
                    data = r.json()
                    if data is not None:
                        return data
            except Exception:
                pass
            time.sleep(0.4)
        return None

    def _make_vod(self, card):
        vid = card.get('id') or card.get('variant_id') or ''
        name = card.get('title') or card.get('name') or ''
        if not vid or not name:
            return None
        return {
            'vod_id': str(vid),
            'vod_name': name,
            'vod_pic': card.get('poster_url') or card.get('poster') or '',
            'vod_remarks': card.get('remarks') or '',
        }

    def _make_list(self, data):
        cards = (data or {}).get('cards') or []
        result = []
        for card in cards:
            vod = self._make_vod(card)
            if vod:
                result.append(vod)
        return result

    def _page_info(self, data, pg, default_limit=24):
        pag = (data or {}).get('pagination') or {}
        total = int(pag.get('total') or 0)
        limit = int(pag.get('limit') or default_limit)
        if limit <= 0:
            limit = default_limit
        if total > 0:
            pagecount = (total + limit - 1) // limit
        elif pag.get('has_more'):
            pagecount = pg + 1
        else:
            pagecount = pg
        return max(pg, pagecount), limit, total

    def homeContent(self, filter):
        result = {'class': [{'type_name': n, 'type_id': i} for n, i in self.classes], 'list': []}
        data = self._signed_get('/v1/browse/catalog', {'kind': 'movie', 'page': 1, 'limit': 24})
        if data:
            result['list'] = self._make_list(data)
        return result

    def homeVideoContent(self):
        return {}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        data = self._signed_get('/v1/browse/catalog', {'kind': tid, 'page': pg, 'limit': 24})
        lst = self._make_list(data)
        pagecount, limit, total = self._page_info(data, pg)
        if not lst and not data:
            pagecount = pg
        return {
            'list': lst,
            'page': pg,
            'pagecount': pagecount,
            'limit': limit,
            'total': total or len(lst),
        }

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        data = self._signed_get('/v1/browse/catalog', {'q': key, 'page': pg, 'limit': 24})
        lst = self._make_list(data)
        pagecount, limit, total = self._page_info(data, pg)
        if not data:
            pagecount = pg
        return {
            'list': lst,
            'page': pg,
            'pagecount': pagecount,
            'limit': limit,
            'total': total or len(lst),
        }

    def _get_episodes(self, vid):
        episodes = []
        offset = 0
        limit = 48
        seen = set()
        for _ in range(30):
            ed = self._signed_get(
                f'/v1/catalog/{urllib.parse.quote(vid, safe="")}/episodes',
                {'limit': limit, 'offset': offset, 'fallback': 'default'},
            )
            if not ed:
                break
            eps = ed.get('episodes') or []
            for ep in eps:
                key = ep.get('token') or ep.get('id') or ''
                if key and key not in seen:
                    seen.add(key)
                    episodes.append(ep)
            pag = ed.get('episode_pagination') or {}
            if not pag.get('has_more'):
                break
            next_offset = pag.get('next_offset')
            if next_offset is None:
                next_offset = offset + len(eps)
            if next_offset <= offset or not eps:
                break
            offset = int(next_offset)
        return episodes

    @staticmethod
    def _official_options(data):
        opts = (data or {}).get('line_options') or []
        return [
            o for o in opts
            if o.get('url_kind') == 'resolve_ticket'
            or str(o.get('url') or '').startswith('resolve://')
        ]

    @staticmethod
    def _ticket_of(option):
        url = str((option or {}).get('url') or '')
        return url[len('resolve://'):] if url.startswith('resolve://') else url

    def _resolve_ticket(self, ticket):
        data = self._signed_post('/v1/playback/resolve-line', {'ticket': ticket})
        line = (data or {}).get('line') or {}
        url = str(line.get('url') or '')
        return url if url.startswith('http') else ''

    @staticmethod
    def _line_name(label, used):
        name = re.sub(r'[\$#|~]', ' ', str(label or '')).strip() or '官方'
        base = name
        idx = 2
        while name in used:
            name = f'{base}({idx})'
            idx += 1
        used.add(name)
        return name

    def detailContent(self, ids):
        if not ids or not ids[0]:
            return {'list': []}
        vid = str(ids[0])
        data = self._signed_get(f'/v1/catalog/{urllib.parse.quote(vid, safe="")}/detail')
        if not data:
            return {'list': []}
        episodes = self._get_episodes(vid)
        play_urls = []
        for i, ep in enumerate(episodes):
            token = ep.get('token') or ep.get('id') or ''
            if not token:
                continue
            name = ep.get('title') or ep.get('display_name') or ep.get('key') or f'第{i + 1}集'
            play_urls.append((name, token))
        play_from = '懂片帝'
        play_url = '#'.join(f'{name}${token}' for name, token in play_urls)
        if play_urls:
            first = self._signed_get(
                f'/v1/playback/resolve/{urllib.parse.quote(play_urls[0][1], safe="")}',
                {'view': 'compact'},
            )
            official = self._official_options(first)
            seen = set()
            lines = []
            for o in official:
                ticket = self._ticket_of(o)
                if ticket and ticket not in seen:
                    seen.add(ticket)
                    lines.append(o.get('label') or o.get('display_label') or o.get('provider_id') or '官方')
            if lines:
                used = set()
                froms = [self._line_name(label, used) for label in lines]
                groups = [
                    '#'.join(f'{name}${idx}~{token}' for name, token in play_urls)
                    for idx in range(len(lines))
                ]
                play_from = '$$$'.join(froms)
                play_url = '$$$'.join(groups)
        actors = data.get('actors') or []
        directors = data.get('directors') or []
        genres = data.get('genres') or []
        kind = data.get('content_kind') or ''
        vod = {
            'vod_id': vid,
            'vod_name': data.get('title') or '',
            'vod_pic': data.get('poster_url') or '',
            'type_name': self.kind_names.get(kind) or (genres[0] if genres else kind),
            'vod_year': str(data.get('year') or ''),
            'vod_area': data.get('area') or '',
            'vod_actor': ' / '.join([str(a) for a in actors[:8] if a]),
            'vod_director': ' / '.join([str(d) for d in directors if d]),
            'vod_content': data.get('description') or '',
            'vod_remarks': data.get('remarks') or data.get('episode_progress_text') or '',
            'vod_play_from': play_from,
            'vod_play_url': play_url,
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or '').strip()
        headers = {'User-Agent': self.header['User-Agent'], 'Referer': self.host + '/'}
        if raw.startswith('http'):
            return {'parse': 0, 'url': raw, 'header': headers, 'playUrl': ''}
        idx = None
        token = raw
        if '~' in raw:
            prefix, _, rest = raw.partition('~')
            if prefix.isdigit():
                idx = int(prefix)
                token = rest
        data = self._signed_get(
            f'/v1/playback/resolve/{urllib.parse.quote(token, safe="")}',
            {'view': 'compact'},
        )
        url = ''
        if data:
            official = self._official_options(data)
            if idx is not None and idx < len(official):
                url = self._resolve_ticket(self._ticket_of(official[idx]))
            if idx is not None:
                return {'parse': 0, 'url': url, 'header': headers, 'playUrl': ''}
            if not url and flag and flag != '懂片帝':
                for o in official:
                    label = o.get('label') or o.get('display_label') or ''
                    if str(flag) == self._line_name(label, set()):
                        url = self._resolve_ticket(self._ticket_of(o))
                        break
            if not url:
                opts = data.get('line_options') or []
                direct = [
                    o for o in opts
                    if o.get('resolved')
                    and str(o.get('url', '')).startswith('http')
                    and o.get('url_kind') in ('m3u8', 'mp4')
                ]
                if direct:
                    selected = [o for o in direct if o.get('selected')]
                    url = (selected or direct)[0].get('url', '')
                if not url:
                    cur = data.get('current_episode') or {}
                    urls = cur.get('urls') or {}
                    for v in urls.values():
                        if isinstance(v, str) and v.startswith('http'):
                            url = v
                            break
        return {'parse': 0, 'url': url, 'header': headers, 'playUrl': ''}

    def fetch(self, url):
        try:
            resp = self.session.get(url, headers=self.header, timeout=self.timeout)
            resp.encoding = 'utf-8'
            if resp.status_code == 200:
                return resp.text
            return None
        except Exception:
            return None

    def localProxy(self, param):
        return None
