"""
Real-time Live Scraper & Consensus Engine for Taiwan Stock Analysis Website:
- Gooaye (股癌) Podcast RSS parser + timestamp & supply-chain theme extraction
- Top Finance KOLs (游庭皓的財經皓角, Miula 科技巨頭解碼, 股市隱者, 阮慕驊, 下班經濟學名師專訪)
- Top Taiwan Stock Analysts on YouTube (郭哲榮, 鐘崑禎, 老王愛說笑)
- cnyes (鉅亨網) Foreign Institutional Target-Price & Surging Stock News
- TWSE Official Market Index (MI_INDEX) & Institutional Investors Net Buy/Sell (T86)
- Optional Gemini API AI Deep Summary upgrade
"""

from __future__ import annotations

import html
import math
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional, Tuple

import feedparser
import requests
from bs4 import BeautifulSoup

from .universe import STOCK_UNIVERSE, THEME_KEYWORD_MAP

TW_TZ = timezone(timedelta(hours=8))

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36"
    ),
    "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8",
}

PODCAST_SOURCES = [
    {
        "id": "gooaye",
        "name": "股癌 Gooaye（謝孟恭）",
        "role": "台美股科技供應鏈 & 右側動能指標",
        "category": "gooaye",
        "avatar_badge": "股癌",
        "url": "https://feeds.soundon.fm/podcasts/954689a5-3096-43a4-a80b-7810b219cef3.xml",
        "platform": "Podcast / SoundOn",
        "limit": 8,
    },
    {
        "id": "yutinghao_pod",
        "name": "游庭皓的財經皓角",
        "role": "總體經濟・景氣循環與資金流向",
        "category": "kol",
        "avatar_badge": "皓角",
        "url": "https://feeds.soundcloud.com/users/soundcloud:users:735679489/sounds.rss",
        "platform": "Podcast / YouTube",
        "limit": 4,
    },
    {
        "id": "storm_econ",
        "name": "下班經濟學（台股名師專訪）",
        "role": "杜金龍・陳威良・林漢偉等頂尖分析師觀點",
        "category": "analyst_interview",
        "avatar_badge": "名師",
        "url": "https://feeds.soundon.fm/podcasts/208dfd5b-d11b-4236-ab87-d8f0bf01d7d0.xml",
        "platform": "名師專訪 Podcast",
        "limit": 5,
    },
    {
        "id": "miula",
        "name": "M觀點｜科技巨頭解碼（Miula）",
        "role": "美股 CSP 巨頭財報・AI 商業趨勢",
        "category": "kol",
        "avatar_badge": "M觀點",
        "url": "https://feeds.soundon.fm/podcasts/b8f5a471-f4f7-4763-9678-65887beda63a.xml",
        "platform": "Podcast / SoundOn",
        "limit": 4,
    },
    {
        "id": "hermit",
        "name": "股市隱者",
        "role": "前外資操盤手・成長股基本面深度研究",
        "category": "kol",
        "avatar_badge": "隱者",
        "url": "https://feeds.soundon.fm/podcasts/eb9e90a8-a889-425b-8855-4cf8cdf92c73.xml",
        "platform": "Podcast / SoundOn",
        "limit": 4,
    },
    {
        "id": "ruanmuhua",
        "name": "阮慕驊・財經慕HOUSE",
        "role": "資深財經專家・法人籌碼與總經實戰",
        "category": "kol",
        "avatar_badge": "慕驊",
        "url": "https://feeds.soundon.fm/podcasts/9aae7dba-92b0-4b5f-b7c8-c72edde9af1e.xml",
        "platform": "Podcast / SoundOn",
        "limit": 4,
    },
]

YOUTUBE_ANALYST_SOURCES = [
    {
        "id": "kuo_s178",
        "name": "郭哲榮分析師（摩爾投顧）",
        "role": "台股人氣王・大盤轉折與權值飆股追蹤",
        "category": "tv_analyst",
        "avatar_badge": "哲榮",
        "channel_id": "UChfl3auNxAxOR3wy8a8ysQQ",
        "limit": 4,
    },
    {
        "id": "chung_we178",
        "name": "鐘崑禎分析師（摩爾投顧）",
        "role": "AI 供應鏈・中小型波段強勢股點名",
        "category": "tv_analyst",
        "avatar_badge": "崑禎",
        "channel_id": "UCZn9BeImRq3SDLC8WVrVmUw",
        "limit": 4,
    },
    {
        "id": "oldwang",
        "name": "老王愛說笑（王倚隆分析師）",
        "role": "技術籌碼派・均線糾結與投信認養教學",
        "category": "tv_analyst",
        "avatar_badge": "老王",
        "channel_id": "UCvnLmiWt_zIVIh0zUm_j4Hw",
        "limit": 4,
    },
    {
        "id": "yutinghao_yt",
        "name": "游庭皓的財經皓角（直播精華）",
        "role": "每日早盤美股連動・台股資金行情解析",
        "category": "kol",
        "avatar_badge": "庭皓",
        "channel_id": "UC0lbAQVpenvfA2QqzsRtL_g",
        "limit": 3,
    },
]

BULLISH_WORDS = [
    "創高", "突破", "看好", "買進", "調升", "大漲", "強勢", "噴出", "飆股",
    "受惠", "成長", "滿載", "缺貨", "漲價", "旺季", "翻倍", "作帳", "認養",
    "底部翻揚", "主升段", "創新高", "優於預期", "利多", "加碼", "上修",
]
CAUTIOUS_WORDS = [
    "風險", "修正", "回檔", "跌破", "觀望", "減碼", "下修", "衰退", "利空",
    "套牢", "過熱", "警戒", "砍單", "關稅", "通膨", "崩", "停損", "震盪",
]


def _clean_html_text(raw: str) -> str:
    if not raw:
        return ""
    soup = BeautifulSoup(raw, "html.parser")
    txt = soup.get_text(separator="\n")
    txt = html.unescape(txt)
    # Remove sponsor/ad boilerplate lines common in podcasts
    cleaned_lines = []
    skip_markers = [
        "贊助", "折扣碼", "優惠碼", "合作邀約", "廣告", "點擊連結", "專屬連結",
        "hosting provided by", "powered by firstory", "soundon", "line@", "免費加入",
        "以上內容純屬個人", "投資一定有風險", "客服專線",
    ]
    for line in txt.splitlines():
        s = line.strip()
        if not s:
            continue
        low = s.lower()
        if any(m in low for m in skip_markers) and len(s) < 120:
            continue
        if re.match(r"^https?://\S+$", s):
            continue
        cleaned_lines.append(s)
    return "\n".join(cleaned_lines)


def _parse_pub_date(raw_date: str) -> str:
    if not raw_date:
        return datetime.now(TW_TZ).strftime("%Y-%m-%d %H:%M")
    try:
        dt = parsedate_to_datetime(raw_date)
        return dt.astimezone(TW_TZ).strftime("%Y-%m-%d %H:%M")
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
        return dt.astimezone(TW_TZ).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return raw_date[:16]


def extract_themes_and_stocks(text: str) -> Tuple[List[str], List[Dict[str, str]], str]:
    """
    Extract mentioned supply-chain themes, directly/indirectly referenced Taiwan stocks,
    and market sentiment ('偏多看旺' | '中性偏多' | '震盪審慎') from Chinese financial text.
    """
    found_themes: List[str] = []
    stock_hits: Dict[str, str] = {}  # code -> reason ("直接點名" or theme name)

    # 1. Direct stock name or 4-digit code mention
    for code, meta in STOCK_UNIVERSE.items():
        if code == "0050":
            continue
        if meta["name"] in text or re.search(rf"(?<!\d){code}(?!\d)", text):
            stock_hits[code] = f"直接提及 {meta['name']}"
            for th in meta["themes"][:1]:
                if th not in found_themes:
                    found_themes.append(th)

    # 2. Supply-chain & US-peer thematic mapping
    upper_text = text.upper()
    for kw, codes in THEME_KEYWORD_MAP.items():
        if kw.upper() in upper_text:
            if kw not in found_themes:
                found_themes.append(kw)
            for c in codes[:3]:
                if c not in stock_hits and c in STOCK_UNIVERSE:
                    stock_hits[c] = f"{kw}概念連動"

    # Sentiment scoring
    bull = sum(1 for w in BULLISH_WORDS if w in text)
    bear = sum(1 for w in CAUTIOUS_WORDS if w in text)
    if bull >= bear + 2:
        sentiment = "偏多看旺"
    elif bear > bull + 1:
        sentiment = "震盪審慎"
    else:
        sentiment = "中性偏多"

    related_stocks = [
        {
            "code": c,
            "name": STOCK_UNIVERSE[c]["name"],
            "sector": STOCK_UNIVERSE[c]["sector"],
            "reason": reason,
        }
        for c, reason in list(stock_hits.items())[:6]
    ]
    return found_themes[:6], related_stocks, sentiment


def _extract_highlights(clean_text: str, title: str, max_bullets: int = 4) -> List[str]:
    """Extract timestamped show notes or key financial takeaway sentences."""
    lines = [ln.strip(" ・•-—*　") for ln in clean_text.splitlines() if ln.strip()]
    # Check for timestamped notes like (01:23) or 12:30 ...
    ts_lines = [
        ln for ln in lines
        if re.search(r"(\d{1,2}:\d{2})", ln) and 6 <= len(ln) <= 120
    ]
    if len(ts_lines) >= 2:
        return ts_lines[:max_bullets]

    # Otherwise select informative sentences containing market/tech terms
    bullets = []
    for ln in lines:
        if ln == title or len(ln) < 10:
            continue
        if len(ln) > 130:
            # Split by Chinese period/semicolon
            parts = [p.strip() for p in re.split(r"[。！？；]", ln) if len(p.strip()) >= 12]
            bullets.extend(parts[:3])
        else:
            bullets.append(ln)
        if len(bullets) >= max_bullets:
            break

    if not bullets:
        bullets = [title]
    return [b[:110] + ("…" if len(b) > 110 else "") for b in bullets[:max_bullets]]


def _fetch_single_podcast(src: Dict[str, Any]) -> List[Dict[str, Any]]:
    items_out = []
    try:
        resp = requests.get(src["url"], headers=HEADERS, timeout=12)
        if resp.status_code != 200:
            return []
        feed = feedparser.parse(resp.content)
        for entry in feed.entries[: src["limit"]]:
            title = entry.get("title", "").strip()
            raw_desc = ""
            if entry.get("content"):
                raw_desc = entry["content"][0].get("value", "")
            if not raw_desc:
                raw_desc = entry.get("summary", "") or entry.get("description", "")
            clean_desc = _clean_html_text(raw_desc)
            combined = f"{title}\n{clean_desc}"
            themes, stocks, sentiment = extract_themes_and_stocks(combined)
            highlights = _extract_highlights(clean_desc, title, max_bullets=5 if src["id"] == "gooaye" else 3)

            audio_url = ""
            for enc in entry.get("links", []):
                if enc.get("rel") == "enclosure" or "audio" in enc.get("type", ""):
                    audio_url = enc.get("href", "")
                    break

            items_out.append(
                {
                    "source_id": src["id"],
                    "source_name": src["name"],
                    "source_role": src["role"],
                    "category": src["category"],
                    "avatar_badge": src["avatar_badge"],
                    "platform": src["platform"],
                    "title": title,
                    "published_at": _parse_pub_date(entry.get("published", "")),
                    "link": entry.get("link", ""),
                    "audio_url": audio_url,
                    "duration": entry.get("itunes_duration", ""),
                    "highlights": highlights,
                    "summary_text": clean_desc[:320] + ("…" if len(clean_desc) > 320 else ""),
                    "themes": themes if themes else ["台美股動態", "產業趨勢"],
                    "mentioned_stocks": stocks,
                    "sentiment": sentiment,
                }
            )
    except Exception:
        return []
    return items_out


def _fetch_single_youtube(src: Dict[str, Any]) -> List[Dict[str, Any]]:
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={src['channel_id']}"
    items_out = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        if resp.status_code != 200:
            return []
        ns = {
            "atom": "http://www.w3.org/2005/Atom",
            "yt": "http://www.youtube.com/xml/schemas/2015",
            "media": "http://search.yahoo.com/mrss/",
        }
        root = ET.fromstring(resp.content)
        entries = root.findall("atom:entry", ns)
        for entry in entries[: src["limit"]]:
            title_el = entry.find("atom:title", ns)
            pub_el = entry.find("atom:published", ns)
            vid_el = entry.find("yt:videoId", ns)
            media_group = entry.find("media:group", ns)
            desc_el = media_group.find("media:description", ns) if media_group is not None else None

            title = title_el.text.strip() if (title_el is not None and title_el.text) else ""
            # Skip ultra-short generic shorts promo if empty
            vid_id = vid_el.text.strip() if (vid_el is not None and vid_el.text) else ""
            raw_desc = desc_el.text if (desc_el is not None and desc_el.text) else ""
            clean_desc = _clean_html_text(raw_desc)
            combined = f"{title}\n{clean_desc}"

            themes, stocks, sentiment = extract_themes_and_stocks(combined)
            highlights = _extract_highlights(clean_desc, title, max_bullets=3)

            items_out.append(
                {
                    "source_id": src["id"],
                    "source_name": src["name"],
                    "source_role": src["role"],
                    "category": src["category"],
                    "avatar_badge": src["avatar_badge"],
                    "platform": "YouTube 盤後影音",
                    "title": title,
                    "published_at": _parse_pub_date(pub_el.text if pub_el is not None else ""),
                    "link": f"https://www.youtube.com/watch?v={vid_id}" if vid_id else "",
                    "thumbnail": f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg" if vid_id else "",
                    "highlights": highlights,
                    "summary_text": clean_desc[:240] + ("…" if len(clean_desc) > 240 else ""),
                    "themes": themes if themes else ["台股盤後解析", "熱門族群"],
                    "mentioned_stocks": stocks,
                    "sentiment": sentiment,
                }
            )
    except Exception:
        return []
    return items_out


def fetch_cnyes_analyst_news(limit: int = 20) -> List[Dict[str, Any]]:
    """Fetch real-time Taiwan stock surging stocks, foreign target-price upgrades & analyst news from cnyes."""
    url = f"https://api.cnyes.com/media/api/v1/newslist/category/tw_stock?limit={limit}"
    out = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        if resp.status_code != 200:
            return []
        items = resp.json().get("items", {}).get("data", [])
        for it in items:
            title = html.unescape(it.get("title", "")).strip()
            summary = html.unescape(it.get("summary", "") or "").strip()
            news_id = it.get("newsId", "")
            pub_ts = it.get("publishAt", int(time.time()))
            pub_str = datetime.fromtimestamp(pub_ts, TW_TZ).strftime("%Y-%m-%d %H:%M")

            combined = f"{title}\n{summary}"
            themes, stocks, sentiment = extract_themes_and_stocks(combined)

            # Tag foreign institutional / analyst research reports specifically
            is_foreign_report = any(
                k in combined for k in ["外資", "目標價", "高盛", "大摩", "小摩", "摩根", "美銀", "瑞銀", "投信", "法人", "分析師"]
            )
            out.append(
                {
                    "source_id": "cnyes_report" if is_foreign_report else "cnyes_live",
                    "source_name": "外資與法人研究快訊" if is_foreign_report else "鉅亨台股盤中/盤後焦點",
                    "source_role": "目標價調升・營收創高・法人共識",
                    "category": "institutional_news",
                    "avatar_badge": "法人" if is_foreign_report else "快訊",
                    "platform": "鉅亨網即時新聞",
                    "title": title,
                    "published_at": pub_str,
                    "link": f"https://news.cnyes.com/news/id/{news_id}" if news_id else "",
                    "highlights": [summary] if summary else [title],
                    "summary_text": summary or title,
                    "themes": themes if themes else ["台股焦點"],
                    "mentioned_stocks": stocks,
                    "sentiment": sentiment,
                    "is_foreign_report": is_foreign_report,
                }
            )
    except Exception:
        return []
    return out


def fetch_twse_market_and_institutional() -> Dict[str, Any]:
    """
    Fetch official TWSE TAIEX Market Index (MI_INDEX) & Three Major Institutional Investors Net Buy/Sell (T86).
    """
    market_info: Dict[str, Any] = {
        "taiex_close": None,
        "taiex_change": None,
        "taiex_change_pct": None,
        "trading_date": datetime.now(TW_TZ).strftime("%Y-%m-%d"),
    }
    institutional_map: Dict[str, Dict[str, Any]] = {}
    top_investment_trust: List[Dict[str, Any]] = []
    top_foreign_buy: List[Dict[str, Any]] = []

    # 1. Fetch TAIEX Index from MI_INDEX
    try:
        r_idx = requests.get(
            "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?type=IND&response=json",
            headers=HEADERS,
            timeout=10,
        )
        if r_idx.status_code == 200:
            j_idx = r_idx.json()
            raw_date = j_idx.get("date", "")
            if len(raw_date) == 8:
                market_info["trading_date"] = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
            for tbl in j_idx.get("tables", []):
                for row in tbl.get("data", []):
                    if row and "發行量加權股價指數" in str(row[0]):
                        close_val = float(str(row[1]).replace(",", ""))
                        sign_html = str(row[2])
                        sign = -1.0 if ("-" in sign_html or "green" in sign_html.lower()) else 1.0
                        pts = float(str(row[3]).replace(",", "")) * sign
                        pct = float(str(row[4]).replace(",", "")) * sign
                        market_info["taiex_close"] = close_val
                        market_info["taiex_change"] = round(pts, 2)
                        market_info["taiex_change_pct"] = round(pct, 2)
                        break
    except Exception:
        pass

    # 2. Fetch T86 Institutional Investors Daily Net Buy/Sell
    try:
        r_t86 = requests.get(
            "https://www.twse.com.tw/rwd/zh/fund/T86?selectType=ALLBUT0999&response=json",
            headers=HEADERS,
            timeout=12,
        )
        if r_t86.status_code == 200:
            j_t86 = r_t86.json()
            raw_date = j_t86.get("date", "")
            if len(raw_date) == 8:
                market_info["institutional_date"] = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
            rows = j_t86.get("data", [])
            parsed_rows = []
            for row in rows:
                if len(row) < 19:
                    continue
                code = str(row[0]).strip()
                if not re.match(r"^\d{4}$", code):
                    continue
                name = str(row[1]).strip()
                try:
                    # Shares -> Lots (張 = 1,000 shares)
                    foreign_net_lots = int(round(int(str(row[4]).replace(",", "")) / 1000))
                    trust_net_lots = int(round(int(str(row[10]).replace(",", "")) / 1000))
                    dealer_net_lots = int(round(int(str(row[11]).replace(",", "")) / 1000))
                    total_net_lots = int(round(int(str(row[18]).replace(",", "")) / 1000))
                except Exception:
                    continue

                rec = {
                    "code": code,
                    "name": name,
                    "foreign_net_lots": foreign_net_lots,
                    "trust_net_lots": trust_net_lots,
                    "dealer_net_lots": dealer_net_lots,
                    "total_net_lots": total_net_lots,
                }
                institutional_map[code] = rec
                parsed_rows.append(rec)

            top_investment_trust = sorted(parsed_rows, key=lambda x: x["trust_net_lots"], reverse=True)[:12]
            top_foreign_buy = sorted(parsed_rows, key=lambda x: x["foreign_net_lots"], reverse=True)[:12]
    except Exception:
        pass

    return {
        "market_info": market_info,
        "institutional_map": institutional_map,
        "top_investment_trust": top_investment_trust,
        "top_foreign_buy": top_foreign_buy,
    }


def maybe_enhance_gooaye_with_gemini(
    gooaye_episodes: List[Dict[str, Any]], gemini_api_key: Optional[str] = None
) -> Optional[str]:
    """
    Optional AI upgrade: If the user supplies a Gemini API key, generate a cohesive cross-episode
    AI synthesis of Gooaye's latest supply-chain thesis. Works gracefully without any key.
    """
    if not gemini_api_key or not gooaye_episodes:
        return None
    try:
        snippet = "\n\n".join(
            f"單集：{ep['title']} ({ep['published_at']})\n重點：{'；'.join(ep['highlights'])}"
            for ep in gooaye_episodes[:3]
        )
        resp = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_api_key}",
            json={
                "contents": [
                    {
                        "parts": [
                            {
                                "text": (
                                    "請以專業台股研究員角度，用繁體中文在 220 字內精煉總結近期《股癌 Gooaye》"
                                    "最新三集的核心產業觀點、台美股供應鏈觀察與操作心態提醒：\n\n" + snippet
                                )
                            }
                        ]
                    }
                ]
            },
            timeout=15,
        )
        if resp.status_code == 200:
            cands = resp.json().get("candidates", [])
            if cands:
                return cands[0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None
    return None


def build_top_picks_consensus(
    all_feeds: List[Dict[str, Any]],
    institutional_data: Dict[str, Any],
    latest_quotes: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Synthesize 'Top Analysts + Gooaye + Institutional Chips + Technical Right-Side Momentum'
    into a ranked Potential Surging Stocks Consensus Radar (未來潛力飆股共識榜).
    """
    inst_map = institutional_data.get("institutional_map", {})

    # Aggregate analyst / podcast / news mentions per stock
    mention_tracker: Dict[str, Dict[str, Any]] = {}
    for item in all_feeds:
        src_label = item["source_name"].split("（")[0].split("｜")[0]
        is_gooaye = item["category"] == "gooaye"
        weight = 2.2 if is_gooaye else (1.6 if item["category"] in ("tv_analyst", "analyst_interview") else 1.2)

        for st in item.get("mentioned_stocks", []):
            code = st["code"]
            if code not in mention_tracker:
                mention_tracker[code] = {
                    "score_raw": 0.0,
                    "sources": [],
                    "reasons": [],
                    "gooaye_mentioned": False,
                }
            mention_tracker[code]["score_raw"] += weight
            if is_gooaye:
                mention_tracker[code]["gooaye_mentioned"] = True
            if src_label not in mention_tracker[code]["sources"]:
                mention_tracker[code]["sources"].append(src_label)
            if st["reason"] not in mention_tracker[code]["reasons"]:
                mention_tracker[code]["reasons"].append(st["reason"])

    # Candidate pool: all stocks in universe (excluding 0050) + top institutional net buys
    candidate_codes = [c for c in STOCK_UNIVERSE.keys() if c != "0050"]
    for row in institutional_data.get("top_investment_trust", [])[:6]:
        if row["code"] not in candidate_codes:
            candidate_codes.append(row["code"])

    ranked_picks = []
    for code in candidate_codes:
        meta = STOCK_UNIVERSE.get(
            code,
            {
                "code": code,
                "name": inst_map.get(code, {}).get("name", code),
                "sector": "投信認養焦點",
                "tier": "TWSE",
                "themes": ["投信買超", "籌碼集中"],
                "us_peers": [],
            },
        )
        m_info = mention_tracker.get(code, {"score_raw": 0.0, "sources": [], "reasons": [], "gooaye_mentioned": False})
        inst = inst_map.get(code, {"foreign_net_lots": 0, "trust_net_lots": 0, "total_net_lots": 0})
        q = latest_quotes.get(code, {})

        # 1. Analyst & Gooaye Voice Score (max 38 pts)
        voice_score = min(38.0, m_info["score_raw"] * 5.2 + (6.0 if m_info["gooaye_mentioned"] else 0.0))

        # 2. Institutional Chip Consensus Score (max 32 pts)
        trust_lots = inst.get("trust_net_lots", 0)
        foreign_lots = inst.get("foreign_net_lots", 0)
        chip_score = 12.0  # neutral baseline
        if trust_lots > 0:
            chip_score += min(12.0, math.log1p(trust_lots) * 1.8) if "math" in globals() else min(12.0, (trust_lots ** 0.35) * 1.8)
        elif trust_lots < -300:
            chip_score -= 5.0
        if foreign_lots > 0:
            chip_score += min(8.0, (foreign_lots ** 0.3) * 1.1)
        elif foreign_lots < -2000:
            chip_score -= 4.0
        chip_score = max(2.0, min(32.0, chip_score))

        # 3. Technical Right-Side Momentum Score (max 30 pts)
        tech_score = 12.0
        ret_20d = q.get("return_20d_pct", 0.0)
        above_20ma = q.get("above_20ma", False)
        above_60ma = q.get("above_60ma", False)
        vol_ratio = q.get("vol_ratio", 1.0)
        if above_20ma:
            tech_score += 6.0
        if above_60ma:
            tech_score += 5.0
        tech_score += max(-6.0, min(7.0, ret_20d * 0.45))
        if 1.1 <= vol_ratio <= 2.8:
            tech_score += 3.0
        tech_score = max(2.0, min(30.0, tech_score))

        total_score = round(voice_score + chip_score + tech_score, 1)

        # Build concise catalyst thesis
        catalysts = []
        if m_info["gooaye_mentioned"]:
            catalysts.append("股癌單集提及供應鏈概念")
        if m_info["sources"]:
            catalysts.append(f"觀點共識：{('、').join(m_info['sources'][:3])}")
        if trust_lots > 100:
            catalysts.append(f"投信單日買超 +{trust_lots:,} 張")
        if foreign_lots > 500:
            catalysts.append(f"外資買超 +{foreign_lots:,} 張")
        if above_20ma and above_60ma:
            catalysts.append("站穩月季線右側多頭排列")
        if not catalysts:
            catalysts.append(f"核心題材：{('、').join(meta.get('themes', ['產業龍頭'])[:2])}")

        action_tag = (
            "強勢共識首選" if total_score >= 72
            else ("右側偏多追蹤" if total_score >= 58 else "區間觀察整理")
        )

        ranked_picks.append(
            {
                "code": code,
                "name": meta["name"],
                "sector": meta["sector"],
                "themes": meta.get("themes", [])[:4],
                "us_peers": meta.get("us_peers", [])[:3],
                "consensus_score": total_score,
                "voice_score": round(voice_score, 1),
                "chip_score": round(chip_score, 1),
                "tech_score": round(tech_score, 1),
                "action_tag": action_tag,
                "gooaye_mentioned": m_info["gooaye_mentioned"],
                "mentioned_by": m_info["sources"][:4],
                "catalysts": catalysts[:4],
                "latest_price": q.get("latest_price"),
                "daily_change_pct": q.get("daily_change_pct"),
                "return_20d_pct": q.get("return_20d_pct"),
                "above_20ma": above_20ma,
                "above_60ma": above_60ma,
                "foreign_net_lots": foreign_lots,
                "trust_net_lots": trust_lots,
                "total_net_lots": inst.get("total_net_lots", 0),
            }
        )

    ranked_picks.sort(key=lambda x: x["consensus_score"], reverse=True)
    return ranked_picks[:20]


def _fetch_gooaye_deep_notes(episodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Enrich Gooaye official SoundOn episodes (which only have cryptic 1-line show notes + sponsor copy)
    with full structured investment notes from yasac.substack.com/feed & podsight.tw/gooaye/{ep:04d}/.
    """
    if not episodes:
        return episodes

    substack_by_ep: Dict[int, Dict[str, str]] = {}
    try:
        r_sub = requests.get("https://yasac.substack.com/feed", headers=HEADERS, timeout=10)
        if r_sub.status_code == 200:
            f_sub = feedparser.parse(r_sub.content)
            for entry in f_sub.entries[:25]:
                t = entry.get("title", "")
                m = re.search(r"EP\s*(\d{3,4})", t, re.IGNORECASE)
                if not m:
                    continue
                ep_num = int(m.group(1))
                raw_html = ""
                if entry.get("content"):
                    raw_html = entry["content"][0].get("value", "")
                if not raw_html:
                    raw_html = entry.get("summary", "") or entry.get("description", "")
                cleaned = _clean_html_text(raw_html)
                prev = substack_by_ep.get(ep_num, {}).get("text", "")
                # Prefer longer '自動筆記' or combine
                if len(cleaned) > len(prev):
                    substack_by_ep[ep_num] = {
                        "text": cleaned,
                        "url": entry.get("link", ""),
                    }
    except Exception:
        pass

    def _enrich_one(ep: Dict[str, Any]) -> Dict[str, Any]:
        m = re.search(r"EP\s*(\d{3,4})", ep.get("title", ""), re.IGNORECASE)
        if not m:
            return ep
        ep_num = int(m.group(1))
        podsight_summary = ""
        podsight_quotes: List[str] = []
        podsight_url = f"https://podsight.tw/gooaye/{ep_num:04d}/"
        try:
            rp = requests.get(podsight_url, headers=HEADERS, timeout=7)
            if rp.status_code == 200:
                rp.encoding = "utf-8"
                soup = BeautifulSoup(rp.text, "html.parser")
                p_tags = [
                    p.get_text(" ", strip=True)
                    for p in soup.select("p")
                    if len(p.get_text(" ", strip=True)) > 15
                    and "摘要由 AI 自動生成" not in p.get_text(" ", strip=True)
                ]
                if p_tags:
                    podsight_summary = p_tags[0]
                    podsight_quotes = p_tags[1:5]
        except Exception:
            pass

        sub_info = substack_by_ep.get(ep_num, {})
        sub_text = sub_info.get("text", "")
        combined_rich = "\n".join(filter(None, [ep["title"], podsight_summary, sub_text]))

        if len(combined_rich) > 60:
            themes, stocks, sentiment = extract_themes_and_stocks(combined_rich)
            bullets: List[str] = []
            if podsight_summary:
                bullets.append(podsight_summary[:135] + ("…" if len(podsight_summary) > 135 else ""))
            if sub_text:
                for ln in sub_text.splitlines():
                    s = ln.strip(" ・•-—*#0123456789.　")
                    if 16 <= len(s) <= 125 and not any(
                        skip in s for skip in ["呀沙係", "訂閱", "Substack", "股癌自動筆記", "延伸講義", "免費電子報"]
                    ):
                        if s not in bullets:
                            bullets.append(s)
                    if len(bullets) >= 5:
                        break
            for q in podsight_quotes:
                if len(bullets) < 5:
                    bullets.append(q[:120] + ("…" if len(q) > 120 else ""))

            if bullets:
                ep["highlights"] = bullets[:5]
            if podsight_summary:
                ep["summary_text"] = podsight_summary
            elif sub_text:
                ep["summary_text"] = sub_text[:300] + "…"
            if themes:
                ep["themes"] = themes
            if stocks:
                ep["mentioned_stocks"] = stocks
            ep["sentiment"] = sentiment
            ep["ptt_note_url"] = sub_info.get("url") or podsight_url
        return ep

    with ThreadPoolExecutor(max_workers=6) as pool:
        enriched = list(pool.map(_enrich_one, episodes))
    return enriched


def fetch_all_live_intelligence(
    latest_quotes: Optional[Dict[str, Dict[str, Any]]] = None,
    gemini_api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Concurrently fetch all live analyst feeds (Gooaye, KOLs, TV Analysts, cnyes reports, TWSE T86/Index)
    in ~3-5 seconds using ThreadPoolExecutor so the website's '隨時更新' button feels snappy!
    """
    podcasts_by_id: Dict[str, List[Dict[str, Any]]] = {}
    yt_items: List[Dict[str, Any]] = []
    cnyes_items: List[Dict[str, Any]] = []
    twse_data: Dict[str, Any] = {}

    with ThreadPoolExecutor(max_workers=10) as pool:
        fut_map = {}
        for src in PODCAST_SOURCES:
            fut_map[pool.submit(_fetch_single_podcast, src)] = ("pod", src["id"])
        for src in YOUTUBE_ANALYST_SOURCES:
            fut_map[pool.submit(_fetch_single_youtube, src)] = ("yt", src["id"])
        fut_map[pool.submit(fetch_cnyes_analyst_news, 22)] = ("cnyes", "cnyes")
        fut_map[pool.submit(fetch_twse_market_and_institutional)] = ("twse", "twse")

        for fut in as_completed(fut_map):
            kind, sid = fut_map[fut]
            try:
                res = fut.result()
                if kind == "pod":
                    podcasts_by_id[sid] = res
                elif kind == "yt":
                    yt_items.extend(res)
                elif kind == "cnyes":
                    cnyes_items = res
                elif kind == "twse":
                    twse_data = res
            except Exception:
                pass

    gooaye_episodes = _fetch_gooaye_deep_notes(podcasts_by_id.get("gooaye", []))

    # Aggregate Gooaye hot themes across latest 8 episodes
    gooaye_theme_counts: Dict[str, int] = {}
    gooaye_stock_map: Dict[str, Dict[str, Any]] = {}
    for ep in gooaye_episodes:
        for th in ep.get("themes", []):
            gooaye_theme_counts[th] = gooaye_theme_counts.get(th, 0) + 1
        for st in ep.get("mentioned_stocks", []):
            c = st["code"]
            if c not in gooaye_stock_map:
                gooaye_stock_map[c] = {**st, "episode_count": 0}
            gooaye_stock_map[c]["episode_count"] += 1

    kol_items = []
    for sid in ("yutinghao_pod", "storm_econ", "miula", "hermit", "ruanmuhua"):
        kol_items.extend(podcasts_by_id.get(sid, []))

    # Combine & sort analyst feeds chronologically
    analyst_feeds = kol_items + yt_items + cnyes_items
    analyst_feeds.sort(key=lambda x: x.get("published_at", ""), reverse=True)

    all_for_consensus = gooaye_episodes + analyst_feeds
    consensus_picks = build_top_picks_consensus(
        all_for_consensus, twse_data, latest_quotes or {}
    )

    ai_summary = maybe_enhance_gooaye_with_gemini(gooaye_episodes, gemini_api_key)

    # Global hot themes leaderboard across all analysts & Gooaye
    global_themes: Dict[str, int] = {}
    for item in all_for_consensus:
        for th in item.get("themes", []):
            if th not in ("台股焦點", "台美股動態", "產業趨勢", "台股盤後解析", "熱門族群"):
                global_themes[th] = global_themes.get(th, 0) + 1
    hot_themes = [
        {"theme": k, "mentions": v}
        for k, v in sorted(global_themes.items(), key=lambda x: x[1], reverse=True)[:10]
    ]

    return {
        "updated_at": datetime.now(TW_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "market_info": twse_data.get("market_info", {}),
        "hot_themes": hot_themes,
        "gooaye": {
            "channel_title": "Gooaye 股癌（謝孟恭）專區",
            "core_style": "台美股供應鏈交叉驗證・右側動能順勢交易・不摸頭不接刀・動態資金控管",
            "ai_executive_summary": ai_summary,
            "hot_themes": [
                {"theme": k, "count": v}
                for k, v in sorted(gooaye_theme_counts.items(), key=lambda x: x[1], reverse=True)[:8]
            ],
            "tracked_supply_chain_stocks": sorted(
                gooaye_stock_map.values(), key=lambda x: x["episode_count"], reverse=True
            )[:10],
            "episodes": gooaye_episodes,
        },
        "analysts": {
            "total_items": len(analyst_feeds),
            "tv_analysts": [x for x in analyst_feeds if x["category"] == "tv_analyst"],
            "kol_and_interviews": [x for x in analyst_feeds if x["category"] in ("kol", "analyst_interview")],
            "institutional_news": [x for x in analyst_feeds if x["category"] == "institutional_news"],
            "all_feeds": analyst_feeds[:45],
        },
        "institutional": {
            "trading_date": twse_data.get("market_info", {}).get("institutional_date", ""),
            "top_investment_trust": twse_data.get("top_investment_trust", []),
            "top_foreign_buy": twse_data.get("top_foreign_buy", []),
        },
        "consensus_picks": consensus_picks,
    }
