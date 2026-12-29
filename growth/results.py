"""Copies views, clicks and likes from Postiz to our own table, once a day for each published post."""
import json
from datetime import date, datetime, timedelta, timezone

from .http import HttpError, request

DAYS = 45  # stop following a post after this long
COLUMNS = {"Views": ("views", "video views", "impressions", "reach"), "Clicks": ("clicks", "link clicks", "url link clicks"),
           "Replies": ("comments", "replies"), "Likes": ("likes", "reactions", "favorites")}


def amount(metric):
    points = [float(p.get("total") or 0) for p in metric.get("data", [])]
    if metric.get("total") not in (None, ""):
        return float(metric["total"])
    return (points[-1] if metric.get("aggregation") == "latest" else sum(points)) if points else 0


def run(settings, rows):
    today, saved = date.today().isoformat(), 0
    known = {r["Key"]: r["id"] for r in rows.list("results")}
    for post in rows.list("content"):
        made = post["Drafted at"]
        if not post["Postiz post ID"] or not made or \
                datetime.fromisoformat(made.replace("Z", "+00:00")) < datetime.now(timezone.utc) - timedelta(days=DAYS):
            continue
        try:
            metrics = request("GET", f"{settings.postiz_url}/analytics/post/{post['Postiz post ID']}", params={"date": 30},
                              headers={"Authorization": settings.need("POSTIZ_API_KEY")})
        except HttpError as error:
            if error.status in (401, 429):
                raise
            continue
        if not isinstance(metrics, list) or not metrics:  # not published yet, or the network gives no numbers
            continue
        numbers = {str(m.get("label", "")).lower(): amount(m) for m in metrics}
        values = {c: next((round(numbers[n]) for n in names if n in numbers), None) for c, names in COLUMNS.items()}
        title = (post["Brief"][0]["value"] if post["Brief"] else post["Key"]) + f" ({post['Channel'][0]['value'] if post['Channel'] else ''})"
        key = f"{post['Key']}|{today}"
        values.update({"Title": title, "Key": key, "Brand": [b["id"] for b in post["Brand"]], "Content": [post["id"]],
                       "Measured on": today, "All numbers": json.dumps(numbers)})
        rows.change("results", known[key], values) if key in known else rows.add("results", values)
        saved += 1
    return saved
