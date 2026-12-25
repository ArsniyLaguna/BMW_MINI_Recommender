from datetime import datetime, timedelta, timezone
import unittest

from apps.recommendations.services.history import build_car_history


class CarHistoryTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 24, tzinfo=timezone.utc)

    def event(self, pk, kind, key="audio", car_id=1, delta=0):
        return dict(pk=pk, event_type=kind, feature_key=key, car_id=car_id,
                    created_at=self.now + timedelta(seconds=delta))

    def test_explicit_zero_survives_view_and_other_car(self):
        result = build_car_history([
            self.event(3, "like", car_id=2),
            self.event(2, "view"),
            self.event(1, "dislike", delta=-1),
            self.event(4, "favorite", delta=1),
            self.event(5, "view", key="light"),
        ], car_id=1, cutoff=self.now)
        self.assertEqual(result.scores, {"audio": 0, "light": 1})
        self.assertEqual(result.installed_feature_keys, frozenset())

    def test_pk_breaks_time_ties_and_install_survives_later_rating(self):
        result = build_car_history([
            self.event(7, "like"),
            self.event(1, "installed", delta=-1),
            self.event(6, "favorite"),
            self.event(8, "installed", key="future", delta=1),
        ], car_id=1, cutoff=self.now)
        self.assertEqual(result.scores, {"audio": 3})
        self.assertEqual(result.installed_feature_keys, frozenset({"audio"}))
