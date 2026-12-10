import {dual, getJSON, http} from "../lib/dual.js";

const HOST = "https://www.cupfox.in";

const CLASSES = [
    {type_id: "tv", type_name: "电视剧"},
    {type_id: "movie", type_name: "电影"},
    {type_id: "anime", type_name: "动漫"},
    {type_id: "show", type_name: "综艺"},
    {type_id: "doc", type_name: "纪录片"}
];

function strip(text) {
    return String(text || "")
        .replace(/<[^>]+>/g, "")
        .replace(/&nbsp;/g, " ")
        .replace(/&amp;/g, "&")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/&quot;/g, '"')
        .replace(/&#39;/g, "'")
        .trim();
}

function parseList(html) {
    const list = [];
    const seen = {};
    const parts = String(html).split(/<div class="jsx-\d+ movie-list-item">/).slice(1);
    for (const it of parts) {
        const id = (it.match(/href="\/vod-detail\/(\d+)\.html"/) || [])[1];
        if (!id || seen[id]) continue;
        const name = strip((it.match(/movie-title">([^<]*)</) || [])[1] || "");
        if (!name) continue;
        const rawPic = (it.match(/<img[^>]+src="([^"]+)"/) || [])[1] || (it.match(/data-original="([^"]+)"/) || [])[1] || "";
        const pic = rawPic ? (rawPic.startsWith("//") ? "https:" + rawPic : rawPic.startsWith("/") ? HOST + rawPic : rawPic) : "";
        const remark = strip((it.match(/movie-rating">([^<]*)</) || [])[1] || "");
        seen[id] = true;
        list.push({vod_id: id, vod_name: name, vod_pic: pic, vod_remarks: remark});
    }
    return list;
}

const logic = {
    async init() {
    },

    async homeContent() {
        let list = [];
        try {
            list = (await this.categoryContent("tv", "1", false, {})).list || [];
        } catch (e) {
        }
        return {class: CLASSES, list: list};
    },

    async homeVideoContent() {
        return {list: []};
    },

    async categoryContent(tid, pg, filter, extend) {
        const page = parseInt(pg, 10) || 1;
        const html = await http(HOST + "/type/" + tid + "/?page=" + page);
        const list = parseList(html);
        return {page: page, pagecount: list.length ? page + 1 : page, limit: list.length, total: list.length, list: list};
    },

    async searchContent(wd) {
        const html = await http(HOST + "/search?q=" + encodeURIComponent(wd));
        const list = parseList(html);
        return {page: 1, pagecount: 1, limit: list.length, total: list.length, list: list};
    },

    async detailContent(ids) {
        const raw = String(Array.isArray(ids) ? ids[0] : ids);
        const id = (raw.match(/vod-detail\/(\d+)/) || raw.match(/^(\d+)$/) || [])[1] || raw;
        let name = "";
        let pic = HOST + "/simg/" + id + ".jpg";
        let content = "";
        let subjects = [];
        let urls = [];
        try {
            const html = await http(HOST + "/vod-detail/" + id + ".html");
            name = strip((html.match(/<span class="jsx-\d+ movie-list-title">([^<]+)<\/span>/) || [])[1] || "");
            if (!name) name = strip((html.match(/<title>([^<]*)<\/title>/) || [])[1] || "").replace(/ 在线观看.*$/, "");
            const block = (html.match(/<div class="jsx-\d+ movie-list-subject-block">([\s\S]*?)<\/div>/) || [])[1] || "";
            subjects = (block.match(/<span class="jsx-\d+ movie-list-subject">([^<]*)<\/span>/g) || []).map(strip).filter(Boolean);
            const eps = [];
            const re = /<span class="jsx-\d+ movie-list-subject play-btn" ep_slug="([^"]+)">([^<]*)<\/span>/g;
            let m;
            while ((m = re.exec(html))) eps.push({slug: m[1], name: strip(m[2])});
            eps.reverse();
            urls = eps.filter(it => it.slug).map(it => (it.name || it.slug) + "$" + id + "-" + it.slug);
        } catch (e) {
        }
        return {
            list: [{
                vod_id: raw,
                vod_name: name,
                vod_pic: pic,
                type_name: subjects.slice(0, 3).join(" "),
                vod_year: subjects.find(it => /^\d{4}$/.test(it)) || "",
                vod_area: "",
                vod_actor: subjects.slice(3).join(" "),
                vod_director: "",
                vod_content: content,
                vod_remarks: "",
                vod_play_from: "茶杯狐",
                vod_play_url: urls.join("#")
            }]
        };
    },

    async playerContent(flag, id) {
        const raw = String(id || "");
        const m = raw.match(/^(\d+)-([^$#]+)$/);
        const url = m ? HOST + "/tea/" + m[1] + "-" + m[2] : raw;
        try {
            const data = await getJSON(url, {headers: {"Referer": HOST + "/"}});
            const plays = data.video_plays || [];
            const play = (plays[0] || {}).play_data || "";
            if (play) return {parse: 0, jx: 0, url: play};
        } catch (e) {
        }
        return {parse: 0, jx: 0, url: raw};
    }
};

export default dual(logic);
