import {dual, http} from "../lib/dual.js";

const HOST = "https://www.dushe05.com";
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36";
const CLASSES = [
    {type_id: "1", type_name: "电影"},
    {type_id: "2", type_name: "连续剧"},
    {type_id: "3", type_name: "动漫"},
    {type_id: "4", type_name: "综艺纪录"},
    {type_id: "6", type_name: "短剧"}
];

let picHost = "";

function unescapeHtml(text) {
    return String(text || "")
        .replace(/&nbsp;/g, " ")
        .replace(/&amp;/g, "&")
        .replace(/&quot;/g, '"')
        .replace(/&#39;/g, "'")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">");
}

function stripTags(text) {
    return unescapeHtml(String(text || "").replace(/<[^>]+>/g, " "))
        .replace(/\s+/g, " ")
        .trim();
}

function headers(referer) {
    return {
        "User-Agent": UA,
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": referer || (HOST + "/")
    };
}

async function get(url, referer) {
    return await http(url, {headers: headers(referer)});
}

async function resolvePicHost() {
    if (picHost) return picHost;
    let hosts = [];
    try {
        const js = await http("https://vf.crw279.com/vod_pc_static_dsdy/js/rdul.js", {headers: headers()});
        const block = String(js || "").match(/RDUL\s*=\s*\[([\s\S]*?)\]/);
        if (block) {
            const re = /"(https?:\/\/[^"]+)"/g;
            let m;
            while ((m = re.exec(block[1]))) {
                if (hosts.indexOf(m[1]) < 0) hosts.push(m[1]);
            }
        }
    } catch (e) {
    }
    if (hosts.indexOf("https://vres.crw279.com") < 0) hosts.push("https://vres.crw279.com");
    picHost = hosts[0] || "https://vres.crw279.com";
    return picHost;
}

function picUrl(src) {
    const raw = unescapeHtml(String(src || "").trim());
    if (!raw) return "";
    if (/^https?:\/\//i.test(raw)) return raw;
    if (raw.indexOf("//") === 0) return "https:" + raw;
    if (!picHost) picHost = "https://vres.crw279.com";
    return picHost + (raw.charAt(0) === "/" ? raw : "/" + raw);
}

function parseVideos(html) {
    const list = [];
    const seen = {};
    const text = String(html || "");
    const re = /<div class="module-item">\s*<a href="(\/detail\/(\d+)\.html)"[^>]*>[\s\S]*?<div class="v-item-bottom">\s*<span>\s*([^<]*?)\s*<\/span>[\s\S]*?<div class="v-item-title">([^<]*)<\/div>/g;
    let m;
    while ((m = re.exec(text))) {
        const id = m[2];
        if (seen[id]) continue;
        const name = stripTags(m[4]);
        if (!name) continue;
        seen[id] = true;
        const block = m[0];
        let pic = "";
        const pre = /data-original="([^"]+)"/g;
        let pm;
        while ((pm = pre.exec(block))) {
            const p = unescapeHtml(pm[1]);
            if (p.indexOf("logo_placeholder") >= 0 || p.indexOf("vod_pc_static_dsdy") >= 0) continue;
            pic = p;
            break;
        }
        list.push({
            vod_id: id,
            vod_name: name,
            vod_pic: picUrl(pic),
            vod_remarks: stripTags(m[3])
        });
    }
    return list;
}

function parseSearch(html) {
    const list = [];
    const seen = {};
    const text = String(html || "");
    const re = /<a href="\/detail\/(\d+)\.html" class="search-result-item">[\s\S]*?<img[^>]+data-original="([^"]+)"[^>]*>/g;
    let m;
    while ((m = re.exec(text))) {
        const id = m[1];
        if (seen[id]) continue;
        seen[id] = true;
        const nm = m[0].match(/<img[^>]+alt="([^"]*)"/);
        list.push({
            vod_id: id,
            vod_name: nm ? stripTags(nm[1]) : "",
            vod_pic: picUrl(m[2]),
            vod_remarks: ""
        });
    }
    return list;
}

function isWatermark(name) {
    const s = String(name || "");
    for (let i = 0; i < s.length; i++) {
        const c = s.charCodeAt(i);
        if (c >= 0xD800 && c <= 0xDBFF && i + 1 < s.length) {
            const low = s.charCodeAt(i + 1);
            const code = (c - 0xD800) * 0x400 + (low - 0xDC00) + 0x10000;
            if (code >= 0x1D400 && code <= 0x1D7FF) return true;
            i++;
        }
    }
    return /[a-zA-Z0-9]{2,}\./.test(s);
}

const logic = {
    async init() {
    },

    async homeContent() {
        await resolvePicHost();
        let list = [];
        try {
            list = parseVideos(await get(HOST + "/")).slice(0, 30);
        } catch (e) {
        }
        return {class: CLASSES, list: list};
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg) {
        await resolvePicHost();
        const page = parseInt(pg, 10) || 1;
        let list = [];
        try {
            list = parseVideos(await get(HOST + "/channel/" + tid + ".html"));
        } catch (e) {
        }
        return {page: page, pagecount: 1, limit: list.length, total: list.length, list: list};
    },

    async searchContent(wd) {
        await resolvePicHost();
        let list = [];
        try {
            const home = await get(HOST + "/");
            const tm = String(home || "").match(/name="t"\s+value="([^"]+)"/);
            if (tm) {
                const url = HOST + "/search?k=" + encodeURIComponent(String(wd || "")) + "&t=" + encodeURIComponent(unescapeHtml(tm[1]));
                list = parseSearch(await get(url, HOST + "/"));
            }
        } catch (e) {
        }
        return {page: 1, pagecount: 1, limit: list.length, total: list.length, list: list};
    },

    async detailContent(ids) {
        await resolvePicHost();
        const raw = String(Array.isArray(ids) ? ids[0] : (ids || ""));
        const vm = raw.match(/(\d+)/);
        if (!vm) return {list: []};
        const vid = vm[1];
        let html = "";
        try {
            html = await get(HOST + "/detail/" + vid + ".html");
        } catch (e) {
            return {list: []};
        }
        html = String(html || "");
        let name = "";
        const dm = html.match(/class="detail-title[^"]*"[^>]*>([\s\S]*?)<\/div>/);
        if (dm) {
            const sre = /<strong[^>]*>([^<]{2,60})<\/strong>/g;
            let sm;
            while ((sm = sre.exec(dm[1]))) {
                const t = stripTags(sm[1]);
                if (t && !isWatermark(t)) {
                    name = t;
                    break;
                }
            }
        }
        if (!name) {
            const tm = html.match(/<title[^>]*>([\s\S]*?)<\/title>/);
            name = tm ? stripTags(tm[1]).replace(/[-_].*$/, "") : "";
        }
        let pic = "";
        const pm = html.match(/data-original="(\/vod1\/vod\/cover\/[^"]+)"/);
        if (pm) pic = picUrl(pm[1]);

        const info = {};
        const ire = /class="detail-info-row-side">([^<]*)<\/div>\s*<div class="detail-info-row-main">([\s\S]*?)<\/div>/g;
        let im;
        while ((im = ire.exec(html))) {
            const side = stripTags(im[1]).replace(/[：:]$/, "");
            const main = stripTags(im[2]);
            if (side === "导演" || side === "演员" || side === "首映" || side === "备注") info[side] = main;
        }

        const sources = [];
        const sre2 = /<span class="source-item-label">([^<]*)<\/span>/g;
        let sm2;
        while ((sm2 = sre2.exec(html))) sources.push(stripTags(sm2[1]));

        const playFrom = [];
        const playUrl = [];
        const box = html.match(/<div class="episode-list-box-main[^"]*"[^>]*>([\s\S]*?)<\/div>\s*<\/div>\s*<\/div>/);
        if (box) {
            const lists = [];
            const lre = /<div class="episode-list[^"]*"[^>]*>([\s\S]*?)<\/div>/g;
            let lm;
            while ((lm = lre.exec(box[1]))) lists.push(lm[1]);
            for (let i = 0; i < sources.length && i < lists.length; i++) {
                const eps = [];
                const ere = /href="(\/play\/[^"]+)"[^>]*class="episode-item"[^>]*>\s*<span>([^<]*)<\/span>/g;
                let em;
                while ((em = ere.exec(lists[i]))) {
                    const ep = stripTags(em[2]).replace(/[$#]/g, "");
                    eps.push((ep || "正片") + "$" + HOST + em[1]);
                }
                if (!eps.length) continue;
                playFrom.push(sources[i]);
                playUrl.push(eps.join("#"));
            }
        }
        if (!playUrl.length) return {list: []};
        return {
            list: [{
                vod_id: vid,
                vod_name: name,
                vod_pic: pic,
                vod_remarks: info["备注"] || "",
                vod_year: (info["首映"] || "").slice(0, 4),
                vod_director: info["导演"] || "",
                vod_actor: info["演员"] || "",
                vod_content: "",
                vod_play_from: playFrom.join("$$$"),
                vod_play_url: playUrl.join("$$$")
            }]
        };
    },

    async playerContent(flag, id) {
        const url = String(id || "").trim();
        const h = {"User-Agent": UA, "Referer": HOST + "/"};
        if (!url) return {parse: 0, url: "", header: h, playUrl: ""};
        if (/\.(m3u8|mp4)(\?|#|$)/i.test(url)) {
            return {parse: 0, url: url, header: h, playUrl: ""};
        }
        try {
            const html = await get(url, url);
            const m = String(html || "").match(/playSource\s*=\s*\{\s*src:\s*"([^"]+)"/);
            if (m && /^https?:\/\//i.test(m[1])) {
                return {parse: 0, url: unescapeHtml(m[1]), header: h, playUrl: ""};
            }
        } catch (e) {
        }
        return {parse: 1, url: url, header: h, playUrl: ""};
    }
};

export default dual(logic);
