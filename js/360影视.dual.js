import {dual, getJSON} from "../lib/dual.js";

const WEB = "https://api.web.360kan.com";
const SO = "https://api.so.360kan.com";
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0 Safari/537.36";

const CLASSES = [
    {type_id: "2", type_name: "电视剧"},
    {type_id: "1", type_name: "电影"},
    {type_id: "3", type_name: "综艺"},
    {type_id: "4", type_name: "动漫"}
];

function pic(url) {
    if (!url) return "";
    return url.indexOf("//") === 0 ? "https:" + url : url;
}

function opts() {
    return {headers: {"User-Agent": UA}};
}

function card(id, name, picUrl, remark) {
    return {
        vod_id: id,
        vod_name: name || "",
        vod_pic: pic(picUrl),
        vod_remarks: remark || ""
    };
}

const logic = {
    async init() {
    },

    async homeContent() {
        const d = await getJSON(WEB + "/v1/rank?cat=2&size=9", opts());
        const rows = (d && d.data) || [];
        return {
            class: CLASSES,
            list: rows.map(it => card((it.cat || 1) + "|" + it.ent_id, it.title, it.cover, it.comment))
        };
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg) {
        const page = parseInt(pg, 10) || 1;
        const d = await getJSON(WEB + "/v1/filter/list?catid=" + tid + "&size=35&pageno=" + page, opts());
        const data = (d && d.data) || {};
        const rows = data.movies || [];
        return {
            page: page,
            pagecount: Math.ceil((data.total || 0) / 35) || 1,
            limit: 35,
            total: data.total || 0,
            list: rows.map(it => card(tid + "|" + it.id, it.title, it.cdncover || it.cover, it.pubdate || it.comment))
        };
    },

    async searchContent(wd, quick, pg) {
        const page = parseInt(pg, 10) || 1;
        const url = SO + "/index?force_v=1&kw=" + encodeURIComponent(wd) + "&pageno=" + page + "&v_ap=1&tab=all";
        const d = await getJSON(url, opts());
        const rows = (d && d.data && d.data.longData && d.data.longData.rows) || [];
        return {
            page: page,
            pagecount: 1,
            limit: rows.length,
            total: rows.length,
            list: rows.map(it => card((it.cat_id || 1) + "|" + it.en_id, it.titleTxt || String(it.title || "").replace(/<[^>]+>/g, ""), it.cover, it.year))
        };
    },

    async detailContent(ids) {
        const id = Array.isArray(ids) ? ids[0] : ids;
        const parts = String(id).split("|");
        const cat = parts[0];
        const enid = parts[1] || parts[0];
        const d = await getJSON(WEB + "/v1/detail?cat=" + cat + "&id=" + enid, opts());
        const data = (d && d.data) || {};
        const sites = data.playlink_sites || [];
        const from = [];
        const urls = [];

        for (const site of sites) {
            const episodes = (data.allepidetail || {})[site];
            let items = [];
            if (Array.isArray(episodes) && episodes.length) {
                items = episodes.map(e => (e.playlink_num || "") + "$" + (e.url || ""));
            } else {
                const one = (data.playlinksdetail || {})[site];
                if (one && one.default_url) {
                    items = [(one.sort || "") + "$" + one.default_url];
                }
            }
            if (items.length) {
                from.push(site);
                urls.push(items.join("#"));
            }
        }

        return {
            list: [{
                vod_id: id,
                vod_name: data.title || "",
                vod_pic: pic(data.cdncover),
                type_name: (data.moviecategory || []).join(","),
                vod_year: String(data.pubdate || "").slice(0, 4),
                vod_area: (data.area || []).join(","),
                vod_actor: (data.actor || []).join(","),
                vod_director: (data.director || []).join(","),
                vod_content: data.description || "",
                vod_remarks: (data.area || []).join(","),
                vod_play_from: from.join("$$$"),
                vod_play_url: urls.join("$$$")
            }]
        };
    },

    async playerContent(flag, id) {
        return {parse: 1, jx: 1, url: id};
    }
};

export default dual(logic);
