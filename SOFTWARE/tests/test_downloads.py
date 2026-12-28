"""A cut-short download must never replace good data. No internet used. Run: python -m pytest SOFTWARE/tests -q"""
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fetch_elexon as fe  # noqa: E402
import fetch_octopus_agile as fo  # noqa: E402
from safe_save import safe_save  # noqa: E402


def frame(slots, start="2026-01-01"):
    return pd.DataFrame({"t": pd.date_range(start, periods=slots, freq="30min", tz="UTC"), "v": 1.0})


@pytest.fixture
def saved(tmp_path):
    path = tmp_path / "data.csv"
    safe_save(frame(1000), path, "t")
    return path


def test_much_shorter_download_is_refused(saved):
    before = saved.read_bytes()
    with pytest.raises(SystemExit, match="Not saved"):
        safe_save(frame(48), saved, "t")
    assert saved.read_bytes() == before


def test_download_full_of_gaps_is_refused(saved):
    before = saved.read_bytes()
    with pytest.raises(SystemExit, match="missing"):
        safe_save(frame(2000).drop(range(500, 800)), saved, "t")
    assert saved.read_bytes() == before


def test_empty_download_is_refused(saved):
    before = saved.read_bytes()
    with pytest.raises(SystemExit, match="empty"):
        safe_save(frame(0), saved, "t", force=True)
    assert saved.read_bytes() == before


def test_slightly_shorter_download_is_saved(saved):
    safe_save(frame(960, "2026-01-02"), saved, "t")
    assert len(pd.read_csv(saved)) == 960
    assert list(saved.parent.iterdir()) == [saved]  # no temporary file left behind


def test_force_saves_a_short_download(saved):
    safe_save(frame(48), saved, "t", force=True)
    assert len(pd.read_csv(saved)) == 48


def test_elexon_empty_week_stops_before_saving(tmp_path, monkeypatch):
    old = tmp_path / "elexon_mid.csv"
    old.write_text("good data")
    week = [{"startTime": "2026-01-01T00:00:00Z", "settlementDate": "2026-01-01",
             "settlementPeriod": 1, "price": 50, "volume": 100}]
    replies = iter([week, []])
    monkeypatch.setattr(fe, "get_rows", lambda *a: next(replies))
    monkeypatch.setattr(fe.time, "sleep", lambda s: None)
    with pytest.raises(SystemExit, match="Not saved"):
        fe.fetch("mid", date(2026, 1, 1), date(2026, 1, 14), tmp_path)
    assert old.read_text() == "good data"


def test_agile_missing_later_page_stops(monkeypatch):
    replies = iter([{"results": [{"valid_from": "2026-01-01T00:00:00Z"}], "next": "page2"}, None])
    monkeypatch.setattr(fo, "get_json", lambda *a: next(replies))
    monkeypatch.setattr(fo.time, "sleep", lambda s: None)
    day = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with pytest.raises(SystemExit, match="Not saved"):
        fo.fetch_rates("AGILE-TEST", "E", day, day)


def test_agile_unknown_product_is_skipped(monkeypatch):
    monkeypatch.setattr(fo, "get_json", lambda *a: None)
    day = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert fo.fetch_rates("AGILE-TEST", "E", day, day).empty
