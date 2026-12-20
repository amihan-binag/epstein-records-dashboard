# Epstein Records: investigative dashboards

An independent analysis of the public summary data of [epsteinnetwork.org](https://epsteinnetwork.org).
This project has no connection with the source site.

Open `dashboard.html` in a browser. The file is self-contained and has 6 tabs:
Corpus, Timeline, Flights, Names, Email network, Data quality.

## Read this first

- A machine read all the data from scanned pages. The site marks it as "machine extracted unreviewed".
- A name in a record is not evidence that the person did something wrong.
- The same name can refer to different persons.
- Open the original page on the source site before you use a number.

## Files

| Path | Content |
|---|---|
| `dashboard.html` | The dashboards (generated file) |
| `dashboard.template.html` | The page template: HTML, CSS and JavaScript |
| `scrape.py` | Downloads the summary JSON files of the site to `data/raw/` |
| `build.py` | Reads `data/raw/`, writes `data/derived/` and `dashboard.html` |
| `data/derived/` | CSV files: releases, document types, documents by year, emails by month, flight legs |
| `data/basemap/` | Natural Earth land outline, 110m (public domain) |

`data/raw/` is not in the repository. It holds copies of the JSON files of the site,
with the full, unreviewed name lists. Run the scraper to get it.

## Make the page again

```bash
python3 scrape.py --refresh
```

```bash
python3 build.py
```

The scraper downloads 9 summary files with a delay of 1 second between requests.
It does not download document pages. The `robots.txt` file of the site permits all paths.

## Limits

- Person lists show only the first 50 full names. Cut names and names with redaction marks are left out.
- The page does not show flight text snippets, email subjects or email addresses.
- Offshore matches are shown for companies only, without person names.
- The coordinates of 5 airports (ACC, BQH, LHR, LTN, STN) were added by the analyst.
- The 2 dashed event lines on the email chart were added by the analyst.
- The data release is `release-16340cce466a`, built on 2026-11-19 and scraped on 2026-12-20.
