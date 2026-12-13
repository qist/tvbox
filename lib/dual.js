// 用命名空间导入：FongMi 5.9.3 内置 catvod 模块，必须继承其 Spider；
// “影视”等壳没有内置模块，会把 "catvod" 当相对路径解析成空模块，这里再回退到本地垫片。
import * as BUILTIN from "catvod";
import * as SHIM from "./catvod.js";

const Spider = (BUILTIN && typeof BUILTIN.Spider === "function") ? BUILTIN.Spider : SHIM.Spider;
const net = (BUILTIN && BUILTIN.net && typeof BUILTIN.net.req === "function") ? BUILTIN.net : SHIM.net;

// 3.3.2 的 js/lib/http.js 用顶层 let 定义 req（不是 globalThis.req），
// 所以用 typeof 判断；5.9.3 没有全局 req。
const LEGACY = typeof req === "function";

export function isLegacy() {
    return LEGACY;
}

// 默认请求头。单个请求要换 UA/Referer 时不要整包替换：
//   getJSON(url, {headers: {"User-Agent": "xxx"}})
// 或简写：
//   getJSON(url, {ua: "xxx"})
// 其余默认头会保留；headers 里的同名键优先。
export const DEFAULT_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0 Safari/537.36";

function headers(extra) {
    return Object.assign({"User-Agent": DEFAULT_UA}, extra || {});
}

export async function http(url, options) {
    const opts = Object.assign({}, options || {});
    opts.headers = headers(opts.headers);
    if (opts.ua) {
        opts.headers["User-Agent"] = opts.ua;
        delete opts.ua;
    }
    if (LEGACY) {
        const res = req(url, opts);
        return res && res.content != null ? String(res.content) : "";
    }
    const res = await net.req(url, opts);
    if (res && res.error) throw new Error(String(res.error));
    return res && res.content != null ? String(res.content) : "";
}

export async function getJSON(url, options) {
    return JSON.parse(await http(url, options));
}

// 把一份 async 业务逻辑同时包装成 3.3.2 旧对象和 5.9.3 新类。
// logic 方法名用新式：init/homeContent/homeVideoContent/categoryContent/
// detailContent/searchContent/playerContent。
export function dual(logic) {
    const legacy = {
        init(ext) {
            return logic.init ? logic.init(ext) : undefined;
        },
        async home(filter) {
            return JSON.stringify(await logic.homeContent(filter));
        },
        async homeVod() {
            const data = logic.homeVideoContent ? await logic.homeVideoContent() : {list: []};
            return JSON.stringify(data);
        },
        async category(tid, pg, filter, extend) {
            return JSON.stringify(await logic.categoryContent(tid, pg, filter, extend));
        },
        async detail(id) {
            return JSON.stringify(await logic.detailContent([id]));
        },
        async search(wd, quick, pg) {
            return JSON.stringify(await logic.searchContent(wd, quick, pg || "1"));
        },
        async play(flag, id, flags) {
            return JSON.stringify(await logic.playerContent(flag, id, flags));
        }
    };

    if (LEGACY) {
        // 拼接键名，避免 3.3.2 对 __JS_SPIDER__ 的字符串替换
        globalThis["__JS" + "_SPIDER__"] = legacy;
    }

    class App extends Spider {
        init(ext) {
            return logic.init ? logic.init(ext) : undefined;
        }
        homeContent(filter) {
            return logic.homeContent(filter);
        }
        homeVideoContent() {
            return logic.homeVideoContent ? logic.homeVideoContent() : {list: []};
        }
        categoryContent(tid, pg, filter, extend) {
            return logic.categoryContent(tid, pg, filter, extend);
        }
        detailContent(ids) {
            return logic.detailContent(ids);
        }
        searchContent(wd, quick, pg) {
            return logic.searchContent(wd, quick, pg);
        }
        playerContent(flag, id, vipFlags) {
            return logic.playerContent(flag, id, vipFlags);
        }
    }

    return App;
}
