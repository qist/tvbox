import {makeRule, $js, muban} from "../lib/rulekit.js";
var rule = {
    title:'Pornhub',
    host:'https://www.pornhub.com',
    url:'fyclass&page=fypage',
    headers:{
        'User-Agent':'PC_UA'
    },
    timeout:20000,
    class_name:'最新&最热&评分最高&本月最热',
    class_url:'video?o=cm&video?o=mv&video?o=tr&video?o=hm',
    limit:24,
    play_parse:true,
    searchable:1,
    quickSearch:1,
    filterable:0,
    一级:'li.pcVideoListItem;a.linkVideoThumb&&title;img&&src;.duration&&Text;a.linkVideoThumb&&href',
    搜索:'li.pcVideoListItem;a.linkVideoThumb&&title;img&&src;.duration&&Text;a.linkVideoThumb&&href',
    searchUrl:'video/search?search=**&page=fypage',
    二级:`js:
        let html = request(input);
        let name = pdfh(html, 'h1.title&&Text') || '';
        let pic = (html.match(/property="og:image"\\s+content="([^"]+)"/) || [])[1] || '';
        let src = '';
        let m = html.match(/var flashvars_\\d+ = (\\{[\\s\\S]*?\\});/);
        if (m) {
            try {
                let d = JSON.parse(m[1]);
                let defs = d.mediaDefinitions || [];
                let hls = {};
                for (let i = 0; i < defs.length; i++) {
                    let it = defs[i] || {};
                    if (it.videoUrl && it.format == 'hls' && it.quality) hls[String(it.quality)] = it.videoUrl;
                }
                src = hls['1080'] || hls['720'] || hls['480'] || hls['240'] || '';
            } catch (e) {
            }
        }
        if (!src) {
            let u = html.match(/"videoUrl":"(https:[^"]+)"/);
            if (u) src = u[1];
        }
        VOD = {
            vod_name: name,
            vod_pic: pic,
            vod_content: '',
            vod_play_from: 'Pornhub',
            vod_play_url: '正片$' + src
        };
    `
}
export default makeRule(rule);
