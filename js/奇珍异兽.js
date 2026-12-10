import {dual, getJSON} from "../lib/dual.js";

const API = "https://pcw-api.iqiyi.com";
const SEARCH = "https://search.video.iqiyi.com/o";
const WEB = "https://www.iqiyi.com";
const PC_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36";
const MOBILE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1";

const CLASSES = [
    {type_id: "2", type_name: "电视剧"},
    {type_id: "35", type_name: "短剧"},
    {type_id: "1", type_name: "电影"},
    {type_id: "6", type_name: "综艺"},
    {type_id: "15", type_name: "少儿"},
    {type_id: "4", type_name: "动漫"},
    {type_id: "37", type_name: "漫剧"},
    {type_id: "3", type_name: "纪录片"},
    {type_id: "31", type_name: "知识"}
];

const FILTERS = {
    "1": [
        {
            "key": "mode",
            "name": "综合排序",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "热播榜",
                    "v": 11
                },
                {
                    "n": "好评榜",
                    "v": 8
                },
                {
                    "n": "新上线",
                    "v": 4
                }
            ]
        },
        {
            "key": "three_category_id",
            "name": "类型",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "喜剧",
                    "v": 8
                },
                {
                    "n": "爱情",
                    "v": 6
                },
                {
                    "n": "动作",
                    "v": 11
                },
                {
                    "n": "悬疑",
                    "v": 289
                },
                {
                    "n": "科幻",
                    "v": 9
                },
                {
                    "n": "恐怖",
                    "v": 10
                },
                {
                    "n": "犯罪",
                    "v": 291
                },
                {
                    "n": "战争",
                    "v": 7
                },
                {
                    "n": "动画",
                    "v": 12
                },
                {
                    "n": "奇幻",
                    "v": 1284
                },
                {
                    "n": "枪战",
                    "v": 131
                },
                {
                    "n": "惊悚",
                    "v": 128
                },
                {
                    "n": "青春",
                    "v": 130
                },
                {
                    "n": "家庭",
                    "v": 27356
                }
            ]
        },
        {
            "key": "region",
            "name": "地区",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "华语",
                    "v": 1
                },
                {
                    "n": "香港地区",
                    "v": 28997
                },
                {
                    "n": "美国",
                    "v": 2
                },
                {
                    "n": "欧洲",
                    "v": 3
                },
                {
                    "n": "韩国",
                    "v": 4
                },
                {
                    "n": "日本",
                    "v": 308
                },
                {
                    "n": "泰国",
                    "v": 1115
                },
                {
                    "n": "印度",
                    "v": 28999
                },
                {
                    "n": "其它",
                    "v": 5
                }
            ]
        },
        {
            "key": "year",
            "name": "全部年份",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "2026",
                    "v": 2026
                },
                {
                    "n": "2025",
                    "v": 2025
                },
                {
                    "n": "2024",
                    "v": 2024
                },
                {
                    "n": "2023",
                    "v": 2023
                },
                {
                    "n": "2022",
                    "v": 2022
                },
                {
                    "n": "2021",
                    "v": 2021
                },
                {
                    "n": "2020",
                    "v": 2020
                },
                {
                    "n": "2019",
                    "v": 2019
                },
                {
                    "n": "2018",
                    "v": 2018
                },
                {
                    "n": "2017",
                    "v": 2017
                },
                {
                    "n": "2016-2011",
                    "v": "2011_2016"
                },
                {
                    "n": "2010-2000",
                    "v": "2000_2010"
                },
                {
                    "n": "90年代",
                    "v": "1990_1999"
                },
                {
                    "n": "80年代",
                    "v": "1980_1989"
                },
                {
                    "n": "更早",
                    "v": "1964_1979"
                }
            ]
        },
        {
            "key": "is_purchase",
            "name": "全部资费",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "免费",
                    "v": 0
                },
                {
                    "n": "会员",
                    "v": 1
                },
                {
                    "n": "付费",
                    "v": 2
                }
            ]
        }
    ],
    "2": [
        {
            "key": "mode",
            "name": "综合排序",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "热播榜",
                    "v": 11
                },
                {
                    "n": "好评榜",
                    "v": 8
                },
                {
                    "n": "新上线",
                    "v": 4
                }
            ]
        },
        {
            "key": "three_category_id",
            "name": "类型",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "古装",
                    "v": 24
                },
                {
                    "n": "言情",
                    "v": 20
                },
                {
                    "n": "都市",
                    "v": 24064
                },
                {
                    "n": "悬疑",
                    "v": 32
                },
                {
                    "n": "武侠",
                    "v": 23
                },
                {
                    "n": "家庭",
                    "v": 1654
                },
                {
                    "n": "喜剧",
                    "v": 135
                },
                {
                    "n": "战争",
                    "v": 27916
                },
                {
                    "n": "军旅",
                    "v": 1655
                },
                {
                    "n": "谍战",
                    "v": 290
                },
                {
                    "n": "偶像",
                    "v": 30
                },
                {
                    "n": "青春",
                    "v": 1653
                },
                {
                    "n": "罪案",
                    "v": 149
                },
                {
                    "n": "历史",
                    "v": 21
                },
                {
                    "n": "年代",
                    "v": 27
                },
                {
                    "n": "科幻",
                    "v": 34
                },
                {
                    "n": "奇幻",
                    "v": 27881
                },
                {
                    "n": "剧情",
                    "v": 24063
                },
                {
                    "n": "农村",
                    "v": 29
                },
                {
                    "n": "宫廷",
                    "v": 139
                },
                {
                    "n": "商战",
                    "v": 140
                }
            ]
        },
        {
            "key": "region",
            "name": "地区",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "内地",
                    "v": 15
                },
                {
                    "n": "中国台湾",
                    "v": 1117
                },
                {
                    "n": "美国",
                    "v": 18
                }
            ]
        },
        {
            "key": "year",
            "name": "全部年份",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "2026",
                    "v": 2026
                },
                {
                    "n": "2025",
                    "v": 2025
                },
                {
                    "n": "2024",
                    "v": 2024
                },
                {
                    "n": "2023",
                    "v": 2023
                },
                {
                    "n": "2022",
                    "v": 2022
                },
                {
                    "n": "2021",
                    "v": 2021
                },
                {
                    "n": "2020",
                    "v": 2020
                },
                {
                    "n": "2019",
                    "v": 2019
                },
                {
                    "n": "2018",
                    "v": 2018
                },
                {
                    "n": "2017",
                    "v": 2017
                },
                {
                    "n": "2016-2011",
                    "v": "2011_2016"
                },
                {
                    "n": "2010-2000",
                    "v": "2000_2010"
                },
                {
                    "n": "90年代",
                    "v": "1990_1999"
                },
                {
                    "n": "80年代",
                    "v": "1980_1989"
                },
                {
                    "n": "更早",
                    "v": "1964_1979"
                }
            ]
        },
        {
            "key": "is_purchase",
            "name": "全部资费",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "免费",
                    "v": 0
                },
                {
                    "n": "会员",
                    "v": 1
                },
                {
                    "n": "付费",
                    "v": 2
                }
            ]
        }
    ],
    "3": [
        {
            "key": "mode",
            "name": "综合排序",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "热播榜",
                    "v": 11
                },
                {
                    "n": "好评榜",
                    "v": 8
                },
                {
                    "n": "新上线",
                    "v": 4
                }
            ]
        },
        {
            "key": "three_category_id",
            "name": "类型",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "人文",
                    "v": 70
                },
                {
                    "n": "历史",
                    "v": 74
                },
                {
                    "n": "军事",
                    "v": 72
                },
                {
                    "n": "自然",
                    "v": 33933
                },
                {
                    "n": "探险",
                    "v": 73
                },
                {
                    "n": "社会",
                    "v": 71
                },
                {
                    "n": "美食",
                    "v": 33908
                },
                {
                    "n": "科技",
                    "v": 28119
                }
            ]
        },
        {
            "key": "region",
            "name": "地区",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "国内",
                    "v": 20323
                },
                {
                    "n": "国外",
                    "v": 20324
                }
            ]
        },
        {
            "key": "year",
            "name": "全部年份",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "2026",
                    "v": 2026
                },
                {
                    "n": "2025",
                    "v": 2025
                },
                {
                    "n": "2024",
                    "v": 2024
                },
                {
                    "n": "2023",
                    "v": 2023
                },
                {
                    "n": "2022",
                    "v": 2022
                },
                {
                    "n": "2021",
                    "v": 2021
                },
                {
                    "n": "2020",
                    "v": 2020
                },
                {
                    "n": "2019",
                    "v": 2019
                },
                {
                    "n": "2018",
                    "v": 2018
                },
                {
                    "n": "2017",
                    "v": 2017
                },
                {
                    "n": "2016-2011",
                    "v": "2011_2016"
                },
                {
                    "n": "2010-2000",
                    "v": "2000_2010"
                },
                {
                    "n": "90年代",
                    "v": "1990_1999"
                },
                {
                    "n": "80年代",
                    "v": "1980_1989"
                },
                {
                    "n": "更早",
                    "v": "1964_1979"
                }
            ]
        },
        {
            "key": "is_purchase",
            "name": "全部资费",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "免费",
                    "v": 0
                },
                {
                    "n": "会员",
                    "v": 1
                },
                {
                    "n": "付费",
                    "v": 2
                }
            ]
        }
    ],
    "4": [
        {
            "key": "mode",
            "name": "综合排序",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "热播榜",
                    "v": 11
                },
                {
                    "n": "好评榜",
                    "v": 8
                },
                {
                    "n": "新上线",
                    "v": 4
                }
            ]
        },
        {
            "key": "three_category_id",
            "name": "类型",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "热血",
                    "v": 30232
                },
                {
                    "n": "搞笑",
                    "v": 30230
                },
                {
                    "n": "恋爱",
                    "v": 30243
                },
                {
                    "n": "冒险",
                    "v": 30267
                },
                {
                    "n": "校园",
                    "v": 30249
                },
                {
                    "n": "科幻",
                    "v": 30245
                }
            ]
        },
        {
            "key": "region",
            "name": "地区",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "中国大陆",
                    "v": 37
                },
                {
                    "n": "日本",
                    "v": 38
                },
                {
                    "n": "欧美",
                    "v": 39
                },
                {
                    "n": "其它",
                    "v": 40
                }
            ]
        },
        {
            "key": "year",
            "name": "全部年份",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "2026",
                    "v": 2026
                },
                {
                    "n": "2025",
                    "v": 2025
                },
                {
                    "n": "2024",
                    "v": 2024
                },
                {
                    "n": "2023",
                    "v": 2023
                },
                {
                    "n": "2022",
                    "v": 2022
                },
                {
                    "n": "2021",
                    "v": 2021
                },
                {
                    "n": "2020",
                    "v": 2020
                },
                {
                    "n": "2019",
                    "v": 2019
                },
                {
                    "n": "2018",
                    "v": 2018
                },
                {
                    "n": "2017",
                    "v": 2017
                },
                {
                    "n": "2016-2011",
                    "v": "2011_2016"
                },
                {
                    "n": "2010-2000",
                    "v": "2000_2010"
                },
                {
                    "n": "90年代",
                    "v": "1990_1999"
                },
                {
                    "n": "80年代",
                    "v": "1980_1989"
                }
            ]
        },
        {
            "key": "is_purchase",
            "name": "全部资费",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "免费",
                    "v": 0
                },
                {
                    "n": "会员",
                    "v": 1
                },
                {
                    "n": "付费",
                    "v": 2
                }
            ]
        }
    ],
    "6": [
        {
            "key": "mode",
            "name": "综合排序",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "热播榜",
                    "v": 11
                },
                {
                    "n": "好评榜",
                    "v": 8
                },
                {
                    "n": "新上线",
                    "v": 4
                }
            ]
        },
        {
            "key": "three_category_id",
            "name": "类型",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "真人秀",
                    "v": 2224
                },
                {
                    "n": "脱口秀",
                    "v": 2118
                },
                {
                    "n": "晚会",
                    "v": 292
                },
                {
                    "n": "音乐",
                    "v": 33163
                },
                {
                    "n": "舞蹈",
                    "v": 33172
                },
                {
                    "n": "竞技",
                    "v": 30278
                }
            ]
        },
        {
            "key": "region",
            "name": "地区",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "内地",
                    "v": 151
                }
            ]
        },
        {
            "key": "year",
            "name": "全部年份",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "2026",
                    "v": 2026
                },
                {
                    "n": "2025",
                    "v": 2025
                },
                {
                    "n": "2024",
                    "v": 2024
                },
                {
                    "n": "2023",
                    "v": 2023
                },
                {
                    "n": "2022",
                    "v": 2022
                },
                {
                    "n": "2021",
                    "v": 2021
                },
                {
                    "n": "2020",
                    "v": 2020
                },
                {
                    "n": "2019",
                    "v": 2019
                },
                {
                    "n": "2018",
                    "v": 2018
                },
                {
                    "n": "2017",
                    "v": 2017
                },
                {
                    "n": "2016-2011",
                    "v": "2011_2016"
                },
                {
                    "n": "2010-2000",
                    "v": "2000_2010"
                },
                {
                    "n": "90年代",
                    "v": "1990_1999"
                },
                {
                    "n": "80年代",
                    "v": "1980_1989"
                }
            ]
        },
        {
            "key": "is_purchase",
            "name": "全部资费",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "免费",
                    "v": 0
                },
                {
                    "n": "会员",
                    "v": 1
                },
                {
                    "n": "付费",
                    "v": 2
                }
            ]
        }
    ],
    "15": [
        {
            "key": "mode",
            "name": "综合排序",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "热播榜",
                    "v": 11
                },
                {
                    "n": "好评榜",
                    "v": 8
                },
                {
                    "n": "新上线",
                    "v": 4
                }
            ]
        },
        {
            "key": "is_purchase",
            "name": "全部资费",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "免费",
                    "v": 0
                },
                {
                    "n": "会员",
                    "v": 1
                },
                {
                    "n": "付费",
                    "v": 2
                }
            ]
        }
    ],
    "31": [
        {
            "key": "mode",
            "name": "综合排序",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "热播榜",
                    "v": 11
                },
                {
                    "n": "好评榜",
                    "v": 8
                },
                {
                    "n": "新上线",
                    "v": 4
                }
            ]
        },
        {
            "key": "is_purchase",
            "name": "全部资费",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "免费",
                    "v": 0
                },
                {
                    "n": "会员",
                    "v": 1
                },
                {
                    "n": "付费",
                    "v": 2
                }
            ]
        }
    ],
    "35": [
        {
            "key": "mode",
            "name": "综合排序",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "热播榜",
                    "v": 11
                },
                {
                    "n": "好评榜",
                    "v": 8
                },
                {
                    "n": "新上线",
                    "v": 4
                }
            ]
        },
        {
            "key": "year",
            "name": "全部年份",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "2026",
                    "v": 2026
                },
                {
                    "n": "2025",
                    "v": 2025
                },
                {
                    "n": "2024",
                    "v": 2024
                },
                {
                    "n": "2023",
                    "v": 2023
                },
                {
                    "n": "2022",
                    "v": 2022
                }
            ]
        },
        {
            "key": "is_purchase",
            "name": "全部资费",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "免费",
                    "v": 0
                },
                {
                    "n": "会员",
                    "v": 1
                },
                {
                    "n": "付费",
                    "v": 2
                }
            ]
        }
    ],
    "37": [
        {
            "key": "mode",
            "name": "综合排序",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "热播榜",
                    "v": 11
                },
                {
                    "n": "好评榜",
                    "v": 8
                },
                {
                    "n": "新上线",
                    "v": 4
                }
            ]
        },
        {
            "key": "year",
            "name": "全部年份",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "2026",
                    "v": 2026
                },
                {
                    "n": "2025",
                    "v": 2025
                },
                {
                    "n": "2024",
                    "v": 2024
                },
                {
                    "n": "2023",
                    "v": 2023
                },
                {
                    "n": "2022",
                    "v": 2022
                }
            ]
        },
        {
            "key": "is_purchase",
            "name": "全部资费",
            "value": [
                {
                    "n": "全部",
                    "v": ""
                },
                {
                    "n": "免费",
                    "v": 0
                },
                {
                    "n": "会员",
                    "v": 1
                },
                {
                    "n": "付费",
                    "v": 2
                }
            ]
        }
    ]
};

function opts(ua) {
    return {headers: {"User-Agent": ua || MOBILE_UA, "Referer": WEB + "/"}};
}

function pick(ext, key) {
    const value = ext && ext[key];
    return value == null ? "" : String(value);
}

function pic(url, size) {
    if (!url) return "";
    url = String(url);
    if (url.indexOf("http://") === 0) url = "https://" + url.slice(7);
    if (size && url.indexOf(".jpg") >= 0 && url.indexOf("_390_520") < 0 && url.indexOf("_579_772") < 0) {
        url = url.replace(".jpg", "_" + size + ".jpg?caplist=jpg,webp");
    }
    return url;
}

function remarkOf(item) {
    const score = item.score ? item.score + "分 " : "";
    if (item.channelId === 1) {
        return (score + (item.duration || "")).trim();
    }
    if (item.channelId === 6) {
        return (item.period || "") + "期";
    }
    if ([2, 4, 35, 15, 37].indexOf(item.channelId) >= 0) {
        if (item.latestOrder && item.latestOrder === item.videoCount) return score + item.latestOrder + "集全";
        if (item.videoCount) return score + (item.latestOrder || 0) + "/" + item.videoCount + "集";
        if (item.latestOrder) return "更新至 " + item.latestOrder + "集";
        return item.focus || "";
    }
    if (item.latestOrder) return "更新至 第" + item.latestOrder + "期";
    return item.period || item.focus || "";
}

function cardOf(item, tid) {
    const id = item.albumId || item.tvId;
    if (!id || !item.name) return null;
    return {
        vod_id: tid + "$" + id,
        vod_name: item.name,
        vod_pic: pic(item.imageUrl, "390_520"),
        vod_remarks: remarkOf(item)
    };
}

function categoryUrl(tid, page, ext) {
    let url = API + "/search/recommend/list?channel_id=" + tid + "&data_type=1&page_id=" + page + "&ret_num=24";
    const isPurchase = pick(ext, "is_purchase");
    const mode = pick(ext, "mode");
    const category = pick(ext, "three_category_id");
    const year = pick(ext, "year");
    const region = pick(ext, "region");
    if (isPurchase) url += "&is_purchase=" + encodeURIComponent(isPurchase);
    if (mode) url += "&mode=" + encodeURIComponent(mode);
    if (category) url += "&three_category_id=" + encodeURIComponent(category);
    if (year) url += "&market_release_date_level=" + encodeURIComponent(year);
    if (region) url += "&region=" + encodeURIComponent(region);
    return url;
}

async function iqiyiJSON(url) {
    let data = await getJSON(url, opts(MOBILE_UA));
    if (data && data.code === "A00003") {
        data = await getJSON(url, opts(PC_UA));
    }
    return data || {};
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            const data = await this.categoryContent("2", "1", false, {});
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
        const data = await iqiyiJSON(categoryUrl(tid, page, extend || {}));
        const items = ((data.data || {}).list) || [];
        const list = items.map(it => cardOf(it, tid)).filter(Boolean);
        return {
            page: page,
            pagecount: list.length >= 24 ? page + 1 : page,
            limit: list.length,
            total: list.length,
            list: list
        };
    },

    async searchContent(wd, quick, pg) {
        const page = parseInt(pg, 10) || 1;
        const url = SEARCH + "?if=html5&key=" + encodeURIComponent(wd) + "&pageNum=" + page + "&pos=1&pageSize=24&site=iqiyi";
        const data = await iqiyiJSON(url);
        const docs = ((data.data || {}).docinfos) || [];
        const list = [];
        for (const it of docs) {
            const info = it.albumDocInfo || {};
            if (!info.albumId || !info.albumTitle) continue;
            list.push({
                vod_id: String(info.albumId),
                vod_name: info.albumTitle,
                vod_pic: pic(info.albumVImage, "390_520"),
                vod_remarks: info.channel || info.tvFocus || ""
            });
        }
        return {page: page, pagecount: 1, limit: list.length, total: list.length, list: list};
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        const vid = raw.split("$").pop();
        const data = await getJSON(API + "/video/video/videoinfowithuser/" + vid + "?agent_type=1&authcookie=&subkey=" + vid + "&subscribe=1", opts(MOBILE_UA));
        const info = data.data || {};
        const playlists = [];

        if (info.channelId === 1) {
            if (info.playUrl) playlists.push({playUrl: info.playUrl, shortTitle: info.shortTitle, focus: info.focus, period: info.period});
        } else if (info.channelId === 6) {
            const year = String(info.period || "").split("-")[0];
            if (year) {
                const listUrl = API + "/album/source/svlistinfo?cid=6&sourceid=" + info.albumId + "&timelist=" + year;
                const listData = await getJSON(listUrl, opts(MOBILE_UA));
                const rows = ((listData.data || {})[year]) || [];
                for (const it of rows) playlists.push(it);
            }
        } else {
            let page = 1;
            let total = 0;
            do {
                const listUrl = API + "/albums/album/avlistinfo?aid=" + info.albumId + "&size=200&page=" + page;
                const listData = await getJSON(listUrl, opts(MOBILE_UA));
                const rows = (listData.data || {}).epsodelist || [];
                total = parseInt((listData.data || {}).total, 10) || rows.length;
                for (const it of rows) playlists.push(it);
                page++;
            } while (playlists.length < total && page <= 20);
        }

        const urls = playlists.map(it => {
            const title = it.shortTitle || (it.order ? "第" + it.order + "集" : "") || it.focus || it.period || "正片";
            return title + "$" + (it.playUrl || "");
        }).filter(it => it.indexOf("$") > 0 && it.split("$")[1]);

        const categories = (info.categories || []).map(it => it.name).filter(Boolean);
        const actors = ((info.people || {}).main_charactor || []).map(it => it.name).filter(Boolean);
        const directors = ((info.people || {}).director || []).map(it => it.name).filter(Boolean);
        let size = "579_772";
        try {
            if (info.imageSize && info.imageSize[12]) size = info.imageSize[12];
        } catch (e) {
        }
        const cost = info.payMark === 1 ? "VIP" : "免费";
        const remarks = (info.latestOrder ? "评分：" + (info.score || "") + " 更新至第" + info.latestOrder + "集/共" + info.videoCount + "集" : (info.subtitle || info.focus || ""));

        return {
            list: [{
                vod_id: raw,
                vod_name: info.name || "",
                vod_pic: pic(info.imageUrl, size),
                type_name: categories.join(","),
                vod_year: String(info.year || (info.period || "").split("-")[0] || ""),
                vod_area: (info.focus || "") + " 资费：" + cost + " 地区：" + (info.areas || categories[2] || ""),
                vod_actor: actors.join(","),
                vod_director: directors.join(","),
                vod_content: info.description || "",
                vod_remarks: remarks,
                vod_play_from: urls.length ? "qiyi" : "",
                vod_play_url: urls.join("#")
            }]
        };
    },

    async playerContent(flag, id) {
        return {parse: 0, jx: 1, url: String(id || "").split("?")[0]};
    }
};

export default dual(logic);
