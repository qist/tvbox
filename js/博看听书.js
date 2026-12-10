import {dual, getJSON} from "../lib/dual.js";

const API = "https://api.bookan.com.cn";
const SEARCH = "https://es.bookan.com.cn/api/v3/voice/book";
const UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1";

const CLASSES = [
    {type_id: "1305", type_name: "少年读物"},
    {type_id: "1304", type_name: "儿童文学"},
    {type_id: "1320", type_name: "国学经典"},
    {type_id: "1306", type_name: "文艺少年"},
    {type_id: "1309", type_name: "育儿心经"},
    {type_id: "1310", type_name: "心理哲学"},
    {type_id: "1307", type_name: "青春励志"},
    {type_id: "1312", type_name: "历史小说"},
    {type_id: "1303", type_name: "故事会"},
    {type_id: "1317", type_name: "音乐戏剧"},
    {type_id: "1319", type_name: "相声评书"}
];

function opts() {
    return {headers: {"User-Agent": UA}};
}

function pic(url) {
    if (!url) return "";
    return String(url).indexOf("http://") === 0 ? "https://" + String(url).slice(7) : url;
}

function cardOf(item) {
    if (!item || !item.id || !item.name) return null;
    return {
        vod_id: String(item.id),
        vod_name: item.name,
        vod_pic: pic(item.cover),
        vod_remarks: (item.extra || {}).author || ""
    };
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            const data = await this.categoryContent("1305", "1", false, {});
            list = data.list || [];
        } catch (e) {
        }
        return {class: CLASSES, list: list};
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg, filter, extend) {
        const page = parseInt(pg, 10) || 1;
        const url = API + "/voice/book/list?instance_id=25304&page=" + page + "&category_id=" + tid + "&num=24";
        const data = await getJSON(url, opts());
        const body = data.data || {};
        const list = (body.list || []).map(cardOf).filter(Boolean);
        const total = parseInt(body.total, 10) || list.length;
        return {
            page: page,
            pagecount: Math.ceil(total / 24) || 1,
            limit: 24,
            total: total,
            list: list
        };
    },

    async searchContent(wd, quick, pg) {
        const page = parseInt(pg, 10) || 1;
        const url = SEARCH + "?instanceId=25304&keyword=" + encodeURIComponent(wd) + "&pageNum=" + page + "&limitNum=20";
        const data = await getJSON(url, opts());
        const body = data.data || {};
        const list = (body.list || []).map(cardOf).filter(Boolean);
        return {
            page: page,
            pagecount: parseInt(body.last_page, 10) || 1,
            limit: 20,
            total: parseInt(body.total, 10) || list.length,
            list: list
        };
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        const albumId = raw.split("$").pop();
        let playlists = [];
        let page = 1;
        let total = 0;
        do {
            const url = API + "/voice/album/units?album_id=" + albumId + "&page=" + page + "&num=200&order=1";
            const data = await getJSON(url, opts());
            const body = data.data || {};
            const rows = body.list || [];
            total = parseInt(body.total, 10) || rows.length;
            for (const it of rows) playlists.push(it);
            page++;
        } while (playlists.length < total && page <= 20);

        const urls = playlists.map(it => (it.title || "") + "$" + (it.file || "")).filter(it => it.split("$")[1]);
        return {
            list: [{
                vod_id: raw,
                vod_name: "",
                vod_pic: "",
                type_name: "",
                vod_year: "",
                vod_area: "",
                vod_actor: "",
                vod_director: "",
                vod_content: "",
                vod_remarks: "",
                vod_play_from: urls.length ? "bookan" : "",
                vod_play_url: urls.join("#")
            }]
        };
    },

    async playerContent(flag, id) {
        return {parse: 0, jx: 0, url: String(id || "")};
    }
};

export default dual(logic);
