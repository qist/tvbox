import {dual, getJSON} from "../lib/dual.js";

const API = "https://pianku.api.mgtv.com";
const SO = "https://mobileso.bz.mgtv.com";
const WEB = "https://www.mgtv.com";
const PC_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0 Safari/537.36";
const MOBILE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1";

const CLASSES = [
    {type_id: "2", type_name: "电视剧"},
    {type_id: "3", type_name: "电影"},
    {type_id: "1", type_name: "综艺"},
    {type_id: "50", type_name: "动漫"},
    {type_id: "51", type_name: "纪录片"},
    {type_id: "115", type_name: "教育"},
    {type_id: "10", type_name: "少儿"}
];

const YEARS = ["2026", "2025", "2024", "2023", "2022", "2021", "2020", "2019", "2018", "2017", "2016", "2015", "2014", "2013", "2012", "2011", "2010", "2009", "2008", "2007", "2006", "2005", "2004"];

const COMMON_FILTER = [
    {
        key: "chargeInfo", name: "付费类型", value: [
            {n: "全部", v: "all"},
            {n: "免费", v: "b1"},
            {n: "vip", v: "b2"},
            {n: "VIP用券", v: "b3"},
            {n: "付费点播", v: "b4"}
        ]
    },
    {
        key: "sort", name: "排序", value: [
            {n: "最新", v: "c1"},
            {n: "最热", v: "c2"},
            {n: "知乎高分", v: "c4"}
        ]
    },
    {
        key: "year", name: "年代", value: [{n: "全部", v: "all"}].concat(YEARS.map(y => ({n: y, v: y})))
    }
];

const FILTERS = {
    "1": COMMON_FILTER,
    "2": COMMON_FILTER,
    "3": COMMON_FILTER,
    "50": COMMON_FILTER,
    "51": COMMON_FILTER,
    "115": COMMON_FILTER
};

function opts(ua, referer) {
    const headers = {"User-Agent": ua || PC_UA};
    if (referer) headers.Referer = referer;
    return {headers};
}

function pick(ext, key) {
    const value = ext && ext[key];
    return value == null || value === "" ? "" : String(value);
}

function pic(url) {
    if (!url) return "";
    return String(url).indexOf("//") === 0 ? "https:" + url : url;
}

function cardOf(item) {
    const name = item.title || item.t3 || "";
    if (!name) return null;
    return {
        vod_id: String(item.playPartId || item.video_id || ""),
        vod_name: name,
        vod_pic: pic(item.img),
        vod_remarks: item.updateInfo || (item.rightCorner && item.rightCorner.text) || ""
    };
}

function categoryUrl(tid, page, ext) {
    const year = pick(ext, "year") || "all";
    const sort = pick(ext, "sort") || "all";
    const charge = pick(ext, "chargeInfo") || "all";
    return API + "/rider/list/pcweb/v3?platform=pcweb&channelId=" + tid + "&pn=" + page
        + "&pc=80&hudong=1&_support=10000000&kind=a1&area=a1"
        + "&year=" + encodeURIComponent(year)
        + "&sort=" + encodeURIComponent(sort)
        + "&chargeInfo=" + encodeURIComponent(charge);
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            const d = await getJSON(categoryUrl("2", 1, {}), opts(PC_UA));
            const items = ((d && d.data) || {}).hitDocs || [];
            list = items.map(cardOf).filter(Boolean);
        } catch (e) {
        }
        return {class: CLASSES, filters: FILTERS, list: list};
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg, filter, extend) {
        const page = parseInt(pg, 10) || 1;
        const d = await getJSON(categoryUrl(tid, page, extend || {}), opts(PC_UA));
        const data = (d && d.data) || {};
        const items = data.hitDocs || [];
        const total = parseInt(data.totalHits, 10) || items.length;
        return {
            page: page,
            pagecount: Math.ceil(total / 80) || 1,
            limit: 80,
            total: total,
            list: items.map(cardOf).filter(Boolean)
        };
    },

    async searchContent(wd, quick, pg) {
        const page = parseInt(pg, 10) || 1;
        const url = SO + "/msite/search/v2?q=" + encodeURIComponent(wd) + "&pn=" + page + "&pc=10";
        let d;
        try {
            d = await getJSON(url, opts(MOBILE_UA, WEB + "/"));
        } catch (e) {
            return {page: page, pagecount: 1, limit: 0, total: 0, list: []};
        }
        const rows = [];
        const contents = ((d && d.data) || {}).contents || [];
        for (const c of contents) {
            if (c.type !== "media") continue;
            const item = (c.data || [])[0];
            if (!item || item.source !== "imgo") continue;
            const match = String(item.url || "").match(/.*\/(.*?)\.html/);
            if (!match) continue;
            let cls = "";
            try {
                cls = String(item.rpt || "").match(/idx=(.*?)&/)[1] + "$";
            } catch (e) {
            }
            rows.push({
                vod_id: cls + match[1],
                vod_name: String(item.title || "").replace(/<B>|<\/B>/g, ""),
                vod_pic: pic(item.img),
                vod_remarks: (item.desc || []).join(",")
            });
        }
        return {page: page, pagecount: 1, limit: rows.length, total: rows.length, list: rows};
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        const vid = raw.split("$").pop();
        let info = {};
        try {
            const d = await getJSON("https://pcweb.api.mgtv.com/video/info?allowedRC=1&vid=" + vid + "&type=b&_support=10000000", opts(MOBILE_UA, WEB));
            info = ((d && d.data) || {}).info || {};
        } catch (e) {
        }
        const detail = info.detail || {};
        let items = [];
        let first = {};
        try {
            const d = await getJSON("https://pcweb.api.mgtv.com/episode/list?page=1&size=50&video_id=" + vid, opts(MOBILE_UA, WEB));
            first = (d && d.data) || {};
            const collect = data => {
                const list = data.list || [];
                if (parseInt(data.total, 10) === 1 && list.length === 1) {
                    items.push(list[0]);
                } else {
                    for (const it of list) {
                        if (it.isIntact === "1") items.push(it);
                    }
                }
            };
            collect(first);
            const pages = Math.min(parseInt(first.total_page, 10) || 1, 20);
            for (let page = 2; page <= pages; page++) {
                const p = await getJSON("https://pcweb.api.mgtv.com/episode/list?page=" + page + "&size=50&video_id=" + vid, opts(MOBILE_UA, WEB));
                collect((p && p.data) || {});
            }
        } catch (e) {
        }
        const play = items.map(it => {
            const url = String(it.url || "");
            return (it.t4 || it.t2 || "") + "$" + (url.indexOf("http") === 0 ? url : WEB + url);
        });
        const firstItem = items[0] || {};
        return {
            list: [{
                vod_id: raw,
                vod_name: info.title || firstItem.t3 || "",
                vod_pic: pic(info.clipImage2 || info.clipImage || info.videoImage || firstItem.img),
                type_name: detail.kind || "",
                vod_year: String(detail.releaseTime || "").slice(0, 4),
                vod_area: detail.area || "",
                vod_actor: detail.leader || "",
                vod_director: detail.director || "",
                vod_content: detail.story || "",
                vod_remarks: detail.updateInfo || "",
                vod_play_from: play.length ? "芒果TV" : "",
                vod_play_url: play.join("#")
            }]
        };
    },

    async playerContent(flag, id) {
        return {parse: 0, jx: 1, url: String(id || "").split("?")[0]};
    }
};

export default dual(logic);
