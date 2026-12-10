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

// 与旧 js/360影视.js 的 filter 一致；缺了它分类页没有筛选按钮。
const MOVIE_TYPES = ["喜剧", "爱情", "动作", "恐怖", "科幻", "剧情", "犯罪", "奇幻", "战争", "悬疑", "动画", "文艺", "纪录", "传记", "歌舞", "古装", "历史", "惊悚", "伦理", "其他"];
const MOVIE_AREAS = [["内地", "大陆"], ["中国香港", "香港"], ["中国台湾", "台湾"], "泰国", "美国", "韩国", "日本", "法国", "英国", "德国", "印度", "其他"];
const TV_TYPES = ["言情", "剧情", "伦理", "喜剧", "悬疑", "都市", "偶像", "古装", "军事", "警匪", "历史", "励志", "神话", "谍战", ["青春", "青春剧"], ["家庭", "家庭剧"], "动作", "情景", "武侠", "科幻", "其他"];
const TV_AREAS = [["内地", "内地"], ["中国香港", "香港"], ["中国台湾", "台湾"], "泰国", "日本", "韩国", "美国", "英国", "新加坡"];
const SHOW_TYPES = ["脱口秀", "真人秀", "搞笑", "选秀", "八卦", "访谈", "情感", "生活", "晚会", "音乐", "职场", "美食", "时尚", "游戏", "少儿", "体育", "纪实", "科教", "曲艺", "歌舞", "财经", "汽车", "播报", "其他"];
const SHOW_AREAS = [["内地", "大陆"], ["中国香港", "香港"], ["中国台湾", "台湾"], "日本", "欧美"];
const ANIME_TYPES = ["热血", "科幻", "美少女", "魔幻", "经典", "励志", "少儿", "冒险", "搞笑", "推理", "恋爱", "治愈", "幻想", "校园", "动物", "机战", "亲子", "儿歌", "运动", "悬疑", "怪物", "战争", "益智", "青春", "童话", "竞技", "动作", "社会", "友情", "真人版", "电影版", "OVA版", "TV版", "新番动画", "完结动画"];
const ANIME_AREAS = [["内地", "大陆"], "日本", "美国"];
const YEARS_STD = ["2026", "2025", "2024", "2023", "2022", "2021", "2020", "2019", "2018", "2017", "2016", "2015", "2014", "2013", "2012", "2010", "2009", "2008", "2007"];
const YEARS_ANIME = ["2026", "2025", "2024", "2023", "2022", "2021", "2020", "2019", "2018", "2017", "2016", "2015", "2014", "2013", "2012", "2011", "2010", "2009", "2008", "2007", "2006", "2005", "2004"];
const RANKS = [["最近热映", "rankhot"], ["最近上映", "ranklatest"], ["最受好评", "rankpoint"]];

function pairs(list) {
    return list.map(it => Array.isArray(it) ? {n: it[0], v: it[1]} : {n: it, v: it});
}

function values(list) {
    return [{n: "全部", v: ""}].concat(pairs(list));
}

function years(list, earlier) {
    return values(list).concat([{n: "更早", v: earlier}]);
}

const FILTERS = {
    "1": [
        {key: "类型", name: "类型", value: values(MOVIE_TYPES)},
        {key: "地区", name: "地区", value: values(MOVIE_AREAS)},
        {key: "年代", name: "年代", value: years(YEARS_STD, "lt_year")},
        {key: "排序", name: "排序", value: pairs(RANKS)}
    ],
    "2": [
        {key: "类型", name: "类型", value: values(TV_TYPES)},
        {key: "地区", name: "地区", value: values(TV_AREAS)},
        {key: "年代", name: "年代", value: years(YEARS_STD, "lt_year")},
        {key: "排序", name: "排序", value: pairs(RANKS)}
    ],
    "3": [
        {key: "类型", name: "类型", value: values(SHOW_TYPES)},
        {key: "地区", name: "地区", value: values(SHOW_AREAS)},
        {key: "排序", name: "排序", value: pairs(RANKS.slice(0, 2))}
    ],
    "4": [
        {key: "类型", name: "类型", value: values(ANIME_TYPES)},
        {key: "地区", name: "地区", value: values(ANIME_AREAS)},
        {key: "年代", name: "年代", value: years(YEARS_ANIME, "更早")},
        {key: "排序", name: "排序", value: pairs(RANKS.slice(0, 2))}
    ]
};

function pick(ext, key) {
    const value = ext && ext[key];
    return value == null ? "" : String(value);
}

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
            filters: FILTERS,
            list: rows.map(it => card((it.cat || 1) + "|" + it.ent_id, it.title, it.cover, it.comment))
        };
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg, filter, extend) {
        const page = parseInt(pg, 10) || 1;
        const ext = extend || {};
        let url = WEB + "/v1/filter/list?catid=" + tid + "&size=35&pageno=" + page;
        const rank = pick(ext, "排序");
        const cat = pick(ext, "类型");
        const year = pick(ext, "年代");
        const area = pick(ext, "地区");
        if (rank) url += "&rank=" + encodeURIComponent(rank);
        if (cat) url += "&cat=" + encodeURIComponent(cat);
        if (year) url += "&year=" + encodeURIComponent(year);
        if (area) url += "&area=" + encodeURIComponent(area);
        const d = await getJSON(url, opts());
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
