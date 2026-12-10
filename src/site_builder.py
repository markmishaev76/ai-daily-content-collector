"""
Static site renderer: today's feed plus Mark's writing, as plain HTML.
"""

import hashlib
import html
import re
import shutil
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader
from PIL import Image

from src import briefs as brief_store
from src import events as event_radar
from src import share_card
from src import weeks as week_store
from src.hn import HN_BOILERPLATE, hn_counts, is_hn_item
from src.learn import VIDEO_ID

SITE_URL = "https://thedailybrief.dev/"
CF_ANALYTICS_TOKEN = "753e85ce1c8b4659818c074e30218583"
WRITING_LIMIT = 3
EXCERPT_LIMIT = 300
CARDS_PER_SECTION = 3
LEAD_COLOR = "#5a4fcf"
NEUTRAL_COLOR = "#7a7a85"
PULSE_COLOR = "#e8590c"
LEARN_COLOR = "#c92a2a"
LEARN_TEASER = 3
EVENTS_COLOR = "#2b8a3e"
CFP_STRIP = 3
LEAD_ID_LABELS = 2
PALETTE = ["#5a4fcf", "#ad3a8a", "#1f9d8b", "#d6456b", "#e07a1f", "#3577d4", "#7a8b2d", "#5b6270"]
SHARE_PICKS = 3
# The og:image:width and og:image:height tags in base.html state this size for every page.
SHARE_IMAGE_SIZE = (1200, 627)
BUTTONDOWN_USER = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

SITE_DIR = Path(__file__).resolve().parent.parent / "site"


def safe_link(url: str) -> Optional[str]:
    """Return url only if it is an http(s) link."""
    if not url:
        return None
    try:
        scheme = urlparse(url.strip()).scheme.lower()
    except ValueError:
        return None
    return url.strip() if scheme in ("http", "https") else None


def excerpt(text: str, limit: int = EXCERPT_LIMIT) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0]
    return cut + "…"


FEED_SUFFIX = re.compile(r"\s*[-–—|:]\s*(blog|news|newest\b.*|front ?page\b.*|rss|feed|latest\b.*|all posts)\s*$", re.I)
TAG_SUFFIX = re.compile(r"\s*:\s*[a-z0-9][a-z0-9-]*$")
WEBLOG_SUFFIX = re.compile(r"['’]s (weblog|blog)$", re.I)


def _domain(url: str) -> str:
    try:
        host = urlparse((url or "").strip()).hostname or ""
    except ValueError:
        return ""
    return host.lower().removeprefix("www.")


def clean_source(name: str) -> str:
    """Short publisher name from a feed title: drop ' - Blog', ': <tag>', ' - Newest...' and "'s Weblog"."""
    text = " ".join((name or "").split())
    if re.match(r"https?://", text, re.I):
        return _domain(text)
    if text.lower().startswith("hacker news"):
        return "Hacker News"
    text = TAG_SUFFIX.sub("", FEED_SUFFIX.sub("", text))
    return WEBLOG_SUFFIX.sub("", text) or " ".join((name or "").split())


def display_source(article: Dict) -> str:
    """Publisher shown on the page; Hacker News items show the linked site, e.g. 'github.com via Hacker News'."""
    if is_hn_item(article):
        host = _domain(article.get("link"))
        return f"{host} via Hacker News" if host and host != "news.ycombinator.com" else "Hacker News"
    return clean_source(article.get("source") or "")


# WordPress feeds end each summary with this line.
# Starts at the last "The post" so a sentence like "The post-exploitation toolkit…" is kept.
FEED_FOOTER = re.compile(r"\s*The post\b(?:(?!The post\b).){1,300}?\bappeared first on\b.{1,100}$", re.S)


def _hn_line(article: Dict) -> Optional[str]:
    if not is_hn_item(article):
        return None
    points, comments = hn_counts(article.get("summary"))
    return f"{points} points · {comments} comments"


def _summary(summary: str, description: Optional[str], hn_line: Optional[str], title: Optional[str] = None) -> str:
    """Excerpt text: Hacker News boilerplate becomes the page description, else the points line;
    WordPress's "The post … appeared first on …" footer is dropped. The footer repeats the article `title`,
    so it is cut exactly when the title is known; the pattern covers the rest."""
    if HN_BOILERPLATE.search(summary or ""):
        return excerpt(description or hn_line or "")
    text = summary or ""
    footer = text.rfind(f"The post {title.strip()} appeared first on") if title and title.strip() else -1
    text = text[:footer].rstrip() if footer >= 0 else FEED_FOOTER.sub("", text)
    return excerpt(text or description or "")


def anchor_id(topic: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")


def safe_image(url: Optional[str]) -> Optional[str]:
    link = safe_link(url or "")
    return link if link and urlparse(link).scheme.lower() == "https" else None


def _item(a: Dict) -> Dict:
    hn_line = _hn_line(a)
    return {
        "title": a.get("title") or "Untitled",
        "link": safe_link(a.get("link", "")),
        "excerpt": _summary(a.get("summary", ""), a.get("og_description"), hn_line, a.get("title")),
        "source": display_source(a),
        "date": a["published"].strftime("%b %d") if a.get("published") else None,
        "image": safe_image(a.get("image")),
        "icon": safe_image(a.get("icon")),
        "domain": _domain(a.get("link")),
        "hn": hn_line,
    }


def _sections(feed: Dict[str, List[Dict]]) -> List[Dict]:
    sections = []
    for index, (name, articles) in enumerate(feed.items()):
        if not articles:
            continue
        sections.append({
            "name": name,
            "id": anchor_id(name),
            "color": PALETTE[index % len(PALETTE)],
            "articles": [_item(a) for a in sorted(articles, key=lambda a: a.get("published") is None)],
        })
    return sections


def age_label(hours: Optional[float]) -> Optional[str]:
    if hours is None:
        return None
    if hours < 1:
        return "under 1h ago"
    if hours < 24:
        return f"{int(hours)}h ago"
    return f"{int(hours // 24)}d ago"


def _lead(story, feed: Dict[str, List[Dict]]) -> Dict:
    names = list(feed)
    color = PALETTE[names.index(story.section) % len(PALETTE)] if story.section in names else LEAD_COLOR
    labels = []
    if story.coverage > 1:
        labels.append(f"{story.coverage} sources")
    labels += story.ids[:LEAD_ID_LABELS]
    if story.section:
        labels.append(story.section)
    if age_label(story.age_hours):
        labels.append(age_label(story.age_hours))
    return {
        "title": story.title or "Untitled",
        "link": safe_link(story.link),
        "excerpt": _summary(story.summary, story.description, None, story.title),
        "source": display_source({"source": story.source, "link": story.link, "feed": story.feed}),
        "date": story.published.strftime("%b %d") if story.published else None,
        "image": safe_image(story.image),
        "image_credit": story.image_credit if safe_image(story.image) else None,
        "section": story.section,
        "color": color,
        "pinned": story.pinned,
        "note": story.note,
        "labels": labels,
        "also": [{"name": name, "link": safe_link(link)} for name, link in story.also if safe_link(link)],
    }


def compact(n: int) -> str:
    """1234 -> '1.2k', 1250000 -> '1.2M'."""
    for size, suffix in ((1_000_000, "M"), (1_000, "k")):
        if n >= size:
            return f"{n / size:.1f}".rstrip("0").rstrip(".") + suffix
    return str(n)


def _pulse(items: Optional[List[Dict]], now: datetime) -> List[Dict]:
    out = []
    for item in items or []:
        hours = (now - item["created"]).total_seconds() / 3600
        link = safe_link(item.get("link") or "")
        also = [{"source": a["source"], "thread": safe_link(a.get("thread") or "")} for a in item.get("also") or []]
        out.append({
            "title": item["title"],
            "thread": safe_link(item.get("thread") or ""),
            "link": link,
            "link_domain": _domain(link),
            "source": item["source"],
            "domain": _domain(link) or item["source"],
            "meta": f"{item['source']} · {compact(item['points'])} {item['unit']} · {compact(item['comments'])} comments"
                    + (f" · {age_label(hours)}" if age_label(hours) else ""),
            "also": [a for a in also if a["thread"]],
            "image": safe_image(item.get("image")),
            "icon": safe_image(item.get("icon")),
        })
    return out


def _pulse_sources(items: List[Dict]) -> str:
    """'Hacker News, Lobsters and Reddit' in first-seen order, every subreddit counted as Reddit."""
    names = list(dict.fromkeys("Reddit" if (i.get("source") or "").startswith("r/") else i.get("source") or ""
                               for i in items))
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]])) if names else ""


def _videos(videos: List[Dict], now: datetime) -> List[Dict]:
    """Videos safe to render: a strict YouTube id, links and thumbnail built from it."""
    out = []
    for v in videos:
        vid = v.get("id") or ""
        if not isinstance(vid, str) or not VIDEO_ID.fullmatch(vid):
            continue
        hours = (now - v["published"]).total_seconds() / 3600
        out.append({
            "id": vid,
            "title": v.get("title") or "Untitled",
            "link": f"https://www.youtube.com/watch?v={vid}",
            "image": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "source": v.get("channel") or "",
            "domain": v.get("channel") or "",
            "meta": f"{v.get('channel')} · {compact(v['views'])} views · {compact(int(v['per_day']))}/day"
                    + (f" · {age_label(hours)}" if age_label(hours) else ""),
        })
    return out


def _learn(learn: Optional[Dict], now: datetime) -> Optional[Dict]:
    if learn is None:
        return None
    channels = [{"name": c["name"], "url": safe_link(c.get("url") or ""), "videos": _videos(c.get("videos") or [], now)}
                for c in learn.get("channels") or []]
    return {"top": _videos(learn.get("top") or [], now), "channels": channels, "days": learn.get("days")}


def _event(e: Dict) -> Dict:
    """An event ready for the page: validated link, labels and plain-text dates."""
    link = safe_link(e.get("cfp_url") or "") or safe_link(e.get("url") or "")
    days = e.get("days_left")
    return {"name": e.get("name") or "Untitled", "link": link,
            "deadline": f"{e['cfp_end']:%b} {e['cfp_end'].day}" if e.get("cfp_end") else None,
            "days_left_label": "closes today" if days == 0 else "1 day left" if days == 1 else f"{days} days left",
            "closing_soon": bool(e.get("closing_soon")), "dates": event_radar._date_range(e["start"], e["end"]),
            "location": e.get("location") or "", "online": bool(e.get("online")),
            "cats": " ".join(e.get("categories") or []),
            "labels": [event_radar.CATEGORIES[c] for c in e.get("categories") or [] if c in event_radar.CATEGORIES]}


def _events(events: Optional[Dict]) -> Optional[Dict]:
    if events is None:
        return None
    cfps = [_event(e) for e in events.get("cfps") or []]
    upcoming = [_event(dict(e, cfp_url=None)) for e in events.get("upcoming") or []]
    return {"cfps": [e for e in cfps if e["link"]], "upcoming": upcoming}


def _split_cards(articles: List[Dict]):
    """Cards prefer articles with pictures, topped up by rank; both keep rank order."""
    with_image = [i for i, a in enumerate(articles) if a["image"]][:CARDS_PER_SECTION]
    without = [i for i, a in enumerate(articles) if not a["image"]]
    chosen = set(with_image + without[:CARDS_PER_SECTION - len(with_image)])
    cards = [a for i, a in enumerate(articles) if i in chosen]
    more = [a for i, a in enumerate(articles) if i not in chosen]
    return cards, more


def _magazine(feed: Dict[str, List[Dict]], story=None) -> Dict:
    sections = _sections(feed)
    lead = _lead(story, feed) if story else None
    if lead and lead["link"]:
        for s in sections:
            s["articles"] = [a for a in s["articles"] if a["link"] != lead["link"]]
    sections = [s for s in sections if s["articles"]]
    for s in sections:
        s["cards"], s["more"] = _split_cards(s["articles"])
    return {"lead": lead, "sections": sections}


def brief_snapshot(feed: Dict[str, List[Dict]], story, pulse: Optional[List[Dict]], now: datetime,
                   take: Optional[str] = None, always: Iterable[str] = ()) -> Dict:
    """Today's brief as plain JSON data: the lead, The Pulse and each section's cards and headline rows, with
    links and images already validated. Colors and anchors are not stored; they come from config at render time.
    `always` records the day's always-on sections, so a section added later is not shown empty on this day."""
    magazine = _magazine(feed, story)
    lead = {k: v for k, v in magazine["lead"].items() if k != "color"} if magazine["lead"] else None
    if lead and take:
        lead["take"] = take
    signals = {}
    for scored in getattr(story, "scored", None) or []:
        for member in scored.members:
            signals.setdefault((member.get("link") or "").strip(), (round(scored.score, 3), scored.coverage))
    for section in magazine["sections"]:
        for item in section["cards"] + section["more"]:
            if (item.get("link") or "") in signals:
                item["score"], item["coverage"] = signals[item["link"]]
    return {"date": now.date().isoformat(), "lead": lead, "pulse": _pulse(pulse, now), "always": list(always),
            "sections": [{"name": s["name"], "cards": s["cards"], "more": s["more"]} for s in magazine["sections"]]}


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _clean(item: Dict, links=("link",), images=("image", "icon")) -> Dict:
    """A snapshot item with its links and images validated again (the JSON is committed to the repo)."""
    out = dict(item, title=_text(item.get("title")) or "Untitled")
    for key in links:
        out[key] = safe_link(_text(item.get(key)))
    for key in images:
        out[key] = safe_image(_text(item.get(key)))
    return out


def _brief_page(snap: Dict, names: List[str], take: Optional[str] = None, always: Iterable[str] = (),
                empty_link: Optional[Dict] = None) -> Dict:
    """Template context for a snapshot; sections renamed since it was saved get a neutral color. `take`
    (from takes.yaml) wins over the take saved in the snapshot. An `always` section is added empty only when
    the snapshot lists it as always-on that day; snapshots saved before that list existed get none."""
    def color(name: str, missing: str) -> str:
        return PALETTE[names.index(name) % len(PALETTE)] if name in names else missing

    sections = [{"name": s["name"], "id": anchor_id(s["name"]), "color": color(s["name"], NEUTRAL_COLOR),
                 "cards": [_clean(i) for i in s["cards"]], "more": [_clean(i) for i in s["more"]]}
                for s in snap["sections"]]
    present = {s["name"] for s in sections}
    that_day = {n for n in snap.get("always") or [] if isinstance(n, str)}
    sections += [{"name": n, "id": anchor_id(n), "color": color(n, NEUTRAL_COLOR), "cards": [], "more": [],
                  "empty": empty_link or {}} for n in always if n in that_day and n not in present]
    sections.sort(key=lambda s: names.index(s["name"]) if s["name"] in names else len(names))
    lead = None
    if snap.get("lead"):
        raw = snap["lead"]
        lead = _clean(raw, images=("image",))
        lead["image_credit"] = _text(raw.get("image_credit")) or None if lead["image"] else None
        lead["color"] = color(raw.get("section"), LEAD_COLOR)
        lead["labels"] = [label for label in raw.get("labels") or [] if isinstance(label, str)]
        lead["take"] = take or _text(raw.get("take")) or None
        lead["also"] = [{"name": _text(a.get("name")), "link": safe_link(_text(a.get("link")))}
                        for a in raw.get("also") or [] if isinstance(a, dict) and safe_link(_text(a.get("link")))]
    pulse = []
    for raw in snap["pulse"]:
        item = _clean(raw, links=("thread", "link"))
        item["also"] = [{"source": _text(a.get("source")), "thread": safe_link(_text(a.get("thread")))}
                        for a in raw.get("also") or [] if isinstance(a, dict) and safe_link(_text(a.get("thread")))]
        pulse.append(item)
    return {"lead": lead, "sections": sections, "pulse": pulse, "pulse_sources": _pulse_sources(pulse),
            "reconstructed": snap.get("reconstructed") is True}


def _empty_link(day: date, today: date, available: set, root: str, week: bool) -> Dict:
    """Where an always-on section with nothing new points: the latest brief before `day`, else the week page."""
    earlier = sorted(d for d in available if d < day.isoformat())
    if earlier:
        label = "See the last brief →" if day == today else "See the brief before →"
        return {"href": f"{root}brief/{earlier[-1]}/", "label": label}
    return {"href": f"{root}week/", "label": "See the week in review →"} if week else {}


def _day_label(day: date) -> str:
    return f"{day:%a} {day.day}"


def _day_href(day: date, today: date, root: str) -> str:
    return (root or "./") if day == today else f"{root}brief/{day.isoformat()}/"


def _days(today: date, available: set, current: date, root: str) -> List[Dict]:
    """The last seven days for the strip; days without a saved brief have no link."""
    return [{"label": _day_label(d), "active": d == current,
             "href": _day_href(d, today, root) if d.isoformat() in available else None}
            for d in brief_store.window(today)]


def _pager(today: date, available: set, current: date, root: str) -> Dict:
    """The nearest earlier and later days that have a brief (today's links to the front page)."""
    kept = sorted(date.fromisoformat(d) for d in available)
    earlier = [d for d in kept if d < current]
    later = [d for d in kept if d > current]
    return {"prev": {"label": _day_label(earlier[-1]), "href": _day_href(earlier[-1], today, root)} if earlier else None,
            "next": {"label": _day_label(later[0]), "href": _day_href(later[0], today, root)} if later else None}


def _week_page(week: Dict, names: List[str], base: str, ids: List[str]) -> Dict:
    """Template context for a saved week (or the preview); links checked again, colors from config."""
    def color(name) -> str:
        return PALETTE[names.index(name) % len(PALETTE)] if name in names else NEUTRAL_COLOR

    start, end = date.fromisoformat(week["start"]), date.fromisoformat(week["end"])
    days = []
    for d in week["days"]:
        lead = d.get("lead") if isinstance(d.get("lead"), dict) else None
        days.append({"label": week_store.label(date.fromisoformat(d["date"])), "lead": {
            "title": _text(lead.get("title")) or "Untitled", "link": safe_link(_text(lead.get("link"))),
            "source": _text(lead.get("source")), "section": _text(lead.get("section")),
            "color": color(lead.get("section")), "take": _text(lead.get("take")) or None} if lead else None})
    top = [{"title": _text(t.get("title")) or "Untitled", "link": safe_link(_text(t.get("link"))),
            "source": _text(t.get("source")), "section": _text(t.get("section")), "color": color(t.get("section")),
            "day": week_store.label(date.fromisoformat(t["date"])) if _text(t.get("date")) else ""}
           for t in week["top"]]
    url = SITE_URL + ("week/" if week.get("preview") else f"week/{week['week']}/")
    clean = dict(week, days=[{"date": d["date"], "lead": dict(d["lead"], link=x["lead"]["link"]) if x["lead"] else None}
                             for d, x in zip(week["days"], days)],
                 top=[dict(t, link=x["link"]) for t, x in zip(week["top"], top)])
    index = ids.index(week["week"]) if week["week"] in ids and not week.get("preview") else None
    nav = {}
    if index is not None:
        for key, other in (("prev", index - 1), ("next", index + 1)):
            if 0 <= other < len(ids):
                w = ids[other]
                nav[key] = {"href": f"{base}{w}/", "label": week_store.short_span(*_week_bounds(w))}
    title = "Week so far" if week.get("preview") else "Week in review"
    return {"heading": f"{title} · {week_store.span(start, end)}", "preview": bool(week.get("preview")),
            "days": days, "top": top, "text": week_store.plain_text(clean, url), "week_nav": nav, "page_url": url}


def newsletter_user(config: Dict) -> Optional[str]:
    """The Buttondown username from config.yaml `newsletter.buttondown`, or None when unset or blank."""
    user = (config.get("newsletter") or {}).get("buttondown")
    if user is None or user == "":
        return None
    if not isinstance(user, str) or not BUTTONDOWN_USER.match(user):
        raise ValueError(f"config.yaml: newsletter.buttondown must be a Buttondown username, got {user!r}")
    return user


def _picks(snap: Dict) -> List[Dict]:
    """The first card of each section, in section order, for the LinkedIn text and the feed summary."""
    picks = []
    for section in snap["sections"]:
        if section["cards"] and len(picks) < SHARE_PICKS:
            picks.append(dict(_clean(section["cards"][0]), section=section["name"]))
    return picks


def linkedin_text(snap: Dict, url: str) -> str:
    """A day's brief as plain text for pasting into a LinkedIn post."""
    day = date.fromisoformat(snap["date"])
    lines = [f"The Daily Brief · {day:%A, %B} {day.day}", ""]
    lead = snap.get("lead")
    if lead:
        lines.append(f"Story of the day: {_text(lead.get('title'))}")
        if _text(lead.get("take")):
            lines.append(lead["take"])
        if safe_link(_text(lead.get("link"))):
            lines.append(lead["link"])
        lines.append("")
    picks = _picks(snap)
    if picks:
        lines.append("Also worth your time:")
        lines += [f"• {p['title']} ({p.get('source') or p['section']}) {p['link'] or ''}".rstrip() for p in picks]
        lines.append("")
    lines.append(f"Full brief: {url}")
    return "\n".join(lines) + "\n"


def _feed_item(snap: Dict, take: Optional[str]) -> Dict:
    """One /brief.xml item: the lead, Mark's take and every card of the day as escaped HTML."""
    day = date.fromisoformat(snap["date"])
    lead = _clean(snap["lead"], images=()) if snap.get("lead") else None
    parts = []
    if lead:
        title = html.escape(lead["title"])
        parts.append(f'<p><a href="{html.escape(lead["link"])}">{title}</a></p>' if lead["link"] else f"<p>{title}</p>")
        if take or _text(snap["lead"].get("take")):
            parts.append(f"<p>Mark's take: {html.escape(take or snap['lead']['take'])}</p>")
    for section in snap["sections"]:
        cards = [_clean(c) for c in section["cards"] if safe_link(_text(c.get("link")))]
        if cards:
            parts.append(f"<h3>{html.escape(section['name'])}</h3><ul>" + "".join(
                f'<li><a href="{html.escape(c["link"])}">{html.escape(c["title"])}</a></li>' for c in cards) + "</ul>")
    heading = lead["title"] if lead else "The Daily Brief"
    return {"title": f"{day:%a, %b} {day.day}: {heading}", "link": f"{SITE_URL}brief/{snap['date']}/",
            "date": format_datetime(datetime(day.year, day.month, day.day, 6, tzinfo=timezone.utc)),
            "description": "".join(parts)}


def _share_image(out_dir: Path, page: Dict, iso: str) -> str:
    """Render share/<iso>.png for a brief page and return its absolute URL."""
    day = date.fromisoformat(iso)
    when = f"{day:%a, %b} {day.day}"
    lead = page.get("lead")
    share_card.render(out_dir / "share" / f"{iso}.png", lead["title"] if lead else "Security and AI engineering, every morning",
                      f"Story of the day · {when}" if lead else when, take=lead.get("take") if lead else None,
                      color=lead.get("color") or LEAD_COLOR if lead else LEAD_COLOR)
    return f"{SITE_URL}share/{iso}.png"


def _week_bounds(wid: str):
    year, week = wid.split("-W")
    monday = date.fromisocalendar(int(year), int(week), 1)
    return monday, monday + timedelta(days=6)


def _post_image(post: Dict) -> Optional[str]:
    """Absolute URL of a post's own share image (front matter `image`), or None for the site's default card."""
    image = post.get("image")
    if not image:
        return None
    path = SITE_DIR / image
    if not path.is_file():
        raise ValueError(f"posts: {post['slug']}: image {image} is not a file in site/")
    with Image.open(path) as picture:
        size = picture.size
    if size != SHARE_IMAGE_SIZE:
        raise ValueError(f"posts: {post['slug']}: image {image} is {size[0]}x{size[1]}, link previews need "
                         f"{SHARE_IMAGE_SIZE[0]}x{SHARE_IMAGE_SIZE[1]}")
    # Crawlers cache a preview image by URL, so the hash makes a redrawn card a new address.
    return f"{SITE_URL}{image}?v={hashlib.sha256(path.read_bytes()).hexdigest()[:10]}"


def _sorted_posts(posts: List[Dict]) -> List[Dict]:
    dated = sorted((p for p in posts if p.get("date")), key=lambda p: p["date"], reverse=True)
    return dated + [p for p in posts if not p.get("date")]


def _asset_url(root: str, name: str) -> str:
    """URL of a file in site/static with a content hash, so browsers refetch it when it changes."""
    digest = hashlib.sha256((SITE_DIR / "static" / name).read_bytes()).hexdigest()[:10]
    return f"{root}static/{name}?v={digest}"


def _post_href(post: Dict, root: str) -> str:
    return post["url"] if post["source"] == "medium" else root + post["url"]


def _rss_date(post: Dict) -> Optional[str]:
    if not post.get("date"):
        return None
    return format_datetime(datetime.strptime(post["date"], "%Y-%m-%d").replace(hour=12))


def build(feed: Dict[str, List[Dict]], posts: List[Dict], about_html: str,
          out_dir: Path, now: datetime, story=None, pulse: Optional[List[Dict]] = None,
          learn: Optional[Dict] = None, briefs: Optional[Dict[str, Dict]] = None, always_show: Iterable[str] = (),
          takes: Optional[Dict[str, str]] = None, events: Optional[Dict] = None,
          events_horizon: int = 90, today_brief: Optional[Dict] = None, weeks: Optional[Dict[str, Dict]] = None,
          week_preview: Optional[Dict] = None, newsletter: Optional[str] = None,
          archive: Optional[Dict[str, Dict]] = None) -> Dict:
    """Write the site and return today's brief snapshot. `story` is a src.story.Story for the lead, or None for
    no lead; `pulse` is src.pulse.collect's items, or None/[] to hide The Pulse; `learn` is src.learn.collect's
    videos (empty lists when unavailable), or None for no Learn page; `briefs` maps YYYY-MM-DD to earlier
    snapshots (src.briefs.load), each rendered at /brief/<date>/ like today's; `always_show` sections render
    even when empty, with a link to an earlier brief; `takes` is src.takes.load's
    date -> Mark's take, shown under that day's lead; `events` is src.events.collect's data (empty lists when
    unavailable), or None for no Events page; `today_brief` is today's snapshot if already made
    (brief_snapshot); `weeks` are the saved weeks (src.weeks.load) and `week_preview` the week so far, shown at
    /week/ only when no week is saved; `newsletter` is the Buttondown username for the signup form (newsletter_user).
    `archive` maps older days to their snapshots (src.briefs.archive): each keeps its /brief/<date>/ page and
    share/<date>.png but is left out of the day strip and /brief.xml. Every page is listed in /sitemap.xml."""
    env = Environment(loader=FileSystemLoader(SITE_DIR / "templates"), autoescape=True,
                      trim_blocks=True, lstrip_blocks=True)
    env.globals.update(post_href=_post_href, today=now.strftime("%A, %B %d, %Y"),
                       updated=now.strftime("%H:%M UTC"), site_url=SITE_URL,
                       cf_analytics_token=CF_ANALYTICS_TOKEN, learn_page=learn is not None,
                       events_page=events is not None, newsletter=newsletter,
                       asset=_asset_url)

    all_posts = _sorted_posts(posts)
    common = {"writing": all_posts[:WRITING_LIMIT]}

    listed = []

    def write(rel: str, template: str, sitemap: bool = True, **ctx) -> None:
        path = out_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        page_url = SITE_URL + rel.removesuffix("index.html")
        if sitemap and rel.endswith("index.html"):
            listed.append(page_url)
        path.write_text(env.get_template(template).render(**{**common, "page_url": page_url, **ctx}))

    names, today, takes, always_show = list(feed), now.date(), takes or {}, list(always_show)
    snap = today_brief or brief_snapshot(feed, story, pulse, now, take=takes.get(now.date().isoformat()),
                                         always=always_show)
    saved_weeks = dict(sorted((weeks or {}).items()))
    latest_week = week_store.latest(saved_weeks, week_preview)
    window = {d.isoformat() for d in brief_store.window(today)}
    pages = {d: b for d, b in (briefs or {}).items() if d in window}
    pages[today.isoformat()] = snap
    recent = set(pages)
    pages.update({d: b for d, b in (archive or {}).items() if d not in window})
    available = set(pages)
    videos = _learn(learn, now)
    radar = _events(events)

    def brief_context(iso: str, root: str) -> Dict:
        day = date.fromisoformat(iso)
        ctx = _brief_page(pages[iso], names, takes.get(iso), always_show,
                          _empty_link(day, today, available, root, latest_week is not None))
        resolved = dict(pages[iso], lead=dict(pages[iso]["lead"], take=ctx["lead"]["take"]) if ctx["lead"] else None)
        ctx["share_text"] = linkedin_text(resolved, f"{SITE_URL}brief/{iso}/")
        ctx["share_image"] = _share_image(out_dir, ctx, iso)
        return ctx

    front = brief_context(today.isoformat(), "")
    front["share_image"] = None  # link previews are cached per URL for days, so / keeps the fixed card
    write("index.html", "index.html", root="", page="feed", heading=f"Today · {now:%A, %B %d, %Y}",
          days=_days(today, available, today, ""), **front,
          pulse_color=PULSE_COLOR,
          learn_teaser=videos["top"][:LEARN_TEASER] if videos else [], learn_color=LEARN_COLOR,
          cfp_strip=radar["cfps"][:CFP_STRIP] if radar else [], events_color=EVENTS_COLOR,
          week_link=latest_week is not None)
    for iso, page in sorted(pages.items()):
        day, root = date.fromisoformat(iso), "../../"
        label = f"Brief · {day:%A, %B %d, %Y}"
        write(f"brief/{iso}/index.html", "index.html", sitemap=day != today, root=root, page="feed", heading=label,
              title_prefix=label,
              days=_days(today, available, day, root), pager=_pager(today, available, day, root),
              is_today=day == today, pulse_color=PULSE_COLOR, writing=[], **brief_context(iso, root),
              learn_teaser=[], learn_color=LEARN_COLOR, week_link=latest_week is not None)
    write("404.html", "404.html", root="/", page="")
    ids = list(saved_weeks)
    for wid, week in saved_weeks.items():
        write(f"week/{wid}/index.html", "week.html", root="../../", page="week", **_week_page(week, names, "../", ids))
    if latest_week is not None:
        # /week/ repeats the newest saved week (or shows the preview), so it stays out of the sitemap
        write("week/index.html", "week.html", sitemap=False, root="../", page="week",
              **_week_page(latest_week, names, "", ids))
    if radar is not None:
        ics_url = SITE_URL + "events/cfps.ics"
        write("events/index.html", "events.html", root="../", page="events", events=radar, events_color=EVENTS_COLOR,
              horizon_days=events_horizon, ics_url=ics_url, webcal_url="webcal://" + ics_url.split("://", 1)[1],
              filters=[{"id": "all", "label": "All"}] + [{"id": k, "label": v} for k, v in event_radar.CATEGORIES.items()])
        (out_dir / "events" / "cfps.ics").write_bytes(event_radar.ics(events.get("cfps") or [], now).encode("utf-8"))
    if videos is not None:
        write("learn/index.html", "learn.html", root="../", page="learn", learn=videos, learn_color=LEARN_COLOR)
    write("blog/index.html", "blog.html", root="../", page="blog", posts=all_posts)
    for post in all_posts:
        if post["source"] == "local":
            card = _post_image(post)
            write(f"blog/{post['slug']}/index.html", "post.html", root="../../", page="blog", post=post,
                  share_image=card, share_image_alt=post["title"] if card else None)
    write("about/index.html", "about.html", root="../", page="about", about_html=about_html)
    write("feed.xml", "feed.xml", site_url=SITE_URL, built=format_datetime(now),
          posts=[dict(p, link=p["url"] if p["source"] == "medium" else SITE_URL + p["url"],
                      rss_date=_rss_date(p)) for p in all_posts])
    write("brief.xml", "brief.xml", site_url=SITE_URL, built=format_datetime(now),
          items=[_feed_item(pages[iso], takes.get(iso)) for iso in sorted(recent, reverse=True)])
    urls = "".join(f"<url><loc>{html.escape(u)}</loc></url>\n" for u in listed)
    (out_dir / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n')
    (out_dir / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}sitemap.xml\n")

    shutil.copytree(SITE_DIR / "static", out_dir / "static", dirs_exist_ok=True)
    return snap
