# -*- coding: utf-8 -*-
"""
youzidj.com 柚子短剧 爬虫（美化导航 / 双线路）
兼容 TVBox / 影视仓 Spider 接口
流程：bootstrap 访客账户 → 年龄确认（POST /age-check，拿 eden_age_v2）
  → /api/playback/{videoId} → 带 cookie 的 m3u8/mp4

v1.0.1（2026-11-19）：修播放 403——此前只 bootstrap 不做年龄确认，
/api/playback 回 403 {"error":"请先完成网站入口的年龄确认"}，源退回
parse:1 分集页；App 从页内 JSON-LD 提 master.m3u8 裸取也 403。
本版：_ensure_account 顺带做年龄确认；playback 401/403 时重认证再试一次；
parse:1 退回也带上 session Cookie。

v1.0.2（2026-12-02）：站改链接结构——列表链接去掉 /season-N/ 后缀，
_parse_list 改匹配新格式（绝对/相对 href 都认），vod_id 改用 slug；
详情页改为 /dramas/<slug>/，集数正则改斜杠形 season-N/episode-N，
分集页 URL 同改；最热/最新排序参数 ?sort= 已被站 301 吞掉（静态页
只有 updated 顺序），两分类暂同列表，分类翻页改 /dramas/page/N/
（须带 bootstrap+年龄确认 cookie，否则只回年龄提醒壳）；tag 分类
仍走 /search/?q=（实测有数据）；多季剧按季分线路。

v1.0.5（2026-12-02）：用户确认是黑屏转圈、无数据（他自己点的退出），
播放确实没出画面；且手机日志里看不到脚本的 print 输出，自检行传
不出来。本版把诊断搬到列表里：播过一次后，首页列表顶会多一条
【诊断】项，写上次播放的凭证自检结果（状态码 + cookie 名，不含
值），截图即能定位——自检 200 但播不了→凭证交到播放器才坏，App
侧修；自检 403 / 缺 eden_play→凭证在会话内就坏了。v1.0.4 的重排
与全新认证原样保留。
"""

import re
import json
from html import unescape
from urllib.parse import quote, urljoin

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:
        pass

try:
    import requests
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
except ImportError:
    raise ImportError("请安装: pip install requests")


class Spider(BaseSpider):
    def __init__(self):
        self.host = "https://youzidj.com"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Mobile Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": self.host + "/",
            "Origin": self.host,
        }
        self.timeout = 18
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self.session.verify = False
        self._bootstrapped = False
        self._last_play_diag = ""  # v1.0.5：上次播放的凭证自检结果（只含状态码与 cookie 名）

    def getName(self):
        return "柚子短剧"

    def init(self, extend=""):
        self._ensure_account()

    def _ensure_account(self):
        if self._bootstrapped and self.session.cookies.get("eden_account"):
            # 账号有了，还要确认年龄 cookie 也有（播放接口与媒体 CDN 都查它）
            if self.session.cookies.get("eden_age_v2"):
                return True
            return self._age_check()
        try:
            r = self.session.post(
                f"{self.host}/api/account/bootstrap",
                timeout=self.timeout,
                headers={**self.headers, "Accept": "application/json"},
            )
            if r.status_code == 200:
                self._bootstrapped = True
                return self._age_check()
        except Exception as e:
            print(f"[柚子] bootstrap 失败: {e}")
        return False

    def _age_check(self):
        """网站入口年龄确认：POST /age-check（decision=accepted），服务器
        下发 eden_age_v2 cookie；没有它 /api/playback 与媒体 CDN 一律 403
        （实测：只 bootstrap 不确认年龄，playback 回 403
        {"error":"请先完成网站入口的年龄确认"}，m3u8 裸取也 403）。
        已有该 cookie 时跳过。"""
        if self.session.cookies.get("eden_age_v2"):
            return True
        try:
            r = self.session.post(
                f"{self.host}/age-check",
                timeout=self.timeout,
                data={"decision": "accepted", "return_to": "/"},
                headers={
                    **self.headers,
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                },
                allow_redirects=False,
            )
            if r.status_code in (200, 302, 303) and self.session.cookies.get("eden_age_v2"):
                return True
            print(f"[柚子] 年龄确认异常: HTTP {r.status_code}")
        except Exception as e:
            print(f"[柚子] 年龄确认失败: {e}")
        return False

    def _fresh_account(self):
        """播放前强制全新认证：清掉会话 cookie，重新 bootstrap 一个
        新访客账户并重新年龄确认。媒体 CDN 只认新鲜的播放凭证，旧会
        话的 cookie 即使 /api/playback 还认，媒体 CDN 也会报“播放凭证
        已过期”。失败时不抛错，返回 False 由调用方决定是否用旧会话续试。
        """
        try:
            self.session.cookies.clear()
        except Exception:
            pass
        self._bootstrapped = False
        if not self._ensure_account():
            return False
        return bool(self.session.cookies.get("eden_account")
                    and self.session.cookies.get("eden_age_v2"))

    def _cookie_header(self):
        """拼 Cookie 头：eden_play*（媒体凭证，playback POST 下发）排最
        前，其次 eden_account / eden_age_v2，再是其余；eden_free_play*
        经实测对媒体 CDN 无用，直接去掉以缩短头部。只拼名字与值。"""
        play, rest = [], []
        for c in self.session.cookies:
            if c.name.startswith("eden_play_"):
                play.append(c)
            elif c.name.startswith("eden_free_play_"):
                continue
            else:
                rest.append(c)
        return "; ".join(f"{c.name}={c.value}" for c in (play + rest))

    def _get(self, url):
        try:
            r = self.session.get(url, timeout=self.timeout)
            r.raise_for_status()
            r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception as e:
            print(f"[柚子] 请求失败: {url} -> {e}")
            return ""

    def _abs(self, path):
        if not path:
            return ""
        if path.startswith("//"):
            return "https:" + path
        if path.startswith("http"):
            return path
        return urljoin(self.host, path)

    def _clean(self, t):
        if not t:
            return ""
        t = unescape(t)
        t = re.sub(r"\s+", " ", t).strip()
        return t[:100]

    def _cover_webp(self, path):
        """avif → 更通用的 webp"""
        if not path:
            return ""
        path = re.sub(r"-\d+\.avif", "-480.webp", path)
        path = re.sub(r"-\d+\.webp", "-480.webp", path)
        if path.endswith(".avif"):
            path = path[:-5] + ".webp"
        return self._abs(path)

    def _parse_list(self, html):
        items = []
        if not html:
            return items
        seen = set()
        # v1.0.2：站改链接结构，列表链接不再带 /season-N/ 后缀。
        # 绝对 href（/dramas/ 列表页）与相对 href（首页）两种都出现。
        for m in re.finditer(
            r'aria-label="查看详情：([^"]+)"\s+href="(?:https://youzidj\.com)?/dramas/([a-z0-9-]+)/"',
            html,
        ):
            title, slug = self._clean(m.group(1)), m.group(2)
            if slug in seen:
                continue
            seen.add(slug)
            # 封面：链接后 picture/srcset
            snip = html[m.start(): m.start() + 1200]
            pic = ""
            im = re.search(r'(?:srcset|src)="(/catalogue-art/[^"\s]+)', snip)
            if im:
                pic = self._cover_webp(im.group(1).split()[0] if " " in im.group(1) else im.group(1))
            items.append({
                "vod_id": slug,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": "",
            })
        return items

    # ------------------ 首页 ------------------
    def homeContent(self, filter):
        classes = [
            {"type_id": "popular", "type_name": "🔥 最热"},
            {"type_id": "updated", "type_name": "🆕 最新"},
            {"type_id": "home", "type_name": "🏠 首页推荐"},
            {"type_id": "tag:都市", "type_name": "🏙️ 都市"},
            {"type_id": "tag:修仙", "type_name": "⚔️ 修仙"},
            {"type_id": "tag:豪门", "type_name": "👑 豪门"},
            {"type_id": "tag:家庭", "type_name": "🏠 家庭伦理"},
            {"type_id": "tag:校园", "type_name": "🏫 校园"},
            {"type_id": "tag:古装", "type_name": "🏯 古装"},
            {"type_id": "tag:武侠", "type_name": "🗡️ 武侠"},
            {"type_id": "tag:系统", "type_name": "💻 系统流"},
            {"type_id": "tag:NTR", "type_name": "💔 NTR"},
            {"type_id": "tag:人妻", "type_name": "💍 人妻"},
            {"type_id": "tag:办公室", "type_name": "💼 职场"},
        ]
        return {"class": classes, "filters": {}}

    def homeVideoContent(self):
        self._ensure_account()
        # v1.0.2：?sort=popular 已被站 301 到 /dramas/（sort 参数被吞），
        # 静态页初始顺序就是 updated；直接取 /dramas/。
        html = self._get(f"{self.host}/dramas/")
        lst = self._parse_list(html)[:30]
        # v1.0.5：诊断项——播过一次后，在列表顶显示上次播放的凭证自检
        # 结果（只含状态码与 cookie 名，不含值），供手机截图定位；勿点播。
        if self._last_play_diag:
            lst.insert(0, {
                "vod_id": "diag-play-check",
                "vod_name": "【诊断】" + self._last_play_diag,
                "vod_pic": "",
                "vod_remarks": "诊断项，勿点播",
            })
        return {"list": lst}

    # ------------------ 分类 ------------------
    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_account()
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        tid = str(tid or "popular")

        if tid == "home":
            html = self._get(self.host + "/")
        elif tid.startswith("tag:"):
            kw = tid.split(":", 1)[1]
            url = f"{self.host}/search/?q={quote(kw)}"
            if page > 1:
                url += f"&page={page}"
            html = self._get(url)
        else:
            # v1.0.2：最热/最新——?sort= 已被站 301 吞掉，静态页只有
            # updated 一种顺序，两分类暂同列表（见文件头）。翻页走
            # /dramas/page/N/（须带认证 cookie，见 _ensure_account）。
            if page > 1:
                url = f"{self.host}/dramas/page/{page}/"
            else:
                url = f"{self.host}/dramas/"
            html = self._get(url)

        lst = self._parse_list(html)
        return {
            "list": lst,
            "page": page,
            "pagecount": 999 if len(lst) >= 12 else page,
            "limit": 24,
            "total": 99999 if len(lst) >= 12 else len(lst),
        }

    # ------------------ 详情 ------------------
    def detailContent(self, ids):
        self._ensure_account()
        if not ids:
            return {"list": []}
        raw = str(ids[0]).strip("/")
        # v1.0.2：vod_id 现在就是 slug；老格式 slug/season-N 也兼容
        if "/season-" in raw:
            slug = raw.split("/season-", 1)[0]
        else:
            slug = raw

        # v1.0.2：详情页现为 /dramas/<slug>/（旧 /season-N/ 形已失效）
        url = f"{self.host}/dramas/{slug}/"
        html = self._get(url)
        if not html:
            return {"list": []}

        name = ""
        h1 = re.search(r"<h1[^>]*>([^<]+)</h1>", html, re.I)
        if h1:
            name = self._clean(h1.group(1))
        if not name:
            t = re.search(r"<title>([^<]+)", html)
            if t:
                name = self._clean(re.split(r"[·|]", t.group(1))[0])

        pic = ""
        im = re.search(r'(?:srcset|src)="(/catalogue-art/[^"\s]+)', html)
        if im:
            pic = self._cover_webp(im.group(1).split()[0])
        if not pic:
            im = re.search(r'(?:og:image|twitter:image)"\s*content="([^"]+)"', html)
            if im:
                pic = self._abs(im.group(1))

        content = ""
        desc = re.search(r'<meta name="description" content="([^"]+)"', html)
        if desc:
            content = self._clean(desc.group(1))[:400]

        # 集数：v1.0.2 链接形为 /dramas/<slug>/season-N/episode-N/
        # （旧正则写的 season-N-episode-N 带横杠，现网已无此形）。
        # 按季分组；多季剧每季一条 MSE + 一条 Native 线路。
        seasons = {}
        for sm in re.finditer(
            rf'/dramas/{re.escape(slug)}/season-(\d+)/episode-(\d+)/',
            html,
        ):
            seasons.setdefault(sm.group(1), set()).add(int(sm.group(2)))
        if not seasons:
            for sm in re.finditer(r'season-(\d+)/episode-(\d+)/', html):
                seasons.setdefault(sm.group(1), set()).add(int(sm.group(2)))
        if not seasons:
            seasons = {"1": {1}}

        # 双线路：MSE(m3u8) + Native
        # id 格式: slug|season|ep|videoId
        # videoId 在每集页，这里先用 ep 号，播放时再解析
        play_from = []
        play_url = []
        total_eps = 0
        for season in sorted(seasons, key=lambda x: int(x)):
            eps = sorted(seasons[season])
            total_eps += len(eps)
            line_mse = []
            line_native = []
            for ep in eps:
                eid = f"{slug}|{season}|{ep}"
                line_mse.append(f"第{ep}集${eid}|mse")
                line_native.append(f"第{ep}集${eid}|native")
            play_from.append(f"第{season}季(M3U8)")
            play_from.append(f"第{season}季(Native)")
            play_url.append("#".join(line_mse))
            play_url.append("#".join(line_native))

        vod = {
            "vod_id": slug,
            "vod_name": name or slug,
            "vod_pic": pic,
            "vod_content": content,
            "vod_actor": "",
            "vod_director": "",
            "vod_area": "柚子短剧",
            "vod_year": "",
            "vod_remarks": f"{total_eps}集" + (f"·{len(seasons)}季" if len(seasons) > 1 else ""),
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    # ------------------ 搜索 ------------------
    def searchContent(self, key, quick=False, pg="1"):
        self._ensure_account()
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        url = f"{self.host}/search/?q={quote(key.strip())}"
        if page > 1:
            url += f"&page={page}"
        html = self._get(url)
        lst = self._parse_list(html)
        return {
            "list": lst,
            "page": page,
            "pagecount": 999 if len(lst) >= 10 else page,
            "limit": 24,
            "total": 99999 if len(lst) >= 10 else len(lst),
        }

    def _resolve_play(self, slug, season, ep, mode="mse"):
        """打开分集页取 videoId，bootstrap，POST /api/playback"""
        # v1.0.3：每次播放前强制全新认证（新访客账户 + 新年龄确认），
        # 拿新鲜 cookie 去取播放地址；失败时退回旧会话续试，不破坏原链路
        if not self._fresh_account():
            self._ensure_account()
        # v1.0.2：分集页形为 /dramas/<slug>/season-N/episode-N/
        ep_url = f"{self.host}/dramas/{slug}/season-{season}/episode-{ep}/"
        html = self._get(ep_url)
        if not html:
            return ""
        vm = re.search(r'data-video="([a-f0-9-]{36})"', html)
        if not vm:
            return ""
        video_id = vm.group(1)
        for attempt in range(2):
            try:
                r = self.session.post(
                    f"{self.host}/api/playback/{video_id}?mode={mode}",
                    timeout=self.timeout,
                    headers={
                        **self.headers,
                        "Accept": "application/json",
                        "Referer": ep_url,
                        "Origin": self.host,
                    },
                )
            except Exception as e:
                print(f"[柚子] playback 失败: {e}")
                return ""
            if r.status_code == 200:
                try:
                    data = r.json()
                except Exception:
                    return ""
                path = data.get("url") or ""
                if not path:
                    return ""
                play_url = self._abs(path)
                # v1.0.4：凭证自检——用本会话（走 App 本地代理，与脚本
                # 同路）HEAD 一下刚拿到的地址，看凭证在会话内是否有效。
                # 只记状态码与 cookie 名，不记值；自检失败也不拦播放。
                try:
                    _chk = self.session.head(play_url, timeout=8)
                    _names = ",".join(c.name for c in self.session.cookies)
                    self._last_play_diag = f"自检 HEAD {_chk.status_code}｜cookie: {_names}"
                    print(f"[柚子] 凭证自检 HEAD {_chk.status_code}")
                    if _chk.status_code == 403:
                        print(f"[柚子] 自检 403，当前 cookie: {_names}")
                except Exception as e:
                    self._last_play_diag = f"自检异常: {e}"
                    print(f"[柚子] 凭证自检异常: {e}")
                return play_url
            # 401 未登录 / 403 未过年龄确认：全新认证一次（新访客账户 +
            # 新年龄确认）再试一次，旧 cookie 媒体 CDN 不认
            if r.status_code in (401, 403) and attempt == 0:
                print(f"[柚子] playback HTTP {r.status_code}，全新认证后重试: {r.text[:120]}")
                self._fresh_account()
                continue
            print(f"[柚子] playback HTTP {r.status_code}: {r.text[:200]}")
            return ""
        return ""

    # ------------------ 播放 ------------------
    def playerContent(self, flag, id, vipFlags=None):
        """
        id: slug|season|ep|mse  或  slug|season|ep|native
        """
        raw = str(id or "").strip()
        mode = "mse"
        if "|" in raw:
            parts = raw.split("|")
            # slug|season|ep|mode
            if len(parts) >= 4:
                slug, season, ep, mode = parts[0], parts[1], parts[2], parts[3]
            elif len(parts) == 3:
                slug, season, ep = parts
            else:
                slug, season, ep = parts[0], "1", "1"
        else:
            slug, season, ep = raw, "1", "1"

        mode = "native" if "native" in str(mode).lower() else "mse"
        play_url = self._resolve_play(slug, season, ep, mode=mode)
        if not play_url and mode == "mse":
            play_url = self._resolve_play(slug, season, ep, mode="native")

        if not play_url:
            # 退回分集页（parse:1）：App 会从页内 JSON-LD 提 master.m3u8，
            # 该地址同样查年龄 cookie——必须把 session Cookie 也带上，
            # 否则 App 裸取 m3u8 必 403（2026-11-19 实测：无 cookie 403，
            # 带 eden_account+eden_age_v2 则 200）。
            fb_headers = dict(self.headers)
            fb_headers["Referer"] = f"{self.host}/dramas/{slug}/season-{season}/episode-{ep}/"
            ck = self._cookie_header()
            if ck:
                fb_headers["Cookie"] = ck
            return {
                "parse": 1,
                "url": f"{self.host}/dramas/{slug}/season-{season}/episode-{ep}/",
                "header": json.dumps(fb_headers, ensure_ascii=False),
            }

        # 播放需要带上 session cookie（eden_play* 排最前，见 _cookie_header）
        cookie_header = self._cookie_header()
        return {
            "parse": 0,
            "url": play_url,
            "header": json.dumps({
                "User-Agent": self.headers["User-Agent"],
                "Referer": self.host + "/",
                "Origin": self.host,
                "Cookie": cookie_header,
                "Accept": "*/*",
            }, ensure_ascii=False),
        }

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", str(url), re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass


if __name__ == "__main__":
    s = Spider()
    print("cats", [c["type_name"] for c in s.homeContent(False)["class"][:6]])
    hv = s.homeVideoContent()
    print("home", len(hv["list"]), hv["list"][0] if hv["list"] else None)
    if hv["list"]:
        d = s.detailContent([hv["list"][0]["vod_id"]])["list"][0]
        print("detail", d["vod_name"], d["vod_remarks"])
        print("from", d["vod_play_from"])
        pid = d["vod_play_url"].split("$$$")[0].split("#")[0].split("$")[-1]
        print("play id", pid)
        pr = s.playerContent("线路1", pid)
        print("play", pr.get("parse"), (pr.get("url") or "")[:100])
