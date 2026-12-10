import {makeRule, $js, muban} from "../lib/rulekit.js";
var rule = {
    title:'91porn',
    host:'https://91porn.com',
    url:'/v.php?fyclass&page=fypage',
    headers:{
        'User-Agent':'PC_UA'
    },
    timeout:15000,
    class_name:'最近更新&当前最热&本月最热&高清&长视频&超长&原创',
    class_url:'next=watch&category=top&category=hot&category=hd&category=long&category=longer&category=ori',
    limit:24,
    play_parse:true,
    searchable:1,
    quickSearch:1,
    filterable:0,
    一级:'article.vitem;.t011070 bdi&&Text;.thumb-overlay img&&src;.duration&&Text;a&&href',
    搜索:'div.well.well-sm;.video-title&&Text;.thumb-overlay img&&src;.duration&&Text;a&&href',
    searchUrl:'/search_result.php?search_id=**&search_type=search_videos&page=fypage&viewtype=basic',
    二级:`js:
        let html = request(input);
        let name = pdfh(html, 'h4.login_register_header&&Text') || '';
        let pic = (html.match(/poster="([^"]+)"/) || [])[1] || '';
        let src = '';
        let m = html.match(/strencode2\\("([^"]+)"\\)/);
        if (m) {
            try {
                let s = m[1].replace(/\\%([0-9A-Fa-f]{2})/g, function (a, b) { return String.fromCharCode(parseInt(b, 16)); });
                let u = s.match(/src='([^']+)'/);
                if (u) src = u[1];
            } catch (e) {
            }
        }
        if (!src) {
            let u = html.match(/<source[^>]+src="([^"]+)"/);
            if (u) src = u[1];
        }
        VOD = {
            vod_name: name,
            vod_pic: pic,
            vod_content: '',
            vod_play_from: '91porn',
            vod_play_url: '正片$' + src
        };
    `
}
export default makeRule(rule);
