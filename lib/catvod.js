// 给不内置 catvod 模块、只按 URL 相对解析的壳（如“影视”jun）用的垫片。
// FongMi 等内置 catvod 的壳不会加载到这里；dual.js 只依赖 Spider 基类与 net.req。
export class Spider {}

export const net = {
    async req(url, options) {
        const opts = Object.assign({async: true}, options || {});
        if (typeof http === "function") {
            return await http(url, opts);
        }
        if (typeof _http === "function") {
            return await new Promise(resolve => _http(url, Object.assign({complete: resolve}, opts)));
        }
        throw new Error("net.req unavailable");
    }
};
