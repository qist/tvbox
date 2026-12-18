# -*- coding: utf-8 -*-
# by @Qist
"""
iKanPP (ikanpp.com) - 海外华人影视聚合 内容均从互联网收集而来 仅供交流学习使用 严禁用于商业用途
"""
import re
import json
import time
import html as html_lib
import requests
from base.spider import Spider


class Spider(Spider):
    def getName(self):
        return 'iKanPP'

    def __init__(self):
        self.host = 'https://www.ikanpp.com'
        self.header = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': '*/*',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Origin': self.host,
            'Referer': self.host + '/',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-origin',
            'sec-ch-ua': '"Chromium";v="120", "Not A(Brand";v="24"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
        }
        self.timeout = 20
        self.session = requests.Session()
        self.session.headers.update(self.header)
        self.classes = [
            ('电影', 'movie'),
            ('电视剧', 'tv'),
            ('动漫', 'anime'),
            ('综艺', 'variety'),
            ('纪录片', 'documentary'),
        ]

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

    def _get(self, path, params=None, headers=None):
        h = dict(self.header)
        if headers:
            h.update(headers)
        for _ in range(3):
            try:
                r = self.session.get(self.host + path, params=params, headers=h, timeout=self.timeout)
                if r is not None and r.status_code < 500:
                    return r
            except Exception:
                pass
            time.sleep(0.4)
        return None

    def _get_json(self, path, params=None, headers=None):
        for _ in range(2):
            r = self._get(path, params=params, headers=headers)
            if r is not None and r.status_code == 200:
                try:
                    return r.json()
                except Exception:
                    pass
            time.sleep(0.3)
        return None

    def _make_vod(self, item):
        vid = item.get('id') or ''
        name = item.get('title') or item.get('name') or ''
        if not vid or not name:
            return None
        pic = item.get('cover') or item.get('poster') or ''
        remarks = item.get('remarks') or item.get('status') or ''
        if not remarks:
            rate = item.get('rate') or item.get('score') or ''
            if rate:
                remarks = f'评分 {rate}'
        return {
            'vod_id': str(vid),
            'vod_name': name,
            'vod_pic': pic,
            'vod_remarks': remarks,
        }

    def _browse(self, type_id, pg):
        data = self._get_json(
            '/api/library/browse',
            {'type': type_id, 'page': pg, 'limit': 24, 'sort': 'time_added'},
        )
        lst = []
        if data:
            for item in data.get('list') or []:
                vod = self._make_vod(item)
                if vod:
                    lst.append(vod)
        pagecount = int(data.get('pagecount') or pg) if data else pg
        total = int(data.get('total') or len(lst)) if data else len(lst)
        limit = int(data.get('limit') or 24) if data else 24
        return {
            'list': lst,
            'page': pg,
            'pagecount': max(pg, pagecount),
            'limit': limit,
            'total': total,
        }

    def homeContent(self, filter):
        result = {'class': [{'type_name': n, 'type_id': i} for n, i in self.classes], 'list': []}
        data = self._browse('movie', 1)
        result['list'] = data['list']
        return result

    def homeVideoContent(self):
        return {}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        return self._browse(tid, pg)

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        lst = []
        if pg <= 1:
            data = self._get_json('/api/suggest', {'q': key, 'limit': 30})
            for item in (data or {}).get('items') or []:
                href = str(item.get('href') or '')
                if not href.startswith('/title/'):
                    continue
                vod = self._make_vod(item)
                if vod:
                    year = item.get('year') or ''
                    type_label = item.get('typeLabel') or item.get('type') or ''
                    if not vod['vod_remarks']:
                        vod['vod_remarks'] = ' '.join([x for x in [type_label, str(year)] if x])
                    lst.append(vod)
        return {'list': lst, 'page': pg, 'pagecount': pg if lst or pg <= 1 else 1, 'limit': len(lst), 'total': len(lst)}

    def _rsc_text(self, page_html):
        segs = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', page_html, re.S)
        out = []
        for s in segs:
            try:
                out.append(json.loads('"' + s + '"'))
            except Exception:
                pass
        return ''.join(out)

    @staticmethod
    def _strip(text):
        text = re.sub(r'<[^>]+>', ' ', text or '')
        text = html_lib.unescape(text)
        return re.sub(r'\s+', ' ', text).strip()

    @staticmethod
    def _json_str(raw):
        try:
            return json.loads('"' + raw + '"')
        except Exception:
            return raw.replace('\\"', '"').replace('\\n', '\n').replace('\\\\', '\\')

    def _parse_detail(self, page_html):
        info = {
            'name': '',
            'pic': '',
            'year': '',
            'type_name': '',
            'area': '',
            'content': '',
            'actor': '',
            'director': '',
        }
        m = re.search(r'<h1[^>]*>(.*?)</h1>', page_html, re.S)
        if m:
            info['name'] = self._strip(m.group(1))
        title_m = re.search(r'<title>([^<]*)</title>', page_html, re.S)
        if not info['name'] and title_m:
            info['name'] = self._strip(re.split(r'[（(]\d{4}[）)]', title_m.group(1))[0])
        year_m = re.search(r'[（(](\d{4})[）)]', title_m.group(1) if title_m else '')
        if year_m:
            info['year'] = year_m.group(1)

        rsc = self._rsc_text(page_html)
        m = re.search(r'"poster":"([^"]+)"', rsc) or re.search(r'<meta property="og:image" content="([^"]+)"', page_html)
        if m:
            info['pic'] = m.group(1)

        m = re.search(r'"overview":"((?:[^"\\]|\\.)*)"', rsc)
        if m:
            info['content'] = self._json_str(m.group(1))
        if not info['content']:
            m = re.search(r'<p class="text-white/85[^"]*">([\s\S]*?)</p>', page_html)
            if m:
                info['content'] = self._strip(m.group(1))

        m = re.search(r'"credits":(\[[^\]]*\])', rsc)
        if m:
            try:
                credits = json.loads(m.group(1))
                for c in credits:
                    label = c.get('label') or ''
                    value = c.get('value') or ''
                    if label == '导演':
                        info['director'] = value
                    elif label == '主演':
                        info['actor'] = value
            except Exception:
                pass
        if not info['actor']:
            m = re.search(r'<span class="text-faint">主演[^<]*</span><span[^>]*>([\s\S]*?)</span>', page_html)
            if m:
                info['actor'] = self._strip(m.group(1))
        if not info['director']:
            m = re.search(r'<span class="text-faint">导演[^<]*</span><span[^>]*>([\s\S]*?)</span>', page_html)
            if m:
                info['director'] = self._strip(m.group(1))

        m = re.search(r'"meta":\[((?:[^\[\]])*)\],', rsc)
        if m:
            try:
                meta = json.loads('[' + m.group(1) + ']')
                if len(meta) >= 1:
                    info['type_name'] = str(meta[0] or '')
                if len(meta) >= 2 and meta[1]:
                    info['year'] = str(meta[1])
            except Exception:
                pass
        return info

    def detailContent(self, ids):
        if not ids or not ids[0]:
            return {'list': []}
        raw = str(ids[0]).strip()
        title_id = raw
        if raw.startswith('/title/'):
            title_id = raw.split('/title/', 1)[1].split('-')[0]
        elif '/title/' in raw:
            title_id = raw.split('/title/', 1)[1].split('-')[0].split('/')[0].split('?')[0]
        page_url = f'{self.host}/title/{title_id}'
        resp = self._get(f'/title/{title_id}', headers={'Referer': self.host + '/', 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Sec-Fetch-Dest': 'document', 'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Site': 'same-origin'})
        page_html = resp.text if resp is not None and resp.status_code == 200 else ''
        info = self._parse_detail(page_html)
        if not info['name']:
            info['name'] = raw

        lines_data = self._get_json('/api/lines', {'title': title_id}, headers={'Referer': page_url})
        seasons = (lines_data or {}).get('seasons') or []
        season_nums = [s.get('number') for s in seasons if isinstance(s, dict) and s.get('number')]
        if len(season_nums) > 1:
            calls = []
            for s in season_nums:
                d = self._get_json('/api/lines', {'title': title_id, 's': str(s)}, headers={'Referer': page_url})
                calls.append((s, d or {}))
        else:
            calls = [('', lines_data or {})]

        froms = []
        play_groups = []
        used_names = set()
        for season_num, data in calls:
            for line in data.get('lines') or []:
                eps = line.get('episodes') or []
                if not eps:
                    continue
                sid = str(line.get('sourceId') or '')
                sname = str(line.get('sourceName') or sid or '线路')
                if season_num:
                    sname = f'第{season_num}季·{sname}'
                base = sname
                idx_name = 2
                while sname in used_names:
                    sname = f'{base}({idx_name})'
                    idx_name += 1
                used_names.add(sname)
                eps_list = []
                for idx, ep in enumerate(eps, start=1):
                    ename = str(ep.get('name') or f'第{idx}集')
                    u = str(ep.get('url') or '')
                    if not u:
                        continue
                    if u.startswith('http'):
                        pid = u
                    elif u.startswith('/api/play'):
                        m = re.search(r'[?&]ep=(\d+)', u)
                        epno = m.group(1) if m else str(idx)
                        pid = f'line|{title_id}|{sid}|{epno}|{season_num or ""}'
                    else:
                        continue
                    eps_list.append(f'{ename}${pid}')
                if eps_list:
                    froms.append(sname)
                    play_groups.append('#'.join(eps_list))

        vod = {
            'vod_id': raw,
            'vod_name': info['name'],
            'vod_pic': info['pic'],
            'type_name': info['type_name'],
            'vod_year': info['year'],
            'vod_area': info['area'],
            'vod_actor': info['actor'],
            'vod_director': info['director'],
            'vod_content': info['content'],
            'vod_remarks': '',
            'vod_play_from': '$$$'.join(froms),
            'vod_play_url': '$$$'.join(play_groups),
        }
        return {'list': [vod]}

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or '').strip()
        headers = {'User-Agent': self.header['User-Agent'], 'Referer': self.host + '/'}
        if raw.startswith('http'):
            return {'parse': 0, 'url': raw, 'header': headers, 'playUrl': ''}
        if raw.startswith('line|'):
            parts = raw.split('|')
            if len(parts) >= 4:
                title_id = parts[1]
                sid = parts[2]
                epno = parts[3]
                season = parts[4] if len(parts) > 4 else ''
                params = {'title': title_id, 'play': 1, 'wline': sid, 'wep': epno}
                if season:
                    params['ws'] = season
                data = self._get_json('/api/lines', params, headers={'Referer': f'{self.host}/title/{title_id}'})
                url = ''
                if data:
                    url = str((data.get('stream') or {}).get('url') or '')
                if url:
                    return {'parse': 0, 'url': url, 'header': headers, 'playUrl': ''}
        return {'parse': 0, 'url': '', 'header': headers, 'playUrl': ''}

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
