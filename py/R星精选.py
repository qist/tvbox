# -*- coding: utf-8 -*-
import json
import re
import sys
import base64
import urllib.parse
import random
from requests import Session, adapters
from urllib3.util.retry import Retry
import urllib3
from Crypto.Cipher import AES

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

sys.path.append('..')
from base.spider import Spider as BaseSpider


class Spider(BaseSpider):
    def init(self, extend=""):
        self.host = "https://igtcqqindd4.icu/jbapi/"
        self.token = ""
        self.anime_cats = []
        self.movie_cats = []
        self.last_tiktok_pool = set()

        self.session = Session()
        retry = Retry(total=3, backoff_factor=0.5, status_forcelist=[429, 500, 502, 503, 504])
        adapter = adapters.HTTPAdapter(max_retries=retry, pool_connections=20, pool_maxsize=50)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://igtcqqindd4.icu/",
            "Origin": "https://igtcqqindd4.icu"
        }
        self.ensure_token()

    def getName(self):
        return "R星精选"

    def isVideoFormat(self, url): return False
    def manualVideoCheck(self): return False
    def destroy(self): pass

    def pad_b64(self, b64_str):
        b64_str = b64_str.strip()
        padding = 4 - (len(b64_str) % 4)
        if padding < 4:
            b64_str += '=' * padding
        return b64_str

    def decode_api_data(self, data_str):
        try:
            step1 = base64.b64decode(self.pad_b64(data_str)).decode('latin1')
            step2 = step1[::-1]
            step3_bytes = base64.b64decode(self.pad_b64(step2))
            return json.loads(step3_bytes.decode('utf-8'))
        except Exception:
            return {}

    def ensure_token(self, force=False):
        if not force and self.token:
            return True
        try:
            res = self.session.get(self.host + "user/autoUser/null/td/null", headers=self.headers, timeout=5, verify=False).json()
            if res.get('enc') is True and isinstance(res.get('data'), str):
                data = self.decode_api_data(res['data'])
            else:
                data = res.get('data', {})
            self.token = data.get('token', '')
            return bool(self.token)
        except:
            return False

    def api_req(self, path, data=None, retry=False):
        self.ensure_token()
        url = self.host + path
        h = self.headers.copy()
        if self.token:
            h['token'] = self.token

        try:
            if data is not None:
                res = self.session.post(url, json=data, headers=h, timeout=10, verify=False).json()
            else:
                res = self.session.get(url, headers=h, timeout=10, verify=False).json()

            if res.get('code') == 401 and not retry:
                self.ensure_token(force=True)
                return self.api_req(path, data, retry=True)

            if res.get('enc') is True and isinstance(res.get('data'), str):
                return self.decode_api_data(res['data'])

            return res.get('data', res)
        except Exception:
            return {}

    def get_proxy_url(self, action, url):
        if not url: return ''
        if not url.startswith('http'):
            url = urllib.parse.urljoin("https://igtcqqindd4.icu/", url)
        encoded_url = base64.b64encode(url.encode('utf-8')).decode('utf-8')
        ext = "&ext=.txt" if action == 'text' else ("&ext=.jpg" if action == 'image' else "")
        try: return self.getProxyUrl() + f"&action={action}&url={encoded_url}{ext}"
        except: return url

    def homeContent(self, filter):
        classes = [
            {"type_name": "视频", "type_id": "movie"},
            {"type_name": "漫画", "type_id": "manhua"},
            {"type_name": "小说", "type_id": "book"},
            {"type_name": "有声漫", "type_id": "ysm"},
            {"type_name": "动漫", "type_id": "anime"},
            {"type_name": "抖涩", "type_id": "tiktok"},
            {"type_name": "直播", "type_id": "live"}
        ]

        filters = {"movie": [], "manhua": [], "book": [], "ysm": [], "anime": [], "tiktok": [], "live": []}

        try:
            m_data = self.api_req('movie/fenglei')
            vals = []
            if isinstance(m_data, list):
                for i in m_data:
                    if i.get('name') != '全部':
                        vals.append({"n": i['name'], "v": str(i['id'])})
            if vals:
                filters["movie"].append({"key": "tid", "name": "分类", "value": vals})
        except: pass

        try:
            mh_data = self.api_req('manhua/fenglei')
            if isinstance(mh_data, list):
                vals = []
                for i in mh_data:
                    if i.get('name') == '推荐': vals.insert(0, {"n": i['name'], "v": str(i['id'])})
                    elif i.get('name') != '全部': vals.append({"n": i['name'], "v": str(i['id'])})
                filters["manhua"].append({"key": "tid", "name": "分类", "value": vals})
        except: pass

        try:
            b_data = self.api_req('book/fenglei/1')
            if isinstance(b_data, list):
                vals = [{"n": "全部", "v": ""}]
                for i in b_data: vals.append({"n": i['name'], "v": str(i['id'])})
                filters["book"].append({"key": "tid", "name": "分类", "value": vals})
        except: pass

        try:
            dm_data = self.api_req('movie/fenglei_dm/hjm.ojbk')
            vals = []
            if isinstance(dm_data, list):
                for i in dm_data:
                    if i.get('name') != '全部':
                        vals.append({"n": i['name'], "v": str(i['id'])})
            if vals:
                filters["anime"].append({"key": "tid", "name": "分类", "value": vals})
        except: pass

        filters["live"].append({
            "key": "tid",
            "name": "分区",
            "value": [
                {"n": "推荐", "v": "10041"},
                {"n": "最热", "v": "10105"},
                {"n": "新主播", "v": "10103"},
                {"n": "中国", "v": "10042"},
                {"n": "日本", "v": "10106"},
                {"n": "欧美", "v": "10102"}
            ]
        })

        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        return self.categoryContent("movie", "1", None, {})

    def categoryContent(self, tid, pg, filter, extend):
        videos = []
        pg_int = int(pg) if pg else 1
        if isinstance(extend, dict): sub_id = extend.get("tid", "")
        else: sub_id = ""
        if isinstance(filter, dict): sub_id = sub_id or filter.get("tid", "") or filter.get("fl", "")
        if str(tid).startswith('folder$'):
            parts = str(tid).split('$')
            typ, zid = parts[1], parts[2]
            if typ == 'manhua':
                res = self.api_req(f"manhua/moredata/{zid}/{pg_int}/15/time/hjm.ojbk")
                records = res.get('records', []) if isinstance(res, dict) else []
                for item in records:
                    videos.append({'vod_id': f"comic${item.get('id')}", 'vod_name': item.get('title', ''), 'vod_pic': self.get_proxy_url('image', item.get('imgurl', '')), 'vod_remarks': f"共{item.get('zhangjieNum', 0)}话", 'style': {'type': 'rect', 'ratio': 0.75}})
            else:
                res = self.api_req(f"movie/moredata/{zid}/{pg_int}/15/zx/hjm.ojbk")
                records = res.get('list', []) if isinstance(res, dict) else []
                prefix = 'anime' if typ == 'anime' else 'video_detail'
                for item in records:
                    movie = item.get('movie', item) if isinstance(item, dict) else {}
                    m3u8_url = movie.get('movieurl', '')
                    v_id = f"{prefix}_direct${movie.get('id')}${base64.b64encode(m3u8_url.encode('utf-8')).decode('utf-8')}" if m3u8_url else f"{prefix}${movie.get('id')}"
                    # ★ 竖版
                    videos.append({'vod_id': v_id, 'vod_name': movie.get('title', ''), 'vod_pic': self.get_proxy_url('image', movie.get('imgurl', '')), 'vod_remarks': movie.get('duration', ''), 'style': {'type': 'rect', 'ratio': 0.75}})
            return {'list': videos, 'page': pg_int, 'pagecount': 99 if videos else pg_int, 'limit': 20, 'total': 999}

        try:
            if tid == 'manhua':
                if sub_id:
                    cats = self.api_req('manhua/fenglei')
                    now = next((x for x in cats if str(x.get('id')) == str(sub_id)), {}) if isinstance(cats, list) else {}
                    if now.get('onetab') == 1 or now.get('name') == '推荐':
                        sec = self.api_req(f"manhua/fengleidata/{sub_id}/hjm.ojbk")
                        sections = sec if isinstance(sec, list) else (sec.get('list', []) if isinstance(sec, dict) else [])
                        for s in sections:
                            z = s.get('zhuti', s) if isinstance(s, dict) else {}
                            lst = s.get('list', []) if isinstance(s, dict) else []
                            pic = (lst[0].get('imgurl') if lst and isinstance(lst[0], dict) else '')
                            videos.append({'vod_id': f"folder$manhua${z.get('id')}", 'vod_name': z.get('name', '推荐'), 'vod_pic': self.get_proxy_url('image', pic), 'vod_tag': 'folder', 'vod_remarks': '专题', 'style': {'type': 'rect', 'ratio': 0.75}})
                        return {'list': videos, 'page': pg_int, 'pagecount': 1, 'limit': 20, 'total': len(videos)}
                    res = self.api_req(f"manhua/onetab/{sub_id}/{pg_int}/15/time/hjm.ojbk")
                    records = res.get('records', []) if isinstance(res, dict) else (res.get('list', []) if isinstance(res, dict) else res)
                else:
                    res = self.api_req(f"manhua/everyday/{pg_int}/20/time")
                    records = res.get('records', []) if isinstance(res, dict) else res
                for item in records:
                    videos.append({'vod_id': f"comic${item.get('id')}", 'vod_name': item.get('title', ''), 'vod_pic': self.get_proxy_url('image', item.get('imgurl', '')), 'vod_remarks': f"共{item.get('zhangjieNum', 0)}话", 'style': {'type': 'rect', 'ratio': 0.75}})

            elif tid == 'book':
                if not sub_id:
                    res = self.api_req(f"book/everyday/{pg_int}/20/time")
                    records = res.get('records', []) if isinstance(res, dict) else res
                else:
                    res = self.api_req(f"book/md/xsmoredata/{sub_id}/{pg_int}/15/zx/hjm.ojbk")
                    records = res.get('records', []) or res.get('list', []) if isinstance(res, dict) else []
                for item in records:
                    videos.append({'vod_id': f"book${item.get('id')}", 'vod_name': item.get('title', ''), 'vod_pic': self.get_proxy_url('image', item.get('imgurl', '')), 'vod_remarks': f"共{item.get('zhangjieNum', 0)}章", 'style': {'type': 'rect', 'ratio': 0.75}})

            elif tid == 'ysm':
                res = self.api_req("manhua/ysm/hjm.ojbk")
                records = res if isinstance(res, list) else (res.get('list', []) if isinstance(res, dict) else [])
                for item in records:
                    videos.append({'vod_id': f"ysm${item.get('id')}", 'vod_name': item.get('title', ''), 'vod_pic': self.get_proxy_url('image', item.get('imgurl', '')), 'vod_remarks': f"共{item.get('zhangjieNum', 0)}话", 'style': {'type': 'rect', 'ratio': 0.75}})

            elif tid == 'anime' or tid == 'movie':
                cate_id = sub_id
                is_anime = (tid == 'anime')
                api_route = "movie/fenglei_dm/hjm.ojbk" if is_anime else "movie/fenglei"

                cache_list = getattr(self, 'anime_cats' if is_anime else 'movie_cats', [])
                if not cache_list:
                    cat_res = self.api_req(api_route)
                    cache_list = cat_res if isinstance(cat_res, list) else []
                    if is_anime: self.anime_cats = cache_list
                    else: self.movie_cats = cache_list

                if not cate_id:
                    for i in cache_list:
                        if i.get('name') not in ['全部', '推荐']:
                            cate_id = str(i.get('id'))
                            break
                    if not cate_id: cate_id = "25" if is_anime else "1"

                now_data = {}
                for i in cache_list:
                    if str(i.get('id')) == str(cate_id):
                        now_data = i
                        break

                records = []
                if now_data.get('showCm') == 0:
                    cm_data = self.api_req(f"movie/fengleidataShow/{cate_id}/1/15/zx" + ("/hjm.ojbk" if is_anime else ""))
                    cm_list = cm_data.get('cmList', []) if isinstance(cm_data, dict) else []
                    if cm_list:
                        cm_id = cm_list[0]['id']
                        res = self.api_req(f"movie/cmdata/{cm_id}/{pg_int}/15/zx" + ("/hjm.ojbk" if is_anime else ""))
                        records = res.get('list', []) if isinstance(res, dict) else []

                elif now_data.get('isFirst') == 1:
                    res = self.api_req(f"movie/fengleidata/{cate_id}" + ("/hjm.ojbk" if is_anime else ""))
                    sections = res.get('movieList', []) if isinstance(res, dict) else []
                    if now_data.get('name') == '推荐' or str(cate_id) in ['9', '120']:
                        typ = 'anime' if is_anime else 'movie'
                        for sec in sections:
                            z = sec.get('zhuti', sec) if isinstance(sec, dict) else {}
                            lst = sec.get('list', []) if isinstance(sec, dict) else []
                            mv0 = (lst[0].get('movie', lst[0]) if lst and isinstance(lst[0], dict) else {})
                            # ★ 竖版
                            videos.append({'vod_id': f"folder${typ}${z.get('id')}", 'vod_name': z.get('name', '推荐'), 'vod_pic': self.get_proxy_url('image', mv0.get('imgurl', '')), 'vod_tag': 'folder', 'vod_remarks': '专题', 'style': {'type': 'rect', 'ratio': 0.75}})
                        return {'list': videos, 'page': pg_int, 'pagecount': 1, 'limit': 20, 'total': len(videos)}
                    start_idx = (pg_int - 1) * 3
                    end_idx = pg_int * 3
                    page_sections = sections[start_idx:end_idx]
                    for sec in page_sections:
                        for item in sec.get('list', []):
                            records.append(item.get('movie', item))

                else:
                    res = self.api_req(f"movie/fengleidataShow/{cate_id}/{pg_int}/15/zx" + ("/hjm.ojbk" if is_anime else ""))
                    records = res.get('movieList', []) if isinstance(res, dict) else (res if isinstance(res, list) else [])

                for item in records:
                    if not isinstance(item, dict): continue
                    movie = item.get('movie', item)
                    m3u8_url = movie.get('movieurl', '')

                    prefix = "anime" if is_anime else "video_detail"
                    if m3u8_url:
                        enc_url = base64.b64encode(m3u8_url.encode('utf-8')).decode('utf-8')
                        v_id = f"{prefix}_direct${movie.get('id')}${enc_url}"
                    else:
                        v_id = f"{prefix}${movie.get('id')}"

                    # ★ 竖版
                    videos.append({'vod_id': v_id, 'vod_name': movie.get('title', ''), 'vod_pic': self.get_proxy_url('image', movie.get('imgurl', '')), 'vod_remarks': movie.get('duration', ''), 'style': {'type': 'rect', 'ratio': 0.75}})

            elif tid == 'tiktok':
                res = self.api_req(f"tik/zuixin/{pg_int}/30/time/hjm.ojbk")
                records = res.get('records', res.get('list', [])) if isinstance(res, dict) else res
                for idx, item in enumerate(records):
                    tik = item.get('dataTik', item)
                    # ★ 竖版：原 0.56 统一改 0.75
                    videos.append({'vod_id': f"tiktok${pg_int}${tik.get('id')}${idx}", 'vod_name': tik.get('title', ''), 'vod_pic': self.get_proxy_url('image', tik.get('imgurl', '')), 'vod_remarks': tik.get('duration', ''), 'style': {'type': 'rect', 'ratio': 0.75}, 'vod_player': 'short'})

            elif tid == 'live':
                live_id = sub_id if sub_id else "10041"
                res = self.api_req(f"local_live/fldata/{live_id}/{pg_int}/20")
                records = res.get('list', []) if isinstance(res, dict) else (res.get('records', []) if isinstance(res, dict) else res)
                for item in records:
                    # ★ 竖版
                    videos.append({'vod_id': f"video_live${item.get('stream')}", 'vod_name': item.get('title', item.get('username', '直播间')), 'vod_pic': item.get('snapshot', item.get('avatarUrl', '')), 'vod_remarks': "🔴 直播中" if item.get('isOnline') else "未开播", 'style': {'type': 'rect', 'ratio': 0.75}})

            return {'list': videos, 'page': pg_int, 'pagecount': 99 if videos else pg_int, 'limit': 20, 'total': 999}
        except Exception as e:
            return {'list': [], 'page': pg_int, 'pagecount': 1}

    def searchContent(self, key, quick, pg="1"):
        videos = []
        p = int(pg) if pg else 1
        enc_key = base64.b64encode(key.encode('utf-8')).decode('utf-8')
        payload = {"name": enc_key}

        try:
            res_m = self.api_req(f"manhua/searchv2/{p}/15/zx", data=payload)
            for item in (res_m.get('records', []) if isinstance(res_m, dict) else []):
                videos.append({'vod_id': f"comic${item.get('id')}", 'vod_name': item.get('title', ''), 'vod_pic': self.get_proxy_url('image', item.get('imgurl', '')), 'vod_remarks': "漫画", 'style': {'type': 'rect', 'ratio': 0.75}})

            res_b = self.api_req(f"book/searchv2/{p}/15/zx", data=payload)
            for item in (res_b.get('records', []) if isinstance(res_b, dict) else []):
                videos.append({'vod_id': f"book${item.get('id')}", 'vod_name': item.get('title', ''), 'vod_pic': self.get_proxy_url('image', item.get('imgurl', '')), 'vod_remarks': "小说", 'style': {'type': 'rect', 'ratio': 0.75}})

            res_v = self.api_req(f"movie/searchv2/{p}/15/zx", data=payload)
            for item in (res_v.get('records', res_v.get('list', [])) if isinstance(res_v, dict) else []):
                movie = item.get('movie', item)
                # ★ 竖版
                videos.append({'vod_id': f"video_detail${movie.get('id')}", 'vod_name': movie.get('title', ''), 'vod_pic': self.get_proxy_url('image', movie.get('imgurl', '')), 'vod_remarks': "视频", 'style': {'type': 'rect', 'ratio': 0.75}})
        except:
            pass

        return {'list': videos, 'page': int(pg), 'pagecount': 1, 'limit': 30, 'total': 99}

    def detailContent(self, ids):
        vod_id = ids[0]
        vod = {'vod_id': vod_id}

        try:
            if vod_id.startswith('comic$'):
                cid = vod_id.split('$')[1]
                res = self.api_req(f"manhua/data/{cid}")
                data = res.get('manhua', {})
                chapters = res.get('zhangjie', [])

                vod['vod_name'] = data.get('title', '')
                vod['vod_pic'] = self.get_proxy_url('image', data.get('imgurl', ''))
                vod['vod_content'] = data.get('miaoshu', '')
                vod['vod_remarks'] = f"{data.get('zhangjieNum', 0)}"

                play_list = []
                for c in chapters:
                    play_list.append(f"{c.get('name', '播放')}$comic_play${c.get('id')}")
                vod['vod_play_from'] = 'R-Comic'
                vod['vod_play_url'] = "#".join(play_list)
                vod['vod_player'] = 'pics'

            elif vod_id.startswith('ysm$'):
                cid = vod_id.split('$')[1]
                res = self.api_req(f"manhua/datav2/1/{cid}/hjm.ojbk")
                data = res.get('manhua', {})
                chapters = res.get('zhangjie', [])

                vod['vod_name'] = data.get('title', '')
                vod['vod_pic'] = self.get_proxy_url('image', data.get('imgurl', ''))
                vod['vod_content'] = data.get('miaoshu', '')
                vod['vod_remarks'] = f"{data.get('zhangjieNum', 0)}"

                play_list = []
                for c in chapters:
                    play_list.append(f"{c.get('name', '播放')}$ysm_play${c.get('id')}")
                vod['vod_play_from'] = 'R-Music'
                vod['vod_play_url'] = "#".join(play_list)
                vod['vod_player'] = 'music'

            elif vod_id.startswith('anime_direct$') or vod_id.startswith('video_detail_direct$'):
                parts = vod_id.split('$')
                m3u8_url = base64.b64decode(parts[2]).decode('utf-8') if len(parts) > 2 else ""
                vod['vod_play_from'] = 'R-Video'
                vod['vod_play_url'] = f"Play${m3u8_url}"
                vod['vod_player'] = 'video'

            elif vod_id.startswith('anime$') or vod_id.startswith('video_detail$'):
                cid = vod_id.split('$')[1]
                res = self.api_req(f"movie/data/{cid}")
                data = res.get('movie', {})
                chapters = res.get('zhangjie', [])

                vod['vod_name'] = data.get('title', '')
                vod['vod_pic'] = self.get_proxy_url('image', data.get('imgurl', ''))
                vod['vod_content'] = data.get('miaoshu', '')

                play_list = []
                for c in chapters:
                    m3u8_url = c.get('url', c.get('movieurl', ''))
                    if m3u8_url:
                        play_list.append(f"{c.get('name', '播放')}${m3u8_url}")

                vod['vod_play_from'] = 'R-Video'
                vod['vod_play_url'] = "#".join(play_list)
                vod['vod_player'] = 'video'

            elif vod_id.startswith('book$'):
                cid = vod_id.split('$')[1]
                res = self.api_req(f"book/data/{cid}")
                data = res.get('book', {})
                chapters = res.get('zhangjie', [])

                vod['vod_name'] = data.get('title', '')
                vod['vod_pic'] = self.get_proxy_url('image', data.get('imgurl', ''))
                vod['vod_content'] = data.get('miaoshu', '')
                vod['vod_remarks'] = f"{data.get('zhangjieNum', 0)}"

                play_list = []
                for c in chapters:
                    play_list.append(f"{c.get('name', 'Chapter')}$book_play${c.get('id')}")
                vod['vod_play_from'] = 'R-Novel'
                vod['vod_play_url'] = "#".join(play_list)
                vod['vod_player'] = 'novel'

            elif vod_id.startswith('tiktok$'):
                parts = vod_id.split('$')
                pg_str = parts[1]
                clicked_id = parts[2] if len(parts) > 2 else ""
                clicked_pos = int(parts[3]) if len(parts) > 3 and str(parts[3]).isdigit() else 0

                res = self.api_req(f"tik/zuixin/{pg_str}/30/time/hjm.ojbk")
                records = res.get('records', res.get('list', [])) if isinstance(res, dict) else res
                pages = int(res.get('pages', 1)) if isinstance(res, dict) else 1

                vod_name = "短剧推荐"
                vod_pic = ""
                clicked_idx = clicked_pos if clicked_pos < len(records) else 0

                for i, item in enumerate(records):
                    tik = item.get('dataTik', item)
                    if str(tik.get('id')) == str(clicked_id):
                        clicked_idx = i
                        vod_name = tik.get('title', '热门短剧')
                        vod_pic = self.get_proxy_url('image', tik.get('imgurl', ''))
                        break

                clicked_item = records[clicked_idx] if records else None
                clicked_tid = str((clicked_item.get('dataTik', clicked_item) if isinstance(clicked_item, dict) else {}).get('id', '')) if clicked_item else ''
                seen = {clicked_tid} if clicked_tid else set()
                avoid = set(getattr(self, 'last_tiktok_pool', set())) - seen
                pool = []
                base_pool = [x for j, x in enumerate(records) if j != clicked_idx]
                random.shuffle(base_pool)
                for it in base_pool:
                    tk = it.get('dataTik', it) if isinstance(it, dict) else {}
                    tid0 = str(tk.get('id', ''))
                    if tid0 and tid0 not in seen and tid0 not in avoid:
                        seen.add(tid0); pool.append(it)
                for rp in random.sample(range(1, max(2, pages + 1)), min(10, pages)) if pages > 1 else []:
                    if len(pool) >= 29: break
                    if str(rp) == str(pg_str): continue
                    rr = self.api_req(f"tik/zuixin/{rp}/30/time/hjm.ojbk")
                    rlist = rr.get('records', rr.get('list', [])) if isinstance(rr, dict) else rr
                    tmp = list(rlist) if isinstance(rlist, list) else []
                    random.shuffle(tmp)
                    for it in tmp:
                        tk = it.get('dataTik', it) if isinstance(it, dict) else {}
                        tid0 = str(tk.get('id', ''))
                        if tid0 and tid0 not in seen and tid0 not in avoid:
                            seen.add(tid0); pool.append(it)
                            if len(pool) >= 29: break
                if len(pool) < 29:
                    avoid = set()
                    for rp in random.sample(range(1, max(2, pages + 1)), min(8, pages)) if pages > 1 else []:
                        if len(pool) >= 29: break
                        rr = self.api_req(f"tik/zuixin/{rp}/30/time/hjm.ojbk")
                        rlist = rr.get('records', rr.get('list', [])) if isinstance(rr, dict) else rr
                        tmp = list(rlist) if isinstance(rlist, list) else []
                        random.shuffle(tmp)
                        for it in tmp:
                            tk = it.get('dataTik', it) if isinstance(it, dict) else {}
                            tid0 = str(tk.get('id', ''))
                            if tid0 and tid0 not in seen:
                                seen.add(tid0); pool.append(it)
                                if len(pool) >= 29: break
                random.shuffle(pool)
                ordered_records = ([clicked_item] if clicked_item else []) + pool[:29]
                self.last_tiktok_pool = {str((x.get('dataTik', x) if isinstance(x, dict) else {}).get('id', '')) for x in ordered_records if isinstance(x, dict)}

                play_list = []
                for i, item in enumerate(ordered_records):
                    tik = item.get('dataTik', item)
                    url = tik.get('movieurl', '')
                    title = str(tik.get('title', f'上滑继续刷剧')).replace('#', ' ').replace('$', ' ')
                    if url:
                        play_list.append(f"{title}$video_short_play${clicked_id}${i}${url}")

                vod['vod_name'] = vod_name
                vod['vod_pic'] = vod_pic
                vod['vod_play_from'] = '抖涩_' + str(clicked_id)
                vod['vod_play_url'] = "#".join(play_list)
                vod['vod_player'] = "short"

            elif vod_id.startswith('video_live$'):
                url = vod_id.split('$', 1)[1]
                vod['vod_name'] = "Live"
                vod['vod_play_from'] = 'R-Live'
                vod['vod_play_url'] = f"Play${url}"
                vod['vod_player'] = "video"

            return {'list': [vod]}
        except Exception as e:
            return {'list': []}

    def playerContent(self, flag, id, vipFlags):
        try:
            if id.startswith('comic_play$'):
                cid = id.split('$')[1]
                res = self.api_req(f"manhua/data/zj/{cid}")
                img_urls = str(res.get('imgurl', '')).split(',')
                proxy_urls = [self.get_proxy_url('image', u) for u in img_urls if u]
                return {'parse': 0, 'url': 'pics://' + '&&'.join(proxy_urls), 'vod_player': 'pics', 'header': {}}

            elif id.startswith('ysm_play$'):
                cid = id.split('$')[1]
                res = self.api_req(f"manhua/data/zjv2/{cid}/hjm.ojbk")
                img_urls = [u for u in str(res.get('imgurl', '')).split(',') if u]
                if img_urls:
                    return {'parse': 0, 'url': img_urls[0], 'vod_player': 'music', 'header': self.headers}
                return {'parse': 0, 'url': 'http://empty'}

            elif id.startswith('book_play$'):
                cid = id.split('$')[1]
                data = self.api_req(f"book/data/zj/{cid}")
                txturl = data.get('txturl', '')
                txt = ""

                if txturl:
                    if not txturl.startswith('http'):
                        txturl = urllib.parse.urljoin("https://igtcqqindd4.icu/", txturl)

                    r = self.session.get(txturl, headers={"User-Agent": "Mozilla/5.0"}, verify=False, timeout=10)
                    if r.status_code == 200:
                        raw_bytes = r.content
                        if b'<html' in raw_bytes[:20].lower():
                            txt = "Novel blocked by WAF."
                        elif '.bnc' in txturl:
                            is_decoded = False
                            try:
                                clean_b64 = re.sub(b'\s+', b'', raw_bytes)
                                if re.match(b'^[A-Za-z0-9+/=]+$', clean_b64) and len(clean_b64) > 20:
                                    txt = base64.b64decode(clean_b64).decode('utf-8', 'ignore')
                                    if len(txt) > 10: is_decoded = True
                            except: pass

                            if not is_decoded:
                                try:
                                    cipher_bytes = raw_bytes
                                    remainder = len(cipher_bytes) % 16
                                    if remainder != 0:
                                        cipher_bytes += b'\x00' * (16 - remainder)
                                    key = b'525202f9149e061d'
                                    cipher = AES.new(key, AES.MODE_ECB)
                                    decrypted = cipher.decrypt(cipher_bytes)
                                    pad_len = decrypted[-1]
                                    if 1 <= pad_len <= 16 and decrypted[-pad_len:] == bytes([pad_len]) * pad_len:
                                        decrypted = decrypted[:-pad_len]
                                    txt = decrypted.decode('utf-8', 'ignore')
                                except Exception as e:
                                    txt = f"AES Error: {e}"
                        else:
                            txt = r.text
                    else:
                        txt = f"HTTP Error: {r.status_code}"

                txt = re.sub(r'^\s+|\s+$', '', txt)
                lines = [l.strip() for l in txt.split('\n') if l.strip()]
                content = "　　" + "\n\n　　".join(lines) if lines else "Empty or Decode Failed"

                return {
                    "parse": 0,
                    "url": f"novel://{json.dumps({'title': 'Read', 'content': content}, ensure_ascii=False)}",
                    "vod_player": "novel",
                    "header": ""
                }

            elif id.startswith('video_short_play$'):
                url = id.split('$')[-1]
                return {'parse': 0, 'url': url, 'vod_player': 'short', 'header': self.headers}

            else:
                return {'parse': 0, 'url': id, 'header': self.headers}

        except Exception as e:
            pass

        return {"parse": 0, "url": "toast://Parse Failed", "header": ""}

    def localProxy(self, param):
        action = param.get('action')
        url = base64.b64decode(param.get('url')).decode('utf-8')

        try:
            r = self.session.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10, verify=False)

            if '.bnc' in url:
                cipher_bytes = r.content
                try:
                    text_content = cipher_bytes.decode('ascii').strip()
                    if re.match(r'^[A-Za-z0-9+/=]+$', text_content):
                        cipher_bytes = base64.b64decode(text_content)
                except: pass

                remainder = len(cipher_bytes) % 16
                if remainder != 0:
                    cipher_bytes += b'\x00' * (16 - remainder)

                cipher = AES.new(b"525202f9149e061d", AES.MODE_ECB)
                decrypted = cipher.decrypt(cipher_bytes)
                if action == 'image': return [200, "image/jpeg", decrypted]
                return [200, "text/plain; charset=utf-8", decrypted]

            elif '.html' in url:
                b64_str = r.text.strip() + "=" * ((4 - len(r.text.strip()) % 4) % 4)
                decrypted = base64.b64decode(b64_str)
                if action == 'image': return [200, "image/jpeg", decrypted]
                return [200, "text/plain; charset=utf-8", decrypted]

            else:
                resp_bytes = r.content
                key = b'2019ysapp7527'
                limit = min(100, len(resp_bytes))
                data_ba = bytearray(resp_bytes)
                for i in range(limit):
                    data_ba[i] ^= key[i % len(key)]
                decrypted = bytes(data_ba)
                if action == 'image': return [200, "image/jpeg", decrypted]
                return [200, "text/plain; charset=utf-8", decrypted]

        except Exception as e:
            return [500, "text/plain", str(e).encode('utf-8')]