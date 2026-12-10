import {dual, getJSON} from "../lib/dual.js";

const API = "https://www.ku6.com";
const UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1";

const CLASSES = [
    {type_id: "69", type_name: "资讯"},
    {type_id: "70", type_name: "娱乐"},
    {type_id: "76", type_name: "搞笑"},
    {type_id: "73", type_name: "少儿"},
    {type_id: "71", type_name: "自制节目"},
    {type_id: "72", type_name: "影视"},
    {type_id: "74", type_name: "音乐"},
    {type_id: "75", type_name: "原创"},
    {type_id: "80", type_name: "生活"},
    {type_id: "93", type_name: "游戏"},
    {type_id: "81", type_name: "健康"},
    {type_id: "47", type_name: "汽车"},
    {type_id: "149", type_name: "时事"}
];

function opts() {
    return {headers: {"User-Agent": UA}};
}

function pic(url) {
    if (!url) return "";
    return String(url).indexOf("http://") === 0 ? "https://" + String(url).slice(7) : url;
}

function cardOf(item) {
    if (!item || !item.playUrl || !item.title) return null;
    return {
        vod_id: String(item.playUrl),
        vod_name: item.title,
        vod_pic: pic(item.picPath),
        vod_remarks: item.publisher || ""
    };
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            const data = await this.categoryContent("", "1", false, {});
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
        const url = tid
            ? API + "/video/feed?subjectId=" + tid + "&pageNo=" + page
            : API + "/video/feed?pageNo=0&pageSize=20";
        const data = await getJSON(url, opts());
        const items = data.data || [];
        const list = items.map(cardOf).filter(Boolean);
        return {page: page, pagecount: list.length >= 20 ? page + 1 : page, limit: list.length, total: list.length, list: list};
    },

    async searchContent() {
        return {page: 1, pagecount: 1, limit: 0, total: 0, list: []};
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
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
                vod_play_from: "酷6",
                vod_play_url: "正片$" + raw
            }]
        };
    },

    async playerContent(flag, id) {
        const url = String(id || "");
        if (/detail.html/.test(url) && url.indexOf("~") >= 0) {
            const vid = url.split("~")[1];
            try {
                const data = await getJSON("https://news-stream.lsttnews.com/topic/recommend/vinfo?vid=" + encodeURIComponent(vid), opts());
                const play = ((data.data || {}).video || {}).src;
                if (play) return {parse: 0, jx: 0, url: play};
            } catch (e) {
            }
        }
        return {parse: 0, jx: 0, url: url};
    }
};

export default dual(logic);
