# -*- coding: utf-8 -*-
# 爱果短剧 (aigo.me) -> dr_py / TVBox Python 爬虫源
#
# 写法对齐 huangguo-duanju.py / ptt6 v2：继承 base.spider.Spider，
# 带 title / lang / searchable / filterable / quickSearch；
# 播放走站内播放会话接口取直链，拿不到返回空，不编播放地址。
#
# 站点结构来源：作者的 .idjplugin 插件
# （workspace/user/files/aiguo_6_eqwz.idjplugin，JS 已混淆，
# 但字符串表已解出，结论可信；2026-12-02 另有实时浏览器
# 探测在跑，若探测结果与插件不一致，以探测为准）：
#   - 入口 https://aigo.me；UA 用 iPhone Safari，
#     Referer 为 https://aigo.me/。
#   - 分类 4 个：最新更新 /category?sort=updated；
#     黄果短剧 /category?categoryId=2fabdc14-040d-4521-a384-01ff6739f263；
#     爱果原创 /category?categoryId=550d33e8-fc22-4d3e-9548-80426fa68718；
#     魔改短剧 /category?categoryId=6d650047-4b52-4099-8f32-3edac58526ee。
#     翻页在地址后加 &page=N；页面出现 page=N+1 的链接即有下一页。
#   - 搜索 /search?q={关键词}&page=N。
#   - 列表卡片：/drama/{slug} 链接；标题取卡片内 <img alt>，
#     没有取 <p> 文字；封面取 <img src>（http 开头才用）；
#     备注取 span.text-xs 小标签（" · " 拼，最多 4 个，
#     第一个作 vod_remarks）。
#   - 详情 /drama/{slug}：标题 <h1>（没有取 <title> 去 "_" 后缀）；
#     封面 og:image；简介 meta description（去开头《...》、
#     去“在线试看”之后的内容）；分集抓 /play/...?ep=N&episodeId=...。
#   - 播放：POST /api/ui/episodes/{episodeId}/playback，
#     空 JSON body，返回 JSON 的 playUrl 即地址
#     （含 .m3u8 按 hls，否则按 mp4）。
#
# 登录墙限制（来自插件）：该站除第 1 集外需要登录账号才能播放
# （401 且文案含 IDENTITY_REQUIRED 即要登录）；第 1 集可直接播。
# playerContent 遇到 401/要登录时返回空地址，不编地址、不假装成功。
# 详情页简介首行已写明该限制。
#
# 限制：未在 TVBox 实测；播放接口来自插件参考，未在浏览器实测；
# 2 集起要登录，TVBox 里播不了（除非站内登录态能带过去）。
#
# 用法（TVBox）：
#   把本文件放进 TVBox 的 py 爬虫目录，源地址填本文件的本地路径/URL。
#   站名含 [短]，短剧页签可自动归类。

import json
import re
from urllib.parse import quote

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

BASE = "https://aigo.me"
UA = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/26.6 Mobile/15E148 Safari/604.1",
    "Referer": BASE + "/",
}
PLAY_HEADERS = dict(UA)
PLAY_HEADERS.update(
    {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": BASE,
    }
)

# 分类来自插件（4 个）
CATEGORIES = [
    ("最新更新", "all"),
    ("黄果短剧", "huangguo"),
    ("爱果原创", "aiguo"),
    ("魔改短剧", "mogai"),
]
CATEGORY_PATHS = {
    "all": "/category?sort=updated",
    "huangguo": "/category?categoryId=2fabdc14-040d-4521-a384-01ff6739f263",
    "aiguo": "/category?categoryId=550d33e8-fc22-4d3e-9548-80426fa68718",
    "mogai": "/category?categoryId=6d650047-4b52-4099-8f32-3edac58526ee",
}

# 列表卡片链接：/drama/{slug}/
DRAMA_RE = re.compile(r'/drama/([A-Za-z0-9_\-]{6,90})["\']')

# 分集：/play/...?ep={集号}&episodeId=admin-episode-{uuid}
EPISODE_RE = re.compile(
    r"""href=["']/play/[^"']*\?ep=(\d{1,4})&(?:amp;)?episodeId=(admin-episode-[0-9a-f\-]{36})["']"""
)
# 兜底：只抓集号（没有 episodeId 的集播不了）
EPISODE_NUM_RE = re.compile(r"\?ep=(\d{1,4})(?:[&\"]|&amp;)")


def _clean(text):
    s = re.sub(r"<[^>]+>", "", str(text or ""))
    for old, new in (
        ("&nbsp;", " "),
        ("&amp;", "&"),
        ("&quot;", '"'),
        ("&#39;", "'"),
        ("&lt;", "<"),
        ("&gt;", ">"),
    ):
        s = s.replace(old, new)
    return re.sub(r"\s+", " ", s).strip()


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


def parse_list(html):
    """解析列表页（分类页 / 搜索页）。

    卡片是 /drama/{slug} 链接；标题取卡片内 <img alt>，
    没有取 <p> 文字；封面取 <img src>（http 开头才用）；
    备注取 span.text-xs 小标签，最多 4 个，" · " 拼，
    第一个作 vod_remarks。
    """
    html = html or ""
    videos = []
    positions = []
    seen = set()
    for m in DRAMA_RE.finditer(html):
        slug = m.group(1)
        if slug in seen:
            continue
        seen.add(slug)
        positions.append((m.start(), slug))
    positions.sort()
    for i, (start, slug) in enumerate(positions):
        end = positions[i + 1][0] if i + 1 < len(positions) else len(html)
        window = html[start:end]
        name = ""
        im = re.search(r'<img[^>]*\salt="([^"]*)"', window, re.S)
        if im:
            name = _clean(im.group(1))
        if not name:
            pm = re.search(r"<p[^>]*>(.*?)</p>", window, re.S)
            if pm:
                name = _clean(pm.group(1))
        pic = ""
        sm = re.search(r'<img[^>]*\ssrc="(https?://[^"]+)"', window, re.S)
        if sm:
            pic = sm.group(1)
        tags = []
        for tm in re.finditer(
            r'<span[^>]*class="[^"]*text-xs[^"]*"[^>]*>(.*?)</span>', window, re.S
        ):
            t = _clean(tm.group(1))
            if t:
                tags.append(t)
            if len(tags) >= 4:
                break
        videos.append(
            {
                "vod_id": slug,
                "vod_name": name or slug,
                "vod_pic": pic,
                "vod_remarks": tags[0] if tags else "",
                "vod_content": " · ".join(tags) if tags else "",
            }
        )
    return videos


def parse_pagecount(html, pg):
    """分页：页面出现 page=N+1 的链接即有下一页，否则当前页就是末页。"""
    pg = int(pg)
    if re.search(r"[?&](?:amp;)?page=%d\b" % (pg + 1), html or ""):
        return pg + 1
    return pg


def parse_detail(html, slug):
    """解析详情页 /drama/{slug}：标题、封面、简介、分集。"""
    html = html or ""
    title = ""
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    if m:
        title = _clean(m.group(1))
    if not title:
        m = re.search(r"<title>(.*?)</title>", html, re.S)
        if m:
            title = _clean(m.group(1)).split("_")[0].strip()
    pic = ""
    m = re.search(r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"', html, re.S)
    if not m:
        m = re.search(
            r'<meta[^>]*content="([^"]+)"[^>]*property="og:image"', html, re.S
        )
    if m:
        pic = m.group(1)
    intro = ""
    m = re.search(r'<meta[^>]*name="description"[^>]*content="([^"]*)"', html, re.S)
    if not m:
        m = re.search(r'<meta[^>]*content="([^"]*)"[^>]*name="description"', html, re.S)
    if m:
        intro = _clean(m.group(1))
        intro = re.sub(r"^《[^》]*》", "", intro).strip()
        intro = intro.split("在线试看")[0].strip()
    episodes = {}
    for m in EPISODE_RE.finditer(html):
        episodes[int(m.group(1))] = m.group(2)
    if not episodes:
        for m in EPISODE_NUM_RE.finditer(html):
            episodes.setdefault(int(m.group(1)), "")
    return {
        "title": title or slug,
        "pic": pic,
        "intro": intro,
        "episodes": sorted(episodes.items()),
    }


class Spider(_BaseSpider):
    title = "爱果短剧[短]"
    lang = "zh"
    searchable = 1  # /search?q={关键词}&page=N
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
            r = self._req.get(url, timeout=20)
            r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception:
            return ""

    def _post_playback(self, episode_id):
        """POST /api/ui/episodes/{episodeId}/playback，返回 (状态码, 文本)。"""
        if self._req is None:
            return None, ""
        try:
            r = self._req.post(
                "%s/api/ui/episodes/%s/playback" % (BASE, episode_id),
                json={},
                headers=PLAY_HEADERS,
                timeout=20,
            )
            return r.status_code, r.text
        except Exception:
            return None, ""

    def _list_url(self, tid, pg):
        path = CATEGORY_PATHS.get(tid, CATEGORY_PATHS["all"])
        if str(pg) != "1":
            path += "&page=%s" % pg
        return BASE + path

    def homeContent(self, filter=""):
        return {
            "class": [{"type_id": tid, "type_name": name} for name, tid in CATEGORIES],
        }

    def homeVideoContent(self):
        html = self._get(BASE + CATEGORY_PATHS["all"])
        return {"list": parse_list(html)}

    def homeVod(self):
        try:
            return self.homeVideoContent()
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter="", extend=None):
        extend = extend or {}
        html = self._get(self._list_url(tid, pg))
        return {
            "list": parse_list(html),
            "page": int(pg),
            "pagecount": parse_pagecount(html, pg),
            "limit": 20,
            "total": 999999,
        }

    def detailContent(self, ids):
        slug = str(ids[0])
        html = self._get("%s/drama/%s" % (BASE, slug))
        d = parse_detail(html, slug)
        play_url = "#".join(
            "第%d集$%s" % (num, eid if eid else "ep%d" % num)
            for num, eid in d["episodes"]
        )
        intro = d["intro"]
        content = "（该站除第1集外需要登录账号才能播放）"
        if intro:
            content += "\n" + intro
        vod = {
            "vod_id": slug,
            "vod_name": d["title"],
            "vod_pic": d["pic"],
            "vod_content": content,
            "vod_detail": {
                "title": d["title"],
                "cover": d["pic"],
                "intro": intro,
            },
            "vod_play_from": "爱果短剧",
            "vod_play_url": play_url,
        }
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        if str(pg) == "1":
            url = "%s/search?q=%s" % (BASE, quote(key))
        else:
            url = "%s/search?q=%s&page=%s" % (BASE, quote(key), pg)
        html = self._get(url)
        return {
            "list": parse_list(html),
            "page": int(pg),
            "pagecount": parse_pagecount(html, pg),
            "limit": 20,
            "total": 999999,
        }

    def playerContent(self, flag, id, vipFlags=None):
        # id 是 detail 里给出的 episodeId（admin-episode-{uuid}）；
        # 只有集号的集（ep{数字}）没有 episodeId，播不了，返回空。
        episode_id = str(id or "")
        if not episode_id.startswith("admin-episode-"):
            return {"parse": 0, "playUrl": "", "url": "", "header": dict(UA)}
        status, text = self._post_playback(episode_id)
        # 401 / IDENTITY_REQUIRED = 要登录，返回空，不编地址、不假装成功。
        if status == 401 or "IDENTITY_REQUIRED" in (text or ""):
            return {"parse": 0, "playUrl": "", "url": "", "header": dict(UA)}
        url = ""
        try:
            data = json.loads(text or "")
            if isinstance(data, dict):
                url = data.get("playUrl") or ""
        except Exception:
            url = ""
        if not url:
            return {"parse": 0, "playUrl": "", "url": "", "header": dict(UA)}
        return {
            "parse": 0,
            "playUrl": url,
            "url": url,
            "type": "hls" if ".m3u8" in url else "mp4",
            "header": dict(UA),
        }

    def localProxy(self, param):
        return [200, "video/MP2T", None, ""]

    def isVideoFormat(self, url):
        return ".m3u8" in url or ".mp4" in url

    def manualVideoCheck(self):
        return
