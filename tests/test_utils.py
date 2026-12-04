import hashlib
import hmac
from datetime import datetime, timezone

from app.geosat import match_vessel
from app.utils import (
    compass_id,
    format_coord,
    format_date_wib,
    format_number_id,
    mask_number,
    normalize_phone,
    verify_webhook_signature,
)


def test_number_format_follows_srs_3_1():
    assert format_number_id(1250) == "1.250"
    assert format_number_id(12.6, 1) == "12,6"
    assert format_number_id(7.45, 1) == "7,5"
    assert format_number_id(0.8, 1) == "0,8"
    assert format_coord(-6.102344) == "-6.10234"


def test_date_is_wib():
    assert format_date_wib(datetime(2026, 10, 25, 14, 5)) == "25 Okt 2026 14:05 WIB"
    assert format_date_wib(datetime(2026, 10, 25, 7, 5, tzinfo=timezone.utc)) == "25 Okt 2026 14:05 WIB"


def test_compass():
    assert compass_id(85) == "Timur"
    assert compass_id(12) == "Utara"
    assert compass_id(225) == "Barat Daya"
    assert compass_id(350) == "Utara"


def test_phone_normalization_and_mask():
    assert normalize_phone("0812-3456-7890") == "6281234567890"
    assert normalize_phone("+62 812 3456 7890") == "6281234567890"
    assert normalize_phone("81234567890") == "6281234567890"
    assert mask_number("6281234567890") == "6281******890"


def test_signature():
    body = b'{"a":1}'
    good = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(body, good, "s3cret")
    assert not verify_webhook_signature(body, good, "other")
    assert not verify_webhook_signature(body, None, "s3cret")
    assert not verify_webhook_signature(body + b" ", good, "s3cret")


def test_match_vessel_ignores_case_and_prefix():
    vessels = [{"name": "KM Bahari Jaya"}, {"name": "KM Samudra Indah"}, {"name": "KM Bahari Jaya 2"}]
    assert match_vessel(vessels, "bahari jaya")["name"] == "KM Bahari Jaya"
    assert match_vessel(vessels, "KM SAMUDRA INDAH")["name"] == "KM Samudra Indah"
    assert match_vessel(vessels, "samudra")["name"] == "KM Samudra Indah"
    assert match_vessel(vessels, "bahari") is None
    assert match_vessel(vessels, "Mutiara Timur") is None


def test_llm_ship_name_must_appear_in_message():
    from app.llm_service import _mentioned

    assert _mentioned("KM Bahari Jaya", "posisi bahari jaya dong")
    assert _mentioned("Laut Biru", "BBM KM LAUT BIRU berapa?")
    assert not _mentioned("KM Bahari Jaya", "lokasi kapal dong")
    assert not _mentioned("KM Laut Biru", "kondisi laut di sekitar kapal")


def test_match_vessel_needs_every_named_word():
    vessels = [{"name": "BG LUD 330 12"}, {"name": "KM. BINTANG ASIA"}, {"name": "ORBIT PROTOTYPE"}]
    assert match_vessel(vessels, "BG MAD 330 2") is None
    assert match_vessel(vessels, "bumi orbit") is None
    assert match_vessel(vessels, "bintang orbit") is None
    assert match_vessel(vessels, "orbit")["name"] == "ORBIT PROTOTYPE"
    assert match_vessel(vessels, "lud 330")["name"] == "BG LUD 330 12"
    assert match_vessel(vessels, "bintang")["name"] == "KM. BINTANG ASIA"
