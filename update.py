"""Find upcoming BJJ competitions with Claude web search and build site/index.html."""
import datetime as dt, html, json, pathlib, re, sys

REGION = "Norway first, then the rest of Europe, plus the major IBJJF, ADCC and AJP events worldwide"
MODEL = "claude-sonnet-5-6"
MIN_EVENTS = 5  # fewer than this means a bad run: keep yesterday's site


def fetch(today, end):
    import anthropic
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    messages = [{"role": "user", "content":
        f"Search the web for Brazilian Jiu-Jitsu competitions from {today} to {end}. Scope: {REGION}. "
        "Prefer organiser and federation pages. Include only events whose exact date you saw in a result. "
        "End your answer with a JSON array inside <events></events>. Each item has name, start, end "
        "(YYYY-MM-DD), city, country and url (copied exactly from a search result)."}]
    seen = set()
    for _ in range(5):
        r = client.messages.create(
            model=MODEL, max_tokens=16000, messages=messages,
            tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 15}])
        for block in r.content:
            if block.type == "web_search_tool_result" and isinstance(block.content, list):
                seen.update(x.url for x in block.content)
        if r.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": r.content})
    if r.stop_reason != "end_turn":
        sys.exit(f"Run did not finish: {r.stop_reason}")
    text = "".join(b.text for b in r.content if b.type == "text")
    found = re.search(r"<events>(.*?)</events>", text, re.S)
    if not found:
        sys.exit("No event list in the answer")
    return json.loads(found.group(1)), seen


def clean(events, seen, today, end):
    """Drop anything malformed, out of range, duplicated or without a real source link."""
    good = {}
    for e in events:
        try:
            start, stop = (dt.date.fromisoformat(e[k]) for k in ("start", "end"))
            if stop >= today and start <= end and start <= stop and e["url"] in seen \
                    and e["url"].startswith("https://"):
                item = {k: str(e[k]) for k in ("name", "city", "country", "url")}
                good[(item["name"].lower(), start)] = (start, stop, item)
        except (KeyError, TypeError, ValueError):
            continue
    return [good[k] for k in sorted(good, key=lambda k: k[1])]


def page(events, today):
    esc = html.escape
    rows = "".join(
        f'<li><b>{a:%d %b %Y}{"" if a == b else f" to {b:%d %b}"}</b><br>'
        f'<a href="{esc(e["url"])}">{esc(e["name"])}</a><br>{esc(e["city"])}, {esc(e["country"])}</li>'
        for a, b, e in events)
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BJJ competitions</title>
<style>:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui,sans-serif;max-width:40rem;margin:auto;padding:1rem}}
ul{{list-style:none;padding:0}}li{{padding:.8rem 0;border-bottom:1px solid gray}}input{{font:inherit;width:100%}}</style>
<h1>BJJ competitions, next 6 months</h1>
<p>Updated {today:%d %B %Y}. Collected automatically, so check the organiser's page before booking.</p>
<input type="search" placeholder="Search name, city or country" aria-label="Search"
 oninput="for(const l of document.querySelectorAll('li'))l.hidden=!l.textContent.toLowerCase().includes(this.value.toLowerCase())">
<ul>{rows}</ul></html>"""


def main():
    today = dt.date.today()
    end = today + dt.timedelta(days=183)
    events = clean(*fetch(today, end), today, end)
    if len(events) < MIN_EVENTS:
        sys.exit(f"Only {len(events)} valid events: not replacing the site")
    out = pathlib.Path("site")
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(page(events, today), encoding="utf-8")
    print(f"Wrote {len(events)} events")


if __name__ == "__main__":
    main()
