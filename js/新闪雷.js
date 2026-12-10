import {makeShanLei} from "./_shanglei.js";

export default makeShanLei({
    host: "http://114.100.48.52:18008",
    base: "/jdl",
    name: "新闪雷",
    homeClass: "10",
    classes: [
        {type_id: "10", type_name: "电视剧"},
        {type_id: "20", type_name: "大陆地区"},
        {type_id: "21", type_name: "港台地区"},
        {type_id: "22", type_name: "日韩地区"},
        {type_id: "23", type_name: "欧美地区"},
        {type_id: "24", type_name: "其他地区"},
        {type_id: "1", type_name: "动作片"},
        {type_id: "2", type_name: "喜剧片"},
        {type_id: "3", type_name: "恐怖片"},
        {type_id: "4", type_name: "科幻片"},
        {type_id: "5", type_name: "战争片"},
        {type_id: "6", type_name: "动画片"},
        {type_id: "7", type_name: "爱情片"},
        {type_id: "8", type_name: "综艺片"},
        {type_id: "9", type_name: "剧情片"},
        {type_id: "12", type_name: "MTV"}
    ]
});
