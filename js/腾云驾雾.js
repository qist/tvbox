import {dual, getJSON, http} from "../lib/dual.js";

const MVL = "https://pbaccess.video.qq.com/trpc.multi_vector_layout.mvl_controller.MVLPageHTTPService/getMVLPage?&vversion_platform=18";
const VINFO = "https://node.video.qq.com/x/api/float_vinfo2?cid=";
const UNION = "https://union.video.qq.com/fcgi-bin/data?otype=json&tid=1804&appid=20001238&appkey=6c03bbe9658448a4&union_platform=1&idlist=";
const SEARCH = "https://pbaccess.video.qq.com/trpc.videosearch.mobile_search.MultiTerminalSearch/MbSearch?vplatform=2";
const WEB = "https://v.qq.com";
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36";

const CLASSES = [
    {type_id: "movie", type_name: "电影"},
    {type_id: "tv", type_name: "电视剧"},
    {type_id: "mini_series", type_name: "短剧"},
    {type_id: "variety", type_name: "综艺"},
    {type_id: "cartoon", type_name: "动漫"},
    {type_id: "child", type_name: "少儿"},
    {type_id: "doco", type_name: "纪录片"}
];

const CHANNELS = {
    movie: "100173",
    tv: "100113",
    mini_series: "120188",
    variety: "100109",
    cartoon: "100119",
    child: "100150",
    doco: "100105"
};

const FILTERS = {
    "choice": [
        {
            "key": "sort",
            "name": "排序",
            "value": [
                {
                    "n": "最热",
                    "v": "75"
                },
                {
                    "n": "最新",
                    "v": "83"
                },
                {
                    "n": "好评",
                    "v": "81"
                }
            ]
        },
        {
            "key": "iyear",
            "name": "年代",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "2026",
                    "v": "2026"
                },
                {
                    "n": "2025",
                    "v": "2025"
                },
                {
                    "n": "2024",
                    "v": "2024"
                },
                {
                    "n": "2023",
                    "v": "2023"
                },
                {
                    "n": "2022",
                    "v": "2022"
                },
                {
                    "n": "2021",
                    "v": "2021"
                },
                {
                    "n": "2020",
                    "v": "2020"
                },
                {
                    "n": "2019",
                    "v": "2019"
                },
                {
                    "n": "2018",
                    "v": "2018"
                },
                {
                    "n": "2017",
                    "v": "2017"
                },
                {
                    "n": "2016",
                    "v": "2016"
                },
                {
                    "n": "2015",
                    "v": "2015"
                }
            ]
        }
    ],
    "tv": [
        {
            "key": "sort",
            "name": "排序",
            "value": [
                {
                    "n": "最热",
                    "v": "75"
                },
                {
                    "n": "最新",
                    "v": "79"
                },
                {
                    "n": "好评",
                    "v": "16"
                }
            ]
        },
        {
            "key": "feature",
            "name": "类型",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "爱情",
                    "v": "1"
                },
                {
                    "n": "古装",
                    "v": "2"
                },
                {
                    "n": "悬疑",
                    "v": "3"
                },
                {
                    "n": "都市",
                    "v": "4"
                },
                {
                    "n": "家庭",
                    "v": "5"
                },
                {
                    "n": "喜剧",
                    "v": "6"
                },
                {
                    "n": "传奇",
                    "v": "7"
                },
                {
                    "n": "武侠",
                    "v": "8"
                },
                {
                    "n": "军旅",
                    "v": "9"
                },
                {
                    "n": "权谋",
                    "v": "10"
                },
                {
                    "n": "革命",
                    "v": "11"
                },
                {
                    "n": "现实",
                    "v": "13"
                },
                {
                    "n": "青春",
                    "v": "14"
                },
                {
                    "n": "猎奇",
                    "v": "15"
                },
                {
                    "n": "科幻",
                    "v": "16"
                },
                {
                    "n": "竞技",
                    "v": "17"
                },
                {
                    "n": "玄幻",
                    "v": "18"
                }
            ]
        },
        {
            "key": "iyear",
            "name": "年代",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "2026",
                    "v": "2026"
                },
                {
                    "n": "2025",
                    "v": "2025"
                },
                {
                    "n": "2024",
                    "v": "2024"
                },
                {
                    "n": "2023",
                    "v": "2023"
                },
                {
                    "n": "2022",
                    "v": "2022"
                },
                {
                    "n": "2021",
                    "v": "2021"
                },
                {
                    "n": "2020",
                    "v": "2020"
                },
                {
                    "n": "2019",
                    "v": "2019"
                },
                {
                    "n": "2018",
                    "v": "2018"
                },
                {
                    "n": "2017",
                    "v": "2017"
                },
                {
                    "n": "2016",
                    "v": "2016"
                },
                {
                    "n": "2015",
                    "v": "2015"
                }
            ]
        }
    ],
    "movie": [
        {
            "key": "sort",
            "name": "排序",
            "value": [
                {
                    "n": "最热",
                    "v": "75"
                },
                {
                    "n": "最新",
                    "v": "83"
                },
                {
                    "n": "好评",
                    "v": "81"
                }
            ]
        },
        {
            "key": "type",
            "name": "类型",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "犯罪",
                    "v": "4"
                },
                {
                    "n": "励志",
                    "v": "2"
                },
                {
                    "n": "喜剧",
                    "v": "100004"
                },
                {
                    "n": "热血",
                    "v": "100061"
                },
                {
                    "n": "悬疑",
                    "v": "100009"
                },
                {
                    "n": "爱情",
                    "v": "100005"
                },
                {
                    "n": "科幻",
                    "v": "100012"
                },
                {
                    "n": "恐怖",
                    "v": "100010"
                },
                {
                    "n": "动画",
                    "v": "100015"
                },
                {
                    "n": "战争",
                    "v": "100006"
                },
                {
                    "n": "家庭",
                    "v": "100017"
                },
                {
                    "n": "剧情",
                    "v": "100022"
                },
                {
                    "n": "奇幻",
                    "v": "100016"
                },
                {
                    "n": "武侠",
                    "v": "100011"
                },
                {
                    "n": "历史",
                    "v": "100021"
                },
                {
                    "n": "老片",
                    "v": "100013"
                },
                {
                    "n": "西部",
                    "v": "3"
                },
                {
                    "n": "记录片",
                    "v": "100020"
                }
            ]
        },
        {
            "key": "year",
            "name": "年代",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "2026",
                    "v": "2026"
                },
                {
                    "n": "2025",
                    "v": "2025"
                },
                {
                    "n": "2024",
                    "v": "2024"
                },
                {
                    "n": "2023",
                    "v": "2023"
                },
                {
                    "n": "2022",
                    "v": "2022"
                },
                {
                    "n": "2021",
                    "v": "2021"
                },
                {
                    "n": "2020",
                    "v": "2020"
                },
                {
                    "n": "2019",
                    "v": "2019"
                },
                {
                    "n": "2018",
                    "v": "2018"
                },
                {
                    "n": "2017",
                    "v": "2017"
                },
                {
                    "n": "2016",
                    "v": "2016"
                },
                {
                    "n": "2015",
                    "v": "2015"
                }
            ]
        }
    ],
    "variety": [
        {
            "key": "sort",
            "name": "排序",
            "value": [
                {
                    "n": "最热",
                    "v": "75"
                },
                {
                    "n": "最新",
                    "v": "23"
                }
            ]
        },
        {
            "key": "iyear",
            "name": "年代",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "2026",
                    "v": "2026"
                },
                {
                    "n": "2025",
                    "v": "2025"
                },
                {
                    "n": "2024",
                    "v": "2024"
                },
                {
                    "n": "2023",
                    "v": "2023"
                },
                {
                    "n": "2022",
                    "v": "2022"
                },
                {
                    "n": "2021",
                    "v": "2021"
                },
                {
                    "n": "2020",
                    "v": "2020"
                },
                {
                    "n": "2019",
                    "v": "2019"
                },
                {
                    "n": "2018",
                    "v": "2018"
                },
                {
                    "n": "2017",
                    "v": "2017"
                },
                {
                    "n": "2016",
                    "v": "2016"
                },
                {
                    "n": "2015",
                    "v": "2015"
                }
            ]
        }
    ],
    "cartoon": [
        {
            "key": "sort",
            "name": "排序",
            "value": [
                {
                    "n": "最热",
                    "v": "75"
                },
                {
                    "n": "最新",
                    "v": "83"
                },
                {
                    "n": "好评",
                    "v": "81"
                }
            ]
        },
        {
            "key": "area",
            "name": "地区",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "内地",
                    "v": "1"
                },
                {
                    "n": "日本",
                    "v": "2"
                },
                {
                    "n": "欧美",
                    "v": "3"
                },
                {
                    "n": "其他",
                    "v": "4"
                }
            ]
        },
        {
            "key": "type",
            "name": "类型",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "玄幻",
                    "v": "9"
                },
                {
                    "n": "科幻",
                    "v": "4"
                },
                {
                    "n": "武侠",
                    "v": "13"
                },
                {
                    "n": "冒险",
                    "v": "3"
                },
                {
                    "n": "战斗",
                    "v": "5"
                },
                {
                    "n": "搞笑",
                    "v": "1"
                },
                {
                    "n": "恋爱",
                    "v": "7"
                },
                {
                    "n": "魔幻",
                    "v": "6"
                },
                {
                    "n": "竞技",
                    "v": "20"
                },
                {
                    "n": "悬疑",
                    "v": "17"
                },
                {
                    "n": "日常",
                    "v": "15"
                },
                {
                    "n": "校园",
                    "v": "16"
                },
                {
                    "n": "真人",
                    "v": "18"
                },
                {
                    "n": "推理",
                    "v": "14"
                },
                {
                    "n": "历史",
                    "v": "19"
                },
                {
                    "n": "经典",
                    "v": "3"
                },
                {
                    "n": "其他",
                    "v": "12"
                }
            ]
        },
        {
            "key": "iyear",
            "name": "年代",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "2026",
                    "v": "2026"
                },
                {
                    "n": "2025",
                    "v": "2025"
                },
                {
                    "n": "2024",
                    "v": "2024"
                },
                {
                    "n": "2023",
                    "v": "2023"
                },
                {
                    "n": "2022",
                    "v": "2022"
                },
                {
                    "n": "2021",
                    "v": "2021"
                },
                {
                    "n": "2020",
                    "v": "2020"
                },
                {
                    "n": "2019",
                    "v": "2019"
                },
                {
                    "n": "2018",
                    "v": "2018"
                },
                {
                    "n": "2017",
                    "v": "2017"
                },
                {
                    "n": "2016",
                    "v": "2016"
                },
                {
                    "n": "2015",
                    "v": "2015"
                }
            ]
        }
    ],
    "child": [
        {
            "key": "sort",
            "name": "排序",
            "value": [
                {
                    "n": "最热",
                    "v": "75"
                },
                {
                    "n": "最新",
                    "v": "76"
                },
                {
                    "n": "好评",
                    "v": "20"
                }
            ]
        },
        {
            "key": "sex",
            "name": "性别",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "女孩",
                    "v": "1"
                },
                {
                    "n": "男孩",
                    "v": "2"
                }
            ]
        },
        {
            "key": "area",
            "name": "地区",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "内地",
                    "v": "3"
                },
                {
                    "n": "日本",
                    "v": "2"
                },
                {
                    "n": "其他",
                    "v": "1"
                }
            ]
        },
        {
            "key": "iyear",
            "name": "年龄段",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "0-3岁",
                    "v": "1"
                },
                {
                    "n": "4-6岁",
                    "v": "2"
                },
                {
                    "n": "7-9岁",
                    "v": "3"
                },
                {
                    "n": "10岁以上",
                    "v": "4"
                },
                {
                    "n": "全年龄段",
                    "v": "7"
                }
            ]
        }
    ],
    "doco": [
        {
            "key": "sort",
            "name": "排序",
            "value": [
                {
                    "n": "最热",
                    "v": "75"
                },
                {
                    "n": "最新",
                    "v": "74"
                }
            ]
        },
        {
            "key": "itrailer",
            "name": "出品方",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "BBC",
                    "v": "1"
                },
                {
                    "n": "国家地理",
                    "v": "4"
                },
                {
                    "n": "HBO",
                    "v": "3175"
                },
                {
                    "n": "NHK",
                    "v": "2"
                },
                {
                    "n": "历史频道",
                    "v": "7"
                },
                {
                    "n": "ITV",
                    "v": "3530"
                },
                {
                    "n": "探索频道",
                    "v": "3174"
                },
                {
                    "n": "ZDF",
                    "v": "3176"
                },
                {
                    "n": "腾讯自制",
                    "v": "15"
                },
                {
                    "n": "合作机构",
                    "v": "6"
                },
                {
                    "n": "其他",
                    "v": "5"
                }
            ]
        },
        {
            "key": "type",
            "name": "类型",
            "value": [
                {
                    "n": "全部",
                    "v": "-1"
                },
                {
                    "n": "自然",
                    "v": "4"
                },
                {
                    "n": "美食",
                    "v": "10"
                },
                {
                    "n": "社会",
                    "v": "3"
                },
                {
                    "n": "人文",
                    "v": "6"
                },
                {
                    "n": "历史",
                    "v": "1"
                },
                {
                    "n": "军事",
                    "v": "2"
                },
                {
                    "n": "科技",
                    "v": "8"
                },
                {
                    "n": "财经",
                    "v": "14"
                },
                {
                    "n": "探险",
                    "v": "15"
                },
                {
                    "n": "罪案",
                    "v": "7"
                },
                {
                    "n": "竞技",
                    "v": "12"
                },
                {
                    "n": "旅游",
                    "v": "11"
                }
            ]
        }
    ],
    "mini_series": [
        {
            "key": "prefer",
            "name": "频道",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "女频",
                    "v": "1"
                },
                {
                    "n": "男频",
                    "v": "2"
                }
            ]
        },
        {
            "key": "identity",
            "name": "身份",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "总裁",
                    "v": "1"
                },
                {
                    "n": "大女主",
                    "v": "2"
                },
                {
                    "n": "萌娃",
                    "v": "4"
                }
            ]
        },
        {
            "key": "attraction",
            "name": "看点",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "先婚后爱",
                    "v": "1"
                },
                {
                    "n": "颜值逆袭",
                    "v": "45"
                }
            ]
        },
        {
            "key": "story",
            "name": "题材",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "都市奇幻",
                    "v": "3"
                }
            ]
        }
    ]
};

const FILTER_KEY_MAP = {type: "itype", year: "iyear", area: "iarea", feature: "itype", sex: "gender"};

const API_HEADERS = {
    "User-Agent": UA,
    "Content-Type": "application/json",
    "Origin": WEB,
    "Referer": WEB + "/tv-series-list/v-index.html"
};

function opts(headers) {
    return {headers: Object.assign({"User-Agent": UA}, headers || {})};
}

async function postJSON(url, body, headers) {
    const text = await http(url, {
        method: "POST",
        body: JSON.stringify(body),
        headers: Object.assign({"User-Agent": UA, "Content-Type": "application/json"}, headers || {})
    });
    return JSON.parse(text);
}

function pic(url) {
    if (!url) return "";
    url = String(url);
    return url.indexOf("http://") === 0 ? "https://" + url.slice(7) : url;
}

function flatten(value) {
    if (Array.isArray(value)) return value.map(flatten).filter(Boolean).join(",");
    return value == null ? "" : String(value);
}

function filterParams(ext) {
    const parts = [];
    const used = {};
    const source = ext || {};
    for (const key in source) {
        const value = source[key];
        if (value === undefined || value === null || value === "" || value === "-1") continue;
        const mapped = FILTER_KEY_MAP[key] || key;
        if (used[mapped]) continue;
        used[mapped] = true;
        parts.push(mapped + "=" + value);
    }
    if (!used["sort"]) parts.push("sort=75");
    return parts.join("&");
}

function labelOf(p) {
    try {
        if (p.chnlist_search_label) {
            const m = typeof p.chnlist_search_label === "string" ? JSON.parse(p.chnlist_search_label) : p.chnlist_search_label;
            if (m && m.length > 0) return m[0].label || "";
        }
    } catch (e) {
    }
    return p.main_genre || p.area_name || "";
}

function collectCards(value, out) {
    if (!value || typeof value !== "object") return;
    if (Array.isArray(value)) {
        for (const item of value) collectCards(item, out);
        return;
    }
    const p = value.params;
    if (p && typeof p === "object" && p.cid) {
        const name = p.title || p.name || "";
        if (name) {
            const img = p.new_pic_vt || p.new_pic_hz || p.image_url || p.pic || p.cover || "";
            out.push({
                vod_id: String(p.cid),
                vod_name: name,
                vod_pic: pic(img),
                vod_remarks: labelOf(p)
            });
        }
    }
    for (const key in value) collectCards(value[key], out);
}

async function unionFields(ids) {
    if (!ids || !ids.length) return [];
    const text = await http(UNION + ids.join(","), opts({"Referer": WEB + "/"}));
    const match = String(text).match(/QZOutputJson=([\s\S]*?);?\s*$/);
    if (!match) return [];
    const data = JSON.parse(match[1]);
    return (data.results || []).map(it => it.fields || {});
}

function isMainContent(title) {
    if (!title) return false;
    if (title.indexOf("<em>") >= 0 || title.indexOf("</em>") >= 0) return false;
    const words = ["：", "#", "特辑", '"', "剪辑", "片花", "独家", "专访", "纯享", "制作", "幕后", "宣传", "MV", "主题曲", "插曲", "彩蛋", "精彩", "集锦", "盘点", "回顾", "解说", "评测", "反应", "reaction"];
    return !words.some(word => title.indexOf(word) >= 0);
}

function isQQPlatform(sites) {
    if (!sites || !Array.isArray(sites)) return true;
    return sites.some(site => site.enName && String(site.enName).toLowerCase() === "qq");
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            const data = await this.categoryContent("movie", "1", false, {});
            list = data.list || [];
        } catch (e) {
        }
        return {class: CLASSES, filters: FILTERS, list: list};
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg, filter, extend) {
        const page = parseInt(pg, 10) || 1;
        const channel = CHANNELS[tid] || tid;
        const params = filterParams(extend || {});
        let context = null;
        let data = {};
        for (let i = 1; i <= page; i++) {
            const body = {
                page_params: {
                    channel_id: channel,
                    filter_params: params,
                    page_id: "channel_list",
                    page_type: "operation"
                },
                page_context: context || null
            };
            const resp = await postJSON(MVL, body, API_HEADERS);
            data = (resp && resp.data) || {};
            context = data.page_context || null;
            if (!context && i < page) break;
        }
        const rows = [];
        collectCards(data.modules || data, rows);
        const seen = {};
        const list = [];
        for (const item of rows) {
            if (seen[item.vod_id]) continue;
            seen[item.vod_id] = true;
            list.push(item);
        }
        return {
            page: page,
            pagecount: data.has_next_page ? page + 1 : page,
            limit: list.length,
            total: list.length,
            list: list
        };
    },

    async searchContent(wd, quick, pg) {
        const page = parseInt(pg, 10) || 1;
        const body = {
            version: "25042201",
            clientType: 1,
            filterValue: "",
            uuid: "B1E50847-D25F-4C4B-BBA0-36F0093487F6",
            retry: 0,
            query: wd,
            pagenum: Math.max(page - 1, 0),
            isPrefetch: true,
            pagesize: 30,
            queryFrom: 0,
            searchDatakey: "",
            transInfo: "",
            isneedQc: true,
            preQid: "",
            adClientInfo: "",
            extraInfo: {
                isNewMarkLabel: "1",
                multi_terminal_pc: "1",
                themeType: "1",
                sugRelatedIds: "{}",
                appVersion: ""
            }
        };
        const data = await postJSON(SEARCH, body, {
            "Origin": WEB,
            "Referer": WEB + "/"
        });
        const rows = [];
        const seen = {};
        const process = list => {
            for (const item of list || []) {
                const vi = item.videoInfo || {};
                const id = (item.doc || {}).id;
                if (!id || !vi.title) continue;
                if (!isMainContent(vi.title) || !isQQPlatform(vi.playSites)) continue;
                if (!Object.keys(vi.episodeSites || {}).length) continue;
                if (seen[id]) continue;
                seen[id] = true;
                rows.push({
                    vod_id: String(id),
                    vod_name: vi.title,
                    vod_pic: pic(vi.imgUrl),
                    vod_remarks: vi.secondLine || ""
                });
            }
        };
        const root = (data && data.data) || {};
        process((root.normalList || {}).itemList);
        for (const box of root.areaBoxList || []) process(box.itemList);
        return {page: page, pagecount: 1, limit: rows.length, total: rows.length, list: rows};
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        const cid = raw.split("$").pop();
        const data = await getJSON(VINFO + encodeURIComponent(cid), opts({"Referer": WEB + "/"}));
        const c = data.c || {};
        const vids = c.video_ids || [];
        const rows = [];
        if (vids.length === 1) {
            const vid = vids[0];
            let title = "正片播放";
            try {
                const fields = await unionFields([vid]);
                if (fields.length > 0) title = fields[0].title || title;
            } catch (e) {
            }
            rows.push({title: title, url: WEB + "/x/cover/" + cid + "/" + vid + ".html", type: ""});
        } else if (vids.length > 1) {
            for (let i = 0; i < vids.length; i += 30) {
                const fields = await unionFields(vids.slice(i, i + 30));
                for (const f of fields) {
                    rows.push({
                        title: f.title || "",
                        url: WEB + "/x/cover/" + cid + "/" + (f.vid || "") + ".html",
                        type: f.category_map && f.category_map.length > 1 ? f.category_map[1] : ""
                    });
                }
            }
        }

        const ygWords = ["预告", "花絮", "片花", "特辑", "幕后", "采访", "制作", "MV", "主题曲"];
        const isYg = type => type && ygWords.some(word => type.indexOf(word) >= 0);
        const zp = rows.filter(it => !isYg(it.type));
        const yg = rows.filter(it => isYg(it.type));
        const from = [];
        const urls = [];
        if (zp.length) {
            from.push("正片");
            urls.push(zp.map(it => it.title + "$" + it.url).join("#"));
        }
        if (yg.length) {
            const groups = [
                ["预告", it => it.type.indexOf("预告") >= 0],
                ["花絮片花", it => it.type.indexOf("花絮") >= 0 || it.type.indexOf("片花") >= 0],
                ["特辑", it => it.type.indexOf("特辑") >= 0 || it.type.indexOf("幕后") >= 0]
            ];
            for (const [name, test] of groups) {
                const group = yg.filter(test);
                if (group.length) {
                    from.push(name);
                    urls.push(group.map(it => it.title + "$" + it.url).join("#"));
                }
            }
        }

        return {
            list: [{
                vod_id: raw,
                vod_name: c.title || "",
                vod_pic: pic(c.pic),
                type_name: flatten(data.typ),
                vod_year: String(c.year || ""),
                vod_area: "",
                vod_actor: flatten(data.nam),
                vod_director: "",
                vod_content: c.description || "",
                vod_remarks: data.rec || "",
                vod_play_from: from.join("$$$"),
                vod_play_url: urls.join("$$$")
            }]
        };
    },

    async playerContent(flag, id) {
        return {parse: 0, jx: 1, url: String(id || "").split("?")[0]};
    }
};

export default dual(logic);
