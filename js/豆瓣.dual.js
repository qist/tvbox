import {dual, getJSON, DEFAULT_UA} from "../lib/dual.js";

const API = "https://frodo.douban.com/rexxar/api/v2";
const KEY = "apikey=0ac44ae016490db2204ce0a042db2916";
const SUGGEST = "https://movie.douban.com/j/subject_suggest";

// 豆瓣接口要求小程序 UA + 指定 Referer；这里通过 dual.js 的 headers 覆盖默认 UA，
// 其余默认头会保留。
const UA = "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/53.0.2785.143 Safari/537.36 MicroMessenger/7.0.9.501 NetType/WIFI MiniProgramEnv/Windows WindowsWechat";
const HEADERS = {
    "User-Agent": UA,
    "Referer": "https://servicewechat.com/wx2f9b06c1de1ccfca/84/page-frame.html"
};

const CLASSES = [
    {type_id: "interests", type_name: "我的豆瓣"},
    {type_id: "hot_gaia", type_name: "热门电影"},
    {type_id: "tv_hot", type_name: "热播剧集"},
    {type_id: "show_hot", type_name: "热播综艺"},
    {type_id: "tv_animation", type_name: "热门动漫"},
    {type_id: "movie", type_name: "电影筛选"},
    {type_id: "tv", type_name: "电视剧筛选"},
    {type_id: "rank_list_movie", type_name: "电影榜单"},
    {type_id: "rank_list_tv", type_name: "电视剧榜单"}
];

function opts(extra) {
    return {headers: Object.assign({}, HEADERS, extra || {})};
}

// 豆瓣图片有防盗链，直接请求返回 418；App 支持在图片 URL 后追加 @Referer=。
function picOf(item) {
    if (!item) return "";
    let url = "";
    if (typeof item.pic === "string") url = item.pic;
    else if (item.pic) url = item.pic.normal || item.pic.large || "";
    else url = item.cover_url || "";
    return url ? url + "@Referer=https://movie.douban.com/" : "";
}

function remarkOf(item) {
    const rating = item.rating && item.rating.value ? item.rating.value + " " : "";
    const honors = (item.honor_infos || []).map(it => it.title).filter(Boolean).join(" ");
    return (rating + honors).trim();
}

function cardOf(item) {
    const type = item.type === "tv" ? "tv" : "movie";
    return {
        vod_id: type + "|" + item.id,
        vod_name: item.title || "",
        vod_pic: picOf(item),
        vod_remarks: remarkOf(item)
    };
}

function collectionUrl(path, page) {
    return API + path + "?start=" + ((page - 1) * 30) + "&count=30&" + KEY;
}

async function collection(path, page) {
    const d = await getJSON(collectionUrl(path, page), opts());
    return {data: d, rows: d.subject_collection_items || d.items || []};
}

const logic = {
    async init() {
    },

    async homeContent() {
        const d = await getJSON(collectionUrl("/subject_collection/subject_real_time_hotest/items", 1), opts());
        return {
            class: CLASSES,
            list: (d.subject_collection_items || []).map(cardOf)
        };
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg) {
        const page = parseInt(pg, 10) || 1;
        let data = {};
        let rows = [];

        if (tid === "interests") {
            const url = API + "/user/2297669/interests?type=movie&status=mark&subtype_tag=&year_tag=" + encodeURIComponent("全部") + "&start=" + ((page - 1) * 30) + "&count=30&" + KEY;
            data = await getJSON(url, opts());
            rows = (data.interests || []).map(it => it.subject).filter(Boolean);
        } else if (tid === "hot_gaia") {
            const url = API + "/movie/hot_gaia?area=" + encodeURIComponent("全部") + "&sort=recommend&start=" + ((page - 1) * 30) + "&count=30&" + KEY;
            data = await getJSON(url, opts());
            rows = data.items || [];
        } else if (tid === "tv_hot" || tid === "show_hot" || tid === "tv_animation") {
            const r = await collection("/subject_collection/" + tid + "/items", page);
            data = r.data;
            rows = r.rows;
        } else if (tid === "rank_list_movie") {
            const r = await collection("/subject_collection/movie_real_time_hotest/items", page);
            data = r.data;
            rows = r.rows;
        } else if (tid === "rank_list_tv") {
            const r = await collection("/subject_collection/tv_real_time_hotest/items", page);
            data = r.data;
            rows = r.rows;
        } else if (tid === "movie") {
            const cats = encodeURIComponent(JSON.stringify({"类型": "", "地区": ""}));
            const url = API + "/movie/recommend?tags=&sort=T&refresh=0&selected_categories=" + cats + "&start=" + ((page - 1) * 30) + "&count=30&" + KEY;
            data = await getJSON(url, opts());
            rows = data.items || [];
        } else if (tid === "tv") {
            const cats = encodeURIComponent(JSON.stringify({"类型": "", "形式": "", "地区": ""}));
            const url = API + "/tv/recommend?tags=&sort=T&refresh=0&selected_categories=" + cats + "&start=" + ((page - 1) * 30) + "&count=30&" + KEY;
            data = await getJSON(url, opts());
            rows = data.items || [];
        }

        const total = data.total || rows.length;
        return {
            page: page,
            pagecount: Math.ceil(total / 30) || 1,
            limit: 30,
            total: total,
            list: rows.map(cardOf)
        };
    },

    async searchContent(wd, quick, pg) {
        const url = SUGGEST + "?q=" + encodeURIComponent(wd);
        const rows = await getJSON(url, {headers: {"User-Agent": DEFAULT_UA}});
        return {
            page: 1,
            pagecount: 1,
            limit: rows.length,
            total: rows.length,
            list: rows.map(it => {
                const isTv = it.episode && parseInt(it.episode, 10) > 1;
                return {
                    vod_id: (isTv ? "tv" : "movie") + "|" + it.id,
                    vod_name: it.title || it.sub_title || "",
                    vod_pic: it.img || "",
                    vod_remarks: [it.year, it.episode ? it.episode + "集" : ""].filter(Boolean).join(" ")
                };
            })
        };
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        const parts = raw.split("|");
        const type = parts[0] === "tv" ? "tv" : "movie";
        const id = parts[1] || parts[0];
        let data = null;

        for (const t of type === "tv" ? ["tv", "movie"] : ["movie", "tv"]) {
            try {
                const res = await getJSON(API + "/" + t + "/" + id + "?" + KEY, opts());
                if (res && res.title) {
                    data = res;
                    break;
                }
            } catch (e) {
            }
        }
        if (!data) {
            return {list: []};
        }

        const directors = (data.directors || []).map(it => it.name).filter(Boolean).join(",");
        const actors = (data.actors || []).map(it => it.name).filter(Boolean).join(",");
        return {
            list: [{
                vod_id: raw,
                vod_name: data.title || "",
                vod_pic: picOf(data),
                type_name: (data.genres || []).join(","),
                vod_year: String(data.year || ""),
                vod_area: (data.countries || []).join(","),
                vod_director: directors,
                vod_actor: actors,
                vod_content: data.intro || "",
                vod_remarks: data.rating && data.rating.value ? String(data.rating.value) : "",
                vod_play_from: "",
                vod_play_url: ""
            }]
        };
    },

    async playerContent() {
        return {parse: 0, url: ""};
    }
};

export default dual(logic);
