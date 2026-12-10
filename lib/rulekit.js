import {dual, http, DEFAULT_UA} from "./dual.js";
import {runSnippet} from "./jsruntime.js";
import {gbkTool} from "./gbk.js";
import tpl from "./模板.js";

const GBK = gbkTool();

function md5(input) {
    function cmn(q, a, b, x, s, t) {
        a = (a + q + x + t) | 0;
        return (((a << s) | (a >>> (32 - s))) + b) | 0;
    }
    const ff = (a, b, c, d, x, s, t) => cmn((b & c) | (~b & d), a, b, x, s, t);
    const gg = (a, b, c, d, x, s, t) => cmn((b & d) | (c & ~d), a, b, x, s, t);
    const hh = (a, b, c, d, x, s, t) => cmn(b ^ c ^ d, a, b, x, s, t);
    const ii = (a, b, c, d, x, s, t) => cmn(c ^ (b | ~d), a, b, x, s, t);
    const utf8 = unescape(encodeURIComponent(String(input)));
    const n = utf8.length;
    const words = [];
    for (let i = 0; i < n; i++) words[i >> 2] = (words[i >> 2] || 0) | (utf8.charCodeAt(i) << ((i % 4) * 8));
    words[n >> 2] = (words[n >> 2] || 0) | (0x80 << ((n % 4) * 8));
    const size = (((n + 8) >> 6) + 1) * 16;
    for (let i = 0; i < size; i++) words[i] = words[i] || 0;
    words[size - 2] = (n * 8) >>> 0;
    words[size - 1] = Math.floor(n / 0x20000000);
    let a = 1732584193, b = -271733879, c = -1732584194, d = 271733878;
    for (let i = 0; i < words.length; i += 16) {
        const oa = a, ob = b, oc = c, od = d;
        a = ff(a, b, c, d, words[i], 7, -680876936); d = ff(d, a, b, c, words[i + 1], 12, -389564586);
        c = ff(c, d, a, b, words[i + 2], 17, 606105819); b = ff(b, c, d, a, words[i + 3], 22, -1044525330);
        a = ff(a, b, c, d, words[i + 4], 7, -176418897); d = ff(d, a, b, c, words[i + 5], 12, 1200080426);
        c = ff(c, d, a, b, words[i + 6], 17, -1473231341); b = ff(b, c, d, a, words[i + 7], 22, -45705983);
        a = ff(a, b, c, d, words[i + 8], 7, 1770035416); d = ff(d, a, b, c, words[i + 9], 12, -1958414417);
        c = ff(c, d, a, b, words[i + 10], 17, -42063); b = ff(b, c, d, a, words[i + 11], 22, -1990404162);
        a = ff(a, b, c, d, words[i + 12], 7, 1804603682); d = ff(d, a, b, c, words[i + 13], 12, -40341101);
        c = ff(c, d, a, b, words[i + 14], 17, -1502002290); b = ff(b, c, d, a, words[i + 15], 22, 1236535329);
        a = gg(a, b, c, d, words[i + 1], 5, -165796510); d = gg(d, a, b, c, words[i + 6], 9, -1069501632);
        c = gg(c, d, a, b, words[i + 11], 14, 643717713); b = gg(b, c, d, a, words[i], 20, -373897302);
        a = gg(a, b, c, d, words[i + 5], 5, -701558691); d = gg(d, a, b, c, words[i + 10], 9, 38016083);
        c = gg(c, d, a, b, words[i + 15], 14, -660478335); b = gg(b, c, d, a, words[i + 4], 20, -405537848);
        a = gg(a, b, c, d, words[i + 9], 5, 568446438); d = gg(d, a, b, c, words[i + 14], 9, -1019803690);
        c = gg(c, d, a, b, words[i + 3], 14, -187363961); b = gg(b, c, d, a, words[i + 8], 20, 1163531501);
        a = gg(a, b, c, d, words[i + 13], 5, -1444681467); d = gg(d, a, b, c, words[i + 2], 9, -51403784);
        c = gg(c, d, a, b, words[i + 7], 14, 1735328473); b = gg(b, c, d, a, words[i + 12], 20, -1926607734);
        a = hh(a, b, c, d, words[i + 5], 4, -378558); d = hh(d, a, b, c, words[i + 8], 11, -2022574463);
        c = hh(c, d, a, b, words[i + 11], 16, 1839030562); b = hh(b, c, d, a, words[i + 14], 23, -35309556);
        a = hh(a, b, c, d, words[i + 1], 4, -1530992060); d = hh(d, a, b, c, words[i + 4], 11, 1272893353);
        c = hh(c, d, a, b, words[i + 7], 16, -155497632); b = hh(b, c, d, a, words[i + 10], 23, -1094730640);
        a = hh(a, b, c, d, words[i + 13], 4, 681279174); d = hh(d, a, b, c, words[i], 11, -358537222);
        c = hh(c, d, a, b, words[i + 3], 16, -722521979); b = hh(b, c, d, a, words[i + 6], 23, 76029189);
        a = hh(a, b, c, d, words[i + 9], 4, -640364487); d = hh(d, a, b, c, words[i + 12], 11, -421815835);
        c = hh(c, d, a, b, words[i + 15], 16, 530742520); b = hh(b, c, d, a, words[i + 2], 23, -995338651);
        a = ii(a, b, c, d, words[i], 6, -198630844); d = ii(d, a, b, c, words[i + 7], 10, 1126891415);
        c = ii(c, d, a, b, words[i + 14], 15, -1416354905); b = ii(b, c, d, a, words[i + 5], 21, -57434055);
        a = ii(a, b, c, d, words[i + 12], 6, 1700485571); d = ii(d, a, b, c, words[i + 3], 10, -1894986606);
        c = ii(c, d, a, b, words[i + 10], 15, -1051523); b = ii(b, c, d, a, words[i + 1], 21, -2054922799);
        a = ii(a, b, c, d, words[i + 8], 6, 1873313359); d = ii(d, a, b, c, words[i + 15], 10, -30611744);
        c = ii(c, d, a, b, words[i + 6], 15, -1560198380); b = ii(b, c, d, a, words[i + 13], 21, 1309151649);
        a = ii(a, b, c, d, words[i + 4], 6, -145523070); d = ii(d, a, b, c, words[i + 11], 10, -1120210379);
        c = ii(c, d, a, b, words[i + 2], 15, 718787259); b = ii(b, c, d, a, words[i + 9], 21, -343485551);
        a = (a + oa) | 0; b = (b + ob) | 0; c = (c + oc) | 0; d = (d + od) | 0;
    }
    const hex = (num) => {
        let out = "";
        for (let i = 0; i < 4; i++) out += ("0" + ((num >> (i * 8)) & 255).toString(16)).slice(-2);
        return out;
    };
    return hex(a) + hex(b) + hex(c) + hex(d);
}

const MOBILE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1";
if (typeof globalThis.MOBILE_UA === "undefined") globalThis.MOBILE_UA = MOBILE_UA;
if (typeof globalThis.PC_UA === "undefined") globalThis.PC_UA = DEFAULT_UA;
if (typeof globalThis.md5 === "undefined") globalThis.md5 = md5;

export const muban = tpl.muban;

// drpy 的 $js.toString(fn) 只是取函数源码，这里保持同样行为。
export const $js = {
    toString(fn) {
        return String(fn);
    }
};

function uaOf(value) {
    if (value === "MOBILE_UA") return MOBILE_UA;
    if (value === "PC_UA") return DEFAULT_UA;
    return value;
}

function headersOf(rule) {
    const headers = {};
    const src = rule.headers || {};
    for (const key in src) headers[key] = uaOf(src[key]);
    if (!headers["User-Agent"]) headers["User-Agent"] = DEFAULT_UA;
    return headers;
}

function originOf(url) {
    const m = String(url || "").match(/^(https?:\/\/[^/]+)/i);
    return m ? m[1] : "";
}

function joinUrl(base, rel) {
    if (rel === undefined || rel === null) return "";
    rel = String(rel).trim();
    if (!rel) return "";
    if (/^https?:\/\//i.test(rel)) return rel;
    if (rel.indexOf("//") === 0) return "https:" + rel;
    if (rel.indexOf("/") === 0) return originOf(base) + rel;
    if (typeof URL === "function") {
        try {
            return new URL(rel, base.indexOf("/") > 8 ? base : base + "/").toString();
        } catch (e) {
        }
    }
    return String(base).replace(/\/$/, "") + "/" + rel.replace(/^\.\//, "");
}

function clean(text) {
    return String(text === undefined || text === null ? "" : text)
        .replace(/<[^>]+>/g, "")
        .replace(/&nbsp;/g, " ")
        .replace(/&amp;/g, "&")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/&quot;/g, '"')
        .replace(/&#39;/g, "'")
        .replace(/\s+/g, " ")
        .trim();
}

function isJs(value) {
    return typeof value === "function" || (typeof value === "string" && /^\s*(js:|\$js)/.test(value));
}

function pick(el, expr) {
    if (!expr || expr === "*" || isJs(expr)) return "";
    try {
        const val = pdfh(el, expr);
        return clean(val);
    } catch (e) {
        return "";
    }
}

function all(html, expr) {
    if (!expr || expr === "*" || isJs(expr)) return [];
    try {
        return pdfa(html, expr) || [];
    } catch (e) {
        return [];
    }
}

function multiPick(el, expr) {
    if (!expr || isJs(expr)) return "";
    const parts = String(expr).split(";");
    for (const part of parts) {
        const value = pick(el, part);
        if (value) return value;
    }
    return "";
}

function filterText(rule, extend) {
    let text = String(rule.filter_url || "");
    text = text.replace(/{{fl\.([a-zA-Z0-9_]+)(?:\s+or\s+["']([^"']*)["'])?}}/g, (m, key, def) => {
        let value = extend && extend[key] !== undefined && extend[key] !== null ? String(extend[key]) : "";
        if (!value && def !== undefined) value = def;
        return value;
    });
    return text;
}

function defaultsOf(rule, tid) {
    const def = rule.filter_def && rule.filter_def[tid];
    return def && typeof def === "object" ? def : {};
}

function categoryUrl(rule, host, tid, pg, extend) {
    let url = String(rule.url || "");
    if (url.indexOf("fyclass") >= 0 || url.indexOf("fyfilter") >= 0) {
        const merged = Object.assign({}, defaultsOf(rule, tid), extend || {});
        const extra = filterText(rule, merged);
        url = url.replace(/fyclassfyfilter/g, tid + extra);
        url = url.replace(/fyfilter/g, extra);
        url = url.replace(/fyclass/g, tid);
    }
    url = url.replace(/fypage/g, pg);
    const joined = joinUrl(host, url);
    return joined.replace(/([^:])\/{2,}/g, "$1/");
}

function searchUrl(rule, host, wd, pg) {
    let url = String(rule.searchUrl || "");
    if (!url) return "";
    url = url.replace(/\*\*/g, encodeURIComponent(wd));
    url = url.replace(/fypage/g, pg);
    return joinUrl(host, url);
}

function parseJsonList(text, spec) {
    const parts = spec.substring(5).split(";");
    const path = parts.shift().trim();
    let data;
    try {
        data = JSON.parse(text);
    } catch (e) {
        return [];
    }
    let rows = data;
    if (path) {
        for (const key of path.split(".")) {
            if (rows === null || rows === undefined) break;
            rows = rows[key];
        }
    }
    if (!Array.isArray(rows)) return [];
    const list = [];
    for (const row of rows) {
        if (!row || typeof row !== "object") continue;
        const name = clean(row[parts[0]]);
        const pic = parts[1] ? String(row[parts[1]] || "") : "";
        const remark = parts[2] ? clean(row[parts[2]]) : "";
        const id = parts[3] ? row[parts[3]] : "";
        if (!name || id === undefined || id === null || id === "") continue;
        list.push({vod_id: String(id), vod_name: name, vod_pic: pic, vod_remarks: remark});
    }
    return list;
}

async function parseList(rule, host, html, spec, ctx) {
    if (isJs(spec)) {
        try {
            const data = await runSnippet(spec, Object.assign({host: host, headers: headersOf(rule), rule: rule, encoding: rule.编码 || rule.搜索编码}, ctx || {}));
            return data.list;
        } catch (e) {
            return [];
        }
    }
    if (!spec || spec === "*") return [];
    spec = String(spec).trim();
    if (spec.indexOf("json:") === 0) return parseJsonList(html, spec);
    const parts = spec.split(";");
    const parent = parts.shift();
    const titleExp = parts[0] || "a&&Text";
    const picExp = parts[1] || "";
    const remarkExp = parts[2] || "";
    const urlExp = parts[3] || "a&&href";
    const contentExp = parts[4] || "";
    const list = [];
    const seen = {};
    for (const item of all(html, parent)) {
        const title = pick(item, titleExp);
        if (!title) continue;
        let url = pick(item, urlExp);
        if (!url && urlExp === "*") url = "";
        if (!url) url = pick(item, "body&&href") || pick(item, "a&&href");
        if (!url) continue;
        url = joinUrl(host, url);
        if (seen[url]) continue;
        seen[url] = true;
        list.push({
            vod_id: url,
            vod_name: title,
            vod_pic: joinUrl(host, pick(item, picExp)),
            vod_remarks: pick(item, remarkExp),
            vod_content: pick(item, contentExp)
        });
    }
    return list;
}

async function classList(rule, host, html, ctx) {
    if (isJs(rule.class_parse)) {
        try {
            const data = await runSnippet(rule.class_parse, Object.assign({host: host, headers: headersOf(rule), rule: rule, encoding: rule.编码 || rule.搜索编码}, ctx || {}));
            const rows = data.raw || [];
            return rows.map(it => ({type_id: String(it.type_id || it.vod_id || it.id || ""), type_name: it.type_name || it.vod_name || it.name || ""}))
                .filter(it => it.type_id && it.type_name);
        } catch (e) {
            return [];
        }
    }
    const out = [];
    const seen = {};
    if (rule.class_parse && !isJs(rule.class_parse)) {
        const parts = String(rule.class_parse).split(";");
        const parent = parts[0];
        const titleExp = parts[1] || "a&&Text";
        const urlExp = parts[2] || "a&&href";
        const idExp = parts[3] || "";
        for (const item of all(html, parent)) {
            const name = pick(item, titleExp);
            let href = pick(item, urlExp);
            if (!name || !href) continue;
            let id = href;
            if (idExp) {
                try {
                    const m = href.match(new RegExp(idExp));
                    if (m) id = m[1] || href;
                } catch (e) {
                }
            }
            if (seen[id]) continue;
            seen[id] = true;
            out.push({type_id: id, type_name: name});
        }
    }
    if (!out.length && rule.class_name) {
        const names = String(rule.class_name).split("&");
        const ids = String(rule.class_url || "").split("&");
        for (let i = 0; i < names.length; i++) {
            const id = ids[i] !== undefined ? ids[i] : names[i];
            if (seen[id]) continue;
            seen[id] = true;
            out.push({type_id: id, type_name: names[i]});
        }
    }
    if (rule.cate_exclude) {
        try {
            const re = new RegExp(rule.cate_exclude);
            return out.filter(it => !re.test(it.type_name));
        } catch (e) {
        }
    }
    return out;
}

function detailUrl(rule, host, raw) {
    if (rule.detailUrl && !isJs(rule.detailUrl)) {
        return joinUrl(host, String(rule.detailUrl).replace(/fyid/g, raw));
    }
    if (/^https?:\/\//i.test(raw) || raw.indexOf("/") === 0) return joinUrl(host, raw);
    return joinUrl(host, raw);
}

function tabsOf(html, detail) {
    const tabs = [];
    if (!detail.tabs || isJs(detail.tabs)) return tabs;
    for (const item of all(html, detail.tabs)) {
        const name = pick(item, detail.tab_text || "body&&Text") || pick(item, "a&&Text") || pick(item, "Text");
        if (name) tabs.push(name);
    }
    return tabs;
}

function groupsOf(html, base, detail, tabs) {
    const groups = [];
    if (!detail.lists || isJs(detail.lists)) return groups;
    const count = Math.max(tabs.length, 1);
    for (let i = 0; i < count; i++) {
        const selector = String(detail.lists).replace(/#id/g, i);
        const items = all(html, selector);
        const episodes = [];
        for (const item of items) {
            let name = pick(item, detail.list_text || "body&&Text") || pick(item, "a&&Text") || pick(item, "Text");
            let href = pick(item, detail.list_url || "a&&href") || pick(item, "body&&href") || pick(item, "a&&href");
            if (!href) continue;
            episodes.push((name || ("第" + (episodes.length + 1) + "集")) + "$" + joinUrl(base, href));
        }
        if (episodes.length) {
            groups.push({from: tabs[i] || ("线路" + (i + 1)), urls: episodes.join("#")});
        }
    }
    return groups;
}

function guessGroups(html, base) {
    const episodes = [];
    const seen = {};
    const re = /<a[^>]+href="([^"]*(?:\/play\/|\/vod\/play\/|player)[^"]*)"[^>]*>([^<]*)<\/a>/gi;
    let m;
    while ((m = re.exec(html))) {
        const href = joinUrl(base, m[1]);
        if (seen[href]) continue;
        seen[href] = true;
        episodes.push(clean(m[2] || ("第" + (episodes.length + 1) + "集")) + "$" + href);
    }
    return episodes.length ? [{from: "在线播放", urls: episodes.join("#")}] : [];
}

function base64Decode(src) {
    const table = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    const s = String(src || "").replace(/[^A-Za-z0-9+/=]/g, "").replace(/=+$/, "");
    let out = "";
    for (let i = 0; i < s.length; i += 4) {
        const c2 = s.charAt(i + 1) ? table.indexOf(s.charAt(i + 1)) : -1;
        const c3 = s.charAt(i + 2) ? table.indexOf(s.charAt(i + 2)) : -1;
        const c4 = s.charAt(i + 3) ? table.indexOf(s.charAt(i + 3)) : -1;
        const n = (table.indexOf(s.charAt(i)) << 18) | (c2 << 12) | ((c3 & 63) << 6) | (c4 & 63);
        out += String.fromCharCode((n >> 16) & 255);
        if (c3 >= 0) out += String.fromCharCode((n >> 8) & 255);
        if (c4 >= 0) out += String.fromCharCode(n & 255);
    }
    return out;
}

function percentDecode(src) {
    return String(src || "")
        .replace(/%u([0-9a-fA-F]{4})/g, (m, h) => String.fromCharCode(parseInt(h, 16)))
        .replace(/%([0-9a-fA-F]{2})/g, (m, h) => String.fromCharCode(parseInt(h, 16)));
}

function mediaUrl(raw) {
    let url = String(raw || "").trim();
    if (!url) return "";
    if (url.indexOf("//") === 0) url = "https:" + url;
    return url;
}

function isMedia(url) {
    return /\.(m3u8|mp4|flv|mp3|m4a|wma|ts)(\?|#|$)/i.test(url);
}

function extractMedia(html, page) {
    let m = String(html).match(/player_aaaa\s*=\s*(\{[\s\S]*?\})\s*[;<]/);
    if (!m) m = String(html).match(/r\s+player_.*?=\s*(\{[\s\S]*?\})\s*</);
    if (m) {
        try {
            const data = JSON.parse(m[1]);
            let url = data.url || "";
            if (data.encrypt == 1) url = percentDecode(url);
            if (data.encrypt == 2) url = percentDecode(base64Decode(url));
            url = mediaUrl(url);
            url = joinUrl(page, url);
            if (url && isMedia(url)) return url;
        } catch (e) {
        }
    }
    const source = String(html).match(/<source[^>]+src="([^"]+)"/i);
    if (source) return joinUrl(page, source[1]);
    const direct = String(html).match(/https?:\/\/[^"'\s<>]+\.(?:m3u8|mp4|flv|mp3|m4a)[^"'\s<>]*/i);
    if (direct) return direct[0];
    return "";
}

function emptyPage(page, count) {
    return {page: page, pagecount: page, limit: count || 0, total: count || 0, list: []};
}

export function makeRule(source) {
    if (typeof pdfh !== "function" || typeof pdfa !== "function") {
        throw new Error("rulekit requires pdfh/pdfa");
    }
    const base = Object.assign({}, source && source.模板 ? (muban[source.模板] || {}) : {}, source || {});
    if (source && source.二级 && typeof source.二级 === "object" && base.二级 && typeof base.二级 === "object" && base.二级 !== source.二级) {
        base.二级 = Object.assign({}, base.二级, source.二级);
    }
    const host = String(base.host || "").replace(/\/$/, "");
    const headers = headersOf(base);
    const pageSize = parseInt(base.limit, 10) || 24;

    async function get(url) {
        let text = await http(url, {headers: headers});
        if (base.编码 && /gb/i.test(String(base.编码))) {
            try {
                text = GBK.decode(text);
            } catch (e) {
            }
        }
        return text;
    }

    const logic = {
        async init() {
        },

        async homeContent() {
            const home = joinUrl(host, base.homeUrl || base.host || "");
            let html = "";
            try {
                html = await get(home);
            } catch (e) {
            }
            const classes = await classList(base, host, html, {input: home});
            let list = [];
            if (base.推荐 && base.推荐 !== "*" && !isJs(base.推荐)) {
                try {
                    list = await parseList(base, host, html, base.推荐, {input: home});
                } catch (e) {
                }
            }
            const data = {class: classes, list: list};
            if (base.filterable && base.filter) data.filters = base.filter;
            return data;
        },

        async homeVideoContent() {
            return {list: []};
        },

        async categoryContent(tid, pg, filter, extend) {
            const page = parseInt(pg, 10) || 1;
            const url = categoryUrl(base, host, tid, page, extend || {});
            let html = "";
            try {
                html = await get(url);
            } catch (e) {
            }
            const list = await parseList(base, host, html, base.一级 || base.推荐, {input: url, tid: tid, page: page, extend: extend});
            const data = emptyPage(page, list.length);
            data.list = list;
            data.pagecount = list.length ? page + 1 : page;
            return data;
        },

        async searchContent(wd, quick, pg) {
            const page = parseInt(pg, 10) || 1;
            const url = searchUrl(base, host, wd, page);
            if (!url) return emptyPage(1, 0);
            let html = "";
            try {
                html = await get(url);
            } catch (e) {
            }
            if (base.搜索 === "*") return emptyPage(1, 0);
            const spec = base.搜索 && !isJs(base.搜索) ? base.搜索 : base.一级;
            const list = await parseList(base, host, html, spec, {input: url, page: page});
            const data = emptyPage(page, list.length);
            data.list = list;
            data.pagecount = list.length ? page + 1 : page;
            return data;
        },

        async detailContent(ids) {
            const raw = String(Array.isArray(ids) ? ids[0] : ids);
            const url = detailUrl(base, host, raw);
            let html = "";
            try {
                html = await get(url);
            } catch (e) {
            }
            const detail = base.二级 && typeof base.二级 === "object" ? base.二级 : {};
            let snippet = null;
            if (isJs(base.二级)) {
                try {
                    snippet = await runSnippet(base.二级, {input: url, host: host, headers: headers, url: url, rule: base, encoding: base.编码 || base.搜索编码});
                } catch (e) {
                    snippet = null;
                }
            }
            const svod = snippet && snippet.vod ? snippet.vod : {};
            const title = svod.vod_name || multiPick(html, detail.title) || "";
            const pic = joinUrl(url, svod.vod_pic || multiPick(html, detail.img));
            const desc = multiPick(html, detail.desc);
            const content = svod.vod_content || multiPick(html, detail.content);
            let tabs = tabsOf(html, detail);
            let groups = groupsOf(html, url, detail, tabs);
            if (isJs(detail.tabs) || isJs(detail.lists)) {
                try {
                    const data = await runSnippet(isJs(detail.lists) ? detail.lists : detail.tabs, {input: url, html: html, host: host, headers: headers, url: url, rule: base, encoding: base.编码 || base.搜索编码});
                    if (isJs(detail.tabs) && data.tabs && data.tabs.length) tabs = data.tabs;
                    if (isJs(detail.lists) && data.lists && data.lists.length) {
                        groups = data.lists.filter(it => it && it.length).map((urls, i) => ({from: tabs[i] || ("线路" + (i + 1)), urls: urls.join("#")}));
                    }
                } catch (e) {
                }
            }
            if (!groups.length) groups = guessGroups(html, url);
            let playFrom = svod.vod_play_from || groups.map(it => it.from).join("$$$");
            let playUrl = svod.vod_play_url || groups.map(it => it.urls).join("$$$");
            if (!playUrl) {
                playFrom = "在线播放";
                playUrl = "正片$" + url;
            }
            const vod = {
                vod_id: raw,
                vod_name: title,
                vod_pic: pic,
                type_name: "",
                vod_year: "",
                vod_area: "",
                vod_actor: "",
                vod_director: "",
                vod_content: content || desc,
                vod_remarks: "",
                vod_play_from: playFrom,
                vod_play_url: playUrl
            };
            return {list: [vod]};
        },

        async playerContent(flag, id) {
            let url = mediaUrl(id);
            if (!url) return {parse: 0, jx: 0, url: ""};
            if (isMedia(url)) return {parse: 0, jx: 0, url: url};
            const page = joinUrl(host, url);
            if (isJs(base.lazy)) {
                try {
                    const data = await runSnippet(base.lazy, {input: page, host: host, headers: headers, url: page, rule: base, encoding: base.编码 || base.搜索编码});
                    const out = data.input;
                    if (out && typeof out === "object" && out.url) {
                        let u = String(out.url);
                        if (!/^https?:\/\//i.test(u)) u = joinUrl(page, u);
                        return {parse: out.parse || 0, jx: out.jx || 0, url: u, header: out.header};
                    }
                    if (typeof out === "string" && out !== page && (isMedia(out) || /^https?:\/\//i.test(out))) {
                        return {parse: 0, jx: 0, url: out};
                    }
                } catch (e) {
                }
            }
            let html = "";
            try {
                html = await get(page);
            } catch (e) {
            }
            const media = extractMedia(html, page);
            if (media) return {parse: 0, jx: 0, url: media};
            return {parse: 0, jx: 1, url: page};
        }
    };

    return dual(logic);
}
