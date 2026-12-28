"""WELFARE ITEM 2: the limit board's drawing in ngspice, a few of the cases that hardware/spice/limit_runs.py runs in full. SIMULATED with our own models; no board exists.

The drawing itself is simulated, so a changed value or wire changes these too. Light at 65 W/m2 per ampere is ASSUMED until the bench has measured it.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "hardware/spice"), str(ROOT / "hardware/gen")]

import limit  # noqa: E402
import limit_runs as runs  # noqa: E402

pytestmark = [pytest.mark.kicad, pytest.mark.ngspice]


@pytest.fixture(scope="module")
def parts() -> dict:
    return limit.drawing()


def test_it_lights_only_after_the_check_and_gives_what_the_driver_gives(parts) -> None:
    got = runs.case(parts, "start at the highest level")
    assert got["ok"] and 0.12 < got["first_ok"] < 0.6
    assert got["end"] == pytest.approx(1.0, abs=0.005) and got["peak"] < 1.10 and not got["holds"]


def test_a_failed_driver_is_held_at_the_limit(parts) -> None:
    got = runs.case(parts, "the same, box's switch at 1.39 A")
    assert got["end"] == pytest.approx(1.088, rel=4e-3) and got["holds"] and got["peak"] < 4.5
    late = [(t, v) for t, v in zip(got["w"]["t"], got["w"][runs.LIGHT], strict=True) if t > 0.4]
    assert sum(b[0] - a[0] for a, b in zip(late, late[1:], strict=False) if a[1] > 71.4 / 65) < 200e-6


DEAD = limit.Fault("short", "Q101", ("2", "3"))
MUTE = limit.Fault("stuck", "U104", ("1",), 0.0)


OPEN_GATE = limit.Fault("open", "Q101", ("1",))


@pytest.mark.parametrize("driver", ["healthy", "short"])
def test_an_open_gate_joint_goes_dark(parts, driver) -> None:
    """Dark but for the LED's 1 mA, once its check is over. By the resistor on the legs: without it the model still goes dark, by its own leakage alone: so the gate's leg must sit at its source."""
    w = limit.run(limit.deck(parts, limit.Around(amps=1.0, driver=driver), limit.Seal(1.088), 0.7, faults=(OPEN_GATE,)), "v(cut0_1)", "v(led_s)", limit.LIGHT)
    assert max(limit.between(w, limit.LIGHT, 0.6, 0.7)) < 0.002
    assert abs(limit.mean(w, "v(cut0_1)", 0.6, 0.7) - limit.mean(w, "v(led_s)", 0.6, 0.7)) < 0.05


@pytest.mark.parametrize("stuck, deaf, shown", [(5.0, True, "off"), (2.0, True, "through"), (5.0, False, "off")], ids=["stuck at 5 W/m2", "stuck at 2 W/m2", "5 W/m2 too much"])
def test_a_driver_that_gives_light_at_level_0_is_found_in_the_last_two_steps(parts, stuck, deaf, shown) -> None:
    got, said = runs.tested(parts, stuck=stuck, deaf=deaf), runs.selftest()
    assert 0.155 < got["zero"] < 0.24 and got["held"] < said["high"]  # the first two steps let it by
    assert got["off"] > runs.OFF if shown == "off" else got["through"] < said["dead"]
    assert got["peak at FULL's end"] < 1.12  # the flash stays at the limit


@pytest.mark.parametrize("amps, fault, held, through", [(1.088, None, True, True), (0.511, None, True, True), (1.088, DEAD, False, True), (1.088, MUTE, True, False)],
                         ids=["sound", "sound, sealed low", "transistor shorted", "measurement dead"])
def test_the_self_test_finds_a_dead_limiter_and_a_dead_measurement(parts, amps, fault, held, through) -> None:
    got, said = runs.tested(parts, amps, faults=(fault,) if fault else ()), runs.selftest(amps)
    assert (got["held"] < said["high"]) == held and (got["through"] > said["dead"]) == through
    assert got["peak at FULL's end"] < 0.005 and got["peak in the test"] < 0.2 and got["peak after"] < 0.2
    assert abs(got["off"]) < 0.001
    if not fault:
        assert got["held"] == pytest.approx(said["board"], abs=5e-4)


@pytest.mark.parametrize("name", ["wrong LED", "no LED", "the tab's sensor never fitted"])
def test_what_must_not_light_does_not(parts, name) -> None:
    got = runs.case(parts, name)
    assert not got["ok"] and got["end"] < 0.03 and got["peak"] < 0.03


@pytest.mark.parametrize("name", ["too hot for 0.1 s at 0.5 s", "the transistor's tab too hot at 0.5 s, cool again at 0.6 s", "the sensor's signal wire touches the tab at 0.5 s"])
def test_heat_makes_dark_and_stays_so(parts, name) -> None:
    got = runs.case(parts, name)
    assert not got["cool"] and got["end"] < 0.03
    assert max(v for t, v in zip(got["w"]["t"], got["w"][runs.LIGHT], strict=True) if 0.3 < t < 0.49) > 0.95  # it was lit


def test_a_plug_pulled_and_put_back_stays_dark(parts) -> None:
    got = runs.case(parts, "plug pulled at 0.5 s, back at 0.6 s")
    assert not got["ok"] and got["end"] < 0.03
