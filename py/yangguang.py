# -*- coding: utf-8 -*-
"""
TVBox / Hipy / T4 / DrPy Python 爬虫源
站点: 阳光影视  https://www.yangguangbd.com/
"""

import json
import re
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import quote

from lxml import etree

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


class Spider(BaseSpider):
    HOST = 'https://www.yangguangbd.com'
    UA = ('Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36')
    TIMEOUT_MS = 15000
    SEARCH_LIMIT = 50
    # 瞬时网络错误（连接失败/读超时等）重试次数与间隔（秒）。
    # 服务端明确返回的 HTTP 4xx/5xx 不重试，避免对故障服务器加码。
    NET_RETRIES = 1
    NET_RETRY_DELAY = 1.0

    CATEGORIES = [
        {'type_id': 'dying', 'type_name': '电影'},
        {'type_id': 'dshiju', 'type_name': '电视剧'},
        {'type_id': 'duanjuquanji', 'type_name': '短剧'},
        {'type_id': 'zying', 'type_name': '综艺'},
        {'type_id': 'dman', 'type_name': '动漫'},
    ]

    TYPE_FILTERS = {
        'dying': [
            ('dzuo', '动作电影'), ('jddying', '经典影视'), ('xjup', '喜剧电影'),
            ('khuanp', '科幻电影'), ('aqingp', '爱情电影'), ('jqingp', '剧情电影'),
            ('kbup', '恐怖电影'), ('zzheng', '战争电影'),
        ],
        'dshiju': [
            ('gchanju', '国产剧'), ('mjup', '欧美剧'), ('hguoj', '韩国剧'),
            ('ribenj', '日本剧'), ('gtaiju', '港台剧'), ('tguoj', '泰国剧'),
            ('jilupian', '记录片'),
        ],
        'duanjuquanji': [('duanju', '短剧'), ('aimanju', 'AI短剧')],
        'zying': [
            ('guoczy', '国产综艺'), ('gangtzy', '港台综艺'),
            ('rihanzy', '日韩综艺'), ('oumeizy', '欧美综艺'),
        ],
        'dman': [
            ('guochandm', '国产动漫'), ('rihandm', '日韩动漫'),
            ('oumeidm', '欧美动漫'), ('dmdianying', '动漫电影'),
        ],
    }

    AREA_FILTERS = [
        '国内', '中国香港', '韩国', '日本', '美国', '日韩', '印度', '欧美',
        '中国台湾', '泰国', '英国', '德国', '法国', '意大利', '西班牙',
        '俄罗斯', '加拿大', '巴西', '墨西哥', '澳大利亚',
    ]

    YEAR_FILTERS = [str(y) for y in range(2027, 1999, -1)]

    SORT_FILTERS = [
        {'n': '最新', 'v': 'time'},
        {'n': '最热', 'v': 'hits'},
        {'n': '评分', 'v': 'score'},
    ]

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.host = self.HOST
        self.headers = {
            'User-Agent': self.UA,
            'Referer': self.host + '/',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
        }
        self._filter_cache = {}
        self._live_filter_failed = False

    def getName(self):
        return '阳光影视'

    def init(self, extend=''):
        self.host = self.HOST
        self.headers['Referer'] = self.host + '/'
        self._filter_cache = {}
        # 动态筛选区抓取失败过一次后本次会话不再重试，避免慢站/故障站
        # 场景下每次 homeContent 都串行叠加多次分类页请求的超时等待。
        self._live_filter_failed = False

    def destroy(self):
        # self.net 由宿主管理，不能在爬虫中关闭。
        return None

    def isVideoFormat(self, url):
        if not url:
            return False
        u = str(url).lower()
        return '.m3u8' in u or '.mpd' in u or '.mp4' in u or '.flv' in u

    def manualVideoCheck(self):
        return False

    # ------------------------------------------------------------------ #
    # 网络
    # ------------------------------------------------------------------ #
    def _is_http_error(self, exc):
        return isinstance(exc, RuntimeError) and exc.args and str(exc.args[0]).startswith('HTTP ')

    def _call_net_once(self, url, opts_headers, timeout):
        net = getattr(self, 'net', None)
        if net is not None and hasattr(net, 'req'):
            response = net.req(url, {'headers': opts_headers, 'timeout': int(timeout * 1000)})
            if not isinstance(response, dict):
                raise RuntimeError('网络层返回了无效响应')
            if response.get('error'):
                raise RuntimeError('请求失败: %s' % response['error'])
            code = response.get('code')
            if code is None:
                raise RuntimeError('网络层响应缺少状态码')
            try:
                code = int(code)
            except (TypeError, ValueError):
                raise RuntimeError('网络层响应状态码无效: %s' % code)
            if not 200 <= code < 300:
                raise RuntimeError('HTTP %d' % code)
            content = response.get('content')
            if isinstance(content, bytes):
                content = content.decode('utf-8', 'replace')
            if content is None:
                content = ''
            if not isinstance(content, str):
                raise RuntimeError('网络层响应正文无效')
            return content

        legacy_fetch = getattr(self, 'fetch', None)
        if callable(legacy_fetch):
            try:
                response = legacy_fetch(url, headers=opts_headers, timeout=timeout)
            except Exception as exc:
                # fetch 可能抛 requests 超时/连接等非 RuntimeError 异常；
                # 统一包装为 RuntimeError，交给上层重试逻辑处理。
                raise RuntimeError('请求失败: %s' % exc) from exc
            code = int(getattr(response, 'status_code', 0) or 0)
            if not 200 <= code < 300:
                raise RuntimeError('HTTP %d' % code)
            text = getattr(response, 'text', '') or ''
            if not isinstance(text, str):
                raise RuntimeError('响应正文无效')
            return text

        request = urllib.request.Request(url, headers=opts_headers, method='GET')
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                code = int(getattr(response, 'status', 200) or 200)
                body = response.read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError('HTTP %d' % int(exc.code)) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError('请求失败: %s' % exc) from exc
        except Exception as exc:
            raise RuntimeError('请求失败: %s' % exc) from exc
        if not 200 <= code < 300:
            raise RuntimeError('HTTP %d' % code)
        return body.decode('utf-8', 'replace')

    def _call_net(self, url, headers=None, timeout=15):
        opts_headers = dict(self.headers)
        if headers:
            opts_headers.update(headers)
        last = None
        for attempt in range(self.NET_RETRIES + 1):
            try:
                return self._call_net_once(url, opts_headers, timeout)
            except RuntimeError as exc:
                # 仅在瞬时网络错误（连接失败/读超时等）时重试；
                # 服务端明确返回的 HTTP 4xx/5xx 不重试。
                last = exc
                if self._is_http_error(exc) or attempt >= self.NET_RETRIES:
                    raise
                time.sleep(self.NET_RETRY_DELAY)
        raise last

    def _get(self, url, headers=None, timeout=15):
        text = self._call_net(url, headers=headers, timeout=timeout)
        if not text:
            raise RuntimeError('站点返回空正文: %s' % url)
        if '系统安全验证' in text or '请输入验证码' in text:
            raise RuntimeError('站点要求安全验证: %s' % url)
        return text

    @staticmethod
    def _same_host(url):
        try:
            from urllib.parse import urlparse
            host = (urlparse(url).hostname or '').lower()
            return host == 'www.yangguangbd.com' or host.endswith('.yangguangbd.com')
        except Exception:
            return False

    # ------------------------------------------------------------------ #
    # 通用解析
    # ------------------------------------------------------------------ #
    def _html(self, text):
        if not text:
            return None
        # 页面正文已按 UTF-8 解码；显式指定解析编码，避免夹具或缺少
        # meta charset 的页面被 lxml 按 Latin-1 解析而产生乱码。
        parser = etree.HTMLParser(encoding='utf-8')
        return etree.HTML(text.encode('utf-8'), parser=parser)

    def _abs(self, url):
        if not url:
            return ''
        url = str(url).strip().replace('&', '&')
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('http://') or url.startswith('https://'):
            return url
        if url.startswith('/'):
            return self.host + url
        return self.host + '/' + url

    @staticmethod
    def _clean_name(name):
        name = re.sub(r'\s+', ' ', str(name or '')).strip()
        # 防止壳端把集名中的分隔符提前拆断。
        name = name.replace('$', '＄').replace('#', '＃')
        return name

    @staticmethod
    def _text(node):
        if node is None:
            return ''
        if isinstance(node, (list, tuple)):
            values = []
            for item in node:
                values.extend(item.xpath('.//text()'))
            return re.sub(r'\s+', ' ', ''.join(values)).strip()
        return re.sub(r'\s+', ' ', ''.join(node.xpath('.//text()'))).strip()

    def _parse_cards(self, anchors):
        out, seen = [], set()
        for a in anchors or []:
            href = a.get('href') or ''
            m = re.search(r'/ygn/(\d+)\.html', href)
            if not m:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            name = (a.get('title') or '').strip()
            if not name:
                name = (a.xpath('.//img/@alt') or [''])[0].strip()
            pic = (a.get('data-original') or a.get('data-src') or '').strip()
            if not pic:
                pic = (a.xpath('.//img/@data-original') or a.xpath('.//img/@src') or [''])[0].strip()
            remarks = ''
            holder = a.getparent()
            if holder is not None:
                remarks = self._text(holder.xpath('.//span[contains(@class,"pic-text")]'))
            if not name:
                continue
            out.append({
                'vod_id': vid,
                'vod_name': self._clean_name(name),
                'vod_pic': self._abs(pic),
                'vod_remarks': self._clean_name(remarks),
            })
        return out

    def _player_data(self, text):
        if not text:
            return {}
        m = re.search(r'var\s+player_\w+\s*=\s*', text)
        if not m:
            return {}
        try:
            data, _ = json.JSONDecoder().raw_decode(text[m.end():].lstrip())
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    # ------------------------------------------------------------------ #
    # 分类与筛选
    # ------------------------------------------------------------------ #
    def _category_url(self, tid, pg, extend):
        ext = extend if isinstance(extend, dict) else {}
        try:
            page = int(pg or 1)
        except (TypeError, ValueError):
            page = 1
        if page < 1:
            page = 1

        type_id = str(ext.get('type') or '').strip()
        if type_id:
            tid = type_id
        area = str(ext.get('area') or '').strip()
        by = str(ext.get('sort') or '').strip()
        year = str(ext.get('year') or '').strip()

        slots = [''] * 12
        slots[0] = str(tid or '').strip()
        if area:
            slots[1] = quote(area, safe='')
        if by in ('time', 'hits', 'score'):
            slots[2] = by
        slots[8] = str(page)
        if year:
            slots[11] = year
        return '%s/ygx/%s.html' % (self.host, '-'.join(slots))

    def _static_filters(self, tid):
        types = [{'n': '全部', 'v': ''}] + [
            {'n': name, 'v': value} for value, name in self.TYPE_FILTERS.get(tid, [])
        ]
        areas = [{'n': '全部', 'v': ''}] + [
            {'n': name, 'v': name} for name in self.AREA_FILTERS
        ]
        years = [{'n': '全部', 'v': ''}] + [
            {'n': year, 'v': year} for year in self.YEAR_FILTERS
        ]
        return [
            {'key': 'type', 'name': '类型', 'value': types},
            {'key': 'area', 'name': '地区', 'value': areas},
            {'key': 'year', 'name': '年份', 'value': years},
            {'key': 'sort', 'name': '排序', 'value': list(self.SORT_FILTERS)},
        ]

    def _live_filters(self, tid):
        text = self._get(self._category_url(tid, 1, {}))
        tree = self._html(text)
        if tree is None:
            raise RuntimeError('分类页解析失败')
        heads = tree.xpath('//div[contains(@class,"stui-pannel_hd")]')
        if not heads:
            raise RuntimeError('分类页缺少筛选区')
        groups = []
        for ul in heads[0].xpath('./ul[contains(@class,"stui-screen__list")]'):
            label = self._text(ul.xpath('./li[1]'))
            values = []
            for a in ul.xpath('./li/a'):
                name = self._text(a)
                href = a.get('href') or ''
                if not name:
                    continue
                if label == '类型':
                    value = href.split('/ygx/')[-1].split('-')[0].strip()
                else:
                    value = name
                if value:
                    values.append({'n': name, 'v': value})
            if not values:
                continue
            if label == '类型':
                key, name = 'type', '类型'
            elif label == '地区':
                key, name = 'area', '地区'
            elif label == '年份':
                key, name = 'year', '年份'
            else:
                continue
            groups.append({
                'key': key,
                'name': name,
                'value': [{'n': '全部', 'v': ''}] + values,
            })
        if not groups:
            raise RuntimeError('分类页筛选区为空')
        groups.append({'key': 'sort', 'name': '排序', 'value': list(self.SORT_FILTERS)})
        return groups

    def _filters(self):
        result = {}
        # 动态筛选区抓取失败过一次后本次会话降级为静态筛选，不再重试，
        # 避免站点故障时每次 homeContent 都串行叠加 5 次分类页请求超时。
        skip_live = self._live_filter_failed
        for cat in self.CATEGORIES:
            tid = cat['type_id']
            if tid not in self._filter_cache:
                if skip_live:
                    self._filter_cache[tid] = self._static_filters(tid)
                else:
                    try:
                        self._filter_cache[tid] = self._live_filters(tid)
                    except Exception:
                        self._live_filter_failed = True
                        self._filter_cache[tid] = self._static_filters(tid)
                        skip_live = True
            result[tid] = self._filter_cache[tid]
        return result

    def _home_cards(self, tree):
        if tree is None:
            return []
        boxes = tree.xpath('//ul[contains(@class,"stui-vodlist")][not(contains(@class,"stui-vodlist__text"))]')
        if not boxes:
            return []
        return self._parse_cards(boxes[0].xpath('.//a[contains(@class,"stui-vodlist__thumb")]'))

    def homeContent(self, filter):
        text = self._get(self.host + '/')
        tree = self._html(text)
        if tree is None:
            raise RuntimeError('首页解析失败')
        return {
            'class': [dict(c) for c in self.CATEGORIES],
            'list': self._home_cards(tree),
            'filters': self._filters(),
        }

    def homeVideoContent(self):
        text = self._get(self.host + '/')
        tree = self._html(text)
        return {'list': self._home_cards(tree)}

    def categoryContent(self, tid, pg, filter, extend):
        url = self._category_url(tid, pg, extend)
        text = self._get(url)
        tree = self._html(text)
        if tree is None:
            raise RuntimeError('分类页解析失败')
        # 站点对超出末页的页码可能重定向或回落到有效页；必须确认页面
        # 实际显示的当前页，避免把第 1 页误报为请求页。
        page_markers = tree.xpath(
            '//ul[contains(@class,"stui-page")]//span[contains(@class,"num")]')
        current_page = None
        total_pages = None
        for marker in page_markers:
            m = re.search(r'(\d+)\s*/\s*(\d+)', self._text(marker))
            if m:
                current_page = int(m.group(1))
                total_pages = int(m.group(2))
                break
        try:
            page = int(pg or 1)
        except (TypeError, ValueError):
            page = 1
        if current_page and current_page != page:
            raise RuntimeError('分类页码无效: 请求第%d页，站点返回第%d页' % (page, current_page))
        if total_pages is not None and page > total_pages:
            raise RuntimeError('分类页码越界: 请求第%d页，站点仅有%d页' % (page, total_pages))
        anchors = tree.xpath(
            '//ul[contains(@class,"stui-vodlist")][not(contains(@class,"stui-vodlist__text"))]'
            '//a[contains(@class,"stui-vodlist__thumb")]')
        items = self._parse_cards(anchors)
        pagecount = self._pagecount(tree)
        if pagecount < page:
            pagecount = page
        return {
            'page': page,
            'pagecount': pagecount,
            'limit': len(items),
            'list': items,
        }

    @staticmethod
    def _pagecount(tree):
        if tree is None:
            return 1
        raw = tree.xpath('string(//ul[contains(@class,"stui-page")]//span[contains(@class,"num")])').strip()
        m = re.search(r'(\d+)\s*/\s*(\d+)', raw)
        if m:
            return max(1, int(m.group(2)))
        return 1

    # ------------------------------------------------------------------ #
    # 搜索（站点公开 suggest 接口，避开验证码搜索页）
    # ------------------------------------------------------------------ #
    def searchContent(self, key, quick, pg='1'):
        try:
            page = int(pg or 1)
        except (TypeError, ValueError):
            page = 1
        keyword = str(key or '').strip()
        if not keyword or page < 1:
            return {'page': page, 'pagecount': 1, 'limit': 0, 'list': []}
        if page > 1:
            # 站点 suggest 接口不提供分页参数，第二页及以后明确为空。
            return {'page': page, 'pagecount': 1, 'limit': self.SEARCH_LIMIT, 'list': []}

        url = '%s/index.php/ajax/suggest?mid=1&wd=%s&limit=%d' % (
            self.host, quote(keyword, safe=''), self.SEARCH_LIMIT)
        text = self._get(url, headers={'Accept': 'application/json, text/javascript, */*; q=0.01'})
        try:
            data = json.loads(text)
        except Exception:
            raise RuntimeError('搜索接口返回了非 JSON 正文')
        if not isinstance(data, dict):
            raise RuntimeError('搜索接口返回了无效 JSON')
        if int(data.get('code') or 0) != 1:
            raise RuntimeError('搜索接口返回错误: %s' % data.get('msg'))
        rows = data.get('list') or []
        items, seen = [], set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            vid = str(row.get('id') or '').strip()
            name = self._clean_name(row.get('name') or '')
            if not vid or not name or vid in seen:
                continue
            seen.add(vid)
            items.append({
                'vod_id': vid,
                'vod_name': name,
                'vod_pic': self._abs(row.get('pic') or ''),
                'vod_remarks': '',
            })
        limit = data.get('limit')
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            limit = len(items)
        return {'page': 1, 'pagecount': 1, 'limit': limit, 'list': items}

    # ------------------------------------------------------------------ #
    # 详情与播放线路
    # ------------------------------------------------------------------ #
    def _recommend_cards(self, tree):
        if tree is None:
            return []
        for head in tree.xpath('//div[contains(@class,"stui-pannel_hd")]'):
            title = self._text(head.xpath('.//h2'))
            if title != '猜你喜欢':
                continue
            box = head.getparent()
            panel = box.getparent() if box is not None else None
            if panel is None:
                continue
            return self._parse_cards(panel.xpath('.//a[contains(@class,"stui-vodlist__thumb")]'))
        return []

    def _play_lines(self, tree):
        lines = []
        for box in tree.xpath('//div[contains(@class,"stui-pannel-box")][contains(@class,"playlist")]'):
            name = self._text(box.xpath('.//h2[contains(@class,"title")]'))
            if not name:
                name = '播放线路%d' % (len(lines) + 1)
            episodes = []
            for a in box.xpath('.//ul[contains(@class,"stui-content__playlist")]//a'):
                href = a.get('href') or ''
                if not href:
                    continue
                episodes.append({
                    'name': self._clean_name(self._text(a)),
                    'value': self._abs(href),
                })
            if episodes:
                lines.append({'name': name, 'episodes': episodes})
        return lines

    def _detail_meta(self, tree, player):
        meta = {}
        detail = tree.xpath('//div[contains(@class,"stui-content__detail")]')
        labels = {
            '类型': 'vod_class',
            '地区': 'vod_area',
            '年份': 'vod_year',
            '主演': 'vod_actor',
            '导演': 'vod_director',
            '状态': 'vod_remarks',
        }
        label_pattern = '|'.join(labels)
        boundary = r'\s+(?=(?:%s)\s*[:：])' % label_pattern
        if detail:
            for p in detail[0].xpath('.//p'):
                text = self._text(p)
                if not text:
                    continue
                for m in re.finditer(
                    r'(%s)\s*[:：]\s*(.*?)(?=%s|$)' % (label_pattern, boundary),
                    text,
                ):
                    key = labels[m.group(1)]
                    value = self._clean_name(m.group(2))
                    if value and not meta.get(key):
                        meta[key] = value
        vod_data = player.get('vod_data') if isinstance(player, dict) else None
        if isinstance(vod_data, dict):
            if vod_data.get('vod_actor') and len(str(vod_data.get('vod_actor'))) > len(meta.get('vod_actor', '')):
                meta['vod_actor'] = self._clean_name(vod_data.get('vod_actor'))
            if vod_data.get('vod_director') and len(str(vod_data.get('vod_director'))) > len(meta.get('vod_director', '')):
                meta['vod_director'] = self._clean_name(vod_data.get('vod_director'))
            if vod_data.get('vod_class') and not meta.get('vod_class'):
                meta['vod_class'] = self._clean_name(vod_data.get('vod_class'))
        return meta

    def _detail_content(self, tree):
        if tree is None:
            return ''
        for head in tree.xpath('//div[contains(@class,"stui-pannel_hd")]'):
            if self._text(head.xpath('.//h2')) != '剧情深度解析':
                continue
            box = head.getparent()
            if box is None:
                continue
            parts = []
            for p in box.xpath('.//div[contains(@class,"stui-pannel_bd")]//p'):
                text = self._text(p)
                if text:
                    parts.append(text)
            if parts:
                return '\n'.join(parts)
        return ''

    def _detail(self, vid):
        detail_url = '%s/ygn/%s.html' % (self.host, vid)
        detail_text = self._get(detail_url)
        tree = self._html(detail_text)
        if tree is None:
            raise RuntimeError('详情页解析失败: %s' % vid)

        name = self._text(tree.xpath('//h1'))
        pic = (tree.xpath('//div[contains(@class,"stui-content__thumb")]//img/@data-original') or [''])[0]
        if not pic:
            pic = (tree.xpath('//div[contains(@class,"stui-content__thumb")]//img/@src') or [''])[0]

        play_url = '%s/ygb/%s-1-1.html' % (self.host, vid)
        play_text = self._get(play_url)
        play_tree = self._html(play_text)
        player = self._player_data(play_text)
        lines = self._play_lines(play_tree)
        if not lines:
            href = (tree.xpath('//div[contains(@class,"play-btn")]//a/@href') or [''])[0]
            if href:
                lines = [{
                    'name': '播放线路1',
                    'episodes': [{'name': '播放', 'value': self._abs(href)}],
                }]

        item = {
            'vod_id': vid,
            'vod_name': self._clean_name(name),
            'vod_pic': self._abs(pic),
            'vod_play_from': '$$$'.join(line['name'] for line in lines),
            'vod_play_url': '$$$'.join(
                '#'.join('%s$%s' % (ep['name'], ep['value']) for ep in line['episodes'])
                for line in lines),
        }
        item.update(self._detail_meta(tree, player))
        content = self._detail_content(tree)
        if content:
            item['vod_content'] = content
        return item

    def detailContent(self, ids):
        items = []
        for raw in (ids or []):
            vid = str(raw).strip()
            m = re.search(r'(\d+)', vid)
            if not m:
                continue
            detail_url = '%s/ygn/%s.html' % (self.host, m.group(1))
            if not self._same_host(detail_url):
                raise RuntimeError('详情地址无效: %s' % detail_url)
            items.append(self._detail(m.group(1)))
        return {'list': items}

    # ------------------------------------------------------------------ #
    # 播放
    # ------------------------------------------------------------------ #
    def playerContent(self, flag, id, vipFlags):
        play_id = str(id or '')
        m = re.search(r'/ygb/(\d+)-(\d+)-(\d+)\.html', play_id)
        if not m:
            return {'parse': 0, 'url': '', 'msg': '无效的播放地址'}
        vid, sid, nid = m.group(1), m.group(2), m.group(3)
        page_url = '%s/ygb/%s-%s-%s.html' % (self.host, vid, sid, nid)
        if not self._same_host(page_url):
            raise RuntimeError('播放地址无效: %s' % page_url)
        text = self._get(page_url)
        player = self._player_data(text)
        url = str(player.get('url') or '').strip()
        if player.get('encrypt') not in (0, '0', None) or not url:
            found = re.search(r'https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*', text)
            url = found.group(0) if found else ''
        if not url:
            return {'parse': 1, 'url': page_url, 'header': dict(self.headers)}
        url = self._abs(url)
        header = {'User-Agent': self.UA, 'Referer': self.host + '/'}
        return {'parse': 0, 'url': url, 'header': header}

    # ------------------------------------------------------------------ #
    # 站内推荐（详情页与播放页都存在“猜你喜欢”）
    # ------------------------------------------------------------------ #
    def recommendContent(self, ids, pg=1):
        try:
            page = int(pg or 1)
        except (TypeError, ValueError):
            page = 1
        if page > 1:
            return {'list': [], 'page': page, 'pagecount': 1}
        items, seen = [], set()
        for raw in (ids or []):
            m = re.search(r'(\d+)', str(raw))
            if not m:
                continue
            vid = m.group(1)
            try:
                detail_tree = self._html(self._get('%s/ygn/%s.html' % (self.host, vid)))
            except Exception:
                detail_tree = None
            # 详情页与播放页的推荐区块相互独立，均需抓取并去重合并。
            for card in self._recommend_cards(detail_tree):
                if card['vod_id'] in seen:
                    continue
                seen.add(card['vod_id'])
                items.append(card)
            try:
                play_tree = self._html(self._get('%s/ygb/%s-1-1.html' % (self.host, vid)))
            except Exception:
                play_tree = None
            # 播放页推荐可能与详情页不同，不能因详情页已有结果而跳过。
            for card in self._recommend_cards(play_tree):
                if card['vod_id'] in seen:
                    continue
                seen.add(card['vod_id'])
                items.append(card)
            if items:
                break
        return {'list': items, 'page': 1, 'pagecount': 1}
