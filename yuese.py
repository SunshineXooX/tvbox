# -*- coding: utf-8 -*-
# 月色视频 (yuese) -> TVBox Python 爬虫源
#
# 写法（对齐 ptt6.py v2）：
#   1. 继承 base.spider.Spider，带 title / lang / searchable /
#      filterable / quickSearch
#   2. 线路排序用 PLAY_LINE_ORDER + _clean_line_name + _line_rank
#   3. 详情里线路名重名加数字后缀；播放地址不写死，按模板拼
#
# 站点结构（2026-12-02 核实，证据见下）：
#   - 站是 Flutter Web 应用，首页 HTML 只有加载壳，没有任何
#     分类/列表/链接；内容全走 JSON 接口
#   - API：https://api.yueseglobal.com + "/api/"
#     分类 videos/classification，列表 videos/index
#     （page/size/sort，可选 categories），详情 videos/detail
#     （id，可选 line_idx），搜索 videos/search
#     （keyword/page/size=24/sort），分集 videos/list_bydvd
#     （dvd_id），相关 videos/related，标签 videos/tags，
#     首页 videos/index_byall，配置 index/app_config
#   - 返回信封 {"error":0,"content":...,"message":""}，
#     error 为 0 才算成功；详情路由 /video/:id
#   - 域名轮换：yuese01.cc / yuese02.cc / yuese03.cc
#     （均跳中转页）-> ys.24fwwn44.icu / ys.w6ep4k7t.icu，
#     另见 yuese001.cc
#
# 证据来源（只写核实过的）：
#   1. 实测首页：ys.w6ep4k7t.icu、ys.24fwwn44.icu、yuese03.cc
#      抓到的都只有 6 行加载壳（"正在加载资源..."），无内容；
#      yuese02.cc 抓不到内容。
#   2. 本站 main.dart.js（4.4MB，2026-12-02 下载原文）：
#      API 域名、上面全部端点名与参数名、返回信封、路由
#      /video/:id，均从该文件原文提取。
#   3. 同机直连 API 实测：index/app_config、index/info、
#      videos/classification、videos/index、
#      videos/search_keywords 五个端点 GET 均返回
#      {"error":9527,"content":"","message":"Error"}；
#      POST 直接挂起无返回。JS 里有 KeyApiEncryptConfig
#      开关：开启时请求/响应走 AES 加密，未签名裸请求会被拒。
#      所以本 py 的 API 调用在 TVBox 里也可能返回空列表，
#      不是解析写错，是接口不认裸请求。
#   4. 播放地址模板来自 SleazyFork 油猴脚本
#      《月色视频破解VIP视频免费看》v1.1（全文已读）：
#      它劫持站内 JSON（video_id/title/post_date/web_link/
#      video_img），用 video_id 拼出
#      https://playlist-ys.ynuc5.com/hls/contents/videos/
#      {floor(id/1000)*1000}/{id}/{id}.mp4/playlist-v1-a1.m3u8。
#      本机 curl 该 CDN 返回 000（连不上），从未验证能播；
#      playerContent 只在拿到数字 video_id 时按此模板拼，
#      拿不到返回空地址。
#   5. 封面图是 AES 加密文件（脚本注"实际为 aes 文件无法
#      显示"；JS 里有 AES 解密与 /aes_image_cache），TVBox
#      直接加载显示不了，vod_pic 一律留空。
#   6. 镜像站 profanemajesty.com/detail/7738153.html 只有
#      "影片资料、选集、剧情简介、立即播放、播放地址"和
#      "更新至14集"字样，结构与本站不等，只作"本站有分集
#      内容"的佐证，未照搬。
#   7. 登录接口 user/login、user/register、user/verify_code
#      存在；JSON 里有 is_limit_over（VIP 观看限制）字段。
#      本 py 不处理登录，未登录/非 VIP 可能播不了或有次数限制。
#
# 限制：
#   - 分类/列表/详情/搜索全走 API；API 不通时返回空，
#     首页抓不到分类时回退到"首页推荐"一个分类。
#   - 播放地址模板未验证（见上第 4 条），播不了先看是不是
#     模板失效或 is_limit_over 限制，不要只改解析。
#   - 未在 TVBox 实测。
#
# 用法：
#   把本文件放进 TVBox 的 py 爬虫目录，
#   源地址填本文件的本地路径/URL。

import json
import re

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

# API 域名（main.dart.js 原文）；站域名轮换，只用于 HTML 兜底
API = "https://api.yueseglobal.com"
BASES = [
    "https://ys.w6ep4k7t.icu",
    "https://ys.24fwwn44.icu",
    "https://yuese01.cc",
    "https://yuese02.cc",
    "https://yuese03.cc",
]
BASE = BASES[0]
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36",
    "Referer": BASE + "/",
}
PAGE_SIZE = 24

# 播放地址模板（油猴脚本 v1.1 全文核实，见文件头第 4 条；未验证能播）
PLAYLIST_TMPL = (
    "https://playlist-ys.ynuc5.com/hls/contents/videos/"
    "{folder}/{vid}/{vid}.mp4/playlist-v1-a1.m3u8"
)

# 线路排序：4K 在前，标清在后（和 ptt6.py v2 同一套规则）
PLAY_LINE_ORDER = [
    "4K",
    "至臻",
    "臻影",
    "鲸宝",
    "爱壹帆",
    "玫瑰",
    "咖啡4K",
    "2K",
    "蓝光",
    "1080",
    "超清",
    "HD",
    "高清",
    "VIP",
    "精品",
    "极速",
    "标清",
    "流畅",
]


def _clean_line_name(name):
    if not name:
        return ""
    clean = re.sub(r"[【\[\(（].*?[】\]）)]", "", str(name))
    clean = re.sub(r"\(\d+\)$", "", clean)
    clean = re.sub(
        r"\s*(?:HD|VIP|备用|推荐|极速|高清|标清|蓝光|超清|试看|抢先|预告|新版|旧版)\s*$",
        "",
        clean,
        flags=re.I,
    )
    return re.sub(r"\s+", " ", clean).strip()


def _line_rank(name, play_order=PLAY_LINE_ORDER):
    clean = _clean_line_name(name)
    low = clean.lower()
    for i, kw in enumerate(play_order):
        kl = kw.lower()
        if low and (low == kl or low.startswith(kl) or kl in low):
            return i
    rl = str(name or "").lower()
    if rl and rl != low:
        for i, kw in enumerate(play_order):
            kl = kw.lower()
            if rl == kl or rl.startswith(kl) or kl in rl:
                return i
    if not clean:
        return 9999
    up = clean.upper()
    if any(x in clean for x in ("至臻", "臻影", "鲸宝", "爱壹帆")):
        return 100
    if "4K" in up or "4k" in clean or "2160" in clean:
        return 200
    if "2K" in up or "2k" in clean or "1440" in clean:
        return 240
    if "蓝光" in clean:
        return 250
    if any(x in clean for x in ("1080", "超清", "UHD")):
        return 350
    if any(x in up for x in ("HD", "VIP")) or any(
        x in clean for x in ("高清", "精品", "极速", "金牌")
    ):
        return 400
    if "☆" in clean:
        return 500
    if "自营" in clean:
        return 600
    if any(x in clean for x in ("标清", "流畅", "普清")):
        return 700
    return 4000


def _abs(url):
    if not url:
        return ""
    if url.startswith("http"):
        return url
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return BASE + url
    return BASE + "/" + url


def _clean(text):
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" \t\r\n\xa0")


def _build_play_url(vid):
    """按油猴脚本核实的模板，用数字 video_id 拼播放地址。

    模板本身来自第三方脚本全文，未验证能播（CDN 本机连不上）；
    id 不是纯数字时返回空，不编地址。
    """
    if vid is None:
        return ""
    vid = str(vid).strip()
    if not re.fullmatch(r"\d+", vid):
        return ""
    num = int(vid)
    folder = (num // 1000) * 1000
    return PLAYLIST_TMPL.format(folder=folder, vid=vid)


def _as_list(content):
    """把接口 content 归一成列表。

    content 可能是列表本身，也可能是 {"list": [...]} /
    {"videos": [...]} / {"data": [...]} / {"items": [...]}。
    content 是加密串（str）或别的类型时返回空列表。
    """
    if isinstance(content, list):
        return content
    if isinstance(content, dict):
        for key in ("list", "videos", "data", "items", "rows", "result"):
            val = content.get(key)
            if isinstance(val, list):
                return val
    return []


def _parse_items(content):
    """解析列表接口的 content，返回 TVBox vod 列表。

    条目字段（main.dart.js 与油猴脚本核实）：video_id、title、
    post_date、web_link、video_img。video_img 是 AES 加密文件，
    TVBox 显示不了，vod_pic 留空；标题取不到时用 video_id 兜底。
    """
    videos = []
    seen = set()
    for item in _as_list(content):
        if not isinstance(item, dict):
            continue
        vid = item.get("video_id", item.get("id", item.get("vid", "")))
        if vid is None or str(vid).strip() == "":
            continue
        vid = str(vid).strip()
        if vid in seen:
            continue
        seen.add(vid)
        name = _clean(
            item.get("title", item.get("name", item.get("video_title", "")))
        )
        if not name:
            name = vid
        remark = " ".join(
            x
            for x in [
                _clean(item.get("post_date", "")),
                _clean(item.get("status", item.get("update_status", ""))),
                _clean(item.get("duration", "")),
            ]
            if x
        )
        videos.append(
            {
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": "",
                "vod_remarks": remark,
            }
        )
    return videos


def _parse_categories(content):
    """解析 videos/classification 的 content，返回 [(名字, id)]。

    分类条目字段名见 main.dart.js：category_id、category_name、
    category_title、category_img；另有计数字段 c。
    """
    cats = []
    seen = set()
    for item in _as_list(content):
        if not isinstance(item, dict):
            continue
        cid = item.get(
            "category_id", item.get("id", item.get("cid", item.get("value", "")))
        )
        if cid is None or str(cid).strip() == "":
            continue
        cid = str(cid).strip()
        if cid in seen:
            continue
        seen.add(cid)
        name = _clean(
            item.get(
                "category_name",
                item.get("category_title", item.get("name", item.get("title", ""))),
            )
        )
        if not name:
            name = cid
        cats.append((name, cid))
    return cats


def _parse_nav_list(content):
    """解析 videos/index_byall 的 nav_list，返回 [(名字, id)]。

    nav_list 每一项可能是 {"name":..., "category_id":...}，
    也可能是 {"title":..., "categories": <分类 id>}；
    只取能对应到 videos/index 的 categories 参数的项。
    """
    nav = []
    if isinstance(content, dict):
        raw = content.get("nav_list", content.get("nav", []))
    else:
        raw = []
    if not isinstance(raw, list):
        return nav
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        cid = item.get("category_id", item.get("categories", item.get("id", "")))
        if cid is None or str(cid).strip() in ("", "0"):
            continue
        cid = str(cid).strip()
        if cid in seen:
            continue
        seen.add(cid)
        name = _clean(item.get("name", item.get("title", "")))
        if not name:
            name = cid
        nav.append((name, cid))
    return nav


def _parse_episodes(content):
    """解析分集内容，返回 [(video_id, 标题)]。

    分集来自 videos/list_bydvd（按 dvd_id 取）或详情 content 里
    的 episodes / video_list / videos；每一集一般是独立 video_id。
    集标题取不到时按顺序编"第N集"。
    """
    eps = []
    seen = set()
    for idx, item in enumerate(_as_list(content), start=1):
        if isinstance(item, dict):
            vid = item.get("video_id", item.get("id", item.get("vid", "")))
            title = _clean(
                item.get("title", item.get("name", item.get("episode_title", "")))
            )
        else:
            vid, title = item, ""
        if vid is None or str(vid).strip() == "":
            continue
        vid = str(vid).strip()
        if vid in seen:
            continue
        seen.add(vid)
        if not title:
            title = "第%s集" % idx
        eps.append((vid, title))
    return eps


def _parse_detail(content, vid):
    """解析 videos/detail 的 content。

    字段（油猴脚本核实）：video_id、title、post_date、web_link、
    video_img（AES 文件，封面留空）；其余字段按常见名宽容取：
    content/intro/description、status、dvd_id、lines。
    返回 dict：title / intro / remark / dvd_id / lines / episodes。
    """
    if not isinstance(content, dict):
        content = {}
    title = _clean(content.get("title", content.get("name", "")))
    if not title:
        title = str(vid)
    intro = _clean(
        content.get(
            "content",
            content.get(
                "intro", content.get("description", content.get("plot", ""))
            ),
        )
    )
    remark = " ".join(
        x
        for x in [
            _clean(content.get("post_date", "")),
            _clean(content.get("status", content.get("update_status", ""))),
            _clean(content.get("duration", "")),
        ]
        if x
    )
    dvd_id = content.get("dvd_id", content.get("dvdId", ""))
    if dvd_id is not None:
        dvd_id = str(dvd_id).strip()
    else:
        dvd_id = ""
    lines = []
    raw_lines = content.get("lines", content.get("play_lines", content.get("line_list", [])))
    if isinstance(raw_lines, list):
        for idx, line in enumerate(raw_lines):
            if isinstance(line, dict):
                name = _clean(
                    line.get(
                        "name",
                        line.get("line_name", line.get("title", "")),
                    )
                )
                lidx = line.get("line_idx", line.get("idx", idx))
            else:
                name, lidx = _clean(line), idx
            if not name:
                name = "线路%s" % (idx + 1)
            lines.append((str(lidx), name))
    eps = []
    for key in ("episodes", "episode_list", "video_list", "videos"):
        val = content.get(key)
        if val:
            eps = _parse_episodes(val)
            if eps:
                break
    return {
        "title": title,
        "intro": intro,
        "remark": remark,
        "dvd_id": dvd_id,
        "lines": lines,
        "episodes": eps,
    }


def _parse_html_list(html):
    """HTML 兜底：从页面里找视频条目。

    站首页是 Flutter 加载壳，正常情况这里什么都找不到；
    只为万一哪天站改回服务端渲染留的宽容解析：
    单双引号、相对/绝对链接都能认；优先认内嵌 JSON 里的
    video_id，其次认 /video/{数字 id} 链接。
    """
    videos = []
    seen = set()
    if not html:
        return videos
    for m in re.finditer(
        r'"video_id"\s*:\s*"?(\d+)"?', html
    ):
        vid = m.group(1)
        if vid in seen:
            continue
        seen.add(vid)
        title = ""
        near = html[max(0, m.start() - 400):m.end() + 400]
        t = re.search(r'"title"\s*:\s*"([^"]+)"', near)
        if t:
            title = _clean(t.group(1))
        videos.append(
            {
                "vod_id": vid,
                "vod_name": title or vid,
                "vod_pic": "",
                "vod_remarks": "",
            }
        )
    if videos:
        return videos
    for href, vid, name in re.findall(
        r'''<a[^>]+href=["']([^"']*?/video/(\d+)[^"']*)["'][^>]*>(.*?)</a>''',
        html,
        re.S,
    ):
        if vid in seen:
            continue
        seen.add(vid)
        videos.append(
            {
                "vod_id": vid,
                "vod_name": _clean(name) or vid,
                "vod_pic": "",
                "vod_remarks": "",
            }
        )
    return videos


def _parse_html_nav(html):
    """HTML 兜底：从页面导航里找分类链接，返回 [(名字, href)]。"""
    cats = []
    seen = set()
    if not html:
        return cats
    for href, name in re.findall(
        r'''<a[^>]+href=["']([^"']+)["'][^>]*>([^<]{1,20})</a>''', html
    ):
        name = _clean(name)
        if not name or href in seen:
            continue
        if "/video/" in href or "javascript" in href or href in ("#", "/"):
            continue
        seen.add(href)
        cats.append((name, href))
    return cats


def find_stream(html):
    """在播放页 HTML 里找 m3u8/mp4 直链，找到就返回，找不到返回 ''。

    本站是 Flutter 壳，播放页 HTML 里一般没有明文地址；
    这里只是按 ptt6 模板留的最后一道查找。
    """
    if not html:
        return ""
    for pat in (
        r'"(https?://[^"\s<>]+\.m3u8[^"\s<>]*)"',
        r"'(https?://[^'\s<>]+\.m3u8[^'\s<>]*)'",
        r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)',
        r'"(https?://[^"\s<>]+\.mp4[^"\s<>]*)"',
        r'(https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*)',
    ):
        m = re.search(pat, html)
        if m:
            return m.group(1)
    return ""


class Spider(_BaseSpider):
    title = "yuese"
    lang = "zh"
    searchable = 1  # 搜索接口 videos/search 在 App 里存在；API 不通时返回空
    filterable = 0
    quickSearch = 0

    def __init__(self):
        try:
            import requests

            self._req = requests.Session()
            self._req.headers.update(UA)
        except Exception:
            self._req = None

    def getName(self):
        return self.title

    def init(self, extend=""):
        return

    def _get(self, url):
        if self._req is None:
            return ""
        try:
            r = self._req.get(url, timeout=15)
            r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception:
            return ""

    def _api(self, path, params=None):
        """调本站 JSON 接口。

        GET {API}/api/{path}?{params}，返回信封里的 content；
        error 不为 0、content 为空、解密串、超时、异常都返回 None。
        实测：裸请求会被拒（error 9527），见文件头第 3 条。
        """
        if self._req is None:
            return None
        try:
            r = self._req.get(
                "%s/api/%s" % (API, path),
                params=params or {},
                timeout=12,
            )
            data = r.json()
        except Exception:
            return None
        if not isinstance(data, dict):
            return None
        try:
            if int(data.get("error", -1)) != 0:
                return None
        except Exception:
            return None
        content = data.get("content", None)
        if isinstance(content, str):
            # 加密后 content 可能是 JSON 字符串，再解一次；
            # 解不开说明是加密串，直接放弃
            try:
                content = json.loads(content)
            except Exception:
                return None
        return content

    def _get_home_html(self):
        """轮流试几个站域名，取第一个含视频痕迹的首页 HTML。

        站是 Flutter 壳，正常情况每个域名都只有加载壳，
        含 "video_id" 或 "/video/" 才算有内容；都没有就返回 ""。
        """
        if self._req is None:
            return ""
        for base in BASES:
            html = self._get(base + "/")
            if html and ('"video_id"' in html or "/video/" in html):
                return html
        return ""

    def homeContent(self, filter=""):
        # 先走接口：videos/classification
        content = self._api("videos/classification", {})
        cats = _parse_categories(content) if content is not None else []
        if not cats:
            # 再试首页接口的 nav_list
            content = self._api("videos/index_byall", {})
            if content is not None:
                cats = _parse_nav_list(content)
        if not cats:
            # 再试首页 HTML 导航（Flutter 壳里一般没有）
            html = self._get_home_html()
            nav = _parse_html_nav(html)
            cats = [(name, href) for name, href in nav][:20]
        if not cats:
            # 回退：只有一个"首页推荐"，对应 videos/index 不带分类
            cats = [("首页推荐", "home")]
        return {
            "class": [{"type_id": tid, "type_name": name} for name, tid in cats],
        }

    def homeVideoContent(self):
        content = self._api(
            "videos/index",
            {"page": 1, "size": PAGE_SIZE, "sort": "new"},
        )
        items = _parse_items(content) if content is not None else []
        if not items:
            html = self._get_home_html()
            items = _parse_html_list(html)
        return {"list": items}

    def homeVod(self):
        try:
            return self.homeVideoContent()
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter="", extend=None):
        extend = extend or {}
        params = {"page": int(pg), "size": PAGE_SIZE, "sort": "new"}
        # tid 是分类 id（数字）时带上 categories；
        # "home" 或 HTML 导航 href 时不带分类，只取首页列表
        if tid and tid != "home" and not str(tid).startswith("http"):
            try:
                if int(tid) > 0:
                    params["categories"] = int(tid)
            except Exception:
                pass
        content = self._api("videos/index", params)
        items = _parse_items(content) if content is not None else []
        total = 0
        if isinstance(content, dict):
            try:
                total = int(content.get("total", 0) or 0)
            except Exception:
                total = 0
        if total > 0:
            pagecount = (total + PAGE_SIZE - 1) // PAGE_SIZE
        else:
            pagecount = int(pg)
        if not items and str(tid).startswith("http"):
            # HTML 导航分类的兜底：直接抓该链接的页面
            html = self._get(_abs(str(tid)))
            items = _parse_html_list(html)
        return {
            "list": items,
            "page": int(pg),
            "pagecount": pagecount,
            "limit": PAGE_SIZE,
            "total": total if total > 0 else 999999,
        }

    def detailContent(self, ids):
        vid = str(ids[0])
        content = self._api("videos/detail", {"id": vid})
        d = _parse_detail(content, vid) if content is not None else None
        if d is None:
            # 接口不通时试 HTML 详情页（Flutter 壳里一般没有内容）
            html = self._get("%s/video/%s" % (BASE, vid))
            items = _parse_html_list(html)
            name = items[0]["vod_name"] if items else vid
            d = {
                "title": name,
                "intro": "",
                "remark": "",
                "dvd_id": "",
                "lines": [],
                "episodes": [],
            }
        # 有 dvd_id 且详情里没给分集时，再调 list_bydvd 取分集
        eps = d["episodes"]
        if not eps and d["dvd_id"]:
            dvd = self._api(
                "videos/list_bydvd",
                {
                    "dvd_id": d["dvd_id"],
                    "page": 1,
                    "size": PAGE_SIZE,
                    "sort": "title_asc",
                },
            )
            if dvd is not None:
                eps = _parse_episodes(dvd)
        if not eps:
            # 单片：只有这一集，播放 id 就是 video_id 本身
            eps = [(vid, "正片")]
        lines = d["lines"]
        if not lines:
            lines = [("", "默认线路")]
        play_from = []
        play_url = []
        name_count = {}
        for line_no, line_name in lines:
            cnt = name_count.get(line_name, 0) + 1
            name_count[line_name] = cnt
            if cnt > 1:
                line_name = "%s%d" % (line_name, cnt)
            play_from.append(line_name)
            eps_text = []
            for ep_vid, ep_title in eps:
                eps_text.append("%s$%s" % (ep_title, ep_vid))
            play_url.append("#".join(eps_text))
        # 线路按 4K 在前、标清在后的规则排序
        paired = sorted(
            zip(play_from, play_url),
            key=lambda item: _line_rank(item[0], PLAY_LINE_ORDER),
        )
        if paired:
            play_from, play_url = [x[0] for x in paired], [x[1] for x in paired]
        vod = {
            "vod_id": vid,
            "vod_name": d["title"],
            "vod_pic": "",
            "vod_year": "",
            "vod_area": "",
            "type_name": "",
            "vod_remarks": d["remark"],
            "vod_content": d["intro"],
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        # 搜索接口 videos/search 在 App 里存在；
        # API 不通（error 9527）时返回空，不编结果
        content = self._api(
            "videos/search",
            {"keyword": key, "page": int(pg), "size": PAGE_SIZE, "sort": "new"},
        )
        items = _parse_items(content) if content is not None else []
        return {"list": items}

    def playerContent(self, flag, id, vipFlags=None):
        # id 是分集的 video_id（数字），按油猴脚本核实的模板拼地址；
        # 模板未验证能播（CDN 本机连不上），id 不是数字时返回空。
        # 先在播放页 HTML 里再找一次明文 m3u8/mp4（一般没有），
        # 找不到就用模板拼，拼不出返回空地址（播不了）。
        url = ""
        vid = str(id).strip()
        m = re.search(r"(\d+)", vid)
        if m:
            url = _build_play_url(m.group(1))
        if not url and vid.startswith("http"):
            html = self._get(vid)
            url = find_stream(html) if html else ""
        return {
            "parse": 0,
            "playUrl": url,
            "url": url,
            "header": dict(UA),
        }

    def localProxy(self, param):
        return [200, "video/MP2T", None, ""]

    def isVideoFormat(self, url):
        return ".m3u8" in url or ".mp4" in url

    def manualVideoCheck(self):
        return
