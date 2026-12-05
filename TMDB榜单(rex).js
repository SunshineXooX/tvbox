// TMDB 榜单 - Rex 模块 v1.1.1
// 数据走自建 CF Worker 中转，不直连 api.themoviedb.org：
//   Worker https://tmdb.daniuoxxo.dpdns.org（tmdb-proxy，213 账号）
//   列表 /api/trending/movie/week、/api/movie/upcoming、/api/movie/popular…
//   海报 /image/t/p/w500/<poster_path>，也走 Worker，不直连 image.tmdb.org
// 播放：TMDB 只给元数据，点播放时拿中文片名去瓜子/小小搜同名片，
//   搜到了就播那家的直链 m3u8，没搜到就播不了（详情页会写明）。
// v1.1.0：详情页与播放键接通瓜子/小小片源。
// v1.1.1：修白屏——Rex/测试站返回的 data 有时已是解析好的对象不是字符串，
//   旧解析直接抛掉导致列表一直是空的，现在两种都认。

var WidgetMetadata = {
    id: "noor.tmdb",
    title: "TMDB 榜单",
    description: "TMDB 榜单浏览：过去7天最受欢迎、即将上映、热门电影剧集；点播放按片名去瓜子/小小找源",
    author: "Noor",
    site: "https://www.themoviedb.org",
    version: "1.1.1",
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
    // 兼容两种返回：Rex/测试站有的把 data 给成已解析好的对象，有的给字符串。
    // 只按字符串解析的话，对象会被 JSON.parse 抛错，列表就一直是空的。
    if (!data) return null;
    if (typeof data === "object") return data;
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

// ---------------- 播放：拿 TMDB 片名去瓜子/小小搜源 ----------------
// TMDB 没有播放地址；详情页点播放时，用中文片名在瓜子+小小里找同名片，
// 找到就播那家的直链 m3u8。只认片名完全一致（去标点空格后比对），
// 有年份的优先同一年份，没找到就返回空（播不了）。

var GZ_API = "https://haiwaiapi.1fc8ab0.com";
var XX_API = "https://xxys.me/api/app/provide/vod";

async function playGzPost(path, body) {
    try {
        var response = await Widget.http.post(GZ_API + path, body, {
            headers: { "Content-Type": "application/json", "User-Agent": UA }
        });
        var json = tmdbParseJson(response.data);
        if (!json || json.code !== 200) return null;
        return json.data || null;
    } catch (e) { return null; }
}

async function playXxGet(url) {
    try {
        var response = await Widget.http.get(url, {
            headers: { "User-Agent": UA, Referer: "https://xxys.me/" }
        });
        return tmdbParseJson(response.data);
    } catch (e) { return null; }
}

function playNorm(s) {
    return String(s || "").replace(/[\s·•・:：\-—_()（）《》「」『』\[\]【】,，。.!！?？'"“”]/g, "").toLowerCase();
}

function playPick(list, title, year) {
    // 匹配顺序：片名+年份都对 > 片名对 > 片名+“第一季/第二季”后缀+年份对 > 片名+后缀。
    // 瓜子常把剧标成“嗜血法医：杀魔复生第一季”，TMDB 只有“嗜血法医：杀魔复生”，
    // 所以第二轮放宽到“候选片名以想要的片名开头”。
    var want = playNorm(title);
    if (!want) return null;
    function yearOk(it) { return year && it.year && String(it.year).slice(0, 4) === String(year).slice(0, 4); }
    // 排除预告/解说类条目：没上映的片瓜子只有“复仇者联盟5：毁灭之日预告”“沙丘3预告”，
    // 点播放给用户一个预告片是误导，不如显示播不了。
    function isJunk(t) { return /预告|预告片|trailer|先导|花絮|解说|盘点|混剪/i.test(t || ""); }
    var exact = null;
    for (var i = 0; i < list.length; i++) {
        if (isJunk(list[i].title)) continue;
        if (playNorm(list[i].title) !== want) continue;
        if (yearOk(list[i])) return list[i];
        if (!exact) exact = list[i];
    }
    var pre = null;
    for (var j = 0; j < list.length; j++) {
        if (isJunk(list[j].title)) continue;
        var m = playNorm(list[j].title);
        if (m === want || m.indexOf(want) !== 0) continue;
        if (yearOk(list[j])) return list[j];
        if (!pre) pre = list[j];
    }
    return exact || pre;
}

async function playGzSearch(keyword) {
    var data = await playGzPost("/Pc/Search/GetConditionList", {
        phone_type: 3, tid: 0, area: 0, year: 0, sort: "d_id",
        keywords: keyword, page: 1, pageSize: 30
    });
    if (!data || !data.list) return [];
    return data.list.map(function (v) {
        return { id: String(v.vod_id || v.id || ""), title: v.vod_name || v.c_name || v.name || "", year: v.vod_year || "" };
    }).filter(function (x) { return x.id && x.title; });
}

async function playXxSearch(keyword) {
    var data = await playXxGet(XX_API + "?ac=list&wd=" + encodeURIComponent(keyword) + "&pg=1");
    if (!data || data.code !== 1 || !data.list) return [];
    return data.list.map(function (v) {
        return { id: String(v.vod_id || ""), title: v.vod_name || "", year: v.vod_year || "" };
    }).filter(function (x) { return x.id && x.title; });
}

async function playGzEpisodes(vodId) {
    var data = await playGzPost("/Pc/Resource/GetOnePlayList", {
        phone_type: 3, vod_id: String(vodId), page: 1, pageSize: 200
    });
    if (!data || !data.urls) return [];
    var eps = [];
    for (var i = 0; i < data.urls.length; i++) {
        var row = data.urls[i];
        var url = row.url || row.play_url || row.vurl;
        if (!url) continue;
        var sort = parseInt(row.sort, 10) || (eps.length + 1);
        var name = String(row.name || "").replace(/[$#]/g, "") || ("第" + sort + "集");
        eps.push({ id: "gz:" + vodId + "-" + sort, type: "url", title: name, mediaType: "tv", link: url, videoUrl: url, episode: sort, playerType: "app" });
    }
    eps.sort(function (a, b) { return a.episode - b.episode; });
    return eps;
}

async function playXxEpisodes(vodId) {
    var data = await playXxGet(XX_API + "?ac=detail&ids=" + encodeURIComponent(vodId));
    if (!data || !data.list || !data.list.length) return [];
    var vod = data.list[0];
    var groups = String(vod.vod_play_url || "").split("$$$");
    if (!groups.length || !groups[0]) return [];
    var parts = groups[0].split("#");
    var eps = [];
    for (var i = 0; i < parts.length; i++) {
        var seg = parts[i].split("$");
        if (seg.length < 2 || !seg[1]) continue;
        var name = seg[0] || ("第" + (i + 1) + "集");
        var num = parseInt((name.match(/(\d+)/) || [0, i + 1])[1], 10) || (i + 1);
        eps.push({ id: "xx:" + vodId + "-" + num, type: "url", title: name, mediaType: (Number(vod.type_id) === 1 || Number(vod.type_id) === 6) ? "movie" : "tv", link: seg[1], videoUrl: seg[1], episode: num, playerType: "app" });
    }
    return eps;
}

async function playResolve(titles, year) {
    // titles: 候选片名数组（中文名优先，再试原名）；先瓜子后小小，各搜一次
    var cands = (Array.isArray(titles) ? titles : [titles]).filter(function (t) { return t; });
    for (var c = 0; c < cands.length; c++) {
        var title = cands[c];
        var gz = [];
        var xx = [];
        try { gz = await playGzSearch(title); } catch (e) { gz = []; }
        try { xx = await playXxSearch(title); } catch (e) { xx = []; }
        var pick = playPick(gz, title, year);
        if (pick) {
            var eps = await playGzEpisodes(pick.id);
            if (eps.length) return { source: "瓜子", episodes: eps };
        }
        var pick2 = playPick(xx, title, year);
        if (pick2) {
            var eps2 = await playXxEpisodes(pick2.id);
            if (eps2.length) return { source: "小小", episodes: eps2 };
        }
    }
    return null;
}

async function tmdbTitles(kind, id, data) {
    // 候选片名：详情标题 + 各中文译名（zh-CN/zh-TW/zh-HK）+ 原名。
    // TMDB 详情标题和榜单标题有时是不同译名（比如详情叫“三位一体：核灭边缘”，
    // 榜单叫“核潜密令”，瓜子用的是后者），只搜一个译名会漏。
    var titles = [];
    function add(t) { if (t && titles.indexOf(t) < 0) titles.push(t); }
    add(data.title || data.name);
    add(data.original_title || data.original_name);
    try {
        var tr = await tmdbGet(kind + "/" + id + "/translations", {});
        var list = (tr && tr.translations) || [];
        for (var i = 0; i < list.length; i++) {
            var iso = list[i].iso_639_1 || "";
            if (iso.indexOf("zh") === 0) add((list[i].data || {}).name);
        }
    } catch (e) {}
    return titles;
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
    // 接通播放：按片名去瓜子/小小找同名片，找到了详情页直接出选集
    var play = null;
    try { play = await playResolve(await tmdbTitles(kind, id, data), item.releaseDate); } catch (e) { play = null; }
    if (play && play.episodes.length) {
        item.episodeItems = play.episodes;
        item.videoUrl = play.episodes[0].videoUrl;
        item.description = "可播（" + play.source + "）\n" + item.description;
    } else {
        item.description = "瓜子/小小里暂时没这部，播不了\n" + item.description;
    }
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
    // 详情页播放键：按 TMDB id 取片名，再去瓜子/小小找同名片源
    if (!link || link.indexOf("tmdb:") !== 0) return [];
    var parts = link.split(":");
    if (!parts[1] || !parts[2]) return [];
    var data = null;
    try { data = await tmdbGet(parts[1] + "/" + parts[2], {}); } catch (e) { data = null; }
    if (!data || !data.id) return [];
    var title = data.title || data.name || "";
    var year = data.release_date || data.first_air_date || "";
    var play = await playResolve(await tmdbTitles(parts[1], parts[2], data), year);
    return play ? play.episodes : [];
}
