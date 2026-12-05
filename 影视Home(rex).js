// 影视Home - 瓜子 + 小小影视 二合一 Rex 模块 v1.1.0
// 一个模块，两个源：列表/搜索同时调两家接口，拼成一个首页；
// 详情按链接前缀分流：gz: 开头走瓜子，xx: 开头走小小影视；
// 播放地址两家都是直链 m3u8，直接给播放器，不用再解析。
// v1.1.0：列表按年份新到旧排序、去掉无封面的空卡、支持按地区筛（华语/欧美/日韩/其他）。
//
// 瓜子 https://haiwaiapi.1fc8ab0.com
//   POST /Pc/Search/GetConditionList {phone_type:3, tid, page, pageSize:30}
//   POST /Pc/Resource/GetVodInfo {phone_type:3, vod_id}
//   POST /Pc/Resource/GetOnePlayList {phone_type:3, vod_id, page, pageSize:200}
// 小小影视 https://xxys.me/api/app/provide/vod
//   GET ?ac=list&t={type}&pg={页} / ?ac=list&wd={关键词} / ?ac=detail&ids={vod_id}
//   播放走详情 vod_play_url 里的 play.m3u8 直链（FF/LZ 两线，取第 1 线）
//   注意：小小影视 /api/play 解析出的签名地址必须带 play_sid Cookie，
//   没 Cookie 报 403，所以只用 play.m3u8 直链，不用签名地址。
//
// 分类对照：电影 1/1、电视剧 2/2、综艺 3/3、动漫 4/4、短剧 64/5、
//   AI漫剧 74/10、电影解说 73/6、纪录片 -/7、体育赛事 -/9
// 实测（2026-12-05）：两家列表/搜索/详情/播放均通，见本机测试记录。

var WidgetMetadata = {
    id: "noor.home",
    title: "影视Home",
    description: "瓜子影视 + 小小影视二合一首页：电影剧集分开看，按地区筛，按年份新到旧排",
    author: "Noor",
    site: "https://gz360.tv",
    version: "1.1.0",
    requiredVersion: "0.0.1",
    detailCacheDuration: 60,
    modules: [
        {
            id: "loadList",
            title: "首页推荐",
            description: "瓜子 + 小小影视最新上架",
            functionName: "loadList",
            cacheDuration: 1800,
            params: [
                {
                    name: "category",
                    title: "分类",
                    type: "enumeration",
                    value: "",
                    enumOptions: [
                        { title: "全部", value: "" },
                        { title: "电影", value: "movie" },
                        { title: "电视剧", value: "tv" },
                        { title: "综艺", value: "variety" },
                        { title: "动漫", value: "anime" },
                        { title: "短剧", value: "duanju" },
                        { title: "AI漫剧", value: "aimanju" },
                        { title: "电影解说", value: "jieshuo" },
                        { title: "纪录片", value: "jilupian" },
                        { title: "体育赛事", value: "tiyu" }
                    ]
                },
                {
                    name: "area",
                    title: "地区",
                    type: "enumeration",
                    value: "all",
                    enumOptions: [
                        { title: "全部地区", value: "all" },
                        { title: "华语", value: "huayu" },
                        { title: "欧美", value: "oumei" },
                        { title: "日韩", value: "rihan" },
                        { title: "其他地区", value: "other" }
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
        title: "搜两家",
        functionName: "search",
        params: [
            {
                name: "keyword",
                title: "关键词",
                type: "input",
                value: "",
                description: "同时搜瓜子和小小影视"
            },
            {
                name: "page",
                title: "页码",
                type: "page"
            }
        ]
    }
};

// 分类 -> 两家接口参数（null 表示这家没这个分类）
var HOME_CATS = {
    "movie":    { gz: 1,  xx: 1,  label: "电影" },
    "tv":       { gz: 2,  xx: 2,  label: "电视剧" },
    "variety":  { gz: 3,  xx: 3,  label: "综艺" },
    "anime":    { gz: 4,  xx: 4,  label: "动漫" },
    "duanju":   { gz: 64, xx: 5,  label: "短剧" },
    "aimanju":  { gz: 74, xx: 10, label: "AI漫剧" },
    "jieshuo":  { gz: 73, xx: 6,  label: "电影解说" },
    "jilupian": { gz: null, xx: 7, label: "纪录片" },
    "tiyu":     { gz: null, xx: 9, label: "体育赛事" }
};

var GZ_API = "https://haiwaiapi.1fc8ab0.com";
var XX_API = "https://xxys.me/api/app/provide/vod";
var XX_BASE = "https://xxys.me";
var UA = "Mozilla/5.0 (Linux; Android 12; SM-G981B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36";

function homeParseJson(data) {
    if (!data) return null;
    if (typeof data === "object") return data;
    try { return JSON.parse(data); } catch (e) { return null; }
}

function homeFirst() {
    for (var i = 0; i < arguments.length; i++) {
        var v = arguments[i];
        if (v !== undefined && v !== null && String(v).trim() !== "" && String(v) !== "0" && String(v) !== "0.0") return String(v);
    }
    return "";
}

function homeTag(source, item) {
    // 来源打在简介开头，列表里一眼分清是哪家
    item.description = "[" + source + "] " + (item.description || "");
    return item;
}

// ---------------- 瓜子 ----------------

async function gzPost(endpoint, payload) {
    var response = await Widget.http.post(GZ_API + endpoint, payload, {
        headers: {
            "User-Agent": UA,
            "Content-Type": "application/json;charset=UTF-8",
            "Accept": "application/json, text/plain, */*",
            Referer: GZ_API + "/"
        }
    });
    var json = homeParseJson(response.data);
    if (!json || json.code !== 200) return null;
    return json.data || null;
}

function gzItem(vod) {
    if (!vod) return null;
    var id = homeFirst(vod.vod_id, vod.id);
    var name = homeFirst(vod.vod_name, vod.c_name, vod.name);
    if (!id || !name) return null;
    var remarks = homeFirst(vod.new_continue, vod.vod_continu, vod.vod_remarks, vod.remarks);
    var desc = [remarks, homeFirst(vod.vod_area), homeFirst(vod.vod_year)].filter(function (x) { return x; }).join(" · ");
    return {
        id: "gz:" + id,
        type: "url",
        title: name,
        description: desc,
        coverUrl: homeFirst(vod.vod_pic, vod.c_pic, vod.pic),
        posterPath: homeFirst(vod.vod_pic, vod.c_pic, vod.pic),
        backdropPath: homeFirst(vod.vod_pic, vod.c_pic, vod.pic),
        releaseDate: homeFirst(vod.vod_year, vod.vod_filmtime),
        mediaType: Number(homeFirst(vod.t_id, vod.type_id, vod.cid)) === 1 ? "movie" : "tv",
        rating: homeFirst(vod.vod_scroe, vod.vod_douban_score),
        link: "gz:" + id,
        _area: homeFirst(vod.vod_area) || ""
    };
}

async function gzList(tid, page) {
    var data = await gzPost("/Pc/Search/GetConditionList", {
        phone_type: 3, tid: tid, page: page, pageSize: 30
    });
    if (!data || !data.list) return [];
    var out = [];
    for (var i = 0; i < data.list.length; i++) {
        var item = gzItem(data.list[i]);
        if (item) out.push(homeTag("瓜子", item));
    }
    return out;
}

async function gzSearch(keyword, page) {
    var data = await gzPost("/Pc/Search/GetConditionList", {
        phone_type: 3, tid: 0, area: 0, year: 0, sort: "d_id",
        keywords: keyword, page: page, pageSize: 30
    });
    if (!data || !data.list) return [];
    var out = [];
    for (var i = 0; i < data.list.length; i++) {
        var item = gzItem(data.list[i]);
        if (item) out.push(homeTag("瓜子", item));
    }
    return out;
}

async function gzPlaylist(vodId) {
    var episodes = [];
    var total = 0;
    var page = 1;
    while (page <= 3) {
        var data = await gzPost("/Pc/Resource/GetOnePlayList", {
            phone_type: 3, vod_id: String(vodId), page: page, pageSize: 200
        });
        if (!data || !data.urls) break;
        if (page === 1) total = parseInt(data.total_vod_vurl, 10) || data.urls.length;
        for (var i = 0; i < data.urls.length; i++) {
            var row = data.urls[i];
            var url = homeFirst(row.url, row.play_url, row.vurl);
            if (!url) continue;
            var sort = parseInt(row.sort, 10) || (episodes.length + 1);
            var name = String(row.name || "").replace(/[$#]/g, "") || ("第" + sort + "集");
            episodes.push({
                id: "gz:" + vodId + "-" + sort,
                type: "url", title: name, mediaType: "tv",
                link: url, videoUrl: url, episode: sort, playerType: "app"
            });
        }
        if (!total || episodes.length >= total || data.urls.length < 200) break;
        page++;
    }
    episodes.sort(function (a, b) { return a.episode - b.episode; });
    return episodes;
}

async function gzDetail(vodId) {
    var data = await gzPost("/Pc/Resource/GetVodInfo", { phone_type: 3, vod_id: vodId });
    if (!data) return null;
    var vod = data.vodInfo || data.vod || {};
    if (!vod.vod_id && !vod.vod_name) return null;
    var item = gzItem({
        vod_id: vod.vod_id || vodId, vod_name: vod.vod_name,
        vod_pic: vod.pic || vod.vod_pic, vod_remarks: vod.vod_continu || vod.vod_remarks,
        vod_year: vod.vod_year, vod_area: vod.vod_area, vod_scroe: vod.vod_scroe,
        t_id: vod.t_id || vod.cid
    });
    if (!item) return null;
    item.description = homeFirst(vod.vod_use_content, vod.vod_content, vod.vod_blurb, item.description);
    item.backdropPaths = item.posterPath ? [item.posterPath] : [];
    if (vod.vod_actor) {
        item.peoples = String(vod.vod_actor).split(",").filter(function (x) { return x.trim(); }).slice(0, 10).map(function (name) {
            return { id: name.trim(), title: name.trim(), role: "主演" };
        });
    }
    if (vod.vod_director) {
        item.peoples = (item.peoples || []).concat([{ id: String(vod.vod_director), title: String(vod.vod_director), role: "导演" }]);
    }
    var episodes = await gzPlaylist(vodId);
    if (!episodes.length && vod.play_url) {
        episodes = [{
            id: "gz:" + vodId + "-1", type: "url",
            title: homeFirst(vod.default_play_name) || "正片",
            mediaType: item.mediaType, link: vod.play_url, videoUrl: vod.play_url,
            episode: 1, playerType: "app"
        }];
    }
    if (episodes.length) {
        item.episodeItems = episodes;
        item.videoUrl = episodes[0].videoUrl;
        item.link = "gz:" + vodId;
    }
    return homeTag("瓜子", item);
}

// ---------------- 小小影视 ----------------

async function xxGet(url) {
    var response = await Widget.http.get(url, {
        headers: { "User-Agent": UA, Referer: XX_BASE + "/" }
    });
    return homeParseJson(response.data);
}

function xxItem(vod) {
    if (!vod || !vod.vod_id) return null;
    var id = String(vod.vod_id);
    var remarks = vod.vod_remarks ? String(vod.vod_remarks) : "";
    var desc = [vod.type_name || "", remarks, vod.vod_area || "", vod.vod_year || ""].filter(function (x) { return x; }).join(" · ");
    return {
        id: "xx:" + id,
        type: "url",
        title: vod.vod_name || id,
        description: desc,
        coverUrl: vod.vod_pic || "",
        posterPath: vod.vod_pic || "",
        backdropPath: vod.vod_pic || "",
        releaseDate: vod.vod_year || "",
        mediaType: (Number(vod.type_id) === 1 || Number(vod.type_id) === 6) ? "movie" : "tv",
        rating: vod.vod_score ? String(vod.vod_score) : "",
        link: "xx:" + id,
        _area: vod.vod_area || ""
    };
}

async function xxList(typeId, page) {
    var data = await xxGet(XX_API + "?ac=list&pg=" + encodeURIComponent(page) + (typeId ? "&t=" + encodeURIComponent(typeId) : ""));
    if (!data || data.code !== 1 || !data.list) return [];
    var out = [];
    for (var i = 0; i < data.list.length; i++) {
        var item = xxItem(data.list[i]);
        if (item) out.push(homeTag("小小", item));
    }
    return out;
}

async function xxSearch(keyword, page) {
    var data = await xxGet(XX_API + "?ac=list&wd=" + encodeURIComponent(keyword) + "&pg=" + encodeURIComponent(page));
    if (!data || data.code !== 1 || !data.list) return [];
    var out = [];
    for (var i = 0; i < data.list.length; i++) {
        var item = xxItem(data.list[i]);
        if (item) out.push(homeTag("小小", item));
    }
    return out;
}

function xxParseEpisodes(vod) {
    var groups = String(vod.vod_play_url || "").split("$$$");
    if (!groups.length || !groups[0]) return [];
    var parts = groups[0].split("#");
    var episodes = [];
    for (var i = 0; i < parts.length; i++) {
        var seg = parts[i].split("$");
        if (seg.length < 2 || !seg[1]) continue;
        var name = seg[0] || ("第" + (i + 1) + "集");
        var num = parseInt((name.match(/(\d+)/) || [0, i + 1])[1], 10) || (i + 1);
        episodes.push({
            id: "xx:" + vod.vod_id + "-" + num,
            type: "url", title: name,
            mediaType: (Number(vod.type_id) === 1 || Number(vod.type_id) === 6) ? "movie" : "tv",
            link: seg[1], videoUrl: seg[1], episode: num, playerType: "app"
        });
    }
    return episodes;
}

async function xxDetail(vodId) {
    var data = await xxGet(XX_API + "?ac=detail&ids=" + encodeURIComponent(vodId));
    if (!data || !data.list || !data.list.length) return null;
    var vod = data.list[0];
    var item = xxItem(vod);
    if (!item) return null;
    item.description = vod.vod_content || item.description;
    item.backdropPaths = vod.vod_pic ? [vod.vod_pic] : [];
    if (vod.vod_actor) {
        item.peoples = String(vod.vod_actor).split(",").filter(function (x) { return x.trim(); }).slice(0, 10).map(function (name) {
            return { id: name.trim(), title: name.trim(), role: "主演" };
        });
    }
    if (vod.vod_director) {
        item.peoples = (item.peoples || []).concat([{ id: String(vod.vod_director), title: String(vod.vod_director), role: "导演" }]);
    }
    var episodes = xxParseEpisodes(vod);
    if (episodes.length) {
        item.episodeItems = episodes;
        item.videoUrl = episodes[0].videoUrl;
        item.link = "xx:" + vodId;
    }
    return homeTag("小小", item);
}

// ---------------- 首页：两家合并 ----------------

// 地区分组：按条目 vod_area 里的地区词匹配（两家接口的地区写法不统一，
// 如“大陆/中国大陆/中国台湾/美国 / 法国”，用包含匹配归组）
var HOME_REGIONS = {
    "huayu": ["大陆", "中国", "香港", "台湾", "澳门"],
    "oumei": ["美国", "英国", "法国", "德国", "加拿大", "意大利", "西班牙", "俄罗斯", "澳大利亚", "爱尔兰", "瑞典", "丹麦", "荷兰", "比利时", "瑞士", "奥地利", "波兰", "捷克", "匈牙利", "希腊", "土耳其", "巴西", "墨西哥", "阿根廷", "新西兰", "挪威", "芬兰", "葡萄牙"],
    "rihan": ["日本", "韩国"]
};

function homeRegionMatch(area, region) {
    if (!region || region === "all") return true;
    var a = String(area || "");
    if (region === "other") {
        return !homeRegionMatch(a, "huayu") && !homeRegionMatch(a, "oumei") && !homeRegionMatch(a, "rihan");
    }
    var keys = HOME_REGIONS[region] || [];
    for (var i = 0; i < keys.length; i++) {
        if (a.indexOf(keys[i]) !== -1) return true;
    }
    return false;
}

function homeYear(item) {
    var m = String(item.releaseDate || "").match(/(\d{4})/);
    return m ? parseInt(m[1], 10) : 0;
}

function homeMerge(a, b) {
    // 两家交错排，避免一家占满前屏；同名去重（优先留瓜子那条）
    var out = [];
    var seen = {};
    var max = Math.max(a.length, b.length);
    for (var i = 0; i < max; i++) {
        if (a[i]) out.push(a[i]);
        if (b[i]) out.push(b[i]);
    }
    var dedup = [];
    for (var j = 0; j < out.length; j++) {
        var key = out[j].title;
        if (seen[key]) continue;
        seen[key] = true;
        dedup.push(out[j]);
    }
    // 去掉无封面的空卡，按年份新到旧排，没年份的放最后
    var cleaned = [];
    for (var k = 0; k < dedup.length; k++) {
        var it = dedup[k];
        if (!it.coverUrl) continue;
        delete it._area;
        cleaned.push(it);
    }
    cleaned.sort(function (x, y) { return homeYear(y) - homeYear(x); });
    return cleaned;
}

async function homeSafe(fn) {
    try { return await fn() || []; } catch (e) { return []; }
}

async function loadList(params) {
    params = params || {};
    var page = parseInt(params.page, 10) || 1;
    var cat = HOME_CATS[params.category] || null;
    var gzTid = cat ? cat.gz : 0;
    var xxType = cat ? cat.xx : undefined;
    var area = params.area || "all";
    // 这家没这个分类（gz/xx 为 null）时跳过这家，别让它回全部；
    // 选“全部”时 cat 为空，xx 不传 t、返回全部
    var gz = gzTid === null ? [] : await homeSafe(function () { return gzList(gzTid, page); });
    var xx = xxType === null ? [] : await homeSafe(function () { return xxList(xxType, page); });
    // 按地区筛时一页分下来太少，再取第 2 页补量
    if (area !== "all") {
        if (gzTid !== null) gz = gz.concat(await homeSafe(function () { return gzList(gzTid, page + 1); }));
        if (xxType !== null) xx = xx.concat(await homeSafe(function () { return xxList(xxType, page + 1); }));
    }
    gz = gz.filter(function (x) { return homeRegionMatch(x._area, area); });
    xx = xx.filter(function (x) { return homeRegionMatch(x._area, area); });
    return homeMerge(gz, xx);
}

async function search(params) {
    params = params || {};
    var keyword = (params.keyword || params.query || "").trim();
    if (!keyword) return [];
    var page = parseInt(params.page, 10) || 1;
    var gz = await homeSafe(function () { return gzSearch(keyword, page); });
    var xx = await homeSafe(function () { return xxSearch(keyword, page); });
    return homeMerge(gz, xx);
}

async function loadDetail(link) {
    var s = String(link || "");
    if (s.indexOf("gz:") === 0) {
        var gzId = s.slice(3).split("-")[0];
        return gzDetail(gzId);
    }
    if (s.indexOf("xx:") === 0) {
        var xxId = s.slice(3).split("-")[0];
        return xxDetail(xxId);
    }
    // 没带前缀时按数字 id 先试瓜子，再试小小
    var m = s.match(/(\d+)/);
    if (!m) return null;
    var gz = await homeSafe(function () { return gzDetail(m[1]).then(function (r) { return r ? [r] : []; }); });
    if (gz.length) return gz[0];
    return xxDetail(m[1]);
}

async function loadResource(params) {
    params = params || {};
    var videoUrl = params.videoUrl || params.link || "";
    // 两家剧集带的都是直链 m3u8，直接给播放器
    if (videoUrl && /^https?:\/\//i.test(videoUrl)) {
        return [{ name: "播放", url: videoUrl, playerType: "app" }];
    }
    // 只拿到 id/集数时，按前缀回详情取对应集
    var s = String(params.id || params.link || "");
    var episode = parseInt(params.episode, 10) || 1;
    var detail = await loadDetail(s);
    if (detail && detail.episodeItems) {
        for (var i = 0; i < detail.episodeItems.length; i++) {
            if (detail.episodeItems[i].episode === episode) {
                return [{ name: detail.episodeItems[i].title || "播放", url: detail.episodeItems[i].videoUrl, playerType: "app" }];
            }
        }
        if (detail.episodeItems.length) {
            return [{ name: "播放", url: detail.episodeItems[0].videoUrl, playerType: "app" }];
        }
    }
    return [];
}
