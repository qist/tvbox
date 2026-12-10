import {dual, http} from "../lib/dual.js";

const HOST = "http://v.a8.com";

const CLASSES = [
    {type_id: "1", type_name: "音乐"},
    {type_id: "2", type_name: "娱乐"},
    {type_id: "3", type_name: "演奏"},
    {type_id: "5", type_name: "活动"}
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

// A8 列表/搜索页共用 .v_item 卡片结构
function parseList(html) {
    const list = [];
    const parts = String(html).split('<div class="v_item">').slice(1);
    for (const it of parts) {
        const href = (it.match(/href="(\/v\/[^"]+)"/) || [])[1];
        if (!href) continue;
        const title = (it.match(/<img[^>]+alt="([^"]*)"/) || [])[1] || (it.match(/<a[^>]+title="([^"]*)"/) || [])[1] || "";
        const pic = (it.match(/<img[^>]+data-original="([^"]*)"/) || [])[1] || (it.match(/<img[^>]+src="([^"]*)"/) || [])[1] || "";
        const remark = strip((it.match(/<span class="v-time">([^<]*)<\/span>/) || [])[1] || "");
        list.push({vod_id: href, vod_name: strip(title), vod_pic: pic, vod_remarks: remark});
    }
    return list;
}

function pageOf(page, size) {
    return {page: page, pagecount: size >= 40 ? page + 1 : page, limit: size, total: size};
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
        const html = await http(HOST + "/category/" + tid + "?p=" + page);
        const list = parseList(html);
        const data = pageOf(page, list.length);
        data.list = list;
        return data;
    },

    async searchContent(wd, quick, pg) {
        const page = parseInt(pg, 10) || 1;
        const html = await http(HOST + "/search?t=" + encodeURIComponent(wd) + "&p=" + page);
        const list = parseList(html);
        return {page: page, pagecount: list.length >= 10 ? page + 1 : page, limit: list.length, total: list.length, list: list};
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        const url = raw.indexOf("http") === 0 ? raw : HOST + raw;
        let name = "";
        let pic = "";
        let playUrl = "";
        try {
            const html = await http(url);
            name = strip((html.match(/<h1 class="title">([\s\S]*?)<\/h1>/) || [])[1] || "");
            pic = (html.match(/poster="([^"]+)"/) || [])[1] || "";
            playUrl = (html.match(/<source[^>]+src="([^"]+)"/) || [])[1] || "";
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
                vod_content: "",
                vod_remarks: "",
                vod_play_from: "A8音乐",
                vod_play_url: "正片$" + (playUrl || raw)
            }]
        };
    },

    async playerContent(flag, id) {
        const url = String(id || "");
        if (url.indexOf("http") === 0) return {parse: 0, jx: 0, url: url};
        const html = await http(HOST + url);
        const src = (html.match(/<source[^>]+src="([^"]+)"/) || [])[1] || "";
        return {parse: 0, jx: 0, url: src || HOST + url};
    }
};

export default dual(logic);
