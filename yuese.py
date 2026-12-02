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
#   - API：走站自身域名的 /api/ 代理（见下第 3 条），
#     如 https://ys.w6ep4k7t.icu/api/；直连
#     https://api.yueseglobal.com 一律返回 9527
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
#   3. 2026-12-02 修好的走法（已实测出数据）：
#      接口必须走站自身域名的 /api/ 代理，例如
#      https://ys.w6ep4k7t.icu/api/videos/index；直连
#      https://api.yueseglobal.com 一律返回
#      {"error":9527,...}（裸 GET、POST 明文、POST 加密体、
#      GET 带加密体都试过，全是 9527；备用域名
#      ys.24fwwn44.icu 的 /api/ 也通）。main.dart.js
#      里 ap6() 把 API 地址解析成“当前站域名 + /api/”，
#      所以 App 本身也是走同源代理，不是直连 API 域名。
#      请求侧不用加密：分类/列表/详情/搜索全是 GET 带
#      query 参数（h8/wC）；请求拦截器 qu 只在 POST
#      有 body 且 KeyApiEncryptConfig==="1" 时才加密
#      （bOQ），浏览类请求走不到那一步。
#      响应侧必须解密：content 是
#      {"encrypt":1,"encryptData":"base64..."}，按 bOR
#      逻辑 AES-128-CBC 解密，key 与 IV 都是
#      "LqzCOd16vnYhOHTz" 的 UTF-8（16 字节），PKCS7
#      填充；解出来是 JSON 字符串，个别端点（分类、
#      标签）解出来还是 {"error":0,"content":[...]}
#      再包一层，要继续拆。解密用本文件自带的纯
#      Python AES（TVBox 环境不保证有 Crypto 库），
#      已用本站真实密文验过。ENCRYPT 开关在
#      index_byall 返回里是 1。
#   4. 播放地址：详情接口直接给真实 video_url，例如
#      https://yuese.b-cdn.net/hls/contents/videos/
#      22000/22538/,22538.mp4,22538_720p.mp4,.urlset/
#      master.m3u8?k=...&t=...（k/t 签名，约 5 小时有效，
#      每次播放现取）。2026-12-02 实测该地址返回 200，
#      内容是多码率 master.m3u8，播放已验通（本机 curl）。
#      playerContent 分三档（v5，2026-12-02 学自别人写的同站爬虫）：
#      缓存里有签名 video_url（1080p）直接用；没有就拼无签名
#      b-cdn 模板 list-f1-v1-a1.m3u8（720p 上限，不调接口，
#      2026-12-02 实测 playlist/密钥/分片都返回 200）；模板不通
#      才调详情拿签名地址、switch_line 换线路、油猴模板兜底。
#      注意：未登录访客取 video_url 有严格限流，分两层——每 IP
#      每部片只能取一次、取完锁很久（同一部片 22 分钟未恢复）；
#      成功取一次后约 1-2 分钟内再取任何片都被限
#      （is_limit_over=1、video_url 为空、cdn_lines 为空，
#      闲置约 100 秒后恢复）。switch_line 也已验通：按线路 idx
#      换地址，如海外线路1 返回 english.usa-playstation.com
#      的签名 m3u8。详情其余字段（标题、简介、分类、标签）
#      不受限制影响。
#   5. 封面图是 AES 加密文件（脚本注"实际为 aes 文件无法
#      显示"；JS 里有 AES 解密与 /aes_image_cache），TVBox
#      直接加载显示不了。v6 试过 vod_pic 包成本机 localProxy
#      地址解密，本机实测能解出 JPEG，但 Daniu 的 TVBox 上
#      列表出来了封面仍是空白（本机代理没跑起来或不被该版本
#      支持），所以 v7 改走 Cloudflare Worker：
#      https://yuese-cover.niuniuniu5201213.workers.dev/?url=...
#      Worker 下载 .aes 后解密返回 JPEG（代码在
#      workspace/user/files/yuese-cover-worker/，纯 JS AES，
#      与本文件同逻辑，FIPS 向量与两张真封面逐字节验过）。
#      注意封面格式有两种：列表 320x180 缩略图实测是 CBC
#      （key "yuese!niubia!666"，IV=文件前 16 字节）；ECB
#      （文件是 Base64 文本，key "46cc793c53dc451b"）是在另一
#      个 40593 字节的文件上验过的，Worker 里 ECB 优先、CBC
#      兜底，两边都试。
#   6. 镜像站 profanemajesty.com/detail/7738153.html 只有
#      "影片资料、选集、剧情简介、立即播放、播放地址"和
#      "更新至14集"字样，结构与本站不等，只作"本站有分集
#      内容"的佐证，未照搬。
#   7. 登录接口 user/login、user/register、user/verify_code
#      存在；JSON 里有 is_limit_over（VIP 观看限制）字段。
#      本 py 不处理登录，未登录/非 VIP 可能播不了或有次数限制。
#
# 限制：
#   - 分类/列表/详情/搜索全走同源 /api/ 代理 + 响应 AES 解密；
#     代理域名失效时依次试 BASES 里下一个，全部不通返回空，
#     首页抓不到分类时回退到"首页推荐"一个分类。
#   - 播放分三档：缓存签名地址（1080p）、无签名模板（720p，
#     不调接口、限流无效）、调详情/换线路/旧模板兜底；
#     未登录访客取 video_url 限流分两层（每部片取一次后锁
#     很久；成功一次后约 1-2 分钟内再取也被限），也可换
#     网络或登录。
#   - 封面图是 AES 加密文件（.jpg.aes），直接给 TVBox 显示不了；
#     vod_pic 走 Cloudflare Worker 解密（ECB 优先、CBC 兜底），
#     Worker 不通或解密失败时该条目无图，其余功能不受影响。
#   - 分集接口 videos/list_bydvd 未验证（抽查 34 部详情全是
#     dvd_id=0 的单片）；线路 cdn_lines 已核实，VIP 线路
#     （vip_only/locked=1）未登录可能播不了；登录接口本 py
#     不处理。
#   - 未在 TVBox 实测。
#
# 用法：
#   把本文件放进 TVBox 的 py 爬虫目录，
#   源地址填本文件的本地路径/URL。

import json
import re
import urllib.parse

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

try:
    # 封面 ECB 解密的快路径：有 Crypto 库时用它，没有就走纯 Python；
    # TVBox 环境不保证有 Crypto 库，导入失败绝不能影响爬虫
    from Crypto.Cipher import AES as _CryptoAES
except Exception:
    _CryptoAES = None

# 站域名轮换：API 必须走站自身域名的 /api/ 代理（见文件头第 3 条），
# 直连 https://api.yueseglobal.com 一律返回 error 9527
BASES = [
    "https://ys.w6ep4k7t.icu",
    "https://ys.24fwwn44.icu",
    "https://yuese01.cc",
    "https://yuese02.cc",
    "https://yuese03.cc",
]
BASE = BASES[0]
# 响应 content 的 AES-128-CBC 密钥与 IV（main.dart.js 原文 bOQ/bOR，
# key 与 IV 都是 "LqzCOd16vnYhOHTz" 的 UTF-8，共 16 字节）
AES_KEY = b"LqzCOd16vnYhOHTz"
AES_IV = b"LqzCOd16vnYhOHTz"
# 封面 .aes 的解密密钥（两份别人写的同站爬虫核实，线上封面是 ECB）：
# ECB key "46cc793c53dc451b"；CBC 兜底 key "yuese!niubia!666"，IV=文件前 16 字节
_IMG_KEY_ECB = b"46cc793c53dc451b"
_IMG_KEY_CBC = b"yuese!niubia!666"
# 封面解密代理（Cloudflare Worker，v7 起 vod_pic 指到这里）：
# Worker 下载 .aes 后解密返回 JPEG；本机 localProxy 写法（v6）
# 在 Daniu 的 TVBox 上不出图，已弃用，localProxy 方法保留作兜底
COVER_PROXY = "https://yuese-cover.niuniuniu5201213.workers.dev"
# TVBox 本机图片代理（v6 用法，已弃用，见上）
PROXY_PATH = "http://127.0.0.1:9978/proxy?do=py"
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36",
    "Referer": BASE + "/",
}
PAGE_SIZE = 24

# ---- 纯 Python AES-128 解密（CBC + PKCS7）----
# TVBox 的 py 环境不保证有 Crypto 库，所以这里自带一份最小实现，
# 只用于解密接口返回的 encryptData（标准 FIPS-197 向量、Node 加密
# 往返、本站真实密文三重验过）。

import base64
import json

_AES_SBOX = (
    0x63, 0x7C, 0x77, 0x7B, 0xF2, 0x6B, 0x6F, 0xC5, 0x30, 0x01, 0x67, 0x2B, 0xFE, 0xD7, 0xAB, 0x76,
    0xCA, 0x82, 0xC9, 0x7D, 0xFA, 0x59, 0x47, 0xF0, 0xAD, 0xD4, 0xA2, 0xAF, 0x9C, 0xA4, 0x72, 0xC0,
    0xB7, 0xFD, 0x93, 0x26, 0x36, 0x3F, 0xF7, 0xCC, 0x34, 0xA5, 0xE5, 0xF1, 0x71, 0xD8, 0x31, 0x15,
    0x04, 0xC7, 0x23, 0xC3, 0x18, 0x96, 0x05, 0x9A, 0x07, 0x12, 0x80, 0xE2, 0xEB, 0x27, 0xB2, 0x75,
    0x09, 0x83, 0x2C, 0x1A, 0x1B, 0x6E, 0x5A, 0xA0, 0x52, 0x3B, 0xD6, 0xB3, 0x29, 0xE3, 0x2F, 0x84,
    0x53, 0xD1, 0x00, 0xED, 0x20, 0xFC, 0xB1, 0x5B, 0x6A, 0xCB, 0xBE, 0x39, 0x4A, 0x4C, 0x58, 0xCF,
    0xD0, 0xEF, 0xAA, 0xFB, 0x43, 0x4D, 0x33, 0x85, 0x45, 0xF9, 0x02, 0x7F, 0x50, 0x3C, 0x9F, 0xA8,
    0x51, 0xA3, 0x40, 0x8F, 0x92, 0x9D, 0x38, 0xF5, 0xBC, 0xB6, 0xDA, 0x21, 0x10, 0xFF, 0xF3, 0xD2,
    0xCD, 0x0C, 0x13, 0xEC, 0x5F, 0x97, 0x44, 0x17, 0xC4, 0xA7, 0x7E, 0x3D, 0x64, 0x5D, 0x19, 0x73,
    0x60, 0x81, 0x4F, 0xDC, 0x22, 0x2A, 0x90, 0x88, 0x46, 0xEE, 0xB8, 0x14, 0xDE, 0x5E, 0x0B, 0xDB,
    0xE0, 0x32, 0x3A, 0x0A, 0x49, 0x06, 0x24, 0x5C, 0xC2, 0xD3, 0xAC, 0x62, 0x91, 0x95, 0xE4, 0x79,
    0xE7, 0xC8, 0x37, 0x6D, 0x8D, 0xD5, 0x4E, 0xA9, 0x6C, 0x56, 0xF4, 0xEA, 0x65, 0x7A, 0xAE, 0x08,
    0xBA, 0x78, 0x25, 0x2E, 0x1C, 0xA6, 0xB4, 0xC6, 0xE8, 0xDD, 0x74, 0x1F, 0x4B, 0xBD, 0x8B, 0x8A,
    0x70, 0x3E, 0xB5, 0x66, 0x48, 0x03, 0xF6, 0x0E, 0x61, 0x35, 0x57, 0xB9, 0x86, 0xC1, 0x1D, 0x9E,
    0xE1, 0xF8, 0x98, 0x11, 0x69, 0xD9, 0x8E, 0x94, 0x9B, 0x1E, 0x87, 0xE9, 0xCE, 0x55, 0x28, 0xDF,
    0x8C, 0xA1, 0x89, 0x0D, 0xBF, 0xE6, 0x42, 0x68, 0x41, 0x99, 0x2D, 0x0F, 0xB0, 0x54, 0xBB, 0x16,
)
_AES_INV_SBOX = (
    0x52, 0x09, 0x6A, 0xD5, 0x30, 0x36, 0xA5, 0x38, 0xBF, 0x40, 0xA3, 0x9E, 0x81, 0xF3, 0xD7, 0xFB,
    0x7C, 0xE3, 0x39, 0x82, 0x9B, 0x2F, 0xFF, 0x87, 0x34, 0x8E, 0x43, 0x44, 0xC4, 0xDE, 0xE9, 0xCB,
    0x54, 0x7B, 0x94, 0x32, 0xA6, 0xC2, 0x23, 0x3D, 0xEE, 0x4C, 0x95, 0x0B, 0x42, 0xFA, 0xC3, 0x4E,
    0x08, 0x2E, 0xA1, 0x66, 0x28, 0xD9, 0x24, 0xB2, 0x76, 0x5B, 0xA2, 0x49, 0x6D, 0x8B, 0xD1, 0x25,
    0x72, 0xF8, 0xF6, 0x64, 0x86, 0x68, 0x98, 0x16, 0xD4, 0xA4, 0x5C, 0xCC, 0x5D, 0x65, 0xB6, 0x92,
    0x6C, 0x70, 0x48, 0x50, 0xFD, 0xED, 0xB9, 0xDA, 0x5E, 0x15, 0x46, 0x57, 0xA7, 0x8D, 0x9D, 0x84,
    0x90, 0xD8, 0xAB, 0x00, 0x8C, 0xBC, 0xD3, 0x0A, 0xF7, 0xE4, 0x58, 0x05, 0xB8, 0xB3, 0x45, 0x06,
    0xD0, 0x2C, 0x1E, 0x8F, 0xCA, 0x3F, 0x0F, 0x02, 0xC1, 0xAF, 0xBD, 0x03, 0x01, 0x13, 0x8A, 0x6B,
    0x3A, 0x91, 0x11, 0x41, 0x4F, 0x67, 0xDC, 0xEA, 0x97, 0xF2, 0xCF, 0xCE, 0xF0, 0xB4, 0xE6, 0x73,
    0x96, 0xAC, 0x74, 0x22, 0xE7, 0xAD, 0x35, 0x85, 0xE2, 0xF9, 0x37, 0xE8, 0x1C, 0x75, 0xDF, 0x6E,
    0x47, 0xF1, 0x1A, 0x71, 0x1D, 0x29, 0xC5, 0x89, 0x6F, 0xB7, 0x62, 0x0E, 0xAA, 0x18, 0xBE, 0x1B,
    0xFC, 0x56, 0x3E, 0x4B, 0xC6, 0xD2, 0x79, 0x20, 0x9A, 0xDB, 0xC0, 0xFE, 0x78, 0xCD, 0x5A, 0xF4,
    0x1F, 0xDD, 0xA8, 0x33, 0x88, 0x07, 0xC7, 0x31, 0xB1, 0x12, 0x10, 0x59, 0x27, 0x80, 0xEC, 0x5F,
    0x60, 0x51, 0x7F, 0xA9, 0x19, 0xB5, 0x4A, 0x0D, 0x2D, 0xE5, 0x7A, 0x9F, 0x93, 0xC9, 0x9C, 0xEF,
    0xA0, 0xE0, 0x3B, 0x4D, 0xAE, 0x2A, 0xF5, 0xB0, 0xC8, 0xEB, 0xBB, 0x3C, 0x83, 0x53, 0x99, 0x61,
    0x17, 0x2B, 0x04, 0x7E, 0xBA, 0x77, 0xD6, 0x26, 0xE1, 0x69, 0x14, 0x63, 0x55, 0x21, 0x0C, 0x7D,
)
_AES_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _xtime(a):
    a &= 0xFF
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else (a << 1) & 0xFF


def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


def _expand_key(key):
    w = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = t[1:] + t[:1]
            t = [_AES_SBOX[x] for x in t]
            t[0] ^= _AES_RCON[i // 4 - 1]
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return [bytes(sum(w[4 * r:4 * r + 4], [])) for r in range(11)]


def _inv_shift_rows(s):
    out = [0] * 16
    for r in range(4):
        for c in range(4):
            out[r + 4 * c] = s[r + 4 * ((c - r) % 4)]
    return out


def _inv_mix_columns(s):
    out = [0] * 16
    for c in range(4):
        a, b, d, e = s[4 * c], s[1 + 4 * c], s[2 + 4 * c], s[3 + 4 * c]
        out[4 * c] = _gmul(a, 14) ^ _gmul(b, 11) ^ _gmul(d, 13) ^ _gmul(e, 9)
        out[1 + 4 * c] = _gmul(a, 9) ^ _gmul(b, 14) ^ _gmul(d, 11) ^ _gmul(e, 13)
        out[2 + 4 * c] = _gmul(a, 13) ^ _gmul(b, 9) ^ _gmul(d, 14) ^ _gmul(e, 11)
        out[3 + 4 * c] = _gmul(a, 11) ^ _gmul(b, 13) ^ _gmul(d, 9) ^ _gmul(e, 14)
    return out


def _decrypt_block(block, round_keys):
    s = list(block)
    s = [s[i] ^ round_keys[10][i] for i in range(16)]
    for rnd in range(9, 0, -1):
        s = _inv_shift_rows(s)
        s = [_AES_INV_SBOX[x] for x in s]
        s = [s[i] ^ round_keys[rnd][i] for i in range(16)]
        s = _inv_mix_columns(s)
    s = _inv_shift_rows(s)
    s = [_AES_INV_SBOX[x] for x in s]
    s = [s[i] ^ round_keys[0][i] for i in range(16)]
    return bytes(s)


def _strip_pad(data):
    """去 PKCS7 填充；填充不对返回 None。"""
    if not data:
        return None
    pad = data[-1]
    if pad < 1 or pad > 16 or len(data) < pad:
        return None
    if data[-pad:] != bytes([pad]) * pad:
        return None
    return data[:-pad]


def _aes_cbc_decrypt(data, key, iv):
    if not data or len(data) % 16 != 0:
        return None
    rk = _expand_key(key)
    out = bytearray()
    prev = iv
    for off in range(0, len(data), 16):
        blk = _decrypt_block(data[off:off + 16], rk)
        out.extend(bytes(blk[i] ^ prev[i] for i in range(16)))
        prev = data[off:off + 16]
    return _strip_pad(bytes(out))


def _aes_ecb_decrypt(data, key):
    """AES-128-ECB 解密，返回去填充后的明文，失败返回 None。

    有 Crypto 库时走它（快得多），没有就用本文件自带的纯 Python
    单块解密（与 CBC 共用 _decrypt_block）。
    """
    if not data or len(data) % 16 != 0:
        return None
    if _CryptoAES is not None:
        try:
            return _strip_pad(_CryptoAES.new(key, _CryptoAES.MODE_ECB).decrypt(data))
        except Exception:
            pass
    rk = _expand_key(key)
    out = bytearray()
    for off in range(0, len(data), 16):
        out.extend(_decrypt_block(data[off:off + 16], rk))
    return _strip_pad(bytes(out))


def _cover_plain_to_jpeg(pt):
    """解密后的明文转 JPEG 字节：直接是 JPEG，或 data:URL 里的 Base64。"""
    if not pt:
        return None
    if pt[:2] == b"\xff\xd8":
        return pt
    try:
        s = pt.decode("utf-8", "ignore")
    except Exception:
        return None
    if s.startswith("data:image"):
        _, _, b64 = s.partition(",")
        try:
            img = base64.b64decode(b64.strip())
        except Exception:
            return None
        if img[:2] == b"\xff\xd8":
            return img
    return None


def _decrypt_cover_bytes(raw):
    """把 .aes 封面文件解成 JPEG 字节；失败返回 None。

    线上封面实测是 ECB：文件内容是 Base64 文本，先解 Base64，
    再 AES-128-ECB（key "46cc793c53dc451b"）；ECB 不通时再试
    CBC（key "yuese!niubia!666"，IV=文件前 16 字节）。
    """
    if not raw:
        return None
    cands = []
    try:
        text = raw.decode("ascii").strip()
        text += "=" * (-len(text) % 4)
        cands.append(base64.b64decode(text))
    except Exception:
        pass
    cands.append(raw)
    for data in cands:
        if len(data) % 16 != 0:
            continue
        pt = _aes_ecb_decrypt(data, _IMG_KEY_ECB)
        if pt:
            img = _cover_plain_to_jpeg(pt)
            if img is not None:
                return img
    if len(raw) >= 32:
        pt = _aes_cbc_decrypt(raw[16:], _IMG_KEY_CBC, raw[:16])
        if pt:
            img = _cover_plain_to_jpeg(pt)
            if img is not None:
                return img
    return None


def _decrypt_content(content):
    if isinstance(content, dict) and content.get("encrypt") == 1 and content.get("encryptData"):
        try:
            raw = base64.b64decode(content["encryptData"])
            plain = _aes_cbc_decrypt(raw, AES_KEY, AES_IV)
            if plain is None:
                return None
            return json.loads(plain.decode("utf-8"))
        except Exception:
            return None
    return content


def _unwrap_envelope(content):
    """个别端点解密后还是 {"error":0,"content":...} 再包一层，拆到内层。

    分类、标签的解密结果是这种双层信封；列表/详情/搜索的解密结果
    没有 error 键，原样返回。最多拆 3 层。
    """
    for _ in range(3):
        if isinstance(content, dict) and content.get("error") == 0 and "content" in content:
            content = content["content"]
        else:
            break
    return content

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
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" \t\r\n\xa0")


def _fmt_duration(sec):
    """秒数（接口 duration 是整数秒）转成 分:秒，非法值返回空。"""
    try:
        sec = int(sec)
    except Exception:
        return ""
    if sec <= 0:
        return ""
    return "%d:%02d" % (sec // 60, sec % 60)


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


def _build_unsigned_play_url(vid):
    """拼无签名 b-cdn 播放地址（2026-12-02 学自别人写的同站爬虫）。

    模板：https://yuese.b-cdn.net/hls/contents/videos/{folder}/{vid}/,
    {vid}.mp4,{vid}_720p.mp4,.urlset/list-f1-v1-a1.m3u8（无 k/t 签名，
    只有 720p 一档）。2026-12-02 本机实测：playlist、密钥文件
    （vidensc-f1.key）、分片都返回 200；不调任何接口就能播，
    访客限流对它无效；id 不是纯数字时返回空，不编地址。
    """
    if vid is None:
        return ""
    vid = str(vid).strip()
    if not re.fullmatch(r"\d+", vid):
        return ""
    num = int(vid)
    folder = (num // 1000) * 1000
    return (
        "https://yuese.b-cdn.net/hls/contents/videos/%d/%s/,"
        "%s.mp4,%s_720p.mp4,.urlset/list-f1-v1-a1.m3u8"
        % (folder, vid, vid, vid)
    )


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


def _wrap_pic(pic_url):
    """封面地址包成 Worker 解密地址，由 Cloudflare Worker 下载解密后返回 JPEG。"""
    if not pic_url:
        return ""
    return "%s?url=%s" % (
        COVER_PROXY,
        urllib.parse.quote(_abs(pic_url), safe=""),
    )


def _parse_items(content):
    """解析列表接口的 content，返回 TVBox vod 列表。

    条目字段（main.dart.js 与油猴脚本核实）：video_id、title、
    post_date、web_link、video_img。video_img 是 AES 加密文件，
    直接给 TVBox 显示不了，所以 vod_pic 包成 Worker 解密地址，
    由 Cloudflare Worker 下载解密后返回 JPEG；标题取不到时用
    video_id 兜底。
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
                _fmt_duration(item.get("duration", "")),
            ]
            if x
        )
        videos.append(
            {
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": _wrap_pic(
                    item.get(
                        "video_img",
                        item.get("cover", item.get("pic", item.get("img", ""))),
                    )
                ),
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
    video_img（AES 文件，详情页封面走 Worker 解密显示）；
    其余字段按常见名宽容取：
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
            _fmt_duration(content.get("duration", "")),
        ]
        if x
    )
    dvd_id = content.get("dvd_id", content.get("dvdId", ""))
    if dvd_id is not None:
        dvd_id = str(dvd_id).strip()
    else:
        dvd_id = ""
    lines = []
    # 线路的真实字段是 cdn_lines（已核实）：[{idx, name, vip_only, locked}]
    raw_lines = content.get("cdn_lines", [])
    if not raw_lines:
        raw_lines = content.get(
            "lines", content.get("play_lines", content.get("line_list", []))
        )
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
    type_name = ""
    cats = content.get("categories", [])
    if isinstance(cats, list) and cats and isinstance(cats[0], dict):
        type_name = _clean(cats[0].get("title", cats[0].get("name", "")))
    return {
        "title": title,
        "intro": intro,
        "remark": remark,
        "dvd_id": dvd_id,
        "lines": lines,
        "episodes": eps,
        # 详情直接给的签名播放地址（k/t 约 5 小时有效，每次现取）
        "video_url": content.get("video_url", "") or "",
        # 访客限流标志：短时间连取 video_url 会变 1，同时 video_url 为空
        "is_limit_over": 1 if content.get("is_limit_over") else 0,
        "type_name": type_name,
        # 封面 AES 文件原地址，详情页 vod_pic 走 Worker 解密显示
        "video_img": content.get("video_img", content.get("cover", "")) or "",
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
        # 第一次调通的站域名会记在这里复用，失效时重新轮询
        self._api_base = ""
        # 详情缓存：TVBox 先调 detailContent 再调 playerContent，
        # 未登录访客连取两次 video_url 第二次就触发限流，
        # 所以详情只取一次，播放直接复用缓存
        self._detail_cache = {}
        # 封面解密缓存：同一张图只解密一次，最多 20 张
        self._cover_cache = {}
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

    def _get_bytes(self, url):
        """取一个地址的原始字节（封面 .aes 用）；失败返回 b""。"""
        if self._req is None:
            return b""
        try:
            r = self._req.get(url, timeout=10)
            if r.status_code == 200:
                return r.content or b""
        except Exception:
            pass
        return b""

    def _probe_m3u8(self, url):
        """快验 m3u8 地址是否通：Range 取前 1KB，200/206 且含 #EXTM3U 才算通。"""
        try:
            if self._req is None:
                return False
            pr = self._req.get(url, headers={"Range": "bytes=0-1023"}, timeout=5)
            return pr.status_code in (200, 206) and b"#EXTM3U" in (pr.content or b"")[:1024]
        except Exception:
            return False

    def _api(self, path, params=None):
        """调本站 JSON 接口（2026-12-02 修好后的走法，见文件头第 3 条）：

        GET {站域名}/api/{path}?{params}，必须走站自身域名的 /api/
        代理，直连 api.yueseglobal.com 一律返回 error 9527。
        响应信封 {"error":0,"content":...}；content 是
        {"encrypt":1,"encryptData":...} 时按 bOR 逻辑 AES 解密，
        解出来还可能是 {"error":0,"content":...} 再包一层，继续拆。
        依次试各站域名，第一个返回 error 0 的记下来复用；
        9527 表示该域名代理不通，换下一个；其它 error 表示接口
        正常返回但没数据，直接返回 None，不再轮询。
        """
        if self._req is None:
            return None
        bases = []
        if getattr(self, "_api_base", ""):
            bases.append(self._api_base)
        for b in BASES:
            if b not in bases:
                bases.append(b)
        for base in bases:
            try:
                r = self._req.get(
                    "%s/api/%s" % (base, path),
                    params=params or {},
                    timeout=5,
                )
                data = r.json()
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            try:
                err = int(data.get("error", -1))
            except Exception:
                continue
            if err == 9527:
                continue
            if err != 0:
                return None
            self._api_base = base
            content = _decrypt_content(data.get("content", None))
            if content is None:
                return None
            return _unwrap_envelope(content)
        return None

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
        if d is not None and (d.get("video_url") or ""):
            # 只缓存拿到真实地址的详情：被限流的空结果不能覆盖好缓存，
            # 否则详情页多开一次就会把能播的地址弄丢
            self._detail_cache[vid] = d
            if len(self._detail_cache) > 20:
                self._detail_cache.pop(next(iter(self._detail_cache)))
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
        # 有 dvd_id 且详情里没给分集时，再调 list_bydvd 取分集；
        # dvd_id 为 0/空是单片，不调（字符串 "0" 在 Python 里是真值，
        # 必须转成整数再比大小）
        eps = d["episodes"]
        try:
            dvd_num = int(d["dvd_id"] or 0)
        except Exception:
            dvd_num = 0
        if not eps and dvd_num > 0:
            dvd = self._api(
                "videos/list_bydvd",
                {
                    "dvd_id": dvd_num,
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
            "vod_pic": _wrap_pic(d.get("video_img", "")),
            "vod_year": "",
            "vod_area": "",
            "type_name": d.get("type_name", ""),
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
        # 播放地址分三档（2026-12-02 v5，学自别人写的同站爬虫）：
        # 1. 缓存里有详情的签名 video_url（1080p）就直接用，不再请求。
        # 2. 无签名 b-cdn 模板 list-f1-v1-a1.m3u8（720p 上限）：不用调
        #    任何接口就能拼出来，实测 playlist/密钥/分片都返回 200，
        #    访客限流对它无效；先验活再交播放器。
        # 3. 模板不通才走老路：调详情拿签名地址、switch_line 换线路、
        #    油猴模板兜底，拿不到就返回原因 msg。
        # 注意：未登录访客取 video_url 有严格限流，分两层——每 IP
        # 每部片只能取一次、取完锁很久（同一部片 22 分钟未恢复），
        # 成功取一次后约 1-2 分钟内再取任何片都被限（is_limit_over=1，
        # 闲置约 100 秒后恢复）；所以第 2 档不调接口是关键。
        vid = str(id).strip()
        d = self._detail_cache.get(vid)
        if d is not None and (d.get("video_url") or ""):
            # 第 1 档：缓存签名地址（1080p）
            return {
                "parse": 0,
                "playUrl": d["video_url"],
                "url": d["video_url"],
                "header": dict(UA),
            }
        # 第 2 档：无签名模板（720p），零接口调用
        unsigned = _build_unsigned_play_url(vid)
        if unsigned and self._probe_m3u8(unsigned):
            return {
                "parse": 0,
                "playUrl": unsigned,
                "url": unsigned,
                "header": dict(UA),
            }
        # 第 3 档：老路（模板不通才调详情）
        url = ""
        from_template = False
        if d is None:
            content = self._api("videos/detail", {"id": vid})
            d = _parse_detail(content, vid) if content is not None else None
            if d is not None and (d.get("video_url") or ""):
                # 只缓存拿到真实地址的详情，空结果不覆盖好缓存
                self._detail_cache[vid] = d
                if len(self._detail_cache) > 20:
                    self._detail_cache.pop(next(iter(self._detail_cache)))
        if d is not None:
            url = d.get("video_url", "") or ""
        if not url and d is not None and d["lines"]:
            # flag 是线路名（如"海外线路1"），按名找 idx
            want = _clean_line_name(flag)
            for line_no, line_name in d["lines"]:
                if _clean_line_name(line_name) == want:
                    try:
                        line_idx = int(line_no)
                    except Exception:
                        line_idx = -1
                    if line_idx >= 0:
                        sw = self._api(
                            "videos/switch_line",
                            {"video_id": vid, "line_idx": line_idx},
                        )
                        if isinstance(sw, dict):
                            url = sw.get("video_url", "") or ""
                    break
        if not url:
            m = re.search(r"(\d+)", vid)
            if m:
                url = _build_play_url(m.group(1))
                from_template = True
        if not url and vid.startswith("http"):
            html = self._get(vid)
            url = find_stream(html) if html else ""
        if not url:
            # 没拿到地址时告诉壳原因，别让播放器去啃空地址
            if d is not None and d.get("is_limit_over"):
                msg = "访客限流，等约 5 分钟再试一次"
            else:
                msg = "没有拿到播放地址，换条线路或稍后再试"
            return {
                "parse": 0,
                "playUrl": "",
                "url": "",
                "header": dict(UA),
                "msg": msg,
            }
        if from_template:
            # 模板地址先验一下再交播放器：不通就直说，别让
            # MPV/Exo 对着坏地址报“暂时无法播放”
            if not self._probe_m3u8(url):
                return {
                    "parse": 0,
                    "playUrl": "",
                    "url": "",
                    "header": dict(UA),
                    "msg": "备用地址不通，等约 5 分钟再试一次",
                }
        return {
            "parse": 0,
            "playUrl": url,
            "url": url,
            "header": dict(UA),
        }

    def localProxy(self, param):
        # v6 的本机代理写法：TVBox 请求 vod_pic 里的
        # 127.0.0.1:9978/proxy?do=py 地址时回调到这里，按 url 参数
        # 下载 .aes 封面，解密后返回 JPEG。v7 起 vod_pic 改走
        # Worker，这里保留作兜底。
        params = param
        if isinstance(params, str):
            try:
                params = dict(urllib.parse.parse_qsl(params))
            except Exception:
                params = {}
        if not isinstance(params, dict):
            params = {}
        url = params.get("url", "")
        if not url:
            return [404, "text/plain; charset=utf-8", b"Missing url parameter"]
        real_url = urllib.parse.unquote(url)
        cached = self._cover_cache.get(real_url)
        if cached is None:
            raw = self._get_bytes(real_url)
            if not raw:
                cached = None
            elif raw[:3] == b"\xff\xd8\xff":
                cached = ("image/jpeg", raw)
            elif raw[:4] == b"\x89PNG":
                cached = ("image/png", raw)
            else:
                img = _decrypt_cover_bytes(raw)
                cached = ("image/jpeg", img) if img else None
            if cached is not None:
                if len(self._cover_cache) >= 20:
                    self._cover_cache.pop(next(iter(self._cover_cache)))
                self._cover_cache[real_url] = cached
        if cached is None:
            return [404, "text/plain; charset=utf-8", b"Cover decrypt failed"]
        return [200, cached[0], cached[1]]

    def isVideoFormat(self, url):
        return ".m3u8" in url or ".mp4" in url

    def manualVideoCheck(self):
        return
