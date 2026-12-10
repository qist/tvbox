import {dual, http} from "../lib/dual.js";

const HOST = "https://qkan8.com";

const CLASSES = [
    {type_id: "33", type_name: "高清原碟"},
    {type_id: "21", type_name: "日漫"},
    {type_id: "20", type_name: "国语动漫"},
    {type_id: "24", type_name: "劇場"},
    {type_id: "50", type_name: "女频"}
];

const CLASS_NAMES = ["搞笑", "经典", "热血", "催泪", "治愈", "猎奇", "励志", "战斗", "后宫", "机战", "恋爱", "百合", "科幻", "奇幻", "推理", "校园", "运动", "魔法", "历史", "伪娘", "美少女", "萝莉", "亲子", "青春", "冒险", "竞技"];
const YEAR_NAMES = ["2026", "2025", "2024", "2023", "2022", "2021", "2020", "2019", "2018", "2017", "2016", "2015", "2014", "2013", "2012", "2011", "2010", "2009", "2008", "2007", "2006", "2005", "2004", "2003", "2002", "2001", "2000", "1999", "1998"];
const AREA_NAMES = ["大陆", "美国", "韩国", "日本", "泰国", "新加坡", "马来西亚", "印度", "英国", "法国", "加拿大", "西班牙", "俄罗斯", "其它"];

function values(names, prefix) {
    return [{n: "全部", v: ""}].concat(names.map(n => ({n: n, v: prefix + n})));
}

const CLASS_OPTS = values(CLASS_NAMES, "/class/");
const YEAR_OPTS = values(YEAR_NAMES, "/year/");
const AREA_OPTS = values(AREA_NAMES, "/area/");
const BY_OPTS = [{n: "时间", v: "/by/time"}, {n: "人气", v: "/by/hits"}, {n: "评分", v: "/by/score"}];

function filterOf(withArea) {
    const filter = [
        {key: "class", name: "类型", value: CLASS_OPTS},
        {key: "year", name: "年代", value: YEAR_OPTS},
        {key: "by", name: "排序", value: BY_OPTS}
    ];
    if (withArea) filter.splice(1, 0, {key: "area", name: "地区", value: AREA_OPTS});
    return filter;
}

const FILTERS = {
    "33": filterOf(false),
    "21": filterOf(true),
    "24": filterOf(true),
    "50": filterOf(true)
};

function strip(text) {
    return String(text || "")
        .replace(/<[^>]+>/g, "")
        .replace(/&nbsp;/g, " ")
        .replace(/&amp;/g, "&")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/&quot;/g, '"')
        .replace(/&#39;/g, "'")
        .trim();
}

function b64(src) {
    const table = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    const s = String(src || "").replace(/[^A-Za-z0-9+/=]/g, "").replace(/=+$/, "");
    let out = "";
    for (let i = 0; i < s.length; i += 4) {
        const ch2 = s.charAt(i + 1);
        const ch3 = s.charAt(i + 2);
        const ch4 = s.charAt(i + 3);
        const c2 = ch2 ? table.indexOf(ch2) : -1;
        const c3 = ch3 ? table.indexOf(ch3) : -1;
        const c4 = ch4 ? table.indexOf(ch4) : -1;
        const n = (table.indexOf(s.charAt(i)) << 18) | (c2 << 12) | ((c3 & 63) << 6) | (c4 & 63);
        out += String.fromCharCode((n >> 16) & 255);
        if (c3 >= 0) out += String.fromCharCode((n >> 8) & 255);
        if (c4 >= 0) out += String.fromCharCode(n & 255);
    }
    return out;
}

function parseList(html) {
    const list = [];
    const parts = String(html).split('class="fed-list-item').slice(1);
    for (const it of parts) {
        const id = (it.match(/\/vod\/detail\/id\/(\d+)\.html/) || [])[1];
        if (!id) continue;
        const name = strip((it.match(/class="fed-list-title[^"]*"[^>]*>([^<]*)</) || [])[1] || "");
        if (!name) continue;
        const pic = (it.match(/data-original="([^"]+)"/) || [])[1] || "";
        const remark = strip((it.match(/class="fed-list-remarks[^"]*"[^>]*>([^<]*)</) || [])[1] || "");
        list.push({vod_id: id, vod_name: name, vod_pic: pic, vod_remarks: remark});
    }
    return list;
}

function catUrl(tid, pg, extend) {
    const fl = extend || {};
    const path = (fl.area || "") + (fl.by || "") + (fl["class"] || "") + "/page/" + pg + (fl.year || "");
    if (path === "/page/1") return HOST + "/index.php/vod/show/id/" + tid + ".html";
    return HOST + "/index.php/vod/show/id/" + tid + path + ".html";
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            list = (await this.categoryContent("33", "1", false, {})).list || [];
        } catch (e) {
        }
        return {class: CLASSES, filters: FILTERS, list: list};
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg, filter, extend) {
        const page = parseInt(pg, 10) || 1;
        const html = await http(catUrl(tid, page, extend));
        const list = parseList(html);
        return {page: page, pagecount: list.length >= 24 ? page + 1 : page, limit: list.length, total: list.length, list: list};
    },

    async searchContent(wd, quick, pg) {
        const page = parseInt(pg, 10) || 1;
        const html = await http(HOST + "/index.php/vod/search/page/" + page + "/wd/" + encodeURIComponent(wd) + ".html");
        const list = [];
        const parts = String(html).split('class="fed-deta-info').slice(1);
        for (const it of parts) {
            const id = (it.match(/\/vod\/detail\/id\/(\d+)\.html/) || [])[1];
            if (!id) continue;
            const name = strip((it.match(/<h1[^>]*>[\s\S]*?<a[^>]*>([\s\S]*?)<\/a>/) || [])[1] || "");
            if (!name) continue;
            const pic = (it.match(/data-original="([^"]+)"/) || [])[1] || "";
            const remark = strip((it.match(/class="fed-list-remarks[^"]*"[^>]*>([^<]*)</) || [])[1] || "");
            list.push({vod_id: id, vod_name: name, vod_pic: pic, vod_remarks: remark});
        }
        return {page: page, pagecount: list.length ? page + 1 : page, limit: list.length, total: list.length, list: list};
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        const id = (raw.match(/\/id\/(\d+)\.html/) || raw.match(/^(\d+)$/) || [])[1] || raw;
        let name = "";
        let pic = "";
        let content = "";
        let remarks = "";
        const tabs = [];
        const playFrom = [];
        const playUrls = [];
        try {
            const html = await http(HOST + "/index.php/vod/detail/id/" + id + ".html");
            name = strip((html.match(/<h1[^>]*>[\s\S]*?<a[^>]*>([\s\S]*?)<\/a>/) || [])[1] || "");
            pic = (html.match(/class="fed-deta-images[\s\S]{0,400}?data-original="([^"]+)"/) || [])[1] || "";
            content = strip((html.match(/class="fed-part-esan">[\s\S]*?<\/span>([\s\S]*?)<\/div>/) || [])[1] || "");
            remarks = strip((html.match(/class="fed-list-remarks[^"]*"[^>]*>([^<]*)</) || [])[1] || "");
            const tabRe = /<li class="fed-play-btns[^"]*"[^>]*>\s*<a[^>]*>([^<]*)<\/a>/g;
            let m;
            while ((m = tabRe.exec(html))) tabs.push(strip(m[1]));
            const items = String(html).split(/<div class="fed-play-item/).slice(1);
            for (let i = 0; i < items.length; i++) {
                const links = [];
                const re = /<a[^>]+href="(\/index\.php\/vod\/play\/[^"]+)"[^>]*>([^<]*)<\/a>/g;
                let n;
                while ((n = re.exec(items[i]))) links.push(strip(n[2]) + "$" + HOST + n[1]);
                if (links.length) {
                    playFrom.push(tabs[i] || ("线路" + (i + 1)));
                    playUrls.push(links.join("#"));
                }
            }
        } catch (e) {
        }
        return {
            list: [{
                vod_id: raw,
                vod_name: name,
                vod_pic: pic,
                type_name: "",
                vod_year: "",
                vod_area: "",
                vod_actor: "",
                vod_director: "",
                vod_content: content,
                vod_remarks: remarks,
                vod_play_from: playFrom.join("$$$"),
                vod_play_url: playUrls.join("$$$")
            }]
        };
    },

    async playerContent(flag, id) {
        const page = String(id || "");
        try {
            const html = await http(page.indexOf("http") === 0 ? page : HOST + page);
            const data = (html.match(/data-play="([^"]*)"/) || [])[1] || "";
            const url = data ? b64(data.slice(3)) : "";
            if (url && url.indexOf("http") === 0) return {parse: 0, jx: 0, url: url};
        } catch (e) {
        }
        return {parse: 0, jx: 1, url: page.indexOf("http") === 0 ? page : HOST + page};
    }
};

export default dual(logic);
