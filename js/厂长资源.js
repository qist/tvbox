import {dual, http} from "../lib/dual.js";

const HOST = "https://www.4kcz.com";
const UA = "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36";

const CLASSES = [
    {type_id: "zuixindianying", type_name: "最新电影"},
    {type_id: "dbtop250", type_name: "豆瓣Top250"},
    {type_id: "gaofenyingshi", type_name: "高分影视"},
    {type_id: "huayudianying", type_name: "华语电影"},
    {type_id: "oumeidianying", type_name: "欧美电影"},
    {type_id: "hanguodianying", type_name: "韩国电影"},
    {type_id: "ribendianying", type_name: "日本电影"},
    {type_id: "yindudianying", type_name: "印度电影"},
    {type_id: "eluosidianying", type_name: "俄罗斯电影"},
    {type_id: "jianadadianying", type_name: "加拿大电影"},
    {type_id: "meijutt", type_name: "美剧"},
    {type_id: "hanjutv", type_name: "韩剧"},
    {type_id: "riju", type_name: "日剧"},
    {type_id: "gcj", type_name: "国产剧"},
    {type_id: "fanju", type_name: "番剧"},
    {type_id: "haiwaijuqita", type_name: "海外剧"},
    {type_id: "dongmanjuchangban", type_name: "剧场版"},
    {type_id: "movie_bt_tags/dozuo", type_name: "动作片"},
    {type_id: "movie_bt_tags/xiju", type_name: "喜剧片"},
    {type_id: "movie_bt_tags/kh", type_name: "科幻片"},
    {type_id: "movie_bt_tags/kubu", type_name: "恐怖片"},
    {type_id: "movie_bt_tags/juqing", type_name: "剧情片"},
    {type_id: "movie_bt_tags/aiqing", type_name: "爱情片"},
    {type_id: "movie_bt", type_name: "全部影片"}
];

function unescapeHtml(text) {
    return String(text || "")
        .replace(/&nbsp;/g, " ")
        .replace(/&amp;/g, "&")
        .replace(/&#038;/g, "&")
        .replace(/&quot;/g, '"')
        .replace(/&#039;/g, "'")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">");
}

function textOf(html) {
    return unescapeHtml(String(html || "").replace(/<[^>]+>/g, " "))
        .replace(/\u00a0/g, " ")
        .replace(/\s+/g, " ")
        .trim();
}

// 播放器页把正片直链写在 const mysvg，部分接口则给 result_v2
function extractStream(html) {
    const text = String(html || "");
    let m = text.match(/const\s+mysvg\s*=\s*['"](https?:[^'"]+)['"]/i)
        || text.match(/var\s+result_v2\s*=\s*(\{[\s\S]*?\});/i);
    if (!m) return "";
    if (m[1].charAt(0) === "{") {
        try {
            const data = JSON.parse(m[1]).data || "";
            const real = decodeURIComponent(data.split("").reverse().join(""));
            if (/^https?:\/\//i.test(real)) return real;
        } catch (e) {
        }
        return "";
    }
    return unescapeHtml(m[1]);
}

// 站长缓存页会被雷池 WAF 动态加密，带随机参数走未缓存直出页面
function addCacheBuster(url) {
    const sep = url.indexOf("?") >= 0 ? "&" : "?";
    return url + sep + "_cb=" + Date.now() + Math.floor(Math.random() * 900 + 100);
}

async function get(url, referer) {
    const headers = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"};
    if (referer) headers["Referer"] = referer;
    for (let i = 0; i < 2; i++) {
        try {
            const html = await http(addCacheBuster(url), {headers: headers});
            if (html && html.indexOf('id="slg-title"') < 0) return html;
        } catch (e) {
        }
    }
    return "";
}

function parseList(html) {
    const list = [];
    const seen = {};
    const re = /<li[^>]*>([\s\S]*?)<\/li>/gi;
    let m;
    while ((m = re.exec(html))) {
        const block = m[1];
        const idm = block.match(/\/movie\/(\d+)\.html/);
        if (!idm) continue;
        const id = idm[1];
        if (seen[id]) continue;
        const namem = block.match(/<h3[^>]*class="dytit"[^>]*>[\s\S]*?<a[^>]*>([\s\S]*?)<\/a>/i)
            || block.match(/<img[^>]*alt="([^"]*)"/i);
        const name = namem ? textOf(namem[1]) : "";
        if (!name) continue;
        const picm = block.match(/data-original="([^"]+)"/i) || block.match(/<img[^>]*src="([^"]+)"/i);
        let pic = picm ? unescapeHtml(picm[1]) : "";
        if (pic.indexOf("blank.gif") >= 0) pic = "";
        const remarkm = block.match(/<div[^>]*class="jidi"[^>]*>[\s\S]*?<span[^>]*>([\s\S]*?)<\/span>/i)
            || block.match(/<div[^>]*class="hdinfo"[^>]*>[\s\S]*?<span[^>]*>([\s\S]*?)<\/span>/i);
        seen[id] = true;
        list.push({
            vod_id: HOST + "/movie/" + id + ".html",
            vod_name: name,
            vod_pic: pic,
            vod_remarks: remarkm ? textOf(remarkm[1]) : ""
        });
    }
    return list;
}

function parseDetail(html, raw) {
    let name = "";
    let m = html.match(/<div[^>]*class="moviedteail_tt"[^>]*>[\s\S]*?<h1[^>]*>([\s\S]*?)<\/h1>/i);
    if (m) name = textOf(m[1]);
    if (!name) {
        m = html.match(/<title[^>]*>([\s\S]*?)<\/title>/i);
        if (m) {
            const tm = m[1].match(/《([^》]+)》/);
            name = textOf(tm ? tm[1] : m[1]);
        }
    }

    let pic = "";
    m = html.match(/<div[^>]*class="dyimg[^"]*"[^>]*>[\s\S]*?<img[^>]*src="([^"]+)"/i)
        || html.match(/<div[^>]*class="dyimg[^"]*"[^>]*>[\s\S]*?<img[^>]*data-original="([^"]+)"/i);
    if (m) pic = unescapeHtml(m[1]);

    const info = {};
    const ulm = html.match(/<ul[^>]*class="moviedteail_list"[^>]*>([\s\S]*?)<\/ul>/i);
    if (ulm) {
        const lis = ulm[1].match(/<li[^>]*>[\s\S]*?<\/li>/gi) || [];
        for (const li of lis) {
            const mm = textOf(li).match(/^([^：:]{1,6})[：:]\s*(.*)$/);
            if (mm) info[mm[1].trim()] = mm[2].trim();
        }
    }

    let content = "";
    m = html.match(/<div[^>]*class="yp_context"[^>]*>([\s\S]*?)<\/div>/i);
    if (m) content = textOf(m[1]);

    const episodes = [];
    const seen = {};
    const blockRe = /<div[^>]*class="paly_list_btn"[^>]*>([\s\S]*?)<\/div>/gi;
    let bm;
    while ((bm = blockRe.exec(html))) {
        const aRe = /<a[^>]*href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/gi;
        let am;
        while ((am = aRe.exec(bm[1]))) {
            let href = unescapeHtml(am[1]).trim();
            if (!href) continue;
            if (href.indexOf("//") === 0) href = "https:" + href;
            else if (href.charAt(0) === "/") href = HOST + href;
            if (seen[href]) continue;
            seen[href] = true;
            const epName = textOf(am[2]) || ("第" + (episodes.length + 1) + "集");
            episodes.push(epName + "$" + href);
        }
    }

    return {
        list: [{
            vod_id: raw,
            vod_name: name,
            vod_pic: pic,
            type_name: info["类型"] || "",
            vod_year: info["年份"] || "",
            vod_area: info["地区"] || "",
            vod_actor: info["主演"] && info["主演"] !== "false" ? info["主演"] : "",
            vod_director: info["导演"] || "",
            vod_content: content,
            vod_remarks: "",
            vod_play_from: "厂长资源",
            vod_play_url: episodes.join("#")
        }]
    };
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            list = (await this.categoryContent("zuixindianying", "1", false, {})).list || [];
        } catch (e) {
        }
        return {class: CLASSES, list: list};
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg, filter, extend) {
        const page = parseInt(pg, 10) || 1;
        const path = String(tid).replace(/^\/+|\/+$/g, "");
        let url = HOST + "/" + path;
        if (page > 1) url += "/page/" + page;
        const html = await get(url);
        const list = parseList(html);
        let pagecount = page;
        if (list.length) {
            const pages = [];
            html.replace(/\/page\/(\d+)/g, (all, n) => {
                pages.push(parseInt(n, 10));
            });
            pagecount = pages.length ? Math.max(page, Math.max.apply(null, pages)) : page;
        }
        return {page: page, pagecount: pagecount, limit: list.length, total: list.length, list: list};
    },

    async searchContent(wd) {
        const url = HOST + "/nimasile?q=" + encodeURIComponent(wd);
        const html = await get(url, HOST + "/");
        const list = parseList(html);
        return {page: 1, pagecount: 1, limit: list.length, total: list.length, list: list};
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        let url = raw;
        if (!/^https?:\/\//i.test(url)) {
            if (/^\d+$/.test(url)) url = HOST + "/movie/" + url + ".html";
            else if (url.charAt(0) === "/") url = HOST + url;
            else url = HOST + "/" + url;
        }
        const html = await get(url, HOST + "/");
        return parseDetail(html, raw);
    },

    async playerContent(flag, id) {
        const raw = String(id || "").trim();
        if (!raw) return {parse: 0, jx: 0, url: ""};
        if (/^https?:\/\//i.test(raw) && /\.(m3u8|mp4|flv)(\?|#|$)/i.test(raw)) {
            return {parse: 0, jx: 0, url: raw};
        }
        const pageUrl = /^https?:\/\//i.test(raw) ? raw : HOST + (raw.charAt(0) === "/" ? "" : "/") + raw;
        const html = await get(pageUrl, HOST + "/");
        if (!html) return {parse: 0, jx: 0, url: ""};
        const direct = extractStream(html);
        if (direct) {
            return {parse: 0, jx: 0, url: direct, header: {"User-Agent": UA, "Referer": HOST + "/"}};
        }

        let m = html.match(/<div[^>]*class="videoplay[^"]*"[^>]*>[\s\S]*?<iframe[^>]*src="([^"]+)"/i)
            || html.match(/<iframe[^>]*class="[^"]*viframe[^"]*"[^>]*src="([^"]+)"/i)
            || html.match(/<iframe[^>]*src="([^"]+)"/i);
        if (m) {
            let iframe = unescapeHtml(m[1]).trim();
            if (iframe.indexOf("//") === 0) iframe = "https:" + iframe;
            else if (iframe.charAt(0) === "/") iframe = HOST + iframe;
            const um = iframe.match(/[?&]url=([^&]+)/);
            if (um) {
                let target = um[1];
                try {
                    target = decodeURIComponent(target);
                } catch (e) {
                }
                if (/^https?:\/\//i.test(target) && /\.(m3u8|mp4|flv)(\?|#|$)/i.test(target)) {
                    return {parse: 0, jx: 0, url: target};
                }
            }
            if (/\.(m3u8|mp4|flv)(\?|#|$)/i.test(iframe)) {
                return {parse: 0, jx: 0, url: iframe};
            }
            try {
                const ph = await http(iframe, {headers: {"User-Agent": UA, "Referer": pageUrl}});
                const sv = extractStream(ph);
                if (sv) {
                    return {parse: 0, jx: 0, url: sv, header: {"User-Agent": UA, "Referer": HOST + "/"}};
                }
                const dm = String(ph || "").match(/https?:\/\/[^"'\s<>]+\.m3u8[^"'\s<>]*/i);
                if (dm) return {parse: 0, jx: 0, url: unescapeHtml(dm[0])};
            } catch (e) {
            }
            return {parse: 0, jx: 0, url: ""};
        }

        const dm = String(html).match(/https?:\/\/[^"'\s<>]+\.(?:m3u8|mp4)[^"'\s<>]*/i);
        if (dm) return {parse: 0, jx: 0, url: unescapeHtml(dm[0])};
        return {parse: 0, jx: 0, url: ""};
    }
};

export default dual(logic);
