import os
import threading
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, unquote

from flask import Flask, abort, jsonify, make_response, redirect, render_template, request, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

import champions
import f1
import ics
import motogp
import people
import predict
import season_results
import tour
import wsbk
from core import add_statuses

app = Flask(__name__)
# Render sits in front of the app; this makes links use https:// on the live site.
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
# Browsers keep CSS, JS, fonts and icons for a week instead of asking again on every page.
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = timedelta(days=7)


@app.url_defaults
def static_version(endpoint, values):
    # "style.css?v=1764456000": the number changes when the file changes (every deploy),
    # so after an update browsers fetch the new file instead of the week-old copy.
    if endpoint == "static" and "filename" in values:
        try:
            values["v"] = int(os.stat(os.path.join(app.static_folder, values["filename"])).st_mtime)
        except OSError:
            pass

# f1 and wsbk are files (modules), the MotoGP classes are objects of one class.
# The rest of the app doesn't care: it only reads ID, NAME, get_races() and so on.
SERIES = {}
for item in (f1, motogp.MOTOGP, motogp.MOTO2, motogp.MOTO3, wsbk):
    SERIES[item.ID] = item
DEFAULT_SERIES = f1.ID

# How far ahead the calendar feed loads every session of MotoGP and WorldSBK rounds.
FEED_DETAIL_WINDOW = timedelta(days=45)
FEED_DETAIL_ROUNDS = 3

# The home page's "This week": every session of every series in the next 7 days.
WEEK_AHEAD = timedelta(days=7)
# Practice sessions are hidden at first (there's a button to show them).
PRACTICE_WORDS = ("Practice", "Warm Up", "Qualifying 1", "FP")

MANIFEST = {
    "name": "Kerbline",
    "short_name": "Kerbline",
    "description": "F1, MotoGP, Moto2, Moto3 and WorldSBK calendars, results and standings",
    "start_url": "/",
    "scope": "/",
    "display": "standalone",
    "background_color": "#0e0f14",
    "theme_color": "#0e0f14",
    "icons": [
        {"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
        {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}

TRANSLATIONS = {
    "en": {
        "site_name": "Kerbline",
        "home": "Home",
        "share_home": "F1, MotoGP, Moto2, Moto3 and WorldSBK in one place: the next races with countdowns, every session in your time zone, results and standings.",
        "share_calendar": "The {series} {season} calendar: every session in your time zone, results and Kerbline's prediction for the next race.",
        "share_standings": "{series} {season} standings: drivers, teams and the title fight, round by round.",
        "share_driver": "{name}, {team}: P{position} with {points} points in {series} {season}.",
        "up_next": "Up next",
        "this_weekend": "This weekend",
        "no_next": "The next season's calendar isn't out yet.",
        "open_calendar": "Full calendar",
        "calendar": "Calendar",
        "standings": "Standings",
        "drivers": "Drivers",
        "teams": "Teams",
        "wins": "Wins",
        "series": "Series",
        "next_race": "Next race",
        "round": "Round",
        "days": "days",
        "hours": "hrs",
        "minutes": "min",
        "seconds": "sec",
        "rider": "Rider",
        "riders": "Riders",
        "disclaimer": "Unofficial fan project, not affiliated with Formula 1, MotoGP, WorldSBK or their rights holders. F1 data: Jolpica-F1. MotoGP data: motogp.com. WorldSBK data: worldsbk.com.",
        "your_time": "Your time",
        "track_time": "Track time",
        "tz_yours": "Times in your time zone",
        "tz_track": "Times in each circuit's local time",
        "add_to_calendar": "Add to calendar",
        "apple_calendar": "Apple Calendar (iPhone, Mac)",
        "google_calendar": "Google Calendar",
        "copy_link": "Copy calendar link",
        "copied": "Link copied!",
        "calendar_help": "Every session goes into your calendar and updates by itself when times change.",
        "not_available": "The {season} calendar isn't available yet.",
        "no_standings": "Standings for {season} aren't available yet.",
        "see_final_standings": "See the {season} final standings",
        "see_calendar": "See the {season} calendar",
        "unavailable": "Data is unavailable right now. Please try again later.",
        "loading": "Loading results…",
        "next": "NEXT",
        "live": "Live",
        "teammate_title": "Against the teammate",
        "races_ahead": "Ahead in races",
        "points_full": "Points",
        "tbc": "TBC",
        "sprint_qualifying": "Sprint Qualifying",
        "sprint_winner": "Sprint winner",
        "qualifying": "Qualifying",
        "race": "Race",
        "full_result": "Full race result",
        "pos": "Pos",
        "driver": "Driver",
        "team": "Team",
        "time": "Time / Status",
        "points": "Pts",
        "manufacturer": "Manufacturer",
        "manufacturers": "Manufacturers",
        "season": "Season",
        "completed": "Completed races",
        "schedule": "Schedule",
        "results": "Results",
        "close": "Close",
        "results_later": "Results show up here once the sessions are done.",
        "next_session": "Next session",
        "leader": "Leader",
        "read_more": "Read more on Wikipedia",
        "read_more_en": "Read more on Wikipedia",
        "born": "Born",
        "birthplace": "Birthplace",
        "age": "age {age}",
        "photo": "Photo",
        "no_info": "No extra info found for this driver.",
        "fav_add": "Add to favourites",
        "fav_on": "Your favourite",
        "favourite": "Your favourite",
        "title_fight": "Title fight",
        "chart_loading": "Drawing the chart…",
        "chart_slow": "The first time this can take a little while.",
        "no_races_yet": "No races finished yet this season.",
        "driver_page": "Driver page",
        "points_by_round": "Points per round",
        "season_results": "Race by race",
        "gap_to_leader": "Behind leader",
        "podiums": "Podiums",
        "best_finish": "Best finish",
        "career": "Career",
        "starts": "Races",
        "poles": "Poles",
        "titles": "Titles",
        "about": "About",
        "Sprint": "Sprint",
        "champion": "Champion",
        "world_champion": "{season} World Champion",
        "constructors_champion": "{season} Constructors' Champion",
        "teams_champion": "{season} Teams' Champion",
        "manufacturers_champion": "{season} Manufacturers' Champion",
        "clinched_early": "Title sealed with {n} rounds to go",
        "clinched_one": "Title sealed with one round to go",
        "celebrate_again": "Celebrate again",
        "tap_to_close": "Tap anywhere to close",
        "this_week": "This week",
        "this_week_help": "Every series, in one list",
        "all_sessions": "Show practice too",
        "key_sessions": "Main sessions only",
        "prediction": "Kerbline prediction",
        "prediction_short": "Prediction",
        "who_wins": "Who wins?",
        "basis_form": "Based on form and the season so far",
        "basis_grid": "Updated after qualifying",
        "record": "This season: the favourite won {hits} of {races} races",
        "record_past": "In {season} the favourite won {hits} of {races} races",
        "just_for_fun": "Just for fun, not a sure thing.",
        "our_pick": "Kerbline's pick",
        "called_it": "Called it",
        "winner_was": "Winner: {name}",
        "prediction_pending": "Working out the prediction… the first time takes up to a minute.",
        "rain_chance": "☔ {n}% chance of rain",
        "dry_expected": "☀️ Dry expected",
        "track_street": "Street circuit",
        "track_fast": "Fast track",
        "track_technical": "Twisty track",
        "track_balanced": "All-round track",
        "how_it_works": "What does it look at?",
        "factors": [
            "The driver's form in the last 5 races",
            "Their points and wins this season",
            "How fast their car (or bike) is right now",
            "F1: how the car does on this kind of track · bikes: how the bike did here last year",
            "The driver's own record at this circuit",
            "The weather forecast and how they do in wet races",
            "After qualifying: the starting grid",
        ],
        "weather_credit": "Weather data",
    },
    "tr": {
        "site_name": "Kerbline",
        "home": "Ana sayfa",
        "share_home": "F1, MotoGP, Moto2, Moto3 ve WorldSBK tek yerde: geri sayımlı sıradaki yarışlar, senin saatinle tüm seanslar, sonuçlar ve puan durumu.",
        "share_calendar": "{series} {season} takvimi: senin saatinle tüm seanslar, sonuçlar ve sıradaki yarış için Kerbline tahmini.",
        "share_standings": "{series} {season} puan durumu: sürücüler, takımlar ve tur tur şampiyonluk yarışı.",
        "share_driver": "{name}, {team}: {series} {season} sezonunda {points} puanla P{position}.",
        "up_next": "Sıradaki yarışlar",
        "this_weekend": "Bu hafta sonu",
        "no_next": "Gelecek sezonun takvimi henüz açıklanmadı.",
        "open_calendar": "Tüm takvim",
        "calendar": "Takvim",
        "standings": "Puan Durumu",
        "drivers": "Pilotlar",
        "teams": "Takımlar",
        "wins": "Galibiyet",
        "series": "Seriler",
        "next_race": "Sıradaki yarış",
        "round": "Tur",
        "days": "gün",
        "hours": "saat",
        "minutes": "dk",
        "seconds": "sn",
        "rider": "Pilot",
        "riders": "Pilotlar",
        "disclaimer": "Resmi olmayan bir hayran projesidir; Formula 1, MotoGP, WorldSBK veya hak sahipleriyle bağlantısı yoktur. F1 verisi: Jolpica-F1. MotoGP verisi: motogp.com. WorldSBK verisi: worldsbk.com.",
        "your_time": "Senin saatin",
        "track_time": "Pist saati",
        "tz_yours": "Saatler senin saat dilimine göre",
        "tz_track": "Saatler her pistin yerel saatine göre",
        "add_to_calendar": "Takvime ekle",
        "apple_calendar": "Apple Takvim (iPhone, Mac)",
        "google_calendar": "Google Takvim",
        "copy_link": "Takvim linkini kopyala",
        "copied": "Link kopyalandı!",
        "calendar_help": "Bütün seanslar takvimine eklenir, saatler değişirse kendiliğinden güncellenir.",
        "not_available": "{season} takvimi henüz mevcut değil.",
        "no_standings": "{season} puan durumu henüz mevcut değil.",
        "see_final_standings": "{season} sezonunun final puan durumuna bak",
        "see_calendar": "{season} takvimine bak",
        "unavailable": "Verilere şu anda ulaşılamıyor. Lütfen daha sonra tekrar dene.",
        "loading": "Sonuçlar yükleniyor…",
        "next": "SIRADAKİ",
        "live": "Canlı",
        "teammate_title": "Takım arkadaşına karşı",
        "races_ahead": "Yarışta önde",
        "points_full": "Puan",
        "tbc": "Açıklanacak",
        "sprint_qualifying": "Sprint Sıralama",
        "sprint_winner": "Sprint kazananı",
        "qualifying": "Sıralama",
        "race": "Yarış",
        "full_result": "Tüm yarış sonucu",
        "pos": "Sıra",
        "driver": "Pilot",
        "team": "Takım",
        "time": "Süre / Durum",
        "points": "Puan",
        "Practice 1": "1. Antrenman",
        "Practice 2": "2. Antrenman",
        "Practice 3": "3. Antrenman",
        "Sprint Qualifying": "Sprint Sıralama",
        "Qualifying": "Sıralama",
        "Race": "Yarış",
        "Free Practice 1": "1. Serbest Antrenman",
        "Free Practice 2": "2. Serbest Antrenman",
        "Practice": "Antrenman",
        "Qualifying 1": "Sıralama 1",
        "Qualifying 2": "Sıralama 2",
        "Warm Up": "Isınma",
        "Free Practice 3": "3. Serbest Antrenman",
        "Race 1": "1. Yarış",
        "Race 2": "2. Yarış",
        "Superpole Race": "Superpole Yarışı",
        "manufacturer": "Marka",
        "manufacturers": "Markalar",
        "season": "Sezon",
        "completed": "Tamamlanan yarışlar",
        "schedule": "Program",
        "results": "Sonuçlar",
        "close": "Kapat",
        "results_later": "Sonuçlar seanslar bitince burada görünecek.",
        "next_session": "Sıradaki seans",
        "leader": "Lider",
        "read_more": "Wikipedia'da devamını oku",
        "read_more_en": "İngilizce Wikipedia'da oku",
        "born": "Doğum tarihi",
        "birthplace": "Doğum yeri",
        "age": "{age} yaşında",
        "photo": "Fotoğraf",
        "no_info": "Bu pilot hakkında ek bilgi bulunamadı.",
        "fav_add": "Favorilere ekle",
        "fav_on": "Favori pilotun",
        "favourite": "Favorin",
        "title_fight": "Şampiyonluk yarışı",
        "chart_loading": "Grafik çiziliyor…",
        "chart_slow": "İlk açılışta biraz sürebilir.",
        "no_races_yet": "Bu sezon henüz biten yarış yok.",
        "driver_page": "Pilot sayfası",
        "points_by_round": "Tur tur puanlar",
        "season_results": "Yarış yarış sonuçlar",
        "gap_to_leader": "Lidere fark",
        "podiums": "Podyum",
        "best_finish": "En iyi sonuç",
        "career": "Kariyer",
        "starts": "Yarış",
        "poles": "Pole",
        "titles": "Şampiyonluk",
        "about": "Hakkında",
        "Sprint": "Sprint",
        "champion": "Şampiyon",
        "world_champion": "{season} Dünya Şampiyonu",
        "constructors_champion": "{season} Takımlar Şampiyonu",
        "teams_champion": "{season} Takımlar Şampiyonu",
        "manufacturers_champion": "{season} Markalar Şampiyonu",
        "clinched_early": "Şampiyonluk {n} tur kala kesinleşti",
        "clinched_one": "Şampiyonluk 1 tur kala kesinleşti",
        "celebrate_again": "Tekrar kutla",
        "tap_to_close": "Kapatmak için dokun",
        "this_week": "Bu hafta",
        "this_week_help": "Bütün seriler tek listede",
        "all_sessions": "Antrenmanları da göster",
        "key_sessions": "Sadece önemli seanslar",
        "prediction": "Kerbline tahmini",
        "prediction_short": "Tahmin",
        "who_wins": "Kim kazanır?",
        "basis_form": "Form ve sezon performansına göre",
        "basis_grid": "Sıralamadan sonra güncellendi",
        "record": "Bu sezon isabet: {hits}/{races} yarış",
        "record_past": "{season} isabeti: {hits}/{races} yarış",
        "just_for_fun": "Eğlence için, kesin bilgi değil.",
        "our_pick": "Kerbline'ın favorisi",
        "called_it": "Tuttu",
        "winner_was": "Kazanan: {name}",
        "prediction_pending": "Tahmin hesaplanıyor… ilk seferde bir dakika kadar sürebilir.",
        "rain_chance": "☔ Yağmur ihtimali %{n}",
        "dry_expected": "☀️ Kuru hava bekleniyor",
        "track_street": "Sokak pisti",
        "track_fast": "Hızlı pist",
        "track_technical": "Virajlı pist",
        "track_balanced": "Dengeli pist",
        "how_it_works": "Neye bakıyor?",
        "factors": [
            "Pilotun son 5 yarıştaki formu",
            "Bu sezonki puanları ve galibiyetleri",
            "Aracının (ya da motosikletinin) şu anki hızı",
            "F1: aracın bu tip pistlerdeki performansı · motosiklet: geçen yıl bu pistteki performansı",
            "Pilotun bu pistteki geçmişi",
            "Hava tahmini ve ıslak yarışlardaki sonuçları",
            "Sıralamadan sonra: start sırası",
        ],
        "weather_credit": "Hava durumu verisi",
    },
}


def get_lang():
    lang = request.args.get("lang") or request.cookies.get("lang")
    if lang not in TRANSLATIONS:
        lang = request.accept_languages.best_match(["en", "tr"]) or "en"
    return lang


def get_series(series_id):
    series = SERIES.get(series_id)
    if series is None:
        abort(404)
    return series


@app.template_filter("slug")
def slug_filter(name):
    # In templates: {{ row.name | slug }} -> "max-verstappen", used in driver page links.
    return season_results.slugify(name)


def cache_for(season):
    # Old seasons don't change, the current one does.
    if season < datetime.now().year:
        return "public, max-age=86400"
    return "public, max-age=600"


# ---------- Which season the menus open ----------
# Usually this year. But from New Year until the first race this year's standings are still
# empty, and a series may not have published its new calendar yet. Then the menus open last
# year instead, so people get last season's final standings rather than an empty page.

SHOWN_FOR = timedelta(minutes=10)
shown_cache = {}   # (series id, page, year) -> (season, when it was worked out)


def season_shown(series, page):
    year = datetime.now().year
    key = (series.ID, page, year)
    cached = shown_cache.get(key)
    if cached and datetime.now() - cached[1] < SHOWN_FOR:
        return cached[0]
    try:
        if page == "standings":
            has_data = bool(series.get_standings(year)["drivers"])
        else:
            has_data = bool(series.get_races(year))
    except Exception:
        return year
    season = year if has_data else year - 1
    shown_cache[key] = (season, datetime.now())
    return season


def menu_season(series, page, season=None):
    # The season a "Calendar" or "Standings" link opens. On the current pages (this year, or
    # last year standing in for it) the links follow season_shown, so from last season's final
    # standings "Calendar" still opens the new season. Browsing an older season, they stay in it.
    if not isinstance(season, int):
        season = None
    current = {season_shown(series, "calendar"), season_shown(series, "standings")}
    if season is None or season in current:
        return season_shown(series, page)
    return season


def get_seasons(series, season):
    this_year = datetime.now().year
    if season < series.FIRST_SEASON or season > this_year + 1:
        abort(404)
    return list(range(series.FIRST_SEASON, this_year + 2))


@app.after_request
def security_headers(response):
    # Small safety rules the browser follows on every page:
    # don't guess file types, don't let other sites show Kerbline inside a frame,
    # and only send our domain name (not the full link) when someone clicks out to another site.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


def error_page(lang):
    t = TRANSLATIONS[lang]
    return f"<h1>{t['site_name']}</h1><p>{t['unavailable']}</p>", 503


def render_page(template, lang, **context):
    html = render_template(
        template,
        lang=lang,
        t=TRANSLATIONS[lang],
        series_list=list(SERIES.values()),
        default_series=SERIES[DEFAULT_SERIES],
        this_year=datetime.now().year,
        season_shown=season_shown,
        menu_season=menu_season,
        live=live_for(lang),
        # The intro tour for this page (texts in tour.py, shown by static/tour.js).
        tour=tour.tour_for(context.get("page"), lang),
        **context,
    )
    response = make_response(html)
    response.set_cookie("lang", lang, max_age=60 * 60 * 24 * 365)
    return response


def find_champions(series, season, standings, t):
    # Who has the title for sure, with the text and confetti colours for the celebration.
    result = {"drivers": None, "groups": {}}
    try:
        found = champions.find(series, season, standings)
    except Exception:
        app.logger.exception("Could not work out the champions")
        return result

    left = found["rounds_left"]
    if left == 1:
        sub = t["clinched_one"]
    elif left > 1:
        sub = t["clinched_early"].format(n=left)
    else:
        sub = ""

    def item(kind, row, title_key):
        return {"kind": kind, "row": row, "title": t[title_key].format(season=season), "sub": sub,
                "colors": champions.palette(row.get("color"))}

    if found["drivers"]:
        result["drivers"] = item("drivers", found["drivers"], "world_champion")
    for title, row in found["groups"].items():
        # F1 calls its team title the Constructors' Championship.
        key = "constructors_champion" if series.ID == "f1" and title == "teams" else f"{title}_champion"
        result["groups"][title] = item(title, row, key)
    return result


def race_sessions(series, season, race):
    # F1 sends every session with the calendar; MotoGP and WorldSBK need one extra request per race.
    if race["sessions"] or not race.get("lazy"):
        return race["sessions"]
    try:
        return series.get_race_results(season, int(race["round"]))["sessions"]
    except Exception:
        app.logger.exception("Could not load sessions")
        return []


def feed_links(series_id, lang):
    url = url_for("calendar_feed", series_id=series_id, lang=lang, _external=True)
    webcal = "webcal://" + url.split("://", 1)[1]
    google = "https://calendar.google.com/calendar/render?cid=" + quote(webcal, safe="")
    return {"url": url, "webcal": webcal, "google": google}


# ---------- Home page ----------

def next_race_for(series, now):
    item = {"series": series, "race": None, "season": now.year, "sessions": [],
            "this_weekend": False, "ok": True}
    try:
        for season in (now.year, now.year + 1):
            upcoming = []
            for race in series.get_races(season):
                if race["main"]["when"] > now:
                    upcoming.append(race)
            if upcoming:
                item["race"] = upcoming[0]
                item["season"] = season
                break
    except Exception:
        app.logger.exception("Could not load next race")
        item["ok"] = False
        return item

    race = item["race"]
    if race is None:
        return item
    for session in race_sessions(series, item["season"], race):
        if not session["tbc"]:
            item["sessions"].append({**session, "past": session["when"] < now})
    if not race["main"]["tbc"]:
        item["this_weekend"] = race["main"]["when"].isocalendar()[:2] == now.isocalendar()[:2]
    return item


def favourite_for(series, season):
    # The favourite is picked in the driver panel; the browser keeps it in a cookie like "fav_f1".
    name = unquote(request.cookies.get(f"fav_{series.ID}", ""))[:80]
    if not name:
        return None
    favourite = {"name": name, "position": None, "points": None}
    try:
        for row in series.get_standings(season)["drivers"]:
            if row["name"] == name:
                favourite["position"] = row["position"]
                favourite["points"] = row["points"]
                break
    except Exception:
        app.logger.exception("Could not load standings for the favourite")
    return favourite


def champion_for(series, season, lang):
    # On the home page: this year's champion, once the title is decided.
    try:
        standings = series.get_standings(season)
    except Exception:
        return None
    found = find_champions(series, season, {"drivers": standings["drivers"], "groups": []}, TRANSLATIONS[lang])
    if not found["drivers"]:
        return None
    return {"name": found["drivers"]["row"]["name"], "title": found["drivers"]["title"]}


def week_program(now):
    # Sessions of every series (Moto2 and Moto3 too) in the next 7 days, soonest first.
    items = []
    for series in SERIES.values():
        for season in sorted({now.year, (now + WEEK_AHEAD).year}):
            try:
                races = series.get_races(season)
            except Exception:
                app.logger.exception("Could not load races for this week")
                continue
            for race in races:
                # Only races whose weekend can touch the next 7 days need their sessions loaded.
                if not now - timedelta(days=1) <= race["main"]["when"] <= now + WEEK_AHEAD + timedelta(days=3):
                    continue
                for session in race_sessions(series, season, race):
                    if session["tbc"] or not now - timedelta(hours=3) <= session["when"] <= now + WEEK_AHEAD:
                        continue
                    items.append({
                        "series": series, "season": season, "race": race, "session": session,
                        "practice": any(word in session["name"] for word in PRACTICE_WORDS),
                    })
    items.sort(key=lambda item: item["session"]["when"])
    return items


# ---------- Live now ----------
# Every page brings the sessions of the next day or so; site.js checks every half minute which of
# them are running and marks them (a red dot in the series menu, a "Live" strip, the race card).
# Done in the browser, so it's right even when the page itself comes from the browser's cache.

LIVE_FOR = timedelta(minutes=5)
live_cache = {"at": datetime.min, "items": []}


def session_minutes(series_id, name):
    # Roughly how long a session takes, so we know when "live" is over.
    lower = name.lower()
    if series_id == "f1":
        if lower == "race":
            return 120
        if "sprint" in lower:
            return 45
        return 60
    if "warm" in lower:
        return 10
    if "superpole race" in lower:
        return 20
    if "superpole" in lower or "qualifying" in lower:
        return 15
    if "sprint" in lower:
        return 25
    if "race" in lower:
        return 45
    return 45


def live_sessions():
    # Sessions that started up to 4 hours ago or start within a day and a half.
    if datetime.now() - live_cache["at"] < LIVE_FOR:
        return live_cache["items"]
    now = datetime.now(timezone.utc)
    items = []
    try:
        week = week_program(now)
    except Exception:
        app.logger.exception("Could not load the sessions for the live badge")
        week = []
    for item in week:
        session = item["session"]
        if not now - timedelta(hours=4) <= session["when"] <= now + timedelta(hours=36):
            continue
        race = item["race"]
        items.append({
            "series": item["series"].ID,
            # "F1" like in the menu, so the strip fits on a phone.
            "seriesName": item["series"].SHORT if item["series"].ID == "f1" else item["series"].NAME,
            "round": race["round"],
            "race": f"{race['flag']} {race['name']}",
            "name": session["name"],
            "utc": session["utc"],
            "mins": session_minutes(item["series"].ID, session["name"]),
            "url": url_for("calendar", series_id=item["series"].ID, season=item["season"]) + f"#round-{race['round']}",
        })
    live_cache["items"] = items
    live_cache["at"] = datetime.now()
    return items


def live_for(lang):
    t = TRANSLATIONS[lang]
    return [{**item, "name": t.get(item["name"], item["name"])} for item in live_sessions()]


@app.route("/")
def index():
    lang = get_lang()
    now = datetime.now(timezone.utc)
    upcoming = []
    for series in SERIES.values():
        # Moto2 and Moto3 share the MotoGP weekend, so they stay off the home page.
        if getattr(series, "ON_HOME", True):
            item = next_race_for(series, now)
            # Until the new season starts, last season's final standings (and champion) count.
            shown = season_shown(series, "standings")
            item["favourite"] = favourite_for(series, shown)
            item["champion"] = champion_for(series, shown, lang)
            upcoming.append(item)
    # Soonest race first; series without a next race go last.
    upcoming.sort(key=lambda item: item["race"]["main"]["when"] if item["race"] else datetime.max.replace(tzinfo=timezone.utc))
    return render_page("home.html", lang, page="home", series=None, upcoming=upcoming, week=week_program(now))


@app.route("/<series_id>")
def series_home(series_id):
    series = get_series(series_id)
    return redirect(url_for("calendar", series_id=series_id, season=season_shown(series, "calendar")))


@app.route("/<series_id>/<int:season>")
def calendar(series_id, season):
    lang = get_lang()
    series = get_series(series_id)
    seasons = get_seasons(series, season)
    try:
        races = add_statuses(series.get_races(season), season)
    except Exception:
        app.logger.exception("Could not load calendar")
        return error_page(lang)
    return render_page(
        "calendar.html", lang,
        page="calendar", series=series, season=season, seasons=seasons, races=races,
        feed=feed_links(series.ID, lang),
    )


@app.route("/<series_id>/<int:season>/standings")
def standings(series_id, season):
    lang = get_lang()
    series = get_series(series_id)
    seasons = get_seasons(series, season)
    try:
        table = series.get_standings(season)
    except Exception:
        app.logger.exception("Could not load standings")
        return error_page(lang)
    return render_page(
        "standings.html", lang,
        page="standings", series=series, season=season, seasons=seasons, standings=table,
        champions=find_champions(series, season, table, TRANSLATIONS[lang]),
    )


@app.route("/results/<series_id>/<int:season>/<int:round_number>")
def race_results(series_id, season, round_number):
    t = TRANSLATIONS[get_lang()]
    series = get_series(series_id)
    get_seasons(series, season)
    if round_number < 1 or round_number > 30:
        abort(404)
    try:
        results = series.get_race_results(season, round_number)
    except Exception:
        app.logger.exception("Could not load results")
        return f"<p class='note'>{t['unavailable']}</p>", 503
    response = make_response(render_template("results.html", r=results, t=t))
    if season < datetime.now().year:
        response.headers["Cache-Control"] = "public, max-age=86400"
    else:
        response.headers["Cache-Control"] = "public, max-age=300"
    return response


# ---------- Championship chart and driver pages ----------

@app.route("/<series_id>/<int:season>/progress")
def progress(series_id, season):
    series = get_series(series_id)
    get_seasons(series, season)
    try:
        data = season_results.progress(series, season, series.get_standings(season))
    except Exception:
        app.logger.exception("Could not load the championship chart")
        return jsonify({"rounds": [], "lines": []}), 503
    response = jsonify(data)
    response.headers["Cache-Control"] = cache_for(season)
    return response


@app.route("/<series_id>/<int:season>/driver/<slug>")
def driver_page(series_id, season, slug):
    lang = get_lang()
    series = get_series(series_id)
    seasons = get_seasons(series, season)
    try:
        drivers = series.get_standings(season)["drivers"]
    except Exception:
        app.logger.exception("Could not load standings for the driver page")
        return error_page(lang)

    row = None
    for item in drivers:
        if season_results.slugify(item["name"]) == slug:
            row = item
    if row is None:
        abort(404)
    gap = float(drivers[0]["points"]) - float(row["points"])
    champion = None
    if row is drivers[0]:
        champion = find_champions(series, season, {"drivers": drivers, "groups": []}, TRANSLATIONS[lang])["drivers"]
    return render_page(
        "driver.html", lang,
        page="driver", series=series, season=season, seasons=seasons, row=row, slug=slug,
        gap="%g" % gap, champion=champion,
    )


@app.route("/<series_id>/<int:season>/driver/<slug>/data")
def driver_data(series_id, season, slug):
    # The page itself opens right away; this part can take a while the first time, so it loads afterwards.
    t = TRANSLATIONS[get_lang()]
    series = get_series(series_id)
    get_seasons(series, season)
    try:
        data = season_results.driver_season(series, season, slug)
    except Exception:
        app.logger.exception("Could not load the driver's season")
        return jsonify({"results": []}), 503
    if data is None:
        return jsonify({"results": [], "labels": [], "stats": None, "career": None, "teammate": None})

    career = None
    if series.ID == "f1" and data["driver"].get("id"):
        try:
            career = season_results.f1_career(data["driver"]["id"])
        except Exception:
            app.logger.exception("Could not load the career numbers")

    labels = []
    for label in data["labels"]:
        labels.append({"key": label, "text": t.get(label, label)})
    response = jsonify({"results": data["results"], "labels": labels, "stats": data["stats"], "career": career,
                        "teammate": data["teammate"]})
    response.headers["Cache-Control"] = cache_for(season)
    return response


# ---------- Prediction ----------

@app.route("/<series_id>/<int:season>/prediction")
def prediction(series_id, season):
    # Loaded by static/predict.js after the page is open, like the chart.
    lang = get_lang()
    series = get_series(series_id)
    get_seasons(series, season)
    data, state = predict.get_prediction(series, season)
    if state == "failed":
        return jsonify({"failed": True}), 503
    if data is None:
        # Still working on it in the background: predict.js asks again in a few seconds.
        response = jsonify({"pending": True})
        response.status_code = 202
        response.headers["Cache-Control"] = "no-store"
        return response
    response = jsonify(predict.for_page(data, lang))
    response.headers["Cache-Control"] = "public, max-age=300"
    return response


# ---------- Driver info (photo + short bio) ----------

@app.route("/driver-info")
def driver_info():
    series = get_series(request.args.get("series", ""))
    name = (request.args.get("name") or "").strip()[:80]
    if not name or not people.valid_name(name):
        abort(404)
    info = people.driver_info(name, series.ID, get_lang())
    if info is None:
        # Too many lookups at once: try again in a moment (the browser does not store this answer).
        response = jsonify({"found": False})
        response.status_code = 503
        response.headers["Retry-After"] = "5"
        return response
    response = jsonify(info)
    response.headers["Cache-Control"] = "public, max-age=86400"
    return response


# ---------- Calendar subscription (.ics) ----------

@app.route("/<series_id>/calendar.ics")
def calendar_feed(series_id):
    t = TRANSLATIONS[get_lang()]
    series = get_series(series_id)
    now = datetime.now(timezone.utc)
    events = []
    for season in (now.year, now.year + 1):
        try:
            races = series.get_races(season)
        except Exception:
            app.logger.exception("Could not load calendar feed")
            if season == now.year:
                # Better to fail than to send an empty calendar that wipes people's events.
                return t["unavailable"], 503
            continue

        detailed = 0
        for race in races:
            sessions = race["sessions"]
            soon = now < race["main"]["when"] < now + FEED_DETAIL_WINDOW
            if race.get("lazy") and soon and detailed < FEED_DETAIL_ROUNDS:
                sessions = race_sessions(series, season, race)
                detailed += 1
            link = url_for("calendar", series_id=series.ID, season=season, _external=True) + f"#round-{race['round']}"
            events.extend(ics.race_events(series, season, race, sessions, t, link))

    body = ics.make_calendar(f"{series.NAME} · {t['site_name']}", events)
    response = make_response(body)
    response.headers["Content-Type"] = "text/calendar; charset=utf-8"
    response.headers["Cache-Control"] = "public, max-age=1800"
    return response


# ---------- App install (home screen) ----------

@app.route("/manifest.webmanifest")
def manifest():
    response = make_response(MANIFEST)
    response.mimetype = "application/manifest+json"
    return response


@app.route("/favicon.ico")
def favicon():
    return redirect(url_for("static", filename="icons/icon-192.png"))


# ---------- Keeping the data warm ----------
# Every few minutes (cron-job.org's ping to /health is enough) the data the main pages need is
# loaded in the background. Old data is refreshed there too (core.get_cached), so a visitor
# never has to wait for the F1, MotoGP or WorldSBK APIs.

WARM_EVERY = timedelta(minutes=8)
warm_lock = threading.Lock()
last_warm = datetime.min


def warm_up():
    now = datetime.now(timezone.utc)
    for series in SERIES.values():
        jobs = [
            # season_shown looks at this year first, so both years get loaded when needed.
            lambda: series.get_races(season_shown(series, "calendar")),
            lambda: series.get_standings(season_shown(series, "standings")),
            lambda: next_race_for(series, now),
            lambda: champions.points_left(series, now.year),
            lambda: season_results.get_season(series, now.year),
            # The prediction works itself out in its own background job.
            lambda: predict.get_prediction(series, now.year),
        ]
        for job in jobs:
            try:
                job()
            except Exception:
                app.logger.exception("Warm-up step failed")
    try:
        week_program(now)
    except Exception:
        app.logger.exception("Warm-up step failed")


def start_warm_up():
    global last_warm
    with warm_lock:
        if datetime.now() - last_warm < WARM_EVERY:
            return
        last_warm = datetime.now()
    threading.Thread(target=warm_up, daemon=True).start()


@app.before_request
def keep_warm():
    # Any visit (or the /health ping) starts a warm-up, at most once every 8 minutes.
    start_warm_up()


@app.route("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(debug=True, port=8000)
