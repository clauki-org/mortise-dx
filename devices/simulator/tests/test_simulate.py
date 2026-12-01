# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử phần thuần của bộ giả lập: danh sách thiết bị demo đọc được, tin đúng dạng của hợp đồng
# (contracts/device-message.schema.json: khóa observedAt và measurements, số đo là số hay true/false),
# --set ép đúng số đo, nhịp ngày đêm (rhythm.py) và mất tín hiệu (state.py).

import json
import random
from datetime import UTC, datetime
from pathlib import Path

import pytest

import rhythm
from simulate import SendError, apply_overrides, load, message, parse_override, send
from state import DROPOUT, NORMAL, Simulator

DEVICES = str(Path(__file__).resolve().parent.parent / "devices.yaml")
COMPANY = str(Path(__file__).resolve().parent.parent / "dien-mat-troi.yaml")
NOON = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)  # thứ Tư
MIDNIGHT = datetime(2026, 12, 2, 0, 30, tzinfo=UTC)


def ticked(path: str, moment: datetime, overrides: list[str] = ()) -> list:
    devices = load(path)
    apply_overrides(devices, list(overrides), path)
    return Simulator(devices, random.Random(1), dropouts=False).tick(moment, 5, 0)


@pytest.mark.parametrize("path", [DEVICES, COMPANY, f"{DEVICES},{COMPANY}"])
def test_demo_devices_only_use_known_measurements(path):
    devices = load(path)
    assert devices and all(set(d.measurements) <= rhythm.START.keys() for d in devices)


def test_new_demo_devices_are_listed_for_seed():
    names = {(d.tenant, d.device) for d in load(f"{DEVICES},{COMPANY}")}
    assert {
        ("xa-b", "meter-01"),
        ("xa-b", "room-101"),
        ("xa-a", "server-room-01"),
        ("dmt", "meter-d04"),
    } <= names


def test_every_measurement_has_a_label():
    assert rhythm.INFO.keys() == rhythm.START.keys()


def test_power_follows_daylight():
    rng = random.Random(2)
    assert rhythm.power(0.5, rng) == 0 and rhythm.power(19, rng) == 0 and rhythm.power(5.9, rng) == 0
    day = [rhythm.power(hour / 10, rng) for hour in range(61, 180)]
    assert min(day) >= rhythm.POWER_FLOOR
    assert rhythm.power(12, random.Random(3)) > rhythm.power(7, random.Random(3))


def test_power_stays_above_low_output_threshold_in_daylight_unless_forced():
    sent = ticked(COMPANY, NOON)
    assert all(d.values["power"] >= 2.5 for d in sent)
    forced = ticked(COMPANY, NOON, ["dmt/meter-d03:power=0.5"])
    assert next(d for d in forced if d.device == "meter-d03").values["power"] == 0.5


def test_power_is_zero_at_night_and_energy_does_not_grow():
    sent = ticked(COMPANY, MIDNIGHT)
    assert all(d.values["power"] == 0 and d.values["energy"] == 0 for d in sent)


def test_temperature_peaks_in_the_afternoon():
    assert rhythm.temperature(15, random.Random(1)) > rhythm.temperature(3, random.Random(1)) + 5


def test_humidity_stays_below_archive_threshold():
    value, rng = 60.0, random.Random(4)
    for _ in range(2000):
        value = rhythm.humidity(value, rng)
        assert value < 75


def test_occupied_mostly_in_office_hours():
    rng = random.Random(5)
    office = sum(rhythm.occupied(datetime(2026, 12, 2, 10, 0), rng) for _ in range(500))
    night = sum(rhythm.occupied(datetime(2026, 12, 2, 22, 0), rng) for _ in range(500))
    weekend = sum(rhythm.occupied(datetime(2026, 12, 5, 10, 0), rng) for _ in range(500))
    assert office > 350 and night < 60 and weekend < 60


def test_local_time_uses_offset():
    assert rhythm.local_time(7, datetime(2026, 12, 2, 5, 0, tzinfo=UTC)).hour == 12


def test_once_sends_every_device():
    devices = load(f"{DEVICES},{COMPANY}")
    for device in devices:
        device.dropout = 1.0
    assert len(Simulator(devices, random.Random(1), dropouts=False).tick(NOON, 5, 0)) == len(devices)


def test_dropout_silences_for_a_while_then_resumes():
    devices = load(DEVICES)[:1]
    devices[0].dropout = 1.0
    simulator = Simulator(devices, random.Random(1))
    assert simulator.tick(NOON, 5, 0) == []
    assert simulator.snapshot("xa-a", 1)["devices"][0]["state"] == DROPOUT
    devices[0].dropout = 0.0
    assert simulator.tick(NOON, 5, 200) == devices
    assert simulator.snapshot("xa-a", 200)["devices"][0]["state"] == NORMAL


def test_override_suppresses_random_dropout():
    devices = load(DEVICES)[:1]
    devices[0].dropout = 1.0
    simulator = Simulator(devices, random.Random(1))
    simulator.override("xa-a", "archive-01", "humidity", 78, 0)
    assert [d.values["humidity"] for d in simulator.tick(NOON, 5, 0)] == [78]


def test_message_has_only_contract_fields_and_values():
    device = ticked(DEVICES, NOON)[0]
    body = json.loads(message(device, "2026-12-02T05:00:00Z"))
    assert set(body) == {"observedAt", "measurements"}
    assert set(body["measurements"]) == set(device.measurements)
    assert all(isinstance(v, int | float | bool) for v in body["measurements"].values())


def test_override_forces_one_measurement():
    sent = ticked(DEVICES, NOON, ["xa-a/archive-01:humidity=78"])
    assert next(d for d in sent if d.topic == "mortise/xa-a/archive-01").values["humidity"] == 78


@pytest.mark.parametrize("text", ["xa-a/archive-01", "xa-a/archive-01:humidity=abc"])
def test_malformed_override_is_refused(text):
    with pytest.raises(SystemExit):
        parse_override(text)


def test_override_of_unknown_measurement_is_refused():
    with pytest.raises(SystemExit):
        apply_overrides(load(DEVICES), ["xa-a/archive-01:power=1"], DEVICES)


class OfflineClient:
    published = 0

    def is_connected(self) -> bool:
        return False

    def publish(self, *_args, **_kwargs):
        self.published += 1
        raise AssertionError("không được xếp tin khi chưa kết nối")


def test_long_run_skips_device_that_is_not_connected():
    client, device = OfflineClient(), load(DEVICES)[0]
    with pytest.raises(SendError):
        send(client, device, b"{}", once=False)
    assert client.published == 0
