// 网页播放 - Rex 通用网页插件 v1.0.0
// 用法：在 Rex 里导入这个 js，输入任意网页地址，点开后在 Rex 的 WebView 里打开浏览，
// 网站自带的播放器就在插件里播。不是浏览器插件，Rex 没有浏览器标签页 API，
// 这是 Rex 官方 Widget 格式里最接近“网页插件”的做法：requiresWebView + type url + playerType app。
// 默认地址是 noir-cmp.pages.dev，可改成任意站。
// 注意：能不能播取决于那个网站自己。noir 本站不托管片源，点播放走的是盘搜/网盘，
// 在 Rex 里不一定能直接播，先在手机上实测为准。

var WidgetMetadata = {
    id: "noor.web.player",
    title: "网页播放",
    description: "输入网页地址，在 Rex 里用 WebView 打开，网站自带播放器在插件里播",
    author: "Noor",
    site: "https://noir-cmp.pages.dev/",
    version: "1.0.0",
    requiredVersion: "0.0.1",
    detailCacheDuration: 60,
    modules: [
        {
            id: "openWebPage",
            title: "打开网页",
            description: "输入网址，在插件里打开",
            requiresWebView: true,
            functionName: "openWebPage",
            cacheDuration: 0,
            params: [
                {
                    name: "url",
                    title: "网页地址",
                    type: "input",
                    value: "https://noir-cmp.pages.dev/",
                    description: "要打开的网页，默认 noir-cmp"
                },
                {
                    name: "name",
                    title: "显示名字",
                    type: "input",
                    value: "noir-cmp",
                    description: "列表里显示的名字，可改"
                }
            ]
        },
        {
            id: "loadResource",
            title: "加载资源",
            functionName: "loadResource",
            type: "stream",
            cacheDuration: 0,
            params: []
        }
    ]
};

function normalizeUrl(raw) {
    var url = (raw || "").trim();
    if (!url) url = "https://noir-cmp.pages.dev/";
    if (!/^https?:\/\//i.test(url)) url = "https://" + url;
    return url;
}

function pageTitle(params) {
    var name = (params.name || "").trim();
    if (name) return name;
    var url = normalizeUrl(params.url);
    try {
        return url.replace(/^https?:\/\//i, "").replace(/\/$/, "");
    } catch (e) {
        return url;
    }
}

async function openWebPage(params) {
    params = params || {};
    var url = normalizeUrl(params.url);
    var title = pageTitle(params);
    return [
        {
            id: url,
            type: "url",
            title: title,
            description: "在插件里打开：" + url + "\n网站自带播放器在 WebView 里播",
            mediaType: "movie",
            link: url,
            videoUrl: url,
            playerType: "app"
        }
    ];
}

async function loadDetail(link) {
    var url = normalizeUrl(link);
    return {
        id: url,
        type: "url",
        title: pageTitle({ url: url }),
        description: "在插件里打开：" + url,
        mediaType: "movie",
        link: url,
        videoUrl: url,
        playerType: "app"
    };
}

async function loadResource(params) {
    params = params || {};
    var url = normalizeUrl(params.videoUrl || params.link || params.url);
    return [
        {
            name: "网页播放",
            description: "用 WebView 打开原网页播放",
            url: url,
            playerType: "app"
        }
    ];
}
