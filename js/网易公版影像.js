import {dual, http, getJSON} from "../lib/dual.js";

const API = "https://active.163.com";
const PLAY = "https://so.v.163.com/mobile/getBatchOnlineVideo.do?vidstr=";
const UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1";

const CLASSES = [
    {type_id: "movie", type_name: "电影"},
    {type_id: "doc", type_name: "纪录片"},
    {type_id: "ani", type_name: "动画片"},
    {type_id: "his", type_name: "珍贵史料"}
];

function opts() {
    return {headers: {"User-Agent": UA}};
}

function parseJSONP(text) {
    const match = String(text).match(/^\s*[^(]*\((.*)\)\s*;?\s*$/s);
    return match ? JSON.parse(match[1]) : {};
}

function pic(url) {
    if (!url) return "";
    return String(url).indexOf("http://") === 0 ? "https://" + String(url).slice(7) : url;
}

function cardOf(item) {
    if (!item || !item.vid || !item.title) return null;
    return {
        vod_id: String(item.vid),
        vod_name: item.title,
        vod_pic: pic(item.cover_pic),
        vod_remarks: item.meida_type || ""
    };
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            const data = await this.categoryContent("his", "1", false, {});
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
        const url = API + "/service/form/v1/9347/view/1618.jsonp?param_entry_kinds=" + tid + "&page=" + page + "&pageSize=20";
        const data = parseJSONP(await http(url, opts()));
        const list = (data.list || []).map(cardOf).filter(Boolean);
        const paging = data.paging || {};
        return {
            page: page,
            pagecount: paging.nextPage ? page + 1 : page,
            limit: list.length,
            total: list.length,
            list: list
        };
    },

    async searchContent(wd, quick, pg) {
        const page = parseInt(pg, 10) || 1;
        const url = API + "/service/form/v1/9347/view/1619.jsonp?_charset=UTF-8&_decode=UTF-8&param_title=" + encodeURIComponent(wd) + "&page=" + page + "&pageSize=20";
        const data = parseJSONP(await http(url, opts()));
        const list = (data.list || []).map(cardOf).filter(Boolean);
        return {page: page, pagecount: 1, limit: list.length, total: list.length, list: list};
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
                vod_play_from: "网易公版影像",
                vod_play_url: "正片$" + raw
            }]
        };
    },

    async playerContent(flag, id) {
        const vid = String(id || "").split("/view/").pop();
        try {
            const data = await getJSON(PLAY + encodeURIComponent(vid), opts());
            const video = (((data.data || {}).video_list) || [])[0] || {};
            const url = video.mp4SdUrl || video.m3u8SdUrl || video.mp4HdUrl;
            if (url) return {parse: 0, jx: 0, url: url};
        } catch (e) {
        }
        return {parse: 0, jx: 0, url: String(id || "")};
    }
};

export default dual(logic);
