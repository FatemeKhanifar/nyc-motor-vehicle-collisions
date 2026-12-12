"""Run the SQL Server collision queries and reconcile the primary metrics."""
from argparse import ArgumentParser
import csv
from contextlib import closing
from itertools import batched
import json
from pathlib import Path

import pyodbc

from extract import OUTPUT

SQL = Path(__file__).with_name("analysis.sql")
DATASETS = ("summary", "months", "boroughs", "weekday_hour", "factors", "vehicle_types")


def run(cursor, source):
    cursor.execute("""
        SET NOCOUNT ON;
        CREATE TABLE #staging (
            collision_id int NOT NULL, crash_date date NOT NULL, crash_time time(0),
            borough varchar(20) NOT NULL, latitude decimal(9,6), longitude decimal(9,6),
            persons_injured int, persons_killed int, factor_1 nvarchar(200), factor_2 nvarchar(200),
            vehicle_type_1 nvarchar(100), vehicle_type_2 nvarchar(100)
        );
    """)
    totals = [0] * 8
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        if tuple(next(reader)) != OUTPUT:
            raise ValueError("CSV does not match the normalized extract schema")
        for batch in batched(reader, 1000):
            params = [tuple(value or None for value in row) for row in batch]
            for row in params:
                totals[0] += 1
                totals[1] += int(row[6] or 0)
                totals[2] += int(row[7] or 0)
                totals[3] += row[4] is not None
                totals[4] += row[3] == "UNKNOWN"
                totals[5] += row[6] is None
                totals[6] += row[7] is None
                totals[7] += row[2] is None
            cursor.executemany("INSERT #staging VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", params)
    if not totals[0]:
        raise ValueError("normalized CSV has no collision rows")
    cursor.execute(SQL.read_text(encoding="utf-8"))
    results = {}
    for dataset in DATASETS:
        columns = [column[0] for column in cursor.description]
        results[dataset] = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
        cursor.nextset()
    summary = results["summary"][0]
    actual = [value if value is not None else 0 for value in summary.values()]
    if actual != totals:
        raise ValueError(f"summary differs from the CSV: SQL={actual}, CSV={totals}")
    for dataset in ("months", "boroughs", "weekday_hour"):
        if sum(row["reported_crashes"] for row in results[dataset]) != totals[0]:
            raise ValueError(f"{dataset} does not reconcile to the total number of crashes")
    return results


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--server", default=r".\SQLEXPRESS")
    args = parser.parse_args()
    settings = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={{{args.server.replace('}', '}}')}}};DATABASE=master;"
        "Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
    )
    with closing(pyodbc.connect(settings)) as connection:
        results = run(connection.cursor(), args.input)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2, default=str) + "\n", encoding="utf-8")
    print(json.dumps(results["summary"][0]))


if __name__ == "__main__":
    main()
