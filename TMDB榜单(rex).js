// TMDB 榜单 - Rex 模块 v1.0.0
// 数据走自建 CF Worker 中转，不直连 api.themoviedb.org：
//   Worker https://tmdb.daniuoxxo.dpdns.org（tmdb-proxy，213 账号）
//   列表 /api/trending/movie/week、/api/movie/upcoming、/api/movie/popular…
//   海报 /image/t/p/w500/<poster_path>，也走 Worker，不直连 image.tmdb.org
// TMDB 只给元数据（简介/评分/上映日），没有播放地址：
//   这个模块是榜单浏览用的，点进详情看介绍，想播去影视Home搜片名。
//   loadResource 返回空，不提供播放。
// 行：过去7天最受欢迎电影 / 即将上映 / 过去7天最受欢迎电视 / 热门电影 / 热门剧集

var WidgetMetadata = {
    id: "noor.tmdb",
    title: "TMDB 榜单",
    description: "TMDB 榜单浏览：过去7天最受欢迎、即将上映、热门电影剧集（只看榜单，不含播放）",
    author: "Noor",
    site: "https://www.themoviedb.org",
    version: "1.0.0",
    requiredVersion: "0.0.1",
    detailCacheDuration: 3600,
    modules: [
        {
            id: "loadList",
            title: "榜单",
            description: "TMDB 趋势与热门榜单",
            functionName: "loadList",
            cacheDuration: 3600,
            params: [
                {
                    name: "category",
                    title: "榜单",
                    type: "enumeration",
                    value: "trending-movie",
                    enumOptions: [
                        { title: "过去7天最受欢迎电影", value: "trending-movie" },
                        { title: "即将上映", value: "upcoming" },
                        { title: "过去7天最受欢迎电视", value: "trending-tv" },
                        { title: "热门电影", value: "popular-movie" },
                        { title: "热门剧集", value: "popular-tv" },
                        { title: "正在上映", value: "now-playing" },
                        { title: "高分电影", value: "top-movie" },
                        { title: "高分剧集", value: "top-tv" }
                    ]
                },
                {
                    name: "page",
                    title: "页码",
                    type: "page"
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
    ],
    search: {
        title: "搜 TMDB",
        functionName: "search",
        params: [
            {
                name: "keyword",
                title: "关键词",
                type: "input",
                value: "",
                description: "搜 TMDB 电影与剧集"
            },
            {
                name: "page",
                title: "页码",
                type: "page"
            }
        ]
    }
};

var TMDB = "https://tmdb.daniuoxxo.dpdns.org";
var UA = "Mozilla/5.0 (Linux; Android 12; SM-G981B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36";

var TMDB_CATS = {
    "trending-movie": { path: "trending/movie/week", kind: "movie" },
    "trending-tv":    { path: "trending/tv/week", kind: "tv" },
    "upcoming":       { path: "movie/upcoming", kind: "movie", upcoming: true },
    "popular-movie":  { path: "movie/popular", kind: "movie" },
    "popular-tv":     { path: "tv/popular", kind: "tv" },
    "now-playing":    { path: "movie/now_playing", kind: "movie" },
    "top-movie":      { path: "movie/top_rated", kind: "movie" },
    "top-tv":         { path: "tv/top_rated", kind: "tv" }
};

function tmdbParseJson(data) {
    if (!data) return null;
    try { return JSON.parse(data); } catch (e) { return null; }
}

async function tmdbGet(path, params) {
    var q = [];
    params = params || {};
    for (var k in params) q.push(encodeURIComponent(k) + "=" + encodeURIComponent(params[k]));
    q.push("language=zh-CN");
    var response = await Widget.http.get(TMDB + "/api/" + path + "?" + q.join("&"), {
        headers: { "User-Agent": UA, Accept: "application/json" }
    });
    return tmdbParseJson(response.data);
}

function tmdbImg(path, size) {
    if (!path) return "";
    return TMDB + "/image/t/p/" + (size || "w500") + path;
}

function tmdbDate(item) {
    return item.release_date || item.first_air_date || "";
}

function tmdbItem(r, kind) {
    if (!r || !r.id) return null;
    var title = r.title || r.name || "";
    if (!title) return null;
    var poster = tmdbImg(r.poster_path, "w500") || tmdbImg(r.backdrop_path, "w500");
    if (!poster) return null;
    var date = tmdbDate(r);
    var score = (r.vote_average !== undefined && r.vote_average !== null && Number(r.vote_average) > 0) ? Number(r.vote_average).toFixed(1) : "";
    var desc = [score ? ("评分 " + score) : "", date, (r.overview || "").slice(0, 60)].filter(function (x) { return x; }).join(" · ");
    return {
        id: "tmdb:" + kind + ":" + r.id,
        type: "url",
        title: title,
        description: desc,
        coverUrl: poster,
        posterPath: poster,
        backdropPath: tmdbImg(r.backdrop_path, "w780") || poster,
        releaseDate: date,
        mediaType: kind,
        rating: score,
        link: "tmdb:" + kind + ":" + r.id
    };
}

function tmdbToday() {
    var d = new Date();
    var m = d.getMonth() + 1;
    var day = d.getDate();
    return d.getFullYear() + "-" + (m < 10 ? "0" + m : m) + "-" + (day < 10 ? "0" + day : day);
}

async function loadList(params) {
    params = params || {};
    var page = parseInt(params.page, 10) || 1;
    var cat = TMDB_CATS[params.category] || TMDB_CATS["trending-movie"];
    // 即将上映：取三页，只留还没上映的，按上映日从近到远排
    if (cat.upcoming) {
        var all = [];
        for (var p = page; p <= page + 2; p++) {
            var data = await tmdbGet(cat.path, { page: p }).catch(function () { return null; });
            if (data && data.results) all = all.concat(data.results);
        }
        var today = tmdbToday();
        var future = all.filter(function (r) { return tmdbDate(r) && tmdbDate(r) >= today; });
        future.sort(function (a, b) { return tmdbDate(a) < tmdbDate(b) ? -1 : 1; });
        var out = [];
        for (var i = 0; i < future.length && out.length < 20; i++) {
            var item = tmdbItem(future[i], cat.kind);
            if (item) out.push(item);
        }
        return out;
    }
    var res = await tmdbGet(cat.path, { page: page });
    if (!res || !res.results) return [];
    var items = [];
    for (var j = 0; j < res.results.length; j++) {
        var it = tmdbItem(res.results[j], cat.kind);
        if (it) items.push(it);
    }
    return items;
}

async function loadDetail(link) {
    if (!link || link.indexOf("tmdb:") !== 0) return null;
    var parts = link.split(":");
    var kind = parts[1];
    var id = parts[2];
    if (!kind || !id) return null;
    var data = await tmdbGet(kind + "/" + id, {});
    if (!data || !data.id) return null;
    var item = tmdbItem(data, kind);
    if (!item) return null;
    var genres = (data.genres || []).map(function (g) { return g.name; }).join(" / ");
    var extra = [
        genres,
        data.runtime ? ("片长 " + data.runtime + " 分钟") : "",
        data.number_of_seasons ? ("共 " + data.number_of_seasons + " 季") : "",
        data.status || ""
    ].filter(function (x) { return x; }).join(" · ");
    item.description = [extra, data.overview || item.description].filter(function (x) { return x; }).join("\n");
    return item;
}

async function search(params) {
    params = params || {};
    var keyword = (params.keyword || params.query || "").trim();
    if (!keyword) return [];
    var page = parseInt(params.page, 10) || 1;
    var data = await tmdbGet("search/multi", { query: keyword, page: page });
    if (!data || !data.results) return [];
    var items = [];
    for (var i = 0; i < data.results.length; i++) {
        var r = data.results[i];
        var kind = r.media_type === "tv" ? "tv" : "movie";
        if (r.media_type !== "movie" && r.media_type !== "tv") continue;
        var item = tmdbItem(r, kind);
        if (item) items.push(item);
    }
    return items;
}

async function loadResource(link) {
    // TMDB 不提供播放地址：榜单只做浏览，返回空
    return [];
}
