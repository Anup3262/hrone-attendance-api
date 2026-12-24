import unittest
from datetime import datetime, timedelta

from app.rules import IST, UTC, attendance_date, derived_fields, ms_to_dt


def shift(start, end=None):
    day = attendance_date(start, "22:00", "06:00")
    return derived_fields("PRESENT", start, end, day, "22:00", "06:00")


class AttendanceTests(unittest.TestCase):
    start = datetime(2025, 12, 31, 22, tzinfo=IST).astimezone(UTC)

    def test_overnight_lateness_across_year_boundary(self):
        arrival = self.start + timedelta(hours=2, minutes=15)
        self.assertEqual(attendance_date(arrival, "22:00", "06:00"), "2025-12-31")
        self.assertEqual(shift(arrival)["late_minutes"], 135)

    def test_grace_period(self):
        grace = self.start + timedelta(minutes=10)
        self.assertEqual(shift(grace)["late_minutes"], 0)
        self.assertEqual(shift(grace + timedelta(seconds=1))["late_minutes"], 10)

    def test_end_boundary_and_overtime(self):
        end = self.start + timedelta(hours=8)
        self.assertEqual(attendance_date(end, "22:00", "06:00"), "2026-01-01")
        cutoff = end + timedelta(minutes=30)
        self.assertEqual(shift(self.start, cutoff - timedelta(seconds=1))["overtime_minutes"], 0)
        self.assertEqual(shift(self.start, cutoff)["overtime_minutes"], 30)

    def test_half_day_uses_rounded_hours(self):
        cutoff = self.start + timedelta(hours=4, minutes=29, seconds=42)
        self.assertEqual(shift(self.start, cutoff)["work_hours"], 4.5)
        self.assertFalse(shift(self.start, cutoff)["half_day"])
        self.assertTrue(shift(self.start, cutoff - timedelta(seconds=1))["half_day"])

    def test_truncates_milliseconds(self):
        self.assertEqual(ms_to_dt(1700000000999), ms_to_dt(1700000000000))
