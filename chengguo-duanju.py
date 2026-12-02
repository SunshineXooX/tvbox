# -*- coding: utf-8 -*-
# 橙果短剧 (chengguodj.com) -> TVBox Python 爬虫源
#
# 结构来源：作者的 .idjplugin 插件（chengguo_8_3n95.idjplugin，JS 已混淆，
# 但字符串表已解出，结论可信）。接口地址、端点、加密参数、字段名全部
# 来自该插件；2026-12-02 实时浏览器实测已证实两件事：KEY/IV 正确、
# 解密流程正确（GET 返回的 data 解出 METHOD_NOT_ALLOWED），且方法
# 必须是 POST。成功路径的返回字段结构仍来自插件，未经真实样本核对，
# 之后拿到真实返回样本时以样本为准修正。
# AES 密钥/IV 是插件内置的固定值（见下 AES_KEY / AES_IV），不是从站上
# 动态取的；如果站方换密钥，解密会失败，需要重新从插件里取。
#
# 站点：WEB https://chengguodj.com，API https://api2.chengguodj.com。
# 全部接口 POST（2026-12-02 实时浏览器实测：GET 返回解密后
# {"success":false,"error":{"code":"METHOD_NOT_ALLOWED",
# "message":"请求方法不被允许"}}；插件 call() 不传 "GET" 时一律 POST，
# body 为 JSON）。外层返回 {"errcode":0,"timestamp":...,
# "data":"<base64>","sign":"..."}，base64 解出 AES-128-CBC
# 加密的 JSON（PKCS7 填充），解密后才是真正的 JSON：
# {"success":bool,"data":{...}|null,"error":{code,message},
# "trace_id":...,"meta":{...}}；success 为 false 时按失败处理，
# 取 error.message 展示。
# 解密用纯 Python 实现（下面 _AES_SBOX … FastAesCbc，抄自参考文件
# workspace/user/files/____2_0f3a.py 约 33–136 行），不 import
# Crypto / cryptography——TVBox 的 py 环境里没有这些模块。
#
# 短剧协议（见 ~/workspace/custom-skills/tvbox_shortdrama_protocol/SKILL.md）：
#   源名带 [短]，订阅配置里再写 category "短剧"，进手机端短剧页签；
#   详情带 vod_detail 快照；不加 vod_flags（分集只有集号和标题，
#   没有副标题/剧照数据）；不加 dramaInfo / comment / danmaku 等
#   扩展方法，站里没有这些数据。
#
# 播放限制：播放地址来自 POST /api/v1/dramas/{id}/episodes/{ep} 的
# data.media（url / h265_url / source_url 第一个非空的），目前只按
# 插件结构写，没拿真实接口验证过；media 里没有明文地址时
# playerContent 返回空，不编地址。
#
# 未在 TVBox 实测。
#
# 用法（TVBox，手机端短剧页签）：
#   把本文件放进 TVBox 的 py 爬虫目录，订阅配置里写：
#   {"key": "chengguo-duanju", "name": "橙果短剧[短]",
#    "type": 3, "api": "<本文件地址>", "category": "短剧"}

import base64
import gzip
import http.cookiejar
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
import zlib
from urllib.parse import quote

try:
    from base.spider import Spider as SpiderBase
except Exception:
    SpiderBase = object

WEB = "https://chengguodj.com"
API = "https://api2.chengguodj.com"
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.6 "
    "Mobile/15E148 Safari/604.1"
)
# 插件内置的 AES-128-CBC 密钥/IV（见文件头说明）。
AES_KEY = b"2acf7e91e9864673"
AES_IV = b"1c29882d3ddfcfd6"
PAGE_SIZE = 30

_AES_SBOX = (
    0x63,
    0x7C,
    0x77,
    0x7B,
    0xF2,
    0x6B,
    0x6F,
    0xC5,
    0x30,
    0x01,
    0x67,
    0x2B,
    0xFE,
    0xD7,
    0xAB,
    0x76,
    0xCA,
    0x82,
    0xC9,
    0x7D,
    0xFA,
    0x59,
    0x47,
    0xF0,
    0xAD,
    0xD4,
    0xA2,
    0xAF,
    0x9C,
    0xA4,
    0x72,
    0xC0,
    0xB7,
    0xFD,
    0x93,
    0x26,
    0x36,
    0x3F,
    0xF7,
    0xCC,
    0x34,
    0xA5,
    0xE5,
    0xF1,
    0x71,
    0xD8,
    0x31,
    0x15,
    0x04,
    0xC7,
    0x23,
    0xC3,
    0x18,
    0x96,
    0x05,
    0x9A,
    0x07,
    0x12,
    0x80,
    0xE2,
    0xEB,
    0x27,
    0xB2,
    0x75,
    0x09,
    0x83,
    0x2C,
    0x1A,
    0x1B,
    0x6E,
    0x5A,
    0xA0,
    0x52,
    0x3B,
    0xD6,
    0xB3,
    0x29,
    0xE3,
    0x2F,
    0x84,
    0x53,
    0xD1,
    0x00,
    0xED,
    0x20,
    0xFC,
    0xB1,
    0x5B,
    0x6A,
    0xCB,
    0xBE,
    0x39,
    0x4A,
    0x4C,
    0x58,
    0xCF,
    0xD0,
    0xEF,
    0xAA,
    0xFB,
    0x43,
    0x4D,
    0x33,
    0x85,
    0x45,
    0xF9,
    0x02,
    0x7F,
    0x50,
    0x3C,
    0x9F,
    0xA8,
    0x51,
    0xA3,
    0x40,
    0x8F,
    0x92,
    0x9D,
    0x38,
    0xF5,
    0xBC,
    0xB6,
    0xDA,
    0x21,
    0x10,
    0xFF,
    0xF3,
    0xD2,
    0xCD,
    0x0C,
    0x13,
    0xEC,
    0x5F,
    0x97,
    0x44,
    0x17,
    0xC4,
    0xA7,
    0x7E,
    0x3D,
    0x64,
    0x5D,
    0x19,
    0x73,
    0x60,
    0x81,
    0x4F,
    0xDC,
    0x22,
    0x2A,
    0x90,
    0x88,
    0x46,
    0xEE,
    0xB8,
    0x14,
    0xDE,
    0x5E,
    0x0B,
    0xDB,
    0xE0,
    0x32,
    0x3A,
    0x0A,
    0x49,
    0x06,
    0x24,
    0x5C,
    0xC2,
    0xD3,
    0xAC,
    0x62,
    0x91,
    0x95,
    0xE4,
    0x79,
    0xE7,
    0xC8,
    0x37,
    0x6D,
    0x8D,
    0xD5,
    0x4E,
    0xA9,
    0x6C,
    0x56,
    0xF4,
    0xEA,
    0x65,
    0x7A,
    0xAE,
    0x08,
    0xBA,
    0x78,
    0x25,
    0x2E,
    0x1C,
    0xA6,
    0xB4,
    0xC6,
    0xE8,
    0xDD,
    0x74,
    0x1F,
    0x4B,
    0xBD,
    0x8B,
    0x8A,
    0x70,
    0x3E,
    0xB5,
    0x66,
    0x48,
    0x03,
    0xF6,
    0x0E,
    0x61,
    0x35,
    0x57,
    0xB9,
    0x86,
    0xC1,
    0x1D,
    0x9E,
    0xE1,
    0xF8,
    0x98,
    0x11,
    0x69,
    0xD9,
    0x8E,
    0x94,
    0x9B,
    0x1E,
    0x87,
    0xE9,
    0xCE,
    0x55,
    0x28,
    0xDF,
    0x8C,
    0xA1,
    0x89,
    0x0D,
    0xBF,
    0xE6,
    0x42,
    0x68,
    0x41,
    0x99,
    0x2D,
    0x0F,
    0xB0,
    0x54,
    0xBB,
    0x16,
)
_AES_INV_SBOX = [0] * 256
for _i, _v in enumerate(_AES_SBOX):
    _AES_INV_SBOX[_v] = _i
_AES_INV_SBOX = tuple(_AES_INV_SBOX)
_AES_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _aes_xtime(a):
    return (((a << 1) ^ 0x1B) & 0xFF) if (a & 0x80) else ((a << 1) & 0xFF)


def _aes_gmul(a, b):
    p = 0
    while b:
        if b & 1:
            p ^= a
        a = _aes_xtime(a)
        b >>= 1
    return p


_AES_M09 = tuple(_aes_gmul(i, 0x09) for i in range(256))
_AES_M0B = tuple(_aes_gmul(i, 0x0B) for i in range(256))
_AES_M0D = tuple(_aes_gmul(i, 0x0D) for i in range(256))
_AES_M0E = tuple(_aes_gmul(i, 0x0E) for i in range(256))


def _aes_expand_key(key):
    ek = list(key)
    for i in range(10):
        t = ek[-4:]
        t = t[1:] + t[:1]
        t = [_AES_SBOX[b] for b in t]
        t[0] ^= _AES_RCON[i]
        for _j in range(4):
            t = [t[k] ^ ek[-16 + k] for k in range(4)]
            ek += t
    return [ek[i : i + 16] for i in range(0, 176, 16)]


def _aes_decrypt_block(blk, rk):
    s = [a ^ b for a, b in zip(blk, rk[10])]
    for r in range(9, 0, -1):
        s = [
            s[0],
            s[13],
            s[10],
            s[7],
            s[4],
            s[1],
            s[14],
            s[11],
            s[8],
            s[5],
            s[2],
            s[15],
            s[12],
            s[9],
            s[6],
            s[3],
        ]
        s = [_AES_INV_SBOX[b] for b in s]
        s = [a ^ b for a, b in zip(s, rk[r])]
        o = [0] * 16
        for c in range(4):
            a0, a1, a2, a3 = s[c * 4], s[c * 4 + 1], s[c * 4 + 2], s[c * 4 + 3]
            o[c * 4] = _AES_M0E[a0] ^ _AES_M0B[a1] ^ _AES_M0D[a2] ^ _AES_M09[a3]
            o[c * 4 + 1] = _AES_M09[a0] ^ _AES_M0E[a1] ^ _AES_M0B[a2] ^ _AES_M0D[a3]
            o[c * 4 + 2] = _AES_M0D[a0] ^ _AES_M09[a1] ^ _AES_M0E[a2] ^ _AES_M0B[a3]
            o[c * 4 + 3] = _AES_M0B[a0] ^ _AES_M0D[a1] ^ _AES_M09[a2] ^ _AES_M0E[a3]
        s = o
    s = [
        s[0],
        s[13],
        s[10],
        s[7],
        s[4],
        s[1],
        s[14],
        s[11],
        s[8],
        s[5],
        s[2],
        s[15],
        s[12],
        s[9],
        s[6],
        s[3],
    ]
    s = [_AES_INV_SBOX[b] for b in s]
    return bytes(a ^ b for a, b in zip(s, rk[0]))


class FastAesCbc(object):
    def __init__(self, key, iv):
        self.rk = _aes_expand_key(key)
        self.iv = bytes(iv)

    def decrypt(self, data):
        out = bytearray()
        prev = self.iv
        for i in range(0, len(data) - 15, 16):
            blk = _aes_decrypt_block(data[i : i + 16], self.rk)
            out += bytes(a ^ b for a, b in zip(blk, prev))
            prev = data[i : i + 16]
        if not out:
            return b""
        pad = out[-1]
        if 1 <= pad <= 16 and bytes(out[-pad:]) == bytes([pad]) * pad:
            del out[-pad:]
        return bytes(out)


# 线路 code -> 中文名（真实 /api/v1/dramas 的 filter_options.lines）
_LINE_NAMES = {
    "yuanchuang": "橙果原创",
    "aiduanju": "AI短剧",
    "zhenren": "真人短剧",
    "mogai": "AI魔改",
    "manju": "AI漫剧",
}


def _int(v, default=0):
    try:
        return int(v)
    except Exception:
        return default


def _page(pg):
    p = _int(pg, 1)
    return p if p > 0 else 1


def _cover(cover):
    """封面地址规则（插件）：http 开头的原封面走 WEB/_img/<base64>.jpeg，
    否则直接拼到 WEB 后面。真实接口的 cover 是对象
    {url, fallback_url, encrypted, ...}，先取 url/fallback_url 再走规则。"""
    if isinstance(cover, dict):
        cover = cover.get("url") or cover.get("fallback_url") or ""
    c = str(cover or "").strip()
    if not c:
        return ""
    if c.startswith("http://") or c.startswith("https://"):
        b64 = base64.b64encode(c.encode("utf-8")).decode("ascii")
        return WEB + "/_img/" + b64 + ".jpeg"
    if c.startswith("//"):
        return "https:" + c
    if c.startswith("/"):
        return WEB + c
    return WEB + "/" + c


def _channel_name(node):
    ch = node.get("channel") if isinstance(node, dict) else None
    if ch is None and isinstance(node, dict):
        # 列表接口（/api/v1/dramas）里线路叫 line，不是 channel
        ch = node.get("line")
    if isinstance(ch, str):
        # 搜索/标签接口里 channel 是线路 code（aiduanju…），按真实
        # filter_options.lines 的 code->name 映射成中文名
        return _LINE_NAMES.get(ch.strip(), ch.strip())
    if isinstance(ch, dict):
        return str(ch.get("name") or "").strip()
    return ""


def _item_remarks(item, channel=""):
    parts = []
    total = _int(
        item.get("total_episode_count")
        or item.get("published_episode_count")
        or item.get("total_episodes")
    )
    if total > 0:
        parts.append("%d集" % total)
    ch = channel or _channel_name(item)
    if ch:
        parts.append(ch)
    return " · ".join(parts)


def _parse_item(item, channel=""):
    did = str(item.get("id") or "")
    return {
        "vod_id": did,
        "vod_name": str(item.get("title") or did),
        "vod_pic": _cover(item.get("cover") or ""),
        "vod_remarks": _item_remarks(item, channel),
    }


def _collect_home_items(node, out, seen, channel=""):
    """从 /api/v1/home 的 channel_sections / hot / featured / freshest 里
    递归收集条目：每项可能是数组，也可能是含 items 数组的对象。"""
    if isinstance(node, list):
        for it in node:
            _collect_home_items(it, out, seen, channel)
    elif isinstance(node, dict):
        ch = _channel_name(node) or channel
        if isinstance(node.get("items"), list):
            _collect_home_items(node["items"], out, seen, ch)
        elif node.get("id") is not None and node.get("title"):
            did = str(node["id"])
            if did not in seen:
                seen.add(did)
                out.append(_parse_item(node, ch))
        else:
            for v in node.values():
                _collect_home_items(v, out, seen, ch)


def _pack_id(drama_id, ep_num):
    """拼集 id：剧 id 的纯数字部分 + 集号补成 3 位。
    例如剧 123456 第 1 集 -> "123456001"。"""
    digits = re.sub(r"\D", "", str(drama_id))
    return "%s%03d" % (digits, _int(ep_num))


def _unpack_id(packed):
    """拆集 id -> (剧 id, 集号)，拆不出返回 ("", 0)。"""
    pid = str(packed or "").strip()
    if len(pid) < 4 or not pid[-3:].isdigit():
        return "", 0
    return pid[:-3], _int(pid[-3:])


class Spider(SpiderBase):
    title = "橙果短剧[短]"
    lang = "zh"
    searchable = 1  # /api/v1/search 实测结构来自插件，见文件头
    filterable = 0
    quickSearch = 0

    def __init__(self):
        self._cipher = FastAesCbc(AES_KEY, AES_IV)
        self._ctx = ssl.create_default_context()
        self._ctx.check_hostname = False
        self._ctx.verify_mode = ssl.CERT_NONE
        self._cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self._cj),
            urllib.request.HTTPSHandler(context=self._ctx),
        )

    def init(self, extend=""):
        return True

    def getName(self):
        return self.title

    def destroy(self):
        return

    def _headers(self):
        return {
            "User-Agent": UA,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Origin": WEB,
            "Referer": WEB + "/",
        }

    def _fetch(self, url, body=None):
        """POST JSON（body 为 None 时发 {}）；urllib 里 data 非空即 POST。"""
        if not url:
            return {"code": 0, "text": "", "bytes": b"", "err": "empty url"}
        payload = json.dumps(body if body is not None else {}).encode("utf-8")
        last_err = ""
        for attempt in range(2):
            try:
                req = urllib.request.Request(url, data=payload, headers=self._headers())
                with self.opener.open(req, timeout=15) as resp:
                    raw = resp.read()
                    enc = resp.headers.get("Content-Encoding", "")
                    if raw.startswith(b"\x1f\x8b") or enc == "gzip":
                        raw = gzip.decompress(raw)
                    elif enc == "deflate":
                        try:
                            raw = zlib.decompress(raw)
                        except Exception:
                            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    try:
                        text = raw.decode("utf-8")
                    except Exception:
                        text = raw.decode("latin1", errors="ignore")
                    return {
                        "code": resp.getcode(),
                        "text": text,
                        "bytes": raw,
                        "err": "",
                    }
            except urllib.error.HTTPError as e:
                last_err = "HTTP %s" % e.code
                try:
                    err_raw = e.read().decode("utf-8", errors="ignore")
                except Exception:
                    err_raw = ""
                return {"code": e.code, "text": err_raw, "bytes": b"", "err": str(e)}
            except Exception as e:
                last_err = str(e)
                if attempt == 0:
                    continue
                return {"code": -1, "text": "", "bytes": b"", "err": last_err}
        return {"code": -1, "text": "", "bytes": b"", "err": last_err}

    def _api(self, path, body=None):
        """POST API 路径，解密后返回 (data, err)：成功 data 为解密后 JSON
        的 data 部分；失败 data 为 None，err 为展示用的文案。"""
        res = self._fetch(API + path, body)
        try:
            outer = json.loads(res.get("text", ""))
        except Exception:
            return None, "接口返回不是 JSON"
        enc = outer.get("data") if isinstance(outer, dict) else None
        if not enc:
            return None, "接口没有 data 字段"
        try:
            raw = base64.b64decode(enc)
            plain = self._cipher.decrypt(raw)
            inner = json.loads(plain.decode("utf-8"))
        except Exception as e:
            return None, "解密失败: %s" % e
        if isinstance(inner, dict) and inner.get("success") is False:
            err = inner.get("error") or {}
            msg = ""
            if isinstance(err, dict):
                msg = str(err.get("message") or "")
            return None, msg or str(inner.get("message") or "接口返回失败")
        if isinstance(inner, dict):
            return inner.get("data"), ""
        return inner, ""

    def homeContent(self, filter=""):
        data, _err = self._api("/api/v1/dramas", {"page": 1, "page_size": PAGE_SIZE})
        classes = []
        if data:
            # 真实接口：线路/标签在 data.filter_options 里，
            # 线路用 code（yuanchuang…），标签用 slug
            opts = data.get("filter_options") or {}
            for ln in opts.get("lines") or []:
                lid = str(ln.get("code") or ln.get("id") or "")
                if lid:
                    classes.append(
                        {
                            "type_id": "line:" + lid,
                            "type_name": str(ln.get("name") or lid),
                        }
                    )
            for t in (opts.get("tags") or [])[:10]:
                slug = str(t.get("slug") or t.get("id") or "")
                if slug:
                    classes.append(
                        {
                            "type_id": "tag:" + slug,
                            "type_name": str(t.get("name") or slug),
                        }
                    )
        result = {"class": classes}
        if filter:
            result["filters"] = {}
        return result

    def homeVideoContent(self):
        data, _err = self._api("/api/v1/home", {})
        vods = []
        seen = set()
        if data:
            for key in ("channel_sections", "hot", "featured", "freshest"):
                _collect_home_items(data.get(key), vods, seen)
        return {"list": vods[:30]}

    def homeVod(self):
        try:
            return self.homeVideoContent()
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter="", extend=None):
        page = _page(pg)
        tid = str(tid or "").strip()
        if tid.startswith("tag:"):
            path = "/api/v1/tags/%s?page=%d" % (quote(tid[4:]), page)
        elif tid.startswith("line:"):
            path = "/api/v1/channels/%s?page=%d" % (quote(tid[5:]), page)
        else:
            path = "/api/v1/channels/%s?page=%d" % (quote(tid), page)
        data, _err = self._api(path, {})
        if not data:
            return {"page": page, "pagecount": page, "limit": 0, "total": 0, "list": []}
        items = data.get("items") or []
        vods = [_parse_item(it) for it in items if isinstance(it, dict)]
        pag = data.get("pagination") or {}
        # /api/v1/channels 的分页叫 total_pages，/api/v1/tags 的叫 pages
        total_pages = _int(pag.get("total_pages") or pag.get("pages"))
        total = _int(pag.get("total")) or _int(data.get("total"))
        if total_pages > 0:
            pagecount = total_pages
        elif total > 0:
            pagecount = page + 1 if page * PAGE_SIZE < total else page
        else:
            pagecount = page + 1 if len(vods) >= PAGE_SIZE else page
        return {
            "page": page,
            "pagecount": pagecount,
            "limit": len(vods),
            "total": total,
            "list": vods,
        }

    def searchContent(self, key, quick=False, pg="1"):
        page = _page(pg)
        data, _err = self._api(
            "/api/v1/search?q=%s&page=%d" % (quote(str(key or "")), page), {}
        )
        if not data:
            return {"page": page, "pagecount": page, "limit": 0, "total": 0, "list": []}
        items = data.get("dramas") or data.get("items") or []
        vods = [_parse_item(it) for it in items if isinstance(it, dict)]
        # 真实搜索返回：总数在 totals.dramas，翻页看 pagination.dramas_has_more
        totals = data.get("totals") or {}
        total = _int(totals.get("dramas")) if isinstance(totals, dict) else 0
        pag = data.get("pagination") or {}
        has_more = pag.get("dramas_has_more")
        if has_more is None:
            has_next = total > 0 and page * PAGE_SIZE < total
        else:
            has_next = bool(has_more)
        return {
            "page": page,
            "pagecount": page + 1 if has_next else page,
            "limit": len(vods),
            "total": total,
            "list": vods,
        }

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids).strip()
        data, _err = self._api("/api/v1/dramas/%s" % quote(vid), {})
        if not data:
            return {"list": []}
        title = str(data.get("title") or vid)
        cover = _cover(data.get("cover") or "")
        intro = str(data.get("intro") or "")
        if not intro:
            alias = data.get("alias")
            if isinstance(alias, list):
                intro = " / ".join(str(x) for x in alias if x)
            else:
                intro = str(alias or "")
        ep_strs = []
        for ep in (data.get("episodes") or [])[:1500]:
            num = _int(ep.get("number"), len(ep_strs) + 1)
            etitle = str(ep.get("title") or "").strip()
            if etitle and not etitle.isdigit():
                name = etitle
            else:
                name = "第%d集" % num
            ep_strs.append("%s$%s" % (name, _pack_id(vid, num)))
        total = _int(data.get("total_episode_count"))
        if total > 0:
            remarks = "共 %d 集" % total
        elif ep_strs:
            remarks = "共 %d 集" % len(ep_strs)
        else:
            remarks = ""
        tags = []
        for t in (data.get("tags") or [])[:6]:
            if isinstance(t, dict):
                txt = str(t.get("name") or t.get("slug") or "").strip()
            else:
                txt = str(t or "").strip()
            if txt:
                tags.append({"text": txt})
        vod = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": cover,
            "vod_content": intro,
            "vod_remarks": remarks,
            "vod_play_from": "橙果短剧",
            "vod_play_url": "#".join(ep_strs),
            # 短剧协议：详情扩展快照（title / cover / intro 都是真实数据）。
            "vod_detail": {
                "title": title,
                "cover": cover,
                "intro": intro,
                "tags": tags,
            },
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        drama_id, ep_num = _unpack_id(id)
        if not drama_id or not ep_num:
            return {"parse": 0, "playUrl": "", "url": "", "header": self._headers()}
        data, _err = self._api(
            "/api/v1/dramas/%s/episodes/%d" % (quote(drama_id), ep_num), {}
        )
        url = ""
        if data:
            media = data.get("media") or {}
            if isinstance(media, str):
                url = media
            else:
                url = (
                    media.get("url")
                    or media.get("h265_url")
                    or media.get("source_url")
                    or ""
                )
        url = str(url or "").strip()
        # 含 .m3u8 走 hls，否则按 mp4：播放器按后缀识别，这里直接返回地址。
        return {"parse": 0, "playUrl": url, "url": url, "header": self._headers()}

    def isVideoFormat(self, url):
        low = str(url or "").lower()
        return ".m3u8" in low or ".mp4" in low

    def manualVideoCheck(self):
        return False
