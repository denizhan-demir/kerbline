![Kerbline](static/og/kerbline.png)

# Kerbline

Race calendars, results and standings for **Formula 1, MotoGP, Moto2, Moto3 and WorldSBK** in one place,
with every session in your own time zone. In English and Turkish.

**Live:** [kerbline.onrender.com](https://kerbline.onrender.com)

## What it does

- **Calendars** for every series, with each session in your time or the track's time and a countdown to the next race.
- **Calendar subscription**: add a series to Google Calendar or Apple Calendar; times update by themselves when they change.
- **This week**: every session of every series in the next seven days, in one list.
- **Live now**: while a session is running, a red dot appears next to the series and a "Live" strip links straight to it.
- **Results** for each finished round: podium, qualifying and the full classification.
- **Standings** for drivers, teams and manufacturers, with a chart of the title fight. A champion is recognised as soon as the title is mathematically decided, with a short celebration in the team's colours.
- **Driver pages**: the season race by race, points per round, a head-to-head with the teammate, career numbers (F1) and a short bio from Wikipedia.
- **Kerbline prediction**: who is likely to win the next race, based on recent form, how the car suits the track, the driver's record there and the weather forecast. Just for fun, not a sure thing.
- **Favourite driver**: pick one and their position shows on the home page.
- **Works like an app** on a phone (add it to the home screen), with a short tour for first-time visitors.

## Where the data comes from

| What | Source |
| --- | --- |
| Formula 1 | [Jolpica-F1](https://github.com/jolpica/jolpica-f1) |
| MotoGP, Moto2, Moto3 | [motogp.com](https://www.motogp.com) results API |
| WorldSBK | [worldsbk.com](https://www.worldsbk.com) |
| Weather for the prediction | [Open-Meteo](https://open-meteo.com) (CC BY 4.0) |
| Driver bios and photos | [Wikipedia](https://www.wikipedia.org) and Wikimedia Commons |

Kerbline is an unofficial fan project. It is not affiliated with Formula 1, MotoGP, WorldSBK or their rights holders.

## Run it on your computer

You need Python 3.14 (the version in `.python-version`).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 app.py
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000).

## How it's built

- **Flask** with Jinja templates, plain CSS and plain JavaScript: no frameworks and no build step.
- Answers from the APIs are kept in memory. Pages are served from that copy straight away, and old data is refreshed in the background, so a slow API doesn't make the site slow.
- Hosted on **Render** (free plan) with gunicorn. A ping every ten minutes keeps it awake during the day.

## Project layout

| File | What it does |
| --- | --- |
| `app.py` | Pages and routes, which season the menus open, the "live now" data, all texts in English and Turkish |
| `core.py` | Fetching from the APIs, the in-memory cache, shared helpers (flags, time zones) |
| `f1.py`, `motogp.py`, `wsbk.py` | One module per data source: calendar, results and standings |
| `season_results.py` | Every result of a season, for the charts, driver pages and teammate head-to-head |
| `champions.py` | Works out when a title can no longer be lost |
| `predict.py`, `tracks.py`, `weather.py` | The race prediction |
| `people.py` | Driver bios and photos from Wikipedia and Wikidata |
| `ics.py` | Calendar subscription feeds |
| `tour.py` | Texts of the intro tour |
| `data/` | Fallback calendars for a season the API doesn't have yet |
| `templates/` | The pages |
| `static/` | Styles, scripts, fonts, icons and the link preview images |
