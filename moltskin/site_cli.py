"""High-speed, 12-Platform Multi-Account CLI adapters for `moltskin-browser site`.

Two-tier execution for maximum speed and token efficiency (~90% fewer tokens):
- Tier 1 (Direct API fast path, ~200–600ms): HN top/search, GitHub search/repo,
  Bilibili hot/video.
- Tier 2 (Fast isolated browser path, ~0.8–1.5s): non-blocking tab navigation
  (`wait=False`) + tight 200ms polling + targeted isolated-world extraction
  across 12 major platforms (36 vertical actions) with optional `--format json|md|table`.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from typing import Any
from urllib.parse import quote, quote_plus, urlparse
from urllib.request import Request, urlopen


EXTERNAL_CLIS: tuple[dict[str, str], ...] = (
    {
        "name": "douyin-open-cli",
        "platform": "抖音 (Douyin Official)",
        "binary": "douyin-open-cli",
        "purpose": "Official Douyin CLI (transcripts, comments, dry-run publish, AI clone)",
    },
    {
        "name": "gh",
        "platform": "GitHub Official",
        "binary": "gh",
        "purpose": "Official GitHub CLI (PRs, issues, releases, workflows)",
    },
)


PLATFORM_ALIASES: dict[str, str] = {
    "yt": "youtube",
    "twitter": "x",
    "ig": "instagram",
    "ins": "instagram",
    "bili": "bilibili",
    "dy": "douyin",
    "xiaohongshu": "xhs",
    "red": "xhs",
    "gh": "github",
    "hackernews": "hn",
    "amz": "amazon",
    "li": "linkedin",
    "fb": "facebook",
    "meta": "facebook",
    "th": "threads",
}


SITE_SPECS: dict[str, dict[str, Any]] = {
    "youtube": {
        "label": "YouTube",
        "actions": (
            "search", "trending", "channel", "video", "shorts",
            "transcript", "comments", "search_channels", "playlist", "live",
            "search_shorts", "search_playlists", "search_live", "search_recent", "suggest", "oembed",
            "thumbnails", "channel_rss", "playlist_rss", "channel_about", "channel_playlists",
            "channel_community", "hashtag", "shorts_feed", "trending_music", "trending_gaming",
            "home", "subscriptions", "liked", "watch_later", "chapters",
        ),
        "default_profile": "YouTube · 频道主号",
        "examples": [
            'moltskin-browser site youtube channel "@JeffSu" --limit 5 --format table',
            'moltskin-browser site youtube search "AI agent" --limit 5',
            'moltskin-browser site youtube video "https://www.youtube.com/watch?v=FwOTs4UxQS4"',
            'moltskin-browser site youtube transcript "https://www.youtube.com/watch?v=FwOTs4UxQS4"',
        ],
    },
    "x": {
        "label": "X (Twitter)",
        "actions": ("search", "home", "thread", "profile", "trending", "search_users", "media", "hashtag"),
        "default_profile": "X · 推文运营号",
        "examples": [
            'moltskin-browser site x search "moltskin" --limit 8',
            'moltskin-browser site x profile "@elonmusk" --limit 5',
            'moltskin-browser site x thread "https://x.com/user/status/123456"',
        ],
    },
    "tiktok": {
        "label": "TikTok",
        "actions": (
            "search", "feed", "profile", "video", "search_users", "hashtag", "music", "comments", "explore",
            "user_likes", "user_reposts", "user_favorites", "playlists", "followers", "following",
            "search_live", "live", "live_recommend", "related_users", "photo", "video_related",
            "trending_hashtags", "trending_songs", "trending_creators", "trending_videos", "top_ads",
            "shop_search", "shop_product", "shop_reviews", "shop_seller", "shop_hot",
        ),
        "default_profile": "TikTok · 短视频主号",
        "examples": [
            'moltskin-browser site tiktok profile "@tiktok" --limit 6 --format table',
            'moltskin-browser site tiktok video "https://www.tiktok.com/@tiktok/video/..."',
            'moltskin-browser site tiktok hashtag "aitools" --limit 8',
        ],
    },
    "instagram": {
        "label": "Instagram",
        "actions": (
            "profile", "search", "post", "reels", "explore", "tagged",
            "followers", "following", "stories", "highlights", "comments", "likes", "similar_users",
            "location", "music", "search_users", "search_hashtags", "search_locations",
            "recommended_reels", "reposts", "shortcode_to_id", "id_to_shortcode",
        ),
        "default_profile": "Instagram · 视觉种草号",
        "examples": [
            'moltskin-browser site instagram profile "@instagram" --limit 6',
            'moltskin-browser site ig search "minimalist" --limit 8',
            'moltskin-browser site ig reels "@instagram" --limit 6',
        ],
    },
    "linkedin": {
        "label": "LinkedIn",
        "actions": ("search", "jobs", "profile", "company", "people", "companies"),
        "default_profile": "LinkedIn · B2B 品牌号",
        "examples": [
            'moltskin-browser site linkedin search "AI founder" --limit 8',
            'moltskin-browser site linkedin jobs "AI Engineer" --limit 8',
            'moltskin-browser site linkedin company "openai"',
        ],
    },
    "bilibili": {
        "label": "Bilibili (B站)",
        "actions": (
            "hot", "search", "user", "video", "comments",
            "ranking", "related", "tags", "weekly", "search_users",
        ),
        "default_profile": "cli-bilibili",
        "examples": [
            'moltskin-browser site bilibili hot --limit 8 --format table',
            'moltskin-browser site bili ranking --limit 10 --format table',
            'moltskin-browser site bili user 946974',
            'moltskin-browser site bili video BV1xx411c7mD',
        ],
    },
    "douyin": {
        "label": "抖音 (Douyin)",
        "actions": ("hot", "search", "profile", "video", "search_users", "hashtag", "comments", "discover"),
        "default_profile": "cli-douyin",
        "examples": [
            'moltskin-browser site douyin hot --limit 8',
            'moltskin-browser site dy profile "https://www.douyin.com/user/..."',
            'moltskin-browser site dy video "https://www.douyin.com/video/..."',
        ],
    },
    "xhs": {
        "label": "小红书 (Xiaohongshu)",
        "actions": ("search", "explore", "user", "note", "search_users", "comments", "hashtag", "board"),
        "default_profile": "小红书主号",
        "examples": [
            'moltskin-browser site xhs search "效率工具" --limit 8',
            'moltskin-browser site xhs user "https://www.xiaohongshu.com/user/profile/..."',
            'moltskin-browser site xhs note "https://www.xiaohongshu.com/explore/..."',
        ],
    },
    "amazon": {
        "label": "Amazon",
        "actions": (
            "search", "product", "reviews", "bestsellers", "new_releases", "deals",
            "movers_shakers", "most_wished", "most_gifted", "offers", "questions", "seller",
            "seller_products", "brand", "category", "wishlist", "suggest", "search_prime",
            "search_used", "search_low_price", "search_top_rated",
        ),
        "default_profile": "cli-amazon",
        "examples": [
            'moltskin-browser site amazon search "usb c hub" --limit 8',
            'moltskin-browser site amazon product B09B8V1LZ3',
            'moltskin-browser site amazon reviews B09B8V1LZ3 --limit 8',
        ],
    },
    "reddit": {
        "label": "Reddit",
        "actions": (
            "search", "hot", "new", "top", "post", "user",
            "popular", "rising", "controversial", "comments", "user_posts", "user_comments", "user_about",
            "subreddit_info", "subreddit_rules", "search_subreddits", "search_users", "search_comments",
            "trending", "domain",
        ),
        "default_profile": "Reddit · 社区口碑号",
        "examples": [
            'moltskin-browser site reddit search "local llm" --limit 8',
            'moltskin-browser site reddit hot LocalLLaMA --limit 8',
            'moltskin-browser site reddit top LocalLLaMA --limit 8',
        ],
    },
    "github": {
        "label": "GitHub",
        "actions": ("search", "trending", "repo", "issues", "releases", "user", "contributors"),
        "default_profile": "agent-github",
        "examples": [
            'moltskin-browser site github repo yushui2022/Moltskin-Browser',
            'moltskin-browser site github issues yushui2022/Moltskin-Browser --limit 8',
            'moltskin-browser site github search "fingerprint browser" --limit 6',
        ],
    },
    "threads": {
        "label": "Threads",
        "actions": ("profile", "replies", "reposts", "post", "search", "recent", "search_users"),
        "default_profile": "Threads · 话题运营号",
        "examples": [
            'moltskin-browser site threads profile "@zuck" --limit 6',
            'moltskin-browser site threads search "AI agent" --limit 8',
            'moltskin-browser site threads post "https://www.threads.com/@zuck/post/..."',
        ],
    },
    "facebook": {
        "label": "Facebook",
        "actions": (
            "page", "videos", "reels", "post", "search", "search_pages", "search_groups", "marketplace",
            "about", "photos", "reviews", "events", "group", "group_members", "search_people",
            "search_videos", "search_events", "search_photos", "search_places", "marketplace_item",
            "marketplace_category", "watch", "reels_feed", "live_now", "ad_library", "ad_library_page",
        ),
        "default_profile": "Facebook · 主页运营号",
        "examples": [
            'moltskin-browser site facebook page "nasa" --limit 6',
            'moltskin-browser site fb search "ai tools" --limit 8',
            'moltskin-browser site fb marketplace "iphone 15" --limit 8',
        ],
    },
    "hn": {
        "label": "Hacker News",
        "actions": ("top", "search", "new", "ask", "show", "item"),
        "default_profile": "agent-hn",
        "examples": [
            'moltskin-browser site hn top --limit 10 --format table',
            'moltskin-browser site hn show --limit 8 --format table',
            'moltskin-browser site hn search "chromium" --limit 8',
        ],
    },
}


NO_QUERY_ACTIONS: frozenset[str] = frozenset({
    "trending", "top", "hot", "home", "feed", "explore", "ranking", "weekly", "new", "ask", "show",
    "discover", "bestsellers", "new_releases", "deals", "live_recommend", "trending_hashtags",
    "trending_songs", "trending_creators", "trending_videos", "top_ads", "shop_hot", "recommended_reels",
    "shorts_feed", "trending_music", "trending_gaming", "home", "subscriptions", "liked", "watch_later",
    "watch", "reels_feed", "live_now",
})
OPTIONAL_QUERY_ACTIONS: frozenset[tuple[str, str]] = frozenset({
    ("reddit", "hot"), ("reddit", "new"), ("reddit", "top"), ("reddit", "popular"), ("reddit", "rising"),
    ("reddit", "controversial"), ("amazon", "bestsellers"), ("amazon", "new_releases"),
    ("amazon", "movers_shakers"), ("amazon", "most_wished"), ("amazon", "most_gifted"),
})


class SiteQueryError(ValueError):
    """Invalid platform, action or query.

    The message stays English for the CLI; ``code`` and ``params`` let the web panel show
    its own localized wording.
    """

    def __init__(self, code: str, message: str, **params: str):
        super().__init__(message)
        self.code = code
        self.params = params


def resolve_platform(platform: str) -> str:
    p = (platform or "").strip().lower()
    return PLATFORM_ALIASES.get(p, p)


# ---------------------------------------------------------------------------
# Tier 1: Direct Public JSON Fast Path (~200–600ms, zero browser render wait)
# ---------------------------------------------------------------------------

def _http_get_json(url: str, timeout: float = 8.0, headers: dict[str, str] | None = None) -> Any:
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
        "Accept": "application/json",
    }
    if headers:
        hdrs.update(headers)
    req = Request(url, headers=hdrs)
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


def _extract_bvid(q: str) -> str:
    m = re.search(r"(BV[0-9A-Za-z]{10})", q or "")
    return m.group(1) if m else (q or "").strip()


def _try_direct_fast_path(
    platform: str,
    action: str,
    query: str,
    limit: int,
    *,
    t0: float,
) -> dict[str, Any] | None:
    """Return fast-path structured JSON for public API endpoints, or None."""
    p = resolve_platform(platform)
    a = (action or "").strip().lower()
    lim = max(1, min(30, int(limit or 8)))
    q = (query or "").strip()

    try:
        if p == "youtube" and a == "suggest":
            data = _http_get_json(f"https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q={quote_plus(q)}")
            sugg = data[1] if isinstance(data, list) and len(data) > 1 else []
            items = [{"title": str(x), "url": f"https://www.youtube.com/results?search_query={quote_plus(str(x))}"} for x in sugg[:lim]]
            return {"platform": "youtube", "action": a, "query": q, "mode": "fast_api",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000), "count": len(items), "items": items}

        if p == "youtube" and a == "oembed":
            data = _http_get_json(f"https://www.youtube.com/oembed?url={quote_plus(_normalize_yt_url(q))}&format=json")
            return {"platform": "youtube", "action": a, "query": q, "mode": "fast_api",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "video": {"title": data.get("title") or "", "author": data.get("author_name") or "",
                              "author_url": data.get("author_url") or "", "thumbnail": data.get("thumbnail_url") or "",
                              "url": _normalize_yt_url(q)}}

        if p == "youtube" and a == "thumbnails":
            m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([\w-]{11})", q) or re.fullmatch(r"([\w-]{11})", q)
            if not m:
                raise SiteQueryError("INVALID_QUERY", "youtube thumbnails expects a video ID or URL.", platform="youtube", action=a, expected="video_id")
            vid = m.group(1)
            sizes = [("maxresdefault", "1280x720"), ("sddefault", "640x480"), ("hqdefault", "480x360"),
                     ("mqdefault", "320x180"), ("default", "120x90")]
            items = [{"title": f"{name} ({res})", "resolution": res, "url": f"https://img.youtube.com/vi/{vid}/{name}.jpg"} for name, res in sizes]
            return {"platform": "youtube", "action": a, "query": vid, "mode": "local_compute",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000), "count": len(items), "items": items}

        if p == "youtube" and a in ("channel_rss", "playlist_rss"):
            if a == "channel_rss":
                m = re.search(r"(UC[\w-]{22})", q)
                if not m:
                    raise SiteQueryError("INVALID_QUERY", "youtube channel_rss expects a channel ID (UC…) or a /channel/UC… URL.", platform="youtube", action=a, expected="channel_id")
                feed = f"https://www.youtube.com/feeds/videos.xml?channel_id={m.group(1)}"
            else:
                m = re.search(r"(?:list=)?((?:PL|UU|OL|FL)[\w-]{10,})", q)
                if not m:
                    raise SiteQueryError("INVALID_QUERY", "youtube playlist_rss expects a playlist ID (PL…) or URL with list=.", platform="youtube", action=a, expected="playlist_id")
                feed = f"https://www.youtube.com/feeds/videos.xml?playlist_id={m.group(1)}"
            import xml.etree.ElementTree as ET

            req = Request(feed, headers={"User-Agent": "Mozilla/5.0 Chrome/159.0.0.0 Safari/537.36"})
            with urlopen(req, timeout=8.0) as resp:  # noqa: S310
                root = ET.fromstring(resp.read())
            ns = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/", "y": "http://www.youtube.com/xml/schemas/2015"}
            items = []
            for e in root.findall("a:entry", ns)[:lim]:
                stat = e.find("m:group/m:community/m:statistics", ns)
                items.append({
                    "title": (e.findtext("a:title", "", ns) or "").strip(),
                    "author": (e.findtext("a:author/a:name", "", ns) or "").strip(),
                    "published": (e.findtext("a:published", "", ns) or "")[:10],
                    "views": int(stat.get("views", 0)) if stat is not None else 0,
                    "url": (e.find("a:link", ns).get("href") if e.find("a:link", ns) is not None else ""),
                })
            return {"platform": "youtube", "action": a, "query": q, "mode": "fast_api",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "title": (root.findtext("a:title", "", ns) or "").strip(), "count": len(items), "items": items}

        if p == "amazon" and a == "suggest":
            data = _http_get_json(f"https://completion.amazon.com/api/2017/suggestions?mid=ATVPDKIKX0DER&alias=aps&prefix={quote_plus(q)}&limit=11&lop=en_US")
            items = [{"title": str(x.get("value") or ""), "url": f"https://www.amazon.com/s?k={quote_plus(str(x.get('value') or ''))}"}
                     for x in (data.get("suggestions") or [])[:lim] if x.get("value")]
            return {"platform": "amazon", "action": a, "query": q, "mode": "fast_api",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000), "count": len(items), "items": items}

        if p == "instagram" and a in ("shortcode_to_id", "id_to_shortcode"):
            alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
            raw = re.sub(r"^https?://(www\.)?instagram\.com/(p|reel|tv)/", "", q).strip("/").split("/")[0].split("?")[0]
            if a == "shortcode_to_id":
                if not raw or any(ch not in alphabet for ch in raw):
                    raise SiteQueryError("INVALID_QUERY", "shortcode_to_id expects an Instagram shortcode or post URL.", platform="instagram", action=a, expected="shortcode")
                num = 0
                for ch in raw:
                    num = num * 64 + alphabet.index(ch)
                out = {"shortcode": raw, "media_id": str(num)}
            else:
                if not raw.isdigit():
                    raise SiteQueryError("INVALID_QUERY", "id_to_shortcode expects a numeric Instagram media ID.", platform="instagram", action=a, expected="media_id")
                num, code = int(raw.split("_")[0]), ""
                while num:
                    num, rem = divmod(num, 64)
                    code = alphabet[rem] + code
                out = {"media_id": raw.split("_")[0], "shortcode": code}
            return {
                "platform": "instagram", "action": a, "query": q, "mode": "local_compute",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "count": 1, "items": [{"title": f"{out['shortcode']} \u2194 {out['media_id']}", **out, "url": f"https://www.instagram.com/p/{out['shortcode']}/"}],
            }

        if p == "hn" and a in ("top", "search", "new", "ask", "show"):
            if a == "top":
                api_url = f"https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage={lim}"
            elif a == "new":
                api_url = f"https://hn.algolia.com/api/v1/search_by_date?tags=story&hitsPerPage={lim}"
            elif a == "ask":
                api_url = f"https://hn.algolia.com/api/v1/search?tags=ask_hn&hitsPerPage={lim}"
            elif a == "show":
                api_url = f"https://hn.algolia.com/api/v1/search?tags=show_hn&hitsPerPage={lim}"
            else:
                api_url = f"https://hn.algolia.com/api/v1/search?query={quote_plus(q)}&tags=story&hitsPerPage={lim}"
            data = _http_get_json(api_url)
            items = [
                {
                    "id": str(h.get("objectID") or ""),
                    "title": h.get("title") or "",
                    "author": h.get("author") or "",
                    "points": h.get("points") or 0,
                    "comments": h.get("num_comments") or 0,
                    "url": h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID', '')}",
                }
                for h in (data.get("hits") or [])[:lim]
            ]
            return {
                "platform": "hn",
                "action": a,
                "query": q,
                "mode": "fast_api",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "count": len(items),
                "items": items,
            }

        if p == "hn" and a == "item":
            id_m = re.search(r"(\d+)", q)
            if not id_m:
                raise SiteQueryError("INVALID_QUERY", "hn item expects a Hacker News story ID or item URL.", platform="hn", action=a, expected="story_id")
            item_id = id_m.group(1)
            data = _http_get_json(f"https://hn.algolia.com/api/v1/items/{item_id}")
            children = [c for c in (data.get("children") or []) if c.get("text")][:lim]
            items = [
                {
                    "author": c.get("author") or "",
                    "text": re.sub(r"<[^>]+>", " ", c.get("text") or "").strip()[:300],
                    "points": c.get("points") or 0,
                    "url": f"https://news.ycombinator.com/item?id={c.get('id', '')}",
                }
                for c in children
            ]
            return {
                "platform": "hn",
                "action": "item",
                "query": item_id,
                "mode": "fast_api",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "title": data.get("title") or "",
                "author": data.get("author") or "",
                "points": data.get("points") or 0,
                "url": data.get("url") or f"https://news.ycombinator.com/item?id={item_id}",
                "count": len(items),
                "items": items,
            }

        if p == "bilibili" and a == "hot":
            data = _http_get_json(
                f"https://api.bilibili.com/x/web-interface/popular?ps={lim}&pn=1",
                headers={"Referer": "https://www.bilibili.com/"},
            )
            raw_list = (data.get("data") or {}).get("list") or []
            if raw_list:
                items = [
                    {
                        "bvid": it.get("bvid") or "",
                        "title": (it.get("title") or "").strip(),
                        "author": (it.get("owner") or {}).get("name") or "",
                        "views": (it.get("stat") or {}).get("view") or 0,
                        "likes": (it.get("stat") or {}).get("like") or 0,
                        "url": f"https://www.bilibili.com/video/{it.get('bvid', '')}",
                    }
                    for it in raw_list[:lim]
                ]
                return {
                    "platform": "bilibili",
                    "action": "hot",
                    "query": "",
                    "mode": "fast_api",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "count": len(items),
                    "items": items,
                }

        if p == "bilibili" and a == "user":
            uid_m = re.search(r"(\d{4,})", q)
            if uid_m:
                uid = uid_m.group(1)
                card = _http_get_json(
                    f"https://api.bilibili.com/x/web-interface/card?mid={uid}",
                    headers={"Referer": "https://space.bilibili.com/"},
                )
                cd = card.get("data") or {}
                c = cd.get("card") or {}
                if c.get("mid"):
                    return {
                        "platform": "bilibili",
                        "action": "user",
                        "query": uid,
                        "mode": "fast_api",
                        "elapsed_ms": int((time.monotonic() - t0) * 1000),
                        "profile_meta": {
                            "uid": str(c.get("mid")),
                            "name": c.get("name") or "",
                            "bio": (c.get("sign") or "").strip(),
                            "followers": cd.get("follower") or c.get("fans") or 0,
                            "following": c.get("attention") or 0,
                            "likes": cd.get("like_num") or 0,
                            "videos": cd.get("archive_count") or 0,
                            "url": f"https://space.bilibili.com/{uid}",
                        },
                    }

        if p == "bilibili" and a == "ranking":
            data = _http_get_json(
                "https://api.bilibili.com/x/web-interface/ranking/v2?rid=0&type=all",
                headers={"Referer": "https://www.bilibili.com/v/popular/rank/all"},
            )
            raw_list = (data.get("data") or {}).get("list") or []
            if raw_list:
                items = [
                    {
                        "bvid": it.get("bvid") or "",
                        "title": (it.get("title") or "").strip(),
                        "author": (it.get("owner") or {}).get("name") or "",
                        "views": (it.get("stat") or {}).get("view") or 0,
                        "likes": (it.get("stat") or {}).get("like") or 0,
                        "score": it.get("score") or 0,
                        "url": f"https://www.bilibili.com/video/{it.get('bvid', '')}",
                    }
                    for it in raw_list[:lim]
                ]
                return {
                    "platform": "bilibili",
                    "action": "ranking",
                    "query": "",
                    "mode": "fast_api",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "count": len(items),
                    "items": items,
                }

        if p == "bilibili" and a == "weekly":
            data = _http_get_json(
                "https://api.bilibili.com/x/web-interface/popular/precious?page_size=20&page=1",
                headers={"Referer": "https://www.bilibili.com/v/popular/history"},
            )
            raw_list = (data.get("data") or {}).get("list") or []
            if raw_list:
                items = [
                    {
                        "bvid": it.get("bvid") or "",
                        "title": (it.get("title") or "").strip(),
                        "author": (it.get("owner") or {}).get("name") or "",
                        "views": (it.get("stat") or {}).get("view") or 0,
                        "achievement": it.get("achievement") or "",
                        "url": f"https://www.bilibili.com/video/{it.get('bvid', '')}",
                    }
                    for it in raw_list[:lim]
                ]
                return {
                    "platform": "bilibili",
                    "action": "weekly",
                    "query": "",
                    "mode": "fast_api",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "count": len(items),
                    "items": items,
                }

        if p == "bilibili" and a == "related":
            bvid = _extract_bvid(q)
            data = _http_get_json(
                f"https://api.bilibili.com/x/web-interface/archive/related?bvid={quote_plus(bvid)}",
                headers={"Referer": f"https://www.bilibili.com/video/{bvid}"},
            )
            raw_list = data.get("data") or []
            if isinstance(raw_list, list) and raw_list:
                items = [
                    {
                        "bvid": it.get("bvid") or "",
                        "title": (it.get("title") or "").strip(),
                        "author": (it.get("owner") or {}).get("name") or "",
                        "views": (it.get("stat") or {}).get("view") or 0,
                        "likes": (it.get("stat") or {}).get("like") or 0,
                        "url": f"https://www.bilibili.com/video/{it.get('bvid', '')}",
                    }
                    for it in raw_list[:lim]
                ]
                return {
                    "platform": "bilibili",
                    "action": "related",
                    "query": bvid,
                    "mode": "fast_api",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "count": len(items),
                    "items": items,
                }

        if p == "bilibili" and a == "tags":
            bvid = _extract_bvid(q)
            data = _http_get_json(
                f"https://api.bilibili.com/x/tag/archive/tags?bvid={quote_plus(bvid)}",
                headers={"Referer": f"https://www.bilibili.com/video/{bvid}"},
            )
            raw_list = data.get("data") or []
            if isinstance(raw_list, list) and raw_list:
                items = [
                    {
                        "tag_id": it.get("tag_id") or 0,
                        "tag": it.get("tag_name") or "",
                        "use_count": it.get("use") or 0,
                        "likes": it.get("likes") or 0,
                        "url": f"https://search.bilibili.com/all?keyword={quote_plus(it.get('tag_name') or '')}",
                    }
                    for it in raw_list[:lim]
                ]
                return {
                    "platform": "bilibili",
                    "action": "tags",
                    "query": bvid,
                    "mode": "fast_api",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "count": len(items),
                    "items": items,
                }

        if p == "bilibili" and a == "video":
            bvid = _extract_bvid(q)
            data = _http_get_json(
                f"https://api.bilibili.com/x/web-interface/view?bvid={quote_plus(bvid)}",
                headers={"Referer": "https://www.bilibili.com/"},
            )
            v = data.get("data") or {}
            if v.get("bvid"):
                stat = v.get("stat") or {}
                return {
                    "platform": "bilibili",
                    "action": "video",
                    "query": bvid,
                    "mode": "fast_api",
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "video": {
                        "bvid": v.get("bvid"),
                        "title": v.get("title") or "",
                        "author": (v.get("owner") or {}).get("name") or "",
                        "duration_sec": v.get("duration") or 0,
                        "views": stat.get("view") or 0,
                        "likes": stat.get("like") or 0,
                        "coins": stat.get("coin") or 0,
                        "favorites": stat.get("favorite") or 0,
                        "replies": stat.get("reply") or 0,
                        "desc": (v.get("desc") or "")[:400],
                        "url": f"https://www.bilibili.com/video/{v.get('bvid')}",
                    },
                }

        if p == "github" and a == "search":
            api_url = f"https://api.github.com/search/repositories?q={quote_plus(q)}&sort=stars&per_page={lim}"
            data = _http_get_json(api_url)
            items = [
                {
                    "repo": r.get("full_name") or "",
                    "description": (r.get("description") or "")[:200],
                    "stars": r.get("stargazers_count") or 0,
                    "forks": r.get("forks_count") or 0,
                    "language": r.get("language") or "",
                    "url": r.get("html_url") or "",
                }
                for r in (data.get("items") or [])[:lim]
            ]
            return {
                "platform": "github",
                "action": "search",
                "query": q,
                "mode": "fast_api",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "count": len(items),
                "items": items,
            }

        if p == "github" and a == "repo":
            slug = re.sub(r"^https?://github\.com/", "", q).strip("/")
            parts = [s for s in slug.split("/") if s]
            if len(parts) < 2:
                raise SiteQueryError("INVALID_QUERY", "github repo expects '<owner>/<name>' or a GitHub repo URL.", platform="github", action=a, expected="repo")
            owner_repo = f"{parts[0]}/{parts[1]}"
            r = _http_get_json(f"https://api.github.com/repos/{owner_repo}")
            latest_tag = ""
            try:
                rel = _http_get_json(f"https://api.github.com/repos/{owner_repo}/releases/latest", timeout=4.0)
                latest_tag = rel.get("tag_name") or ""
            except Exception:
                pass
            return {
                "platform": "github",
                "action": "repo",
                "query": owner_repo,
                "mode": "fast_api",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "repo": {
                    "full_name": r.get("full_name") or owner_repo,
                    "description": r.get("description") or "",
                    "stars": r.get("stargazers_count") or 0,
                    "forks": r.get("forks_count") or 0,
                    "open_issues": r.get("open_issues_count") or 0,
                    "language": r.get("language") or "",
                    "license": (r.get("license") or {}).get("spdx_id") or "",
                    "latest_release": latest_tag,
                    "topics": r.get("topics") or [],
                    "updated_at": r.get("pushed_at") or "",
                    "url": r.get("html_url") or f"https://github.com/{owner_repo}",
                },
            }

        if p == "github" and a == "issues":
            slug = re.sub(r"^https?://github\.com/", "", q).strip("/")
            parts = [s for s in slug.split("/") if s]
            if len(parts) < 2:
                raise SiteQueryError("INVALID_QUERY", "github issues expects '<owner>/<name>' or a GitHub repo URL.", platform="github", action=a, expected="repo")
            owner_repo = f"{parts[0]}/{parts[1]}"
            data = _http_get_json(f"https://api.github.com/repos/{owner_repo}/issues?state=open&per_page={lim}")
            items = [
                {
                    "number": it.get("number") or 0,
                    "title": it.get("title") or "",
                    "author": (it.get("user") or {}).get("login") or "",
                    "comments": it.get("comments") or 0,
                    "state": it.get("state") or "open",
                    "url": it.get("html_url") or "",
                }
                for it in (data if isinstance(data, list) else [])[:lim]
            ]
            return {
                "platform": "github",
                "action": "issues",
                "query": owner_repo,
                "mode": "fast_api",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "count": len(items),
                "items": items,
            }

        if p == "github" and a == "releases":
            slug = re.sub(r"^https?://github\.com/", "", q).strip("/")
            parts = [s for s in slug.split("/") if s]
            if len(parts) < 2:
                raise SiteQueryError("INVALID_QUERY", "github releases expects '<owner>/<name>' or a GitHub repo URL.", platform="github", action=a, expected="repo")
            owner_repo = f"{parts[0]}/{parts[1]}"
            data = _http_get_json(f"https://api.github.com/repos/{owner_repo}/releases?per_page={lim}")
            items = [
                {
                    "tag": it.get("tag_name") or "",
                    "title": it.get("name") or it.get("tag_name") or "",
                    "published_at": it.get("published_at") or "",
                    "prerelease": bool(it.get("prerelease")),
                    "url": it.get("html_url") or "",
                }
                for it in (data if isinstance(data, list) else [])[:lim]
            ]
            return {
                "platform": "github",
                "action": "releases",
                "query": owner_repo,
                "mode": "fast_api",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "count": len(items),
                "items": items,
            }

        if p == "github" and a == "contributors":
            slug = re.sub(r"^https?://github\.com/", "", q).strip("/")
            parts = [s for s in slug.split("/") if s]
            if len(parts) < 2:
                raise SiteQueryError("INVALID_QUERY", "github contributors expects '<owner>/<name>' or a GitHub repo URL.", platform="github", action=a, expected="repo")
            owner_repo = f"{parts[0]}/{parts[1]}"
            data = _http_get_json(f"https://api.github.com/repos/{owner_repo}/contributors?per_page={lim}")
            items = [
                {
                    "login": it.get("login") or "",
                    "contributions": it.get("contributions") or 0,
                    "type": it.get("type") or "",
                    "url": it.get("html_url") or "",
                }
                for it in (data if isinstance(data, list) else [])[:lim]
            ]
            return {
                "platform": "github",
                "action": "contributors",
                "query": owner_repo,
                "mode": "fast_api",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "count": len(items),
                "items": items,
            }

        if p == "github" and a == "user":
            login = re.sub(r"^https?://github\.com/", "", q).strip("/").split("/")[0].lstrip("@")
            if not login:
                raise SiteQueryError("INVALID_QUERY", "github user expects a username or GitHub profile URL.", platform="github", action=a, expected="github_user")
            u = _http_get_json(f"https://api.github.com/users/{quote(login)}")
            repos = _http_get_json(f"https://api.github.com/users/{quote(login)}/repos?sort=updated&per_page={lim}")
            items = [
                {
                    "repo": r.get("full_name") or "",
                    "description": (r.get("description") or "")[:180],
                    "stars": r.get("stargazers_count") or 0,
                    "language": r.get("language") or "",
                    "url": r.get("html_url") or "",
                }
                for r in (repos if isinstance(repos, list) else [])[:lim]
            ]
            return {
                "platform": "github",
                "action": "user",
                "query": login,
                "mode": "fast_api",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "profile_meta": {
                    "login": u.get("login") or login,
                    "name": u.get("name") or login,
                    "bio": u.get("bio") or "",
                    "followers": u.get("followers") or 0,
                    "following": u.get("following") or 0,
                    "public_repos": u.get("public_repos") or 0,
                    "url": u.get("html_url") or f"https://github.com/{login}",
                },
                "count": len(items),
                "items": items,
            }
    except ValueError:
        raise
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# Tier 2: URL Resolution & Platform-Specific Isolated-World Extractors
# ---------------------------------------------------------------------------

def _normalize_yt_url(q: str) -> str:
    s = (q or "").strip()
    return s if s.startswith("http") else f"https://www.youtube.com/watch?v={s}"


def _normalize_amazon_product_url(q: str) -> str:
    s = (q or "").strip()
    return s if s.startswith("http") else f"https://www.amazon.com/dp/{s}"


def _normalize_handle(q: str) -> str:
    return (q or "").strip().lstrip("@").strip("/")


def build_site_url(platform: str, action: str, query: str = "") -> str:
    """Resolve the direct target URL for a `(platform, action, query)` triple."""
    p = resolve_platform(platform)
    a = (action or "").strip().lower()
    q = (query or "").strip()
    enc = quote_plus(q)

    if p == "youtube":
        if a == "search":
            return f"https://www.youtube.com/results?search_query={enc}"
        if a == "search_channels":
            return f"https://www.youtube.com/results?search_query={enc}&sp=EgIQAg%253D%253D"
        if a == "trending":
            return "https://www.youtube.com/feed/trending"
        if a == "channel":
            if q.startswith("http"):
                return q.rstrip("/") + ("/videos" if "/videos" not in q else "")
            handle = q if q.startswith("@") else f"@{q}"
            return f"https://www.youtube.com/{handle}/videos"
        if a == "shorts":
            if q.startswith("http"):
                return q.rstrip("/") + ("/shorts" if "/shorts" not in q else "")
            handle = q if q.startswith("@") else f"@{q}"
            return f"https://www.youtube.com/{handle}/shorts"
        if a == "live":
            if q.startswith("http"):
                return q.rstrip("/") + ("/streams" if "/streams" not in q else "")
            handle = q if q.startswith("@") else f"@{q}"
            return f"https://www.youtube.com/{handle}/streams"
        if a == "playlist":
            return q if q.startswith("http") else f"https://www.youtube.com/playlist?list={quote(q)}"
        if a in ("video", "transcript", "comments", "chapters", "oembed", "thumbnails"):
            return _normalize_yt_url(q)
        if a == "search_shorts":
            return f"https://www.youtube.com/results?search_query={quote_plus(q + ' #shorts')}"
        if a == "search_playlists":
            return f"https://www.youtube.com/results?search_query={enc}&sp=EgIQAw%253D%253D"
        if a == "search_live":
            return f"https://www.youtube.com/results?search_query={enc}&sp=EgJAAQ%253D%253D"
        if a == "search_recent":
            return f"https://www.youtube.com/results?search_query={enc}&sp=CAI%253D"
        if a == "suggest":
            return f"https://www.youtube.com/results?search_query={enc}"
        if a in ("channel_rss", "playlist_rss"):
            return "https://www.youtube.com/"
        if a in ("channel_about", "channel_playlists", "channel_community"):
            suffix = {"channel_about": "/about", "channel_playlists": "/playlists", "channel_community": "/community"}[a]
            if q.startswith("http"):
                return q.rstrip("/") + suffix
            handle = q if q.startswith("@") else f"@{q}"
            return f"https://www.youtube.com/{handle}{suffix}"
        if a == "hashtag":
            return f"https://www.youtube.com/hashtag/{quote(q.lstrip('#'))}"
        if a == "shorts_feed":
            return "https://www.youtube.com/shorts"
        if a == "trending_music":
            return "https://www.youtube.com/feed/trending?bp=4gINGgt5dG1hX2NoYXJ0cw%3D%3D"
        if a == "trending_gaming":
            return "https://www.youtube.com/feed/trending?bp=4gIcGhpnYW1pbmdfY29ycHVzX21vc3RfcG9wdWxhcg%3D%3D"
        if a == "home":
            return "https://www.youtube.com/"
        if a == "subscriptions":
            return "https://www.youtube.com/feed/subscriptions"
        if a == "liked":
            return "https://www.youtube.com/playlist?list=LL"
        if a == "watch_later":
            return "https://www.youtube.com/playlist?list=WL"
    elif p == "amazon":
        if a == "search":
            return f"https://www.amazon.com/s?k={enc}"
        if a == "product":
            return _normalize_amazon_product_url(q)
        if a == "reviews":
            if q.startswith("http"):
                return q
            return f"https://www.amazon.com/product-reviews/{quote(q)}/"
        if a == "bestsellers":
            slug = q.strip("/")
            return f"https://www.amazon.com/gp/bestsellers/{quote(slug)}" if slug else "https://www.amazon.com/gp/bestsellers/"
        if a == "new_releases":
            slug = q.strip("/")
            return f"https://www.amazon.com/gp/new-releases/{quote(slug)}" if slug else "https://www.amazon.com/gp/new-releases/"
        if a == "deals":
            return "https://www.amazon.com/deals"
        if a in ("movers_shakers", "most_wished", "most_gifted"):
            seg = {"movers_shakers": "movers-and-shakers", "most_wished": "most-wished-for", "most_gifted": "most-gifted"}[a]
            slug = q.strip("/")
            return f"https://www.amazon.com/gp/{seg}/{quote(slug)}" if slug else f"https://www.amazon.com/gp/{seg}/"
        if a == "offers":
            asin = re.search(r"([A-Z0-9]{10})", q.upper())
            return q if q.startswith("http") else f"https://www.amazon.com/dp/{asin.group(1) if asin else q}?aod=1"
        if a == "questions":
            asin = re.search(r"([A-Z0-9]{10})", q.upper())
            return f"https://www.amazon.com/ask/questions/asin/{asin.group(1) if asin else q}"
        if a == "seller":
            return q if q.startswith("http") else f"https://www.amazon.com/sp?seller={quote(q)}"
        if a == "seller_products":
            return f"https://www.amazon.com/s?me={quote(q)}"
        if a == "brand":
            return f"https://www.amazon.com/s?k={enc}&rh=p_89%3A{enc}"
        if a == "category":
            return q if q.startswith("http") else (f"https://www.amazon.com/b?node={q}" if q.isdigit() else f"https://www.amazon.com/s?k={enc}")
        if a == "wishlist":
            return q if q.startswith("http") else f"https://www.amazon.com/hz/wishlist/ls/{quote(q)}"
        if a == "suggest":
            return f"https://www.amazon.com/s?k={enc}"
        if a == "search_prime":
            return f"https://www.amazon.com/s?k={enc}&rh=p_85%3A2470955011"
        if a == "search_used":
            return f"https://www.amazon.com/s?k={enc}&rh=p_n_condition-type%3A2224371011"
        if a == "search_low_price":
            return f"https://www.amazon.com/s?k={enc}&s=price-asc-rank"
        if a == "search_top_rated":
            return f"https://www.amazon.com/s?k={enc}&s=review-rank"
    elif p == "x":
        if a == "search":
            return f"https://x.com/search?q={enc}&src=typed_query&f=live"
        if a == "search_users":
            return f"https://x.com/search?q={enc}&src=typed_query&f=user"
        if a == "hashtag":
            tag = q.lstrip("#").strip()
            return f"https://x.com/hashtag/{quote(tag)}?f=live"
        if a == "home":
            return "https://x.com/home"
        if a == "trending":
            return "https://x.com/explore/tabs/trending"
        if a == "thread":
            return q if q.startswith("http") else f"https://x.com/i/status/{q}"
        if a == "profile":
            return f"https://x.com/{_normalize_handle(q)}"
        if a == "media":
            return f"https://x.com/{_normalize_handle(q)}/media"
    elif p == "tiktok":
        if a == "search":
            return f"https://www.tiktok.com/search?q={enc}"
        if a == "search_users":
            return f"https://www.tiktok.com/search/user?q={enc}"
        if a == "feed":
            return "https://www.tiktok.com/"
        if a == "explore":
            return "https://www.tiktok.com/explore"
        if a == "profile":
            return f"https://www.tiktok.com/@{_normalize_handle(q)}"
        if a == "hashtag":
            tag = re.sub(r"[^0-9A-Za-z_\u4e00-\u9fff]", "", q.lstrip("#"))
            return f"https://www.tiktok.com/tag/{quote(tag)}"
        if a == "music":
            return q if q.startswith("http") else f"https://www.tiktok.com/music/{quote(q)}"
        if a in ("video", "comments", "video_related", "photo"):
            return q if q.startswith("http") else f"https://www.tiktok.com/video/{q}"
        if a in ("user_likes", "user_reposts", "user_favorites", "playlists", "followers", "following", "related_users"):
            return f"https://www.tiktok.com/@{_normalize_handle(q)}"
        if a == "live":
            return f"https://www.tiktok.com/@{_normalize_handle(q)}/live"
        if a == "search_live":
            return f"https://www.tiktok.com/search/live?q={enc}"
        if a == "live_recommend":
            return "https://www.tiktok.com/live"
        _cc = "https://ads.tiktok.com/business/creativecenter/inspiration"
        if a == "trending_hashtags":
            return f"{_cc}/popular/hashtag/pc/en"
        if a == "trending_songs":
            return f"{_cc}/popular/music/pc/en"
        if a == "trending_creators":
            return f"{_cc}/popular/creator/pc/en"
        if a == "trending_videos":
            return f"{_cc}/popular/pc/en"
        if a == "top_ads":
            return f"{_cc}/topads/pc/en"
        if a == "shop_hot":
            return "https://www.tiktok.com/shop"
        if a == "shop_search":
            return f"https://www.tiktok.com/shop/s/{quote(q)}"
        if a in ("shop_product", "shop_reviews"):
            return q if q.startswith("http") else f"https://www.tiktok.com/shop/pdp/{quote(q.strip('/'))}"
        if a == "shop_seller":
            return q if q.startswith("http") else f"https://www.tiktok.com/shop/store/{quote(q.strip('/'))}"
    elif p == "instagram":
        if a == "profile":
            return f"https://www.instagram.com/{_normalize_handle(q)}/"
        if a == "reels":
            return f"https://www.instagram.com/{_normalize_handle(q)}/reels/"
        if a == "tagged":
            return f"https://www.instagram.com/{_normalize_handle(q)}/tagged/"
        if a == "explore":
            return "https://www.instagram.com/explore/"
        if a == "search":
            tag = re.sub(r"[^0-9A-Za-z_\u4e00-\u9fff]", "", q.lstrip("#"))
            return f"https://www.instagram.com/explore/tags/{quote(tag)}/" if tag else "https://www.instagram.com/explore/"
        if a in ("post", "comments"):
            return q if q.startswith("http") else f"https://www.instagram.com/p/{q.strip('/')}/"
        if a == "likes":
            base = q.rstrip("/") if q.startswith("http") else f"https://www.instagram.com/p/{q.strip('/')}"
            return base + "/liked_by/"
        if a in ("followers", "following", "similar_users"):
            return f"https://www.instagram.com/{_normalize_handle(q)}/"
        if a == "stories":
            return f"https://www.instagram.com/stories/{_normalize_handle(q)}/"
        if a == "highlights":
            return f"https://www.instagram.com/{_normalize_handle(q)}/"
        if a == "reposts":
            return f"https://www.instagram.com/{_normalize_handle(q)}/reposts/"
        if a == "location":
            return q if q.startswith("http") else f"https://www.instagram.com/explore/locations/{q.strip('/')}/"
        if a == "music":
            return q if q.startswith("http") else f"https://www.instagram.com/reels/audio/{q.strip('/')}/"
        if a in ("search_users", "search_hashtags", "search_locations"):
            return f"https://www.instagram.com/explore/search/keyword/?q={enc}"
        if a == "recommended_reels":
            return "https://www.instagram.com/reels/"
        if a in ("shortcode_to_id", "id_to_shortcode"):
            return "https://www.instagram.com/"
    elif p == "linkedin":
        if a == "search":
            return f"https://www.linkedin.com/search/results/all/?keywords={enc}"
        if a == "people":
            return f"https://www.linkedin.com/search/results/people/?keywords={enc}"
        if a == "companies":
            return f"https://www.linkedin.com/search/results/companies/?keywords={enc}"
        if a == "jobs":
            return f"https://www.linkedin.com/jobs/search/?keywords={enc}"
        if a == "profile":
            return q if q.startswith("http") else f"https://www.linkedin.com/in/{q.strip('/')}/"
        if a == "company":
            return q if q.startswith("http") else f"https://www.linkedin.com/company/{q.strip('/')}/"
    elif p == "bilibili":
        if a == "hot":
            return "https://www.bilibili.com/v/popular/all"
        if a == "ranking":
            return "https://www.bilibili.com/v/popular/rank/all"
        if a == "weekly":
            return "https://www.bilibili.com/v/popular/history"
        if a == "search":
            return f"https://search.bilibili.com/all?keyword={enc}"
        if a == "search_users":
            return f"https://search.bilibili.com/upuser?keyword={enc}"
        if a == "user":
            uid_m = re.search(r"(\d{4,})", q)
            return q if q.startswith("http") else f"https://space.bilibili.com/{uid_m.group(1) if uid_m else q}/video"
        if a in ("video", "comments", "related", "tags"):
            bvid = _extract_bvid(q)
            return q if q.startswith("http") else f"https://www.bilibili.com/video/{bvid}"
    elif p == "douyin":
        if a == "hot":
            return "https://www.douyin.com/hot"
        if a == "discover":
            return "https://www.douyin.com/discover"
        if a == "search":
            return f"https://www.douyin.com/search/{quote(q)}"
        if a == "search_users":
            return f"https://www.douyin.com/search/{quote(q)}?type=user"
        if a == "hashtag":
            tag = q.lstrip("#").strip()
            return f"https://www.douyin.com/search/{quote('#' + tag)}"
        if a == "profile":
            return q if q.startswith("http") else f"https://www.douyin.com/user/{q.strip('/')}"
        if a in ("video", "comments"):
            return q if q.startswith("http") else f"https://www.douyin.com/video/{q.strip('/')}"
    elif p == "xhs":
        if a == "search":
            return f"https://www.xiaohongshu.com/search_result?keyword={enc}"
        if a == "search_users":
            return f"https://www.xiaohongshu.com/search_result?keyword={enc}&type=51"
        if a == "hashtag":
            tag = q.lstrip("#").strip()
            return f"https://www.xiaohongshu.com/search_result?keyword={quote_plus('#' + tag)}"
        if a == "explore":
            return "https://www.xiaohongshu.com/explore"
        if a in ("user", "board"):
            return q if q.startswith("http") else f"https://www.xiaohongshu.com/user/profile/{q.strip('/')}"
        if a in ("note", "comments"):
            return q if q.startswith("http") else f"https://www.xiaohongshu.com/explore/{q}"
    elif p == "reddit":
        if a == "search":
            return f"https://www.reddit.com/search/?q={enc}"
        if a == "hot":
            sub = q.lstrip("r/").strip()
            return f"https://www.reddit.com/r/{sub}/hot/" if sub else "https://www.reddit.com/hot/"
        if a == "new":
            sub = q.lstrip("r/").strip()
            return f"https://www.reddit.com/r/{sub}/new/" if sub else "https://www.reddit.com/new/"
        if a == "top":
            sub = q.lstrip("r/").strip()
            return f"https://www.reddit.com/r/{sub}/top/?t=week" if sub else "https://www.reddit.com/top/?t=week"
        if a in ("post", "comments"):
            return q if q.startswith("http") else f"https://www.reddit.com/comments/{q.strip('/')}/"
        if a == "popular":
            return "https://www.reddit.com/r/popular/"
        if a == "rising":
            sub = q.lstrip("r/").strip()
            return f"https://www.reddit.com/r/{sub}/rising/" if sub else "https://www.reddit.com/rising/"
        if a == "controversial":
            sub = q.lstrip("r/").strip()
            return f"https://www.reddit.com/r/{sub}/controversial/?t=week" if sub else "https://www.reddit.com/controversial/?t=week"
        if a in ("user_posts", "user_about"):
            u = q.lstrip("u/").lstrip("/").strip("/")
            return f"https://www.reddit.com/user/{u}/submitted/" if a == "user_posts" else f"https://www.reddit.com/user/{u}/"
        if a == "user_comments":
            u = q.lstrip("u/").lstrip("/").strip("/")
            return f"https://www.reddit.com/user/{u}/comments/"
        if a in ("subreddit_info", "subreddit_rules"):
            sub = q.lstrip("r/").strip()
            return f"https://www.reddit.com/r/{sub}/"
        if a == "search_subreddits":
            return f"https://www.reddit.com/search/?q={enc}&type=sr"
        if a == "search_users":
            return f"https://www.reddit.com/search/?q={enc}&type=user"
        if a == "search_comments":
            return f"https://www.reddit.com/search/?q={enc}&type=comment"
        if a == "trending":
            return "https://www.reddit.com/"
        if a == "domain":
            return f"https://www.reddit.com/domain/{q.strip('/')}/"
        if a == "user":
            u = q.lstrip("u/").lstrip("/").strip("/")
            return q if q.startswith("http") else f"https://www.reddit.com/user/{u}/"
    elif p == "github":
        if a == "search":
            return f"https://github.com/search?q={enc}&type=repositories"
        if a == "trending":
            return "https://github.com/trending"
        if a == "repo":
            return q if q.startswith("http") else f"https://github.com/{q.strip('/')}"
        if a == "issues":
            return q if q.startswith("http") else f"https://github.com/{q.strip('/')}/issues"
        if a == "releases":
            return q if q.startswith("http") else f"https://github.com/{q.strip('/')}/releases"
        if a == "contributors":
            return q if q.startswith("http") else f"https://github.com/{q.strip('/')}/graphs/contributors"
        if a == "user":
            return q if q.startswith("http") else f"https://github.com/{_normalize_handle(q)}"
    elif p == "threads":
        handle = _normalize_handle(q)
        if a == "profile":
            return q if q.startswith("http") else f"https://www.threads.com/@{handle}"
        if a == "replies":
            return f"https://www.threads.com/@{handle}/replies"
        if a == "reposts":
            return f"https://www.threads.com/@{handle}/reposts"
        if a == "post":
            return q if q.startswith("http") else f"https://www.threads.com/post/{q.strip('/')}"
        if a == "search":
            return f"https://www.threads.com/search?q={enc}&serp_type=default"
        if a == "recent":
            return f"https://www.threads.com/search?q={enc}&serp_type=default&filter=recent"
        if a == "search_users":
            return f"https://www.threads.com/search?q={enc}&serp_type=accounts"
    elif p == "facebook":
        slug = q.strip("/").lstrip("@")
        if a == "page":
            return q if q.startswith("http") else f"https://www.facebook.com/{slug}"
        if a == "videos":
            return q.rstrip("/") + "/videos" if q.startswith("http") else f"https://www.facebook.com/{slug}/videos"
        if a == "reels":
            return q.rstrip("/") + "/reels" if q.startswith("http") else f"https://www.facebook.com/{slug}/reels"
        if a == "post":
            return q if q.startswith("http") else f"https://www.facebook.com/{slug}"
        if a == "search":
            return f"https://www.facebook.com/search/posts?q={enc}"
        if a == "search_pages":
            return f"https://www.facebook.com/search/pages?q={enc}"
        if a == "search_groups":
            return f"https://www.facebook.com/search/groups?q={enc}"
        if a == "marketplace":
            return f"https://www.facebook.com/marketplace/search?query={enc}"
        if a in ("about", "photos", "reviews", "events"):
            base = q.rstrip("/") if q.startswith("http") else f"https://www.facebook.com/{slug}"
            return f"{base}/{a}"
        if a == "group":
            return q if q.startswith("http") else f"https://www.facebook.com/groups/{slug}"
        if a == "group_members":
            base = q.rstrip("/") if q.startswith("http") else f"https://www.facebook.com/groups/{slug}"
            return f"{base}/members"
        if a in ("search_people", "search_videos", "search_events", "search_photos", "search_places"):
            return f"https://www.facebook.com/search/{a.split('_', 1)[1]}?q={enc}"
        if a == "marketplace_item":
            return q if q.startswith("http") else f"https://www.facebook.com/marketplace/item/{slug}"
        if a == "marketplace_category":
            return f"https://www.facebook.com/marketplace/category/{quote(slug)}"
        if a == "watch":
            return "https://www.facebook.com/watch/"
        if a == "reels_feed":
            return "https://www.facebook.com/reel/"
        if a == "live_now":
            return "https://www.facebook.com/watch/live/"
        if a == "ad_library":
            return f"https://www.facebook.com/ads/library/?active_status=all&ad_type=all&country=ALL&q={enc}&search_type=keyword_unordered"
        if a == "ad_library_page":
            return f"https://www.facebook.com/ads/library/?active_status=all&ad_type=all&country=ALL&view_all_page_id={quote(slug)}&search_type=page"
    elif p == "hn":
        if a == "top":
            return "https://news.ycombinator.com/"
        if a == "new":
            return "https://news.ycombinator.com/newest"
        if a == "ask":
            return "https://news.ycombinator.com/ask"
        if a == "show":
            return "https://news.ycombinator.com/show"
        if a == "item":
            id_m = re.search(r"(\d+)", q)
            return f"https://news.ycombinator.com/item?id={id_m.group(1) if id_m else q}"
        if a == "search":
            return f"https://hn.algolia.com/?q={enc}"

    raise ValueError(f"Unsupported platform/action: {platform!r} / {action!r}")


# 页面链接采集器配置：(platform, action) -> (点击选择器, 链接选择器, 登录墙正则)
_TT_ITEM = 'a[href*="/video/"], a[href*="/photo/"]'
_TT_USER = 'a[href^="/@"], a[href*="tiktok.com/@"]'
_CC_ITEM = 'a[href*="/inspiration/"], [class*="CardPc"], [class*="card"] a, [class*="Card"] a'
_HARVEST_RULES: dict[tuple[str, str], tuple[str, str, str]] = {
    ("youtube", "search_shorts"): ("", 'a[href*="/shorts/"]', r"accounts.google"),
    ("youtube", "search_playlists"): ("", 'a[href*="/playlist?list="]', r"accounts.google"),
    ("youtube", "search_live"): ("", 'a#video-title, a[href*="/watch?v="]', r"accounts.google"),
    ("youtube", "search_recent"): ("", 'a#video-title, a#video-title-link', r"accounts.google"),
    ("youtube", "channel_about"): ("", '#description-container, ytd-channel-about-metadata-renderer, yt-attributed-string', r"accounts.google"),
    ("youtube", "channel_playlists"): ("", 'a[href*="/playlist?list="]', r"accounts.google"),
    ("youtube", "channel_community"): ("", 'ytd-backstage-post-renderer #content-text, ytd-post-renderer #content-text', r"accounts.google"),
    ("youtube", "hashtag"): ("", 'a#video-title, a#video-title-link, a[href*="/shorts/"]', r"accounts.google"),
    ("youtube", "shorts_feed"): ("", 'a[href*="/shorts/"]', r"accounts.google"),
    ("youtube", "trending_music"): ("", 'a#video-title, a#video-title-link', r"accounts.google"),
    ("youtube", "trending_gaming"): ("", 'a#video-title, a#video-title-link', r"accounts.google"),
    ("youtube", "home"): ("", 'a#video-title-link, a#video-title', r"accounts.google"),
    ("youtube", "subscriptions"): ("", 'a#video-title-link, a#video-title', r"accounts.google|ServiceLogin"),
    ("youtube", "liked"): ("", 'a#video-title, ytd-playlist-video-renderer a[href*="/watch"]', r"accounts.google|ServiceLogin"),
    ("youtube", "watch_later"): ("", 'a#video-title, ytd-playlist-video-renderer a[href*="/watch"]', r"accounts.google|ServiceLogin"),
    ("youtube", "chapters"): ("", 'ytd-macro-markers-list-item-renderer, ytd-engagement-panel-section-list-renderer ytd-macro-markers-list-item-renderer a', r"accounts.google"),
    ("amazon", "offers"): ("", '#aod-offer, #aod-pinned-offer', r"ap/signin"),
    ("amazon", "questions"): ("", '[id^="question"], .a-section.askTeaserQuestions > div', r"ap/signin"),
    ("amazon", "seller"): ("", '#seller-name, #page-section-detail-seller-info, #feedback-summary-table', r"ap/signin"),
    ("amazon", "wishlist"): ("", '#g-items li, li[id^="item_"]', r"ap/signin"),
    ("facebook", "about"): ("", '[role="main"] div[dir="auto"], [role="main"] span[dir="auto"]', r"/login|checkpoint"),
    ("facebook", "photos"): ("", 'a[href*="/photo"]', r"/login|checkpoint"),
    ("facebook", "reviews"): ("", '[role="article"]', r"/login|checkpoint"),
    ("facebook", "events"): ("", 'a[href*="/events/"]', r"/login|checkpoint"),
    ("facebook", "group_members"): ("", 'a[href*="/groups/"][href*="/user/"], [role="listitem"] a', r"/login|checkpoint"),
    ("facebook", "search_people"): ("", '[role="article"] a[role="link"], [role="feed"] a[role="link"]', r"/login|checkpoint"),
    ("facebook", "search_events"): ("", 'a[href*="/events/"]', r"/login|checkpoint"),
    ("facebook", "search_photos"): ("", 'a[href*="/photo"]', r"/login|checkpoint"),
    ("facebook", "search_places"): ("", '[role="article"] a[role="link"], [role="feed"] a[role="link"]', r"/login|checkpoint"),
    ("facebook", "search_videos"): ("", 'a[href*="/watch/"], a[href*="/videos/"], a[href*="/reel/"]', r"/login|checkpoint"),
    ("facebook", "watch"): ("", 'a[href*="/watch/?v="], a[href*="/videos/"]', r"/login|checkpoint"),
    ("facebook", "reels_feed"): ("", 'a[href*="/reel/"]', r"/login|checkpoint"),
    ("facebook", "live_now"): ("", 'a[href*="/watch/live"], a[href*="/videos/"]', r"/login|checkpoint"),
    ("facebook", "ad_library"): ("", 'a[href*="/ads/library/?id="], a[href*="view_all_page_id"], [role="main"] div[dir="auto"]', r"/login|checkpoint"),
    ("facebook", "ad_library_page"): ("", 'a[href*="/ads/library/?id="], [role="main"] div[dir="auto"]', r"/login|checkpoint"),
    ("facebook", "marketplace_item"): ("", '[role="main"] div[dir="auto"]', r"/login|checkpoint"),
    ("facebook", "marketplace_category"): ("", 'a[href*="/marketplace/item/"]', r"/login|checkpoint"),
    ("tiktok", "user_likes"): ('[data-e2e="liked-tab"], [data-e2e="likes-tab"]', _TT_ITEM, r"login"),
    ("tiktok", "user_reposts"): ('[data-e2e="repost-tab"], [data-e2e="reposts-tab"]', _TT_ITEM, r"login"),
    ("tiktok", "user_favorites"): ('[data-e2e="favorites-tab"], [data-e2e="collect-tab"]', _TT_ITEM, r"login"),
    ("tiktok", "playlists"): ('[data-e2e="playlist-tab"], [data-e2e="collection-tab"]', 'a[href*="/playlist/"], a[href*="/collection/"], a[href*="/video/"]', r"login"),
    ("tiktok", "followers"): ('[data-e2e="followers"], [data-e2e="followers-count"]', 'div[role="dialog"] ' + _TT_USER + ', [data-e2e*="follow"] ' + _TT_USER, r"login"),
    ("tiktok", "following"): ('[data-e2e="following"], [data-e2e="following-count"]', 'div[role="dialog"] ' + _TT_USER + ', [data-e2e*="follow"] ' + _TT_USER, r"login"),
    ("tiktok", "related_users"): ("", '[data-e2e*="suggest"] ' + _TT_USER + ', aside ' + _TT_USER, r"login"),
    ("tiktok", "search_live"): ("", 'a[href*="/live"], ' + _TT_USER, r"login"),
    ("tiktok", "live"): ("", 'a[href*="/live"], ' + _TT_USER, r"login"),
    ("tiktok", "live_recommend"): ("", 'a[href*="/live"], ' + _TT_USER, r"login"),
    ("tiktok", "video_related"): ("", '[data-e2e*="related"] ' + _TT_ITEM + ', ' + _TT_ITEM, r"login"),
    ("tiktok", "photo"): ("", _TT_ITEM, r"login"),
    ("tiktok", "trending_hashtags"): ("", _CC_ITEM, r"login"),
    ("tiktok", "trending_songs"): ("", _CC_ITEM, r"login"),
    ("tiktok", "trending_creators"): ("", _CC_ITEM, r"login"),
    ("tiktok", "trending_videos"): ("", _CC_ITEM, r"login"),
    ("tiktok", "top_ads"): ("", _CC_ITEM, r"login"),
    ("tiktok", "shop_hot"): ("", 'a[href*="/shop/pdp/"], a[href*="/view/product/"]', r"login"),
    ("tiktok", "shop_search"): ("", 'a[href*="/shop/pdp/"], a[href*="/view/product/"]', r"login"),
    ("tiktok", "shop_product"): ("", 'a[href*="/shop/pdp/"], a[href*="/view/product/"]', r"login"),
    ("tiktok", "shop_reviews"): ("", '[class*="review"], [class*="Review"]', r"login"),
    ("tiktok", "shop_seller"): ("", 'a[href*="/shop/pdp/"], a[href*="/view/product/"]', r"login"),
    ("instagram", "followers"): ('a[href$="/followers/"]', 'div[role="dialog"] a[href^="/"][role="link"]', r"accounts/login"),
    ("instagram", "following"): ('a[href$="/following/"]', 'div[role="dialog"] a[href^="/"][role="link"]', r"accounts/login"),
    ("instagram", "stories"): ("", 'a[href*="/stories/"], section a[href^="/"]', r"accounts/login"),
    ("instagram", "highlights"): ("", 'a[href*="/stories/highlights/"]', r"accounts/login"),
    ("instagram", "comments"): ("", 'ul li, article ul > div', r"accounts/login"),
    ("instagram", "likes"): ("", 'main a[href^="/"][role="link"]', r"accounts/login"),
    ("instagram", "similar_users"): ('svg[aria-label*="Similar"], [aria-label*="Similar accounts"]', 'a[href^="/"][role="link"]', r"accounts/login"),
    ("instagram", "location"): ("", 'a[href*="/p/"], a[href*="/reel/"]', r"accounts/login"),
    ("instagram", "music"): ("", 'a[href*="/p/"], a[href*="/reel/"]', r"accounts/login"),
    ("instagram", "search_users"): ("", 'a[href^="/"][role="link"]', r"accounts/login"),
    ("instagram", "search_hashtags"): ("", 'a[href*="/explore/tags/"]', r"accounts/login"),
    ("instagram", "search_locations"): ("", 'a[href*="/explore/locations/"]', r"accounts/login"),
    ("instagram", "recommended_reels"): ("", 'a[href*="/reel/"]', r"accounts/login"),
    ("instagram", "reposts"): ("", 'a[href*="/p/"], a[href*="/reel/"]', r"accounts/login"),
}


def _harvest_js(lim: int, click_sel: str, link_sel: str, login_re: str) -> str:
    """Generic isolated-world link/card harvester with one-shot tab click and settle delay."""
    return f"""(() => {{
  const lim = {lim};
  const clickSel = {json.dumps(click_sel)};
  const now = Date.now();
  if (clickSel) {{
    const c = window.__mkClick;
    if (!c || c.sel !== clickSel || c.url !== location.href) {{
      const b = document.querySelector(clickSel);
      window.__mkClick = {{ sel: clickSel, url: location.href, at: now }};
      if (b) {{ b.click(); return {{ url: location.href, title: document.title, items: [], pending: true }}; }}
    }} else if (now - c.at < 1200) {{
      return {{ url: location.href, title: document.title, items: [], pending: true }};
    }}
  }}
  const out = [];
  const seen = new Set();
  for (const el of document.querySelectorAll({json.dumps(link_sel)})) {{
    if (out.length >= lim) break;
    const a = el.tagName === 'A' ? el : el.querySelector('a[href]');
    const href = (a?.href || '').split('?')[0];
    const img = el.querySelector?.('img');
    const text = ((el.innerText || img?.getAttribute('alt') || a?.getAttribute('aria-label') || '') + '').replace(/\\s+/g, ' ').trim().slice(0, 240);
    const key = href || text;
    if (!key || seen.has(key) || (!text && !href)) continue;
    seen.add(key);
    out.push({{ text, url: href || location.href }});
  }}
  const login = new RegExp({json.dumps(login_re)}, 'i').test(location.pathname) || Boolean(document.querySelector('input[name="password"], input[type="password"]'));
  return {{ url: location.href, title: document.title, login_required: login && out.length === 0, items: out }};
}})()"""


def _extractor_js(platform: str, action: str, limit: int) -> str:
    """Return an isolated-world JS snippet (sync or async) for structured extraction."""
    lim = max(1, min(30, int(limit or 8)))
    p = resolve_platform(platform)
    a = action.lower()

    if (p, a) in _HARVEST_RULES:
        click_sel, link_sel, login_re = _HARVEST_RULES[(p, a)]
        return _harvest_js(lim, click_sel, link_sel, login_re)

    if p == "youtube" and a == "transcript":
        return f"""(async () => {{
  const html = document.documentElement.innerHTML;
  const title = (document.querySelector('h1.ytd-watch-metadata, h1.title')?.textContent || document.title || '').trim();
  const channel = (document.querySelector('ytd-channel-name a, #owner-name a')?.textContent || '').trim();
  let tracks = [];
  try {{
    const m = html.match(/"captionTracks":(\\[.*?\\])(?=,"audioTracks"|,"translationLanguages"|\\}})/);
    if (m) tracks = JSON.parse(m[1]);
  }} catch (_) {{}}
  if (!tracks.length) {{
    return {{ url: location.href, title, author: channel, ready: Boolean(title), has_transcript: false, transcript_text: '', segments: [] }};
  }}
  const pick = tracks.find(t => /^en/i.test(t.languageCode || '')) || tracks.find(t => /^zh/i.test(t.languageCode || '')) || tracks[0];
  let segments = [];
  try {{
    const res = await fetch(pick.baseUrl + '&fmt=json3', {{ credentials: 'include' }});
    const txtRaw = await res.text();
    if (txtRaw.trim().startsWith('{{')) {{
      const data = JSON.parse(txtRaw);
      for (const ev of (data.events || [])) {{
        const txt = (ev.segs || []).map(s => s.utf8 || '').join('').replace(/\\s+/g, ' ').trim();
        if (txt) segments.push({{ start_sec: Math.round((ev.tStartMs || 0) / 1000), text: txt }});
      }}
    }}
  }} catch (_) {{}}
  if (!segments.length) {{
    try {{
      const res2 = await fetch(pick.baseUrl, {{ credentials: 'include' }});
      const xml = await res2.text();
      const doc = new DOMParser().parseFromString(xml, 'text/xml');
      for (const node of doc.querySelectorAll('text')) {{
        const txt = (node.textContent || '').replace(/\\s+/g, ' ').trim();
        if (txt) segments.push({{ start_sec: Math.round(Number(node.getAttribute('start') || 0)), text: txt }});
      }}
    }} catch (_) {{}}
  }}
  const fullText = segments.map(s => s.text).join(' ').slice(0, 6000);
  return {{
    url: location.href,
    title,
    author: channel,
    language: pick.languageCode || '',
    has_transcript: segments.length > 0,
    segment_count: segments.length,
    transcript_text: fullText,
    segments: segments.slice(0, {max(lim * 4, 24)}),
  }};
}})()"""

    if p == "youtube" and a == "comments":
        return f"""(() => {{
  window.scrollBy(0, 700);
  const lim = {lim};
  const out = [];
  for (const el of document.querySelectorAll('ytd-comment-thread-renderer')) {{
    if (out.length >= lim) break;
    const author = (el.querySelector('#author-text')?.textContent || '').trim();
    const text = (el.querySelector('#content-text')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 280);
    const likes = (el.querySelector('#vote-count-middle')?.textContent || '').trim();
    if (text) out.push({{ author, text, likes }});
  }}
  return {{ url: location.href, title: document.title, items: out }};
}})()"""

    if p == "youtube" and a == "channel":
        return f"""(() => {{
  const lim = {lim};
  const name = (document.querySelector('yt-dynamic-text-view-model h1, #channel-name #text, ytd-channel-name #text')?.textContent || '').trim();
  const metaParts = Array.from(document.querySelectorAll('yt-content-metadata-view-model span.yt-core-attributed-string, #subscriber-count, #videos-count'))
    .map(el => el.textContent.replace(/\\s+/g, ' ').trim()).filter(Boolean);
  const bio = (document.querySelector('yt-description-preview-view-model, #description-container')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 220);
  const out = [];
  for (const el of document.querySelectorAll('ytd-rich-item-renderer, ytd-grid-video-renderer')) {{
    if (out.length >= lim) break;
    const a = el.querySelector('a#video-title-link, a#video-title');
    if (!a) continue;
    const title = (a.getAttribute('title') || a.textContent || '').trim();
    const href = a.href || '';
    if (!title || !href) continue;
    const meta = Array.from(el.querySelectorAll('#metadata-line span')).map(s => s.textContent.trim()).filter(Boolean).join(' · ');
    const dur = (el.querySelector('ytd-thumbnail-overlay-time-status-renderer #text, badge-shape')?.textContent || '').trim();
    out.push({{ title, duration: dur, meta, url: href }});
  }}
  return {{
    url: location.href,
    title: document.title,
    profile_meta: name ? {{ name, stats: metaParts.slice(0, 4), bio }} : null,
    items: out,
  }};
}})()"""

    if p == "youtube":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  for (const el of document.querySelectorAll('ytd-video-renderer, ytd-rich-item-renderer')) {{
    if (out.length >= lim) break;
    const a = el.querySelector('a#video-title, a#video-title-link');
    if (!a) continue;
    const title = (a.getAttribute('title') || a.textContent || '').trim();
    const href = a.href || '';
    if (!title || !href) continue;
    const ch = (el.querySelector('ytd-channel-name a, #channel-name a, #text.ytd-channel-name')?.textContent || '').trim();
    const meta = Array.from(el.querySelectorAll('#metadata-line span')).map(s => s.textContent.trim()).filter(Boolean).join(' · ');
    const dur = (el.querySelector('ytd-thumbnail-overlay-time-status-renderer #text, badge-shape')?.textContent || '').trim();
    out.push({{ title, author: ch, duration: dur, meta, url: href }});
  }}
  return {{ url: location.href, title: document.title, items: out }};
}})()"""

    if p == "instagram" and a == "profile":
        return f"""(() => {{
  const lim = {lim};
  const header = document.querySelector('header');
  const name = (header?.querySelector('h2, h1')?.textContent || '').trim();
  const stats = Array.from(header?.querySelectorAll('ul li, section ul li') || []).map(li => li.textContent.replace(/\\s+/g, ' ').trim()).filter(Boolean).slice(0, 4);
  const bio = (header?.querySelector('section > div:last-child, span[dir="auto"]')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 220);
  const out = [];
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href*="/p/"], a[href*="/reel/"]')) {{
    if (out.length >= lim) break;
    if (!a.href || seen.has(a.href)) continue;
    seen.add(a.href);
    const alt = (a.querySelector('img')?.getAttribute('alt') || '').replace(/\\s+/g, ' ').trim().slice(0, 160);
    out.push({{ title: alt || a.pathname, url: a.href }});
  }}
  const loginWall = /accounts\\/login/i.test(location.pathname);
  return {{ url: location.href, title: document.title, login_required: loginWall, profile_meta: {{ name, stats, bio }}, items: out }};
}})()"""

    if p == "instagram":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href*="/p/"], a[href*="/reel/"]')) {{
    if (out.length >= lim) break;
    if (!a.href || seen.has(a.href)) continue;
    seen.add(a.href);
    const alt = (a.querySelector('img')?.getAttribute('alt') || '').replace(/\\s+/g, ' ').trim().slice(0, 180);
    out.push({{ title: alt || a.pathname, url: a.href }});
  }}
  const loginWall = /accounts\\/login/i.test(location.pathname);
  return {{ url: location.href, title: document.title, login_required: loginWall, items: out }};
}})()"""

    if p == "linkedin" and a == "profile":
        return """(() => {
  const name = (document.querySelector('h1')?.textContent || '').trim();
  const headline = (document.querySelector('.text-body-medium, [data-generated-suggestion-target]')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 220);
  const loc = (document.querySelector('.text-body-small.inline')?.textContent || '').trim();
  const loginWall = /login|authwall|checkpoint/i.test(location.pathname);
  return { url: location.href, title: document.title, login_required: loginWall, profile_meta: name ? { name, headline, location: loc } : null };
})()"""

    if p == "linkedin":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  const seen = new Set();
  const sel = 'li.reusable-search__result-container, div.job-search-card, li.jobs-search-results__list-item';
  for (const el of document.querySelectorAll(sel)) {{
    if (out.length >= lim) break;
    const a = el.querySelector('a[href*="/in/"], a[href*="/company/"], a[href*="/jobs/view/"], a.base-card__full-link');
    const title = (el.querySelector('h3, .entity-result__title-text a, .job-card-list__title')?.textContent || a?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 160);
    const sub = (el.querySelector('h4, .entity-result__primary-subtitle, .artdeco-entity-lockup__subtitle')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 160);
    const href = a?.href || '';
    if (!title || (href && seen.has(href))) continue;
    if (href) seen.add(href);
    out.push({{ title, meta: sub, url: href }});
  }}
  const loginWall = /login|authwall|checkpoint/i.test(location.pathname);
  return {{ url: location.href, title: document.title, login_required: loginWall, items: out }};
}})()"""

    if p == "bilibili" and a == "comments":
        return f"""(() => {{
  window.scrollBy(0, 750);
  const lim = {lim};
  const out = [];
  for (const el of document.querySelectorAll('.reply-item, .list-item')) {{
    if (out.length >= lim) break;
    const author = (el.querySelector('.user-name, .name')?.textContent || '').trim();
    const text = (el.querySelector('.reply-content, .text')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 240);
    const likes = (el.querySelector('.reply-like span, .like span')?.textContent || '').trim();
    if (text) out.push({{ author, text, likes }});
  }}
  return {{ url: location.href, title: document.title, items: out }};
}})()"""

    if p == "bilibili":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  const seen = new Set();
  for (const el of document.querySelectorAll('.bili-video-card, .video-card')) {{
    if (out.length >= lim) break;
    const a = el.querySelector('a[href*="/video/BV"]');
    if (!a || !a.href || seen.has(a.href)) continue;
    seen.add(a.href);
    const title = (el.querySelector('.bili-video-card__info--tit, .video-name')?.textContent || a.getAttribute('title') || '').replace(/\\s+/g, ' ').trim().slice(0, 160);
    const author = (el.querySelector('.bili-video-card__info--author, .up-name__text')?.textContent || '').trim();
    const views = (el.querySelector('.bili-video-card__stats--item, .play-text')?.textContent || '').trim();
    if (title) out.push({{ title, author, views, url: a.href.split('?')[0] }});
  }}
  return {{ url: location.href, title: document.title, items: out }};
}})()"""

    if p == "douyin" and a == "profile":
        return f"""(() => {{
  const lim = {lim};
  const name = (document.querySelector('h1, [data-e2e="user-info"] h1')?.textContent || '').trim();
  const stats = Array.from(document.querySelectorAll('[data-e2e="user-info-follow"], [data-e2e="user-info-fans"], [data-e2e="user-info-like"], [data-e2e="user-info"] div[class*="count"]'))
    .map(el => el.textContent.replace(/\\s+/g, ' ').trim()).filter(Boolean).slice(0, 4);
  const bio = (document.querySelector('[data-e2e="user-info"] span[class*="desc"], [data-e2e="user-bio"]')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 220);
  const out = [];
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href*="/video/"], a[href*="/note/"]')) {{
    if (out.length >= lim) break;
    if (!a.href || seen.has(a.href)) continue;
    seen.add(a.href);
    const title = (a.getAttribute('title') || a.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 160);
    if (title) out.push({{ title, url: a.href }});
  }}
  const loginWall = Boolean(document.querySelector('#login-pannel, .login-guide-container'));
  return {{ url: location.href, title: document.title, login_required: loginWall, profile_meta: name ? {{ name, stats, bio }} : null, items: out }};
}})()"""

    if p == "douyin" and a == "video":
        return """(() => {
  const title = (document.querySelector('h1, [data-e2e="video-desc"]')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 260);
  const author = (document.querySelector('[data-e2e="video-author-name"], a[href*="/user/"]')?.textContent || '').trim();
  const likes = (document.querySelector('[data-e2e="video-player-digg"]')?.textContent || '').trim();
  const comments = (document.querySelector('[data-e2e="feed-comment-icon"]')?.textContent || '').trim();
  const collects = (document.querySelector('[data-e2e="video-player-collect"]')?.textContent || '').trim();
  return { url: location.href, title: title || document.title, video: title ? { title, author, likes, comments, collects, url: location.href } : null };
})()"""

    if p == "douyin":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href*="/video/"], a[href*="/note/"], [data-e2e="scroll-list"] li a')) {{
    if (out.length >= lim) break;
    const href = a.href || '';
    if (!href || seen.has(href)) continue;
    seen.add(href);
    const title = (a.getAttribute('title') || a.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 180);
    if (title) out.push({{ title, url: href }});
  }}
  const loginWall = Boolean(document.querySelector('#login-pannel, .login-guide-container'));
  return {{ url: location.href, title: document.title, login_required: loginWall, items: out }};
}})()"""

    if p == "youtube" and a == "video":
        return """(() => {
  const title = (document.querySelector('h1.ytd-watch-metadata, h1.title')?.textContent || '').replace(/\\s+/g, ' ').trim();
  const channel = (document.querySelector('ytd-channel-name a, #owner-name a')?.textContent || '').trim();
  const subs = (document.querySelector('#owner-sub-count')?.textContent || '').trim();
  const info = (document.querySelector('#info-container, #info')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 120);
  const desc = (document.querySelector('#description-inline-expander, #description')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 400);
  const likes = (document.querySelector('like-button-view-model button')?.getAttribute('aria-label') || '').trim();
  const vid = new URL(location.href).searchParams.get('v') || '';
  return { url: location.href, title: title || document.title,
    video: title ? { id: vid, title, author: channel, subscribers: subs, stats: info, likes, desc } : null };
})()"""

    if p == "amazon" and a == "reviews":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  for (const el of document.querySelectorAll('[data-hook="review"]')) {{
    if (out.length >= lim) break;
    const title = (el.querySelector('[data-hook="review-title"]')?.textContent || '').replace(/\\s+/g, ' ').trim();
    const rating = (el.querySelector('[data-hook="review-star-rating"], [data-hook="cmps-review-star-rating"]')?.textContent || '').trim();
    const body = (el.querySelector('[data-hook="review-body"]')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 300);
    const author = (el.querySelector('.a-profile-name')?.textContent || '').trim();
    const date = (el.querySelector('[data-hook="review-date"]')?.textContent || '').trim();
    if (body || title) out.push({{ author, rating, title, text: body, date, url: location.href }});
  }}
  const login = /ap\\/signin/i.test(location.pathname);
  return {{ url: location.href, title: document.title, login_required: login, items: out }};
}})()"""

    if p == "amazon" and a in ("bestsellers", "new_releases", "deals", "movers_shakers", "most_wished", "most_gifted"):
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  const seen = new Set();
  const cards = document.querySelectorAll('#gridItemRoot, [data-component-type="s-search-result"], div[class*="DealGridItem"], div[data-testid="deal-card"]');
  for (const el of cards) {{
    if (out.length >= lim) break;
    const a = el.querySelector('a[href*="/dp/"]');
    if (!a || seen.has(a.href)) continue;
    seen.add(a.href);
    const title = (el.querySelector('img')?.getAttribute('alt') || a.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 160);
    const price = (el.querySelector('.a-price .a-offscreen, [class*="price"]')?.textContent || '').trim();
    const rank = (el.querySelector('.zg-bdg-text')?.textContent || '').trim();
    const m = a.href.match(/\\/dp\\/([A-Z0-9]{{10}})/i);
    out.push({{ rank, asin: m ? m[1] : '', title, price, url: a.href }});
  }}
  return {{ url: location.href, title: document.title, items: out }};
}})()"""

    if p == "amazon" and a == "product":
        return """(() => {
  const title = (document.querySelector('#productTitle')?.textContent || '').trim();
  const brand = (document.querySelector('#bylineInfo')?.textContent || '').trim();
  const price = (document.querySelector('.a-price .a-offscreen, #priceblock_ourprice, #priceblock_dealprice')?.textContent || '').trim();
  const rating = (document.querySelector('#acrPopover .a-icon-alt, span[data-hook="rating-out-of-text"]')?.textContent || '').trim();
  const reviews = (document.querySelector('#acrCustomerReviewText')?.textContent || '').trim();
  const avail = (document.querySelector('#availability span')?.textContent || '').trim();
  const bullets = Array.from(document.querySelectorAll('#feature-bullets li span.a-list-item'))
    .map(el => el.textContent.replace(/\\s+/g, ' ').trim())
    .filter(t => t && !/Make sure this fits/i.test(t))
    .slice(0, 6);
  const m = location.pathname.match(/\\/dp\\/([A-Z0-9]{10})/i);
  return {
    url: location.href,
    title: title || document.title,
    product: title ? { asin: m ? m[1] : '', title, brand, price, rating, reviews, availability: avail, bullets } : null,
  };
})()"""

    if p == "amazon":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  for (const el of document.querySelectorAll('div[data-component-type="s-search-result"]')) {{
    if (out.length >= lim) break;
    const asin = el.getAttribute('data-asin') || '';
    const a = el.querySelector('h2 a, a.a-link-normal.s-no-outline');
    const title = (el.querySelector('h2')?.textContent || '').trim();
    if (!title) continue;
    const price = (el.querySelector('.a-price .a-offscreen')?.textContent || '').trim();
    const rating = (el.querySelector('.a-icon-alt')?.textContent || '').trim();
    const reviews = (el.querySelector('span[aria-label$="ratings"], .s-underline-text')?.textContent || '').trim();
    const sponsored = Boolean(el.querySelector('.puis-sponsored-label-text'));
    const href = a?.href || (asin ? `https://www.amazon.com/dp/${{asin}}` : '');
    out.push({{ asin, title: title.slice(0, 180), price, rating, reviews, sponsored, url: href }});
  }}
  return {{ url: location.href, title: document.title, items: out }};
}})()"""

    if p == "threads":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href*="/post/"]')) {{
    if (out.length >= lim) break;
    const href = a.href.split('?')[0];
    if (!/\\/@[^/]+\\/post\\/[^/]+$/.test(href) || seen.has(href)) continue;
    seen.add(href);
    const card = a.closest('div[data-pressable-container], article') || a.parentElement?.parentElement?.parentElement;
    const text = (card?.innerText || '').replace(/\\n+/g, ' ').replace(/\\s+/g, ' ').trim().slice(0, 300);
    const author = (href.match(/\\/@([^/]+)\\//) || [])[1] || '';
    out.push({{ author, text, time: a.querySelector('time')?.getAttribute('datetime') || '', url: href }});
  }}
  const name = (document.querySelector('h1, h2')?.textContent || '').trim();
  const followers = (Array.from(document.querySelectorAll('span, a')).find(e => /followers?$/i.test((e.textContent || '').trim()))?.textContent || '').trim();
  const bio = (document.querySelector('meta[property="og:description"]')?.getAttribute('content') || '').slice(0, 240);
  const login = /login/i.test(location.pathname) || Boolean(document.querySelector('input[name="username"][type="text"]'));
  const isProfile = {json.dumps(a)} === 'profile';
  return {{ url: location.href, title: document.title, login_required: login,
    profile_meta: isProfile && name ? {{ name, followers, bio }} : null, items: out }};
}})()"""

    if p == "facebook":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  const seen = new Set();
  const pick = (sel) => Array.from(document.querySelectorAll(sel));
  const cards = pick('[role="article"], [data-pagelet*="Feed"] > div, [role="feed"] > div, a[href*="/marketplace/item/"]');
  for (const el of cards) {{
    if (out.length >= lim) break;
    const link = el.tagName === 'A' ? el : el.querySelector('a[href*="/posts/"], a[href*="/videos/"], a[href*="/reel/"], a[href*="/permalink"], a[href*="/marketplace/item/"], a[href*="/groups/"], a[role="link"][href*="facebook.com/"]');
    const href = (link?.href || '').split('?')[0];
    const text = (el.innerText || '').replace(/\\n+/g, ' ').replace(/\\s+/g, ' ').trim().slice(0, 300);
    if (!text || seen.has(href || text)) continue;
    seen.add(href || text);
    out.push({{ text, url: href || location.href }});
  }}
  const name = (document.querySelector('h1')?.textContent || '').trim();
  const bio = (document.querySelector('meta[property="og:description"]')?.getAttribute('content') || '').slice(0, 240);
  const login = /\\/login|checkpoint/i.test(location.pathname) || Boolean(document.querySelector('form[action*="login"] input[name="pass"]'));
  const isPage = {json.dumps(a)} === 'page';
  return {{ url: location.href, title: document.title, login_required: login && out.length === 0,
    profile_meta: isPage && name ? {{ name, bio }} : null, items: out }};
}})()"""

    if p == "x" and a == "profile":
        return f"""(() => {{
  const lim = {lim};
  const bio = (document.querySelector('[data-testid="UserDescription"]')?.textContent || '').trim();
  const name = (document.querySelector('[data-testid="UserName"]')?.textContent || '').trim();
  const followers = (document.querySelector('a[href$="/verified_followers"] span, a[href$="/followers"] span')?.textContent || '').trim();
  const following = (document.querySelector('a[href$="/following"] span')?.textContent || '').trim();
  const out = [];
  for (const art of document.querySelectorAll('article[data-testid="tweet"]')) {{
    if (out.length >= lim) break;
    const text = (art.querySelector('[data-testid="tweetText"]')?.textContent || '').trim();
    const timeEl = art.querySelector('time');
    if (text) out.push({{ text: text.slice(0, 280), time: timeEl?.getAttribute('datetime') || '', url: timeEl?.closest('a')?.href || '' }});
  }}
  const loginWall = /login|flow\\/login/i.test(location.pathname);
  return {{ url: location.href, title: document.title, login_required: loginWall, profile_meta: {{ name, bio, followers, following }}, items: out }};
}})()"""

    if p == "x":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  for (const art of document.querySelectorAll('article[data-testid="tweet"]')) {{
    if (out.length >= lim) break;
    const text = (art.querySelector('[data-testid="tweetText"]')?.textContent || '').trim();
    const user = (art.querySelector('[data-testid="User-Name"]')?.textContent || '').trim();
    const timeEl = art.querySelector('time');
    const likes = (art.querySelector('[data-testid="like"]')?.textContent || '').trim();
    const replies = (art.querySelector('[data-testid="reply"]')?.textContent || '').trim();
    const retweets = (art.querySelector('[data-testid="retweet"]')?.textContent || '').trim();
    if (!text && !user) continue;
    out.push({{ author: user.slice(0, 80), text: text.slice(0, 280), likes, retweets, replies, time: timeEl?.getAttribute('datetime') || '', url: timeEl?.closest('a')?.href || '' }});
  }}
  const loginWall = /login|flow\\/login/i.test(location.pathname);
  return {{ url: location.href, title: document.title, login_required: loginWall, items: out }};
}})()"""

    if p == "tiktok" and a == "profile":
        return f"""(() => {{
  const lim = {lim};
  const name = (document.querySelector('[data-e2e="user-title"]')?.textContent || '').trim();
  const subtitle = (document.querySelector('[data-e2e="user-subtitle"]')?.textContent || '').trim();
  const bio = (document.querySelector('[data-e2e="user-bio"]')?.textContent || '').trim();
  const followers = (document.querySelector('[data-e2e="followers-count"]')?.textContent || '').trim();
  const likes = (document.querySelector('[data-e2e="likes-count"]')?.textContent || '').trim();
  const out = [];
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href*="/video/"]')) {{
    if (out.length >= lim) break;
    if (!a.href || seen.has(a.href)) continue;
    seen.add(a.href);
    const desc = (a.getAttribute('title') || a.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 160);
    out.push({{ title: desc, url: a.href }});
  }}
  return {{ url: location.href, title: document.title, profile_meta: {{ name, subtitle, bio, followers, likes }}, items: out }};
}})()"""

    if p == "tiktok" and a == "video":
        return """(() => {
  const author = (document.querySelector('[data-e2e="browse-username"], [data-e2e="video-author-uniqueid"]')?.textContent || '').trim();
  const desc = (document.querySelector('[data-e2e="browse-video-desc"], [data-e2e="video-desc"]')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 300);
  const likes = (document.querySelector('[data-e2e="like-count"], [data-e2e="browse-like-count"]')?.textContent || '').trim();
  const comments = (document.querySelector('[data-e2e="comment-count"], [data-e2e="browse-comment-count"]')?.textContent || '').trim();
  const shares = (document.querySelector('[data-e2e="share-count"]')?.textContent || '').trim();
  const bookmarks = (document.querySelector('[data-e2e="undefined-count"]')?.textContent || '').trim();
  return { url: location.href, title: desc || document.title, video: (author || desc) ? { author, desc, likes, comments, shares, bookmarks, url: location.href } : null };
})()"""

    if p == "tiktok":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  const seen = new Set();
  for (const a of document.querySelectorAll('a[href*="/video/"]')) {{
    if (out.length >= lim) break;
    const href = a.href || '';
    if (!href || seen.has(href)) continue;
    seen.add(href);
    const card = a.closest('[data-e2e], div') || a;
    const desc = (a.getAttribute('title') || card.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 180);
    const m = href.match(/\\/@([^\\/]+)\\//);
    out.push({{ author: m ? '@' + m[1] : '', title: desc, url: href }});
  }}
  return {{ url: location.href, title: document.title, items: out }};
}})()"""

    if p == "xhs" and a == "user":
        return f"""(() => {{
  const lim = {lim};
  const name = (document.querySelector('.user-name, .nickname')?.textContent || '').trim();
  const bio = (document.querySelector('.user-desc')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 220);
  const stats = Array.from(document.querySelectorAll('.user-interactions > div, .data-info .count')).map(el => el.textContent.replace(/\\s+/g, ' ').trim()).filter(Boolean).slice(0, 4);
  const out = [];
  for (const el of document.querySelectorAll('section.note-item')) {{
    if (out.length >= lim) break;
    const title = (el.querySelector('.title, a.title span')?.textContent || '').trim();
    const likes = (el.querySelector('.like-wrapper .count, .count')?.textContent || '').trim();
    const a = el.querySelector('a[href*="/explore/"], a.cover');
    if (title || a?.href) out.push({{ title: title.slice(0, 160), likes, url: a?.href || '' }});
  }}
  const loginWall = Boolean(document.querySelector('.login-modal, .login-container'));
  return {{ url: location.href, title: document.title, login_required: loginWall, profile_meta: name ? {{ name, stats, bio }} : null, items: out }};
}})()"""

    if p == "xhs" and a == "note":
        return f"""(() => {{
  const lim = {lim};
  const title = (document.querySelector('#detail-title, .title')?.textContent || '').trim();
  const desc = (document.querySelector('#detail-desc, .desc')?.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 1200);
  const author = (document.querySelector('.author-wrapper .username, .username')?.textContent || '').trim();
  const likes = (document.querySelector('.like-wrapper .count')?.textContent || '').trim();
  const comments = [];
  for (const c of document.querySelectorAll('.comment-item, .parent-comment')) {{
    if (comments.length >= lim) break;
    const ca = (c.querySelector('.author-wrapper .name, .name')?.textContent || '').trim();
    const ct = (c.querySelector('.content')?.textContent || '').trim().slice(0, 200);
    if (ct) comments.push({{ author: ca, text: ct }});
  }}
  const loginWall = Boolean(document.querySelector('.login-modal, .login-container'));
  return {{ url: location.href, title: title || document.title, login_required: loginWall, note: (title || desc) ? {{ title, author, likes, desc, comments }} : null }};
}})()"""

    if p == "xhs":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  for (const el of document.querySelectorAll('section.note-item')) {{
    if (out.length >= lim) break;
    const title = (el.querySelector('.title, a.title span')?.textContent || '').trim();
    const author = (el.querySelector('.author .name, .name')?.textContent || '').trim();
    const likes = (el.querySelector('.like-wrapper .count, .count')?.textContent || '').trim();
    const a = el.querySelector('a[href*="/explore/"], a[href*="/search_result/"], a.cover');
    const href = a?.href || '';
    if (!title && !href) continue;
    out.push({{ title: title.slice(0, 160), author, likes, url: href }});
  }}
  const loginWall = Boolean(document.querySelector('.login-modal, .login-container'));
  return {{ url: location.href, title: document.title, login_required: loginWall, items: out }};
}})()"""

    if p == "reddit":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  const seen = new Set();
  for (const el of document.querySelectorAll('shreddit-post, [data-testid="post-container"], a[data-testid="post-title"]')) {{
    if (out.length >= lim) break;
    let title = '', href = '', sub = '';
    if (el.tagName === 'SHREDDIT-POST') {{
      title = (el.getAttribute('post-title') || '').trim();
      href = el.getAttribute('permalink') ? new URL(el.getAttribute('permalink'), location.origin).href : '';
      sub = el.getAttribute('subreddit-prefixed-name') || '';
    }} else if (el.tagName === 'A') {{
      title = (el.textContent || '').trim();
      href = el.href || '';
    }} else {{
      const a = el.querySelector('a[href*="/comments/"]');
      title = (a?.textContent || '').trim();
      href = a?.href || '';
    }}
    if (!title || !href || seen.has(href)) continue;
    seen.add(href);
    out.push({{ title: title.slice(0, 200), subreddit: sub, url: href }});
  }}
  const blocked = /blocked by network security/i.test(document.body?.innerText || '');
  return {{ url: location.href, title: document.title, login_required: blocked, items: out }};
}})()"""

    if p == "github":
        return f"""(() => {{
  const lim = {lim};
  const out = [];
  for (const el of document.querySelectorAll('article.Box-row, [data-testid="results-list"] > div')) {{
    if (out.length >= lim) break;
    const a = el.querySelector('h2 a, a[href^="/"]');
    const repo = (a?.textContent || '').replace(/\\s+/g, '').trim();
    const href = a?.href || '';
    if (!repo || !href) continue;
    const desc = (el.querySelector('p')?.textContent || '').trim().slice(0, 200);
    const stars = (el.querySelector('a[href$="/stargazers"], [aria-label*="star"]')?.textContent || '').trim();
    out.push({{ repo, description: desc, stars, url: href }});
  }}
  return {{ url: location.href, title: document.title, items: out }};
}})()"""

    return f"""(() => {{
  const lim = {lim};
  const out = [];
  for (const tr of document.querySelectorAll('tr.athing')) {{
    if (out.length >= lim) break;
    const a = tr.querySelector('.titleline a');
    if (!a) continue;
    const pts = (tr.nextElementSibling?.querySelector('.score')?.textContent || '').trim();
    out.push({{ title: a.textContent.trim(), points: pts, url: a.href }});
  }}
  return {{ url: location.href, title: document.title, items: out }};
}})()"""


def list_site_directory() -> dict[str, Any]:
    """Return all 12 built-in platform CLIs and detected host official CLIs."""
    external = []
    for item in EXTERNAL_CLIS:
        path = shutil.which(item["binary"])
        external.append({**item, "installed": bool(path), "path": path or ""})
    total_actions = sum(len(s["actions"]) for s in SITE_SPECS.values())
    return {
        "platforms_count": len(SITE_SPECS),
        "actions_count": total_actions,
        "builtin_sites": [
            {
                "platform": key,
                "label": spec["label"],
                "actions": list(spec["actions"]),
                "examples": list(spec["examples"]),
            }
            for key, spec in SITE_SPECS.items()
        ],
        "external_official_clis": external,
    }


def format_site_output(payload: dict[str, Any], fmt: str = "json") -> str:
    """Render a site CLI result or directory as `json`, `md`, or `table`."""
    mode = (fmt or "json").strip().lower()
    if mode == "json":
        return json.dumps(payload, ensure_ascii=False, indent=2)

    # Directory formatting
    if "builtin_sites" in payload:
        rows = payload["builtin_sites"]
        lines = [
            f"# Moltskin Platform CLI Hub ({payload.get('platforms_count', len(rows))} Platforms · {payload.get('actions_count', 0)} Actions)",
            "",
            "| Platform | Actions | Example |",
            "| :--- | :--- | :--- |",
        ]
        for s in rows:
            ex = (s.get("examples") or [""])[0]
            lines.append(f"| **{s['label']}** (`{s['platform']}`) | `{', '.join(s['actions'])}` | `{ex}` |")
        ext = payload.get("external_official_clis") or []
        if ext:
            lines += ["", "### External Official CLIs Detected"]
            for e in ext:
                st = "installed" if e.get("installed") else "not installed"
                lines.append(f"- **{e['name']}** ({e['platform']}): {st}")
        return "\n".join(lines)

    header = f"[{payload.get('platform', '')} {payload.get('action', '')}]"
    if payload.get("query"):
        header += f" {payload['query']}"
    if payload.get("elapsed_ms") is not None:
        header += f" ({payload['elapsed_ms']}ms · {payload.get('mode', '')})"

    # Compact terminal table (also prints profile_meta header if present)
    pm = payload.get("profile_meta")
    meta_lines: list[str] = []
    if isinstance(pm, dict) and pm:
        nm = pm.get("name") or ""
        stats_raw = pm.get("stats")
        if isinstance(stats_raw, list) and stats_raw:
            stat_str = " · ".join(str(x) for x in stats_raw)
        else:
            stat_str = " · ".join(f"{k}: {pm[k]}" for k in ("followers", "following", "likes", "videos") if pm.get(k) not in ("", None, 0))
        if nm or stat_str:
            meta_lines.append(f"Creator: {nm}" + (f" ({stat_str})" if stat_str else ""))
        if pm.get("bio"):
            meta_lines.append(f"Bio: {str(pm['bio'])[:140]}")

    items = payload.get("items")
    if isinstance(items, list) and items:
        cols = [k for k in ("title", "repo", "author", "price", "views", "points", "stars", "likes", "duration", "meta", "url") if any(k in it and it[k] not in ("", None) for it in items)]
        if not cols:
            cols = list(items[0].keys())[:5]
        if mode == "md":
            lines = [f"### {header}", *meta_lines, "", "| # | " + " | ".join(cols) + " |", "| ---: | " + " | ".join([":---"] * len(cols)) + " |"]
            for idx, it in enumerate(items, 1):
                vals = [str(it.get(c, "")).replace("|", "\\|").replace("\n", " ")[:90] for c in cols]
                lines.append(f"| {idx} | " + " | ".join(vals) + " |")
            return "\n".join(lines)
        lines = [header, *meta_lines, "-" * min(96, max(40, len(header) + 8))]
        for idx, it in enumerate(items, 1):
            primary = str(it.get("title") or it.get("repo") or it.get("text") or "").replace("\n", " ")[:76]
            extras = [str(it.get(k)) for k in ("author", "price", "views", "points", "stars", "duration", "meta") if it.get(k) not in ("", None)]
            lines.append(f"{idx:>2}. {primary}")
            if extras:
                lines.append(f"    {' · '.join(extras)}")
            if it.get("url"):
                lines.append(f"    {it['url']}")
        return "\n".join(lines)
    if meta_lines:
        return "\n".join([header, "-" * min(96, max(40, len(header) + 8)), *meta_lines])

    return f"{header}\n" + json.dumps(payload, ensure_ascii=False, indent=2)


def _resolve_profile_choice(
    session: Any,
    platform: str,
    spec: dict[str, Any],
    explicit_profile: str = "",
) -> tuple[str, dict[str, Any] | None]:
    """Resolve the target profile name and its existing metadata (if any)."""
    chosen = (explicit_profile or "").strip()
    existing: list[dict[str, Any]] = []
    if hasattr(session, "list_profiles"):
        try:
            existing = list(session.list_profiles() or [])
        except Exception:
            existing = []
    by_name = {str(x.get("name") or ""): x for x in existing if isinstance(x, dict)}
    by_id = {str(x.get("id") or ""): x for x in existing if isinstance(x, dict)}

    if chosen:
        return chosen, by_name.get(chosen) or by_id.get(chosen)

    if spec["default_profile"] in by_name:
        return spec["default_profile"], by_name[spec["default_profile"]]

    for x in existing:
        if not isinstance(x, dict):
            continue
        nm = str(x.get("name") or "").lower()
        if platform == "amazon" and ("店" in nm or "store" in nm):
            continue
        if platform in nm or spec["label"].split()[0].lower() in nm:
            return str(x["name"]), x

    return f"cli-{platform}", None


def _profile_has_proxy(profile_meta: dict[str, Any] | None) -> bool:
    if not isinstance(profile_meta, dict):
        return False
    return bool(
        profile_meta.get("proxy_id")
        or profile_meta.get("proxy")
        or profile_meta.get("proxy_server")
    )


def _norm_url_cmp(url: str) -> str:
    return (url or "").strip().rstrip("/")


def _is_stale_navigation(cur_url: str, previous_url: str, target_url: str) -> bool:
    """Return True if the page is still on blank or the previous tab URL before commit."""
    cur = _norm_url_cmp(cur_url)
    if cur in ("", "about:blank", "chrome://newtab", "chrome://new-tab-page"):
        return True
    prev = _norm_url_cmp(previous_url)
    tgt = _norm_url_cmp(target_url)
    if prev and prev != tgt and cur == prev:
        return True
    return False


# ---------------------------------------------------------------------------
# Tier 1B: Allowlisted Isolated-World Window Fetch (100-350ms, respects
# profile proxy + Chromium TLS + cookies, zero main-world / signing bypass)
# ---------------------------------------------------------------------------

_WINDOW_FETCH_ALLOWED_HOSTS: frozenset[str] = frozenset({
    "hn.algolia.com",
    "api.bilibili.com",
    "api.github.com",
    "www.reddit.com",
})
_WINDOW_FETCH_MIN_INTERVAL_SEC: float = 0.8
_WINDOW_FETCH_COOLDOWN_SEC: float = 120.0
_WINDOW_FETCH_JSON_ONLY: frozenset[tuple[str, str]] = frozenset(
    ("reddit", a) for a in (
        "rising", "controversial", "comments", "user_posts", "user_comments", "user_about",
        "subreddit_info", "subreddit_rules", "search_subreddits", "search_users", "search_comments",
        "trending", "domain", "new", "top",
    )
)
_window_fetch_last_at: dict[str, float] = {}
_window_fetch_cooldown_until: dict[str, float] = {}


def _reddit_sub(q: str) -> str:
    return re.sub(r"^/?r/", "", (q or "").strip()).strip("/")


def _reddit_user(q: str) -> str:
    u = re.sub(r"^https?://(www\.)?reddit\.com", "", (q or "").strip())
    return re.sub(r"^/?(u|user)/", "", u).strip("/").split("/")[0]


def _reddit_post_id(q: str) -> str:
    m = re.search(r"/comments/([a-z0-9]+)", q or "", re.I)
    return m.group(1) if m else re.sub(r"[^a-z0-9]", "", (q or "").lower())[:12]


def _build_reddit_json_url(action: str, q: str, lim: int) -> str | None:
    """Hardcoded public Reddit ``.json`` endpoints (unsigned, same-site, read-only)."""
    base = "https://www.reddit.com"
    tail = f"limit={lim}&raw_json=1"
    sub = _reddit_sub(q)
    if action == "popular":
        return f"{base}/r/popular/hot.json?{tail}"
    if action in ("hot", "new", "top", "rising", "controversial") and action != "hot":
        path = f"/r/{quote_plus(sub)}" if sub else ""
        extra = "&t=week" if action in ("top", "controversial") else ""
        return f"{base}{path}/{action}.json?{tail}{extra}"
    if action == "comments" and _reddit_post_id(q):
        return f"{base}/comments/{_reddit_post_id(q)}.json?limit={lim}&raw_json=1&depth=1"
    if action in ("user_posts", "user_comments", "user_about") and _reddit_user(q):
        u = quote_plus(_reddit_user(q))
        leaf = {"user_posts": "submitted.json?" + tail, "user_comments": "comments.json?" + tail, "user_about": "about.json?raw_json=1"}[action]
        return f"{base}/user/{u}/{leaf}"
    if action == "subreddit_info" and sub:
        return f"{base}/r/{quote_plus(sub)}/about.json?raw_json=1"
    if action == "subreddit_rules" and sub:
        return f"{base}/r/{quote_plus(sub)}/about/rules.json?raw_json=1"
    if action == "search_subreddits" and q:
        return f"{base}/subreddits/search.json?q={quote_plus(q)}&{tail}"
    if action == "search_users" and q:
        return f"{base}/users/search.json?q={quote_plus(q)}&{tail}"
    if action == "search_comments" and q:
        return f"{base}/search.json?q={quote_plus(q)}&type=comment&{tail}"
    if action == "trending":
        return f"{base}/api/trending_searches_v1.json?raw_json=1"
    if action == "domain" and q:
        return f"{base}/domain/{quote_plus(q.strip('/'))}/.json?{tail}"
    return None


def _build_window_fetch_spec(
    platform: str,
    action: str,
    query: str,
    limit: int,
) -> dict[str, Any] | None:
    """Return hardcoded unsigned public JSON spec for isolated-world fetch, or None."""
    lim = max(1, min(30, int(limit or 8)))
    q = (query or "").strip()

    if platform == "hn" and action in ("top", "search"):
        api_url = (
            f"https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage={lim}"
            if action == "top"
            else f"https://hn.algolia.com/api/v1/search?query={quote_plus(q)}&tags=story&hitsPerPage={lim}"
        )
        return {"origin": "https://news.ycombinator.com/", "urls": [api_url], "credentials": "omit"}

    if platform == "bilibili" and action == "hot":
        return {
            "origin": "https://www.bilibili.com/",
            "urls": [f"https://api.bilibili.com/x/web-interface/popular?ps={lim}&pn=1"],
            "credentials": "include",
        }

    if platform == "bilibili" and action == "video":
        bvid = _extract_bvid(q)
        if bvid.startswith("BV"):
            return {
                "origin": "https://www.bilibili.com/",
                "urls": [f"https://api.bilibili.com/x/web-interface/view?bvid={quote_plus(bvid)}"],
                "credentials": "include",
            }

    if platform == "bilibili" and action == "user":
        m = re.search(r"(\d{3,})", q)
        if m:
            uid = m.group(1)
            return {
                "origin": "https://www.bilibili.com/",
                "urls": [
                    f"https://api.bilibili.com/x/web-interface/card?mid={uid}",
                    f"https://api.bilibili.com/x/relation/stat?vmid={uid}",
                ],
                "credentials": "include",
            }

    if platform == "github" and action == "search" and q:
        return {
            "origin": "https://github.com/",
            "urls": [f"https://api.github.com/search/repositories?q={quote_plus(q)}&sort=stars&per_page={lim}"],
            "credentials": "omit",
        }

    if platform == "github" and action == "repo" and q:
        slug = re.sub(r"^https?://github\.com/", "", q).strip("/")
        parts = slug.split("/")
        if len(parts) >= 2:
            return {
                "origin": "https://github.com/",
                "urls": [f"https://api.github.com/repos/{parts[0]}/{parts[1]}"],
                "credentials": "omit",
            }

    if platform == "reddit" and action == "hot":
        sub = re.sub(r"^/?r/", "", q).strip("/") or "popular"
        return {
            "origin": "https://www.reddit.com/",
            "urls": [f"https://www.reddit.com/r/{quote_plus(sub)}/hot.json?limit={lim}&raw_json=1"],
            "credentials": "include",
        }

    if platform == "reddit" and action == "search" and q:
        return {
            "origin": "https://www.reddit.com/",
            "urls": [f"https://www.reddit.com/search.json?q={quote_plus(q)}&limit={lim}&sort=relevance&raw_json=1"],
            "credentials": "include",
        }

    if platform == "reddit":
        spec = _build_reddit_json_url(action, q, lim)
        if spec:
            return {"origin": "https://www.reddit.com/", "urls": [spec], "credentials": "include"}

    return None


def _is_allowed_window_fetch_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return parsed.scheme == "https" and (parsed.hostname or "").lower() in _WINDOW_FETCH_ALLOWED_HOSTS
    except Exception:
        return False


def _parse_reddit_json(action: str, data: Any, lim: int) -> dict[str, Any] | None:
    def children(d: Any) -> list[dict[str, Any]]:
        raw = ((d or {}).get("data") or {}).get("children") or [] if isinstance(d, dict) else []
        return [c.get("data") for c in raw if isinstance(c, dict) and isinstance(c.get("data"), dict)]

    def post_item(d: dict[str, Any]) -> dict[str, Any]:
        pl = str(d.get("permalink") or "")
        return {
            "title": str(d.get("title") or ""), "author": str(d.get("author") or ""),
            "subreddit": str(d.get("subreddit_name_prefixed") or ""), "points": d.get("score") or 0,
            "comments": d.get("num_comments") or 0,
            "url": f"https://www.reddit.com{pl}" if pl.startswith("/") else str(d.get("url") or ""),
        }

    if action in ("popular", "new", "top", "rising", "controversial", "user_posts", "domain"):
        items = [post_item(d) for d in children(data) if d.get("title")][:lim]
        return {"items": items} if items else None
    if action in ("user_comments", "search_comments"):
        items = []
        for d in children(data)[:lim]:
            pl = str(d.get("permalink") or "")
            items.append({
                "author": str(d.get("author") or ""), "text": str(d.get("body") or "")[:300],
                "subreddit": str(d.get("subreddit_name_prefixed") or ""), "points": d.get("score") or 0,
                "title": str(d.get("link_title") or ""),
                "url": f"https://www.reddit.com{pl}" if pl.startswith("/") else "",
            })
        return {"items": items} if items else None
    if action == "comments":
        if not isinstance(data, list) or len(data) < 2:
            return None
        head = children(data[0])
        items = [
            {"author": str(d.get("author") or ""), "text": str(d.get("body") or "")[:300],
             "points": d.get("score") or 0,
             "url": f"https://www.reddit.com{d.get('permalink')}" if str(d.get("permalink") or "").startswith("/") else ""}
            for d in children(data[1]) if d.get("body")
        ][:lim]
        out: dict[str, Any] = {"items": items}
        if head:
            out["video"] = {
                "title": str(head[0].get("title") or ""), "author": str(head[0].get("author") or ""),
                "subreddit": str(head[0].get("subreddit_name_prefixed") or ""),
                "points": head[0].get("score") or 0, "comments": head[0].get("num_comments") or 0,
                "text": str(head[0].get("selftext") or "")[:400],
            }
        return out if items or head else None
    if action == "user_about":
        d = (data.get("data") or {}) if isinstance(data, dict) else {}
        if not d.get("name"):
            return None
        return {"profile_meta": {
            "name": str(d.get("name") or ""), "followers": d.get("link_karma") or 0,
            "likes": d.get("comment_karma") or 0, "bio": str((d.get("subreddit") or {}).get("public_description") or "")[:240],
            "created_utc": d.get("created_utc") or 0,
        }}
    if action == "subreddit_info":
        d = (data.get("data") or {}) if isinstance(data, dict) else {}
        if not d.get("display_name"):
            return None
        return {"profile_meta": {
            "name": str(d.get("display_name_prefixed") or ""), "followers": d.get("subscribers") or 0,
            "active_users": d.get("active_user_count") or 0, "bio": str(d.get("public_description") or "")[:240],
            "created_utc": d.get("created_utc") or 0,
        }}
    if action == "subreddit_rules":
        rules = data.get("rules") if isinstance(data, dict) else None
        if not rules:
            return None
        return {"items": [
            {"title": str(r.get("short_name") or ""), "text": str(r.get("description") or "")[:300], "url": ""}
            for r in rules[:lim]
        ]}
    if action == "search_subreddits":
        items = [
            {"title": str(d.get("display_name_prefixed") or ""), "points": d.get("subscribers") or 0,
             "text": str(d.get("public_description") or "")[:200],
             "url": f"https://www.reddit.com{d.get('url')}" if str(d.get("url") or "").startswith("/") else ""}
            for d in children(data)[:lim]
        ]
        return {"items": items} if items else None
    if action == "search_users":
        items = [
            {"title": str(d.get("name") or ""), "points": d.get("link_karma") or 0,
             "url": f"https://www.reddit.com/user/{d.get('name')}/"}
            for d in children(data)[:lim] if d.get("name")
        ]
        return {"items": items} if items else None
    if action == "trending":
        raw = data.get("trending_searches") if isinstance(data, dict) else None
        if not raw:
            return None
        return {"items": [
            {"title": str(t.get("display_string") or t.get("query_string") or ""),
             "url": f"https://www.reddit.com/search/?q={quote_plus(str(t.get('query_string') or ''))}"}
            for t in raw[:lim]
        ]}
    return None


def _parse_window_fetch_responses(
    platform: str,
    action: str,
    payloads: list[Any],
    limit: int,
) -> dict[str, Any] | None:
    lim = max(1, min(30, int(limit or 8)))
    if not payloads or not isinstance(payloads[0], (dict, list)):
        return None
    data = payloads[0]
    if platform == "reddit" and action not in ("comments",) and not isinstance(data, dict):
        return None
    if platform != "reddit" and not isinstance(data, dict):
        return None
    if platform == "reddit" and action != "hot" and action != "search":
        return _parse_reddit_json(action, data, lim)

    if platform == "hn" and action in ("top", "search"):
        hits = data.get("hits") or []
        if not hits:
            return None
        items = [
            {
                "title": h.get("title") or "",
                "author": h.get("author") or "",
                "points": h.get("points") or 0,
                "comments": h.get("num_comments") or 0,
                "url": h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID', '')}",
            }
            for h in hits[:lim]
        ]
        return {"items": items}

    if platform == "bilibili" and action == "hot":
        raw_list = (data.get("data") or {}).get("list") or []
        if not raw_list:
            return None
        items = [
            {
                "title": v.get("title") or "",
                "author": (v.get("owner") or {}).get("name") or "",
                "bvid": v.get("bvid") or "",
                "views": (v.get("stat") or {}).get("view") or 0,
                "likes": (v.get("stat") or {}).get("like") or 0,
                "url": f"https://www.bilibili.com/video/{v.get('bvid', '')}",
            }
            for v in raw_list[:lim]
        ]
        return {"items": items}

    if platform == "bilibili" and action == "video":
        d = data.get("data")
        if not isinstance(d, dict) or not d.get("bvid"):
            return None
        st = d.get("stat") or {}
        return {
            "video": {
                "bvid": d.get("bvid") or "",
                "title": d.get("title") or "",
                "author": (d.get("owner") or {}).get("name") or "",
                "views": st.get("view") or 0,
                "likes": st.get("like") or 0,
                "coins": st.get("coin") or 0,
                "favorites": st.get("favorite") or 0,
                "comments": st.get("reply") or 0,
                "desc": (d.get("desc") or "")[:400],
                "url": f"https://www.bilibili.com/video/{d.get('bvid', '')}",
            }
        }

    if platform == "bilibili" and action == "user":
        card = (data.get("data") or {}).get("card") or {}
        rel = (payloads[1].get("data") or {}) if len(payloads) > 1 and isinstance(payloads[1], dict) else {}
        if not card and not rel:
            return None
        return {
            "profile_meta": {
                "name": card.get("name") or "",
                "followers": rel.get("follower") or card.get("fans") or 0,
                "following": rel.get("following") or card.get("attention") or 0,
                "videos": (data.get("data") or {}).get("archive_count") or 0,
                "likes": (data.get("data") or {}).get("like_num") or 0,
                "bio": (card.get("sign") or "")[:240],
            }
        }

    if platform == "github" and action == "search":
        raw = data.get("items") or []
        if not raw:
            return None
        items = [
            {
                "repo": r.get("full_name") or "",
                "stars": r.get("stargazers_count") or 0,
                "language": r.get("language") or "",
                "description": (r.get("description") or "")[:180],
                "url": r.get("html_url") or "",
            }
            for r in raw[:lim]
        ]
        return {"items": items}

    if platform == "github" and action == "repo":
        if not data.get("full_name"):
            return None
        return {
            "items": [
                {
                    "repo": data.get("full_name") or "",
                    "stars": data.get("stargazers_count") or 0,
                    "forks": data.get("forks_count") or 0,
                    "language": data.get("language") or "",
                    "description": (data.get("description") or "")[:240],
                    "url": data.get("html_url") or "",
                }
            ]
        }

    if platform == "reddit" and action in ("hot", "search"):
        children = (data.get("data") or {}).get("children") or []
        if not children:
            return None
        items = []
        for ch in children[:lim]:
            post = ch.get("data") if isinstance(ch, dict) else None
            if not isinstance(post, dict) or not post.get("title"):
                continue
            permalink = str(post.get("permalink") or "")
            items.append({
                "title": str(post.get("title") or ""),
                "author": str(post.get("author") or ""),
                "subreddit": str(post.get("subreddit_name_prefixed") or ""),
                "points": post.get("score") or 0,
                "comments": post.get("num_comments") or 0,
                "url": f"https://www.reddit.com{permalink}" if permalink.startswith("/") else str(post.get("url") or ""),
            })
        return {"items": items} if items else None

    return None


def _try_window_fetch_path(
    session: Any,
    platform: str,
    action: str,
    query: str,
    limit: int,
    *,
    profile_info: dict[str, Any],
    chosen_profile: str,
    target_url: str,
    t0: float,
) -> dict[str, Any] | None:
    """Execute allowlisted unsigned JSON fetch inside isolated world with rate-limit & circuit breaker."""
    spec = _build_window_fetch_spec(platform, action, query, limit)
    if spec is None or not hasattr(session, "js"):
        return None
    urls = [u for u in spec["urls"] if _is_allowed_window_fetch_url(u)]
    if len(urls) != len(spec["urls"]):
        return None

    breaker_key = f"{platform}:{profile_info.get('id') or chosen_profile}"
    now = time.monotonic()
    cooldown_left = _window_fetch_cooldown_until.get(breaker_key, 0.0) - now
    if cooldown_left > 0:
        if (platform, action) in _WINDOW_FETCH_JSON_ONLY:
            # No meaningful DOM fallback exists: fail fast instead of burning wait_seconds.
            return {
                "platform": platform, "action": action, "query": query, "mode": "window_fetch",
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "profile": profile_info.get("name") or chosen_profile,
                "profile_id": profile_info.get("id") or "", "url": target_url,
                "count": 0, "items": [], "login_required": True,
                "hint": f"该窗口刚被平台限流，熔断冷却中（剩余约 {int(cooldown_left)}s），已跳过请求。请稍后重试，或在可见窗口手动验证。",
            }
        return None

    last_at = _window_fetch_last_at.get(breaker_key, 0.0)
    gap = now - last_at
    if last_at > 0 and gap < _WINDOW_FETCH_MIN_INTERVAL_SEC:
        time.sleep(_WINDOW_FETCH_MIN_INTERVAL_SEC - gap)
    _window_fetch_last_at[breaker_key] = time.monotonic()

    # Only navigate to seed origin when credentials='include' and no tab on that host is open yet.
    creds = str(spec.get("credentials") or "omit")
    if creds == "include" and hasattr(session, "open_or_reuse_tab"):
        try:
            need_seed = True
            if hasattr(session, "client") and hasattr(session.client, "list_pages") and getattr(session, "active_profile_id", ""):
                seed_host = (urlparse(spec["origin"]).hostname or "").replace("www.", "")
                for t in session.client.list_pages(session.active_profile_id):
                    if seed_host and seed_host in str(t.get("url") or ""):
                        session.active_target_id = str(t.get("target_id") or t.get("id") or "")
                        need_seed = False
                        break
            if need_seed:
                session.open_or_reuse_tab(spec["origin"], wait=False)
        except Exception:
            pass

    fetch_js = f"""
    (async () => {{
      const urls = {json.dumps(urls)};
      const out = [];
      for (const u of urls) {{
        const r = await fetch(u, {{ credentials: {json.dumps(creds)}, headers: {{ "Accept": "application/json" }} }});
        if (r.status === 429 || r.status === 401 || r.status === 403) {{
          return {{ blocked_status: r.status, url: u }};
        }}
        if (!r.ok) return {{ error_status: r.status, url: u }};
        out.push(await r.json());
      }}
      return {{ ok: true, payloads: out }};
    }})()
    """
    try:
        res = session.js(fetch_js, isolated=True, await_promise=True)
        payload = res.get("result") if isinstance(res, dict) and isinstance(res.get("result"), dict) else res
    except Exception:
        return None

    if not isinstance(payload, dict):
        return None
    if payload.get("blocked_status") in (401, 403, 429):
        _window_fetch_cooldown_until[breaker_key] = time.monotonic() + _WINDOW_FETCH_COOLDOWN_SEC
        return {
            "platform": platform,
            "action": action,
            "query": query,
            "mode": "window_fetch",
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
            "profile": profile_info.get("name") or chosen_profile,
            "profile_id": profile_info.get("id") or "",
            "url": target_url,
            "count": 0,
            "items": [],
            "login_required": True,
            "hint": f"触发平台限流或访问校验（HTTP {payload['blocked_status']}），已自动冷却熔断 {_WINDOW_FETCH_COOLDOWN_SEC:.0f}s，请在可见指纹窗口手动验证。",
        }
    if not payload.get("ok"):
        return None

    parsed = _parse_window_fetch_responses(platform, action, payload.get("payloads") or [], limit)
    if parsed is None:
        return None

    result: dict[str, Any] = {
        "platform": platform,
        "action": action,
        "query": query,
        "mode": "window_fetch",
        "elapsed_ms": int((time.monotonic() - t0) * 1000),
        "profile": profile_info.get("name") or chosen_profile,
        "profile_id": profile_info.get("id") or "",
        "url": target_url,
    }
    for k in ("profile_meta", "video", "note"):
        if k in parsed:
            result[k] = parsed[k]
    if "items" in parsed:
        result["count"] = len(parsed["items"])
        result["items"] = parsed["items"]
    return result


# ---------------------------------------------------------------------------
# Tier 2A: Passive CDP Network JSON Interception (zero signature cracking,
# observes responses already fetched by Chromium, falls back to DOM cleanly)
# ---------------------------------------------------------------------------

NETWORK_JSON_RULES: dict[tuple[str, str], dict[str, Any]] = {
    # Note: SSR-initial-load search pages (e.g. bilibili/youtube search) embed page-1 results in HTML
    # and do not fire XHR on initial load, so they stay on fast isolated-world DOM extraction.
    ("bilibili", "comments"): {"patterns": ("/x/v2/reply/wbi/main", "/x/v2/reply/main"), "min_captures": 1},
    ("douyin", "profile"): {"patterns": ("/aweme/v1/web/user/profile/other", "/aweme/v1/web/aweme/post"), "min_captures": 2, "settle_seconds": 0.6},
    ("douyin", "search"): {"patterns": ("/aweme/v1/web/general/search", "/aweme/v1/web/search/item"), "min_captures": 1},
    ("douyin", "video"): {"patterns": ("/aweme/v1/web/aweme/detail",), "min_captures": 1},
    ("douyin", "hot"): {"patterns": ("/aweme/v1/web/hot/search/list",), "min_captures": 1},
    ("xhs", "search"): {"patterns": ("/api/sns/web/v1/search/notes",), "min_captures": 1},
    ("xhs", "explore"): {"patterns": ("/api/sns/web/v1/homefeed",), "min_captures": 1},
    ("xhs", "user"): {"patterns": ("/api/sns/web/v1/user_posted",), "min_captures": 1},
    ("xhs", "note"): {"patterns": ("/api/sns/web/v1/feed",), "min_captures": 1},
    ("tiktok", "profile"): {"patterns": ("/api/post/item_list", "/api/user/detail"), "min_captures": 2, "settle_seconds": 0.6},
    ("tiktok", "search"): {"patterns": ("/api/search/general/full", "/api/search/item/full"), "min_captures": 1},
    ("tiktok", "feed"): {"patterns": ("/api/recommend/item_list",), "min_captures": 1},
    ("tiktok", "video"): {"patterns": ("/api/item/detail",), "min_captures": 1},
    ("x", "search"): {"patterns": ("/i/api/graphql/", "SearchTimeline"), "min_captures": 1},
    ("x", "profile"): {"patterns": ("/i/api/graphql/", "UserTweets", "UserByScreenName"), "min_captures": 2, "settle_seconds": 0.5},
    ("x", "home"): {"patterns": ("/i/api/graphql/", "HomeTimeline"), "min_captures": 1},
    ("x", "thread"): {"patterns": ("/i/api/graphql/", "TweetDetail"), "min_captures": 1},
    ("youtube", "comments"): {"patterns": ("/youtubei/v1/next",), "min_captures": 1},
}


def _strip_html_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", "", str(text or "")).strip()


def _parse_network_json(
    platform: str,
    action: str,
    captures: list[dict[str, Any]],
    *,
    limit: int = 8,
) -> dict[str, Any] | None:
    """Extract rich structured items/profile/video/note from passively captured JSON responses."""
    if not captures:
        return None
    lim = max(1, min(30, int(limit or 8)))
    items: list[dict[str, Any]] = []
    profile_meta: dict[str, Any] = {}
    detail_video: dict[str, Any] = {}
    detail_note: dict[str, Any] = {}

    if platform == "bilibili" and action == "search":
        for cap in captures:
            rows = (cap.get("data") or {}).get("data", {}).get("result") or []
            for r in rows:
                if not isinstance(r, dict):
                    continue
                bvid = str(r.get("bvid") or "")
                title = _strip_html_tags(r.get("title") or "")
                if not title:
                    continue
                items.append({
                    "title": title,
                    "author": str(r.get("author") or ""),
                    "bvid": bvid,
                    "play": r.get("play"),
                    "danmaku": r.get("video_review"),
                    "likes": r.get("like"),
                    "duration": str(r.get("duration") or ""),
                    "url": f"https://www.bilibili.com/video/{bvid}" if bvid else str(r.get("arcurl") or ""),
                })
                if len(items) >= lim:
                    break

    elif platform == "bilibili" and action == "comments":
        for cap in captures:
            replies = (cap.get("data") or {}).get("data", {}).get("replies") or []
            for r in replies:
                if not isinstance(r, dict):
                    continue
                text = str((r.get("content") or {}).get("message") or "").strip()
                if not text:
                    continue
                items.append({
                    "author": str((r.get("member") or {}).get("uname") or ""),
                    "text": text,
                    "likes": r.get("like", 0),
                    "comments": r.get("rcount", 0),
                })
                if len(items) >= lim:
                    break

    elif platform == "douyin":
        for cap in captures:
            data = cap.get("data") or {}
            if not isinstance(data, dict):
                continue
            if action == "profile":
                user = data.get("user")
                if isinstance(user, dict) and user.get("nickname"):
                    profile_meta = {
                        "name": str(user.get("nickname") or ""),
                        "handle": str(user.get("unique_id") or user.get("short_id") or ""),
                        "followers": user.get("follower_count") or user.get("mplatform_followers_count"),
                        "following": user.get("following_count"),
                        "likes": user.get("total_favorited"),
                        "videos": user.get("aweme_count"),
                        "bio": str(user.get("signature") or "").strip(),
                    }
                for aw in data.get("aweme_list") or []:
                    if not isinstance(aw, dict):
                        continue
                    aid = str(aw.get("aweme_id") or "")
                    stats = aw.get("statistics") or {}
                    items.append({
                        "title": str(aw.get("desc") or "").strip() or f"视频 {aid}",
                        "author": str((aw.get("author") or {}).get("nickname") or profile_meta.get("name") or ""),
                        "likes": stats.get("digg_count"),
                        "comments": stats.get("comment_count"),
                        "views": stats.get("play_count"),
                        "url": f"https://www.douyin.com/video/{aid}" if aid else "",
                    })
                    if len(items) >= lim:
                        break
            elif action == "search":
                raw_list = data.get("data") or data.get("aweme_list") or []
                for entry in raw_list:
                    aw = (entry.get("aweme_info") if isinstance(entry, dict) else None) or entry
                    if not isinstance(aw, dict) or not aw.get("aweme_id"):
                        continue
                    aid = str(aw.get("aweme_id"))
                    stats = aw.get("statistics") or {}
                    items.append({
                        "title": str(aw.get("desc") or "").strip() or f"视频 {aid}",
                        "author": str((aw.get("author") or {}).get("nickname") or ""),
                        "likes": stats.get("digg_count"),
                        "comments": stats.get("comment_count"),
                        "url": f"https://www.douyin.com/video/{aid}",
                    })
                    if len(items) >= lim:
                        break
            elif action == "video":
                aw = data.get("aweme_detail")
                if isinstance(aw, dict):
                    aid = str(aw.get("aweme_id") or "")
                    stats = aw.get("statistics") or {}
                    detail_video = {
                        "aweme_id": aid,
                        "title": str(aw.get("desc") or "").strip(),
                        "author": str((aw.get("author") or {}).get("nickname") or ""),
                        "likes": stats.get("digg_count"),
                        "comments": stats.get("comment_count"),
                        "shares": stats.get("share_count"),
                        "collects": stats.get("collect_count"),
                        "url": f"https://www.douyin.com/video/{aid}" if aid else "",
                    }
            elif action == "hot":
                words = (data.get("data") or {}).get("word_list") or data.get("word_list") or []
                for w in words:
                    if not isinstance(w, dict) or not w.get("word"):
                        continue
                    word = str(w["word"])
                    items.append({
                        "title": word,
                        "points": w.get("hot_value"),
                        "url": f"https://www.douyin.com/search/{quote_plus(word)}",
                    })
                    if len(items) >= lim:
                        break

    elif platform == "xhs":
        for cap in captures:
            d = (cap.get("data") or {}).get("data") or {}
            if not isinstance(d, dict):
                continue
            if action == "note":
                cards = d.get("items") or []
                if cards and isinstance(cards[0], dict):
                    nc = cards[0].get("note_card") or {}
                    interact = nc.get("interact_info") or {}
                    detail_note = {
                        "note_id": str(cards[0].get("id") or ""),
                        "title": str(nc.get("title") or ""),
                        "desc": str(nc.get("desc") or ""),
                        "author": str((nc.get("user") or {}).get("nickname") or ""),
                        "likes": interact.get("liked_count"),
                        "comments": interact.get("comment_count"),
                        "collects": interact.get("collected_count"),
                    }
            else:
                raw_items = d.get("items") or d.get("notes") or []
                for it in raw_items:
                    if not isinstance(it, dict):
                        continue
                    nc = it.get("note_card") or it
                    nid = str(it.get("id") or nc.get("note_id") or "")
                    title = str(nc.get("display_title") or nc.get("title") or "").strip()
                    if not title and not nid:
                        continue
                    interact = nc.get("interact_info") or {}
                    items.append({
                        "title": title or f"笔记 {nid}",
                        "author": str((nc.get("user") or {}).get("nickname") or ""),
                        "likes": interact.get("liked_count"),
                        "url": f"https://www.xiaohongshu.com/explore/{nid}" if nid else "",
                    })
                    if len(items) >= lim:
                        break

    elif platform == "tiktok":
        for cap in captures:
            data = cap.get("data") or {}
            if not isinstance(data, dict):
                continue
            if action == "profile":
                ui = data.get("userInfo") or {}
                if isinstance(ui, dict) and ui.get("user"):
                    u = ui.get("user") or {}
                    st = ui.get("stats") or {}
                    profile_meta = {
                        "name": str(u.get("nickname") or ""),
                        "handle": f"@{u.get('uniqueId')}" if u.get("uniqueId") else "",
                        "followers": st.get("followerCount"),
                        "following": st.get("followingCount"),
                        "likes": st.get("heartCount"),
                        "videos": st.get("videoCount"),
                        "bio": str(u.get("signature") or "").strip(),
                    }
            if action == "video":
                it = (data.get("itemInfo") or {}).get("itemStruct")
                if isinstance(it, dict):
                    st = it.get("stats") or {}
                    author = (it.get("author") or {}).get("uniqueId") or ""
                    vid = str(it.get("id") or "")
                    detail_video = {
                        "id": vid,
                        "title": str(it.get("desc") or "").strip(),
                        "author": f"@{author}" if author else "",
                        "views": st.get("playCount"),
                        "likes": st.get("diggCount"),
                        "comments": st.get("commentCount"),
                        "shares": st.get("shareCount"),
                        "url": f"https://www.tiktok.com/@{author}/video/{vid}" if author and vid else "",
                    }
            else:
                raw_list = data.get("itemList") or data.get("item_list") or []
                if not raw_list and isinstance(data.get("data"), list):
                    raw_list = [x.get("item") for x in data["data"] if isinstance(x, dict) and isinstance(x.get("item"), dict)]
                for it in raw_list:
                    if not isinstance(it, dict) or not it.get("id"):
                        continue
                    vid = str(it["id"])
                    author = str((it.get("author") or {}).get("uniqueId") or "")
                    st = it.get("stats") or {}
                    items.append({
                        "title": str(it.get("desc") or "").strip() or f"TikTok {vid}",
                        "author": f"@{author}" if author else "",
                        "views": st.get("playCount"),
                        "likes": st.get("diggCount"),
                        "comments": st.get("commentCount"),
                        "url": f"https://www.tiktok.com/@{author}/video/{vid}" if author else "",
                    })
                    if len(items) >= lim:
                        break

    elif platform == "x":
        def _walk_tweets(obj: Any) -> None:
            if len(items) >= lim:
                return
            if isinstance(obj, dict):
                legacy = obj.get("legacy")
                if isinstance(legacy, dict) and legacy.get("full_text") and legacy.get("id_str"):
                    tid = str(legacy["id_str"])
                    core_u = ((obj.get("core") or {}).get("user_results") or {}).get("result") or {}
                    u_leg = core_u.get("legacy") or {}
                    screen = str(u_leg.get("screen_name") or "")
                    items.append({
                        "author": f"@{screen}" if screen else "",
                        "text": str(legacy.get("full_text") or "").strip(),
                        "likes": legacy.get("favorite_count"),
                        "comments": legacy.get("reply_count"),
                        "views": (obj.get("views") or {}).get("count"),
                        "url": f"https://x.com/{screen}/status/{tid}" if screen else f"https://x.com/i/web/status/{tid}",
                    })
                    return
                if not profile_meta and isinstance(legacy, dict) and legacy.get("screen_name") and "followers_count" in legacy:
                    profile_meta.update({
                        "name": str(legacy.get("name") or ""),
                        "handle": f"@{legacy.get('screen_name')}",
                        "followers": legacy.get("followers_count"),
                        "following": legacy.get("friends_count"),
                        "posts": legacy.get("statuses_count"),
                        "bio": str(legacy.get("description") or "").strip(),
                    })
                for v in obj.values():
                    _walk_tweets(v)
            elif isinstance(obj, list):
                for el in obj:
                    _walk_tweets(el)

        for cap in captures:
            _walk_tweets(cap.get("data"))

    elif platform == "youtube":
        def _walk_yt(obj: Any) -> None:
            if len(items) >= lim:
                return
            if isinstance(obj, dict):
                vr = obj.get("videoRenderer")
                if isinstance(vr, dict) and vr.get("videoId"):
                    vid = str(vr["videoId"])
                    runs = (vr.get("title") or {}).get("runs") or []
                    title = "".join(str(r.get("text") or "") for r in runs).strip()
                    author_runs = (vr.get("ownerText") or {}).get("runs") or []
                    author = "".join(str(r.get("text") or "") for r in author_runs).strip()
                    views = str((vr.get("viewCountText") or {}).get("simpleText") or "")
                    dur = str((vr.get("lengthText") or {}).get("simpleText") or "")
                    if title:
                        items.append({
                            "title": title,
                            "author": author,
                            "views": views,
                            "duration": dur,
                            "url": f"https://www.youtube.com/watch?v={vid}",
                        })
                    return
                for v in obj.values():
                    _walk_yt(v)
            elif isinstance(obj, list):
                for el in obj:
                    _walk_yt(el)

        for cap in captures:
            _walk_yt(cap.get("data"))

    has_data = bool(items or (profile_meta and any(profile_meta.values())) or detail_video or detail_note)
    if not has_data:
        return None
    out: dict[str, Any] = {}
    if items:
        out["items"] = items[:lim]
    if profile_meta and any(profile_meta.values()):
        out["profile_meta"] = profile_meta
    if detail_video:
        out["video"] = detail_video
    if detail_note:
        out["note"] = detail_note
    return out


def run_site_action(
    session: Any,
    platform: str,
    action: str,
    *,
    query: str = "",
    profile: str = "",
    limit: int = 8,
    kernel: str = "",
    proxy: str = "",
    wait_seconds: float = 10.0,
) -> dict[str, Any]:
    """Execute a built-in platform CLI action (fast API, passive Network JSON, or DOM)."""
    t0 = time.monotonic()
    p = resolve_platform(platform)
    a = (action or "").strip().lower()
    if p not in SITE_SPECS:
        raise SiteQueryError("UNKNOWN_PLATFORM", f"Unknown platform '{platform}'. Available: {', '.join(SITE_SPECS)}", platform=p)
    spec = SITE_SPECS[p]
    if a not in spec["actions"]:
        raise SiteQueryError("UNSUPPORTED_ACTION", f"Unsupported action '{action}' for {p}. Available: {', '.join(spec['actions'])}", platform=p, action=a)
    requires_query = a not in NO_QUERY_ACTIONS and (p, a) not in OPTIONAL_QUERY_ACTIONS
    if requires_query and not (query or "").strip():
        raise SiteQueryError("QUERY_REQUIRED", f"'{a}' on {p} requires a target query / URL / handle.", platform=p, action=a)

    chosen_profile, matched_profile = _resolve_profile_choice(session, p, spec, profile)

    # Tier 1: Sub-second public API fast path only when no custom profile/proxy is requested
    # AND the resolved default profile does not have a proxy bound (fail-closed OPSEC).
    if not profile and not proxy and not _profile_has_proxy(matched_profile):
        fast = _try_direct_fast_path(p, a, query, limit, t0=t0)
        if fast is not None:
            return fast

    # Tier 2: Isolated browser
    #   1B: Allowlisted unsigned public JSON fetch inside isolated world (100-350ms, proxy-safe)
    #   2A: Passive CDP Network JSON capture
    #   2B: Isolated-world DOM fallback
    target_url = build_site_url(p, a, query)
    prof_info = session.use_profile(chosen_profile, create=True, kernel=kernel, proxy=proxy)

    win_fetch_res = _try_window_fetch_path(
        session,
        p,
        a,
        query,
        limit,
        profile_info=prof_info,
        chosen_profile=chosen_profile,
        target_url=target_url,
        t0=t0,
    )
    if win_fetch_res is not None:
        return win_fetch_res

    already_navigated = False
    net_rule = NETWORK_JSON_RULES.get((p, a))
    if net_rule and hasattr(session, "capture_network_json"):
        try:
            cap_res = session.capture_network_json(
                target_url,
                net_rule["patterns"],
                timeout=min(max(2.5, float(wait_seconds)), 4.5),
                min_captures=int(net_rule.get("min_captures", 1)),
                max_captures=int(net_rule.get("max_captures", 6)),
                settle_seconds=float(net_rule.get("settle_seconds", 0.35)),
            )
            already_navigated = True
            captures = cap_res.get("captures") if isinstance(cap_res, dict) else []
            parsed = _parse_network_json(p, a, captures or [], limit=limit)
            if parsed is not None:
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                result: dict[str, Any] = {
                    "platform": p,
                    "action": a,
                    "query": query,
                    "mode": "network_intercept",
                    "elapsed_ms": elapsed_ms,
                    "profile": prof_info.get("name") or chosen_profile,
                    "profile_id": prof_info.get("id") or "",
                    "url": target_url,
                    "captured_apis": [str(c.get("url") or "") for c in (captures or [])[:6]],
                }
                for k in ("profile_meta", "video", "note"):
                    if k in parsed:
                        result[k] = parsed[k]
                if "items" in parsed:
                    result["count"] = len(parsed["items"])
                    result["items"] = parsed["items"]
                return result
        except Exception:
            pass

    previous_url = ""
    if not already_navigated:
        nav_info = session.open_or_reuse_tab(target_url, wait=False)
        previous_url = str(nav_info.get("previous_url") or "") if isinstance(nav_info, dict) else ""

    extractor = _extractor_js(p, a, limit)
    deadline = time.monotonic() + max(2.0, float(wait_seconds))
    extracted: dict[str, Any] = {"url": target_url, "title": "", "items": []}
    while True:
        try:
            res = session.js(extractor, isolated=True, await_promise=True)
            if isinstance(res, dict) and isinstance(res.get("result"), dict):
                payload = res["result"]
            elif isinstance(res, dict) and isinstance(res.get("value"), dict):
                payload = res["value"]
            else:
                payload = res
            if isinstance(payload, dict):
                cur_url = str(payload.get("url") or "")
                if _is_stale_navigation(cur_url, previous_url, target_url):
                    if time.monotonic() >= deadline:
                        break
                    time.sleep(0.2)
                    continue
                extracted = payload
                done = bool(
                    extracted.get("items")
                    or extracted.get("has_transcript")
                    or extracted.get("product")
                    or extracted.get("note")
                    or extracted.get("video")
                    or extracted.get("login_required")
                    or (
                        a != "channel"
                        and extracted.get("profile_meta")
                        and any(extracted["profile_meta"].values())
                    )
                )
                if done:
                    break
        except Exception:
            pass
        if time.monotonic() >= deadline:
            break
        time.sleep(0.2)

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    result: dict[str, Any] = {
        "platform": p,
        "action": a,
        "query": query,
        "mode": "isolated_browser",
        "elapsed_ms": elapsed_ms,
        "profile": prof_info.get("name") or chosen_profile,
        "profile_id": prof_info.get("id") or "",
        "url": extracted.get("url") or target_url,
        "title": extracted.get("title") or "",
    }
    for key in ("author", "language", "has_transcript", "segment_count", "transcript_text", "segments", "product", "note", "profile_meta", "video"):
        if key in extracted and extracted[key] not in (None, ""):
            result[key] = extracted[key]
    if "items" in extracted:
        items = extracted.get("items") or []
        result["count"] = len(items)
        result["items"] = items[:limit]
    if extracted.get("login_required"):
        result["login_required"] = True
        result["hint"] = "This platform requires login or verification in the visible Moltskin window."
    return result
