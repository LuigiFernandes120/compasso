from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.compositions.forms import CompositionForm, IsrcField
from apps.compositions.models import Composition, MusicalKey
from apps.compositions.validators import normalize_isrc, validate_isrc, validate_not_future

from .factories import CompositionFactory


@pytest.mark.django_db
class TestBpm:
    @pytest.mark.parametrize("bpm", [None, 20, 120, 300])
    def test_accepts_limits(self, user, bpm):
        assert CompositionFactory(by=user, bpm=bpm).bpm == bpm

    @pytest.mark.parametrize("bpm", [0, 19, 301])
    def test_rejects_outside_range(self, user, bpm):
        with pytest.raises(ValidationError) as exc:
            CompositionFactory(by=user, bpm=bpm)
        assert "bpm" in exc.value.message_dict

    def test_database_also_rejects(self, user):
        composition = CompositionFactory(by=user)

        with pytest.raises(IntegrityError), transaction.atomic():
            Composition.objects.filter(pk=composition.pk).update(bpm=301)


class TestIsrc:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("br-abc-24-00001", "BRABC2400001"),
            (" BR ABC 24 00001 ", "BRABC2400001"),
            ("BRA1C2400001", "BRA1C2400001"),
            ("", ""),
            (None, ""),
        ],
    )
    def test_normalize(self, raw, expected):
        assert normalize_isrc(raw) == expected

    def test_valid(self):
        validate_isrc("BRABC2400001")

    @pytest.mark.parametrize(
        "value",
        [
            "BR-ABC-24-00001",  # o validador recebe o código já sem hífens
            "BRABC240001",
            "BRABC24000011",
            "1RABC2400001",
            "BRABCXX00001",
            "brabc2400001",
            "BRABC2400001\n",
            "BRABC24٠٠٠٠١",
        ],
    )
    def test_invalid(self, value):
        with pytest.raises(ValidationError):
            validate_isrc(value)

    def test_form_field_accepts_hyphens(self):
        assert IsrcField(required=False).clean("br-abc-24-00001") == "BRABC2400001"


def test_key_has_24_options():
    assert len(MusicalKey.values) == 24
    assert sum(value.endswith("m") for value in MusicalKey.values) == 12


@pytest.mark.django_db
def test_unknown_key_is_rejected(user):
    with pytest.raises(ValidationError):
        CompositionFactory(by=user, key="H")


class TestDate:
    def test_future_is_rejected_and_today_is_accepted(self):
        today = timezone.localdate()
        validate_not_future(today)
        with pytest.raises(ValidationError):
            validate_not_future(today + timedelta(days=1))

    def test_uses_local_date(self):
        # 22h em Manaus já é o dia seguinte em UTC: "amanhã" continua sendo futuro.
        now = datetime(2026, 5, 10, 22, 0, tzinfo=ZoneInfo("America/Manaus"))
        with time_machine.travel(now, tick=False), pytest.raises(ValidationError):
            validate_not_future(datetime(2026, 5, 11).date())


@pytest.mark.django_db
def test_form_reports_every_invalid_field(user):
    form = CompositionForm(
        {
            "title": "",
            "status": "draft",
            "composed_on": (timezone.localdate() + timedelta(days=1)).isoformat(),
            "key": "H",
            "bpm": "301",
            "isrc": "BR-1",
            "tag_names": "x" * 41,
        },
        user=user,
    )

    assert set(form.errors) == {"title", "composed_on", "key", "bpm", "isrc", "tag_names"}
