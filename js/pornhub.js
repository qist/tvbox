import {makeRule, $js, muban} from "../lib/rulekit.js";
var rule = {
    title:'Pornhub',
    host:'https://www.pornhub.com',
    url:'fyclass&page=fypagefyfilter',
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
    filterable:1,
    filter_url:'&{{fl.hd or ""}}',
    filter:[
        {key:'hd', name:'清晰度', value:[
            {n:'全部', v:''},
            {n:'HD', v:'hd=1'}
        ]}
    ],
    一级:'li.pcVideoListItem;a.linkVideoThumb&&title;img&&src;.duration&&Text;a.linkVideoThumb&&href',
    搜索:'li.pcVideoListItem;a.linkVideoThumb&&title;img&&src;.duration&&Text;a.linkVideoThumb&&href',
    searchUrl:'video/search?search=**&page=fypage',
    lazy:`js:
        let html = request(input);
        let src = '';
        let og = html.match(/property="og:video(?::secure_url)?"\\s+content="([^"]+)"/);
        if (og) src = og[1].replace(/&amp;/g, '&');
        if (!src) {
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
                    src = hls['720'] || hls['1080'] || hls['480'] || '';
                } catch (e) {
                }
            }
        }
        input = {
            url: src,
            header: {
                'Referer': 'https://www.pornhub.com/',
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0 Safari/537.36'
            }
        };
    `,
    二级:`js:
        let html = request(input);
        let name = pdfh(html, 'h1.title&&Text') || '';
        let pic = (html.match(/property="og:image"\\s+content="([^"]+)"/) || [])[1] || '';
        VOD = {
            vod_name: name,
            vod_pic: pic,
            vod_content: '',
            vod_play_from: 'Pornhub',
            vod_play_url: '正片$' + input
        };
    `
}
var _f = rule.filter;
rule.filter = {};
String(rule.class_url || '').split('&').forEach(function (id) {
    if (id) rule.filter[id] = _f;
});
export default makeRule(rule);
