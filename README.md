# NYC Motor Vehicle Collisions

Analyze the timing, geographic coverage and severity of police-reported NYC crashes. SQL Server models one fact per collision ID and uses date and borough dimensions. The report queries cover monthly trends, borough, weekday and local hour, and the first two recorded contributing-factor and vehicle-type slots.

## Data

The source is NYC Open Data dataset [h9gi-nx95](https://data.cityofnewyork.us/d/h9gi-nx95). See the [federal catalog entry](https://catalog.data.gov/dataset/motor-vehicle-collisions-crashes) for the publisher’s description and the [NYC Open Data terms](https://data.cityofnewyork.us/stories/s/Terms-of-Use/k9k7-3cje). The verified run used an existing local export with file timestamp 5 September 2026. Its exact original retrieval time was unavailable. The extraction manifest records SHA-256 hashes, processing time, row count and date bounds. Raw and normalized extracts stay in the local data directory.

The live Socrata API path was implemented and its pagination was tested with mock responses. The live request was unavailable on the verification machine. Use the local CSV option if the API is unavailable.

| Field | Grain and treatment |
| --- | --- |
| Collision ID | Required positive unique event key. Duplicate IDs fail extraction. |
| Crash date and time | NYC local calendar date and time. The end date is exclusive. |
| Borough | Five recognized borough values and an explicit unknown group. Coordinates do not fill missing boroughs. |
| Latitude and longitude | Both retained only within the documented screening box, 40.45–40.95 and −74.30–−73.65. This is a coverage check, not a city-boundary test. |
| Persons injured and killed | People counts from the event record. Blank values remain missing and the summary reports missingness. |
| Factors and vehicle types | First two slots. Multiple categories may count the same crash, and repeated labels within a crash count once per category. Unspecified factors are omitted from the ranking. |

## Run

Requires Python 3.12+, SQL Server and ODBC Driver 18 for SQL Server. The SQL runner uses Windows authentication and session-scoped tables.

~~~powershell
python -m pip install -r requirements.txt
python -m unittest -v
python extract.py --start 2024-01-01 --end 2025-01-01 --out data/2024.csv
python analyze.py data/2024.csv --server '.\SQLEXPRESS' --out output/2024.json
~~~

To use an existing city CSV export, append `--input path/to/crashes.csv` to the extraction command.

## Verified 2024 results

| Metric | SQL Server result |
| --- | ---: |
| Reported crashes | 91,305 |
| People injured | 54,024 |
| People killed | 267 |
| Crashes with valid coordinate pairs | 83,680 |
| Crashes with no recognized borough | 26,084 |

May had the most reported crashes in the snapshot, with 8,195. Missing borough affected 28.6% of records, so borough comparisons describe the subset with recorded geography. Coordinates passed the screening bounds for 91.6% of crashes. These figures describe crash records in one snapshot. The publisher may amend the records, and traffic-exposure denominators are unavailable.

SQL Server reconciled the primary totals to the normalized CSV. Month, borough, and weekday/hour groups also reconciled to all 91,305 crash records.

The case-study framing follows the [Analyst Builder project catalog](https://analystbuilder.com/projects). The extract, SQL verification and [Persian interview guide](INTERVIEW_GUIDE_FA.md) were developed with AI assistance.

## Power BI report

Open [NYCCollisions.pbip](powerbi/NYCCollisions.pbip) in standard Power BI Desktop and refresh. The source-controlled model embeds an aggregate of the verified 2024 snapshot by month, weekday, local hour and borough. The timing page has crash, injury, fatality and coordinate-coverage cards with month and borough slicers.

The weekday and hour page uses a color-scaled matrix for the 168 weekday-hour combinations and includes borough and month slicers. Geography plots five approximate borough centroids in longitude–latitude space and sizes them by reported crashes. UNKNOWN contributes to the bar chart and citywide totals and has no plotted centroid. The optional Online basemap page requires Power BI map visuals to be enabled and access to their map provider. That basemap was disabled on the verification workstation. The report artifact excludes street addresses and event coordinates.

Power BI Desktop refreshed and ran [verify.dax](powerbi/verify.dax), returning 91,305 crashes, 54,024 injuries, 267 fatalities and 91.65% screened coordinate coverage. All twelve monthly DAX counts matched SQL Server. All 168 weekday-hour inputs embedded in the model matched the SQL output. The rendered matrix totals reconciled to 91,305, including the Friday 16:00 peak of 958. Desktop rendered conditional formatting and all five offline borough points.

View the genuine Desktop captures for [Timing and severity](docs/screenshots/timing-and-severity.png), [Geography](docs/screenshots/geography.png), and [Weekday and hour](docs/screenshots/weekday-and-hour.png).

This portfolio implementation was developed and verified with AI assistance beginning on 12 December 2026. Its Git history reflects that work and does not include an earlier recovered repository.
