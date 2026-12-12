"""Acquire and normalize a dated extract from NYC Open Data collision dataset h9gi-nx95."""
from argparse import ArgumentParser
import csv
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from urllib.request import urlopen

API = "https://data.cityofnewyork.us/resource/h9gi-nx95.json"
META = "https://data.cityofnewyork.us/api/views/h9gi-nx95.json"
BOROUGHS = {"BRONX", "BROOKLYN", "MANHATTAN", "QUEENS", "STATEN ISLAND"}
FIELDS = {
    "collision_id": "COLLISION_ID",
    "crash_date": "CRASH DATE",
    "crash_time": "CRASH TIME",
    "borough": "BOROUGH",
    "latitude": "LATITUDE",
    "longitude": "LONGITUDE",
    "number_of_persons_injured": "NUMBER OF PERSONS INJURED",
    "number_of_persons_killed": "NUMBER OF PERSONS KILLED",
    "contributing_factor_vehicle_1": "CONTRIBUTING FACTOR VEHICLE 1",
    "contributing_factor_vehicle_2": "CONTRIBUTING FACTOR VEHICLE 2",
    "vehicle_type_code1": "VEHICLE TYPE CODE 1",
    "vehicle_type_code2": "VEHICLE TYPE CODE 2",
}
OUTPUT = ("collision_id", "crash_date", "crash_time", "borough", "latitude", "longitude",
          "persons_injured", "persons_killed", "factor_1", "factor_2", "vehicle_type_1", "vehicle_type_2")


def parse_date(value):
    if "/" in value:
        return datetime.strptime(value, "%m/%d/%Y").date()
    return date.fromisoformat(value.split("T", 1)[0])


def coordinates(lat, lon):
    if not lat or not lon:
        return None, None
    lat, lon = float(lat), float(lon)
    if 40.45 <= lat <= 40.95 and -74.30 <= lon <= -73.65:
        return lat, lon
    return None, None


def count(value):
    if value in ("", None):
        return None
    result = int(value)
    if result < 0:
        raise ValueError(f"negative casualty count: {value}")
    return result


def normalize(row, day):
    borough = (row.get("borough") or "").strip().upper()
    lat, lon = coordinates(row.get("latitude"), row.get("longitude"))
    identity = int(row["collision_id"])
    if identity < 1:
        raise ValueError(f"invalid collision ID: {identity}")
    raw_time = row.get("crash_time")
    crash_time = datetime.strptime(raw_time, "%H:%M").time() if raw_time else None
    return (
        identity, day, crash_time, borough if borough in BOROUGHS else "UNKNOWN",
        lat, lon, count(row.get("number_of_persons_injured")),
        count(row.get("number_of_persons_killed")),
        *(str(row.get(name) or "").strip() or None for name in tuple(FIELDS)[8:]),
    )


def snapshot(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = set(FIELDS.values()) - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"missing source columns: {sorted(missing)}")
        for record in reader:
            yield {field: record[column] for field, column in FIELDS.items()}


def request(url):
    with urlopen(url, timeout=60) as response:
        return json.load(response)


def api_extract(start, end):
    page_size = 10000
    last_id = 0
    while True:
        params = {
            "$select": ",".join(FIELDS),
            "$where": (f"crash_date >= '{start}T00:00:00' AND crash_date < '{end}T00:00:00' "
                       f"AND collision_id > {last_id}"),
            "$order": "collision_id",
            "$limit": page_size,
        }
        page = request(API + "?" + urlencode(params))
        for row in page:
            identity = int(row["collision_id"])
            if identity <= last_id:
                raise ValueError("the API did not return strictly ordered collision IDs")
            last_id = identity
            yield row
        if len(page) < page_size:
            return


def write_extract(records, start, end, output):
    seen = set()
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=output.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            writer = csv.writer(stream)
            writer.writerow(OUTPUT)
            for record in records:
                day = parse_date(record["crash_date"])
                if not start <= day < end:
                    continue
                row = normalize(record, day)
                if row[0] in seen:
                    raise ValueError(f"duplicate collision ID: {row[0]}")
                seen.add(row[0])
                writer.writerow(row)
            if not seen:
                raise ValueError("the selected date window contains no collisions")
        finally:
            stream.close()
            if sys.exc_info()[0]:
                temporary.unlink(missing_ok=True)
    temporary.replace(output)
    return len(seen)


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--input", type=Path, help="existing NYC Open Data CSV, otherwise fetch from the API")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.start >= args.end:
        parser.error("--end must be later than --start")
    if args.input and args.input.resolve() == args.out.resolve():
        parser.error("input and output must use different paths")
    metadata = request(META) if args.input is None else {}
    records = snapshot(args.input) if args.input else api_extract(args.start, args.end)
    rows = write_extract(records, args.start, args.end, args.out)
    audit = {
        "dataset_id": "h9gi-nx95",
        "source": "NYC Open Data API" if args.input is None else "local NYC Open Data CSV",
        "processed_at_utc": datetime.now(timezone.utc).isoformat(),
        "start_inclusive": str(args.start), "end_exclusive": str(args.end), "rows": rows,
        "api_rows_updated_at_unix": metadata.get("rowsUpdatedAt"),
        "input_sha256": file_digest(args.input) if args.input else None,
        "extract_sha256": file_digest(args.out),
    }
    args.out.with_suffix(".json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(f"Normalized {rows:,} reported collisions.")


if __name__ == "__main__":
    main()
