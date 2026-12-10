import {dual, http} from "../lib/dual.js";

const HOST = "https://www.djuu.com";

const CLASSES = [
    {type_id: "1", type_name: "迪高串烧"},
    {type_id: "2", type_name: "慢摇串烧"},
    {type_id: "3", type_name: "慢歌串烧"},
    {type_id: "4", type_name: "中文Remix"},
    {type_id: "5", type_name: "外文Remix"},
    {type_id: "6", type_name: "HOUSE"},
    {type_id: "7", type_name: "霓虹风格"},
    {type_id: "8", type_name: "Mashup"},
    {type_id: "9", type_name: "中文DISCO"},
    {type_id: "10", type_name: "外文DISCO"}
];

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

// 分类页与搜索页都是 table.list_musiclist 下的 tr.sbg 行
function parseRows(html) {
    const list = [];
    const parts = String(html).split('<tr class="sbg">').slice(1);
    for (const it of parts) {
        const m = it.match(/<a href="\/play\/(\d+)\.html"[^>]*title="([^"]*)"/);
        if (!m) continue;
        const pic = (it.match(/<img[^>]+src="([^"]+)"/) || [])[1] || "";
        const dates = [];
        const re = /class="cor999"[^>]*>([\s\S]*?)<\/td>/g;
        let d;
        while ((d = re.exec(it))) dates.push(strip(d[1]));
        list.push({
            vod_id: m[1],
            vod_name: strip(m[2]),
            vod_pic: pic,
            vod_remarks: dates[dates.length - 1] || ""
        });
    }
    return list;
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            list = (await this.categoryContent("1", "1", false, {})).list || [];
        } catch (e) {
        }
        return {class: CLASSES, list: list};
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg, filter, extend) {
        const page = parseInt(pg, 10) || 1;
        const html = await http(HOST + "/djlist/" + tid + "_" + page + ".html");
        const list = parseRows(html);
        return {page: page, pagecount: list.length >= 10 ? page + 1 : page, limit: list.length, total: list.length, list: list};
    },

    async searchContent(wd, quick, pg) {
        const page = parseInt(pg, 10) || 1;
        const html = await http(HOST + "/search?musicname=" + encodeURIComponent(wd) + "&page=" + page);
        const list = parseRows(html);
        return {page: page, pagecount: list.length >= 10 ? page + 1 : page, limit: list.length, total: list.length, list: list};
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        const id = (raw.match(/(\d+)/) || [])[1] || raw;
        let name = "";
        let content = "";
        let playUrl = "";
        try {
            const html = await http(HOST + "/play/" + id + ".html");
            name = strip((html.match(/<h1>([\s\S]*?)<\/h1>/) || [])[1] || "");
            content = (html.match(/<meta name="description" content="([^"]*)"/) || [])[1] || "";
            const file = (html.match(/file:\s*'([^']+)'/) || [])[1] || "";
            if (file) playUrl = "https://mp4.djuu.com/" + file + ".m4a";
        } catch (e) {
        }
        return {
            list: [{
                vod_id: raw,
                vod_name: name,
                vod_pic: "",
                type_name: "",
                vod_year: "",
                vod_area: "",
                vod_actor: "",
                vod_director: "",
                vod_content: strip(content),
                vod_remarks: "",
                vod_play_from: "DJ音乐",
                vod_play_url: "正片$" + (playUrl || HOST + "/play/" + id + ".html")
            }]
        };
    },

    async playerContent(flag, id) {
        const url = String(id || "");
        if (/\.(m4a|mp3|mp4|m3u8)(\?|$)/i.test(url)) return {parse: 0, jx: 0, url: url};
        const html = await http(url.indexOf("http") === 0 ? url : HOST + url);
        const file = (html.match(/file:\s*'([^']+)'/) || [])[1] || "";
        return {parse: 0, jx: 0, url: file ? "https://mp4.djuu.com/" + file + ".m4a" : url};
    }
};

export default dual(logic);
