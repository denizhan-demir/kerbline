import queue
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import requests
from timezonefinder import TimezoneFinder

NATIONALITY_CODES = {
    "British": "GB", "Dutch": "NL", "Monegasque": "MC", "Spanish": "ES",
    "Mexican": "MX", "Australian": "AU", "French": "FR", "German": "DE",
    "Finnish": "FI", "Canadian": "CA", "Thai": "TH", "Japanese": "JP",
    "Danish": "DK", "Chinese": "CN", "American": "US", "Italian": "IT",
    "New Zealander": "NZ", "Argentine": "AR", "Argentinian": "AR",
    "Brazilian": "BR", "Russian": "RU", "Polish": "PL",
    "Austrian": "AT", "Swiss": "CH", "Belgian": "BE", "Indian": "IN",
}

COUNTRY_CODES = {
    "Australia": "AU", "Austria": "AT", "Azerbaijan": "AZ", "Bahrain": "BH",
    "Belgium": "BE", "Brazil": "BR", "Canada": "CA", "China": "CN",
    "France": "FR", "Germany": "DE", "Hungary": "HU", "Italy": "IT",
    "Japan": "JP", "Malaysia": "MY", "Mexico": "MX", "Monaco": "MC",
    "Netherlands": "NL", "Portugal": "PT", "Qatar": "QA", "Russia": "RU",
    "Saudi Arabia": "SA", "Singapore": "SG", "Spain": "ES", "Turkey": "TR",
    "Türkiye": "TR", "UAE": "AE", "UK": "GB", "United Kingdom": "GB",
    "USA": "US", "United States": "US",
}

cache = {}
tf = TimezoneFinder()

# Time between two requests to the same site. Jolpica (F1) allows 4 a second;
# the MotoGP and WorldSBK APIs are fine with more.
REQUEST_GAP = {"api.jolpi.ca": 0.25}
DEFAULT_GAP = 0.1
rate_lock = threading.Lock()
last_request_at = {}
# After a "too many requests" (429) we leave that site alone for a minute. Only that site.
blocked_until = {}

# Old data that needs refreshing waits here; one background worker fetches it.
refresh_queue = queue.Queue()
queued = set()
queued_lock = threading.Lock()
worker_started = False


def to_flag(code):
    result = ""
    for letter in code:
        result += chr(0x1F1E6 + ord(letter) - ord("A"))
    return result


def flag_for_nationality(nationality):
    return to_flag(NATIONALITY_CODES.get(nationality, ""))


def flag_for_country(country):
    return to_flag(COUNTRY_CODES.get(country, ""))


def timezone_at(lat, lng):
    return tf.timezone_at(lng=lng, lat=lat) or ""


def wait_for_rate_limit(host):
    gap = REQUEST_GAP.get(host, DEFAULT_GAP)
    with rate_lock:
        elapsed = time.monotonic() - last_request_at.get(host, 0.0)
        if elapsed < gap:
            time.sleep(gap - elapsed)
        last_request_at[host] = time.monotonic()


def fetch(url):
    # Asks the API, keeps the answer in the cache and returns it. Raises an error when it fails.
    host = urlsplit(url).netloc
    if datetime.now() < blocked_until.get(host, datetime.min):
        raise RuntimeError("API rate limit reached, waiting")
    print(f"Fetching {url}")
    wait_for_rate_limit(host)
    response = requests.get(url, timeout=10)
    if response.status_code == 429:
        blocked_until[host] = datetime.now() + timedelta(minutes=1)
    response.raise_for_status()
    data = response.json()
    cache[url] = {"data": data, "at": datetime.now()}
    return data


def refresh_worker():
    while True:
        url = refresh_queue.get()
        try:
            fetch(url)
        except (requests.RequestException, RuntimeError, ValueError):
            # The old data stays; we try again the next time someone needs it.
            print(f"Refresh failed: {url}")
        finally:
            with queued_lock:
                queued.discard(url)


def refresh_later(url):
    global worker_started
    with queued_lock:
        if url in queued:
            return
        queued.add(url)
        if not worker_started:
            threading.Thread(target=refresh_worker, daemon=True).start()
            worker_started = True
    refresh_queue.put(url)


def get_cached(url, max_age):
    cached = cache.get(url)
    if cached is not None:
        if datetime.now() - cached["at"] > max_age:
            # Old but fine for now: answer straight away and fetch the new version in the background,
            # so the next visitor gets it. Nobody has to wait for the API.
            refresh_later(url)
        return cached["data"]
    # Never fetched before (for example right after a restart): only this time we have to wait.
    try:
        return fetch(url)
    except requests.RequestException:
        print("API request failed")
        raise


def make_session(name, date, time_str=None):
    when = datetime.fromisoformat(date + "T" + (time_str or "23:59:59Z"))
    return {
        "name": name,
        "when": when,
        "utc": when.isoformat(),
        "date": when.strftime("%d/%m/%Y"),
        "tbc": time_str is None,
    }


def add_statuses(races, season):
    now = datetime.now(timezone.utc)
    mark_next = season == now.year
    next_found = False
    for race in races:
        if race["main"]["when"] < now:
            race["status"] = "done" if mark_next else "past"
        elif mark_next and not next_found:
            race["status"] = "next"
            next_found = True
        else:
            race["status"] = "upcoming"
    return races


def add_percentages(rows):
    if not rows:
        return rows
    leader = max(float(row["points"]) for row in rows)
    for row in rows:
        row["pct"] = round(float(row["points"]) / leader * 100, 1) if leader > 0 else 0
    return rows
