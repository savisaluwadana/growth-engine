"""The numbers for the dashboard. The results table holds totals per post and day; this turns them into what was new each day."""
from datetime import date

DAYS = 180  # 90 days, and the 90 before them to compare with
COLUMNS = ("Views", "Clicks", "Replies", "Likes")


def ago(text, today):
    try:
        return (today - date.fromisoformat((text or "")[:10])).days
    except ValueError:
        return None


def gains(results, today):
    """What each post gained: [days ago, post, views, clicks, replies, likes]. Days without a measurement count on the next one."""
    by_post, out = {}, []
    for r in results:
        when = ago(r["Measured on"], today)
        if when is not None and when >= 0:
            by_post.setdefault(r["Content"][0]["id"] if r["Content"] else f"r{r['id']}", []).append((when, r))
    first = {}
    for post, measured in by_post.items():
        before = dict.fromkeys(COLUMNS, 0)
        for when, r in sorted(measured, key=lambda m: -m[0]):
            first.setdefault(post, when)
            now = {c: max(before[c], float(r[c] or 0)) for c in COLUMNS}  # networks sometimes correct a number down
            new = [now[c] - before[c] for c in COLUMNS]
            before = now
            if any(new) and when < DAYS:
                out.append([when, post, *new])
    return out, first


def of_brand(rows, brand_id):
    return [r for r in rows if [b["id"] for b in r["Brand"]] == [brand_id]]


def workspace(tables, brand_id, thumbs):
    """Everything one workspace needs. The page adds it up for the days you choose."""
    today = date.today()
    new, first = gains(of_brand(tables["results"], brand_id), today)
    content = {c["id"]: c for c in of_brand(tables["content"], brand_id)}
    briefs = {b["id"]: b for b in of_brand(tables["briefs"], brand_id)}
    titles = {(r["Content"][0]["id"] if r["Content"] else f"r{r['id']}"): r["Title"] for r in of_brand(tables["results"], brand_id)}
    posts = {}
    for post, when in first.items():
        row = content.get(post)
        brief = briefs.get(row["Brief"][0]["id"]) if row and row["Brief"] else None
        posts[post] = {"title": brief["Title"] if brief else titles[post], "first": when, "files": thumbs(brief)[:1] if brief else [],
                       "channel": row["Channel"][0]["value"].split(":")[-1] if row and row["Channel"] else "",
                       "format": ((brief["Format"] or {}).get("value") or "text") if brief else ""}
    return {"today": today.isoformat(), "gains": new, "posts": posts}


def ventures(tables, brands):
    """The last 30 days of every workspace next to each other."""
    today, out = date.today(), []
    for brand in brands:
        new, first = gains(of_brand(tables["results"], brand["id"]), today)
        days = [0] * 30
        for when, _, views, *_ in new:
            if when < 30:
                days[29 - when] += views
        out.append({"slug": brand["slug"], "name": brand["name"], "days": days, "views": sum(days), "before": sum(g[2] for g in new if 30 <= g[0] < 60),
                    "clicks": sum(g[3] for g in new if g[0] < 30), "live": sum(w < 30 for w in first.values()),
                    "leads": len(of_brand(tables["leads"], brand["id"]))})
    return out
