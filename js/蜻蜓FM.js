import {dual, getJSON} from "../lib/dual.js";

const API = "https://rapi.qtfm.cn";
const STREAM = "https://lhttp.qingting.fm/live/";
const PLAY_HEADER = JSON.stringify({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0 Safari/537.36",
    "Referer": "https://www.qtfm.cn/"
});

const NAMES = "广东&浙江&北京&天津&河北&上海&山西&内蒙古&辽宁&吉林&黑龙江&江苏&安徽&福建&江西&山东&河南&湖北&湖南&广西&海南&重庆&四川&贵州&云南&陕西&甘肃&宁夏&新疆&西藏&青海&资讯&音乐&交通&经济&文艺&都市&体育&双语&综合&生活&旅游&曲艺&方言".split("&");
const IDS = "217&99&3&5&7&83&19&31&44&59&69&85&111&129&139&151&169&187&202&239&254&257&259&281&291&316&327&351&357&308&342&433&442&429&439&432&441&430&431&440&438&435&436&434".split("&");

const CLASSES = NAMES.map((name, i) => ({type_id: IDS[i], type_name: name}));

function cardOf(it) {
    if (!it || !it.content_id) return null;
    return {
        vod_id: String(it.content_id),
        vod_name: it.title || "",
        vod_pic: it.cover || "",
        vod_remarks: ((it.nowplaying || {}).name || "").trim()
    };
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            const data = await this.categoryContent("217", "1", false, {});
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
        const url = API + "/categories/" + tid + "/channels?page=" + page + "&pagesize=30";
        const data = await getJSON(url);
        const rows = data.Data || [];
        const list = rows.map(cardOf).filter(Boolean);
        return {
            page: page,
            pagecount: rows.length >= 30 ? page + 1 : page,
            limit: list.length,
            total: list.length,
            list: list
        };
    },

    async searchContent() {
        return {page: 1, pagecount: 1, limit: 0, total: 0, list: []};
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        const id = (raw.match(/(\d+)/) || [])[1] || raw;
        let name = "";
        let pic = "";
        let content = "";
        try {
            const data = (await getJSON(API + "/channels/" + id)).Data || {};
            name = data.title || "";
            pic = data.cover || "";
            content = data.description || "";
        } catch (e) {
        }
        return {
            list: [{
                vod_id: raw,
                vod_name: name,
                vod_pic: pic,
                type_name: "广播",
                vod_year: "",
                vod_area: "",
                vod_actor: "",
                vod_director: "",
                vod_content: content,
                vod_remarks: "",
                vod_play_from: "蜻蜓FM",
                vod_play_url: "直播$" + STREAM + id + "/64k.mp3"
            }]
        };
    },

    async playerContent(flag, id) {
        const url = String(id || "");
        if (url.indexOf("http") === 0) return {parse: 0, jx: 0, url: url, header: PLAY_HEADER};
        return {parse: 0, jx: 0, url: STREAM + url + "/64k.mp3", header: PLAY_HEADER};
    }
};

export default dual(logic);
