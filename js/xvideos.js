import {makeRule, $js, muban} from "../lib/rulekit.js";
var rule = {
    title:'Xvideos',
    host:'https://www.xvideos.com',
    url:'/c/fyfilterfyclass/fypage',
    headers:{
        'User-Agent':'PC_UA'
    },
    timeout:15000,
    class_name:'Amateur&亚洲&大胸&金发&口交&内射&日本&女同&熟女&Milf&丝袜&Teen',
    class_url:'Amateur-65&Asian_Woman-32&Big_Tits-23&Blonde-20&Blowjob-15&Creampie-40&Japanese-31&Lesbian-26&Mature-38&Milf-19&Stockings-28&Teen-13',
    limit:24,
    play_parse:true,
    searchable:1,
    quickSearch:1,
    filterable:1,
    filter_url:'{{fl.s or ""}}{{fl.m or ""}}{{fl.d or ""}}{{fl.q or ""}}',
    filter:[
        {key:'s', name:'排序', value:[
            {n:'相关度', v:''},
            {n:'最新', v:'s:uploaddate/'},
            {n:'评分', v:'s:rating/'},
            {n:'时长', v:'s:length/'},
            {n:'播放量', v:'s:views/'}
        ]},
        {key:'m', name:'时间', value:[
            {n:'全部', v:''},
            {n:'近3天', v:'m:today/'},
            {n:'本周', v:'m:week/'},
            {n:'本月', v:'m:month/'},
            {n:'近3月', v:'m:3month/'},
            {n:'近6月', v:'m:6month/'}
        ]},
        {key:'d', name:'时长', value:[
            {n:'全部', v:''},
            {n:'1-3分钟', v:'d:1-3min/'},
            {n:'3-10分钟', v:'d:3-10min/'},
            {n:'10-20分钟', v:'d:10-20min/'},
            {n:'20分钟以上', v:'d:20min_more/'}
        ]},
        {key:'q', name:'清晰度', value:[
            {n:'全部', v:''},
            {n:'720P+', v:'q:hd/'},
            {n:'1080P+', v:'q:1080P/'}
        ]}
    ],
    一级:'div.thumb-block;.thumb-under p.title a&&title;img&&data-src;.duration&&Text;.thumb-under p.title a&&href',
    搜索:'div.thumb-block;.thumb-under p.title a&&title;img&&data-src;.duration&&Text;.thumb-under p.title a&&href',
    searchUrl:'/?k=**&p=fypage',
    二级:`js:
        let html = request(input);
        let name = (html.match(/<title>([^<]*)<\\/title>/) || [])[1] || '';
        name = name.replace(/\\s*-\\s*XVIDEOS\\.COM\\s*$/i, '').replace(/&excl;/g, '!').replace(/&#039;/g, "'").replace(/&amp;/g, '&');
        let pic = (html.match(/property="og:image"\\s+content="([^"]+)"/) || [])[1] || '';
        let src = (html.match(/setVideoHLS\\('([^']+)'\\)/) || [])[1] || (html.match(/setVideoUrlHigh\\('([^']+)'\\)/) || [])[1] || '';
        VOD = {
            vod_name: name,
            vod_pic: pic,
            vod_content: '',
            vod_play_from: 'Xvideos',
            vod_play_url: '正片$' + src
        };
    `
}
var _f = rule.filter;
rule.filter = {};
String(rule.class_url || '').split('&').forEach(function (id) {
    if (id) rule.filter[id] = _f;
});
export default makeRule(rule);
