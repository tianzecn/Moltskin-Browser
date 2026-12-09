"""Upper-Layer Data Scraping & Lead Discovery Workbench (`domain='scraper'`).

Key capabilities:
1. Multi-Window Pool Rotation: splits target URL queues across a pool of scraper
   browser profiles (`rotate_every_n_urls`), strictly excluding `store_guard_enabled=1`
   e-commerce store environments so scraping never touches protected shop IPs.
2. Time-Slice + Auto-Swap Memory Governance: acquires a `memory_governor` lease for
   the active scraper window, performs humanized scroll + isolated-world `cdp.snapshot`
   extraction (zero `Runtime.enable`), and immediately hibernates the window afterward
   when `swap_out_after=1`.
3. Compliance Circuit Breaker: never solves or bypasses CAPTCHAs, Turnstile, or
   verification gates. When a rate-limit (429), login wall, or verification challenge
   is detected, the window enters cooldown and the job rotates or pauses cleanly for
   manual inspection.
4. Cross-Module Bridge: 1-click export of scraped KOLs / B2B leads / pain-point threads
   into `social_signals` (`#page-social-radar`) as `high_intent` outreach opportunities,
   plus CSV / JSONL / Webhook delivery.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import Any
import urllib.parse
import urllib.request

from . import cdp, config, db, memory_governor, social_ops

SCRAPER_TEMPLATES: dict[str, dict[str, Any]] = {
    "kol_contact": {
        "key": "kol_contact",
        "label": "社媒达人主页与合作邮箱",
        "description": "提取达人账号、粉丝数、公开合作邮箱与主页简介，支持一键转去社媒跟进。",
        "default_fields": ["handle", "display_name", "platform", "followers", "email", "bio_summary"],
    },
    "b2b_lead_directory": {
        "key": "b2b_lead_directory",
        "label": "企业官网 / 黄页找联系方式",
        "description": "提取海外独立站或行业名录里的公司名、公开邮箱、电话与社媒主页链接。",
        "default_fields": ["company_name", "website", "email", "phone", "social_links", "summary"],
    },
    "ecommerce_product_reviews": {
        "key": "ecommerce_product_reviews",
        "label": "电商商品价格、评分与差评",
        "description": "提取商品标题、价格、星级评分、评价数与买家高频差评。",
        "default_fields": ["product_title", "price", "rating", "review_count", "pain_points"],
    },
    "social_pain_points": {
        "key": "social_pain_points",
        "label": "论坛 / 评论区舆情与痛点",
        "description": "提取帖子与高赞评论里的差评槽点、求推荐原话与阅读互动量。",
        "default_fields": ["topic_title", "author_handle", "pain_points", "high_intent_quotes", "views_or_votes"],
    },
    "article_markdown": {
        "key": "article_markdown",
        "label": "文章 / 新闻正文转 Markdown",
        "description": "提取文章标题、发布日期、正文字数与干净 Markdown 全文，适合存知识库或改写素材。",
        "default_fields": ["title", "published_date", "word_count", "summary", "markdown_body"],
    },
    "list_table_items": {
        "key": "list_table_items",
        "label": "网页列表 / 排行榜 / 表格提取",
        "description": "自动提取目录页、搜索结果页或表格里的条目名称、子链接与价格列表。",
        "default_fields": ["page_title", "item_count", "items_list", "sublinks", "prices"],
    },
    "job_listing": {
        "key": "job_listing",
        "label": "招聘岗位 / 分类黄页信息",
        "description": "提取岗位或供需标题、薪资/预算报价、发布方、地点与详情链接。",
        "default_fields": ["role_or_title", "company_or_poster", "salary_or_budget", "location", "email", "summary"],
    },
    "ai_prompt": {
        "key": "ai_prompt",
        "label": "AI 按要求自由提取（任意网站）",
        "description": "直接用中文描述你想从网页提取的内容，AI 自动将其整理为结构化字段。",
        "default_fields": ["title", "ai_extracted", "email", "summary"],
    },
    "custom_schema": {
        "key": "custom_schema",
        "label": "自定义字段提取",
        "description": "按你勾选或填写的字段名从网页正文中自动提取对应文字与数值。",
        "default_fields": ["title", "price", "email", "phone", "summary"],
    },
}

SEARCH_ENGINE_BUILDERS: dict[str, tuple[str, str]] = {
    "google": ("Google 搜索", "https://www.google.com/search?q={q}"),
    "tiktok": ("TikTok 搜索", "https://www.tiktok.com/search?q={q}"),
    "youtube": ("YouTube 搜索", "https://www.youtube.com/results?search_query={q}"),
    "reddit": ("Reddit 搜索", "https://www.reddit.com/search/?q={q}"),
    "x": ("X (Twitter) 搜索", "https://x.com/search?q={q}&f=live"),
    "amazon": ("Amazon 商品搜索", "https://www.amazon.com/s?k={q}"),
    "github": ("GitHub 搜索", "https://github.com/search?q={q}&type=repositories"),
    "bing": ("Bing 搜索", "https://www.bing.com/search?q={q}"),
}


def expand_url_patterns(raw_urls: list[str]) -> list[str]:
    """Expand `{1..10}` or `[1-10]` pagination placeholders into concrete URLs (max 100 per rule)."""
    expanded: list[str] = []
    pat = re.compile(r"\{(\d{1,4})\.\.(\d{1,4})\}|\[(\d{1,4})-(\d{1,4})\]")
    for raw in raw_urls:
        u = raw.strip()
        if not u:
            continue
        if not u.startswith(("http://", "https://")):
            u = "https://" + u
        m = pat.search(u)
        if m:
            s_str = m.group(1) if m.group(1) is not None else m.group(3)
            e_str = m.group(2) if m.group(2) is not None else m.group(4)
            start_n, end_n = int(s_str), int(e_str)
            step = 1 if end_n >= start_n else -1
            count = 0
            for n in range(start_n, end_n + step, step):
                cand = pat.sub(str(n), u, count=1)
                if cand not in expanded:
                    expanded.append(cand)
                count += 1
                if count >= 100:
                    break
        else:
            if u not in expanded:
                expanded.append(u)
    return expanded


def build_search_urls(keywords: list[str], search_platform: str = "google") -> list[str]:
    _, tpl = SEARCH_ENGINE_BUILDERS.get(search_platform, SEARCH_ENGINE_BUILDERS["google"])
    urls: list[str] = []
    for kw in keywords:
        clean_kw = str(kw or "").strip()
        if not clean_kw:
            continue
        u = tpl.format(q=urllib.parse.quote_plus(clean_kw))
        if u not in urls:
            urls.append(u)
    return urls

_COOLDOWN_URL_TOKENS = (
    "/captcha",
    "/challenge",
    "challenge-platform",
    "/sorry/index",
    "validatecaptcha",
)
_COOLDOWN_TEXT_PATTERNS = (
    r"429\s+too\s+many\s+requests",
    r"rate\s+limit\s+exceeded",
    r"verify\s+you\s+are\s+(?:a\s+)?human",
    r"unusual\s+traffic\s+from\s+your\s+computer",
    r"complete\s+the\s+security\s+check",
    r"cloudflare\s+ray\s+id.*challenge",
    r"访问过于频繁",
    r"请完成安全验证",
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]{2,64}@[A-Za-z0-9.-]{2,120}\.[A-Za-z]{2,12}\b")
_IGNORE_EMAIL_DOMAINS = ("example.com", "sentry.io", "wixpress.com", "schema.org", "w3.org")
_IGNORE_EMAIL_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js")
_PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b")
_HANDLE_RE = re.compile(r"(?:^|[\s(])(@[A-Za-z0-9_.-]{3,32}|u/[A-Za-z0-9_-]{3,32})")
_PRICE_RE = re.compile(r"(?:US\$|\$|€|£|¥)\s?\d{1,6}(?:,\d{3})*(?:\.\d{1,2})?")
_RATING_RE = re.compile(r"\b([1-4]\.\d|5\.0)\s*(?:out of 5|/\s*5|★|stars|星)", re.IGNORECASE)
_REVIEW_COUNT_RE = re.compile(
    r"(\d[\d,.]*\s*[KMBW万]?)\s*(?:ratings|reviews|条评价|条评论|comments)",
    re.IGNORECASE,
)
_PAIN_KEYWORDS = (
    "expensive", "broken", "slow", "missing", "wish it", "hard to", "issue", "problem",
    "alternative", "looking for", "recommend", "how much", "moq", "wholesale", "quote",
    "太贵", "坏了", "不好用", "求推荐", "平替", "痛点", "缺点", "怎么买", "报价",
)

_job_lock = threading.Lock()
_running_jobs: set[str] = set()
_window_cooldown_until: dict[str, float] = {}


def _new_id(prefix: str) -> str:
    return f"{prefix}_{os.urandom(6).hex()}"


def _infer_platform_from_url(url: str) -> str:
    low = (url or "").lower()
    mapping = (
        ("tiktok.com", "TikTok"),
        ("x.com", "X"),
        ("twitter.com", "X"),
        ("instagram.com", "Instagram"),
        ("youtube.com", "YouTube"),
        ("reddit.com", "Reddit"),
        ("linkedin.com", "LinkedIn"),
        ("facebook.com", "Facebook"),
        ("pinterest.com", "Pinterest"),
        ("amazon.", "Amazon"),
        ("shopify.com", "Shopify"),
    )
    for token, label in mapping:
        if token in low:
            return label
    return "Web"


def detect_cooldown_trigger(url: str, title: str, text: str) -> str | None:
    """Return human-readable cooldown reason if anti-bot / rate-limit gate is present.

    Compliance invariant: Moltskin NEVER solves or bypasses CAPTCHAs or human-verification
    gates; we immediately pause the window and rotate or yield to the human operator.
    """
    low_url = (url or "").lower()
    for tok in _COOLDOWN_URL_TOKENS:
        if tok in low_url:
            return f"检测到站点验证页 ({tok})，已暂停该窗口避免触发风控"

    combined = f"{title or ''}\n{(text or '')[:2500]}"
    for pat in _COOLDOWN_TEXT_PATTERNS:
        if re.search(pat, combined, re.IGNORECASE):
            return "检测到访问频控或人机校验提示，已自动熔断保护并切换窗口"
    return None


def _clean_emails(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for raw in _EMAIL_RE.findall(text or ""):
        em = raw.strip().rstrip(".")
        low = em.lower()
        if any(low.endswith(suf) for suf in _IGNORE_EMAIL_SUFFIXES):
            continue
        domain = low.split("@", 1)[-1]
        if any(domain == d or domain.endswith("." + d) for d in _IGNORE_EMAIL_DOMAINS):
            continue
        if low not in seen:
            seen.add(low)
            found.append(em)
    return found[:5]


def _extract_handles(text: str, url: str) -> list[str]:
    handles: list[str] = []
    seen: set[str] = set()
    # Try URL path handle first (e.g. tiktok.com/@creator, x.com/creator, reddit.com/user/name)
    m_at = re.search(r"/@([A-Za-z0-9_.-]{2,40})", url or "")
    if m_at:
        h = f"@{m_at.group(1)}"
        seen.add(h.lower())
        handles.append(h)
    for m in _HANDLE_RE.finditer(text or ""):
        h = m.group(1).strip()
        if h.lower() not in seen:
            seen.add(h.lower())
            handles.append(h)
    return handles[:5]


def _extract_followers_text(text: str) -> str:
    m = re.search(
        r"(\d+(?:[.,]\d+)?\s*[KMBW万]?)\s*(?:Followers|Subscribers|粉丝|关注者)",
        text or "",
        re.IGNORECASE,
    )
    return m.group(1).strip() if m else ""


def _extract_pain_sentences(text: str) -> list[str]:
    lines = [ln.strip() for ln in re.split(r"[\r\n。！？!?]+", text or "") if 8 <= len(ln.strip()) <= 200]
    matched: list[str] = []
    for ln in lines:
        low = ln.lower()
        if any(kw in low for kw in _PAIN_KEYWORDS):
            matched.append(ln)
        if len(matched) >= 4:
            break
    return matched


def extract_structured_record(
    *,
    template_key: str,
    url: str,
    title: str = "",
    text: str = "",
    elements: list[dict[str, Any]] | None = None,
    schema_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Deterministically extract structured fields from an isolated-world page snapshot."""
    clean_title = (title or "").strip()
    clean_text = (text or "").strip()
    platform = _infer_platform_from_url(url)
    emails = _clean_emails(clean_text)
    phones = [m.group(0).strip() for m in _PHONE_RE.finditer(clean_text)][:3]
    handles = _extract_handles(f"{clean_title}\n{clean_text}", url)
    prices = _PRICE_RE.findall(clean_text)
    followers_raw = _extract_followers_text(clean_text)
    pain_quotes = _extract_pain_sentences(clean_text)

    links: list[str] = []
    for el in (elements or []):
        href = str(el.get("href") or "").strip()
        if href.startswith(("http://", "https://")) and href not in links:
            links.append(href)
        if len(links) >= 6:
            break

    summary_lines = [ln.strip() for ln in clean_text.splitlines() if len(ln.strip()) >= 12]
    summary = " · ".join(summary_lines[:2])[:220] if summary_lines else clean_title[:220]

    if template_key == "kol_contact":
        return {
            "handle": handles[0] if handles else "",
            "display_name": clean_title.split("|")[0].split("-")[0].strip()[:80] or (handles[0] if handles else "Creator"),
            "platform": platform,
            "followers": followers_raw or "—",
            "email": emails[0] if emails else "",
            "bio_summary": summary,
        }

    if template_key == "b2b_lead_directory":
        social_links = [
            u for u in links
            if any(d in u.lower() for d in ("linkedin.com", "x.com", "twitter.com", "instagram.com", "tiktok.com", "youtube.com"))
        ]
        return {
            "company_name": clean_title.split("|")[0].split("—")[0].split("-")[0].strip()[:90] or url,
            "website": url,
            "email": ", ".join(emails[:2]),
            "phone": phones[0] if phones else "",
            "social_links": ", ".join(social_links[:3]) or (", ".join(handles[:2])),
            "summary": summary,
        }

    if template_key == "social_pain_points":
        views_m = re.search(
            r"(\d+(?:[.,]\d+)?\s*[KMBW万]?)\s*(?:views|upvotes|likes|播放|赞)",
            clean_text,
            re.IGNORECASE,
        )
        return {
            "topic_title": clean_title[:120] or summary[:120],
            "author_handle": handles[0] if handles else "@community_user",
            "platform": platform,
            "pain_points": " | ".join(pain_quotes[:3]) or summary[:180],
            "high_intent_quotes": pain_quotes[0] if pain_quotes else summary[:140],
            "views_or_votes": views_m.group(1).strip() if views_m else "—",
        }

    if template_key == "ecommerce_product_reviews":
        rating_m = _RATING_RE.search(clean_text)
        rev_m = _REVIEW_COUNT_RE.search(clean_text)
        return {
            "product_title": clean_title[:120] or url,
            "platform": platform,
            "price": prices[0] if prices else "",
            "rating": rating_m.group(1) if rating_m else "",
            "review_count": rev_m.group(1).strip() if rev_m else "",
            "pain_points": " | ".join(pain_quotes[:3]) or summary[:180],
        }

    if template_key == "article_markdown":
        date_m = re.search(r"\b(20\d{2}[-/.年]\d{1,2}[-/.月]\d{1,2}日?)\b", clean_text)
        md_lines = [f"# {clean_title or url}", f"> 来源：{url}", ""]
        for ln in [x.strip() for x in clean_text.splitlines() if len(x.strip()) >= 2][:80]:
            md_lines.append(ln)
        md_body = "\n\n".join(md_lines)[:4000]
        return {
            "title": clean_title[:140] or url,
            "published_date": date_m.group(1) if date_m else "",
            "word_count": str(len(clean_text)),
            "email": emails[0] if emails else "",
            "summary": summary,
            "markdown_body": md_body,
        }

    if template_key == "list_table_items":
        item_lines = [ln.strip() for ln in clean_text.splitlines() if 6 <= len(ln.strip()) <= 110][:12]
        return {
            "page_title": clean_title[:120] or url,
            "item_count": str(max(len(item_lines), len(links))),
            "items_list": " | ".join(item_lines[:6]),
            "sublinks": ", ".join(links[:5]),
            "prices": ", ".join(prices[:5]),
            "email": ", ".join(emails[:3]),
        }

    if template_key == "job_listing":
        loc_m = re.search(
            r"\b(Remote|Hybrid|New York|San Francisco|London|Berlin|Singapore|Tokyo|深圳|上海|北京|杭州|广州|远程)\b",
            clean_text,
            re.IGNORECASE,
        )
        return {
            "role_or_title": clean_title.split("|")[0].split("-")[0].strip()[:100] or summary[:80],
            "company_or_poster": clean_title.split("|")[-1].split("-")[-1].strip()[:80] if ("|" in clean_title or "-" in clean_title) else platform,
            "salary_or_budget": prices[0] if prices else "",
            "location": loc_m.group(1) if loc_m else "",
            "email": emails[0] if emails else "",
            "summary": summary,
        }

    if template_key == "ai_prompt":
        return {
            "title": clean_title[:120] or url,
            "email": ", ".join(emails[:3]),
            "phone": ", ".join(phones[:2]),
            "price": ", ".join(prices[:3]),
            "summary": summary,
        }

    # Custom schema extraction
    fields = [f.strip() for f in (schema_fields or []) if str(f).strip()] or ["title", "price", "email", "summary"]
    out: dict[str, Any] = {}
    for field in fields[:12]:
        fl = field.lower()
        if fl in ("title", "name", "标题", "名称"):
            out[field] = clean_title or summary[:80]
        elif "email" in fl or "邮箱" in fl:
            out[field] = emails[0] if emails else ""
        elif "phone" in fl or "电话" in fl:
            out[field] = phones[0] if phones else ""
        elif "price" in fl or "价格" in fl or "售价" in fl:
            out[field] = prices[0] if prices else ""
        elif "handle" in fl or "author" in fl or "账号" in fl or "达人" in fl:
            out[field] = handles[0] if handles else ""
        elif "follower" in fl or "粉丝" in fl:
            out[field] = followers_raw
        elif "url" in fl or "link" in fl or "链接" in fl:
            out[field] = url
        else:
            # Match `Field: value` or line containing the field label
            pat = re.compile(rf"{re.escape(field)}\s*[:：\-]\s*([^\r\n]{{1,160}})", re.IGNORECASE)
            m = pat.search(clean_text)
            if m:
                out[field] = m.group(1).strip()
            else:
                line_hit = next(
                    (ln.strip() for ln in clean_text.splitlines() if fl in ln.lower() and len(ln.strip()) <= 180),
                    "",
                )
                out[field] = line_hit or (summary[:120] if len(fields) == 1 else "")
    return out


def _extract_with_ai_best_effort(
    ai_prompt: str,
    url: str,
    title: str,
    text: str,
    base_data: dict[str, Any],
) -> dict[str, Any]:
    """Use configured LLM to extract user-requested fields, falling back cleanly if no key is set."""
    prompt_clean = (ai_prompt or "").strip()
    if not prompt_clean:
        return base_data
    try:
        import httpx
        from . import agent as agent_mod

        target = agent_mod.resolve_model_target()
        api_key = str(target.get("api_key") or "").strip()
        base_url = str(target.get("base_url") or "").rstrip("/")
        model_id = str(target.get("model") or "").strip()
        protocol = str(target.get("protocol") or "openai")
        if api_key and base_url and model_id:
            sys_msg = (
                "你是网页结构化数据提取助手。请严格根据用户的提取要求，从给定的网页标题与正文中提取信息，"
                "仅输出一个扁平的 JSON 对象（不要 Markdown 代码块，键名用简洁中文）。"
            )
            user_msg = f"提取要求：{prompt_clean}\n网址：{url}\n标题：{title}\n网页正文：\n{(text or '')[:5500]}"
            if protocol == "anthropic":
                resp = httpx.post(
                    f"{base_url}/messages",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": model_id,
                        "max_tokens": 700,
                        "system": sys_msg,
                        "messages": [{"role": "user", "content": user_msg}],
                    },
                    timeout=12.0,
                )
                raw_txt = resp.json()["content"][0]["text"]
            else:
                resp = httpx.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": model_id,
                        "temperature": 0.1,
                        "messages": [
                            {"role": "system", "content": sys_msg},
                            {"role": "user", "content": user_msg},
                        ],
                    },
                    timeout=12.0,
                )
                raw_txt = resp.json()["choices"][0]["message"]["content"]
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_txt.strip(), flags=re.IGNORECASE)
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict) and parsed:
                merged = {k: v for k, v in parsed.items() if v is not None and str(v).strip() != ""}
                if base_data.get("email") and "邮箱" not in merged and "email" not in merged:
                    merged["email"] = base_data["email"]
                return merged
    except Exception:  # noqa: BLE001
        pass

    # Deterministic fallback when LLM key is not configured or unreachable
    tokens = [
        t.strip()
        for t in re.split(r"[、，,/\s和与及]+", re.sub(r"^(请|帮我)?(提取|抓取|找出|汇总|整理)(页面(里|中|内)的?)?", "", prompt_clean))
        if 1 <= len(t.strip()) <= 16
    ][:6]
    fallback = dict(base_data)
    fallback["提取要求"] = prompt_clean[:80]
    if tokens:
        extra = extract_structured_record(
            template_key="custom_schema",
            url=url,
            title=title,
            text=text,
            schema_fields=tokens,
        )
        for k, v in extra.items():
            if v:
                fallback[k] = v
    return fallback


def _enrich_record_with_options(
    record_data: dict[str, Any],
    *,
    options: dict[str, Any],
    profile_dir: Path | str | None,
    url: str,
    title: str,
    text: str,
) -> dict[str, Any]:
    out = dict(record_data)
    if options.get("ai_prompt"):
        out = _extract_with_ai_best_effort(str(options["ai_prompt"]), url, title, text, out)

    if options.get("extract_contacts", True):
        ems = _clean_emails(text)
        phs = [m.group(0).strip() for m in _PHONE_RE.finditer(text or "")][:3]
        if ems and not out.get("email") and not out.get("邮箱"):
            out["email"] = ", ".join(ems[:3])
        if phs and not out.get("phone") and not out.get("电话"):
            out["phone"] = ", ".join(phs[:2])

    if options.get("save_markdown") and "markdown_body" not in out:
        paras = [ln.strip() for ln in (text or "").splitlines() if len(ln.strip()) >= 2][:80]
        out["markdown_body"] = ("\n\n".join([f"# {title or url}", f"> 来源：{url}", *paras]))[:4000]

    if options.get("save_screenshot") and profile_dir is not None:
        try:
            shot = cdp.screenshot(profile_dir, full_page=False, image_format="png", timeout=6.0)
            b64 = str(shot.get("data_base64") or "")
            if b64:
                shots_dir = config.DATA_DIR / "scraper_shots"
                shots_dir.mkdir(parents=True, exist_ok=True)
                shot_name = f"shot_{os.urandom(6).hex()}.png"
                (shots_dir / shot_name).write_bytes(base64.b64decode(b64))
                out["screenshot_file"] = shot_name
        except Exception:  # noqa: BLE001
            pass
    return out


def _extract_candidate_sublinks(base_url: str, elements: list[dict[str, Any]], max_links: int = 5) -> list[str]:
    sublinks: list[str] = []
    skip_tokens = ("/login", "/signin", "/signup", "/register", "javascript:", "mailto:", "/cart", "/privacy", "/terms")
    for el in (elements or []):
        href = str(el.get("href") or "").strip()
        if not href.startswith(("http://", "https://")):
            continue
        low = href.lower()
        if href.rstrip("/") == base_url.rstrip("/") or any(tok in low for tok in skip_tokens):
            continue
        if any( d in low for d in ("google.com/search", "bing.com/search", "accounts.google.com")):
            continue
        if href not in sublinks:
            sublinks.append(href)
        if len(sublinks) >= max(1, min(int(max_links), 15)):
            break
    return sublinks


def _hydrate_job_row(row: Any, record_count: int | None = None) -> dict[str, Any]:
    d = dict(row)
    d["schema_fields"] = json.loads(d.get("schema_fields") or "[]")
    d["target_urls"] = json.loads(d.get("target_urls") or "[]")
    d["pool_profile_ids"] = json.loads(d.get("pool_profile_ids") or "[]")
    try:
        d["options"] = json.loads(d.get("options_json") or "{}")
    except json.JSONDecodeError:
        d["options"] = {}
    d["swap_out_after"] = bool(d.get("swap_out_after", 1))
    tpl = SCRAPER_TEMPLATES.get(d.get("template_key") or "kol_contact") or SCRAPER_TEMPLATES["custom_schema"]
    d["template_label"] = tpl["label"]
    if record_count is not None:
        d["record_count"] = int(record_count)
    return d


def _hydrate_record_row(row: Any) -> dict[str, Any]:
    d = dict(row)
    try:
        d["data"] = json.loads(d.get("data_json") or "{}")
    except json.JSONDecodeError:
        d["data"] = {}
    d["exported_to_social"] = bool(d.get("exported_to_social", 0))
    return d


def list_jobs() -> list[dict[str, Any]]:
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT j.*,
                   (SELECT COUNT(*) FROM scraper_records r WHERE r.job_id = j.id) AS rec_cnt
              FROM scraper_jobs j
             ORDER BY j.created_at DESC
            """
        ).fetchall()
    return [_hydrate_job_row(r, r["rec_cnt"]) for r in rows]


def create_job(payload: dict[str, Any]) -> dict[str, Any]:
    template_key = str(payload.get("template_key") or "kol_contact").strip()
    if template_key not in SCRAPER_TEMPLATES:
        template_key = "custom_schema"

    source_mode = str(payload.get("source_mode") or "urls").strip()
    search_platform = str(payload.get("search_platform") or "google").strip().lower()
    raw_keywords = payload.get("keywords")
    if isinstance(raw_keywords, str):
        keywords = [k.strip() for k in raw_keywords.splitlines() if k.strip()]
    elif isinstance(raw_keywords, list):
        keywords = [str(k).strip() for k in raw_keywords if str(k).strip()]
    else:
        keywords = []

    raw_urls = payload.get("target_urls")
    if isinstance(raw_urls, str):
        urls = [u.strip() for u in raw_urls.splitlines() if u.strip()]
    elif isinstance(raw_urls, list):
        urls = [str(u).strip() for u in raw_urls if str(u).strip()]
    else:
        urls = []

    if source_mode == "search":
        if not keywords:
            raise ValueError("请至少填写 1 个搜索关键词")
        normalized_urls = build_search_urls(keywords, search_platform)
    else:
        normalized_urls = expand_url_patterns(urls)
        if not normalized_urls:
            raise ValueError("请至少填写 1 个要抓取的网页链接")

    ai_prompt = str(payload.get("ai_prompt") or "").strip()
    if template_key == "ai_prompt" and not ai_prompt:
        raise ValueError("请填写你想让 AI 提取的内容要求")

    options = {
        "source_mode": source_mode,
        "search_platform": search_platform,
        "keywords": keywords[:30],
        "ai_prompt": ai_prompt[:500],
        "follow_sublinks": bool(payload.get("follow_sublinks", source_mode == "sublinks")),
        "max_sublinks": max(1, min(int(payload.get("max_sublinks") or 5), 15)),
        "extract_contacts": bool(payload.get("extract_contacts", True)),
        "save_markdown": bool(payload.get("save_markdown", template_key == "article_markdown")),
        "save_screenshot": bool(payload.get("save_screenshot", False)),
    }

    name = str(payload.get("name") or "").strip()
    if not name:
        if source_mode == "search" and keywords:
            plat_lbl = SEARCH_ENGINE_BUILDERS.get(search_platform, SEARCH_ENGINE_BUILDERS["google"])[0]
            kw_sfx = f" 等 {len(keywords)} 词" if len(keywords) > 1 else ""
            name = f"{plat_lbl} · {keywords[0][:24]}{kw_sfx}"
        else:
            first_short = re.sub(r"^https?://(?:www\.)?", "", normalized_urls[0]).rstrip("/")[:36]
            suffix = f" 等 {len(normalized_urls)} 页" if len(normalized_urls) > 1 else ""
            name = f"{SCRAPER_TEMPLATES[template_key]['label']} · {first_short}{suffix}"

    raw_fields = payload.get("schema_fields")
    if isinstance(raw_fields, str):
        schema_fields = [f.strip() for f in re.split(r"[,，\n]+", raw_fields) if f.strip()]
    elif isinstance(raw_fields, list):
        schema_fields = [str(f).strip() for f in raw_fields if str(f).strip()]
    else:
        schema_fields = list(SCRAPER_TEMPLATES[template_key]["default_fields"])
    if not schema_fields:
        schema_fields = list(SCRAPER_TEMPLATES[template_key]["default_fields"])

    raw_pool = payload.get("pool_profile_ids")
    requested_pool = [str(x).strip() for x in raw_pool if str(x).strip()] if isinstance(raw_pool, list) else []

    with db.session() as conn:
        if requested_pool:
            placeholders = ",".join("?" for _ in requested_pool)
            valid_rows = conn.execute(
                f"SELECT id, name, store_guard_enabled FROM profiles WHERE id IN ({placeholders})",
                tuple(requested_pool),
            ).fetchall()
            guarded = [r["name"] for r in valid_rows if int(r["store_guard_enabled"] or 0) == 1]
            if guarded:
                raise ValueError(
                    f"防关联保护拦截：店铺窗口（{', '.join(guarded)}）已开启防关联保护，禁止加入爬虫轮转号池"
                )
            pool_ids = [r["id"] for r in valid_rows]
        else:
            # Automatically pick up to 4 non-store, non-AI-chat profiles
            auto_rows = conn.execute(
                "SELECT id, name, social_platform FROM profiles WHERE COALESCE(store_guard_enabled, 0) = 0 ORDER BY created_at ASC"
            ).fetchall()
            filtered = [r["id"] for r in auto_rows if not _is_ai_chat_only_profile(r["name"], r["social_platform"])]
            pool_ids = (filtered or [r["id"] for r in auto_rows])[:4]

        jid = _new_id("scr")
        now_iso = db.now()
        rotate_every = max(1, min(int(payload.get("rotate_every_n_urls") or 5), 200))
        max_parallel = max(1, min(int(payload.get("max_parallel_windows") or 2), 10))
        scroll_rounds = max(0, min(int(payload.get("scroll_rounds") if payload.get("scroll_rounds") is not None else 2), 10))
        swap_after = 1 if payload.get("swap_out_after", True) else 0
        webhook_url = str(payload.get("webhook_url") or "").strip()

        conn.execute(
            """
            INSERT INTO scraper_jobs (
              id, name, template_key, schema_fields, target_urls, pool_profile_ids,
              max_parallel_windows, rotate_every_n_urls, scroll_rounds, swap_out_after,
              webhook_url, options_json, status, progress_done, progress_total, cooldown_reason,
              created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ready', 0, ?, '', ?, ?)
            """,
            (
                jid,
                name[:140],
                template_key,
                json.dumps(schema_fields[:12], ensure_ascii=False),
                json.dumps(normalized_urls, ensure_ascii=False),
                json.dumps(pool_ids, ensure_ascii=False),
                max_parallel,
                rotate_every,
                scroll_rounds,
                swap_after,
                webhook_url,
                json.dumps(options, ensure_ascii=False),
                len(normalized_urls),
                now_iso,
                now_iso,
            ),
        )
        row = conn.execute("SELECT * FROM scraper_jobs WHERE id=?", (jid,)).fetchone()
    db.log("scraper.job_create", jid, {"name": name, "template_key": template_key, "url_count": len(normalized_urls), "source_mode": source_mode})
    return _hydrate_job_row(row, 0)


def delete_job(job_id: str) -> bool:
    with db.session() as conn:
        deleted = conn.execute("DELETE FROM scraper_jobs WHERE id=?", (job_id,)).rowcount
    return bool(deleted)


def list_records(*, job_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
    cap = max(1, min(int(limit), 1000))
    clauses = ["1=1"]
    params: list[Any] = []
    if job_id and job_id != "all":
        clauses.append("r.job_id = ?")
        params.append(job_id)
    where_sql = " AND ".join(clauses)
    with db.session() as conn:
        rows = conn.execute(
            f"""
            SELECT r.*, j.name AS job_name, j.template_key, p.name AS profile_name
              FROM scraper_records r
              JOIN scraper_jobs j ON j.id = r.job_id
              LEFT JOIN profiles p ON p.id = r.profile_id
             WHERE {where_sql}
             ORDER BY r.captured_at DESC
             LIMIT ?
            """,
            (*params, cap),
        ).fetchall()
    return [_hydrate_record_row(r) for r in rows]


def create_record_manual(job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Insert a structured record directly or from raw page `{url, title, text}` snapshot."""
    with db.session() as conn:
        job = conn.execute("SELECT * FROM scraper_jobs WHERE id=?", (job_id,)).fetchone()
        if job is None:
            raise KeyError("采集任务不存在")

    source_url = str(payload.get("source_url") or payload.get("url") or "").strip()
    if not source_url:
        raise ValueError("缺少来源 URL")
    profile_id = str(payload.get("profile_id") or "").strip() or None

    if isinstance(payload.get("data"), dict) and payload["data"]:
        data_dict = payload["data"]
    else:
        schema_fields = json.loads(job["schema_fields"] or "[]")
        data_dict = extract_structured_record(
            template_key=job["template_key"],
            url=source_url,
            title=str(payload.get("title") or ""),
            text=str(payload.get("text") or ""),
            elements=payload.get("elements") if isinstance(payload.get("elements"), list) else None,
            schema_fields=schema_fields,
        )

    rid = _new_id("srec")
    now_iso = db.now()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO scraper_records (id, job_id, source_url, profile_id, data_json, exported_to_social, captured_at)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (rid, job_id, source_url, profile_id, json.dumps(data_dict, ensure_ascii=False), now_iso),
        )
        row = conn.execute(
            """
            SELECT r.*, j.name AS job_name, j.template_key, p.name AS profile_name
              FROM scraper_records r
              JOIN scraper_jobs j ON j.id = r.job_id
              LEFT JOIN profiles p ON p.id = r.profile_id
             WHERE r.id = ?
            """,
            (rid,),
        ).fetchone()
    return _hydrate_record_row(row)


def delete_record(record_id: str) -> bool:
    with db.session() as conn:
        deleted = conn.execute("DELETE FROM scraper_records WHERE id=?", (record_id,)).rowcount
    return bool(deleted)


def _post_webhook_best_effort(webhook_url: str, payload: dict[str, Any]) -> None:
    clean = (webhook_url or "").strip()
    if not clean.startswith(("http://", "https://")):
        return
    try:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            clean,
            data=body,
            headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": "Moltskin-ScraperHub/1.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=4.0):  # noqa: S310
            pass
    except Exception:  # noqa: BLE001
        pass


def execute_scraper_job(job_id: str, *, reset_progress: bool = False) -> dict[str, Any]:
    """Execute a scraper job with multi-window rotation, circuit-breaker cooldown, and RAM swap-out."""
    from . import launcher

    with _job_lock:
        if job_id in _running_jobs:
            return {"job_id": job_id, "status": "running", "summary": "采集任务正在运行中"}
        _running_jobs.add(job_id)

    try:
        with db.session() as conn:
            job = conn.execute("SELECT * FROM scraper_jobs WHERE id=?", (job_id,)).fetchone()
            if job is None:
                raise KeyError("采集任务不存在")
            target_urls: list[str] = json.loads(job["target_urls"] or "[]")
            pool_ids: list[str] = json.loads(job["pool_profile_ids"] or "[]")
            schema_fields: list[str] = json.loads(job["schema_fields"] or "[]")

            if pool_ids:
                placeholders = ",".join("?" for _ in pool_ids)
                prof_rows = conn.execute(
                    f"SELECT * FROM profiles WHERE id IN ({placeholders}) AND COALESCE(store_guard_enabled, 0) = 0",
                    tuple(pool_ids),
                ).fetchall()
            else:
                prof_rows = conn.execute(
                    "SELECT * FROM profiles WHERE COALESCE(store_guard_enabled, 0) = 0 ORDER BY created_at ASC LIMIT 4"
                ).fetchall()

            start_idx = 0 if (reset_progress or int(job["progress_done"] or 0) >= len(target_urls)) else int(job["progress_done"] or 0)
            conn.execute(
                "UPDATE scraper_jobs SET status='running', progress_done=?, progress_total=?, cooldown_reason='', last_run_at=?, updated_at=? WHERE id=?",
                (start_idx, len(target_urls), db.now(), db.now(), job_id),
            )

        if not prof_rows:
            with db.session() as conn:
                conn.execute(
                    "UPDATE scraper_jobs SET status='failed', cooldown_reason=?, updated_at=? WHERE id=?",
                    ("未找到可用于采集的非店铺隔离窗口，请先创建采集号池窗口", db.now(), job_id),
                )
            return {
                "job_id": job_id,
                "status": "failed",
                "captured_count": 0,
                "cooldown_reason": "未找到可用于采集的非店铺隔离窗口",
            }

        profiles = [dict(r) for r in prof_rows]
        rotate_every = max(1, int(job["rotate_every_n_urls"] or 5))
        scroll_rounds = max(0, int(job["scroll_rounds"] or 0))
        swap_after = bool(job["swap_out_after"])
        template_key = str(job["template_key"] or "kol_contact")
        webhook_url = str(job["webhook_url"] or "").strip()
        try:
            job_options: dict[str, Any] = json.loads(job["options_json"] or "{}") if "options_json" in job.keys() else {}
        except Exception:  # noqa: BLE001
            job_options = {}

        done_count = start_idx
        captured_count = 0
        cooldown_hit_reason = ""
        url_cursor = start_idx
        pool_cursor = 0

        while url_cursor < len(target_urls):
            # Pick next window not currently in cooldown
            now_ts = time.time()
            chosen_prof: dict[str, Any] | None = None
            for offset in range(len(profiles)):
                cand = profiles[(pool_cursor + offset) % len(profiles)]
                if _window_cooldown_until.get(cand["id"], 0.0) <= now_ts:
                    chosen_prof = cand
                    pool_cursor = (pool_cursor + offset + 1) % len(profiles)
                    break

            if chosen_prof is None:
                cooldown_hit_reason = cooldown_hit_reason or "号池内所有采集窗口均触发频控或验证冷却保护，已暂停等待人工复核"
                with db.session() as conn:
                    conn.execute(
                        "UPDATE scraper_jobs SET status='paused_cooldown', progress_done=?, cooldown_reason=?, updated_at=? WHERE id=?",
                        (done_count, cooldown_hit_reason, db.now(), job_id),
                    )
                db.log("scraper.cooldown_pause", job_id, {"reason": cooldown_hit_reason, "done": done_count})
                return {
                    "job_id": job_id,
                    "status": "paused_cooldown",
                    "captured_count": captured_count,
                    "progress_done": done_count,
                    "progress_total": len(target_urls),
                    "cooldown_reason": cooldown_hit_reason,
                }

            pid = chosen_prof["id"]
            batch_urls = target_urls[url_cursor : url_cursor + rotate_every]

            with db.session() as conn:
                active_sess = conn.execute(
                    "SELECT id FROM sessions WHERE profile_id=? AND state IN ('starting','running') LIMIT 1",
                    (pid,),
                ).fetchone()
            was_running = active_sess is not None
            launched_here = False

            memory_governor.acquire_lease(pid, f"scraper:{job_id}")
            try:
                if not was_running:
                    memory_governor.ensure_capacity_for_launch(pid, force_evict_idle=True)
                    launcher.launch(pid, actor="scraper_hub", background=True)
                    launched_here = True
                    time.sleep(0.6)

                profile_dir = config.stored_profile_directory(pid, chosen_prof["user_data_dir"])
                req_fields = schema_fields[:12] if template_key == "custom_schema" else None

                for target_url in batch_urls:
                    cdp.navigate(profile_dir, target_url, wait_until="domcontentloaded", timeout=18.0)
                    for _ in range(scroll_rounds):
                        try:
                            cdp.scroll(profile_dir, delta_y=560.0, humanize_input=True)
                            time.sleep(0.25)
                        except Exception:  # noqa: BLE001
                            break

                    snap = cdp.snapshot(
                        profile_dir,
                        max_elements=140,
                        include_text=True,
                        requested_fields=req_fields,
                    )
                    snap_url = str(snap.get("url") or target_url)
                    snap_title = str(snap.get("title") or "")
                    snap_text = str(snap.get("text") or "")
                    snap_elements = snap.get("elements") if isinstance(snap.get("elements"), list) else []

                    trigger = detect_cooldown_trigger(snap_url, snap_title, snap_text)
                    if trigger:
                        _window_cooldown_until[pid] = time.time() + 900.0
                        cooldown_hit_reason = f"[{chosen_prof['name']}] {trigger}"
                        break

                    record_data = extract_structured_record(
                        template_key=template_key,
                        url=snap_url,
                        title=snap_title,
                        text=snap_text,
                        elements=snap_elements,
                        schema_fields=schema_fields,
                    )
                    record_data = _enrich_record_with_options(
                        record_data,
                        options=job_options,
                        profile_dir=profile_dir,
                        url=snap_url,
                        title=snap_title,
                        text=snap_text,
                    )
                    rec = create_record_manual(
                        job_id,
                        {
                            "source_url": snap_url or target_url,
                            "profile_id": pid,
                            "data": record_data,
                        },
                    )
                    if webhook_url:
                        _post_webhook_best_effort(webhook_url, {"job_id": job_id, "record": rec})
                    captured_count += 1

                    # Optional 2-level sublink follow (e.g. search results / directory -> detail pages)
                    if job_options.get("follow_sublinks"):
                        child_urls = _extract_candidate_sublinks(
                            snap_url,
                            snap_elements,
                            int(job_options.get("max_sublinks") or 5),
                        )
                        for child_url in child_urls:
                            try:
                                cdp.navigate(profile_dir, child_url, wait_until="domcontentloaded", timeout=15.0)
                                c_snap = cdp.snapshot(profile_dir, max_elements=120, include_text=True, requested_fields=req_fields)
                                c_url = str(c_snap.get("url") or child_url)
                                c_title = str(c_snap.get("title") or "")
                                c_text = str(c_snap.get("text") or "")
                                c_els = c_snap.get("elements") if isinstance(c_snap.get("elements"), list) else []
                                if detect_cooldown_trigger(c_url, c_title, c_text):
                                    break
                                c_data = extract_structured_record(
                                    template_key=template_key,
                                    url=c_url,
                                    title=c_title,
                                    text=c_text,
                                    elements=c_els,
                                    schema_fields=schema_fields,
                                )
                                c_data = _enrich_record_with_options(
                                    c_data,
                                    options=job_options,
                                    profile_dir=profile_dir,
                                    url=c_url,
                                    title=c_title,
                                    text=c_text,
                                )
                                c_rec = create_record_manual(
                                    job_id,
                                    {"source_url": c_url, "profile_id": pid, "data": c_data},
                                )
                                if webhook_url:
                                    _post_webhook_best_effort(webhook_url, {"job_id": job_id, "record": c_rec})
                                captured_count += 1
                            except Exception:  # noqa: BLE001
                                continue

                    done_count += 1
                    url_cursor += 1
                    with db.session() as conn:
                        conn.execute(
                            "UPDATE scraper_jobs SET progress_done=?, updated_at=? WHERE id=?",
                            (done_count, db.now(), job_id),
                        )
            except Exception as exc:  # noqa: BLE001
                _window_cooldown_until[pid] = time.time() + 120.0
                cooldown_hit_reason = f"[{chosen_prof['name']}] 窗口执行异常：{exc}"
            finally:
                memory_governor.release_lease(pid)
                if swap_after and (launched_here or not int(chosen_prof.get("pinned_resident") or 0)):
                    try:
                        memory_governor.hibernate_profile(pid, reason="scraper_slice_swap", force=False)
                    except Exception:  # noqa: BLE001
                        pass

        final_status = "completed" if done_count >= len(target_urls) else "paused_cooldown"
        with db.session() as conn:
            conn.execute(
                "UPDATE scraper_jobs SET status=?, progress_done=?, cooldown_reason=?, updated_at=? WHERE id=?",
                (final_status, done_count, "" if final_status == "completed" else cooldown_hit_reason, db.now(), job_id),
            )
        db.log(
            "scraper.job_finish",
            job_id,
            {"status": final_status, "captured_count": captured_count, "done": done_count},
        )
        return {
            "job_id": job_id,
            "status": final_status,
            "captured_count": captured_count,
            "progress_done": done_count,
            "progress_total": len(target_urls),
            "cooldown_reason": "" if final_status == "completed" else cooldown_hit_reason,
        }
    finally:
        with _job_lock:
            _running_jobs.discard(job_id)


def push_records_to_social_signals(
    record_ids: list[str],
    *,
    target_profile_id: str | None = None,
) -> dict[str, Any]:
    """Bridge scraped KOLs / B2B leads / pain-point threads into Social Ops `#page-social-radar`."""
    clean_ids = [str(x).strip() for x in (record_ids or []) if str(x).strip()]
    if not clean_ids:
        raise ValueError("请先勾选要转入社媒建联池的采集结果")

    placeholders = ",".join("?" for _ in clean_ids)
    with db.session() as conn:
        rows = conn.execute(
            f"""
            SELECT r.*, j.name AS job_name, j.template_key
              FROM scraper_records r
              JOIN scraper_jobs j ON j.id = r.job_id
             WHERE r.id IN ({placeholders})
             ORDER BY r.captured_at DESC
            """,
            tuple(clean_ids),
        ).fetchall()

    created_signals: list[dict[str, Any]] = []
    skipped_already = 0

    for r in rows:
        if int(r["exported_to_social"] or 0) == 1:
            skipped_already += 1
            continue
        try:
            data = json.loads(r["data_json"] or "{}")
        except json.JSONDecodeError:
            data = {}

        platform = str(data.get("platform") or _infer_platform_from_url(r["source_url"]) or "Web")
        author_handle = (
            str(data.get("handle") or data.get("author_handle") or data.get("company_name") or "@prospect").strip()
        )
        email = str(data.get("email") or "").strip()
        followers = str(data.get("followers") or "").strip()
        summary = (
            str(
                data.get("bio_summary")
                or data.get("pain_points")
                or data.get("high_intent_quotes")
                or data.get("summary")
                or data.get("product_title")
                or r["source_url"]
            ).strip()
        )

        meta_bits = [b for b in (f"粉丝 {followers}" if followers and followers != "—" else "", f"邮箱 {email}" if email else "") if b]
        prefix = f"【采集流转 · {' / '.join(meta_bits)}】" if meta_bits else "【采集流转线索】"
        content = f"{prefix} {summary}"[:480]

        if r["template_key"] == "kol_contact":
            suggested_reply = (
                f"Hi {author_handle}, loved your recent content! We're shipping a new creator workflow "
                f"product and would love to send a free unit + discuss a paid collab."
            )
        elif r["template_key"] == "b2b_lead_directory":
            suggested_reply = (
                f"Hi {author_handle} team — reaching out regarding wholesale / OEM partnership opportunities. "
                f"Happy to share our latest catalog & sample kit."
            )
        else:
            suggested_reply = (
                "Saw your post about this workflow pain point — we built a lightweight solution specifically "
                "for this scenario. Happy to share a free trial link if helpful!"
            )

        sig = social_ops.create_signal(
            {
                "platform": platform,
                "profile_id": target_profile_id or r["profile_id"],
                "signal_type": "lead",
                "sentiment": "high_intent",
                "author_handle": author_handle[:64],
                "keyword_matched": f"采集:{r['template_key']}",
                "content": content,
                "source_url": r["source_url"],
                "ai_suggested_reply": suggested_reply,
            }
        )
        created_signals.append(sig)
        with db.session() as conn:
            conn.execute("UPDATE scraper_records SET exported_to_social=1 WHERE id=?", (r["id"],))

    db.log(
        "scraper.push_to_social",
        None,
        {"pushed_count": len(created_signals), "skipped_already": skipped_already},
    )
    return {
        "pushed_count": len(created_signals),
        "skipped_already": skipped_already,
        "signals": created_signals,
    }


def export_records_csv(job_id: str | None = None) -> str:
    records = list_records(job_id=job_id, limit=1000)
    all_keys: list[str] = []
    for r in records:
        for k in r.get("data", {}).keys():
            if k not in all_keys:
                all_keys.append(k)
    buf = io.StringIO()
    writer = csv.writer(buf)
    headers = ["record_id", "job_name", "template_key", "source_url", "window_name", "exported_to_social", "captured_at", *all_keys]
    writer.writerow(headers)
    for r in records:
        data = r.get("data") or {}
        writer.writerow(
            [
                r["id"],
                r.get("job_name") or "",
                r.get("template_key") or "",
                r["source_url"],
                r.get("profile_name") or "",
                "yes" if r.get("exported_to_social") else "no",
                r["captured_at"],
                *[str(data.get(k, "")) for k in all_keys],
            ]
        )
    return buf.getvalue()


def export_records_jsonl(job_id: str | None = None) -> str:
    records = list_records(job_id=job_id, limit=1000)
    lines = []
    for r in records:
        lines.append(
            json.dumps(
                {
                    "id": r["id"],
                    "job_id": r["job_id"],
                    "job_name": r.get("job_name") or "",
                    "template_key": r.get("template_key") or "",
                    "source_url": r["source_url"],
                    "profile_id": r.get("profile_id"),
                    "profile_name": r.get("profile_name") or "",
                    "exported_to_social": bool(r.get("exported_to_social")),
                    "captured_at": r["captured_at"],
                    "data": r.get("data") or {},
                },
                ensure_ascii=False,
            )
        )
    return "\n".join(lines) + ("\n" if lines else "")


def export_records_markdown(job_id: str | None = None) -> str:
    records = list_records(job_id=job_id, limit=500)
    if not records:
        return "# 网页采集结果导出\n\n暂无采集记录。\n"
    blocks = ["# 网页采集结果导出", ""]
    for idx, r in enumerate(records, 1):
        data = r.get("data") or {}
        title = (
            data.get("title")
            or data.get("product_title")
            or data.get("company_name")
            or data.get("display_name")
            or data.get("page_title")
            or r["source_url"]
        )
        blocks.append(f"## {idx}. {title}")
        blocks.append(f"- **来源链接**：{r['source_url']}")
        blocks.append(f"- **所属任务**：{r.get('job_name') or '—'} · 抓取时间：{r['captured_at']}")
        for k, v in data.items():
            if k in ("markdown_body", "screenshot_file") or v is None or str(v).strip() in ("", "—"):
                continue
            blocks.append(f"- **{k}**：{v}")
        if data.get("markdown_body"):
            blocks.append("\n### 正文内容\n")
            blocks.append(str(data["markdown_body"]))
        blocks.append("\n---\n")
    return "\n".join(blocks)


_AI_ONLY_PLATFORMS = {
    "chatgpt",
    "claude",
    "gemini",
    "grok",
    "perplexity",
    "deepseek",
    "gmail",
    "outlook",
    "protonmail",
    "yahoo",
    "email",
}
_NAME_BRAND_FIXES = (
    ("linkedin", "linkedin"),
    ("tiktok", "tiktok"),
    ("instagram", "instagram"),
    ("youtube", "youtube"),
    ("facebook", "facebook"),
    ("reddit", "reddit"),
    ("pinterest", "pinterest"),
    ("discord", "discord"),
    ("telegram", "telegram"),
    ("gmail", "gmail"),
    ("outlook", "outlook"),
    ("proton", "protonmail"),
    ("yahoo", "yahoo"),
    ("x ·", "x"),
    ("x ", "x"),
)


def _is_ai_chat_only_profile(name: str, social_platform: str | None) -> bool:
    plats = {p.strip().lower() for p in str(social_platform or "").split(",") if p.strip()}
    if plats and plats.issubset(_AI_ONLY_PLATFORMS):
        return True
    low_name = str(name or "").strip().lower()
    return (
        "防封稳定窗" in low_name
        or "邮箱窗" in low_name
        or "企业邮箱" in low_name
        or any(low_name.startswith(k) for k in _AI_ONLY_PLATFORMS)
    )


def _normalized_profile_platform(conn, profile_id: str, name: str, social_platform: str | None) -> str:
    cur = str(social_platform or "").strip().lower()
    low_name = str(name or "").strip().lower()
    for prefix, slug in _NAME_BRAND_FIXES:
        if low_name.startswith(prefix) and cur != slug:
            conn.execute("UPDATE profiles SET social_platform=? WHERE id=?", (slug, profile_id))
            return slug
    return cur


def capture_live_window_page(payload: dict[str, Any]) -> dict[str, Any]:
    """Capture structured fields either by navigating to `target_url` or reading an already-open window."""
    from . import launcher

    raw_url = str(payload.get("target_url") or "").strip()
    if raw_url and not raw_url.startswith(("http://", "https://")):
        raw_url = "https://" + raw_url

    profile_id = str(payload.get("profile_id") or "").strip()
    template_key = str(payload.get("template_key") or "kol_contact").strip()
    if template_key not in SCRAPER_TEMPLATES:
        template_key = "kol_contact"

    raw_fields = payload.get("schema_fields")
    if isinstance(raw_fields, str) and raw_fields.strip():
        schema_fields = [f.strip() for f in raw_fields.split(",") if f.strip()]
    elif isinstance(raw_fields, list) and raw_fields:
        schema_fields = [str(f).strip() for f in raw_fields if str(f).strip()]
    else:
        schema_fields = list(SCRAPER_TEMPLATES[template_key]["default_fields"])

    scroll_rounds = max(0, min(5, int(payload.get("scroll_rounds") or (1 if raw_url else 0))))
    save_record = bool(payload.get("save_record", True))
    swap_out_after = bool(payload.get("swap_out_after", True))
    requested_job_id = str(payload.get("job_id") or "").strip()

    with db.session() as conn:
        if not profile_id and raw_url:
            cand_rows = conn.execute(
                "SELECT * FROM profiles WHERE COALESCE(store_guard_enabled, 0) = 0 ORDER BY created_at ASC"
            ).fetchall()
            chosen = next(
                (r for r in cand_rows if not _is_ai_chat_only_profile(r["name"], r["social_platform"])),
                cand_rows[0] if cand_rows else None,
            )
            if chosen is None:
                raise ValueError("当前没有可用于采集的小号窗口，请先创建一个普通浏览窗口")
            prof = chosen
            profile_id = prof["id"]
        else:
            if not profile_id:
                raise ValueError("请先选择一个浏览器窗口")
            prof = conn.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
            if prof is None:
                raise KeyError("指定的浏览器窗口不存在")

        if int(prof["store_guard_enabled"] or 0) == 1:
            raise ValueError("该窗口已开启跨境店铺防关联保护，禁止用于网页采集")

        active_sess = conn.execute(
            "SELECT id FROM sessions WHERE profile_id=? AND state IN ('starting','running') LIMIT 1",
            (profile_id,),
        ).fetchone()
        was_running = active_sess is not None or str(prof["status"] or "") == "running"
        if not raw_url and not was_running:
            raise ValueError("该窗口尚未打开，请先打开窗口或切换到「输入网址抓取」")

    launched_here = False
    memory_governor.acquire_lease(profile_id, "scraper:single_capture")
    try:
        if raw_url and not was_running:
            memory_governor.ensure_capacity_for_launch(profile_id, force_evict_idle=True)
            launcher.launch(profile_id, actor="scraper_single", background=True)
            launched_here = True
            time.sleep(0.6)

        profile_dir = config.stored_profile_directory(profile_id, prof["user_data_dir"])
        if raw_url:
            cdp.navigate(profile_dir, raw_url, wait_until="domcontentloaded", timeout=18.0)

        for _ in range(scroll_rounds):
            try:
                cdp.scroll(profile_dir, delta_y=560.0, humanize_input=True)
                time.sleep(0.2)
            except Exception:  # noqa: BLE001
                break

        req_fields = schema_fields[:12] if template_key == "custom_schema" else None
        snap = cdp.snapshot(
            profile_dir,
            max_elements=160,
            include_text=True,
            requested_fields=req_fields,
        )
    finally:
        memory_governor.release_lease(profile_id)
        if raw_url and swap_out_after and launched_here and not int(prof["pinned_resident"] or 0):
            try:
                memory_governor.hibernate_profile(profile_id, reason="scraper_single_swap", force=False)
            except Exception:  # noqa: BLE001
                pass

    snap_url = str(snap.get("url") or raw_url or "").strip() or "https://local.page/"
    snap_title = str(snap.get("title") or "").strip()
    snap_text = str(snap.get("text") or "").strip()
    snap_elements = snap.get("elements") if isinstance(snap.get("elements"), list) else []

    trigger = detect_cooldown_trigger(snap_url, snap_title, snap_text)
    if trigger:
        return {
            "saved": False,
            "blocked_by_verification": True,
            "warning": trigger,
            "profile_id": profile_id,
            "profile_name": prof["name"],
            "page_url": snap_url,
            "page_title": snap_title,
            "extracted": {},
            "emails": [],
            "phones": [],
            "handles": [],
        }

    extracted = extract_structured_record(
        template_key=template_key,
        url=snap_url,
        title=snap_title,
        text=snap_text,
        elements=snap_elements,
        schema_fields=schema_fields,
    )
    emails = _clean_emails(snap_text)
    phones = [m.group(0).strip() for m in _PHONE_RE.finditer(snap_text)][:5]
    handles = _extract_handles(f"{snap_title}\n{snap_text}", snap_url)
    prices = _PRICE_RE.findall(snap_text)[:5]

    saved_rec: dict[str, Any] | None = None
    if save_record:
        target_job_id = ""
        if requested_job_id:
            with db.session() as conn:
                existing_j = conn.execute("SELECT id FROM scraper_jobs WHERE id=?", (requested_job_id,)).fetchone()
                if existing_j:
                    target_job_id = existing_j["id"]
        if not target_job_id:
            default_name = f"单页抓取 · {SCRAPER_TEMPLATES[template_key]['label']}"
            with db.session() as conn:
                existing_auto = conn.execute(
                    "SELECT id FROM scraper_jobs WHERE name=? AND template_key=? LIMIT 1",
                    (default_name, template_key),
                ).fetchone()
            if existing_auto:
                target_job_id = existing_auto["id"]
            else:
                created_j = create_job(
                    {
                        "name": default_name,
                        "template_key": template_key,
                        "schema_fields": schema_fields,
                        "target_urls": [snap_url],
                        "pool_profile_ids": [profile_id],
                        "swap_out_after": False,
                    }
                )
                target_job_id = created_j["id"]

        saved_rec = create_record_manual(
            target_job_id,
            {
                "source_url": snap_url,
                "profile_id": profile_id,
                "data": extracted,
            },
        )

    return {
        "saved": bool(saved_rec),
        "blocked_by_verification": False,
        "record": saved_rec,
        "profile_id": profile_id,
        "profile_name": prof["name"],
        "page_url": snap_url,
        "page_title": snap_title,
        "extracted": extracted,
        "emails": emails,
        "phones": phones,
        "handles": handles,
        "prices": prices,
        "text_preview": snap_text[:500],
    }


def get_scraper_dashboard(job_id: str | None = None) -> dict[str, Any]:
    jobs = list_jobs()
    records = list_records(job_id=job_id, limit=250)
    with db.session() as conn:
        all_rec_rows = conn.execute(
            "SELECT data_json, exported_to_social FROM scraper_records"
        ).fetchall()
        running_sids = {
            r["profile_id"]
            for r in conn.execute(
                "SELECT DISTINCT profile_id FROM sessions WHERE state IN ('starting','running')"
            ).fetchall()
        }
        raw_pool = conn.execute(
            """
            SELECT p.id, p.name, p.social_platform, p.status, px.country AS proxy_country, px.exit_ip
              FROM profiles p
              LEFT JOIN proxies px ON px.id = p.proxy_id
             WHERE COALESCE(p.store_guard_enabled, 0) = 0
             ORDER BY p.created_at ASC
            """
        ).fetchall()
        eligible_pool: list[dict[str, Any]] = []
        for r in raw_pool:
            d = dict(r)
            d["social_platform"] = _normalized_profile_platform(conn, d["id"], d["name"], d.get("social_platform"))
            if _is_ai_chat_only_profile(d["name"], d["social_platform"]):
                continue
            eligible_pool.append(d)

    total_records = len(all_rec_rows)
    exported_cnt = sum(1 for r in all_rec_rows if int(r["exported_to_social"] or 0) == 1)
    email_cnt = 0
    for r in all_rec_rows:
        try:
            d = json.loads(r["data_json"] or "{}")
            if str(d.get("email") or "").strip():
                email_cnt += 1
        except Exception:  # noqa: BLE001
            pass

    hydrated_pool: list[dict[str, Any]] = []
    running_pool_cnt = 0
    for item in eligible_pool:
        is_run = item["id"] in running_sids or str(item.get("status") or "") == "running"
        item["is_running"] = is_run
        if is_run:
            running_pool_cnt += 1
        hydrated_pool.append(item)

    cooldown_jobs = sum(1 for j in jobs if j["status"] == "paused_cooldown")
    running_or_ready = sum(1 for j in jobs if j["status"] in ("ready", "running"))

    return {
        "summary": {
            "total_jobs": len(jobs),
            "running_or_ready_jobs": running_or_ready,
            "cooldown_jobs": cooldown_jobs,
            "total_records": total_records,
            "email_records_count": email_cnt,
            "exported_to_social_count": exported_cnt,
            "eligible_pool_windows": len(hydrated_pool),
            "running_pool_windows": running_pool_cnt,
        },
        "templates": list(SCRAPER_TEMPLATES.values()),
        "eligible_profiles": hydrated_pool,
        "jobs": jobs,
        "records": records,
    }


# ---------------------------------------------------------------------------
# Multi-Platform CLI Acquisition Hub (12 Platforms · 41 Actions)
# ---------------------------------------------------------------------------

from .scraper_cli_catalog import (  # noqa: F401
    SITE_CLI_ACTION_LABELS,
    SITE_CLI_BENCHMARK_MS,
    SITE_CLI_CATEGORIES,
    SITE_CLI_ENDPOINT_META,
    SITE_CLI_FAST_API,
    SITE_CLI_PLACEHOLDERS,
)

def _action_requires_query(platform: str, action: str) -> bool:
    from ... import site_cli

    return action not in site_cli.NO_QUERY_ACTIONS and (platform, action) not in site_cli.OPTIONAL_QUERY_ACTIONS


# Panel wording for site_cli input errors; the web i18n dictionaries translate these.
_SITE_QUERY_EXPECTED = {
    "video_id": "视频 ID 或视频链接",
    "channel_id": "频道 ID（UC 开头）或 /channel/UC… 链接",
    "playlist_id": "播放列表 ID（PL 开头）或带 list= 的链接",
    "shortcode": "Instagram 短代码或帖子链接",
    "media_id": "纯数字的 Instagram 媒体 ID",
    "story_id": "Hacker News 帖子 ID 或帖子链接",
    "repo": "「所有者/仓库名」或 GitHub 仓库链接",
    "github_user": "GitHub 用户名或个人主页链接",
}


def _site_query_error_message(exc: Any) -> str:
    platform = str(exc.params.get("platform") or "")
    action = str(exc.params.get("action") or "")
    if exc.code == "UNKNOWN_PLATFORM":
        return f"未知平台：{platform}"
    if exc.code == "UNSUPPORTED_ACTION":
        return f"{platform} 不支持接口：{action}"
    meta = SITE_CLI_ENDPOINT_META.get((platform, action))
    title = meta[1] if meta else SITE_CLI_ACTION_LABELS.get(action, action)
    if exc.code == "INVALID_QUERY":
        expected = _SITE_QUERY_EXPECTED[str(exc.params.get("expected") or "")]
        return f"「{title}」的参数格式不正确，请填写{expected}"
    return f"请先填写「{title}」的查询参数"


def build_equivalent_cli_command(
    platform: str,
    action: str,
    *,
    query: str = "",
    profile: str = "",
    limit: int = 8,
    fmt: str = "table",
) -> str:
    parts = ["moltskin-browser", "site", platform, action]
    q = (query or "").strip()
    if q:
        escaped_q = q.replace('"', '\\"')
        parts.append(f'"{escaped_q}"' if (" " in q or "@" in q or "/" in q) else escaped_q)
    if profile:
        escaped_p = profile.replace('"', '\\"')
        parts.extend(["--profile", f'"{escaped_p}"'])
    if int(limit or 8) != 8:
        parts.extend(["--limit", str(int(limit))])
    if fmt and fmt != "json":
        parts.extend(["--format", fmt])
    return " ".join(parts)


class _DirectSiteSession:
    """In-process session adapter for ``site_cli.run_site_action`` (zero loopback HTTP)."""

    def __init__(self, *, swap_out_after: bool = False):
        self.swap_out_after = swap_out_after
        self.profile_id = ""
        self.profile_name = ""
        self.profile_dir: Path | None = None
        self.active_target_id = ""
        self._launched_here = False
        self._pinned_resident = False
        self._lease_held = False

    def list_profiles(self) -> list[dict[str, Any]]:
        dash = get_scraper_dashboard()
        return list(dash.get("eligible_profiles") or [])

    def use_profile(
        self,
        name_or_id: str,
        *,
        create: bool = True,
        kernel: str = "",
        proxy: str = "",
    ) -> dict[str, Any]:
        from . import launcher, main as _main

        target = (name_or_id or "").strip()
        row = None
        with db.session() as conn:
            row = conn.execute(
                "SELECT * FROM profiles WHERE id=? OR name=? ORDER BY created_at ASC LIMIT 1",
                (target, target),
            ).fetchone()

        if row is not None and int(row["store_guard_enabled"] or 0) == 1:
            raise ValueError(f"窗口「{row['name']}」已开启电商店铺防关联保护，禁止用于数据采集")

        if row is None:
            if not create:
                raise KeyError(f"未找到指纹窗口：{target}")
            created_resp = _main.create_profile(_main.NewProfile(name=target, engine="chromium"))
            created_data = created_resp["data"] if isinstance(created_resp, dict) and "data" in created_resp else created_resp
            pid = str(created_data["id"])
            with db.session() as conn:
                row = conn.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone()

        assert row is not None
        prof = dict(row)
        pid = str(prof["id"])
        self.profile_id = pid
        self.profile_name = str(prof["name"])
        self._pinned_resident = bool(int(prof.get("pinned_resident") or 0))

        with db.session() as conn:
            active_sess = conn.execute(
                "SELECT id FROM sessions WHERE profile_id=? AND state IN ('starting','running') LIMIT 1",
                (pid,),
            ).fetchone()
        was_running = active_sess is not None or str(prof.get("status") or "") == "running"

        memory_governor.acquire_lease(pid, f"site_cli:{pid}")
        self._lease_held = True
        if not was_running:
            memory_governor.ensure_capacity_for_launch(pid, force_evict_idle=True)
            launcher.launch(pid, actor="scraper_site_cli", background=True)
            self._launched_here = True
            time.sleep(0.45)

        self.profile_dir = config.stored_profile_directory(pid, prof["user_data_dir"])
        return {"id": pid, "name": self.profile_name, "reused_running": was_running}

    def open_or_reuse_tab(self, url: str, *, wait: bool = False, timeout: float = 20.0) -> dict[str, Any]:
        from ...browser_cli import _normalize_url_match

        assert self.profile_dir is not None
        pages = cdp.list_pages(self.profile_dir)
        reused: dict[str, Any] | None = None
        blank_tab: dict[str, Any] | None = None
        for t in pages:
            t_url = str(t.get("url") or "")
            if _normalize_url_match(t_url, url):
                reused = t
                break
            if t_url in ("", "about:blank", "chrome://newtab/", "chrome://new-tab-page/") and blank_tab is None:
                blank_tab = t

        wait_mode = "load" if wait else "none"
        if reused is not None:
            tid = str(reused.get("target_id") or "")
            reused_url = str(reused.get("url") or "")
            self.active_target_id = tid
            if reused_url.rstrip("/") != url.rstrip("/"):
                nav = cdp.navigate(self.profile_dir, url, target_id=tid, wait_until=wait_mode, timeout=timeout)
                return {**nav, "reused": True, "navigated": True, "previous_url": reused_url}
            return {
                "target_id": tid,
                "url": reused_url or url,
                "title": reused.get("title", ""),
                "reused": True,
                "navigated": False,
                "previous_url": "",
            }

        if blank_tab is not None:
            tid = str(blank_tab.get("target_id") or "")
            self.active_target_id = tid
            nav = cdp.navigate(self.profile_dir, url, target_id=tid, wait_until=wait_mode, timeout=timeout)
            return {**nav, "reused": False, "navigated": True, "previous_url": "about:blank"}

        created = cdp.new_page(self.profile_dir, url="about:blank")
        tid = str(created.get("target_id") or "")
        self.active_target_id = tid
        nav = cdp.navigate(self.profile_dir, url, target_id=tid, wait_until=wait_mode, timeout=timeout)
        return {**nav, "reused": False, "navigated": True, "previous_url": "about:blank"}

    def js(self, expression: str, *, isolated: bool = True, await_promise: bool = True) -> dict[str, Any]:
        assert self.profile_dir is not None
        return cdp.evaluate(
            self.profile_dir,
            expression,
            target_id=self.active_target_id,
            isolated=isolated,
            await_promise=await_promise,
        )

    def capture_network_json(
        self,
        url: str,
        url_patterns: list[str] | tuple[str, ...],
        *,
        timeout: float = 8.0,
        min_captures: int = 1,
        max_captures: int = 6,
        settle_seconds: float = 0.35,
    ) -> dict[str, Any]:
        from ...browser_cli import _normalize_url_match

        assert self.profile_dir is not None
        pages = cdp.list_pages(self.profile_dir)
        chosen_tid = ""
        for t in pages:
            t_url = str(t.get("url") or "")
            if _normalize_url_match(t_url, url):
                chosen_tid = str(t.get("target_id") or "")
                break
        if not chosen_tid:
            for t in pages:
                t_url = str(t.get("url") or "")
                if t_url in ("", "about:blank", "chrome://newtab/", "chrome://new-tab-page/"):
                    chosen_tid = str(t.get("target_id") or "")
                    break
        if not chosen_tid:
            created = cdp.new_page(self.profile_dir, url="about:blank")
            chosen_tid = str(created.get("target_id") or "")
        self.active_target_id = chosen_tid
        return cdp.capture_network_json(
            self.profile_dir,
            url,
            url_patterns,
            target_id=chosen_tid,
            timeout=timeout,
            min_captures=min_captures,
            max_captures=max_captures,
            settle_seconds=settle_seconds,
        )

    def close(self) -> None:
        if self._lease_held and self.profile_id:
            memory_governor.release_lease(self.profile_id)
            self._lease_held = False
        if self.swap_out_after and self.profile_id and (self._launched_here or not self._pinned_resident):
            try:
                memory_governor.hibernate_profile(self.profile_id, reason="site_cli_swap", force=False)
            except Exception:  # noqa: BLE001
                pass


COLLECT_WINDOW_SETTING = "agent_scrape_window"  # last window actually used; preselected in the agent's card
COLLECT_POLICY_SETTING = "scrape_window_policies"  # {profile_id: "allow" | "deny"}; absent = "ask"
COLLECT_WINDOW_NAME = "数据采集"
COLLECT_POLICIES = ("ask", "allow", "default", "deny")


def get_collect_policies() -> dict[str, str]:
    raw = db.get_setting(COLLECT_POLICY_SETTING, {})
    return {str(k): str(v) for k, v in raw.items() if v in ("allow", "deny")} if isinstance(raw, dict) else {}


def get_collect_window() -> dict[str, Any]:
    """Per-window collection policy (ask / allow / deny) for every window that may ever be used for collection."""
    with db.session() as conn:
        rows = conn.execute(
            "SELECT p.id, p.name, p.status, p.social_platform, p.account_username, p.store_guard_enabled "
            "FROM profiles p JOIN profile_modules pm ON pm.profile_id = p.id "
            "AND (',' || pm.module || ',') LIKE '%,scraper,%' "
            "ORDER BY p.created_at ASC, p.id ASC"
        ).fetchall()
    policies = get_collect_policies()
    last = str(db.get_setting(COLLECT_WINDOW_SETTING, "") or "").strip().lower()
    with db.session() as conn:
        order = {
            r["id"]: i
            for i, r in enumerate(
                conn.execute(
                    "SELECT id FROM profiles "
                    "ORDER BY CASE WHEN sort_order > 0 THEN 0 ELSE 1 END, sort_order ASC, created_at ASC, id ASC"
                ).fetchall(),
                start=1,
            )
        }
    candidates: list[dict[str, Any]] = []
    for r in rows:
        seq = order.get(r["id"], 0)  # same window number as the 管理指纹窗口 list
        if int(r["store_guard_enabled"] or 0) == 1:
            continue  # shop-guarded windows can never be used for collection
        candidates.append(
            {
                "id": r["id"],
                "seq": seq,
                "name": r["name"],
                "running": r["status"] == "running",
                "ops_account": bool(r["social_platform"] or r["account_username"]),
                "is_default_clean": r["name"] == COLLECT_WINDOW_NAME and not bool(r["social_platform"] or r["account_username"]),
                "policy": policies.get(r["id"], "ask"),
            }
        )
    allowed = [c for c in candidates if c["policy"] == "allow"]
    primary = next((c for c in allowed if last in (str(c["name"]).lower(), str(c["id"]).lower())), None) or (allowed[0] if allowed else None)
    for c in candidates:
        c["is_default"] = bool(primary is not None and c["id"] == primary["id"])
    return {
        "selected": primary,  # the window used silently when several are allowed: last used, else the first
        "allowed": allowed,
        "shared_name": COLLECT_WINDOW_NAME,
        "shared_exists": any(c["name"] == COLLECT_WINDOW_NAME for c in candidates),
        "candidates": candidates,
    }


def set_collect_window(payload: dict[str, Any]) -> dict[str, Any]:
    """Set one window's policy (``profile_id`` + ``policy``), create+allow the shared window, or reset every policy."""
    if payload.get("clear"):
        db.set_setting(COLLECT_POLICY_SETTING, {})
        db.set_setting(COLLECT_WINDOW_SETTING, "")
        return get_collect_window()
    if payload.get("create_shared"):
        current = get_collect_window()
        if not current["shared_exists"]:
            from . import main as _main

            with db.session() as conn:
                existing = conn.execute("SELECT id FROM profiles WHERE name=?", (COLLECT_WINDOW_NAME,)).fetchone()
                if existing is not None:  # a window of that name exists in another module: add scraper without losing its other modules
                    cur_row = conn.execute("SELECT module FROM profile_modules WHERE profile_id=?", (existing["id"],)).fetchone()
                    merged = db.format_profile_modules([*db.parse_profile_modules(cur_row["module"] if cur_row else ""), "scraper"])
                    conn.execute(
                        "INSERT INTO profile_modules(profile_id, module) VALUES (?, ?) "
                        "ON CONFLICT(profile_id) DO UPDATE SET module=excluded.module",
                        (existing["id"], merged),
                    )
            if existing is None:
                _main.create_profile(_main.NewProfile(name=COLLECT_WINDOW_NAME, engine="chromium", module="scraper"))
        shared = next(c for c in get_collect_window()["candidates"] if c["name"] == COLLECT_WINDOW_NAME)
        policies = get_collect_policies()
        policies[shared["id"]] = "allow"
        db.set_setting(COLLECT_POLICY_SETTING, policies)
        db.set_setting(COLLECT_WINDOW_SETTING, COLLECT_WINDOW_NAME)
        return get_collect_window()
    pid = str(payload.get("profile_id") or "").strip()
    policy = str(payload.get("policy") or "allow").strip().lower()
    if not pid:
        raise ValueError("请指定窗口 profile_id")
    if policy not in COLLECT_POLICIES:
        raise ValueError("policy 只能是 ask / allow / default / deny")
    current = get_collect_window()
    match = next((c for c in current["candidates"] if c["id"] == pid), None)
    if match is None:
        raise ValueError("该窗口不存在，或已开启店铺防关联保护，不能作为采集窗口")
    policies = get_collect_policies()
    if policy == "ask":
        policies.pop(pid, None)
    elif policy == "default":
        policies[pid] = "allow"
    else:
        policies[pid] = policy
    db.set_setting(COLLECT_POLICY_SETTING, policies)
    if policy == "default":
        db.set_setting(COLLECT_WINDOW_SETTING, match["name"])
    elif policy == "allow":
        if not current.get("selected"):
            db.set_setting(COLLECT_WINDOW_SETTING, match["name"])
    else:
        cur_win = str(db.get_setting(COLLECT_WINDOW_SETTING, "") or "").strip().lower()
        if cur_win in (str(match["id"]).lower(), str(match["name"]).lower()):
            db.set_setting(COLLECT_WINDOW_SETTING, "")
    return get_collect_window()


def get_site_cli_directory() -> dict[str, Any]:
    """Return enriched 12-platform directory + eligible browser profiles for the Web UI."""
    from ... import site_cli

    raw = site_cli.list_site_directory()
    dash = get_scraper_dashboard()
    enriched_sites: list[dict[str, Any]] = []
    for item in raw.get("builtin_sites") or []:
        p = item["platform"]
        default_prof = site_cli.SITE_SPECS.get(p, {}).get("default_profile", f"cli-{p}")
        actions_meta = []
        for act in item.get("actions") or []:
            cat, title, desc, login, fields = SITE_CLI_ENDPOINT_META.get(
                (p, act), ("search", SITE_CLI_ACTION_LABELS.get(act, act), "", "none", [])
            )
            needs_q = _action_requires_query(p, act)
            actions_meta.append(
                {
                    "key": act,
                    "label": SITE_CLI_ACTION_LABELS.get(act, title),
                    "title": title,
                    "description": desc,
                    "category": cat,
                    "category_label": SITE_CLI_CATEGORIES.get(cat, cat),
                    "login": login,
                    "route": "api" if (p, act) in SITE_CLI_FAST_API else "browser",
                    "fields": fields,
                    "benchmark_ms": SITE_CLI_BENCHMARK_MS.get((p, act)),
                    "endpoint": f"/site/{p}/{act}",
                    "requires_query": needs_q,
                    "accepts_query": needs_q or (p, act) in site_cli.OPTIONAL_QUERY_ACTIONS,
                    "placeholder": SITE_CLI_PLACEHOLDERS.get(
                        (p, act),
                        "无需参数，直接运行" if not needs_q else "输入关键词、账号 @handle 或目标链接",
                    ),
                }
            )
        enriched_sites.append({**item, "default_profile": default_prof, "actions_meta": actions_meta})

    return {
        "platforms_count": raw["platforms_count"],
        "actions_count": raw["actions_count"],
        "sites": enriched_sites,
        "categories": [{"key": k, "label": v} for k, v in SITE_CLI_CATEGORIES.items()],
        "run_endpoint": "/api/v1/scraper-ops/site-cli/run",
        "external_official_clis": raw.get("external_official_clis") or [],
        "eligible_profiles": dash.get("eligible_profiles") or [],
        "collect_window": (get_collect_window().get("selected") or {}).get("name", ""),
    }


def execute_site_cli_action(payload: dict[str, Any]) -> dict[str, Any]:
    """Run a ``site_cli`` platform action from the Scraper Web UI and return structured + MD output."""
    from ... import site_cli

    platform = site_cli.resolve_platform(str(payload.get("platform") or ""))
    action = str(payload.get("action") or "").strip().lower()
    query = str(payload.get("query") or "").strip()
    profile = str(payload.get("profile") or "").strip()
    limit = max(1, min(30, int(payload.get("limit") or 8)))
    wait_seconds = max(3.0, min(30.0, float(payload.get("wait_seconds") or 12.0)))
    swap_out_after = bool(payload.get("swap_out_after", False))

    sess = _DirectSiteSession(swap_out_after=swap_out_after)
    try:
        res = site_cli.run_site_action(
            sess,
            platform,
            action,
            query=query,
            profile=profile,
            limit=limit,
            wait_seconds=wait_seconds,
        )
    except site_cli.SiteQueryError as exc:
        raise ValueError(_site_query_error_message(exc)) from exc
    finally:
        sess.close()

    res["cli_command"] = build_equivalent_cli_command(
        platform,
        action,
        query=query,
        profile=profile,
        limit=limit,
        fmt="table",
    )
    res["markdown_preview"] = site_cli.format_site_output(res, "md")
    res["hibernated_after"] = bool(swap_out_after and sess.profile_id)
    if sess.active_target_id:
        res["target_id"] = sess.active_target_id
    return res


def save_site_cli_result_to_records(payload: dict[str, Any]) -> dict[str, Any]:
    """Persist ``site_cli`` items/profile/details into ``scraper_records`` for CSV/MD/Social export."""
    from ... import site_cli

    platform = site_cli.resolve_platform(str(payload.get("platform") or ""))
    spec = site_cli.SITE_SPECS.get(platform)
    if not spec:
        raise ValueError(f"未知平台：{platform}")

    action = str(payload.get("action") or "").strip().lower()
    query = str(payload.get("query") or "").strip()
    source_url = str(payload.get("url") or "").strip() or site_cli.build_site_url(platform, action or spec["actions"][0], query)
    profile_id = str(payload.get("profile_id") or "").strip() or None
    job_name = f"CLI 多平台采集 · {spec['label']}"
    tpl_key = "kol_contact" if action in ("profile", "channel", "user") else (
        "ecommerce_product_reviews" if platform == "amazon" else "list_table_items"
    )

    with db.session() as conn:
        row = conn.execute(
            "SELECT id FROM scraper_jobs WHERE name=? ORDER BY created_at DESC LIMIT 1",
            (job_name,),
        ).fetchone()

    if row is not None:
        job_id = str(row["id"])
    else:
        created_job = create_job(
            {
                "name": job_name,
                "template_key": tpl_key,
                "target_urls": [source_url],
                "pool_profile_ids": [profile_id] if profile_id else [],
                "swap_out_after": False,
            }
        )
        job_id = str(created_job["id"])

    saved_ids: list[str] = []
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    profile_meta = payload.get("profile_meta") if isinstance(payload.get("profile_meta"), dict) else {}

    if profile_meta and any(profile_meta.values()):
        rec = create_record_manual(
            job_id,
            {
                "source_url": source_url,
                "profile_id": profile_id,
                "data": {
                    "platform": platform,
                    "action": action,
                    "handle": query or profile_meta.get("handle") or profile_meta.get("name") or "",
                    "display_name": profile_meta.get("name") or payload.get("title") or "",
                    "followers": profile_meta.get("followers") or profile_meta.get("subscribers") or "",
                    "works_count": profile_meta.get("videos") or profile_meta.get("posts") or profile_meta.get("notes") or "",
                    "bio_summary": profile_meta.get("bio") or profile_meta.get("description") or "",
                },
            },
        )
        saved_ids.append(rec["id"])

    for item in items[:50]:
        if not isinstance(item, dict):
            continue
        item_url = str(item.get("url") or source_url).strip() or source_url
        clean_data = {
            "platform": platform,
            "action": action,
            "query": query,
            **{k: v for k, v in item.items() if v not in (None, "")},
        }
        rec = create_record_manual(
            job_id,
            {"source_url": item_url, "profile_id": profile_id, "data": clean_data},
        )
        saved_ids.append(rec["id"])

    if not saved_ids:
        fallback_data: dict[str, Any] = {
            "platform": platform,
            "action": action,
            "query": query,
            "title": str(payload.get("title") or ""),
        }
        for key in ("product", "video", "note", "transcript_text"):
            if payload.get(key):
                fallback_data[key] = payload[key]
        rec = create_record_manual(
            job_id,
            {"source_url": source_url, "profile_id": profile_id, "data": fallback_data},
        )
        saved_ids.append(rec["id"])

    with db.session() as conn:
        total_cnt = conn.execute("SELECT COUNT(*) AS c FROM scraper_records WHERE job_id=?", (job_id,)).fetchone()["c"]
        conn.execute(
            "UPDATE scraper_jobs SET status='completed', progress_done=?, progress_total=?, updated_at=? WHERE id=?",
            (total_cnt, max(1, total_cnt), db.now(), job_id),
        )

    return {
        "job_id": job_id,
        "job_name": job_name,
        "saved_count": len(saved_ids),
        "record_ids": saved_ids,
    }
