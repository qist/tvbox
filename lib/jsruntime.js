import {http} from "./dual.js";
import {gbkTool} from "./gbk.js";

const GBK = gbkTool();

const HOST_PDFH = typeof pdfh === "function" ? pdfh : null;
const HOST_PDFA = typeof pdfa === "function" ? pdfa : null;

if (!String.prototype.strip) {
    String.prototype.strip = function () {
        return this.trim();
    };
}
if (!String.prototype.replaceAll) {
    String.prototype.replaceAll = function (a, b) {
        return this.split(a).join(b);
    };
}

function b64decode(src) {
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
            return new URL(rel, base).toString();
        } catch (e) {
        }
    }
    return String(base).replace(/\/$/, "") + "/" + rel.replace(/^\.\//, "");
}


function matchBrace(text, start) {
    let depth = 0;
    let quote = "";
    for (let i = start; i < text.length; i++) {
        const ch = text[i];
        if (quote) {
            if (ch === "\\") i++;
            else if (ch === quote) quote = "";
            continue;
        }
        if (ch === '"' || ch === "'" || ch === "`") {
            quote = ch;
            continue;
        }
        if (ch === "{") depth++;
        else if (ch === "}") {
            depth--;
            if (depth === 0) return i;
        }
    }
    return -1;
}

function asyncifyFunctions(body) {
    let text = body;
    for (let round = 0; round < 6; round++) {
        const asyncNames = [];
        const re = /function\s+([A-Za-z_$][\w$]*)\s*\(/g;
        let m;
        while ((m = re.exec(text))) {
            const brace = text.indexOf("{", m.index);
            if (brace < 0) continue;
            const end = matchBrace(text, brace);
            if (end < 0) continue;
            const inner = text.slice(brace, end + 1);
            if (inner.indexOf("await ") < 0) continue;
            const before = text.slice(Math.max(0, m.index - 8), m.index);
            if (!/async\s*$/.test(before)) {
                text = text.slice(0, m.index) + "async " + text.slice(m.index);
                re.lastIndex = m.index + 6;
            }
            asyncNames.push(m[1]);
        }
        if (!asyncNames.length) break;
        let changed = false;
        for (const name of asyncNames) {
            const callRe = new RegExp("(^|[^\\w$.])" + name + "\\s*\\(", "g");
            text = text.replace(callRe, (full, prefix, offset) => {
                const before = text.slice(Math.max(0, offset - 12), offset + prefix.length);
                if (/await\s+$/.test(before) || /function\s+$/.test(before)) return full;
                changed = true;
                return prefix + "await " + name + "(";
            });
        }
        if (!changed) break;
    }
    return text;
}

// 把 drpy 同步片段改造成 async：request/fetch/post 全部变 await。
function transform(code) {
    let body = String(code || "").replace(/^\s*js:/, "");
    body = body.replace(/\b(?:request|fetch|post)\s*\(/g, "__req(");
    body = body.replace(/__req\(/g, "await __req(");
    // request(x).match(...) -> (await request(x)).match(...)
    body = body.replace(/await __req\(([^()]*)\)\s*\./g, "(await __req($1)).");
    // JSON.parse(request(x)) already fine: JSON.parse(await request(x))
    return asyncifyFunctions(body);
}

export async function runSnippet(code, options) {
    const ctx = options || {};
    const g = globalThis;
    const saved = {
        input: g.input, HOST: g.HOST, MY_CATE: g.MY_CATE, MY_PAGE: g.MY_PAGE,
        MY_FL: g.MY_FL, MY_URL: g.MY_URL, VOD: g.VOD, VODS: g.VODS,
        LISTS: g.LISTS, TABS: g.TABS, setResult: g.setResult, setResult2: g.setResult2,
        pdfh: g.pdfh, pdfa: g.pdfa, pd: g.pd, log: g.log, print: g.print, html: g.html, rule: g.rule, cateObj: g.cateObj
    };
    g.input = ctx.input || "";
    g.HOST = ctx.host || "";
    g.MY_CATE = ctx.tid || "";
    g.MY_PAGE = parseInt(ctx.page, 10) || 1;
    g.MY_FL = ctx.extend || {};
    g.MY_URL = ctx.url || ctx.input || ctx.host || "";
    g.html = ctx.html || "";
    g.rule = ctx.rule || {};
    g.cateObj = {tid: ctx.tid || ctx.input || ""};
    g.VOD = {};
    g.VODS = [];
    g.LISTS = [];
    g.TABS = [];

    const normalize = (raw) => {
        const list = [];
        for (const item of raw || []) {
            if (!item) continue;
            const id = item.vod_id || item.url || item.id || "";
            const name = item.vod_name || item.title || item.name || "";
            if (!id || !name) continue;
            list.push({
                vod_id: String(id),
                vod_name: String(name),
                vod_pic: item.vod_pic || item.pic_url || item.pic || item.img || "",
                vod_remarks: item.vod_remarks || item.desc || item.remark || ""
            });
        }
        return list;
    };

    g.setResult = (data) => {
        g.__snippet_result = data || [];
    };
    g.setResult2 = (data) => {
        if (data && Array.isArray(data.list)) g.__snippet_result = data.list;
        else if (Array.isArray(data)) g.__snippet_result = data;
    };
    g.__snippet_result = null;

    const req = async (url, opts) => {
        let target = String(url || "");
        if (!target) return "";
        if (!/^https?:\/\//i.test(target)) target = joinUrl(ctx.host, target);
        const options2 = Object.assign({}, opts || {});
        if (options2.headers) options2.headers = Object.assign({}, ctx.headers || {}, options2.headers);
        else options2.headers = ctx.headers || {};
        if (options2.timeout) delete options2.timeout;
        let text = await http(target, options2);
        if (ctx.encoding && /gb/i.test(String(ctx.encoding))) {
            try {
                text = GBK.decode(text);
            } catch (e) {
            }
        }
        return text;
    };

    const pdfhSafe = (el, expr) => {
        try {
            return HOST_PDFH ? HOST_PDFH(el, expr) : "";
        } catch (e) {
            return "";
        }
    };
    const pdSafe = (el, expr, base) => {
        const value = pdfhSafe(el, expr);
        if (!value) return "";
        return /^https?:\/\//i.test(value) ? value : joinUrl(base || g.MY_URL, value);
    };

    const pdfaSafe = (el, expr) => {
        try {
            return HOST_PDFA ? HOST_PDFA(el, expr) : [];
        } catch (e) {
            return [];
        }
    };
    g.__req = req;
    g.pd = pdSafe;
    g.jsp = {pdfh: pdfhSafe, pdfa: pdfaSafe, pd: pdSafe};
    g.base64Decode = b64decode;
    g.unescape = (s) => {
        try {
            return decodeURIComponent(String(s));
        } catch (e) {
            return String(s);
        }
    };
    g.urlencode = (s) => encodeURIComponent(String(s || ""));
    g.encodeUrl = g.urlencode;
    g.stringify = (o) => JSON.stringify(o);
    g.urljoin = (a, b) => joinUrl(a, b);
    g.urljoin2 = g.urljoin;
    g.getHome = (u) => originOf(u);
    g.log = (s) => console.log("[rulejs] " + s);
    g.print = g.log;

    try {
        const body = transform(code);
        const fn = new Function(`return (async () => {\n${body}\n})()`);
        await fn();
        const result = g.__snippet_result || (Array.isArray(g.VODS) && g.VODS.length ? g.VODS : null);
        return {
            raw: result,
            list: normalize(result),
            vod: g.VOD && typeof g.VOD === "object" ? g.VOD : null,
            lists: g.LISTS || [],
            tabs: g.TABS || [],
            input: g.input
        };
    } finally {
        for (const key in saved) {
            if (saved[key] === undefined) delete g[key];
            else g[key] = saved[key];
        }
        delete g.__req;
        delete g.__snippet_result;
        // pdfh/pdfa/pd 是宿主注入的，不能留我们的包装
        delete g.jsp;
        delete g.base64Decode;
        delete g.unescape;
        delete g.urlencode;
        delete g.encodeUrl;
        delete g.stringify;
        delete g.urljoin;
        delete g.urljoin2;
        delete g.getHome;
        delete g.log;
        delete g.print;
    }
}
