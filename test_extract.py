from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from extract import API, api_extract, normalize, write_extract

START = date(2024, 1, 1)
END = date(2025, 1, 1)


def record(identity, day="2024-01-01"):
    return {"collision_id": str(identity), "crash_date": day, "crash_time": "9:05",
            "borough": "Brooklyn", "latitude": "40.7", "longitude": "-73.9",
            "number_of_persons_injured": "", "number_of_persons_killed": "0"}


class ExtractTests(unittest.TestCase):
    def test_normalizes_grain_and_missingness(self):
        row = normalize(record(7) | {"latitude": "0", "borough": ""}, START)
        self.assertEqual(row[:8], (7, START, row[2], "UNKNOWN", None, None, None, 0))
        self.assertEqual(row[2].isoformat(), "09:05:00")

    def test_exclusive_end_and_duplicate_does_not_replace_existing_output(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "extract.csv"
            count = write_extract([record(1), record(2, "2025-01-01")], START, END, output)
            self.assertEqual(count, 1)
            previous = output.read_bytes()
            with self.assertRaisesRegex(ValueError, "duplicate collision ID"):
                write_extract([record(5), record(5)], START, END, output)
            self.assertEqual(output.read_bytes(), previous)

    @patch("extract.request")
    def test_pagination_advances_using_last_id(self, request):
        request.side_effect = [[record(n) for n in range(1, 10001)], [record(10001)]]
        self.assertEqual(len(list(api_extract(START, END))), 10001)
        second_page = request.call_args_list[1].args[0]
        self.assertTrue(second_page.startswith(API))
        query = parse_qs(urlparse(second_page).query)
        self.assertIn("collision_id > 10000", query["$where"][0])
        self.assertEqual(query["$order"], ["collision_id"])

    @patch("extract.request", return_value=[record(2), record(2)])
    def test_page_rejects_repeated_id(self, request):
        with self.assertRaisesRegex(ValueError, "strictly ordered"):
            list(api_extract(START, END))


if __name__ == "__main__":
    unittest.main()
