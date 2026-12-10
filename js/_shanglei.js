import {dual, http, isLegacy} from "../lib/dual.js";
import {gbkTool} from "../lib/gbk.js";

// 闪雷系 CMS（新闪雷 / 闪雷）共用解析。
// 规则里旧的 /jdl/、/www/ 路径已失效，真实入口是站点根目录下的 List.asp / movie.asp。

const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36 Edg/136.0.0.0";
const CLIENT_IP = "121.16.47.94";

// 站点是 GBK；5.9.3 按请求头 Content-Type 的 charset 解码响应，必须显式声明。
const GBK = gbkTool();
const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

function b64ToBytes(str) {
    const s = String(str || "").replace(/[^A-Za-z0-9+/=]/g, "");
    const out = [];
    for (let i = 0; i < s.length; i += 4) {
        const c1 = B64.indexOf(s.charAt(i));
        const c2 = B64.indexOf(s.charAt(i + 1));
        const c3 = B64.indexOf(s.charAt(i + 2));
        const c4 = B64.indexOf(s.charAt(i + 3));
        if (c1 < 0 || c2 < 0) break;
        out.push(((c1 << 2) | (c2 >> 4)) & 255);
        if (c3 >= 0) out.push((((c2 & 15) << 4) | (c3 >> 2)) & 255);
        if (c4 >= 0) out.push((((c3 & 3) << 6) | c4) & 255);
    }
    return out;
}

function decodeGbk(base64) {
    return GBK.decodeBytes(b64ToBytes(base64));
}

// 5.9.3 的 net.req 默认按 UTF-8 解响应；buffer=2 取 base64 原文后手动按 GBK 解。
async function getHtml(url, cfg) {
    if (isLegacy()) {
        return http(url, {headers: reqHeaders(cfg)});
    }
    return decodeGbk(await http(url, {headers: reqHeaders(cfg), buffer: 2}));
}

function reqHeaders(cfg) {
    return {
        "User-Agent": UA,
        "Content-Type": "text/html; charset=gb2312",
        "Referer": cfg.host + cfg.base + "/"
    };
}

function strip(s) {
    return String(s == null ? "" : s)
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

function absUrl(host, base, p) {
    if (!p) return "";
    p = p.trim();
    if (/^https?:\/\//i.test(p)) return p;
    if (p.indexOf("//") === 0) return "http:" + p;
    if (p.charAt(0) === "/") return host + p;
    if (p.indexOf("../") === 0) return host + "/" + p.slice(3);
    if (p.indexOf("./") === 0) return host + base + "/" + p.slice(2);
    return host + base + "/" + p;
}

function listUrl(cfg, tid, pg, wd) {
    return cfg.host + cfg.base + "/List.asp?classid=" + tid + "&searchword=" + encodeURIComponent(wd || "") + "&page=" + pg;
}

function detailUrl(cfg, id) {
    return cfg.host + cfg.base + "/movie.asp?ClassID=" + id;
}

function parseList(html, cfg) {
    const items = [];
    const seen = {};
    const blocks = [];
    let m;
    const dl = /<DL>([\s\S]*?)<\/DL>/gi;
    while ((m = dl.exec(html))) blocks.push(m[1]);
    if (!blocks.length) {
        const li = /<li[^>]*>([\s\S]*?)<\/li>/gi;
        while ((m = li.exec(html))) {
            if (/movie\.asp\?classid=/i.test(m[1])) blocks.push(m[1]);
        }
    }

    for (const block of blocks) {
        const idm = block.match(/movie\.asp\?ClassID=(\d+)/i);
        if (!idm) continue;
        const id = idm[1];
        if (seen[id]) continue;

        let title = "";
        const h4 = block.match(/classid="?h4"?[^>]*>[\s\S]*?<a[^>]*>([^<]+)<\/a>/i);
        if (h4) title = strip(h4[1]);
        if (!title) {
            const t = block.match(/title="([^"]+)"/i);
            if (t) title = strip(t[1]);
        }
        title = title.replace(/\s*在线观看\s*$/, "").trim();
        if (!title) continue;

        const im = block.match(/<img[^>]+src="([^"]+)"/i);
        let remark = "";
        const sr = /<span[^>]*>([^<]*)<\/span>/gi;
        let sm;
        while ((sm = sr.exec(block))) {
            const t = strip(sm[1]);
            if (t) remark = t;
        }
        if (!remark) {
            const rr = block.match(/(至\d+集|全\d+集|全集|完结|更新[^<]*)/);
            if (rr) remark = rr[1];
        }

        seen[id] = true;
        items.push({
            vod_id: id,
            vod_name: title,
            vod_pic: absUrl(cfg.host, cfg.base, im ? im[1] : ""),
            vod_remarks: remark
        });
    }
    return items;
}

function parseDetail(html, cfg, id) {
    let title = "";
    let m = html.match(/classid="?h4"?[^>]*>([^<]+)</i);
    if (m) title = strip(m[1]);
    if (!title) {
        m = html.match(/font-size:25px[^>]*>\s*<b>([^<]+)<\/b>/i);
        if (m) title = strip(m[1]);
    }
    if (!title) {
        m = html.match(/<title>([^<]*)<\/title>/i);
        if (m) title = strip(m[1]);
    }

    let im = html.match(/class=intro[^>]*>[\s\S]{0,1200}?<img[^>]+src="([^"]+)"/i);
    if (!im) {
        const ti = html.indexOf("font-size:25px");
        if (ti >= 0) {
            const before = html.slice(Math.max(0, ti - 1500), ti);
            im = before.match(/<img[^>]+src="([^"]+)"/i);
        }
    }
    if (!im) im = html.match(/<img[^>]+src="([^"]*movjpg[^"]*)"/i);
    const actor = (html.match(/主\s*演[：:]\s*([^<\r\n]+)/i) || [])[1] || "";
    const type = (html.match(/类\s*型[：:]\s*([^<\r\n]+)/i) || [])[1] || "";
    const area = (html.match(/(?:拍摄地\s*区|地\s*区)[：:]\s*([^<\r\n]+)/i) || [])[1] || "";
    const year = (html.match(/(?:年\s*代|发\s*行)[：:]\s*(\d{4})/i) || [])[1] || "";

    let content = "";
    m = html.match(/剧情介绍<\/H4><\/DIV>\s*<DIV class=textnr>\s*<DIV class=cont>\s*<P>([\s\S]*?)<\/P>/i);
    if (m) content = strip(m[1]);
    if (!content) {
        m = html.match(/《剧情介绍》[：:]?<\/font><\/b><\/p>\s*([\s\S]*?)<\/div>/i);
        if (m) content = strip(m[1]);
    }
    if (!content) {
        const i = html.indexOf("剧情介绍");
        if (i >= 0) content = strip(html.slice(i, i + 3000).replace(/^剧情介绍[：:]?/, ""));
    }

    const episodes = [];
    const seen = {};
    const er = /senfe\(this,\s*document\.xx\.aa,\s*(\d+),\s*(\d+),\s*"([^"]*)"\)[^>]*>([^<]*)</gi;
    let em;
    while ((em = er.exec(html))) {
        const classId = em[1];
        const movNo = em[2];
        const name = strip(em[4]) || ("第" + movNo + "集");
        const key = classId + "_" + movNo;
        if (seen[key]) continue;
        seen[key] = true;
        const play = cfg.host + "/PlayMov.asp?ClassId=" + classId + "&video=2&exe=0&down=0&movNo=" + movNo + "&vgver=undefined&ClientIP=" + CLIENT_IP;
        episodes.push(name + "$" + play);
    }

    return {
        vod_id: id,
        vod_name: title,
        vod_pic: absUrl(cfg.host, cfg.base, im ? im[1] : ""),
        type_name: strip(type),
        vod_year: year,
        vod_area: strip(area),
        vod_actor: strip(actor),
        vod_content: content,
        vod_remarks: "",
        vod_play_from: episodes.length ? cfg.name : "",
        vod_play_url: episodes.join("#")
    };
}

export function makeShanLei(cfg) {
    return dual({
        async init() {
        },

        async homeContent() {
            const html = await getHtml(listUrl(cfg, cfg.homeClass, 1, ""), cfg);
            return {
                class: cfg.classes,
                list: parseList(html, cfg)
            };
        },

        async homeVideoContent() {
            return {list: []};
        },

        async categoryContent(tid, pg) {
            const page = parseInt(pg, 10) || 1;
            const html = await getHtml(listUrl(cfg, tid, page, ""), cfg);
            return {
                page: page,
                pagecount: page + 1,
                limit: 14,
                total: 0,
                list: parseList(html, cfg)
            };
        },

        async searchContent(wd, quick, pg) {
            const page = parseInt(pg, 10) || 1;
            const html = await getHtml(listUrl(cfg, "30", page, wd), cfg);
            return {
                page: page,
                pagecount: page + 1,
                limit: 14,
                total: 0,
                list: parseList(html, cfg)
            };
        },

        async detailContent(ids) {
            const id = String(Array.isArray(ids) ? ids[0] : ids);
            const html = await getHtml(detailUrl(cfg, id), cfg);
            return {list: [parseDetail(html, cfg, id)]};
        },

        async playerContent(flag, id) {
            const html = await getHtml(String(id), cfg);
            let m = html.match(/push\('([^']+)'/i) || html.match(/push\("([^"]+)"/i);
            if (!m) return {parse: 0, url: id};
            let url = m[1];
            url = url.replace(/^https?:\/\/(?:[\d.]+|[\w\-]+)(?::\d+)?\//i, cfg.host + "/");
            return {parse: 0, url: url};
        }
    });
}
