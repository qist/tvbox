import {makeRule, $js, muban} from "../lib/rulekit.js";
var rule = {
    title:'Xvideos',
    host:'https://www.xvideos.com',
    url:'/c/fyclass/fypage',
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
    filterable:0,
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
export default makeRule(rule);
