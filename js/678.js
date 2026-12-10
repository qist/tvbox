import {makeShanLei} from "./_shanglei.js";

export default makeShanLei({
    host: "http://223.100.63.144:82",
    base: "/www",
    name: "闪雷",
    homeClass: "10",
    classes: [
        {type_id: "5000", type_name: "电影"},
        {type_id: "10", type_name: "电视剧"},
        {type_id: "8", type_name: "综艺"},
        {type_id: "6", type_name: "动漫"},
        {type_id: "12", type_name: "音乐"}
    ]
});
