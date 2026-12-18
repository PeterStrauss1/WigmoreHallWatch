"""Wigmore Hall ticket watcher - checks Wigmore's own sales API and pushes
an alert via ntfy.sh when tickets for the concert become available."""
import os, json, pathlib, datetime, urllib.request, http.cookiejar

URL = "https://www.wigmore-hall.org.uk/whats-on/202703051300"
PERFORMANCE_ID = 61572  # from the page's /booking/<id> link
BASE = "https://www.wigmore-hall.org.uk"
NTFY = os.environ.get("NTFY_TOPIC", "").strip()
STATE = pathlib.Path("state.txt")
LOG = pathlib.Path("log.txt")
LOG_KEEP = 5000  # keep the most recent lines only
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def check():
    # Same steps as a browser: open the page, start a session, ask the sales API
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    h = {"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9", "Referer": URL}
    op.open(urllib.request.Request(URL, headers=h), timeout=20).read()
    op.open(urllib.request.Request(BASE + "/api/v1/sessions", headers=h), timeout=20).read()
    req = urllib.request.Request(
        BASE + "/api/v1/performances/sales-information",
        data=json.dumps({"performanceIds": [PERFORMANCE_ID]}).encode(), method="POST",
        headers={**h, "Content-Type": "application/json", "Accept": "application/json"})
    info = json.loads(op.open(req, timeout=20).read())[0]
    print("API says:", json.dumps(info))
    seats = info.get("totalAvailableSeatsForConstituent", 0)
    detail = f"isSoldOut={info.get('isSoldOut')} seats={seats}"
    if not info.get("isSoldOut") or seats > 0:
        return "AVAILABLE", detail
    return "SOLD_OUT", detail


def notify(title, body, urgent=False):
    print("NOTIFY:", title, "-", body)
    if not NTFY:
        print("(no NTFY_TOPIC secret set, skipping push)")
        return
    urllib.request.urlopen(urllib.request.Request(
        "https://ntfy.sh/" + NTFY, data=body.encode(),
        headers={"Title": title, "Priority": "urgent" if urgent else "default",
                 "Click": URL, "Tags": "musical_note"}), timeout=10)


def main():
    if os.environ.get("TEST_ALERT") == "true":
        notify("Wigmore watcher test", "Test alert - notifications are working.")
    try:
        state, detail = check()
    except Exception as e:
        print("Check failed:", repr(e))
        state, detail = "ERROR", repr(e)[:150]
    prev = STATE.read_text().strip() if STATE.exists() else "NEW"
    print(f"previous: {prev}  now: {state}")
    if state == "AVAILABLE":
        # Repeat every run while available, so you can't miss it
        notify("TICKETS AVAILABLE - Renee Fleming, Wigmore Hall",
               "A ticket has come back. Tap to book now.", urgent=True)
    elif state != prev:
        if prev == "NEW":
            notify("Wigmore watcher is running", f"First check done. Status: {state}")
        elif state == "ERROR":
            notify("Wigmore watcher can't reach the site",
                   "The check failed (blocked or site changed). Check manually.")
        else:
            notify(f"Wigmore status: {state}", f"Now {state}.")
    STATE.write_text(state + "\n")
    write_log(state, prev, detail)


def write_log(state, prev, detail):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    trigger = os.environ.get("GITHUB_EVENT_NAME", "local")
    line = f"{now} | {trigger:<17} | {state:<9} | was {prev:<9} | {detail}"
    lines = LOG.read_text().splitlines() if LOG.exists() else [
        "time | started by | status | previous | details"]
    lines.append(line)
    LOG.write_text("\n".join(lines[:1] + lines[1:][-LOG_KEEP:]) + "\n")
    print("LOG:", line)


if __name__ == "__main__":
    main()
