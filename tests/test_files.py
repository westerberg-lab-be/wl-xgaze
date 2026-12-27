"""What a session leaves, read by `wl_xgaze.files`: every image has its row, a refused number is kept and marked,
and what is cut or missing is named. The format is `docs/contracts/xgaze-files.md`.

The sessions here are the C++ recorder's own: `xgaze-track` on small videos, or `xgaze_record_tool`, which plays the
path's part to a recorder pulse by pulse where a session must be long. Build them first (README)."""

from __future__ import annotations

import hashlib
import json
import math
import pickle
import random
import re
import shutil
import signal
import subprocess
import sys
import time
import zlib

import numpy as np
import pytest
import sessions
from pictures import ROOT, UM, look, program
from sessions import HIGH, MS, WIDE, alone, apart, compared, judged, record, same, sample_of, together

from wl_xgaze import files, live, packed, rawvideo, timepeer
from wl_xgaze.finder import Settings, _Look
from wl_xgaze.live import Barcode, Flag, Mark
from wl_xgaze.rawvideo import Eye, Record

IMAGES = 240
ROW, PATCH = 440, 2344  #: bytes
CONTRACT = ROOT / "docs" / "contracts" / "xgaze-files.md"
#: The clock C++ has; on a Mac, Python's own is another.
OURS = getattr(time, "CLOCK_MONOTONIC_RAW", time.CLOCK_MONOTONIC) if sys.platform == "darwin" else time.CLOCK_MONOTONIC
EYES = (("left", Eye.LEFT), ("right", Eye.RIGHT))
SIGNALS = [(eye, signal) for eye, _ in EYES for signal in ("fine", "coarse")]


@pytest.fixture(scope="module")
def ran(tmp_path_factory):
    """One session of the whole program, and the samples it sent. Nobody changes it: `copied` is for that."""
    folder = tmp_path_factory.mktemp("session")
    sessions.two_eyes(folder, IMAGES)
    sessions.settings_file(folder, sessions.camera_file(folder), "barcode_bit = 2\nbarcode_inverted = true\nbarcode_read_at_ns = 250\n"
                           "barcode_read_at_error_ns = 40\n")
    messages, said = record(folder, "one")
    return folder, messages, said


def test_xgaze_track_records_condensed_unless_told_full(ran, tmp_path):
    """No `--video` is condensed (PI, 2026-12-13); the session in `ran` was told "full" and says so."""
    sessions.two_eyes(tmp_path, IMAGES)
    sessions.settings_file(tmp_path, sessions.camera_file(tmp_path), "barcode_bit = 2\nbarcode_inverted = true\nbarcode_read_at_ns = 250\n"
                           "barcode_read_at_error_ns = 40\n")
    record(tmp_path, "one", video=None)
    assert opened(tmp_path).about["video"]["kept"] == "condensed"
    assert opened(ran[0]).about["video"]["kept"] == "full"


def opened(folder, name="one", number=1) -> files.Session:
    return files.open(folder / name / "xgaze" / str(number), folder / "storage")


@pytest.fixture
def copied(ran, tmp_path):
    shutil.copytree(ran[0] / "one", tmp_path / "one")
    shutil.copytree(ran[0] / "storage", tmp_path / "storage")
    return tmp_path


class Fed:
    """A session made line by line (`tests/cpp/feed.hpp` says what each letter of an eye means)."""

    def __init__(self, folder, rate=1000, video="full", wide=8, high=8, minute_s=60.0, **more):
        """`more`: settings of `tests/cpp/record_tool.cpp`'s feed, `lab_s=…` and the like."""
        (folder / "storage").mkdir(exist_ok=True)
        self.folder, self.lines = folder, []
        self.args = [program("xgaze_record_tool"), "feed", folder / "one" / "xgaze", "eyes", folder / "storage", "one",
                     video, str(rate), str(wide), str(high), str(minute_s), *(f"{k}={v}" for k, v in more.items())]

    def pulses(self, pulses, how=lambda pulse: "g g"):
        self.lines += [f"{p} {how(p)}" for p in pulses]
        return self

    def say(self, *lines):
        self.lines += lines
        return self

    def end(self, number=1) -> files.Session:
        run = subprocess.run(self.args, input="\n".join(self.lines), text=True, capture_output=True, timeout=120)
        assert run.returncode == 0, run.stderr + run.stdout
        return opened(self.folder, number=number)


# Every image has its row --------------------------------------------------------------------------------


def test_every_image_has_its_row(tmp_path):
    """10 s at 1000/s through the whole path: images dropped in one eye and in both, late ones, and one camera
    dead for 2 s. (Gray pictures, in which nothing is found.)"""
    rng = random.Random(6)
    dropped = {eye: set(rng.sample(range(1, 9999), 40)) | {500, 501, 502} for _, eye in EYES}
    dropped[Eye.RIGHT] |= set(range(6000, 8000))
    late = {eye: set(rng.sample(range(1, 9999), 40)) - dropped[Eye.LEFT] - dropped[Eye.RIGHT] for eye in dropped}
    for name, eye in EYES:
        rawvideo.write(tmp_path / f"{name}.ximg", (
            Record(eye, Barcode.LOW, 50 + k, k, k * MS + (MS // 2 if k in late[eye] else 0) + 1, 950_000, 64, 64,
                   sessions.START_NS + k * MS + (MS // 2 if k in late[eye] else 0), bytes([k % 250]) * 4096)
            for k in range(10_000) if k not in dropped[eye]))
    sessions.settings_file(tmp_path, sessions.camera_file(tmp_path, 64, 64))
    record(tmp_path, "one")
    session = opened(tmp_path)
    rows = session.rows
    assert len(rows) == 10_000 and (rows.pulse == np.arange(10_000)).all()
    for name, eye in EYES:
        missing = np.isin(rows.pulse, sorted(dropped[eye]))
        assert (rows[f"{name}_came"] == ~missing).all()
        for mark in ("fine_mark", "coarse_mark", "judged_fine_mark", "judged_coarse_mark"):
            assert ((rows[f"{name}_{mark}"] == Mark.NO_IMAGE) == missing).all(), mark
        assert (rows[f"{name}_frame"][~missing] == rows.pulse[~missing] + 50).all()
        assert [i.pulse for i in session.video(eye)] == rows.pulse[~missing].tolist()
        only = late[eye] - late[Eye.LEFT if eye is Eye.RIGHT else Eye.RIGHT]
        assert (rows[f"{name}_fine_mark"][sorted(only)] == Mark.LATE).all() and only
    nothing = sorted(dropped[Eye.LEFT] & dropped[Eye.RIGHT])
    assert {500, 501, 502} <= set(nothing)
    # No rig was asked, and the middle of each exposure is there all the same, by this PC's clock: stepped, from 1 s on.
    # Not where the left eye's image is missing within half a second of the right camera's return: its clock is not known yet.
    unknown = [k for k in dropped[Eye.LEFT] if 8000 <= k < 8600]
    on_time = np.setdiff1d(np.arange(1000, 10_000), [*nothing, *unknown, *late[Eye.LEFT], *late[Eye.RIGHT]])
    off = np.abs(rows.mid_pc_ns[on_time] - (1_000_000_000 + on_time * MS - 475_000))  # each image came as its exposure ended
    assert (off <= rows.mid_pc_error_ns[on_time]).all() and rows.mid_pc_error_ns[on_time].max() < MS
    assert (rows.sample_flags[on_time] & Flag.ARRIVAL_TIME).all()
    assert (rows.sent[nothing] == 0).all() and (rows.mid_ns[nothing] == 0).all()
    assert session.check() == []


def triggered(folder, missed=None, clock=None, rate=1000, triggers=1200, count=None, late=None):
    """Two cameras on one trigger, played by `xgaze-track`: `missed[eye]`, the triggers that camera did not see, so its back end
    counted no image for them; `clock[eye](t)`, ns added to that camera's clock at trigger t; `count(k)`, the back end's count of its
    k-th image (k by default); `late[eye]`, {trigger: ns} an image of that camera arrived late. Every other image arrives at once after
    its exposure, and each is played when it arrived. A file's camera has an
    `image_delay` of 0 (`xgaze-track`), so `CameraClock` knows its clock from half a second on; before that, the tracker is as it is
    with a camera whose delay nobody measured. Rows by `files`."""
    period = 1_000_000_000 // rate
    for name, eye in EYES:
        seen = [t for t in range(triggers) if t not in (missed or {}).get(eye, ())]
        shift = (clock or {}).get(eye, lambda t: 0)
        lateness = (late or {}).get(eye, {})
        rawvideo.write(folder / f"{name}.ximg", (
            Record(eye, Barcode.LOW, 50 + k, count(k) if count else k, t * period + shift(t) + 1, 950_000, 64, 64,
                   sessions.START_NS + t * period + lateness.get(t, 0), bytes(4096))
            for k, t in enumerate(seen)))
    sessions.settings_file(folder, sessions.camera_file(folder, 64, 64, rate_hz=float(rate)))
    record(folder, "one")
    return opened(folder)


def told(session, event):
    return [(e["eye"], e["pulse"]) for e in session.events if e["event"] == event]


def test_a_trigger_one_camera_missed_leaves_a_gap_in_that_eye_alone(tmp_path):
    """The left camera misses triggers 300, 301 and 900, the right one 700 and 900, and their back ends count only the images
    they gave. Each image is placed by its camera's own clock (the PI, 2026-12-21): a miss is a row without that eye's image, and
    every other row holds both eyes' images of one trigger. Before, the left eye stood two triggers late from 300 on."""
    session = triggered(tmp_path, missed={Eye.LEFT: {300, 301, 900}, Eye.RIGHT: {700, 900}})
    rows = session.rows
    assert rows.pulse.tolist() == list(range(1200))
    assert np.flatnonzero(rows.left_came == 0).tolist() == [300, 301, 900]
    assert np.flatnonzero(rows.right_came == 0).tolist() == [700, 900]
    both = (rows.left_came == 1) & (rows.right_came == 1)
    assert (rows.right_camera_ns[both] == rows.left_camera_ns[both]).all(), "both images of each row began at one trigger"
    assert (rows.left_frame[rows.left_came == 1] == 50 + np.arange(1197)).all(), "the camera's own count, as it gave it"
    assert told(session, "trigger_unsure") == [] and told(session, "camera_clock_set") == []
    assert session.check() == []


def test_two_images_of_one_trigger_are_one_row_whatever_their_clocks_say(tmp_path):
    """wl-xpreproc's question (2026-12-21): two images, one an eye, that the clocks put at one trigger are one row with both eyes,
    as before. The right camera's clock began 7 s after the left's and wavers by a tenth of a period either way."""
    waver = {Eye.RIGHT: lambda t: 7_000_000_000 + (100_000 if t % 3 == 1 else -100_000 if t % 3 == 2 else 0)}
    session = triggered(tmp_path, clock=waver, triggers=600)
    rows = session.rows
    assert rows.pulse.tolist() == list(range(600))
    assert (rows.left_came == 1).all() and (rows.right_came == 1).all()
    assert (rows.left_frame == rows.right_frame).all()
    assert told(session, "trigger_unsure") == [] and told(session, "camera_clock_set") == []


def test_a_camera_clock_that_is_set_is_said_and_costs_no_row(tmp_path):
    """The right camera's clock is set back 50 ms at trigger 400: `camera_clock_set` at that image, which takes its back end's
    count, and the rows stay as they were."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: -50_000_000 if t >= 400 else 0}, triggers=800)
    rows = session.rows
    assert rows.pulse.tolist() == list(range(800)) and (rows.right_came == 1).all() and (rows.left_came == 1).all()
    assert told(session, "camera_clock_set") == [("right", 400)]
    (line,) = [e for e in session.events if e["event"] == "camera_clock_set"]
    assert line["why"] == "the camera's clock ran backward" and line["count"] == 1
    assert told(session, "trigger_unsure") == []


def clock_lines(session):
    return [(e["eye"], e["pulse"], e["count"], e["why"]) for e in session.events if e["event"] == "camera_clock_set"]


FORWARD = ("the clock said triggers the count did not see, and the image came half a period or more sooner after its exposure than "
           "this camera's recent quickest: the camera's clock was set forward")


@pytest.mark.parametrize("periods", [2.0, 2.4])
def test_a_camera_clock_set_forward_is_said_and_costs_no_row(tmp_path, periods):
    """Review C1 of 2026-12-21: the right camera's clock is set forward by 2 and by 2.4 periods at trigger 400, before `CameraClock`
    knows it (as with a camera whose delay nobody measured). Its clock alone would read 2 triggers missed; its image came 2 periods sooner after its stamped exposure than
    any before, so it is a clock set, said, and the count is taken: no row without an image, and the eyes stay on one trigger."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: round(periods * 1_000_000) if t >= 400 else 0}, triggers=800)
    rows = session.rows
    assert rows.pulse.tolist() == list(range(800)) and (rows.right_came == 1).all() and (rows.left_came == 1).all()
    assert (rows.left_frame == rows.right_frame).all(), "each row the two cameras' images of one trigger"
    assert clock_lines(session) == [("right", 400, 1, FORWARD)]
    assert told(session, "trigger_unsure") == []


def test_a_camera_clock_set_forward_at_a_missed_trigger_is_said(tmp_path):
    """XY-121: the right camera misses trigger 400 and its clock is set forward by 2 periods at the next image. Before 2026-12-25 that read
    as three triggers missed, and nothing said so: the eye stood 2 late for the rest of the count. Now it is said, and the image takes the
    count's step, so the eye stands one early from that line on, by the trigger that was missed."""
    session = triggered(tmp_path, missed={Eye.RIGHT: {400}}, clock={Eye.RIGHT: lambda t: 2_000_000 if t > 400 else 0}, triggers=800)
    rows = session.rows
    assert clock_lines(session) == [("right", 400, 1, FORWARD)]
    assert told(session, "trigger_unsure") == []
    both = (rows.left_came == 1) & (rows.right_came == 1)
    apart = rows.right_frame[both].astype(int) - rows.left_frame[both].astype(int)
    assert rows.pulse[both].tolist() == list(range(799)) and (apart == 0).all(), "both by their counts, which one missed trigger parts"


HID = ("the image came half a period or more sooner after its exposure than this camera's quickest before the triggers last counted as missed: the "
       "camera's clock was set forward there, a late image hid it, and the images from there on, this one and this count's after it too, may stand too "
       "far ahead")


def test_a_step_that_a_late_image_hid_says_so_in_its_own_words(tmp_path):
    """The right camera's clock is set forward by a period at trigger 300, whose image comes 0.7 of a period late: it is read as one after a missed
    trigger, a row without an image. The next, on time, shows the step. The clock says no trigger there that the count did not see, so the words of
    the plain step would be untrue; and the eye stands a trigger ahead from 301 on, which its line says."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: 1_000_000 if t >= 300 else 0}, late={Eye.RIGHT: {300: 700_000}}, triggers=450)
    rows = session.rows
    assert np.flatnonzero(rows.right_came[:450] == 0).tolist() == [300]
    assert clock_lines(session) == [("right", 302, 1, HID)]
    assert told(session, "trigger_unsure") == []
    after = slice(301, 450)
    assert (rows.left_frame[after].astype(int) - rows.right_frame[after].astype(int) == 1).all(), "the image of the trigger before"


MAY_BE_AHEAD = ("triggers were counted as missed, and soon after, before that could be borne out, the camera's clock was found set, could not say which trigger "
                "an image is, or went long without one: if what was counted was the clock set forward, which a late image hides, this image and this count's "
                "after it stand too far ahead")
EARLY = "an image came sooner than any image can: the camera's clock was set"


def test_a_hidden_step_that_the_clock_s_own_check_finds_says_so_too(tmp_path):
    """The same at trigger 1100, where the camera's clock is known and `CameraClock` finds the step before the match does. The sentence of its own
    must win: with "sooner than any image can" alone, nothing said that the eye stands a trigger ahead for good."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: 1_000_000 if t >= 1100 else 0}, late={Eye.RIGHT: {1100: 1_200_000, 1101: 300_000}},
                        triggers=1300)
    assert clock_lines(session) == [("right", 1102, 1, HID)]
    assert told(session, "trigger_unsure") == []
    assert (session.rows.left_frame[1101:1300].astype(int) - session.rows.right_frame[1101:1300].astype(int) == 1).all()


@pytest.mark.parametrize("more, line", [(1_000_000, ("camera_clock_set", FORWARD)), (-3_000_000, ("camera_clock_set", "the camera's clock ran backward")),
                                        (-600_000, ("trigger_unsure", "the camera's clock could not say which trigger these images are: each took its "
                                                    "back end's count"))])
def test_a_step_or_a_doubt_while_another_step_may_be_hidden_says_that_the_eye_may_stand_ahead(tmp_path, more, line):
    """The right camera's clock is set forward by a period at trigger 200, hidden by late images, and set again at 205, or by so little that nobody can
    place the image. What is found there ends the search for the first step, and its own sentence says nothing of the images before it."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: (1_000_000 if t >= 200 else 0) + (more if t >= 205 else 0)},
                        late={Eye.RIGHT: dict.fromkeys(range(200, 206), 700_000)}, triggers=300)
    rows = session.rows
    assert np.flatnonzero(rows.right_came[:300] == 0).tolist() == [200]
    assert (rows.left_frame[201:300].astype(int) - rows.right_frame[201:300].astype(int) == 1).all(), "ahead for good, as before it was said"
    lines = [(e["event"], e["eye"], e["pulse"], e["count"], e["why"]) for e in session.events if e["event"] in ("camera_clock_set", "trigger_unsure")]
    assert sorted(lines) == sorted([(line[0], "right", 206, 1, line[1]), ("trigger_unsure", "right", 201, 1, MAY_BE_AHEAD)])
    (ahead,) = [e for e in session.events if e.get("why") == MAY_BE_AHEAD]
    assert ahead["value"] == 1.0, "so many triggers at most"


def test_a_plain_step_that_the_clock_s_own_check_finds_soon_after_a_miss_says_both(tmp_path):
    """The right camera truly misses trigger 1100, and at 1110 its clock is set forward by 0.3 of a period: too little to be what was counted as
    missed, so it is no hidden step; but the search for one ends there, and the files say so, with an "if"."""
    session = triggered(tmp_path, missed={Eye.RIGHT: {1100}}, clock={Eye.RIGHT: lambda t: 300_000 if t >= 1110 else 0}, triggers=1300)
    assert clock_lines(session) == [("right", 1110, 1, EARLY)]
    assert [(e["pulse"], e["why"]) for e in session.events if e["event"] == "trigger_unsure"] == [(1101, MAY_BE_AHEAD)]
    assert (session.rows.left_frame[1101:1300].astype(int) - session.rows.right_frame[1101:1300].astype(int) == 1).all(), "the true miss"


LATER = ("this camera's images have come a whole number of periods later after their exposures than before, 256 of them on end: if it missed a "
         "trigger as its clock was set back, this image and this count's after it stand a trigger early")


def test_a_camera_whose_images_come_a_period_later_for_good_is_said(tmp_path):
    """The right camera misses trigger 100 and its clock is set back a period at the next image. Its count and its clock then both say one
    step, and nothing can be seen at the time. What is left is that its images come a period later from then on, said once."""
    session = triggered(tmp_path, missed={Eye.RIGHT: {100}}, clock={Eye.RIGHT: lambda t: -1_000_000 if t > 100 else 0}, triggers=450)
    lines = [(e["eye"], e["pulse"], e["count"], round(e["value"], 3), e["why"]) for e in session.events if e["event"] == "trigger_unsure"]
    assert lines == [("right", 100, 1, 1.0, LATER)]
    assert told(session, "camera_clock_set") == []


@pytest.mark.parametrize("rate", [500, 1000])
def test_a_whole_step_that_the_clock_s_own_check_finds_soon_after_a_real_miss_is_no_hidden_one(tmp_path, rate):
    """The right camera truly misses trigger 1100, and at 1110 its clock is set forward by a period, no image late. The clock says a trigger there that the
    count did not see, so the step is new at that image, and no late image hid it: the plain words, and the line with an "if" beside them."""
    period = 1_000_000_000 // rate
    session = triggered(tmp_path, missed={Eye.RIGHT: {1100}}, clock={Eye.RIGHT: lambda t: period if t >= 1110 else 0}, rate=rate, triggers=1300)
    assert clock_lines(session) == [("right", 1110, 1, EARLY)]
    assert [(e["pulse"], e["value"], e["why"]) for e in session.events if e["event"] == "trigger_unsure"] == [(1101, 1.0, MAY_BE_AHEAD)]
    assert np.flatnonzero(session.rows.right_came == 0).tolist() == [1100]


def test_two_misses_before_a_doubt_are_two_triggers_ahead_at_most(tmp_path):
    """The right camera misses triggers 200 and 210, and its clock is set back by 0.6 of a period at 220: ahead by 2 at most, since the first."""
    session = triggered(tmp_path, missed={Eye.RIGHT: {200, 210}}, clock={Eye.RIGHT: lambda t: -600_000 if t >= 220 else 0}, triggers=300)
    assert [(e["pulse"], e["value"]) for e in session.events if e.get("why") == MAY_BE_AHEAD] == [(201, 2.0)]


LONG_LATE = ("its images came later than its clock allows, for half a second together: it was set, or ran off. If it was set back while images of this "
             "camera were missing, this count's images from there on, this one too, may stand early")


@pytest.mark.parametrize("rate, triggers, lines", [(1000, 1700, [LATER, LONG_LATE]), (500, 1300, [LONG_LATE]), (1000, 1050, [])])
def test_what_is_said_of_a_clock_set_back_while_images_are_missing(tmp_path, rate, triggers, lines):
    """As the page has it: the right camera misses trigger 850 and its clock is set back a period at the next image, its delay known. At 1000/s its
    images have come later 256 times on end before half a second is over, and both are said; at 500/s only the second is, 250 images on; and
    nothing where the recording ends sooner. What a reader can look at is there from the first image on: flag bit 0 is off, the eye's images arrive a
    period later against the other's, and the sample that went out had no number of that eye (mark 5)."""
    period = 1_000_000_000 // rate
    session = triggered(tmp_path, missed={Eye.RIGHT: {850}}, clock={Eye.RIGHT: lambda t: -period if t > 850 else 0}, rate=rate, triggers=triggers)
    rows = session.rows
    assert [e["why"] for e in session.events if e["event"] in ("camera_clock_set", "trigger_unsure")] == lines
    both = (rows.left_came == 1) & (rows.right_came == 1)
    apart = rows.right_arrived_ns[both].astype(np.int64) - rows.left_arrived_ns[both].astype(np.int64)
    assert (apart[:850] == 0).all() and (apart[850:] == period).all()
    assert ((rows.sample_flags[both] & 1)[600:850] == 1).all() and ((rows.sample_flags[both] & 1)[850:] == 0).all()
    assert (rows.right_fine_mark[both][850:] == 5).all() and (rows.left_fine_mark[both][850:] != 5).all()


@pytest.mark.parametrize("step_ns", [300_000, 2_000_000])
def test_a_clock_set_forward_on_a_camera_with_a_known_delay_is_its_clock_s_to_say(tmp_path, step_ns):
    """Review I3: with the camera's delay known and its clock learned, `CameraClock` finds the right camera's clock set forward at
    trigger 850 by 0.3 and by 2 periods ("sooner than any image can"), and that image takes the count: none is unsure, none missing,
    the eyes aligned. 0.3 of a period is too little for the arrivals alone, so this is the wiring from `CameraClock` to the match."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: step_ns if t >= 850 else 0})
    rows = session.rows
    assert rows.pulse.tolist() == list(range(1200)) and (rows.right_came == 1).all() and (rows.left_came == 1).all()
    assert (rows.left_frame == rows.right_frame).all()
    assert clock_lines(session) == [("right", 850, 1, "an image came sooner than any image can: the camera's clock was set")]
    assert told(session, "trigger_unsure") == []
    gaps = np.diff(rows.right_camera_ns.astype(np.int64))
    assert set(gaps[:849].tolist()) == set(gaps[850:].tolist()) == {1_000_000}


def test_a_camera_that_stopped_exposing_for_long_is_placed_by_its_clock_and_its_arrivals(tmp_path):
    """Review I1: the right camera sees none of triggers 400 to 699 (its trigger input failed, say) while its count rises by one.
    301 periods by this PC's arrivals, and its clock agrees: that place is taken, and said. The eyes stay on one trigger."""
    session = triggered(tmp_path, missed={Eye.RIGHT: set(range(400, 700))})
    rows = session.rows
    assert rows.pulse.tolist() == list(range(1200))
    assert np.flatnonzero(rows.right_came == 0).tolist() == list(range(400, 700)) and (rows.left_came == 1).all()
    both = (rows.left_came == 1) & (rows.right_came == 1)
    assert (rows.right_camera_ns[both] == rows.left_camera_ns[both]).all()
    unsure = [(e["eye"], e["pulse"], e["count"], round(e["value"], 3)) for e in session.events if e["event"] == "trigger_unsure"]
    assert unsure == [("right", 700, 1, 301.0)]
    (line,) = [e for e in session.events if e["event"] == "trigger_unsure"]
    assert "the whole periods between this PC's two arrivals were taken" in line["why"]
    # Review M3: it is timed when its image came, not when the camera's thread had last waited for one.
    assert abs(line["lab_ns"] - int(rows.lab_ns[700])) < 5_000_000


def test_after_a_long_pause_in_both_eyes_they_stay_on_one_trigger(tmp_path):
    """Review New-1, its probe E: the box stops for 5,500 periods (5.5 s at 1000/s) and both counts rise by one. The left camera's
    clock runs 300 parts per million fast against this PC's and the right's 200 slow, 1.65 periods over and 1.1 under across it. Both
    eyes are placed by this PC's two arrivals, which they share; before, the left took its count and the right its clock, 5,498 apart."""
    pause = range(400, 5_900)
    session = triggered(tmp_path, missed={eye: set(pause) for _, eye in EYES}, triggers=6_200,
                        clock={Eye.LEFT: lambda t: round(t * MS * 300e-6), Eye.RIGHT: lambda t: -round(t * MS * 200e-6)})
    rows = session.rows
    seen = (rows.left_came == 1) & (rows.right_came == 1)
    assert rows.pulse[seen].tolist() == [*range(400), *range(5_900, 6_200)] and ((rows.left_came == 1) == (rows.right_came == 1)).all()
    assert (rows.left_frame[seen] == rows.right_frame[seen]).all()
    unsure = [(e["eye"], e["pulse"], e["count"], e["why"]) for e in session.events if e["event"] == "trigger_unsure"]
    assert sorted(unsure) == [(eye, 5_900, 1, "after more than 250 periods without an image the count disagreed with the camera's clock: "
                               "the whole periods between this PC's two arrivals were taken, which the clock agreed with") for eye in ("left", "right")]


def test_after_a_long_pause_an_eye_placed_a_trigger_late_is_said(tmp_path):
    """Review 2, (b): the same pause, and the right camera's first image after it came 0.8 of a period late, too late to place: that
    eye stands a trigger late for the rest of the count, which no rule here can see at the time. Once 32 images have come after it
    its lateness is known, and a `trigger_unsure` says so at that image's pulse. One 0.6 late is placed right, and said, since it may
    not be (the window ends at 0.75 less what the image before's lateness could not be told to); one 0.3 late is placed right, unsaid."""
    pause = range(400, 5_900)
    for lateness, split in ((800_000, True), (600_000, False), (300_000, False)):
        folder = tmp_path / str(lateness)
        folder.mkdir()
        session = triggered(folder, missed={eye: set(pause) for _, eye in EYES}, triggers=6_200, late={Eye.RIGHT: {5_900: lateness}})
        rows = session.rows
        seen = (rows.left_came == 1) & (rows.right_came == 1)
        after = seen & (rows.pulse >= 5_900)
        assert (rows.left_frame[seen & (rows.pulse < 400)] == rows.right_frame[seen & (rows.pulse < 400)]).all()
        assert (rows.left_frame[after].astype(int) - rows.right_frame[after].astype(int) == (1 if split else 0)).all()
        late = [(e["eye"], e["pulse"], round(e["value"], 1)) for e in session.events
                if e["event"] == "trigger_unsure" and e["why"].startswith("the first image after more than 250 periods")]
        if split:
            at = rows[rows.pulse == 5_900]
            assert (at["left_came"].tolist(), at["right_came"].tolist()) == ([1], [0]), "the right a trigger late"
            assert late == [("right", 5_901, 0.8)]
        else:
            assert rows.pulse[seen].tolist() == [*range(400), *range(5_900, 6_200)]
            assert late == ([("right", 5_900, 0.6)] if lateness == 600_000 else [])


def test_a_clock_note_is_timed_when_its_image_came(tmp_path):
    """Review M3: both cameras see none of triggers 400 to 2999, 2.6 s, and their counts rise by one. At the next image each clock
    is learned again and each eye is placed by its clock and its arrivals; those lines are timed when that image came, not when the
    camera's thread had last waited for one, 2.6 s before, as the record tool runs the tracker in step (and the goldens with it)."""
    period = MS
    for name, eye in EYES:
        seen = [t for t in range(3200) if not 400 <= t < 3000]
        rawvideo.write(tmp_path / f"{name}.ximg", (
            Record(eye, Barcode.LOW, k, k, t * period + 1, 950_000, 64, 64, sessions.START_NS + t * period, bytes(4096))
            for k, t in enumerate(seen)))
    settings = sessions.settings_file(tmp_path, sessions.camera_file(tmp_path, 64, 64, rate_hz=1000.0))
    (tmp_path / "storage").mkdir()
    run = subprocess.run([program("xgaze_record_tool"), "path", tmp_path / "left.ximg", tmp_path / "right.ximg", settings,
                          tmp_path / "one" / "xgaze", "eyes", tmp_path / "storage", "one", "5", "5", tmp_path / "messages", "0", "0", "0",
                          "100", "300"], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr + run.stdout
    session = opened(tmp_path)
    rows = session.rows
    assert rows.pulse.tolist() == list(range(3200)) and np.flatnonzero(rows.left_came == 0).tolist() == list(range(400, 3000))
    lines = [e for e in session.events if e["event"] in ("camera_clock_set", "trigger_unsure")]
    assert sorted((e["event"], e["eye"], e["pulse"]) for e in lines) == [
        ("camera_clock_set", "left", 3000), ("camera_clock_set", "right", 3000), ("trigger_unsure", "left", 3000), ("trigger_unsure", "right", 3000)]
    assert all(abs(e["lab_ns"] - int(rows.lab_ns[3000])) < 5_000_000 for e in lines), [(e["lab_ns"], int(rows.lab_ns[3000])) for e in lines]


def with_broken(folder, images, every, never=()) -> files.Session:
    """One image in so many of each eye comes incomplete, the right's at the pulse after the left's. The left's of `never` never came."""
    period = 1_000_000
    for name, eye in EYES:
        rawvideo.write(folder / f"{name}.ximg", (
            Record(eye, Barcode.LOW, k, k, k * period + 1, 950_000, 64, 64, sessions.START_NS + k * period, bytes(4096))
            for k in range(images) if eye is Eye.RIGHT or k not in never))
    settings = sessions.settings_file(folder, sessions.camera_file(folder, 64, 64, rate_hz=1000.0))
    (folder / "storage").mkdir()
    run = subprocess.run([program("xgaze_record_tool"), "path", folder / "left.ximg", folder / "right.ximg", settings,
                          folder / "one" / "xgaze", "eyes", folder / "storage", "one", "99999", "99999", folder / "messages", "0", "0", "0",
                          f"broken={every}", "100", "300"], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr + run.stdout
    return opened(folder)


def why_not(session, eye) -> dict[int, str]:
    """What the reader says of each row without a whole image of that eye, by its place among the rows."""
    said = {row: session.why_not_whole(eye, row) for row in range(len(session.rows))}
    side = eye if isinstance(eye, str) else eye.name.lower()
    assert [row for row, why in said.items() if why is None] == np.flatnonzero(session.rows[f"{side}_came"] == 1).tolist()
    return {row: why for row, why in said.items() if why}


def test_a_gap_of_both_kinds_says_so(tmp_path):
    """The left's images 0, 1100, 2200 and 3300 come incomplete and the right's 1, 1101, 2201 and 3301; and the left's 500, 501, 1101 and 3400
    never come. So the left's 1100 and 1101 are one stretch with both kinds: nobody can say which of the two came."""
    session = with_broken(tmp_path, 3500, 1100, never={500, 501, 1101, 3400})
    assert why_not(session, Eye.LEFT) == {
        0: "incomplete", 500: "never came", 501: "never came", 1100: "one of them", 1101: "one of them", 2200: "incomplete", 3300: "incomplete",
        3400: "never came"}
    assert why_not(session, "right") == {1: "incomplete", 1101: "incomplete", 2201: "incomplete", 3301: "incomplete"}
    assert session.why_not_whole(Eye.LEFT, -100) == "never came" and session.why_not_whole(Eye.LEFT, -1) is None
    with pytest.raises(IndexError):
        session.why_not_whole(Eye.LEFT, 3500)
    with pytest.raises(ValueError):
        session.why_not_whole("both", 0)


def line(**more) -> dict:
    return {"lab_ns": 0, "run": 1, "pulse": 0, "event": "image_incomplete", "eye": "left", "count": 1, "restarts": 0, "after": None, "before": None,
            "why": "a test"} | more


@pytest.mark.parametrize("lines, said", [
    ([], {}),
    ([line(eye="right", count=2, after=9, before=12)], {}),  # the other eye's
    ([line(count=2, after=9, before=12)], {10: "incomplete", 11: "incomplete"}),
    ([line(count=1, after=9, before=12)], {10: "one of them", 11: "one of them"}),
    # More than there are places, or no whole image where it ends: that one was of a later count, which the eye's camera had not seen begin.
    ([line(count=3, after=9, before=12)], dict.fromkeys((10, 11, 20, 38, 39, 40), "one of them")),
    ([line(count=1, after=9, before=11)], dict.fromkeys((10, 11, 20, 38, 39, 40), "one of them")),
    ([line(count=3, after=9, before=21)], {10: "incomplete", 11: "incomplete", 20: "incomplete"}),  # several gaps, and each image accounted for
    ([line(count=2, after=9, before=21)], {10: "one of them", 11: "one of them", 20: "one of them"}),
    # A second was over before the next whole image came: `pulse` says where to look for it.
    ([line(count=2, after=9, pulse=9)], {10: "incomplete", 11: "incomplete"}),
    ([line(count=3, after=9, pulse=19)], {10: "incomplete", 11: "incomplete", 20: "incomplete"}),
    # A gap that several lines share.
    ([line(count=1, after=9, pulse=9), line(count=1, after=9, before=12, pulse=9)], {10: "incomplete", 11: "incomplete"}),
    ([line(count=1, after=9, pulse=9), line(count=1, after=9, before=21, pulse=12)], {10: "one of them", 11: "one of them", 20: "one of them"}),
    # None whole before them; the count of these rows begins at 0.
    ([line(count=2, before=2)], {0: "incomplete", 1: "incomplete"}),
    ([line(count=1, before=2)], {0: "one of them", 1: "one of them"}),
    # Written before that eye had any whole image: `pulse` is 0, and what came broken since is up to the next whole one after it.
    ([line(count=2)], {0: "incomplete", 1: "incomplete"}),
    ([line(count=3, pulse=9)], {0: "one of them", 1: "one of them", 10: "one of them", 11: "one of them"}),
    ([line(count=4, pulse=9)], {0: "incomplete", 1: "incomplete", 10: "incomplete", 11: "incomplete"}),
    # Two that only touch, at the whole image 12, are two; and the larger `before` holds where one lies in the other.
    ([line(count=2, after=9, before=12), line(count=1, after=12, before=21)], {10: "incomplete", 11: "incomplete", 20: "incomplete"}),
    ([line(count=1, after=9, before=12), line(count=1, after=12, before=21)], {10: "one of them", 11: "one of them", 20: "incomplete"}),
    ([line(count=2, after=9, before=21), line(count=1, after=9, before=12)], {10: "incomplete", 11: "incomplete", 20: "incomplete"}),
    ([line(count=1, after=9, before=21), line(count=1, after=10, before=12)], {10: "one of them", 11: "one of them", 20: "one of them"}),
    # Nor any where it begins, in a later count than the recording's first.
    ([line(count=1, after=0, before=4, restarts=1)], {43: "one of them"}),
    # The last of a count: they may be of the next count too, until its first whole image.
    ([line(count=2, after=37, pulse=37)], {38: "one of them", 39: "one of them", 40: "one of them"}),
    ([line(count=1, after=2, before=4, restarts=1, pulse=2)], {43: "incomplete"}),
    ([line(count=1, after=3, before=5, restarts=1, pulse=3)], {}),
    # A line that does not know its count, one that was lost, and one that cannot be read, may be about any gap.
    ([line(count=2, after=9, before=12), line(count=1, after=2, restarts=None)], "one of them"),
    ([{"lab_ns": 0, "run": 1, "pulse": 0, "event": "notes_lost", "count": 1}], "one of them"),
    (["{\"lab_ns\": 0, \"run"], "one of them"),
    ([line(eye="right", count=1, after=2, restarts=None)], {}),
])
def test_why_an_eye_has_no_whole_image_is_never_more_than_the_files_know(tmp_path, lines, said):
    """The left's images 0, 1, 10, 11, 20, 38 and 39 of the first count did not come, and 0 and 3 of the second; the lines are put among the others."""
    gone = {0, 1, 10, 11, 20, 38, 39}
    fed = Fed(tmp_path).pulses(range(40), lambda p: "d g" if p in gone else "g g").say("run 2").pulses(range(20), lambda p: "d g" if p in (0, 3) else "g g")
    fed.end()
    path = tmp_path / "one" / "xgaze" / "1" / "events.jsonl"
    there = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([*there[:-1], *(one if isinstance(one, str) else json.dumps(one) for one in lines), there[-1]]) + "\n", encoding="utf-8")
    left = opened(tmp_path)
    without = {*gone, 40, 43}
    if isinstance(said, str):
        got = why_not(left, "left")
        assert got.keys() == without and all(why == ("incomplete" if row in (10, 11) and lines[0] == line(count=2, after=9, before=12) else said)
                                             for row, why in got.items())
    else:
        # Before the eye's first whole image of a count nothing accounts for a pulse without one, but a line of exactly those.
        assert why_not(left, "left") == {row: "never came" for row in without} | dict.fromkeys((0, 1, 40), "one of them") | said


def test_what_a_killed_recording_had_not_written_yet_is_not_said_to_have_never_come(tmp_path):
    """The line of an incomplete image comes up to a second after it, so of the last rows of a recording that nobody closed nothing is certain; nor of
    any row, where the last line of one that was closed is not there."""
    Fed(tmp_path).pulses(range(6000), lambda p: "d g" if p in (100, 5900) else "g g").end()
    folder = tmp_path / "one" / "xgaze" / "1"
    whole = (folder / "events.jsonl").read_text(encoding="utf-8")
    assert why_not(opened(tmp_path), "left") == {100: "never came", 5900: "never came"}
    (folder / "events.jsonl").write_text("".join(whole.splitlines(keepends=True)[:-1]), encoding="utf-8")
    assert why_not(opened(tmp_path), "left") == {100: "one of them", 5900: "one of them"}
    about = json.loads((folder / "live.json").read_text(encoding="utf-8"))
    (folder / "live.json").write_text(json.dumps(about | {"closed": None}), encoding="utf-8")
    assert why_not(opened(tmp_path), "left") == {100: "never came", 5900: "one of them"}


def test_what_the_last_line_of_a_count_leaves_open_ends_with_the_very_next_count(tmp_path):
    """The left's last image of the first count came incomplete, or that and more of the second; never one of the third, where 5 did not come."""
    fed = Fed(tmp_path).pulses(range(40), lambda p: "d g" if p == 39 else "g g")
    for run in (2, 3):
        fed.say(f"run {run}").pulses(range(20), lambda p: "d g" if p == 5 else "g g")
    fed.end()
    path = tmp_path / "one" / "xgaze" / "1" / "events.jsonl"
    there = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([*there[:-1], json.dumps(line(count=1, after=38, pulse=38)), there[-1]]) + "\n", encoding="utf-8")
    assert why_not(opened(tmp_path), "left") == {39: "one of them", 45: "never came", 65: "never came"}


def test_of_the_last_seconds_of_a_killed_recording_exactly_what_may_be_owed_is_open(tmp_path):
    """A line comes up to a second after its first image, and waits up to 2 s for the rows to come to its count: 3 s."""
    Fed(tmp_path).pulses(range(6000), lambda p: "d g" if p in (2999, 3000) else "g g").end()
    folder = tmp_path / "one" / "xgaze" / "1"
    about = json.loads((folder / "live.json").read_text(encoding="utf-8"))
    (folder / "live.json").write_text(json.dumps(about | {"closed": None}), encoding="utf-8")
    assert why_not(opened(tmp_path), "left") == {2999: "never came", 3000: "one of them"}


def test_what_may_be_owed_goes_by_when_the_images_came_too(tmp_path):
    """An image put 200 pulses too far on makes rows of pulses that never were: of what came in the last 3 s there are then more rows than 3 s have."""
    Fed(tmp_path).pulses([*range(3000), *range(3200, 5900)], lambda p: "d g" if p in (2800, 2950) else "g g").end()
    folder = tmp_path / "one" / "xgaze" / "1"
    about = json.loads((folder / "live.json").read_text(encoding="utf-8"))
    (folder / "live.json").write_text(json.dumps(about | {"closed": None}), encoding="utf-8")
    said = why_not(opened(tmp_path), "left")
    assert said[2950] == "one of them" and said[2800] == "one of them" and len(opened(tmp_path).rows) == 5900


def test_images_that_came_incomplete_leave_whole_files(tmp_path):
    """One image in seven of each eye comes incomplete. The row says that no image of that eye came, as for one that was lost; the events say
    what became of them; and nothing else in the files is any different for it."""
    period, images = 1_000_000, 1200
    session = with_broken(tmp_path, images, 7)
    rows, pulses = session.rows, np.arange(images)
    assert session.check() == []
    assert (rows.pulse == pulses).all() and (rows.restarts == 0).all()
    for place, (name, eye) in enumerate(EYES):
        broken = pulses % 7 == place
        assert (rows[f"{name}_came"] == ~broken).all()
        assert (rows[f"{name}_fine_mark"][broken] == Mark.NO_IMAGE).all() and (rows[f"{name}_fine_mark"][~broken] != Mark.NO_IMAGE).all()
        assert (rows[f"{name}_camera_ns"][~broken] == pulses[~broken] * period + 1).all(), "each later image stays on its own trigger"
        assert [image.pulse for image in session.video(eye)] == pulses[~broken].tolist()
        assert (rows[f"{name}_in_doubt"] == np.where(broken, 254, 255)).all() and (rows.time_of[broken] == (2 if eye is Eye.LEFT else 1)).all()
        assert why_not(session, eye) == dict.fromkeys(pulses[broken].tolist(), "incomplete")
        lines = [e for e in session.events if e["event"] == "image_incomplete" and e["eye"] == name]
        assert len(lines) == 2 and sum(e["count"] for e in lines) == broken.sum()
    assert not told(session, "camera_clock_set") and not told(session, "trigger_unsure")
    # And each middle is as it was: 0.475 ms before the image came.
    middle, _ = session.middles
    assert (middle != 0).all() and np.abs(middle - (sessions.START_NS + pulses * period - 475_000)).max() < 1000


def test_a_note_at_the_start_of_a_count_has_that_count_s_run(tmp_path):
    """Review M2: the right camera's images 601 and 602, just after both counts start over at 600, cannot be placed. Their line is
    of the new count's run, though a camera's thread tells of it before the rows have come to that count."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: -400_000 if t == 601 else 0}, count=lambda k: k if k < 600 else k - 600)
    unsure = [(e["eye"], e["pulse"], e["count"], e["run"]) for e in session.events if e["event"] == "trigger_unsure"]
    runs = [e["run"] for e in session.events if e["event"] == "run"]
    assert len(runs) == 2 and unsure == [("right", 1, 2, runs[1])]


def test_a_camera_armed_again_with_its_count_is_no_clock_set(tmp_path):
    """Review M2: both cameras are armed again at trigger 600, and their counts and their clocks start over with it. That is a new
    count, and no clock that was set: no `camera_clock_set`."""
    session = triggered(tmp_path, clock={eye: (lambda t: -600_000_000 if t >= 600 else 0) for _, eye in EYES},
                        count=lambda k: k if k < 600 else k - 600)
    assert set(session.rows.restarts.tolist()) == {0, 1}
    assert told(session, "camera_clock_set") == [] and told(session, "trigger_unsure") == []


def test_a_camera_clock_that_stands_still_costs_one_line(tmp_path):
    """Review I2: the right camera's time never moves. Each image takes its count, and one `camera_clock_set` says so for all."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: -t * 1_000_000}, triggers=600)
    rows = session.rows
    assert rows.pulse.tolist() == list(range(600)) and (rows.right_came == 1).all() and (rows.left_frame == rows.right_frame).all()
    assert clock_lines(session) == [("right", 1, 599, "the camera's clock ran backward or stood still while its count rose")]
    assert told(session, "trigger_unsure") == []
    (line,) = [e for e in session.events if e["event"] == "camera_clock_set"]
    assert abs(line["lab_ns"] - int(rows.lab_ns[1])) < 5_000_000, "timed at its first image, though told at the last (M3)"


def test_one_stamp_a_period_off_shifts_no_eye(tmp_path):
    """Review M1: one image of the right camera is stamped 1.05 periods late, then its clock is as it was. Each takes its count."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: 1_050_000 if t == 500 else 0}, triggers=800)
    rows = session.rows
    assert rows.pulse.tolist() == list(range(800)) and (rows.right_came == 1).all() and (rows.left_frame == rows.right_frame).all()
    assert [(eye, pulse, count) for eye, pulse, count, _ in clock_lines(session)] == [("right", 500, 1), ("right", 501, 1)]


def test_a_counter_that_goes_round_is_no_new_count(tmp_path):
    """Review M4: both back ends count in 16 bits, from 65,000, and go round at 65,536 with their clocks: one count, one run."""
    session = triggered(tmp_path, count=lambda k: (65_000 + k) % 65_536)
    rows = session.rows
    assert rows.pulse.tolist() == list(range(65_000, 66_200)) and set(rows.restarts.tolist()) == {0}
    assert (rows.left_came == 1).all() and (rows.right_came == 1).all()
    assert [e for e in session.events if e["event"] == "run"][-1]["why"] == "the recording began"


def test_a_run_of_unsure_images_is_told_when_its_count_starts_over(tmp_path):
    """Review M9: the right camera's images 598 and 599 cannot be placed (the first began 0.4 of a period early), and both counts
    start over at the next image. Their one `trigger_unsure` is told then."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: -400_000 if t == 598 else 0}, count=lambda k: k if k < 600 else k - 600)
    rows = session.rows
    assert set(rows.restarts.tolist()) == {0, 1}
    unsure = [(e["eye"], e["pulse"], e["count"], round(e["value"], 3), e["run"]) for e in session.events if e["event"] == "trigger_unsure"]
    first_run = [e["run"] for e in session.events if e["event"] == "run"][0]
    assert unsure == [("right", 598, 2, 1.4, first_run)], "in the run of the count it belongs to"


def test_a_step_the_clock_cannot_place_is_said_and_takes_the_count(tmp_path):
    """The right camera's image of trigger 300 began 0.4 of a period late by its clock: neither it nor the next can be placed by
    the clock, so each takes its back end's count, and the two have one `trigger_unsure` line, with the larger step in periods."""
    session = triggered(tmp_path, clock={Eye.RIGHT: lambda t: 400_000 if t == 300 else 0}, triggers=600)
    assert session.rows.pulse.tolist() == list(range(600)) and (session.rows.right_came == 1).all()
    unsure = [(e["eye"], e["pulse"], e["count"], round(e["value"], 3)) for e in session.events if e["event"] == "trigger_unsure"]
    assert unsure == [("right", 300, 2, 1.4)]


def test_a_clock_that_cannot_be_read_for_long_costs_one_line(tmp_path):
    """From trigger 301 to 799 every other image of the right camera is stamped 0.4 of a period early: 500 images in a row whose
    steps the clock cannot place (0.6 and 1.4 periods). They take their back end's count and have one `trigger_unsure` line between
    them, not one each (the receiving thread is the hot path), told once the clock places an image again; and one more for a
    second such run from 1101, told as the recording ends."""
    def early(t):
        return -400_000 if t % 2 == 1 and (301 <= t <= 799 or t >= 1101) else 0

    session = triggered(tmp_path, clock={Eye.RIGHT: early}, triggers=1200)
    assert session.rows.pulse.tolist() == list(range(1200)) and (session.rows.right_came == 1).all()
    unsure = [(e["eye"], e["pulse"], e["count"], round(e["value"], 3)) for e in session.events if e["event"] == "trigger_unsure"]
    assert unsure == [("right", 301, 500, 1.4), ("right", 1101, 99, 1.4)]
    assert told(session, "camera_clock_set") == []


def test_a_long_silence_is_named_and_not_filled(tmp_path):
    """9 s without any image are rows; 11 s are one event that says so."""
    session = Fed(tmp_path, rate=100).pulses(range(0, 100)).pulses(range(1000, 1100)).pulses(range(2201, 2300)).end()
    rows = session.rows
    assert rows.pulse.tolist() == [*range(1100), *range(2201, 2300)]
    absent = [e for e in session.events if e["event"] == "absent"]
    assert [(e["run"], e["first"], e["last"]) for e in absent] == [(1, 1100, 2200)]
    assert session.check() == []
    events = tmp_path / "one" / "xgaze" / "1" / "events.jsonl"
    events.write_text("".join(line + "\n" for line in events.read_text().splitlines() if "absent" not in line))
    assert "live.bin: no rows for pulses 1100 to 2200 of run 1" in opened(tmp_path).check()


def test_one_camera_silent_for_long_costs_the_other_nothing(tmp_path):
    """15 s at 100/s, the right camera silent for 12: more than is ever filled in for both."""
    for name, eye in EYES:
        rawvideo.write(tmp_path / f"{name}.ximg", (
            Record(eye, Barcode.LOW, k, k, 10 * k * MS, 950_000, 64, 64, sessions.START_NS + 10 * k * MS, bytes(4096))
            for k in range(1500) if eye is Eye.LEFT or not 100 <= k < 1300))
    sessions.settings_file(tmp_path, sessions.camera_file(tmp_path, 64, 64, rate_hz=100.0))
    record(tmp_path, "one")
    session = opened(tmp_path)
    assert session.rows.pulse.tolist() == list(range(1500)) and session.check() == []
    assert (session.rows.left_came == 1).all() and (session.rows.sent == 1).all()
    assert np.flatnonzero(session.rows.right_came == 0).tolist() == list(range(100, 1300))


def test_a_new_run_starts_its_pulses_over(tmp_path):
    session = (Fed(tmp_path, rate=100).pulses(range(500, 700)).say("stray left 3", "stray right 3", "run 2")
               .pulses(range(3, 200)).end())
    rows = session.rows
    assert rows.run.tolist() == [1] * 200 + [2] * 197
    assert rows.pulse.tolist() == [*range(500, 700), *range(3, 200)]
    assert rows.restarts.tolist() == [0] * 200 + [1] * 197
    assert [(e["run"], e["pulse"], e["why"]) for e in session.events if e["event"] == "run"] == [
        (1, 500, "the recording began"), (2, 3, "the pulse count started over")]
    strays = [e for e in session.events if e["event"] == "no_row"]
    assert sorted((e["eye"], e["count"], e["first"], e["last"]) for e in strays) == [("left", 1, 3, 3), ("right", 1, 3, 3)]
    assert len(list(session.video(Eye.LEFT))) == 398  # an image with no row is kept all the same
    assert session.position().tolist() == list(range(397))
    assert session.check() == []


# The file says what was sent ------------------------------------------------------------------------------


def test_the_file_says_what_was_sent(ran):
    folder, messages, said = ran
    session = opened(folder)
    rows = session.rows
    assert f"rows {IMAGES}, lost 0" in said and len(messages) == len(rows) == IMAGES
    for message, row in zip(messages, rows, strict=True):
        assert (row["pulse"], row["sent"], row["run"], row["settings"]) == (message.samples[0].pulse, 1, message.run, 14)
        assert row["sent_ns"] == message.sent_ns
        # Both packed again: the same bytes, so the same bits.
        assert alone(message, sample_of(row)) == alone(message, message.samples[0])
    for (name, _), late in zip(EYES, (160, 162), strict=True):
        row = rows[late]
        assert row[f"{name}_fine_mark"] == row[f"{name}_coarse_mark"] == Mark.LATE
        assert row[f"{name}_judged_fine_mark"] == row[f"{name}_judged_coarse_mark"] == Mark.GOOD
        assert np.isnan(row[f"{name}_fine_x"]) and np.isnan(row[f"{name}_p1_x"])
        beside = rows[late - 1]
        assert row[f"{name}_refused_fine_x"] == pytest.approx(beside[f"{name}_fine_x"], abs=0.5)
        assert row[f"{name}_found_p1_x"] == pytest.approx(beside[f"{name}_found_p1_x"], abs=0.5)
        assert row[f"{name}_arrived_ns"] - beside[f"{name}_arrived_ns"] == 1.5 * MS


def test_the_row_says_what_the_image_said(ran):
    """The camera's own numbers, and the lab's time: as far apart as the images."""
    folder, _, _ = ran
    session = opened(folder)
    rows = session.rows
    for name, eye in EYES:
        came = rows[rows[f"{name}_came"] == 1]
        images = list(rawvideo.read(folder / f"{name}.ximg"))
        # Stepped, time starts at 1 s.
        assert [(r.frame, r.pulse, r.camera_ns, r.exposure_ns, r.arrived_ns - sessions.START_NS, r.barcode) for r in images] == [
            (int(r[f"{name}_frame"]), int(r["pulse"]), int(r[f"{name}_camera_ns"]), int(r[f"{name}_exposure_ns"]),
             int(r[f"{name}_arrived_ns"]) - 1_000_000_000, int(r[f"{name}_barcode"])) for r in came]
        assert [r.pixels for r in session.video(eye)] == [r.pixels for r in images]
    assert (np.diff(rows.lab_ns) == np.diff(rows.mid_ns)).all()
    assert abs(rows.lab_ns[0] / 1e9 - time.time()) < 3600
    assert ((rows.sample_flags & Flag.CLOCK_TRUSTED) == 0).all()
    # The lab's clock is this PC's own, whatever the test's clock: unknown error on a Mac or an unkept Linux clock, the kernel's
    # largest error on one kept synchronized, as GitHub's runners are (pitfall P53).
    clock = [e for e in session.events if e["event"] == "lab_clock"]
    if not any(e["state"] == "synchronized" for e in clock):
        assert (rows.lab_error_ns == live.ERROR_UNKNOWN).all()
    elif len(clock) == 1:
        arrival = (rows.sample_flags & Flag.ARRIVAL_TIME) != 0
        assert arrival.any() and (rows.lab_error_ns[arrival] == clock[0]["most_ns"]).all()


def test_the_row_holds_what_the_finder_found(ran):
    """Each image of each video given to the finder again, and every number it finds looked up by its column's name."""
    folder, _, _ = ran
    rows = opened(folder).rows
    for name, _ in EYES:
        came = rows[rows[f"{name}_came"] == 1]
        pictures = [np.frombuffer(r.pixels, np.uint8).reshape(HIGH, WIDE) for r in rawvideo.read(folder / f"{name}.ximg")]
        found, judged = look(pictures)
        for field, columns in {
            "p1": ("p1_x", "p1_y"), "p1_height": ("p1_height",), "p1_sigma_px": ("p1_sigma_px",), "p1_misfit": ("p1_misfit",),
            "p4": ("p4_x", "p4_y"), "p4_height": ("p4_height",), "p4_sigma_px": ("p4_sigma_px",), "p4_misfit": ("p4_misfit",),
            "pupil": ("pupil_x", "pupil_y"), "axes_px": ("long_px", "short_px"), "angle_rad": ("angle_rad",),
            "noise_dn": ("noise_dn",), "rays_used": ("rays",), "lid_upper_mm": ("lid_upper_mm",), "lid_lower_mm": ("lid_lower_mm",),
        }.items():
            says = np.array([np.atleast_1d(getattr(f, field)) for f in found], dtype=float)
            for k, column in enumerate(columns):
                np.testing.assert_allclose(came[f"{name}_found_{column}"], says[:, k], rtol=1e-6, err_msg=column)
        assert [j.fine_mark for j in judged] == came[f"{name}_judged_fine_mark"].tolist()
        assert [j.coarse_mark for j in judged] == came[f"{name}_judged_coarse_mark"].tolist()


def test_a_refused_number_is_kept_and_marked(ran):
    """P4 too faint: the two places disagree no more than noise makes them, and no reader takes it for good."""
    folder, _, _ = ran
    rows = opened(folder).rows
    for (name, _), gone in zip(EYES, (range(170, 178), range(190, 196)), strict=True):
        there = rows[gone.start : gone.stop]
        assert (there[f"{name}_fine_mark"] == Mark.P4_LOST).all() and (there[f"{name}_coarse_mark"] == Mark.GOOD).all()
        assert np.isnan(there[f"{name}_fine_x"]).all() and np.isfinite(there[f"{name}_coarse_x"]).all()
    for name, _ in EYES:  # P1 was there, or hidden by the lid: no spot was refused for being like another or too dim
        assert not rows[f"{name}_found_flags"].any()
    found = 0
    for name, signal in SIGNALS:
        good = rows[f"{name}_{signal}_mark"] == Mark.GOOD
        for axis in "xy":
            assert (np.isfinite(rows[f"{name}_{signal}_{axis}"]) == good).all()
            refused = rows[f"{name}_refused_{signal}_{axis}"]
            assert np.isnan(refused[good]).all()
            one, two = ("found_p1", "found_p4") if signal == "fine" else ("found_pupil", "found_p1")
            found_there = rows[f"{name}_{one}_{axis}"].astype(float) - rows[f"{name}_{two}_{axis}"]
            assert (np.isfinite(refused) == (~good & np.isfinite(found_there))).all()
            at = np.isfinite(refused)
            assert np.abs(refused[at] - found_there[at]).max() < 1e-4
            assert np.array_equal(rows[f"{name}_{signal}_{axis}"][good], np.float32(found_there[good])) or (
                np.abs(rows[f"{name}_{signal}_{axis}"][good] - found_there[good]).max() < 1e-4)
            found += at.sum()
    assert found > 40  # in the blinks' edges and the faint P4s


def test_the_blink_pads_reach_before_and_after(ran, tmp_path):
    """From 50 ms before a blink to 80 ms after it, in that eye alone, before the blink was known too."""
    rows = opened(ran[0]).rows
    for name, _ in EYES:
        blink = np.flatnonzero(rows[f"{name}_judged_fine_mark"] == Mark.BLINK)
        padded = np.flatnonzero(rows[f"{name}_blink_padded"])
        assert len(blink) > 60
        assert (padded[0], padded[-1]) == (blink[0] - 50, blink[-1] + 80) and len(padded) == np.ptp(padded) + 1
    (tmp_path / "at_500").mkdir()
    session = Fed(tmp_path / "at_500", rate=500).pulses(range(300), lambda p: "b g" if 100 <= p < 110 else "g g").end()
    assert np.flatnonzero(session.rows.left_blink_padded).tolist() == list(range(75, 150))
    assert not session.rows.right_blink_padded.any()


# The rig's time -----------------------------------------------------------------------------------------

AHEAD, RATE, TIMED = 37_000_000_000, 200, 2400
SET = {4050: 20_000, 10_050: -10}  #: the rig's clock: set at this moment by so much, ms. The first is another clock altogether


def rigs(ours):
    """The rig's clock as `SimRig` (`tests/cpp/record_tool.cpp`) has it."""
    return ours + AHEAD + sum(np.where(ours >= sessions.START_NS + at * MS, by * MS, 0) for at, by in SET.items())


@pytest.fixture(scope="module")
def timed(tmp_path_factory):
    """12 s at 200/s in step, the rig asked every 0.1 s from 0.3 s on and its clock set twice; and every message sent."""
    folder = tmp_path_factory.mktemp("timed")
    dropped = {Eye.LEFT: {700, 701, 1500}, Eye.RIGHT: {701, 1600}}
    for name, eye in EYES:
        rawvideo.write(folder / f"{name}.ximg", (
            Record(eye, Barcode.LOW, k, 50 + k, 5 * k * MS, 950_000, 64, 64, sessions.START_NS + 5 * k * MS, bytes(4096))
            for k in range(TIMED) if k not in dropped[eye]))
    settings = sessions.settings_file(folder, sessions.camera_file(folder, 64, 64, rate_hz=float(RATE)))
    (folder / "storage").mkdir()
    run = subprocess.run([program("xgaze_record_tool"), "path", folder / "left.ximg", folder / "right.ximg", settings,
                          folder / "one" / "xgaze", "eyes", folder / "storage", "one", "5", "5", folder / "messages", "0", "0", "0", "100", "300",
                          *(str(x) for pair in SET.items() for x in pair)], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr + run.stdout
    raw, messages = (folder / "messages").read_bytes(), []
    while raw:
        size = int.from_bytes(raw[:4], "little")
        messages.append(live.unpack(raw[4 : 4 + size]))
        raw = raw[4 + size :]
    return opened(folder), messages


def test_the_row_has_the_times_that_went_out_bit_for_bit(timed):
    """Through a clock that comes, another one altogether, and one set back a little: each row against its message."""
    session, messages = timed
    rows = session.rows[session.rows.sent != 0]
    assert len(rows) == len(messages) == TIMED - 1 == len(session.rows) - 1
    flags = set()
    for message, row in zip(messages, rows, strict=True):
        sample = message.samples[0]
        assert (row["pulse"], row["run"], row["sent_ns"], row["sent"]) == (sample.pulse, message.run, message.sent_ns, 1)
        assert (row["mid_ns"], row["mid_error_ns"], row["sample_flags"]) == (sample.mid_ns, sample.error_ns, sample.flags)
        assert alone(message, sample_of(row)) == alone(message, sample)
        flags.add(sample.flags & (Flag.CLOCK_TRUSTED | Flag.ARRIVAL_TIME))
    assert flags == {Flag(0), Flag.CLOCK_TRUSTED, Flag.ARRIVAL_TIME}


def test_this_pcs_own_times_are_beside_and_make_the_rigs_again(timed):
    """With the exchanges and nothing else of ours: what a wrong clock is repaired with."""
    session, _ = timed
    rows, met = session.rows, session.exchanges
    middle = sessions.START_NS + (rows.pulse.astype(np.int64) - 50) * 5 * MS - 475_000  # true, by how the video was made: each image came as its exposure ended
    known = rows.mid_pc_ns != 0
    assert known[110:].sum() == len(rows) - 110 - 1 and not known[:90].any()  # half a second of images; and one pulse nobody saw
    assert (np.abs(rows.mid_pc_ns - middle)[known] <= rows.mid_pc_error_ns[known]).all() and rows.mid_pc_error_ns[known].max() < MS
    assert (rows.mid_pc_error_ns[~known] == 0xFFFFFFFF).all()
    sampled = rows.sent != 0
    assert (rows.sent_pc_ns[sampled] >= np.maximum(rows.left_arrived_ns, rows.right_arrived_ns)[sampled]).all()
    assert rows.sent_pc_ns[~sampled].tolist() == [0]
    assert np.ptp((rows.lab_ns - rows.mid_pc_ns)[known]) == 0, "the lab's time goes by this PC's clock, whatever the rig's does"

    assert len(met) == 117 and (np.diff(met.sequence.astype(np.int64)) == 1).all()
    assert (met.received_ns == rigs(met.asked_ns + 100_000)).all() and (met.answered_ns == rigs(met.came_ns - 90_000)).all()
    assert met.came_ns[met.offer == 2].tolist() == [sessions.START_NS + at * MS + 50 * MS for at in SET]
    # Again, by the plainest rule: how far ahead the rig was in the first exchange that ended after the pulse.
    ahead = ((met.received_ns - met.asked_ns) + (met.answered_ns - met.came_ns)) // 2
    after = np.searchsorted(met.came_ns, rows.mid_pc_ns)
    again = known & (after < len(met)) & (rows.pulse > 200)
    remade = rows.mid_pc_ns[again] + ahead[after[again]]
    truth = rigs(middle[again])
    off = np.abs(remade - truth)
    assert (off > 200_000).sum() <= 20  # between a clock's being set and the next answer, where no one can know
    live_off = np.abs(rows.mid_ns[again] - truth)
    assert (live_off > 200_000).sum() > 20  # and as they were sent, more are


def test_the_first_half_second_is_worked_back(timed):
    """`mid_pc_ns` is 0 there: nobody could know it yet. Afterward the camera's own times give it, within the error said."""
    session, _ = timed
    rows, (middle, error) = session.rows, session.middles
    known = rows.mid_pc_ns != 0
    assert (middle[known] == rows.mid_pc_ns[known]).all() and (error[known] == rows.mid_pc_error_ns[known]).all()
    early = np.arange(len(rows)) < int(known.argmax())
    assert 90 < early.sum() < 110 and (middle[early] != 0).all()
    truth = sessions.START_NS + (rows.pulse.astype(np.int64) - 50) * 5 * MS - 475_000
    assert (np.abs(middle - truth)[early] <= error[early]).all() and error[early].max() < MS
    # Never less than the contract's third step: the known row's own, 0.02 ms, and 0.52 us for each ms between.
    anchor = int(known.argmax())
    assert (error[early] >= error[anchor] + 20_000 + 0.52e-3 * (middle[anchor] - middle[early]) - 2).all()
    assert (middle[~known & ~early] == 0).all() and (error[~known & ~early] == 0xFFFFFFFF).all()


def test_what_cannot_be_worked_back_is_not(timed):
    """No camera's clock is ever known, or an image is missing, or the two cameras exposed at two times."""
    session, _ = timed

    def middles(change):
        other = files.open(session.folder)
        other.__dict__["rows"] = session.rows.copy()
        change(other.rows)
        return other.middles

    middle, error = middles(lambda rows: rows["mid_pc_ns"].fill(0))
    assert not middle.any()
    first = int((session.rows.mid_pc_ns != 0).argmax())

    def some_gone(rows):
        rows["left_came"][3:5] = 0
        rows["right_came"][4:6] = 0
        rows["right_camera_ns"][20:30] += 3 * MS

    middle, error = middles(some_gone)
    assert np.flatnonzero(middle[:first] == 0).tolist() == [4, *range(20, 30)] and error[4] == error[20] == 0xFFFFFFFF
    truth = sessions.START_NS + np.arange(first) * 5 * MS - 475_000
    assert (np.abs(middle[:first] - truth)[middle[:first] != 0] <= error[:first][middle[:first] != 0]).all()

    def a_count_of_its_own(rows):
        rows["restarts"][first + 50 :] = 1
        rows["mid_pc_ns"][first + 50 : first + 60] = 0

    middle, _ = middles(a_count_of_its_own)
    assert (middle[first + 50 : first + 60] == session.rows.mid_pc_ns[first + 50 : first + 60]).all()


@pytest.mark.parametrize("none", [rawvideo.CAMERA_TIME_UNKNOWN, 2**61, -(2**61)])
def test_a_camera_that_gave_no_time_places_no_middle(timed, none):
    """Where one eye's camera gave no time of its own, the other's alone works the middles back, and an unknown time is never
    counted with: the steps between two of them look like 0, and would put a whole half second at one moment."""
    session, _ = timed
    first = int((session.rows.mid_pc_ns != 0).argmax())
    truth = sessions.START_NS + np.arange(first) * 5 * MS - 475_000

    def middles(change):
        other = files.open(session.folder)
        other.__dict__["rows"] = session.rows.copy()
        change(other.rows)
        middle, error = other.middles
        known = middle[:first] != 0
        assert (np.abs(middle[:first] - truth)[known] <= error[:first][known]).all(), "a wrong middle, said to be known"
        assert (error[:first][~known] == 0xFFFFFFFF).all()
        return np.flatnonzero(~known).tolist()

    def no_left(rows):
        rows["left_camera_ns"] = none
        rows["right_came"][3:5] = 0

    assert middles(no_left) == [3, 4], "only the left eye saw those"

    def neither(rows):
        rows["left_camera_ns"] = rows["right_camera_ns"] = none

    assert middles(neither) == list(range(first))

    def some(rows):  # among them the first row whose middle is known, which the rest are measured from
        rows["left_camera_ns"][[5, 6, first]] = none
        rows["right_camera_ns"][[6, 7]] = none

    assert middles(some) == [6]


def test_images_of_two_counts_are_told_apart_without_a_time_of_the_cameras(tmp_path):
    """An image is known by its pulse and its camera's time. Where the camera gave none, two counts' same pulses would be one image,
    and one that is not in the video would go unsaid: then its arrival tells them apart."""
    for name, eye in EYES:
        rawvideo.write(tmp_path / f"{name}.ximg", (
            Record(eye, Barcode.LOW, k, k % 20, rawvideo.CAMERA_TIME_UNKNOWN, 950_000, 64, 64, sessions.START_NS + k * MS, bytes(4096)) for k in range(40)))
    sessions.settings_file(tmp_path, sessions.camera_file(tmp_path, 64, 64, rate_hz=1000.0))
    record(tmp_path, "one")
    session = opened(tmp_path)
    assert session.check() == []
    assert session.rows.pulse.tolist() == [*range(20), *range(20)] and (session.rows.left_camera_ns == rawvideo.CAMERA_TIME_UNKNOWN).all()
    have = np.array([[i.pulse, i.camera_ns, i.arrived_ns] for i in session.video(Eye.LEFT) if i.frame != 25])
    assert session._missing_images("left", have) == ["video of the left eye: 1 images are not in it, pulses 5 to 5"]


def test_another_clock_is_another_run_and_the_pulses_go_on(timed):
    session, messages = timed
    rows = session.rows
    assert (rows.pulse == 50 + np.arange(TIMED)).all() and (rows.restarts == 0).all()
    assert (rows.left_came == 1).sum() == TIMED - 3 and (rows.right_came == 1).sum() == TIMED - 2
    changes = np.flatnonzero(np.diff(rows.run)) + 1
    assert [(e["run"], e["pulse"], e["why"]) for e in session.events if e["event"] == "run"] == [
        (int(rows.run[0]), 50, "the recording began"),
        *((int(rows.run[at]), int(rows.pulse[at]), "the rig's clock turned out to be another") for at in changes)]
    assert changes.tolist() == [60, 820]  # the first answer, and the first after the rig's PC started again
    assert session.position().tolist() == list(range(TIMED))
    assert session.check() == []


def test_what_may_be_trusted_is_found_from_the_file_alone(timed):
    """As time-messages.md tells an analysis: not the second before the trust ended or the run changed."""
    session, _ = timed
    rows, off = session.rows, np.zeros(TIMED)
    middle = sessions.START_NS + (rows.pulse.astype(np.int64) - 50) * 5 * MS - 475_000
    off = np.abs(rows.mid_ns - rigs(middle))
    trusted, promised = session.trusted, session.promised
    assert (trusted == ((rows.sample_flags & 2) != 0)).all()
    broken = trusted & (off > rows.mid_error_ns)
    assert broken.sum() > 15, "the clock was set, and no answer had come yet"
    assert not (promised & broken).any() and not (promised & ~trusted).any()
    doubted = np.flatnonzero(trusted & ~promised)
    # 1 s before each end, by this PC's clock. The second end is the 10 ms, at 10.1 s.
    assert doubted.tolist() == [k for k in (*range(620, 820), *range(1820, 2020)) if k != 701]  # which had no image, so no sample
    assert promised.sum() == 800 and (off[promised] <= rows.mid_error_ns[promised]).all()


def test_a_new_run_ends_a_promise_though_the_trust_goes_on(timed):
    """A row sent exactly 1 s before the new run's first is the first to lose its promise; a row with no sample neither ends nor has one."""
    session, _ = timed
    other = files.open(session.folder)
    other.__dict__["rows"] = session.rows.copy()  # as if read
    other.rows["sample_flags"] = np.where(other.rows["sent"] != 0, Flag.CLOCK_TRUSTED, 0)
    other.rows["run"] = np.where(np.arange(TIMED) < 1300, 1, 2)
    other.rows["sent_pc_ns"] = np.where(other.rows["sent"] != 0, np.arange(TIMED) * 5 * MS, 0)
    assert np.flatnonzero(~other.promised).tolist() == [701, *range(1100, 1300)]


def test_the_whole_program_records_the_rigs_time(tmp_path):
    """`xgaze-track --time`, on this PC's clock, against a rig that answers."""
    for name, eye in EYES:
        rawvideo.write(tmp_path / f"{name}.ximg", (
            Record(eye, Barcode.LOW, k, k, 5 * k * MS, 950_000, 64, 64, 1 + 5 * k * MS, bytes(4096)) for k in range(500)))
    sessions.settings_file(tmp_path, sessions.camera_file(tmp_path, 64, 64, rate_hz=200.0))
    peer = timepeer.TimePeer(clock=lambda: time.clock_gettime_ns(OURS) + 3_700_000_000)
    try:
        messages, said = record(tmp_path, "one", "--time", "127.0.0.1:{}".format(peer.listen[1]), clock="real")
    finally:
        peer.close()
    session = opened(tmp_path)
    rows, met = session.rows, session.exchanges
    by_pulse = {int(row["pulse"]): row for row in rows}
    assert len(messages) > 300
    for message in messages:
        row = by_pulse[message.samples[0].pulse]
        assert alone(message, sample_of(row)) == alone(message, message.samples[0])
        assert (row["run"], row["sent_ns"]) == (message.run, message.sent_ns)
    assert len(met) >= 15 and (met.received_ns <= met.answered_ns).all() and (met.asked_ns < met.came_ns).all()
    assert np.abs((met.received_ns - met.asked_ns + met.answered_ns - met.came_ns) // 2 - 3_700_000_000).max() < 50 * MS
    assert f"time exchanges {len(met)}, lost 0" in said
    # What was used, not the file's: a video's images are taken as there the moment their exposure ended (pitfall P46).
    assert session.about["eyes"]["left"]["camera"]["image_delay_ms"] == [0.0, 0.0]
    assert session.trusted.any() and session.check() == []


OPTICS = """[left.optics]
lens = "a lens"
focal_mm = 50
[right.optics]
lens = "a lens, Ø 25 mm, réglée"
focal_mm = 55
[lamp]
led = "an LED"
"""


def optical_setup_of(about: dict) -> int:
    """The contract's id, worked out from `live.json` alone: UTF-8 unescaped, the numbers as `live.json` has them."""
    text = json.dumps({"setup": about["setup"], "left": about["eyes"]["left"]["optics"], "right": about["eyes"]["right"]["optics"],
                       "lamp": about["lamp"]}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return zlib.crc32(text.encode("utf-8"))


def test_the_whole_program_says_its_optics_which_eyes_see_and_what_the_cameras_said(tmp_path):
    """`xgaze-track`: the optical setup's id in every sample and in `live.json`; the eyes that see the screen; and that a video file
    says nothing of the camera that made it."""
    sessions.two_eyes(tmp_path, 60)
    sessions.settings_file(tmp_path, sessions.camera_file(tmp_path), OPTICS)
    messages, _ = record(tmp_path, "one", "--viewing", "right")
    about = opened(tmp_path).about
    assert about["optical_setup"] != 0 and {m.optical_setup for m in messages} == {about["optical_setup"]}
    # Not ASCII, and a whole number written as 50: what anyone works out from live.json is the program's own.
    assert about["eyes"]["right"]["optics"]["lens"] == "a lens, Ø 25 mm, réglée" and about["eyes"]["left"]["optics"]["focal_mm"] == 50.0
    assert about["optical_setup"] == optical_setup_of(about)
    assert about["viewing"] == "right"
    for eye in ("left", "right"):
        assert about["eyes"][eye]["camera_read"]["read"] == "a video file: it does not say which camera made it, or how that was set"
        assert about["eyes"][eye]["camera_read"]["back_end"] is None
    assert about["program"]["back_ends"] == [], "it was built with none (tests/test_backends.py has some)"
    assert about["eye_box"]["read"] == "none is built yet (XY-003)", "nothing simulates one for a video file"
    assert (opened(tmp_path).rows.box_pulse == 0xFFFFFFFF).all()
    record(tmp_path, "two", "--viewing", "both eyes", says=1)
    sessions.settings_file(tmp_path, sessions.camera_file(tmp_path), OPTICS.split("[lamp]")[0])
    messages, _ = record(tmp_path, "three")
    assert opened(tmp_path, "three").about["optical_setup"] == 0 and {m.optical_setup for m in messages} == {0}, "no lamp stated"


# The JSON, the rows and the contract ------------------------------------------------------------------------


def bytes_of(column) -> int:
    return int(column["type"][1:]) // 8 * math.prod(column.get("shape", [1]))


def test_the_files_say_whose_they_are(tmp_path):
    """So that a folder copied to the wrong place is caught. Null where nobody said it."""
    for name, eye in EYES:
        rawvideo.write(tmp_path / f"{name}.ximg", (
            Record(eye, Barcode.LOW, k, k, 5 * k * MS, 950_000, 64, 64, 1 + 5 * k * MS, bytes(4096)) for k in range(20)))
    sessions.settings_file(tmp_path, sessions.camera_file(tmp_path, 64, 64, rate_hz=200.0))
    for name, more, session, animal in (("told", ("--session", "2026-12-12-a1", "--animal", "a1"), "2026-12-12-a1", "a1"), ("untold", (), None, None)):
        record(tmp_path, name, *more)
        folder, storage = tmp_path / name / "xgaze" / "1", tmp_path / "storage" / name / "1" / "storage.json"
        live = json.loads((folder / "live.json").read_text())
        assert (live["session"], live["animal"]) == (session, animal)
        assert json.loads(storage.read_text())["session"] == session
    files.open(tmp_path / "told" / "xgaze" / "1", session="2026-12-12-a1")
    for name in ("told", "untold"):
        with pytest.raises(ValueError, match="a2"):
            files.open(tmp_path / name / "xgaze" / "1", session="2026-12-12-a2")


def test_the_json_describes_every_byte(ran):
    folder, _, _ = ran
    session = opened(folder)
    about = json.loads((folder / "one" / "xgaze" / "1" / "live.json").read_text())
    raw = (folder / "one" / "xgaze" / "1" / "live.bin").read_bytes()
    columns, size = about["rows"]["columns"], about["rows"]["bytes"]
    at = 0
    for column in columns:  # no byte without a column, none with two
        assert column["offset"] == at, column["name"]
        at += bytes_of(column)
        assert (column["unit"] is None or column["unit"]) and column["means"]
        assert not hasattr(np.ndarray, column["name"]), "rows.NAME would be numpy's own"
        assert (column["clock"] in ("rig", "pc", "lab", "camera")) == column["name"].endswith(
            ("mid_ns", "sent_ns", "_pc_ns", "lab_ns", "camera_ns", "arrived_ns")), column["name"]
    assert at == size and len(raw) == size * IMAGES
    # A reader of nothing but the JSON, one value at a time.
    kinds = {"u": "uint", "i": "int", "f": "float"}
    for column in columns:
        kind = np.dtype(kinds[column["type"][0]] + column["type"][1:]).newbyteorder("<")
        values = [np.frombuffer(raw, kind, math.prod(column.get("shape", [1])), n * size + column["offset"])
                  for n in range(IMAGES)]
        assert np.concatenate(values).tobytes() == np.asarray(session.rows[column["name"]]).tobytes(), column["name"]
    assert (about["format"], about["version"], about["rate_hz"], about["setup"]) == ("xgaze-files", 2, 1000, 3)
    assert about["revision"] == session.revision == 1 and type(about["revision"]) is int
    assert about["barcode"] == {"line_bit": 2, "inverted": True, "protocol": None, "read_at": {"ns": 250, "error_ns": 40}}
    left = about["eyes"]["left"]
    assert (left["camera"]["width_px"], left["camera"]["height_px"]) == (WIDE, HIGH)
    assert left["settings"]["p4_min_snr"] == 8 and len(left["settings"]["p4_model"]) == 6


def in_the_document(heading: str) -> list[list[tuple]]:
    """The tables of columns under that heading."""
    part = CONTRACT.read_text(encoding="utf-8").split(f"\n## {heading}")[1].split("\n## ")[0]
    return [[(int(o), kind, name, unit, clock, means) for o, kind, name, unit, clock, means in
             re.findall(r"^\| (\d+) \| ([^|]+) \| `(\w+)` \| (.*?) ?\| (.*?) ?\| (.*) \|$", table, re.M)]
            for table in re.findall(r"^\| Offset .*\n(?:\|.*\n)+", part, re.M)]


def as_described(columns, base=0, strip="") -> list[tuple]:
    return [(c["offset"] - base, c["type"] + "".join(f" × {n}" for n in c.get("shape", [])), c["name"].removeprefix(strip),
             c["unit"] or "", c["clock"] or "", c["means"]) for c in columns]


def names_in(cell: str) -> list[str]:
    """`a.b`, `.c` in a cell: a.b and a.c."""
    out = []
    for name in re.findall(r"`([^`]+)`", cell):
        out.append(out[0].rpartition(".")[0] + name if name.startswith(".") else name)
    return out


def rows_in_the_document(heading: str, first: str) -> list[list[str]]:
    """The cells of each row of the tables under that heading whose first column is called so."""
    level = heading.split(" ")[0]
    end = r"\n#{2,%d} " % len(level)
    part = re.split(end, CONTRACT.read_text(encoding="utf-8").split(f"\n{heading}\n")[1])[0]
    tables = re.findall(rf"^\| {first} \|.*\n\|[-|]+\|\n((?:\|.*\n)+)", part, re.M)
    assert tables, f"no table of that kind under {heading}"
    return [[cell.strip() for cell in line.strip("|").split(" | ")] for table in tables for line in table.splitlines()]


def keys_in_the_document(heading: str) -> set[str]:
    keys = [key for row in rows_in_the_document(heading, "Key") for key in names_in(row[0])]
    assert len(keys) == len(set(keys)), sorted(key for key in keys if keys.count(key) > 1)
    return leaves(keys)


def leaves(keys) -> set[str]:
    """Without a key that only holds others: it is null where they are not there."""
    return {key for key in keys if not any(other.startswith((f"{key}.", f"{key}[]")) for other in keys)}


#: What stands for any name at its place, on the page.
ANY = [(r"^eyes\.(left|right)\.settings\.\w+$", "eyes.<eye>.settings.<setting>"), (r"^eyes\.(left|right)\.", "eyes.<eye>."),
       (r"^(closed\.images|closed\.images_lost|patches\.bits)\.(left|right)$", r"\1.<eye>"),
       (r"^(recordings\[\]\.(?:session_files|stored\.files))\..+\.(bytes|blake3)$", r"\1.<file>.\2")]


def keys_of(said, at="") -> set[str]:
    if isinstance(said, dict) and said:
        return {key for name, value in said.items() for key in keys_of(value, f"{at}.{name}" if at else name)}
    if isinstance(said, list) and said and isinstance(said[0], dict):
        return {key for value in said for key in keys_of(value, f"{at}[]")}
    for pattern, name in ANY:
        at = re.sub(pattern, name, at)
    return {at}


#: Fields of every line of `events.jsonl`, and of none in particular.
EVERY = {"lab_ns", "run", "pulse", "event"}
#: The lines that `Recorder::Work::take` writes of a note that is no `Recorder::event`: what it adds, and what `mind_the_space` gives.
NOTED = {"condensed": {"who", "why", "value"}, "refused": {"who", "why"}, "space_low": {"who", "why", "value"},
         "video_stopped": {"who", "why", "value", "left_from", "right_from"}, "patches_stopped": {"who", "why", "value", "from_row"},
         "measurements_low": {"who", "why", "value"}}


def outermost_keys(braces: str) -> set[str]:
    """Of `{{"a", …}, {"b", {{"c", …}}}}`: a and b."""
    out, depth, at = set(), 0, 0
    while at < len(braces):
        if depth == 1 and (key := re.match(r'\{"(\w+)",', braces[at:])):
            out.add(key[1])
        depth += {"{": 1, "}": -1}.get(braces[at], 0)
        at += 1
        if depth == 0:
            break
    return out


def events_in_the_source() -> dict[str, set[str]]:
    """Each event that a program of ours can write, with its own fields: read from the source, since some are written only when something breaks."""
    out: dict[str, set[str]] = {}

    def add(name, fields):
        out.setdefault(name, set()).update(set(fields) - EVERY - {"at_ns", "start"})

    for file in ("record.cpp", "control.cpp", "track.cpp"):
        text = (ROOT / "src" / file).read_text(encoding="utf-8")
        for there in re.finditer(r'\{\{"event", "(\w+)"\}', text):
            add(there[1], outermost_keys(text[there.start():]))
        for there in re.finditer(r'\{\.event = "(\w+)"(.*?)\}\)', text, re.S):
            add(there[1], re.findall(r"[ ,]\.(\w+) = ", there[2]))
        for name in re.findall(r'out\.push_back\(\{"(\w+)", (?:side|Eye::not_stated), ', text):  # `Wrong`: each warning shown is recorded
            add(name, {"why"} if name == "cameras_apart" else {"eye", "why"})
        for name, eye in re.findall(r'^ +count\(\d, .*?"(\w+)"(, "\w+")?\);$', text, re.M):
            add(name, {"count", "eye"} if eye else {"count"})
        for name in re.findall(r'return \{"(\w+)", "', text) if file == "track.cpp" else ():  # `ClockNotes`
            add(name, {"eye", "why", "count"} | ({"value"} if name == "trigger_unsure" else set()))
        for name in re.findall(r'(?:name\.set\(|NoteWord::Kind::\w+, |k\w+Low = )"(\w+)"', text):
            add(name, NOTED[name])
    return out


def whys_in_the_source(event: str) -> list[str]:
    text = (ROOT / "src" / "track.cpp").read_text(encoding="utf-8")
    found = re.findall(rf'"{event}", (?:\.why = )?((?:"[^"]*"\s*)+)', text)
    return ["".join(re.findall(r'"([^"]*)"', one)) for one in found]


@pytest.fixture(scope="module")
def left(tmp_path_factory):
    """Every kind of file that a session leaves, on the recording PC and on the lab's storage, by its kind: from a whole session with the simulated
    cameras and everything stated, one with condensed video, and one whose program was killed."""
    folder = tmp_path_factory.mktemp("left")
    facts = (ROOT / "include" / "xgaze" / "setup.hpp").read_text(encoding="utf-8")
    optics, lamp = (part.split("};")[0] for part in (facts.split("kOpticsFacts{")[1], facts.split("kLampFacts{")[1]))

    def stated(part):
        value = {"text": '"told"', "number": "1.5", "yes_no": "false"}
        return "".join(f"{name} = {value[kind]}\n" for name, kind in re.findall(r'FactName\{"(\w+)", FactName::Kind::(\w+)', part))

    sessions.two_eyes(folder, 60)
    sessions.settings_file(folder, sessions.camera_file(folder), "barcode_read_at_ns = 250\nbarcode_read_at_error_ns = 40\n"
                           f"[left.optics]\n{stated(optics)}[right.optics]\n{stated(optics)}[lamp]\n{stated(lamp)}")
    record(folder, "one", "--session", "s", "--animal", "a")
    simulated = subprocess.Popen([
        program("xgaze-track"), "--left", f"sim:{folder / 'left.ximg'}", "--right", f"sim:{folder / 'right.ximg'}", "--settings", folder / "settings.toml",
        "--to", "127.0.0.1:9", "--record", folder / "killed" / "xgaze", "--storage", f"eyes={folder / 'storage'}", "--under", "killed", "--video", "full"],
        stderr=subprocess.DEVNULL)
    try:
        until = time.monotonic() + 60
        images = folder / "storage" / "killed" / "1" / "video" / "left-0001.ximg"
        while not images.is_file() or images.stat().st_size == 0:
            assert simulated.poll() is None and time.monotonic() < until
            time.sleep(0.01)
    finally:
        simulated.kill()
        simulated.wait()
    more = folder / "condensed"
    more.mkdir()
    Fed(more, video="condensed", start_s=0.1, end_s=0.1, around_s=0.02, for_now_s=0.2, every_ms=50, audit_s=0).pulses(range(1000)).say(
        "setting p1_full_mm [1,2]", "over console").end()
    (folder / "lab").mkdir()
    for command in ([program("xgaze-track"), "--session-over", folder / "one" / "xgaze", "--who", "a tester"], [program("xgaze-copy"), "--mark", folder / "lab"],
                    [program("xgaze-copy"), "--from", folder / "storage" / "one", "--to", folder / "lab" / "one", "--session", folder / "one" / "xgaze"],
                    [program("xgaze-copy"), "--from", folder / "storage" / "killed", "--to", folder / "lab" / "killed"]):
        done = subprocess.run(command, capture_output=True, text=True, timeout=120)
        assert done.returncode == 0, done.stdout + done.stderr
    return folder


#: Where each file's keys are on the page, and which files it speaks of.
SAID = [("### The keys of `live.json`", "live.json"), ("### `storage.json`", "storage.json"), ("### The description beside a video file", "video/*.json"),
        ("### `recordings.json`", "recordings.json"), ("### `session_over.json`", "session_over.json"),
        ("### `xgaze-lab-storage.json`", "xgaze-lab-storage.json"), ("### `DONE`", "DONE")]


@pytest.mark.parametrize("what", ["columns", "events", "whys", *(file for _, file in SAID), "settings.jsonl", "copies.jsonl", "lamp_dim_band"])
def test_the_page_names_every_column_event_and_key_that_is_written(ran, left, what):
    """Both ways: nothing is written that `docs/contracts/xgaze-files.md` does not list, and it lists nothing that is not written."""
    if what == "columns":
        session = opened(ran[0])
        rows, patches, met = session.about["rows"], session.about["patches"], session.about["exchanges"]
        (each,) = [c["offset"] for c in rows["columns"] if c["name"] == "left_frame"]  # where each eye's own columns begin; `left_in_doubt` is before them
        eyes = {side: [c for c in rows["columns"] if c["offset"] >= each and c["name"].startswith(side)] for side in ("left_", "right_")}
        shared, eye = in_the_document(f"`live.bin`, {rows['bytes']} bytes a row")
        assert shared == as_described([c for c in rows["columns"] if c["offset"] < each])
        for side, columns in eyes.items():
            assert eye == as_described(columns, columns[0]["offset"], side)
        # The table is of 8 bits a pixel; the heading names the other size too.
        assert in_the_document(f"`patches.bin`, {patches['bytes']} or {patches['bytes'] + 4 * 24 * 24} bytes a record") == [as_described(patches["columns"])]
        assert in_the_document(f"`exchanges.bin`, {met['bytes']} bytes a record") == [as_described(met["columns"])]
    elif what == "events":
        listed = {}
        for names, fields, _ in rows_in_the_document("### `events.jsonl`", "`event`"):
            for name in names_in(names):
                assert name not in listed, f"{name}: twice on the page"
                listed[name] = set(names_in(fields))
        written = events_in_the_source()
        assert len(written) > 40 and listed.keys() == written.keys()
        for name in written:
            assert listed[name] == written[name], name
        for file in sorted(left.rglob("events.jsonl")):  # and what these sessions wrote is what the source was read to say
            for line in files._lines(file)[0]:
                assert line.keys() - EVERY - {"restarts"} <= written[line["event"]], line
    elif what == "whys":
        for event, count in (("camera_clock_set", 8), ("trigger_unsure", 6)):
            (row,) = [row for row in rows_in_the_document("### `events.jsonl`", "`event`") if names_in(row[0]) == [event]]
            whys = whys_in_the_source(event)
            assert len(set(whys)) == len(whys) == count
            assert sorted(re.findall(r'"([^"]+)"', row[2])) == sorted(whys)
    elif what == "settings.jsonl":  # `number` is a console's to give
        text = (ROOT / "src" / "record.cpp").read_text(encoding="utf-8").split("if (note.kind == NoteWord::Kind::setting) {")[1].split("return;")[0]
        listed = keys_in_the_document("### `settings.jsonl`")
        assert listed == set(re.findall(r'line\["(\w+)"\]', text)) | {"lab_ns", "run", "pulse"}
        (line,) = [line for file in left.rglob(what) for line in files._lines(file)[0]]
        assert line.keys() == listed - {"number"}
    elif what == "copies.jsonl":
        text = (ROOT / "src" / "copy.cpp").read_text(encoding="utf-8")
        written = {there[1]: outermost_keys(text[there.start():]) - {"event"} for there in re.finditer(r'\{\{"event", "(\w+)"\}', text)}
        assert {names_in(name)[0]: set(names_in(fields)) for name, fields, _ in rows_in_the_document("### `copies.jsonl`", "`event`")} == written
    elif what == "lamp_dim_band":  # written only where no recording could take the change
        text = (ROOT / "src" / "copy.cpp").read_text(encoding="utf-8")
        there = text.index('Json said{{"format", "xgaze-lamp-dim-band"}')
        rest = re.search(r"for \(const char\* const key : \{(.*?)\}\)", text[there:])[1]
        assert keys_in_the_document("### `lamp_dim_band.<lab_ns>.json`") == outermost_keys(text[there + len("Json said"):]) | set(re.findall(r'"(\w+)"', rest))
    else:
        (heading,) = [heading for heading, file in SAID if file == what]
        found = sorted(left.rglob(what))
        assert found
        said = [files.done(path.parent) if what == "DONE" else json.loads(path.read_text(encoding="utf-8")) for path in found]
        written = {key for one in said for key in keys_of(one)}
        assert keys_in_the_document(heading) == leaves(written)


#: Rows of the table in `faults.md` of what `state` warns of that name no event, by how each begins, and what they say instead.
NO_EVENT = {"The rig's clock not asked": "`sample_flags`", "No sample has come yet": "No row",
            "What a restart goes on with could not be kept": "**Not recorded.**"}
#: The five warnings of `src/watch.hpp`: some of the words of each one's row there.
WATCHED = {"p1_dim": "no longer fills the camera's range", "image_soft": "getting softer", "eye_moved": "has moved 0.5 mm or more in the image",
           "p1_two": "Two spots look alike", "p1_too_dim": "less than half as bright"}


def test_every_warning_of_the_faults_page_has_its_event():
    """Every warning shown is recorded (PI, 2026-12-13): each row of that table names an event that a program of ours writes, or says here why
    there is none; and each warning that `state` judges has its row, and its place among those that `fault_over` ends."""
    page = (ROOT / "docs" / "contracts" / "faults.md").read_text(encoding="utf-8")
    table = page.split("\n## What `state` warns of, and where the files have it\n")[1].split("\n## ")[0]
    rows = [[cell.strip() for cell in line.strip("|").split(" | ")] for line in table.splitlines() if line.startswith("| ")][1:]
    written = events_in_the_source()
    assert len(rows) > 15
    without = {}
    for warning, where in rows:
        for begins, says in NO_EVENT.items():
            if warning.startswith(begins):
                assert says in where, warning
                without[begins] = warning
                break
        else:
            assert set(names_in(where)) & written.keys(), f"no event: {warning}"
    assert without.keys() == NO_EVENT.keys()
    for event, words in WATCHED.items():
        (where,) = [where for warning, where in rows if words in warning]
        assert {event, "fault_over"} <= set(names_in(where)), event
        assert written[event] == {"eye", "why"}, event
    source = (ROOT / "src" / "control.cpp").read_text(encoding="utf-8")
    assert 'out.push_back({"",' not in source, "a warning that is shown and not recorded"
    judged = set(re.findall(r'out\.push_back\(\{"(\w+)", (?:side|Eye::not_stated), ', source))
    assert WATCHED.keys() < judged and judged <= {name for _, where in rows for name in names_in(where)}
    (over,) = [row for row in rows_in_the_document("### `events.jsonl`", "`event`") if names_in(row[0]) == ["fault_over"]]
    assert set(names_in(over[2])) - {"why", "state", "fault_over"} == judged


def test_version_1s_page_is_unchanged():
    """It is frozen, and other projects have built readers from it."""
    page = (ROOT / "docs" / "contracts" / "xeyes-files.md").read_bytes()
    assert hashlib.sha256(page).hexdigest() == "a3968ec02e5a6b327696d256637bcef1412685dc40a0b78b222f3004063cb59f"


def test_the_pages_that_point_into_the_files_page_find_their_place():
    """A heading that is worded anew takes the links with it."""
    page = CONTRACT.read_text(encoding="utf-8")
    places = {re.sub(r"[^\w\- ]", "", heading.lower()).strip().replace(" ", "-") for heading in re.findall(r"^#+ (.*)$", page, re.M)}
    links = [("the page itself", place) for place in re.findall(r"\]\(#([^)]+)\)", page)]
    for path in (ROOT / "docs" / "backlog.md", *(ROOT / "docs" / "contracts" / f"{name}.md" for name in ("control", "faults", "improved"))):
        links += [(path.name, place) for place in re.findall(r"xgaze-files\.md#([^)\s]+)", path.read_text(encoding="utf-8"))]
    assert len(links) > 10
    for where, place in links:
        assert place in places, f"{where}: #{place}"


def test_what_is_under_video_is_said_not_to_be_settled():
    page = CONTRACT.read_text(encoding="utf-8")
    for heading in ("`video/`", "Packed video, `.ximz`"):
        assert page.split(f"\n## {heading}\n\n")[1].startswith("**Not settled until Task 29"), heading


# Patches ------------------------------------------------------------------------------------------------


def test_patches_refit_to_the_same_place(ran):
    """Where it was believed. A spot in noise has many places to end, and which it was also hangs on the start."""
    folder, _, _ = ran
    session = opened(folder)
    rows, settings, refitted = session.rows, Settings(), 0
    for n, row in enumerate(rows):
        patches = session.patches(n)
        for name, _ in EYES:
            for spot in ("p1", "p4"):
                there, patch = np.array([row[f"{name}_found_{spot}_{a}"] for a in "xy"]), getattr(patches[name], spot)
                assert (patch is None) == np.isnan(there[0]), (n, name, spot)
                if patch is None:
                    continue
                assert patch.pixels.shape == (24, 24)
                if row[f"{name}_judged_fine_mark"] != Mark.GOOD:
                    continue
                patch_look = _Look(patch.pixels, UM, settings)
                start, noise = tuple(there - patch.at), float(row[f"{name}_found_noise_dn"])
                if spot == "p1":
                    again = patch_look.fit_p1(start, noise, None)
                else:
                    again = patch_look.fit(start, patch_look.half(settings.p4_patch_mm), noise, False)
                assert np.abs([again.x, again.y] + np.array(patch.at) - there).max() < 0.002, (n, name, spot)
                refitted += 1
    assert refitted > 450


def test_patches_are_the_images_own_pixels(ran):
    session = opened(ran[0])
    images = {(eye, r.pulse): np.frombuffer(r.pixels, np.uint8).reshape(HIGH, WIDE) for eye in (Eye.LEFT, Eye.RIGHT)
              for r in session.video(eye)}
    for n in (0, 60, 160, 175, -1):
        pulse = int(session.rows.pulse[n])
        for name, eye in EYES:
            for patch in (session.patches(n)[name].p1, session.patches(n)[name].p4):
                if patch is not None:
                    x, y = patch.at
                    assert (images[eye, pulse][y : y + 24, x : x + 24] == patch.pixels).all()
    with pytest.raises(IndexError):
        session.patches(IMAGES)


# Video --------------------------------------------------------------------------------------------------


def kept(session, eye) -> list[int]:
    return [r.pulse for r in session.video(eye)]


def test_condensed_keeps_what_it_should(tmp_path):
    """10 minutes (and a little, or the cut would fall between two files) at 100/s, 30 blinks and 5 lost stretches: the first and last 2 minutes, each event with 0.5 s to
    both sides, 2 s at the start of each minute of the lab's clock; and in files of their own one image in 10, 100 ms, that nothing else keeps."""
    rng, end = random.Random(1), 60_037
    starts = rng.sample(range(200, end - 400, 400), 35)
    lost = {}
    for k, start in enumerate(starts):
        how = "bg" if k < 15 else "gb" if k < 30 else "4g" if k < 32 else "gu" if k < 34 else "dd"
        for pulse in range(start, start + (12 if k < 30 else 150)):
            lost[pulse] = " ".join(how)
    # The lab's clock 30.005 s into a minute at the first pulse: each minute's 2 s begin 29.995 s on, at pulse 3000.
    session = Fed(tmp_path, rate=100, video="condensed", lab_s=1_800_000_030.005).pulses(range(end), lambda p: lost.get(p, "g g")).end()
    audits = {a + d for a in range(3000, end, 6000) for d in range(200)}
    keep = set(range(12_000)) | set(range(end - 12_000, end)) | {p + d for p in lost for d in range(-50, 51)} | audits
    gone = {p for p, how in lost.items() if how == "d d"}
    assert len(keep) < end * 0.65
    assert [(e["pulse"], e["pulses"]) for e in session.events if e["event"] == "audit"] == [(a, 200) for a in range(3000, end, 6000)]
    assert session.about["video"]["condensed"]["every_pulses"] == 10
    for _, eye in EYES:
        assert kept(session, eye) == sorted(keep - gone)
        # The last 2 minutes' too: until the end nobody knew they were its last.
        every = set(range(0, end, 10)) - set(range(12_000)) - {p + d for p in lost for d in range(-50, 51)} - audits - gone
        assert [r.pulse for r in session.video(eye, every=True)] == sorted(every)
    assert session.rows.pulse.tolist() == list(range(end))  # condensed is the video's alone
    assert set(np.flatnonzero(session.condensed_keeps()).tolist()) == keep
    assert set(np.flatnonzero(session.audits()).tolist()) == audits
    assert session.check() == []
    assert not [f for f in (tmp_path / "storage/one/1/video").iterdir() if "part" in f.name]


def test_full_may_become_condensed_and_not_back(tmp_path):
    """From the word on, what is not near a loss is kept for now only; what was already written stays."""
    fed = Fed(tmp_path, rate=20, audit_s=0).pulses(range(8000)).say("settled", "condense", "keep_all", "condense", "settled")
    session = fed.pulses(range(8000, 20_000), lambda p: "b g" if p == 14_000 else "g g").end()
    told = [(e["event"], e.get("who")) for e in session.events if e["event"] in ("condensed", "refused")]
    assert told == [("condensed", "a test"), ("refused", "a test")]
    for _, eye in EYES:
        assert kept(session, eye) == [*range(8000), *range(13_990, 14_011), *range(17_600, 20_000)]
    assert session.about["video"]["kept"] == "full" and session.about["closed"]["video_kept"] == "condensed"
    assert session.check() == []


def test_a_short_condensed_session_is_kept_whole(tmp_path):
    session = Fed(tmp_path, rate=20, video="condensed").pulses(range(4000)).end()
    assert kept(session, Eye.LEFT) == kept(session, Eye.RIGHT) == list(range(4000))


def test_a_video_stopped_early_says_so(tmp_path):
    """A stopped condensed one has its last part before the stop."""
    for video, wanted in (("full", [*range(9000)]), ("condensed", [*range(2400), *range(6600, 9000)])):
        (tmp_path / video).mkdir()
        fed = Fed(tmp_path / video, rate=20, video=video, audit_s=0).pulses(range(9000)).say("settled", "stop_video", "stop_patches", "settled")
        session = fed.pulses(range(9000, 12_000), lambda p: "b g" if p == 9003 else "g g").end()
        assert kept(session, Eye.LEFT) == kept(session, Eye.RIGHT) == wanted
        stopped = next(e for e in session.events if e["event"] == "video_stopped")
        assert (stopped["left_from"], stopped["right_from"], stopped["why"]) == (9000, 9000, "a test")
        assert len(session.rows) == 12_000 and session.check() == []
        stopped = next(e for e in session.events if e["event"] == "patches_stopped")
        assert stopped["from_row"] == 9000 and [session.patches(n)["left"].p1 is None for n in (8999, 9000)] == [False, True]


def test_minute_files(tmp_path):
    """No image in two files and none in no file, though images drop out around the minute's end and a new run
    begins in the middle of one."""
    gaps = {5999, 6000, 12_000, 17_990, 17_991}
    fed = Fed(tmp_path, rate=100).pulses(range(20_000), lambda p: "d g" if p in gaps else "g g").say("run 2")
    session = fed.pulses(range(700, 8000)).end()
    rows, storage = session.rows, tmp_path / "storage" / "one" / "1" / "video"
    for name, eye in EYES:
        videos = session.video_files(eye)
        assert [f.number for f in videos] == list(range(1, 7))
        assert len(list(storage.glob(f"{name}-*"))) == 12
        seen = []
        for file in videos:
            images = list(rawvideo.read(file.path))
            about, raw = file.about, file.path.read_bytes()
            assert (about["eye"], about["kept"], about["number"]) == (name, "yes", file.number)
            assert (about["images"], about["bytes"], about["crc32"]) == (len(images), len(raw), f"0x{zlib.crc32(raw):08x}")
            for end, image in (("first", images[0]), ("last", images[-1])):
                row = rows[(rows.restarts == about["restarts"]) & (rows.pulse == image.pulse)][0]
                assert about[end] == {
                    "frame": image.frame, "pulse": image.pulse, "camera_ns": image.camera_ns,
                    "arrived_ns": image.arrived_ns, "lab_ns": about[end]["lab_ns"], "lab_error_ns": 0xFFFFFFFF}
                # The row's is its first eye's; these two arrive 1 ns apart.
                assert abs(about[end]["lab_ns"] - int(row["lab_ns"])) <= 1
            assert about["last"]["lab_ns"] - about["first"]["lab_ns"] < 60e9
            seen += [(about["restarts"], i.pulse) for i in images]
        came = rows[rows[f"{name}_came"] == 1]
        assert seen == list(zip(came.restarts.tolist(), came.pulse.tolist(), strict=True))
        # A minute of the session each: whole ones but for where the run changed and the end.
        assert [about["images"] for about in (f.about for f in videos)] == [
            6000 - len(gaps & set(range(0, 6000))) * (name == "left"), 6000 - len(gaps & set(range(6000, 12_000))) * (name == "left"),
            6000 - len(gaps & set(range(12_000, 18_000))) * (name == "left"), 2000, 4000, 3300]
    assert session.check() == []


def test_a_stop_is_found_though_the_run_changed(tmp_path):
    """The video stopped at a pulse of one run, and another clock gave the pulses after it another run's number."""
    fed = Fed(tmp_path, rate=20).pulses(range(100)).say("clock 5").pulses(range(100, 200)).say("settled", "stop_video", "settled")
    session = fed.say("clock 6").pulses(range(200, 300)).end()
    assert session.rows.run.tolist() == [1] * 100 + [5] * 100 + [6] * 100 and (session.rows.restarts == 0).all()
    assert kept(session, Eye.LEFT) == list(range(200)) and len(session.video_files(Eye.LEFT)) == 1
    assert session.check() == []


def test_a_stop_is_found_though_the_run_changed_before_it(tmp_path):
    """The stop is told of in a run that had ended when the last image it wanted came."""
    fed = Fed(tmp_path, rate=20).pulses(range(100)).say("clock 5").pulses(range(100, 200)).say("settled", "stop_video", "settled")
    fed.pulses(range(200, 300)).end()
    path = tmp_path / "one" / "xgaze" / "1" / "events.jsonl"
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    for line in lines:
        if line["event"] == "video_stopped":
            assert (line["run"], line["left_from"]) == (5, 200)
            line["run"] = 1
    path.write_text("".join(json.dumps(line) + "\n" for line in lines))
    (tmp_path / "storage" / "one" / "1" / "video" / "left-0001.ximg").unlink()
    (tmp_path / "storage" / "one" / "1" / "video" / "left-0001.json").unlink()
    assert "video of the left eye: 200 images are not in it, pulses 0 to 199" in opened(tmp_path).check()


def test_a_silence_at_which_the_run_changed_is_still_one(tmp_path):
    """The rig's PC was started again while neither camera gave an image: the pulses went on, 11 s of them without a row."""
    session = Fed(tmp_path, rate=100).pulses(range(100)).say("clock 5").pulses(range(1200, 1300)).end()
    assert session.rows.run.tolist() == [1] * 100 + [5] * 100 and (session.rows.restarts == 0).all()
    assert session.position().tolist() == [*range(100), *range(1200, 1300)]
    assert session.check() == []
    events = tmp_path / "one" / "xgaze" / "1" / "events.jsonl"
    events.write_text("".join(line + "\n" for line in events.read_text().splitlines() if "absent" not in line))
    assert "live.bin: no rows for pulses 100 to 1199 of run 1" in opened(tmp_path).check()


# Settings and events -----------------------------------------------------------------------------------------


def test_every_change_of_a_setting_is_a_line(tmp_path):
    session = Fed(tmp_path, rate=100).pulses(range(50)).say("setting p4_model [0,1]", "setting how words", "event hot why") \
        .pulses(range(50, 60)).end()
    model, how = session.settings
    assert (model["setting"], model["eye"], model["was"], model["is"], model["who"], model["pulse"]) == (
        "p4_model", "right", [0, 1], [1.5, 2], "a test", 7)
    assert how["was"] == "words"
    hot = next(e for e in session.events if e["event"] == "hot")
    assert (hot["why"], hot["value"], hot["eye"], hot["pulse"], hot["run"]) == ("why", 2.5, "left", 9, 1)
    assert [e["event"] for e in session.events] == ["opened", "lab_clock", "run", "camera_set", "camera_set", "hot", "eyes_compared", "closed"]
    assert all(e["lab_ns"] > 1_700_000_000_000_000_000 for e in (model, how, *session.events))


# Cut short ----------------------------------------------------------------------------------------------


def test_a_killed_program_leaves_a_readable_session(tmp_path):
    """Killed at 20 random moments: every whole row reads, they are the rows of a whole session, and `check` says
    the session was cut, and where each file was."""
    for name, eye in EYES:
        sessions.draw(tmp_path / f"{name}.ximg", eye, 60, blink_at=40, first_pulse=0)
    sessions.settings_file(tmp_path, sessions.camera_file(tmp_path))
    (tmp_path / "storage").mkdir()
    rng = random.Random(20)
    for n in range(20):
        folder = tmp_path / f"{n}" / "xgaze" / "1"
        run = subprocess.Popen([
            program("xgaze-track"), "--left", f"sim:{tmp_path / 'left.ximg'}",
            "--right", f"sim:{tmp_path / 'right.ximg'}", "--settings", tmp_path / "settings.toml", "--to", "127.0.0.1:9",
            "--clock", "stepped", "--record", folder.parent, "--storage", f"eyes={tmp_path / 'storage'}", "--under", f"{n}",
        ], stderr=subprocess.DEVNULL)
        while not (folder / "live.json").is_file():  # the last thing it writes before it begins
            assert run.poll() is None
            time.sleep(0.001)
        wanted = 0 if n < 4 else rng.randrange(1, 1500)  # some before the first row: rows are held back for a while
        while (folder / "live.bin").stat().st_size < ROW * wanted:
            assert run.poll() is None
            time.sleep(0.001)
        time.sleep(rng.uniform(0, 0.02))
        run.kill()
        assert run.wait(timeout=10) == -9, "it ended by itself before it was killed"
        session = files.open(folder, tmp_path / "storage")
        rows, wrong = session.rows, session.check()
        size = (folder / "live.bin").stat().st_size
        assert len(rows) == size // ROW and (rows.pulse == np.arange(len(rows))).all()
        assert len(rows) == 0 or (rows.left_came == 1).all() and (rows.left_frame == rows.pulse).all()
        where = f"after pulse {len(rows) - 1} of run {rows.run[0]}" if len(rows) else "before the first row"
        assert wrong[0] == f"not closed: the recording stopped without its end, {where}"
        for name, eye in EYES:
            pulses = kept(session, eye)
            assert pulses == list(range(len(pulses)))
            if session.video_files(eye):
                assert any(w.startswith(f"{name}-0001.ximg: not finished: {len(pulses)} whole images") for w in wrong)
        assert list(session.pairs()) == [] and not any("eyes_compared" in w for w in wrong)
        for n_row in range(0, len(rows), 50):
            session.patches(n_row)
        assert len(rows) >= wanted
        shutil.rmtree(tmp_path / "storage" / f"{n}")


def test_a_cut_is_named_wherever_it_falls(copied):
    """In the middle of a row, a patch record, an image and a line."""
    folder, storage = copied / "one" / "xgaze" / "1", copied / "storage" / "one" / "1"

    def cut(path, to):
        with path.open("r+b") as file:
            file.truncate(to)

    whole = np.array(opened(copied).rows)  # a copy: the file under the other is about to be cut
    for over in (1, 200, ROW - 1):
        cut(folder / "live.bin", 200 * ROW + over)
        session = opened(copied)
        assert same(np.asarray(session.rows), np.asarray(whole[:200]))
        assert f"live.bin: cut {over} bytes into row 200" in session.check()
        (folder / "live.bin").write_bytes(whole.tobytes())
    assert opened(copied).check() == []
    cut(folder / "patches.bin", 100 * PATCH + 3)
    cut(storage / "video" / "left-0001.ximg", 10 * (72 + WIDE * HIGH) + 60)
    events = (folder / "events.jsonl").read_bytes()
    cut(folder / "events.jsonl", len(events) - 5)
    (folder / "exchanges.bin").write_bytes(bytes(90))
    session = opened(copied)
    wrong = session.check()
    assert "patches.bin: cut 3 bytes into record 100" in wrong
    assert "exchanges.bin: cut 10 bytes into record 2" in wrong
    assert "exchanges.bin: 90 bytes, not the 0 that were written" in wrong
    assert any(w.startswith("patches.bin: none for ") for w in wrong)
    assert f"left-0001.ximg: {10 * (72 + WIDE * HIGH) + 60} bytes, not the {239 * (72 + WIDE * HIGH)} that were written" in wrong
    assert "video of the left eye: 229 images are not in it, pulses 110 to 339" in wrong
    assert any(re.fullmatch(r"events.jsonl: cut \d+ bytes into its last line", w) for w in wrong)
    # Every line but the cut one. How many there were is the machine's: a line of the PC's warmth where its system says (Linux), and
    # dropped images where it is slow (the sanitizers).
    assert len(kept(session, Eye.LEFT)) == 10 and len(session.events) == events.count(b"\n") - 1
    assert session.patches(150)["left"] == files.EyePatches()


def test_damage_is_found(copied):
    """One byte changed in any file, a file gone, a row out of place, a number beside a wrong mark."""
    folder, storage = copied / "one" / "xgaze" / "1", copied / "storage" / "one" / "1"
    damaged = "damaged: its bytes are not those that were written"
    for path in (folder / "live.bin", folder / "events.jsonl", folder / "patches.bin", storage / "video" / "right-0001.ximg"):
        raw = path.read_bytes()
        path.write_bytes(raw[:-30] + bytes([raw[-30] ^ 1]) + raw[-29:])
        assert f"{path.name}: {damaged}" in opened(copied).check()
        path.write_bytes(raw)
    for path in (folder / "settings.jsonl", folder / "patches.bin", storage / "video" / "right-0001.ximg", folder / "exchanges.bin"):
        path.rename(copied / "aside")
        assert f"{path.name}: not there" in opened(copied).check()
        (copied / "aside").rename(path)
    assert opened(copied).check() == []
    about = (folder / "live.json").read_text()
    (folder / "live.json").write_text(json.dumps(json.loads(about) | {"closed": None}))
    (folder / "exchanges.bin").rename(copied / "aside")
    assert "exchanges.bin: not there" in opened(copied).check()
    (copied / "aside").rename(folder / "exchanges.bin")
    (folder / "live.json").write_text(about)

    def wrong_rows(change):
        rows = np.array(opened(copied).rows)
        change(rows)
        path = folder / "live.bin"
        raw = path.read_bytes()
        path.write_bytes(rows.tobytes())
        out = opened(copied).check()
        path.write_bytes(raw)
        return out

    def swap(rows):
        rows[[7, 8]] = rows[[8, 7]]

    assert "live.bin: row 8 goes back from pulse 108 to 107" in wrong_rows(swap)
    said = "live.bin: left fine: a mark and its number disagree, first in row 172"
    assert said in wrong_rows(lambda rows: rows["left_fine_x"].__setitem__(172, 1.5))
    assert said in wrong_rows(lambda rows: rows["left_fine_mark"].__setitem__(172, Mark.GOOD))
    late = "live.bin: the middle of the exposure after its images came, in 1 rows, first in row 30"
    last = lambda rows: max(rows["left_arrived_ns"][30], rows["right_arrived_ns"][30])  # noqa: E731
    assert late in wrong_rows(lambda rows: rows["mid_pc_ns"].__setitem__(30, last(rows) + 1))
    assert not any("after its images came" in one for one in wrong_rows(
        lambda rows: rows["mid_pc_ns"].__setitem__(30, last(rows)))), "at the arrival itself is not after it"
    beside = "live.bin: right coarse: a refused number beside a good mark, first in row 9"
    assert beside in wrong_rows(lambda rows: rows["right_refused_coarse_x"].__setitem__(9, 1.5))
    path = folder / "patches.bin"
    raw = path.read_bytes()
    path.write_bytes(raw[PATCH:2 * PATCH] + raw[:PATCH] + raw[2 * PATCH:])
    assert "patches.bin: not in the order of the rows" in opened(copied).check()
    path.write_bytes(raw)
    path = storage / "video" / "left-0001.json"
    about = json.loads(path.read_text())
    path.write_text(json.dumps(about | {"first": about["last"]}))
    assert "left-0001.ximg: holds other images than its description says" in opened(copied).check()
    path.write_text(json.dumps(about))
    for end in ("json", "ximg"):
        shutil.copy(storage / "video" / f"left-0001.{end}", storage / "video" / f"left-0002.{end}")
    assert opened(copied).check() == ["video of the left eye: 239 images are there twice"]
    (folder / "settings.jsonl").write_bytes(b"{}\nno json\n")
    assert "settings.jsonl: line 2 is damaged" in opened(copied).check()


def rows_with(copied, change) -> list[str]:
    """What `check` says of the recording with that change to its rows."""
    rows = np.array(opened(copied).rows)
    change(rows)
    return changed(copied, rows=rows.tobytes()).check()


@pytest.mark.parametrize("field, value, says", [
    ("left_came", 0, "time_of names an eye whose image did not come"), ("time_of", 3, "time_of is above 2"), ("time_of", 255, "time_of is above 2"),
    ("right_came", 0, "time_of names an eye whose image did not come"), ("time_of", 0, "time_of is 0, and an image came"),
    ("only left_came", 0, "time_of is 0, and an image came"), ("only right_came", 0, "time_of is 0, and an image came")])
def test_check_refuses_time_of_an_eye_that_did_not_come(copied, field, value, says):
    """And one that is no eye, or none where an image came: the design's §6."""
    def change(rows):
        rows["time_of"][20] = 2 if field == "right_came" else 1
        if field.startswith("only"):  # one image came, and the row names neither
            other = "right" if "left" in field else "left"
            rows["time_of"][20], rows[f"{other}_came"][20], rows[f"{other}_in_doubt"][20] = 0, 0, 254
            return
        rows[field][20] = value
        if field.endswith("came"):
            rows[field.replace("came", "in_doubt")][20] = 254

    assert f"live.bin: {says}, in 1 rows, first in row 20" in rows_with(copied, change)


def test_time_of_is_0_only_where_neither_eye_s_image_came(copied):
    def neither(rows, of):
        for eye in ("left", "right"):
            rows[f"{eye}_came"][20], rows[f"{eye}_in_doubt"][20] = 0, 254
        rows["time_of"][20] = of

    named = "live.bin: time_of names an eye whose image did not come, in 1 rows, first in row 20"
    assert not any("time_of" in one or "in_doubt" in one for one in rows_with(copied, lambda rows: neither(rows, 0)))
    assert named in rows_with(copied, lambda rows: neither(rows, 1))
    assert named in rows_with(copied, lambda rows: neither(rows, 2))


@pytest.mark.parametrize("sent, left, right, marks, is_of", [
    (0, 5, 7, (0, 0), 1), (0, 7, 5, (0, 0), 2), (0, 5, 5, (0, 0), 1), (0, None, 7, (0, 0), 2), (0, 7, None, (0, 0), 1), (0, None, None, (0, 0), 1),
    (0, 7, 5, (5, 7), 2),
    (1, 5, 7, (0, 0), 1), (1, 7, 5, (0, 0), 2), (1, 5, 5, (0, 0), 1), (2, 7, 5, (0, 0), 2), (1, 5, 7, (5, 0), 2), (1, 5, 7, (7, 0), 2), (1, 7, 5, (0, 5), 1),
    (1, 7, 5, (0, 7), 1), (1, 5, 7, (1, 1), 1)])
def test_check_refuses_the_arrival_of_the_other_eye(copied, sent, left, right, marks, is_of):
    """Both images came. Without a sample the time is the first one's to arrive (None: not known); with an arrival, the first of those in the sample."""
    def change(rows, of, flags=4):
        for eye, arrived, mark in (("left", left, marks[0]), ("right", right, marks[1])):
            rows[f"{eye}_arrived_ns"][20] = 0 if arrived is None else sessions.START_NS + arrived
            rows[f"{eye}_fine_mark"][20] = rows[f"{eye}_coarse_mark"][20] = mark
        rows["sent"][20], rows["time_of"][20], rows["sample_flags"][20] = sent, of, flags

    def said(of, flags=4):
        return [one for one in rows_with(copied, lambda rows: change(rows, of, flags)) if "time_of" in one]

    assert said(is_of) == []
    assert said(3 - is_of) == ["live.bin: time_of is not the eye whose image arrived first, in 1 rows, first in row 20"]
    if sent:  # the exposure's middle: the row does not show whose clock was the surer
        assert said(1, flags=0) == said(2, flags=0) == []


def test_an_arrival_that_is_not_known_shows_nothing_of_a_sample_s_time(copied):
    def change(rows, of):
        rows["left_arrived_ns"][20], rows["time_of"][20] = 0, of

    for of in (1, 2):
        assert not any("time_of" in one for one in rows_with(copied, lambda rows, of=of: change(rows, of)))


@pytest.mark.parametrize("value", ["gone", None, "cameras", 1, ["camera"]])
def test_check_refuses_a_recording_that_does_not_say_what_counted_its_pulses(copied, value):
    session = changed(copied, {} if value == "gone" else {"pulse_from": value})
    if value == "gone":
        del session.about["pulse_from"]
    assert session.check() == [f"live.json: pulse_from is {None if value == 'gone' else value!r}, and neither camera nor box"]


def test_check_refuses_a_reason_for_no_p1_beside_a_p1_or_without_an_image(copied):
    was = np.array(opened(copied).rows)

    def change(rows, eye, flags, how):
        rows[:] = was
        rows[f"{eye}_found_flags"][20] = flags
        if how != "there":
            rows[f"{eye}_found_p1_x"][20] = rows[f"{eye}_found_p1_y"][20] = np.nan
        if how == "not come":
            rows[f"{eye}_came"][20], rows[f"{eye}_in_doubt"][20], rows["time_of"][20] = 0, 254, 2 if eye == "left" else 1

    def said(*how):
        return [one for one in rows_with(copied, lambda rows: change(rows, *how)) if "found_flags" in one]

    for eye, _ in EYES:
        for flags in (1, 2, 3, 5):
            assert said(eye, flags, "none") == []
            assert said(eye, flags, "there") == [f"live.bin: {eye}_found_flags says why there is no P1, beside a P1, in 1 rows, first in row 20"]
            assert said(eye, flags, "not come") == [f"live.bin: {eye}_found_flags says why there is no P1, and no image came, in 1 rows, first in row 20"]
        assert said(eye, 4, "there") == [], "a bit that this reader does not know may say anything"


def test_in_doubt_without_a_box_is_255_or_254(ran, copied):
    """254 where no image of the eye came, else 255: nobody checks it. A row that says more is of no program of ours."""
    session = opened(ran[0])
    assert session.about["pulse_from"] == "camera"
    for name, _ in EYES:
        came = session.rows[f"{name}_came"] == 1
        assert not came.all() and (session.rows[f"{name}_in_doubt"] == np.where(came, 255, 254)).all()
    missing = int(np.flatnonzero(session.rows.right_came == 0)[0])

    def says(row, value, pulse_from="camera"):
        rows = np.array(session.rows)
        rows["right_in_doubt"][row] = value
        return changed(copied, {"pulse_from": pulse_from}, rows=rows.tobytes()).check()

    came = "live.bin: right_in_doubt and right_came disagree on whether an image came, in 1 rows, first in row {}"
    proved = "live.bin: right_in_doubt says how sure a pulse is, and nothing here could check it, in 1 rows, first in row 20"
    for pulse_from in ("camera", "box"):
        assert says(20, 255, pulse_from) == [] and says(missing, 254, pulse_from) == []
        assert came.format(20) in says(20, 254, pulse_from) and came.format(missing) in says(missing, 255, pulse_from)
        assert came.format(missing) in says(missing, 0, pulse_from)
        for value in (0, 1, 253):
            assert says(20, value, pulse_from) == ([proved] if pulse_from == "camera" else [])


def test_what_the_recorder_lost_is_said(copied):
    with (copied / "one" / "xgaze" / "1" / "events.jsonl").open("a") as file:
        for line in ({"event": "video_lost", "eye": "left", "count": 3}, {"event": "video_lost", "eye": "left", "count": 4},
                     {"event": "rows_lost", "count": 2}, {"event": "exchanges_lost", "count": 5}):
            file.write(json.dumps(line) + "\n")
    wrong = opened(copied).check()
    assert "lost while recording: 7 images of the video, left eye" in wrong and "lost while recording: 2 rows" in wrong
    assert "lost while recording: 5 exchanges of times with the rig" in wrong


VIDEO_NEVER_FINISHED = "video: never finished, though the rows were closed: its drive, or the program, stopped first"


def test_what_became_of_the_video_after_the_rows_were_closed_is_said(copied):
    """`video_unfinished`: what was lost of it after that is in `storage.json` alone, and nothing there means that it was never finished."""
    lines = [{"event": "video_lost", "eye": "left", "count": 3}, {"event": "video_unfinished", "why": "a tester"}]
    events = (copied / "one" / "xgaze" / "1" / "events.jsonl").read_bytes() + "".join(json.dumps(line) + "\n" for line in lines).encode()
    session = changed(copied, events=events)
    path = session.storage / "storage.json"
    stored = json.loads(path.read_text())
    stored["closed"]["images_lost"] = {"left": 8, "right": 0}
    path.write_text(json.dumps(stored))
    wrong = opened(copied).check()
    assert "lost while recording: 8 images of the video, left eye" in wrong and not any("right eye" in one for one in wrong), wrong
    path.write_text(json.dumps(stored | {"closed": None}))
    assert VIDEO_NEVER_FINISHED in opened(copied).check()
    path.unlink()  # as a storage that is gone
    wrong = opened(copied).check()
    assert "lost while recording: 3 images of the video, left eye" in wrong and any("no storage.json" in one for one in wrong), wrong


def test_video_that_was_never_finished_beside_closed_rows_is_said(copied):
    """Whether or not an event says so: a power cut just after the rows were closed leaves none."""
    path = opened(copied).storage / "storage.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"closed": None}))
    assert opened(copied).check() == [VIDEO_NEVER_FINISHED]


def test_a_storage_that_goes_away_is_said_and_costs_only_itself(ran, tmp_path):
    """The program goes on, says so while it happens, ends with an error, and leaves every row."""
    folder = ran[0]
    (tmp_path / "storage").mkdir()
    run = subprocess.Popen([
        program("xgaze-track"), "--left", f"sim:{folder / 'left.ximg'}", "--right", f"sim:{folder / 'right.ximg'}",
        "--settings", folder / "settings.toml", "--to", "127.0.0.1:9", "--clock", "stepped",
        "--record", tmp_path / "one" / "xgaze", "--storage", f"eyes={tmp_path / 'storage'}", "--under", "one",
    ], stderr=subprocess.PIPE, text=True)
    live = tmp_path / "one" / "xgaze" / "1" / "live.bin"
    while not live.is_file() or live.stat().st_size == 0:
        assert run.poll() is None
        time.sleep(0.001)
    (tmp_path / "storage").rename(tmp_path / "gone")
    shutil.rmtree(tmp_path / "gone")
    said = ""
    while "cannot write" not in said:
        said += (line := run.stderr.readline())
        assert line, said
    rows = live.stat().st_size // ROW
    while live.stat().st_size // ROW < rows + 100:
        assert run.poll() is None
        time.sleep(0.001)
    run.send_signal(signal.SIGTERM)
    rest = run.communicate(timeout=60)[1]
    assert run.returncode == 1 and "the recording did not end in order" in rest
    assert "cannot write video of the left eye: No such file or directory; video of the right eye: No such file or directory\n" in said + rest, "the video, and nothing else"
    session = files.open(tmp_path / "one" / "xgaze" / "1")
    assert session.about["closed"]["rows"] == len(session.rows) > rows
    wrong = session.check()
    assert {w.split(" ", 4)[4] for w in wrong[:-1]} == {"images of the video, left eye", "images of the video, right eye"}


def test_the_video_drive_gone_leaves_whole_patches(copied):
    """Everything under the storage root is gone, as with a drive that failed. The patches are with the rows, whole, and are read without it."""
    before = [pickle.dumps(opened(copied).patches(n)) for n in range(0, IMAGES, 40)]
    assert any(opened(copied).patches(n)["left"].p4 is not None for n in range(0, IMAGES, 40))
    shutil.rmtree(copied / "storage")
    session = files.open(copied / "one" / "xgaze" / "1")
    assert [pickle.dumps(session.patches(n)) for n in range(0, IMAGES, 40)] == before
    assert session.check() == ["video: not looked at, for it was not said where the storage root 'eyes' is"]
    assert session.about["closed"]["patches"] == (copied / "one" / "xgaze" / "1" / "patches.bin").stat().st_size // PATCH
    # And they are still checked: nothing about them hangs on the drive that is gone.
    path = copied / "one" / "xgaze" / "1" / "patches.bin"
    data = bytearray(path.read_bytes())
    data[-30] ^= 1
    path.write_bytes(data)
    assert "patches.bin: damaged: its bytes are not those that were written" in files.open(copied / "one" / "xgaze" / "1").check()


def test_patches_read_from_the_new_place(copied):
    """In the session's folder, described in `live.json`; `storage.json` and the storage's folder hold what is about video only."""
    folder, storage = copied / "one" / "xgaze" / "1", copied / "storage" / "one" / "1"
    about, stored = json.loads((folder / "live.json").read_text()), json.loads((storage / "storage.json").read_text())
    assert sorted(p.name for p in storage.iterdir()) == ["storage.json", "video"]
    assert not any("patches" in key for key in (*stored, *stored["closed"])), stored
    kept = np.fromfile(folder / "patches.bin", files.dtype_of(about["patches"]))
    assert len(kept) == about["closed"]["patches"] > 0 and about["closed"]["patches_lost"] == 0
    assert about["closed"]["patches.bin"]["bytes"] == (folder / "patches.bin").stat().st_size
    first = int(kept["row"][0])
    assert (opened(copied).patches(first)["left"].p1.pixels == kept["left_p1"][0].reshape(24, 24)).all()


def test_patches_that_could_not_all_be_written_are_said(copied):
    """`closed` has no sum of them then, and the rows' own stands."""
    path = copied / "one" / "xgaze" / "1" / "live.json"
    about = json.loads(path.read_text())
    about["closed"]["patches.bin"], about["closed"]["patches_lost"] = None, 4
    path.write_text(json.dumps(about))
    assert opened(copied).check() == ["patches.bin: not all of it could be written"]


# Whose it is, and where ------------------------------------------------------------------------------------


def contents(folder) -> dict:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_a_recording_is_never_changed_by_the_next(ran, copied):
    """Closed, never closed, or with its measurements lost: what is there stays as it is, and the next has another number."""
    folder = ran[0]
    videos = {"left": folder / "left.ximg", "right": folder / "right.ximg", "settings": folder / "settings.toml"}
    was = contents(copied)
    for number in (2, 3):
        record(copied, "one", **videos)
        assert opened(copied, number=number).check() == []
        now = contents(copied)
        assert now.items() >= was.items()
        (copied / "one" / "xgaze" / str(number) / "live.json").unlink()
        was = contents(copied)
    (copied / "one").rename(copied / "two")  # and the storage's numbers count alone
    record(copied, "one", **videos)
    assert [p.name for p in (copied / "one" / "xgaze").iterdir()] == ["4"]
    assert contents(copied).items() >= {k: v for k, v in was.items() if k.startswith("storage")}.items()
    with pytest.raises(ValueError):
        opened(ran[0]).rows["pulse"][0] = 5  # nor by a reader


# Several recordings, read as one ----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def several(tmp_path_factory):
    """Closed, killed before its first row, killed later, killed before it had said what it is, and one more."""
    folder = tmp_path_factory.mktemp("several")
    Fed(folder, rate=100).pulses(range(200)).end()
    for stops in (3, 400):
        fed = Fed(folder, rate=100).pulses(range(stops)).say("settled")
        run = subprocess.Popen(fed.args, stdin=subprocess.PIPE, text=True)
        run.stdin.write("\n".join(fed.lines) + "\n")
        run.stdin.flush()
        events = folder / "one" / "xgaze" / ("2" if stops == 3 else "3") / "events.jsonl"
        while not events.is_file() or '"event":"run"' not in events.read_text() or (
                stops == 400 and (events.parent / "live.bin").stat().st_size < 100 * ROW):
            assert run.poll() is None
            time.sleep(0.001)
        run.kill()
        run.wait()
        run.stdin.close()
    (folder / "one" / "xgaze" / "4").mkdir()
    Fed(folder, rate=100).pulses(range(1000, 1100)).end(number=5)
    return folder


def test_a_sessions_recordings_are_listed_in_order(several, tmp_path):
    there = files.recordings(several / "one" / "xgaze", several / "storage")
    assert [one.number for one in there] == [1, 2, 3, 5]
    assert [one.about["closed"] is not None for one in there] == [True, False, False, True]
    assert all(one.storage == several / "storage" / "one" / str(one.number) for one in there)
    tmp_path = tmp_path / "xgaze"
    for n in (*range(1, 12), 100):
        (tmp_path / str(n)).mkdir(parents=True)
        shutil.copy(several / "one" / "xgaze" / "1" / "live.json", tmp_path / str(n))
    for other in ("012", "x", "1 old"):
        (tmp_path / other).mkdir()
    (tmp_path / "12").write_text("no folder")
    assert [one.folder.name for one in files.recordings(tmp_path)] == [str(n) for n in (*range(1, 12), 100)]
    with pytest.raises(files.FormatError, match="no recordings there"):
        files.recordings(several)
    with pytest.raises(files.FormatError, match=r"the recordings 1, 2, 3, 4, 5\. Open one of them"):
        files.open(several / "one" / "xgaze")
    with pytest.raises(files.FormatError, match="of session None, not of a1"):
        files.recordings(several / "one" / "xgaze", session="a1")


def test_all_of_a_session_is_read_as_one_with_its_gaps(several):
    """Each row as its own recording has it, none between them, and the time of which nothing is known named."""
    session = files.whole(several / "one" / "xgaze", several / "storage")
    one, nothing, killed, last = session.recordings
    assert len(one.rows) == 200 and len(nothing.rows) == 0 and 100 < len(killed.rows) < 400 and len(last.rows) == 100
    assert same(np.asarray(session.rows), np.concatenate([one.rows, killed.rows, last.rows]))
    assert session.recording.tolist() == [1] * 200 + [3] * len(killed.rows) + [5] * 100
    assert len(session.trusted) == len(session.promised) == len(session.rows)
    first, second = session.gaps
    assert (first.after, first.before, first.closed) == (1, 3, True)
    assert (second.after, second.before, second.closed) == (3, 5, False)
    assert (second.from_ns, second.until_ns) == (killed.rows.lab_ns[-1], last.rows.lab_ns[0])
    assert second.seconds == (second.until_ns - second.from_ns) / 1e9
    wrong = session.check()
    assert "2: not closed: the recording stopped without its end, before the first row" in wrong
    assert f"3: not closed: the recording stopped without its end, after pulse {len(killed.rows) - 1} of run 1" in wrong
    assert "4: no live.json: its program was stopped before it had begun" in wrong
    assert not [w for w in wrong if w.startswith(("1:", "5:"))]


def test_one_recording_read_as_one_is_itself(ran):
    session = files.whole(ran[0] / "one" / "xgaze", ran[0] / "storage")
    assert session.gaps == [] and session.check() == []
    assert np.shares_memory(session.rows, session.recordings[0].rows), "an hour is not copied for nothing"


def test_recordings_that_do_not_belong_together_are_named(several, tmp_path):
    tmp_path = tmp_path / "xgaze"
    for number, change in ((1, {"session": "a"}), (2, {"session": "b"}), (3, {"session": "a", "number": 7})):
        shutil.copytree(several / "one" / "xgaze" / "1", tmp_path / str(number))
        path = tmp_path / str(number) / "live.json"
        path.write_text(json.dumps(json.loads(path.read_text()) | {"number": number} | change))
    wrong = files.whole(tmp_path).check()
    assert "2: of session b, and recording 1 of a" in wrong and "3: says that it is recording 7" in wrong
    about = json.loads((tmp_path / "2" / "live.json").read_text())
    about["rows"]["columns"].pop()
    (tmp_path / "2" / "live.json").write_text(json.dumps(about))
    with pytest.raises(files.FormatError, match="different columns"):
        files.whole(tmp_path).rows  # noqa: B018


@pytest.mark.parametrize("more, says", [
    (("--storage", "eyes=/nowhere/at/all"), "storage"),
    (("--storage", "eyes"), "NAME=ROOT"),
    (("--storage", "=/tmp"), "name"),
    (("--under", "../out"), "under"),
    (("--under", "/absolute"), "under"),
    (("--under", "session/video"), "may not lie in the session's own folder"),
    (("--video", "some"), "full|condensed"),
])
def test_a_place_that_will_not_do_is_refused(ran, tmp_path, more, says):
    folder = ran[0]
    args = {"--left": f"file:{folder / 'left.ximg'}", "--right": f"file:{folder / 'right.ximg'}",
            "--settings": folder / "settings.toml", "--to": "127.0.0.1:9", "--clock": "stepped",
            "--record": tmp_path / "session" / "xgaze", "--storage": f"eyes={tmp_path}", "--under": "videos/s"}
    args |= {more[0]: more[1]}
    run = subprocess.run([program("xgaze-track"), *(str(x) for pair in args.items() for x in pair)], text=True,
                         capture_output=True, timeout=60)
    assert run.returncode != 0 and says.lower() in run.stderr.lower(), run.stderr
    assert not list(tmp_path.iterdir())


def test_recording_is_all_or_nothing_and_said(ran, tmp_path):
    folder = ran[0]
    base = [program("xgaze-track"), "--left", f"file:{folder / 'left.ximg'}", "--right", f"file:{folder / 'right.ximg'}",
            "--settings", folder / "settings.toml", "--to", "127.0.0.1:9", "--clock", "stepped"]
    run = subprocess.run(base, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0 and "nothing is recorded" in run.stderr
    for part in (["--record", tmp_path / "x"], ["--storage", f"eyes={tmp_path}"], ["--video", "full"]):
        assert subprocess.run([*base, *part], capture_output=True, timeout=60).returncode != 0, part


def test_the_storage_is_named_and_never_located(ran):
    """The files may go to anybody: the root's name, and no folder of this machine."""
    folder, _, _ = ran
    about = json.loads((folder / "one" / "xgaze" / "1" / "live.json").read_text())
    assert about["storage"] == {"root": "eyes", "path": "one/1"}
    for name, raw in contents(folder / "one").items() | contents(folder / "storage").items():
        if not name.endswith((".bin", ".ximg")):
            assert b"/" not in raw.replace(b"0/1", b"").replace(b"one/1", b""), name


def test_without_the_storage_there_are_the_rows(ran, tmp_path):
    folder, _, _ = ran
    session = files.open(folder / "one" / "xgaze" / "1")
    assert len(session.rows) == IMAGES
    assert session.check() == ["video: not looked at, for it was not said where the storage root 'eyes' is"]
    with pytest.raises(files.FormatError, match="say where the storage root 'eyes' is"):
        list(session.video(Eye.LEFT))
    assert session.storage is None
    session = files.open(folder / "one" / "xgaze" / "1", tmp_path)
    assert any("no storage.json" in w for w in session.check())
    with pytest.raises(files.FormatError, match="no storage.json"):
        list(session.video(Eye.LEFT))


def test_what_is_not_such_a_session_is_refused(copied):
    with pytest.raises(files.FormatError, match="live.json"):
        files.open(copied)
    path = copied / "one" / "xgaze" / "1" / "live.json"
    about = json.loads(path.read_text())
    for change in ({"version": 7}, {"version": 1}, {"version": True}, {"version": "2"}, {"version": 2.5}, {"format": "other"}):
        path.write_text(json.dumps(about | change))
        with pytest.raises(files.FormatError, match="not xgaze-files version 2"):
            files.open(copied / "one" / "xgaze" / "1")
    path.write_text(json.dumps(about | {"recording": "another"}))
    with pytest.raises(files.FormatError, match="another session's"):
        list(opened(copied).video(Eye.LEFT))


@pytest.mark.parametrize("how", sessions.OTHER_VERSIONS)
def test_a_recording_of_another_version_is_refused_by_the_reader(ran, tmp_path, how):
    folder = shutil.copytree(ran[0] / "one" / "xgaze", tmp_path / "xgaze")
    shutil.copytree(folder / "1", folder / "2")
    assert len(files.recordings(folder)) == len(files.whole(folder).recordings) == 2
    sessions.of_another_version(folder / "2" / "live.json", how)
    for read in (lambda: files.open(folder / "2"), lambda: files.recordings(folder), lambda: files.whole(folder)):
        with pytest.raises(files.FormatError, match="2: not xgaze-files version 2"):
            read()


def test_a_storage_json_of_another_version_is_refused(copied):
    """`live.json` is of version 2, and what lies beside the video is not: no video is read by it."""
    path = copied / "storage" / "one" / "1" / "storage.json"
    was = path.read_text()
    for how in sessions.OTHER_VERSIONS:
        path.write_text(was)
        sessions.of_another_version(path, how)
        with pytest.raises(files.FormatError, match="storage.json: not xgaze-storage version 2"):
            list(opened(copied).video(Eye.LEFT))
        assert any("not xgaze-storage version 2" in wrong for wrong in opened(copied).check())


@pytest.mark.parametrize("how", sessions.OTHER_VERSIONS)
def test_a_video_description_of_another_version_is_refused_by_the_reader(copied, how):
    """By whoever asks for the video, and by `check`, which says it: also where the video itself is not there, or went to the lab's storage."""
    storage = copied / "storage" / "one" / "1"
    path = storage / "video" / "left-0001.json"
    sessions.of_another_version(path, how)
    says = "left-0001.json: not xgaze-video version 2"
    for read in (lambda: opened(copied).video_files(Eye.LEFT), lambda: list(opened(copied).video(Eye.LEFT))):
        with pytest.raises(files.FormatError, match=says):
            read()
    assert len(list(opened(copied).video(Eye.RIGHT))) > 0, "the other eye's is none of it"
    assert any(says in wrong for wrong in opened(copied).check())
    path.with_suffix(".ximg").unlink()
    assert any(says in wrong for wrong in opened(copied).check()), "its video is not there"
    (storage / "copies.jsonl").write_text(json.dumps({"lab_ns": 1, "event": "checked", "file": "video/left-0001.ximg"}) + "\n")
    assert any(says in wrong for wrong in opened(copied).check()), "it went to the lab's storage"


@pytest.mark.parametrize("text", ["{", "[]", "{}"])
def test_a_damaged_video_description_is_refused_by_the_reader(copied, text):
    (copied / "storage" / "one" / "1" / "video" / "left-0001.json").write_text(text)
    with pytest.raises(files.FormatError, match="left-0001.json: no"):
        opened(copied).video_files(Eye.LEFT)
    assert any("left-0001.json: no" in wrong for wrong in opened(copied).check())


def everything(folder: Path) -> dict[str, bytes | None]:
    return {str(p.relative_to(folder)): p.read_bytes() if p.is_file() else None for p in sorted(folder.rglob("*"))}


#: Where a recording of another version can lie: in both places, or in one of them alone.
WHERE = {"session": ("one/xgaze/1/live.json", None), "storage": ("storage/one/1/storage.json", None), "storage alone": ("storage/one/1/storage.json", "one/xgaze"),
         "session alone": ("one/xgaze/1/live.json", "storage/one")}


@pytest.mark.parametrize("how", sessions.OTHER_VERSIONS)
@pytest.mark.parametrize("where", WHERE)
def test_nothing_is_recorded_beside_another_version(ran, copied, where, how):
    """`xgaze-copy` would refuse the whole session, the new recording with it. By the command line; the console's `open`: `test_control.py`."""
    for given in (*ran[0].glob("*.ximg"), *ran[0].glob("*.toml")):
        shutil.copy(given, copied)
    file, gone = WHERE[where]
    record(copied, "one")  # beside its own version, as ever
    sessions.of_another_version(copied / file, how)  # not the newest: before, that one alone was looked at
    if gone:
        shutil.rmtree(copied / gone)
    was = everything(copied)
    _, said = record(copied, "one", says=1)
    kind = "files" if file.endswith("live.json") else "storage"
    assert f"{copied / file} is x" in said and f"and this program knows xgaze-{kind} version 2 only. Nothing is recorded beside it" in said, said
    assert everything(copied) == was


@pytest.mark.parametrize("how", ["damaged", "a link"])
@pytest.mark.parametrize("where", ["session", "storage"])
def test_nothing_is_recorded_beside_what_does_not_say_its_version(ran, copied, where, how):
    for given in (*ran[0].glob("*.ximg"), *ran[0].glob("*.toml")):
        shutil.copy(given, copied)
    path = copied / WHERE[where][0]
    if how == "damaged":
        path.write_text("{")
    else:
        path.rename(copied / "elsewhere.json")
        path.symlink_to(copied / "elsewhere.json")
    was = everything(copied)
    _, said = record(copied, "one", says=1)
    assert f"{path} " + {"damaged": "is damaged: ", "a link": "could not be read: it is a link"}[how] in said and "Nothing is recorded beside it" in said, said
    assert said.rstrip().endswith("Record in folders that hold no such file" if how == "damaged" else "Make it readable first, or record in folders that hold no such file")
    assert everything(copied) == was


def said_over(session: Path) -> subprocess.CompletedProcess:
    return subprocess.run([program("xgaze-track"), "--session-over", session, "--who", "a tester"], capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("how", sessions.OTHER_VERSIONS)
@pytest.mark.parametrize("file", ["1/live.json", "session_over.json"])
def test_the_sessions_end_is_not_said_beside_another_version(copied, file, how):
    """Before, a `session_over.json` of another version was replaced by one of this."""
    session = copied / "one" / "xgaze"
    assert said_over(session).returncode == 0 and said_over(session).returncode == 0, "said again, it is written again"
    path = session / file
    sessions.of_another_version(path, how)
    was = everything(copied)
    run = said_over(session)
    assert run.returncode == 1 and f"{path} is x" in run.stderr and "Nothing was written there. Say it with the xgaze-track that knows that version" in run.stderr
    assert everything(copied) == was
    path.write_text("{")
    was = everything(copied)
    run = said_over(session)
    assert run.returncode == 1 and f"{path} is damaged: " in run.stderr and "Put that right, and say it again" in run.stderr and everything(copied) == was


def test_the_sessions_end_is_not_said_in_a_folder_of_another_name(copied):
    other = shutil.copytree(copied / "one" / "xgaze", copied / "one" / "xeyes")
    run = said_over(other)
    assert run.returncode == 1 and f"{other}: the session's folder is named xgaze" in run.stderr and not (other / "session_over.json").exists()
    assert said_over(f"{copied / 'one' / 'xgaze'}/").returncode == 0, "a / at the end is the same folder"


def test_a_folder_not_named_xgaze_is_refused(ran, copied, monkeypatch):
    """By whoever reads it, and by the program that would record there (the design, §6). The console's `open`: `test_control.py`."""
    good = copied / "one" / "xgaze"
    other = shutil.copytree(good, copied / "one" / "xeyes")
    for read in (lambda: files.open(other / "1"), lambda: files.recordings(other), lambda: files.whole(other), lambda: files.done(other),
                 lambda: files.recordings_json(other)):
        with pytest.raises(files.FormatError, match="xeyes: not named xgaze, so it is no session's folder"):
            read()
    monkeypatch.chdir(good)  # and where the name is not in what was given
    assert files.open("1").number == 1 and len(files.recordings(".")) == 1 and files.done(".") is None
    monkeypatch.chdir(other)
    with pytest.raises(files.FormatError, match="not named xgaze"):
        files.open("1")
    for given in (*ran[0].glob("*.ximg"), *ran[0].glob("*.toml")):
        shutil.copy(given, copied)
    for name in ("xeyes", "XGAZE", "xgaze-2", "xgaze/1"):
        run = subprocess.run([program("xgaze-track"), "--left", f"file:{copied / 'left.ximg'}", "--right", f"file:{copied / 'right.ximg'}", "--settings",
                              copied / "settings.toml", "--to", "127.0.0.1:9", "--clock", "stepped", "--record", copied / "new" / name, "--storage",
                              f"eyes={copied / 'storage'}", "--under", "new"], capture_output=True, text=True, timeout=60)
        assert run.returncode != 0 and "the session's folder is named xgaze" in run.stderr, run.stderr
        assert not (copied / "new").exists() and not (copied / "storage" / "new").exists()
    record(copied, "new", "--record", f"{copied / 'new' / 'xgaze'}/")  # a / at the end is the same folder
    assert opened(copied, "new").check() == []


# Whether the two eyes stand on one trigger ------------------------------------------------------------------------


def with_lines(session, *lines, killed=False, keep=True, doubt=None, **about) -> files.Session:
    """That recording with these lines after its own (`keep`: with its own `eyes_compared`), the sums taken again. Bytes go in as they are.

    **Its rows are as an eye box would have marked them:** every image is proven, unless `doubt(rows, eye)` gives other marks. `about`: of `live.json`."""
    rows = np.array(session.rows)
    for eye in ("left", "right"):
        marks = doubt(rows, eye) if doubt else 0
        rows[f"{eye}_in_doubt"] = np.where(rows[f"{eye}_came"] == 1, marks, 254)
    own = [line for line in (session.folder / "events.jsonl").read_bytes().splitlines(True) if keep or b"eyes_compared" not in line]
    data = b"".join([*own, *(line if isinstance(line, bytes) else (json.dumps(line) + "\n").encode() for line in lines)])
    return changed(session.folder.parents[2], {"pulse_from": "box"} | about | ({"closed": None} if killed else {}), data, rows.tobytes())


def changed_events(session, data) -> files.Session:
    """The same of a killed recording, which has no sums."""
    (session.folder / "events.jsonl").write_bytes(data)
    return opened(session.folder.parents[2])


def triggers_of(session, pairs, period=MS) -> list[tuple[int, int]]:
    """Which trigger each image of a pair is of, by its own camera's clock: the truth, which no line says. (`triggered`'s cameras start at 1 ns.)"""
    rows = session.rows
    return [(int(rows.left_camera_ns[left] // period), int(rows.right_camera_ns[right] // period)) for left, right in pairs]


@pytest.fixture(scope="module")
def two_counts(tmp_path_factory):
    """Pulses 100 to 399, and the count over again from 5 to 304, where no image of the left eye came at 50. Nobody changes it."""
    folder = tmp_path_factory.mktemp("counts")
    Fed(folder).pulses(range(100, 400)).say("run 2").pulses(range(5, 305), lambda p: "d g" if p == 50 else "g g").end()
    return folder


@pytest.fixture
def counts(two_counts, tmp_path):
    shutil.copytree(two_counts / "one", tmp_path / "one")
    shutil.copytree(two_counts / "storage", tmp_path / "storage")
    return opened(tmp_path)


def test_the_recorder_says_not_known_where_each_count_begins(counts):
    said = [e for e in counts.events if e["event"] == "eyes_compared"]
    assert [(e["restarts"], e["first"], e["state"]) for e in said] == [(0, 100, "not known"), (1, 5, "not known")]
    assert all(e.keys() == compared(0).keys() for e in said)
    assert counts.eyes(1, 20).state == "not known" and "nothing here can prove" in counts.eyes(1, 20).why
    assert list(counts.pairs()) == [] and counts.check() == []


def test_the_last_line_with_the_greatest_first_holds(counts):
    """Not the last line of the file, nor the first with that `first`; and of its own count alone."""
    session = with_lines(counts, together(200), apart(300, "left", 2), compared(250), apart(200, "right", 1), together(5, restarts=1), compared(150),
                         judged("right", 200, 249, "wrong", 1), judged("left", 300, 399, "wrong", 2))
    assert [session.eyes(0, p).state for p in (99, 100, 149, 150, 199)] == ["not known"] * 5
    assert [(e.state, e.behind, e.triggers, e.by, e.first) for e in (session.eyes(0, 200), session.eyes(0, 249))] == [("apart", "right", 1, "box", 200)] * 2
    assert (session.eyes(0, 250).state, session.eyes(0, 299).state) == ("not known", "not known")
    assert [(e.behind, e.triggers) for e in (session.eyes(0, 300), session.eyes(0, 399))] == [("left", 2)] * 2
    assert (session.eyes(1, 4).state, session.eyes(1, 5).state, session.eyes(1, 300).state) == ("not known", "together", "together")
    assert session.check() == []
    # And the pairs are by the same lines: none reaches out of its stretch, and none out of its count.
    rows, pairs = session.rows, list(session.pairs())
    pulses = [(int(rows.restarts[left]), int(rows.pulse[left]), int(rows.pulse[right])) for left, right in pairs]
    assert all(rows.restarts[left] == rows.restarts[right] for left, right in pairs)
    assert pulses == [*((0, p + 1, p) for p in range(200, 249)), *((0, p, p + 2) for p in range(300, 398)), *((1, p, p) for p in range(5, 305) if p != 50)]


def test_no_line_is_not_known(counts):
    session = with_lines(counts, keep=False)
    assert not [e for e in session.events if e["event"] == "eyes_compared"]
    assert session.eyes(0, 200) == session.eyes(1, 20) == session.eyes(7, 0) == files.Compared("not known")
    assert list(session.pairs()) == [] and session.check() == []


@pytest.mark.parametrize("triggers", [1, 3])
@pytest.mark.parametrize("behind, eye, other", [("left", Eye.LEFT, Eye.RIGHT), ("right", Eye.RIGHT, Eye.LEFT)])
def test_pairs_are_shifted_when_apart(tmp_path, behind, eye, other, triggers):
    """One camera misses its first triggers, so its first image, of trigger 1 or 3, is in the other's row 0. Its clock says of each image which trigger
    it is. Each misses more later on: those have no pair, and every other trigger that both saw has one."""
    missed = {eye: {*range(triggers), 120, 201}, other: {150, 200}}
    session = triggered(tmp_path, missed=missed, triggers=400)
    assert list(session.pairs()) == [], "what the program itself wrote proves nothing"
    session = with_lines(session, apart(0, behind, triggers), judged(behind, 0, 399, "wrong", triggers))
    both = [t for t in range(400) if t not in missed[eye] and t not in missed[other]]
    pairs = list(session.pairs())
    assert triggers_of(session, pairs) == [(t, t) for t in both]
    assert all(type(row) is int for pair in pairs for row in pair)
    assert {left - right for left, right in pairs} == {-triggers if behind == "left" else triggers}


def test_pairs_are_row_by_row_when_together(tmp_path):
    missed = {Eye.LEFT: {120}, Eye.RIGHT: {150, 151}}
    session = with_lines(triggered(tmp_path, missed=missed, triggers=400), together(40))
    pairs = list(session.pairs())
    assert triggers_of(session, pairs) == [(t, t) for t in range(40, 400) if t not in (120, 150, 151)]
    assert all(left == right for left, right in pairs)


@pytest.mark.parametrize("behind, triggers", [(None, None), (None, 0), ("right", 1), ("left", 3)])
def test_no_pairs_when_not_known(counts, behind, triggers):
    """**Not even with a hint:** arrivals cannot tell a missed trigger from a slower camera. It is given, and nothing goes by it."""
    session = with_lines(counts, *(compared(first, restarts=n, suspected_behind=behind, suspected_triggers=triggers) for n, first in ((0, 100), (1, 5))))
    assert list(session.pairs()) == [] and session.check() == []
    said = session.eyes(0, 300)
    assert (said.state, said.behind, said.triggers, said.by) == ("not known", None, None, None)
    assert (said.suspected_behind, said.suspected_triggers) == (behind, triggers)


#: Each line that cannot be, and what is said of it: the design's §6, two rows of its table.
UNKNOWN = {
    "state": (compared(200, "perhaps"), 'state "perhaps" is not known here'),
    "no state": (compared(200, None), "state null is not known here"),
    "behind": (apart(200, "both", 1), 'behind "both" is not known here'),
    "by": (together(200) | {"by": "arrivals"}, 'by "arrivals" is not known here'),
}
CONTRADICTS = {
    "apart without behind": (apart(200, None, 1), "apart, and behind is null"),
    "apart by 0": (apart(200, "left", 0), "apart, and triggers is 0"),
    "apart by less": (apart(200, "left", -1), "apart, and triggers is -1"),
    "apart by nothing": (apart(200, "left", None), "apart, and triggers is null"),
    "apart by a part": (apart(200, "left", 1.5), "apart, and triggers is 1.5"),
    "apart by true": (apart(200, "left", True), "apart, and triggers is true"),
    "together by 1": (together(200) | {"triggers": 1}, "together, and triggers is 1"),
    "together by nothing": (together(200) | {"triggers": None}, "together, and triggers is null"),
    "together by 0.0": (together(200) | {"triggers": 0.0}, "together, and triggers is 0.0"),
    "together and behind": (together(200) | {"behind": "left"}, 'together, and behind is "left"'),
    "apart without by": (apart(200, "left", 1) | {"by": None}, "apart, and by is null"),
    "together without by": (together(200) | {"by": None}, "together, and by is null"),
    "together with a hint": (together(200, suspected_triggers=0), "together, and suspected_triggers is 0"),
    "apart with a hint": (apart(200, "left", 1, suspected_behind="left"), 'apart, and suspected_behind is "left"'),
    "not known and behind": (compared(200, behind="left"), 'not known, and behind is "left"'),
    "not known and triggers": (compared(200, triggers=0), "not known, and triggers is 0"),
    "not known and by": (compared(200, by="box"), 'not known, and by is "box"'),
    "no first": (together(200) | {"first": None}, "first is null"), "first 200.0": (together(200) | {"first": 200.0}, "first is 200.0"),
}


def the_count_is_refused(counts, line, says):
    """Only the count that the line is about, wherever the line holds; and the file and the line are named."""
    session = with_lines(counts, together(100), line, together(300), together(5, restarts=1))
    at = 1 + session.events.index(line)
    wanted = f"events.jsonl, line {at}: eyes_compared cannot be read: {says}. Count 0 is refused"
    assert session.check() == [wanted]
    for pulse in (100, 250, 399):
        with pytest.raises(files.FormatError) as refused:
            session.eyes(0, pulse)
        assert str(refused.value) == f"{session.folder}: {wanted}"
    assert session.eyes(1, 20).state == "together"
    assert {int(session.rows.restarts[left]) for left, _ in session.pairs()} == {1}


@pytest.mark.parametrize("what", UNKNOWN)
def test_a_line_with_an_unknown_state_behind_or_by_refuses_the_count(counts, what):
    the_count_is_refused(counts, *UNKNOWN[what])


@pytest.mark.parametrize("what", CONTRADICTS)
def test_a_line_that_contradicts_itself_refuses_the_count(counts, what):
    the_count_is_refused(counts, *CONTRADICTS[what])


@pytest.mark.parametrize("line, says", [
    (together(5, restarts=2), "it is about count 2, which the recording does not have"), (together(5, restarts=-1), "it is about count -1, which the recording does not have"),
    (together(5) | {"restarts": None}, "it does not say which count it is about: restarts is null"),
    (together(99), "first is 99, before count 0's first row, 100"), (compared(4, restarts=1), "first is 4, before count 1's first row, 5")])
def test_a_line_of_no_count_or_from_before_its_first_row_refuses_the_recording(counts, line, says):
    session = with_lines(counts, together(100), together(5, restarts=1), line)
    wanted = f"events.jsonl, line {len(session.events)}: eyes_compared cannot be read: {says}. The recording is refused"
    assert session.check() == [wanted]
    for ask in (lambda: session.eyes(0, 200), lambda: session.eyes(1, 200), lambda: list(session.pairs())):
        with pytest.raises(files.FormatError) as refused:
            ask()
        assert str(refused.value) == f"{session.folder}: {wanted}"


def test_rows_not_known_or_apart_are_not_refused(counts):
    """The design's §6 again: each eye is good by itself."""
    session = with_lines(counts, apart(100, "left", 3), judged("left", 100, 399, "wrong", 3), compared(5, restarts=1))
    assert session.check() == [] and session.eyes(0, 100).state == "apart" and session.eyes(1, 5).state == "not known"
    assert len(session.rows) == 600


def upto(name: str, line=None) -> bytes:
    """A line that says from pulse 250 on otherwise than before, as far as that key."""
    text = json.dumps(line or apart(250, "right", 1)).encode()
    return text[:text.index(f', "{name}"'.encode())]


#: What is left of the last line of a killed recording, and which of these pulses keep their answer: 200 and 300 of count 0, and 20 of count 1.
CUT = {
    "all that counts": (upto("behind") + b",", {(0, 200), (1, 20)}), "first may go on": (upto("state"), {(1, 20)}), "no first": (upto("first") + b",", {(1, 20)}),
    "restarts may go on": (upto("first"), set()), "no count": (upto("restarts") + b",", set()), "no name": (upto("event"), set()),
    "another event": (b'{"lab_ns": 1, "run": 1, "pulse": 9, "event": "lab_clock", "sta', {(0, 200), (0, 300), (1, 20)}),
    "events lost": (b'{"lab_ns": 1, "run": 1, "pulse": 9, "event": "notes_lost", "cou', set()),
    "an event nobody knows": (b'{"lab_ns": 1, "run": 1, "pulse": 9, "event": "lab_clocc", "sta', set()),
    "a count below 0": (upto("behind", apart(250, "right", 1, restarts=-1)) + b",", set()),
}


def answers(session) -> set[tuple[int, int]]:
    """Of those three, which are still said to be together, and paired; the others are said to be so for a line that cannot be read."""
    asked = {(0, 200), (0, 300), (1, 20)}
    known = {one for one in asked if session.eyes(*one).state == "together"}
    assert all(re.search(r"events\.jsonl, line \d+, cannot be read", session.eyes(*one).why) for one in asked - known)
    rows = session.rows
    paired = {(int(rows.restarts[left]), int(rows.pulse[left])) for left, _ in session.pairs()}
    assert asked & paired == known
    return known


@pytest.mark.parametrize("what", CUT)
def test_what_a_cut_last_line_may_have_said_is_not_known(counts, what):
    """It may have said that what was proven no longer holds. Rows that it may be about are not known, and those that it cannot be about stay."""
    line, known = CUT[what]
    session = with_lines(counts, together(100), together(5, restarts=1), line, killed=True)
    assert answers(session) == known and not any("refused" in said for said in session.check())


@pytest.mark.parametrize("killed", [True, False])
@pytest.mark.parametrize("line", [*(line for line, _ in CUT.values()), b"[1]", b'{"lab_ns": 1}', b'{"event": 7}', b"\xff\xfe", b""])
def test_any_other_line_that_cannot_be_read_leaves_nothing_proven(counts, line, killed):
    """**Whatever can be read of it:** a damaged line break makes one line of two, and the front one's name says nothing of the other."""
    session = with_lines(counts, together(100), line + b"\n", together(5, restarts=1), killed=killed)
    assert answers(session) == set()


@pytest.mark.parametrize("line", [json.dumps(together(100)).encode() + b" " + upto("first", compared(250)), b"[1]", b'{"lab_ns": 1}'])
def test_a_last_line_that_is_whole_was_not_cut(counts, line):
    """An object with something behind it is two lines, and one that is no event was not written so."""
    assert answers(with_lines(counts, together(100), together(5, restarts=1), line, killed=True)) == set()


def fronts() -> list[bytes]:
    """What a killed program can leave of a line: each front of one with every kind of value, a letter of two bytes and an escape in it."""
    line = {"lab_ns": 1, "run": 1, "pulse": 9, "event": "lab_clock", "on": True, "no": False, "none": None, "at": -12.5e-7, "within": [1, {"a": [], "b": {}}],
            "why": 'a "word" \\ and\n\x01 the first \u00b5m', "last": 0}
    whole = [json.dumps(line).encode(), json.dumps(line, separators=(",", ":"), ensure_ascii=False).encode()]
    return [text[:end] for text in whole for end in range(text.index(b"lab_clock") + 11, len(text))]


def test_a_front_that_a_kill_leaves_costs_nothing(counts):
    """At whichever byte the line of another event ends, inside a number, a word, an escape or a letter."""
    assert len(fronts()) > 250 and all(files._is_front(front) for front in fronts())
    assert not files._is_front(b'{"lab_ns": 1}') and not files._is_front(b'[1, '), "whole, and no object"
    as_it_was = {name: (counts.folder / name).read_bytes() for name in ("live.json", "events.jsonl")}
    for front in fronts()[::60]:
        for name, data in as_it_was.items():
            (counts.folder / name).write_bytes(data)
        assert answers(with_lines(counts, together(100), together(5, restarts=1), front, killed=True)) == {(0, 200), (0, 300), (1, 20)}, front


FRONT = b'{"lab_ns": 1, "run": 1, "pulse": 9, "event": "lab_clock", "state": "unk'
REST = json.dumps(judged("right", 250, 399, "not known")).encode()


@pytest.mark.parametrize("line", [
    FRONT + b"\0" * 400, FRONT[:-12] + b"\0", FRONT + b"\t", FRONT + b'",\t"a": 1', FRONT + b"\xff", FRONT + b"\xc3\x28", FRONT + REST[40:],
    FRONT[:-4] + b"unknown", FRONT + b'"} x', FRONT + b'",, ', FRONT + b'"]', FRONT + b'", "a": 01', FRONT + b'", "a": nil',
    FRONT + b'", "a": N', FRONT + b'", "a": NaN', FRONT + b"\\x", FRONT + b'", \xc2',
    FRONT + b'", "off": nu', FRONT + b'", "suspected_triggers": null, "w', upto("behind") + b",\0\0", upto("last", judged("left", 100, 200)) + b"\0"])
def test_a_last_line_that_is_no_front_of_one_leaves_nothing_proven(counts, line):
    """After a power cut the end of a file can be zeros, or two lines are one: a line that took an answer back may be under it, whatever the front says."""
    assert answers(with_lines(counts, together(100), together(5, restarts=1), line, killed=True)) == set()


@pytest.mark.parametrize("ended", [b"", b"\n"])
@pytest.mark.parametrize("line", [
    FRONT + REST[REST.index(b"pulses_judged"):], FRONT + REST[REST.index(b"right"):], FRONT + (rest := json.dumps(compared(250)).encode())[rest.index(b"eyes_"):],
    upto("behind", together(250))[:-6] + REST[REST.index(b"right"):], b'{"event": "pulses_judged", "x": "' + rest[rest.index(b"eyes_"):]])
def test_two_lines_run_together_are_known_by_a_key_that_is_not_theirs(counts, line, ended):
    """They make one whole object, and only a key of the line underneath tells of it: `off` or `suspected_triggers`, which no other event has."""
    json.loads(line)
    session = with_lines(counts, together(100), together(5, restarts=1), line + ended, killed=True, revision=files.REVISION + 1)
    assert answers(session) == set() and any("two lines in one" in what for what in session.check())


def test_no_other_event_has_a_key_that_tells_of_two_lines_in_one():
    keys = {name: set(names_in(fields)) for names, fields, _ in rows_in_the_document("### `events.jsonl`", "`event`") for name in names_in(names)}
    assert files._OWN_KEYS == {"off": "pulses_judged", "suspected_triggers": "eyes_compared"}
    assert "suspected_triggers" in keys["eyes_compared"]
    for name, has in keys.items():
        assert has & files._OWN_KEYS.keys() <= {key for key, its in files._OWN_KEYS.items() if its == name}, name


NEAR = [name.replace(old, new) for name, old, new in (
    ("eyes_compared", "s_", "z_"), ("eyes_compared", "eyes", "Eyes"), ("pulses_judged", "judged", "judgeb"), ("notes_lost", "lost", "losu"),
    ("notes_lost", "ot", "\\t"), ("eyes_compared", "are", "\\re"))]


@pytest.mark.parametrize("cut", [False, True])
@pytest.mark.parametrize("name", NEAR)
def test_a_name_one_byte_from_one_that_counts_is_damaged_at_any_revision(counts, name, cut):
    """The last two: a byte that became a backslash makes an escape of the letter behind it."""
    line = b'{"lab_ns": 1, "run": 1, "pulse": 250, "event": "%s", "restarts": 0' % name.encode()
    session = with_lines(counts, together(100), together(5, restarts=1), line if cut else line + b"}\n", killed=True, revision=files.REVISION + 1)
    assert answers(session) == set()
    if not cut:
        assert any("one byte from" in what for what in session.check())


@pytest.mark.parametrize("name", ["measurements_low", "video_unfinished"])
def test_what_is_said_of_the_drives_costs_no_proof_in_a_killed_recording(counts, name):
    """`video_unfinished` is written just before `live.json` is closed, so it can well be the last line of a killed one, whole or cut. Cut inside its
    name, nobody can tell whose line it was."""
    line = json.dumps({"lab_ns": 1, "run": 1, "pulse": 399, "event": name, "why": "a tester"}).encode()
    named, inside = line.index(b"why") + 8, line.index(name.encode()) + 5
    as_it_was = {file: (counts.folder / file).read_bytes() for file in ("live.json", "events.jsonl")}
    for text, proven in ((line + b"\n", True), (line[:named], True), (line[:inside], False)):
        for file, data in as_it_was.items():
            (counts.folder / file).write_bytes(data)
        session = with_lines(counts, together(100), together(5, restarts=1), text, killed=True)
        assert (answers(session) == {(0, 200), (0, 300), (1, 20)}) == proven, text
        assert proven or answers(session) == set()


@pytest.mark.parametrize("name", ["eyes_compare", "eyes_compared_too", "pulses_judging", "notes_kept", "lab_clocc"])
def test_another_name_of_a_higher_revision_is_an_addition(counts, name):
    session = with_lines(counts, together(100), {"event": name}, killed=True, revision=files.REVISION + 1)
    assert paired(session) == [*range(100, 400)]


@pytest.mark.parametrize("killed", [False, True])
@pytest.mark.parametrize("revision", [None, "1", 1.0, True, 0, []])
def test_a_revision_that_is_no_whole_number_refuses_every_pair(counts, revision, killed):
    """Nobody can say then which events the recording may have. Its rows are good all the same."""
    session = with_lines(counts, together(100), killed=killed, revision=revision)
    wanted = f"live.json: revision is {json.dumps(revision)}, and it is a whole number from 1 on. No two eyes are paired"
    assert wanted in session.check() and len(session.rows) == 600
    for ask in (lambda: session.eyes(0, 200), lambda: list(session.pairs())):
        with pytest.raises(files.FormatError) as refused:
            ask()
        assert str(refused.value) == f"{session.folder}: {wanted}"


def test_a_recording_that_was_closed_has_no_cut_line(counts):
    """Its last line was written whole, so what is left of it is damage, whatever its name says and though the sum fits."""
    assert answers(with_lines(counts, together(100), together(5, restarts=1), CUT["another event"][0])) == set()


def test_a_cut_line_wins_over_an_earlier_one_from_the_same_pulse(counts):
    session = with_lines(counts, together(100), together(250), upto("behind") + b",", killed=True)
    assert (session.eyes(0, 249).state, session.eyes(0, 250).state) == ("together", "not known")
    assert [left for left, _ in session.pairs()] == [*range(150)]


# The second proof ---------------------------------------------------------------------------------------------------


def paired(session, count=0) -> list[int]:
    """The pulses of the rows whose left image has a partner."""
    rows = session.rows
    return [int(rows.pulse[left]) for left, _ in session.pairs() if rows.restarts[left] == count]


def in_doubt_from(pulse, mark=1, eyes=("right",)):
    return lambda rows, eye: np.where((rows["pulse"] >= pulse) & (eye in eyes), mark, 0)


@pytest.mark.parametrize("mark", [1, 40, 252, 253, 255])
@pytest.mark.parametrize("eyes", [("left",), ("right",), ("left", "right")])
def test_an_image_in_doubt_has_no_pair_whatever_the_line_says(counts, mark, eyes):
    session = with_lines(counts, together(100), doubt=in_doubt_from(250, mark, eyes))
    assert paired(session) == [*range(100, 250)] and session.check() == []
    assert session.eyes(0, 300).state == "together", "`eyes` says what the line says"


@pytest.mark.parametrize("line, pulses", [
    (judged("right", 300, 349), [*range(100, 250), *range(300, 350)]), (judged("right", 0, 2**70), [*range(100, 400)]),
    (judged("left", 300, 349), [*range(100, 250)]), (judged("right", 300, 349, restarts=1), [*range(100, 250)]),
    (judged("right", 300, 349, "not known"), [*range(100, 250)]),
    # The later doubt takes back what the row itself said.
    (judged("right", 120, 149, "not known"), [*range(100, 120), *range(150, 250)]), (judged("right", -5, 100, "not known"), [*range(101, 250)])])
def test_a_line_settles_the_rows_it_covers(counts, line, pulses):
    """Its first and its last with it; of its own eye and count alone."""
    session = with_lines(counts, together(100), line, doubt=in_doubt_from(250))
    assert paired(session) == pulses and session.check() == []


def test_a_key_that_is_missing_is_as_one_that_is_null(counts):
    lines = [together(100), judged("right", 250, 399)]
    session = with_lines(counts, *({key: value for key, value in line.items() if value is not None} for line in lines), doubt=in_doubt_from(250))
    assert paired(session) == [*range(100, 400)] and session.check() == []


def test_the_last_line_for_a_row_holds(counts):
    lines = [judged("right", 250, 399), judged("right", 300, 349, "not known"), judged("right", 340, 344)]
    assert paired(with_lines(counts, together(100), *lines, doubt=in_doubt_from(250))) == [*range(100, 300), *range(340, 345), *range(350, 400)]
    assert paired(with_lines(counts, together(100), *lines[::-1], doubt=in_doubt_from(250))) == [*range(100, 400)]


def test_where_a_camera_says_the_pulse_only_a_line_proves_it(counts):
    """An `in_doubt` of 0 cannot be right there, and `check` says so. A line settles its own rows and no more: so a barcode can prove a stretch (XY-151)."""
    for pulse_from in (None, "camera"):
        session = with_lines(counts, together(100), judged("left", 150, 199), judged("right", 180, 220), pulse_from=pulse_from)
        assert paired(session) == [*range(180, 200)]
    assert any("nothing here could check it" in what for what in session.check())


def test_the_example_of_the_design(tmp_path):
    """Its §22: the right camera missed trigger 1000, so its rows from there on are off by 1, until it was started again at 1011."""
    fed = Fed(tmp_path).pulses(range(990, 1021)).end()
    lines = [together(990), apart(1000, "right", 1), together(1011), judged("right", 1000, 1009, "wrong", 1), judged("right", 1010, 1010, "not known")]
    session = with_lines(fed, *lines, doubt=in_doubt_from(1000, 255))
    pulse = session.rows.pulse
    pairs = [(int(pulse[left]), int(pulse[right])) for left, right in session.pairs()]
    # The rows from 1011 on are marked in doubt here, and no line settles them.
    assert pairs == [*((p, p) for p in range(990, 1000)), *((p + 1, p) for p in range(1000, 1010))] and session.check() == []


@pytest.mark.parametrize("lines, count, first", [
    ([apart(100, "right", 1)], 299, (1, 0)), ([apart(100, "right", 1), judged("right", 100, 399, "wrong", 2)], 299, (1, 0)),
    ([apart(100, "right", 1), judged("left", 100, 399, "wrong", 1)], 299, (1, 0)), ([together(100), judged("left", 150, 159, "wrong", -1)], 10, (50, 50))])
def test_where_the_two_proofs_disagree_there_is_no_pair_and_it_is_said(counts, lines, count, first):
    session = with_lines(counts, *lines, together(5, restarts=1))
    assert session.check() == [f"events.jsonl: eyes_compared and what is proven of each image contradict each other, in {count} pairs, "
                               f"first of rows {first[0]} (left) and {first[1]} (right). None of them is a pair"]
    assert len(paired(session)) == (290 if count == 10 else 0) and not {*range(150, 160)} & {*paired(session)}
    assert len(paired(session, 1)) == 299


def test_the_two_proofs_agree_where_both_eyes_are_wrong(counts):
    """By 3 and by 1: the left eye is behind by 2, and the pair is of rows p + 2 and p."""
    session = with_lines(counts, apart(100, "left", 2), judged("left", 100, 399, "wrong", 3), judged("right", 100, 399, "wrong", 1))
    assert paired(session) == [*range(100, 398)] and session.check() == []


@pytest.mark.parametrize("line, says", [
    (judged("both", 100, 200), 'eye "both" is not known here'), (judged("left", 100, 200, "perhaps"), 'state "perhaps" is not known here'),
    (judged("left", 100, 200, None), "state null is not known here"), (judged("left", None, 200), "first is null"), (judged("left", 100, 200.0), "last is 200.0"),
    (judged("left", 200, 199), "last is 199, before first, 200"), (judged("left", 100, 200, "wrong"), "wrong, and off is null"),
    (judged("left", 100, 200, "wrong", 0), "wrong, and off is 0"), (judged("left", 100, 200, "wrong", True), "wrong, and off is true"),
    (judged("left", 100, 200, "wrong", 1.0), "wrong, and off is 1.0"), (judged("left", 100, 200, "wrong", -(2**32)), "wrong, and off is -4294967296"),
    (judged("left", 100, 200, off=0), "right, and off is 0"), (judged("left", 100, 200, "not known", 1), "not known, and off is 1")])
def test_a_line_that_judges_as_none_can_leaves_its_count_unproved(counts, line, says):
    session = with_lines(counts, together(100), line, together(5, restarts=1))
    at = 1 + session.events.index(line)
    assert session.check() == [f"events.jsonl, line {at}: pulses_judged cannot be read: {says}. No image of count 0 is proven"]
    assert paired(session) == [] and len(paired(session, 1)) == 299 and session.eyes(0, 200).state == "together"


@pytest.mark.parametrize("restarts, says", [
    (2, "it is about count 2, which the recording does not have"), (None, "it does not say which count it is about: restarts is null"),
    (0.0, "it does not say which count it is about: restarts is 0.0")])
def test_a_line_that_judges_no_count_leaves_the_recording_unproved(counts, restarts, says):
    session = with_lines(counts, together(100), judged("left", 100, 200) | {"restarts": restarts})
    assert session.check() == [f"events.jsonl, line {len(session.events)}: pulses_judged cannot be read: {says}. No image of the recording is proven"]
    assert paired(session) == [] and session.eyes(0, 200).state == "together"


@pytest.mark.parametrize("key, counts_left", [("first", {1}), ("state", {1}), ("restarts", set())])
def test_a_cut_line_that_judges_leaves_its_count_unproved(counts, key, counts_left):
    line = upto(key, judged("left", 100, 200, "not known")) + b","
    session = with_lines(counts, together(100), together(5, restarts=1), line, killed=True)
    assert {count for count in (0, 1) if paired(session, count)} == counts_left and session.eyes(0, 200).state == "together"


# A line that is lost ------------------------------------------------------------------------------------------------


def damaged(line: dict, old: str, new: str) -> bytes:
    text = json.dumps(line)
    assert text.count(old) == 1
    return text.replace(old, new).encode() + b"\n"


CLOCK = json.dumps({"lab_ns": 1, "run": 1, "pulse": 249, "event": "lab_clock", "state": "unknown"}).encode()
TAKEN_BACK = compared(250)
#: What became of the line that took the answer back, and whether a reader can see that of a killed recording.
LOST = {
    "whole": ([TAKEN_BACK], True), "the line break before it": ([CLOCK + b"\x0b" + damaged(TAKEN_BACK, "hand", "hand")], True),
    "its event's name": ([damaged(TAKEN_BACK, "eyes_compared", "eyes_compbred")], True), "the key event": ([damaged(TAKEN_BACK, '"event"', '"evenp"')], True),
    "its first": ([damaged(TAKEN_BACK, '"first": 250', '"first": 950')], False), "never written": ([], False),
    "said to be lost": ([{"lab_ns": 1, "run": 1, "pulse": 260, "event": "notes_lost", "count": 1}], True),
}


@pytest.mark.parametrize("killed", [True, False])
@pytest.mark.parametrize("what", LOST)
def test_an_answer_that_was_taken_back_pairs_no_image_in_doubt(counts, what, killed):
    """**Whatever became of the line that took it back**: from there on the rows say themselves that they are in doubt."""
    lines, seen = LOST[what]
    session = with_lines(counts, together(100), together(5, restarts=1), *lines, killed=killed, doubt=in_doubt_from(250))
    whole = what == "whole"
    # In a closed recording a name that is not known is an addition: the sum says that nothing is damaged.
    dark = seen and not whole and (killed or what != "its event's name")
    assert paired(session) == ([] if dark else [*range(100, 250)])
    assert session.eyes(0, 200).state == ("not known" if dark else "together") and bool(session.eyes(0, 200).why) and whole == (session.eyes(0, 300).first == 250)


@pytest.mark.parametrize("closed, why", [
    ({"notes_lost": 1}, "events were lost while recording"), ({"notes_lost": None}, "events were lost while recording"), ({"notes_lost": False}, "events were lost"),
    ({"events.jsonl": {"bytes": 7, "crc32": "0x00000000"}}, "events.jsonl is not as it was written")])
def test_nothing_is_proven_where_events_are_missing(counts, closed, why):
    session = with_lines(counts, together(100), together(5, restarts=1))
    assert len(paired(session)) == 300 and len(paired(session, 1)) == 299
    session = changed(counts.folder.parents[2], {"closed": session.about["closed"] | closed})
    assert list(session.pairs()) == [] and session.eyes(1, 20).state == "not known" and why in session.eyes(1, 20).why
    assert session.check()


def test_a_file_cut_at_a_lines_end_or_with_one_digit_changed_does_not_match_its_sum(counts):
    session = with_lines(counts, together(100), compared(250))
    path = session.folder / "events.jsonl"
    whole = path.read_bytes()
    path.write_bytes(whole.replace(b'"first": 250', b'"first": 950'))
    assert path.read_bytes() != whole and list(opened(counts.folder.parents[2]).pairs()) == []
    path.write_bytes(whole)
    assert paired(opened(counts.folder.parents[2])) == [*range(100, 250)]
    path.write_bytes(b"".join(path.read_bytes().splitlines(True)[:-1]))
    assert list(opened(counts.folder.parents[2]).pairs()) == []


def test_what_was_lost_after_the_last_line_is_said(counts):
    session = with_lines(counts)
    folder, closed = counts.folder.parents[2], session.about["closed"]
    assert closed["notes_lost"] == 0
    assert changed(folder, {"closed": closed | {"notes_lost": 3}}).check() == ["lost while recording: 3 events or settings' changes"]
    del closed["notes_lost"]
    assert changed(folder, {"closed": closed}).check() == ["live.json: closed does not say how many events were lost (notes_lost)"]


def test_a_name_nobody_knows_is_damaged_only_where_nothing_else_can_say(counts):
    """An event that a later revision adds is passed over; in a killed recording of a revision known here it is a line with a byte damaged."""
    line = {"lab_ns": 1, "run": 1, "pulse": 9, "event": "nobody_knows_this"}
    said, described = "no program of revision 1 writes an event", (counts.folder / "live.json").read_text()
    for killed, revision, damaged_one in ((False, files.REVISION, False), (True, files.REVISION, True), (True, files.REVISION + 1, False)):
        (counts.folder / "live.json").write_text(described)
        session = with_lines(counts, together(100), line, killed=killed, revision=revision)
        assert (paired(session) == []) == damaged_one == any(said in what for what in session.check()), (killed, revision)
        assert line in session.events


def test_the_reader_knows_every_event_of_the_page_and_the_programs():
    """One that is added needs its name in `files.EVENTS`, or a killed recording with it proves nothing. `pulses_judged` waits for Task 32 of the plan."""
    listed = {name for names, _, _ in rows_in_the_document("### `events.jsonl`", "`event`") for name in names_in(names)}
    assert files.EVENTS == events_in_the_source().keys() | {"pulses_judged"} == listed | {"pulses_judged"}
    header = (ROOT / "include" / "xgaze" / "record.hpp").read_text(encoding="utf-8")
    assert files.REVISION == int(re.search(r"kFilesRevision = (\d+);", header)[1])


def test_a_killed_recording_has_its_lines_up_to_then(counts):
    """Its rows end before its events may: a count whose first rows were still held has a line and no row, and that refuses nothing."""
    folder = counts.folder.parents[2]
    whole = with_lines(counts, together(100), together(5, restarts=1))
    rows = np.array(whole.rows)[:250]
    session = changed(folder, {"closed": None}, rows=rows.tobytes())
    assert session.about["closed"] is None and len(session.rows) == 250
    assert session.eyes(0, 349).state == "together"
    assert list(session.pairs()) == [(k, k) for k in range(250)]
    assert session.check()[0].startswith("not closed") and not any("eyes_compared" in what for what in session.check())
    events = (session.folder / "events.jsonl").read_bytes()
    before = changed_events(session, events + (json.dumps(together(5, restarts=-1)) + "\n").encode())
    assert any("it is about count -1, which the recording does not have" in what for what in before.check()), "no count comes before the first"
    changed_events(session, events)
    (session.folder / "live.bin").write_bytes(b"")
    none = opened(folder)  # killed before its first row
    assert list(none.pairs()) == [] and not any("eyes_compared" in what for what in none.check())
    # A recording that ended in order has every row, so there the same line cannot be.
    said = whole.about["closed"]
    (session.folder / "live.bin").write_bytes(rows.tobytes())
    ended = changed(folder, {"closed": said})
    assert any("it is about count 1, which the recording does not have" in what for what in ended.check())
    lost = changed(folder, {"closed": said | {"rows_lost": 300}})
    assert not any("eyes_compared" in what for what in lost.check())


def test_rows_that_are_not_there_have_no_pair(tmp_path):
    """Neither camera gave an image for longer than the recorder fills: the row after the silence is no partner of the one before it."""
    fed = Fed(tmp_path, rate=100).pulses(range(10)).pulses(range(2000, 2010)).end()
    session = with_lines(fed, apart(0, "right", 3), judged("right", 0, 2009, "wrong", 3))
    pulse = session.rows.pulse
    assert [e for e in session.events if e["event"] == "absent"] and len(session.rows) == 20
    assert [(int(pulse[left]), int(pulse[right])) for left, right in session.pairs()] == [(p + 3, p) for first in (0, 2000) for p in range(first, first + 7)]


def test_a_count_whose_pulses_go_back_is_not_paired(counts):
    rows = np.array(with_lines(counts, together(100), together(5, restarts=1)).rows)
    rows["pulse"][200] = 120
    session = changed(counts.folder.parents[2], rows=rows.tobytes())
    assert {int(session.rows.restarts[left]) for left, _ in session.pairs()} == {1}
    assert any("goes back" in what for what in session.check())


def test_a_shift_longer_than_the_stretch_has_no_pairs(counts):
    session = with_lines(counts, apart(100, "left", 300), apart(5, "right", 2**70, restarts=1), together(2**70, restarts=1))
    assert list(session.pairs()) == [] and session.check() == []


# What version 2 may gain without becoming version 3 (the design, §9) ------------------------------------------


def changed(folder, about=None, events=None, rows=None) -> files.Session:
    """That recording with another `live.json`, events or rows, and the sums of what was changed taken again."""
    path = folder / "one" / "xgaze" / "1"
    said = json.loads((path / "live.json").read_text())
    for name, data in (("events.jsonl", events), ("live.bin", rows)):
        if data is not None:
            (path / name).write_bytes(data)
            said["closed"][name] |= {"bytes": len(data), "crc32": f"0x{zlib.crc32(data):08x}"}
    (path / "live.json").write_text(json.dumps(said | (about or {})))
    return opened(folder)


def test_a_revision_nobody_knows_is_read(copied):
    session = changed(copied, {"revision": 4711})
    assert session.revision == 4711 and session.check() == []


def test_an_unknown_event_key_and_flag_bit_are_kept_as_notes(copied):
    was = opened(copied)
    before, trusted = np.array(was.rows), was.trusted.copy()
    line = {"event": "nobody_knows_this", "lab_ns": 1, "run": 1, "pulse": 3, "eye": "third"}
    events = (copied / "one" / "xgaze" / "1" / "events.jsonl").read_bytes() + (json.dumps(line) + "\n").encode()
    rows = before.copy()
    rows["sample_flags"] |= 1 << 6
    session = changed(copied, {"nobody_knows_this": {"a": 1}}, events, rows.tobytes())
    assert session.check() == [] and session.events[-1] == line and session.about["nobody_knows_this"] == {"a": 1}
    assert (session.rows.sample_flags & 1 << 6 != 0).all() and (session.trusted == trusted).all()
    assert [Flag(int(new)) for new in session.rows.sample_flags] == [Flag(int(old)) | Flag(1 << 6) for old in before["sample_flags"]]


def test_a_longer_row_is_read_by_its_own_size(copied):
    """A column more at its end, which `live.json` names: every other is where it was, and the new one is there by its name."""
    was = opened(copied)
    before = np.array(was.rows)
    longer = np.zeros(len(before), np.dtype([("row", f"V{ROW}"), ("more", "<u8")]))
    longer["row"], longer["more"] = np.frombuffer(before.tobytes(), f"V{ROW}"), np.arange(len(before)) + 7
    said = was.about["rows"]
    column = {"name": "more", "offset": ROW, "type": "u64", "unit": None, "clock": None, "means": "nobody knows"}
    session = changed(copied, {"rows": said | {"bytes": ROW + 8, "columns": [*said["columns"], column]}}, rows=longer.tobytes())
    assert session.check() == [] and session.rows.dtype.itemsize == ROW + 8
    assert (session.rows.more == np.arange(len(before)) + 7).all()
    for name in before.dtype.names:
        assert same(np.asarray(session.rows[name]), before[name]), name


# One name, and one version, from the first file on ------------------------------------------------------------------


def test_no_old_name_is_left_in_a_session(copied):
    """Recorded, said to be over, read again and copied to the lab's storage: neither a file nor a path says what version 1 said."""
    session, storage, lab = copied / "one" / "xgaze", copied / "storage" / "one", copied / "lab"
    lab.mkdir()
    for command in ([program("xgaze-track"), "--session-over", session, "--who", "a tester"], [program("xgaze-retrack"), session / "1", storage / "1"],
                    [program("xgaze-copy"), "--mark", lab], [program("xgaze-copy"), "--from", storage, "--to", lab / "one", "--session", session, "--keep"]):
        done = subprocess.run(command, capture_output=True, text=True, timeout=120)
        assert done.returncode == 0 and "xeyes" not in done.stdout + done.stderr, done.stdout + done.stderr
    assert files.done(session)["system"] == "xgaze" and files.recordings_json(session)["program"]["name"] == "wl-xgaze"
    assert json.loads((lab / "xgaze-lab-storage.json").read_text())["format"] == "xgaze-lab-storage"
    formats = {}
    for path in sorted(p for top in (copied / "one", copied / "storage", lab) for p in top.rglob("*")):
        assert "xeye" not in path.relative_to(copied).as_posix(), path
        if path.is_file():
            data = path.read_bytes()
            assert b"xeye" not in data and b"xeye" not in (packed.zstd.decompress(data) if path.suffix == ".zst" else b""), path
            if path.suffix == ".json":
                said = json.loads(data)
                formats[said["format"]] = said["version"]
                assert said.get("packed", {"form": "xgaze-packed-video"})["form"] == "xgaze-packed-video"
                assert said.get("program", {"name": "wl-xgaze"})["name"] == "wl-xgaze"
    assert formats == {"xgaze-files": 2, "xgaze-storage": 2, "xgaze-video": 2, "xgaze-session-over": 2, "xgaze-recordings": 2, "xgaze-lab-storage": 2,
                       "xgaze-improved": 0}


#: Where the old name stays in the programs' source: names that are gone when a program ends.
STAYS = re.compile(r"\"/xeyes-\"|\"xeyes-k1\"|\"xeyes-camera-%016llx\"")


def test_no_old_name_is_left_in_a_program():
    """A sentence that is written only when something goes wrong is in no example."""
    looked = 0
    for path in sorted(p for top in ("src", "include", "xcore") for p in (ROOT / top).rglob("*") if p.suffix in (".cpp", ".hpp")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            assert "xeyes" not in STAYS.sub("", line), f"{path.relative_to(ROOT)}:{number}: {line}"
        looked += 1
    assert looked > 80


@pytest.mark.parametrize("name", ["xgaze-track", "xgaze_record_tool", "xgaze-measure"])
def test_storage_json_and_live_json_say_the_same_version_from_the_first(ran, tmp_path, name):
    """Killed as soon as its first file is there, and a little later each time: no image lies without a `storage.json` of version 2, by
    which alone `xgaze-copy` without `--session` tells versions apart, and no row and no patch without a `live.json`."""
    folder, seen = ran[0], set()
    for n in range(24):
        at = tmp_path / str(n)
        (at / "storage").mkdir(parents=True)
        places = {
            "xgaze-track": ["--left", f"sim:{folder / 'left.ximg'}", "--right", f"sim:{folder / 'right.ximg'}", "--settings", folder / "settings.toml", "--to",
                            "127.0.0.1:9", "--record", at / "one" / "xgaze", "--storage", f"eyes={at / 'storage'}", "--under", "one"],
            "xgaze_record_tool": ["feed", at / "one" / "xgaze", "eyes", at / "storage", "one", "full", "1000", "64", "64", "60"],
            "xgaze-measure": ["write", "--seconds", "5", "--settings", folder / "settings.toml", "--left", folder / "left.ximg", "--right", folder / "right.ximg",
                              "--session", at / "one" / "xgaze", "--storage", at / "storage", "--file-seconds", "60", "--reuse", "no"],
        }[name]
        run = subprocess.Popen([program(name), *map(str, places)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if name == "xgaze_record_tool":
            run.stdin.write(("\n".join(f"{p} g g" for p in range(3000)) + "\nsettled\n").encode())
            run.stdin.flush()
        until = time.monotonic() + 60
        while not any(p.is_file() for p in at.rglob("*")):
            assert run.poll() is None and time.monotonic() < until
        time.sleep(0.002 * 1.35**n)  # the last after 2 s: a busy machine is slow to take its first image
        run.kill()
        run.wait()
        run.stdin.close()
        stored = list((at / "storage").rglob("storage.json"))
        said = [json.loads(p.read_text()) for p in (*stored, *(at / "one").rglob("live.json"))]
        assert all(one["version"] == 2 and one["format"].startswith("xgaze-") for one in said)
        assert len(said) != 1 or stored, "live.json is there first"
        if len(said) == 2:  # one is on the drive before the other is begun, too close together for any kill to fall between them
            assert stored[0].stat().st_mtime_ns <= next((at / "one").rglob("live.json")).stat().st_mtime_ns, "live.json was written first"
        things = [p for p in (at / "storage").rglob("*") if p.is_file() and p.stat().st_size and (p.suffix == ".ximg" or p.parent.name == "video")]
        measured = [p for p in (at / "one").rglob("*.bin") if p.stat().st_size]
        assert len(said) == 2 or not measured, (n, measured)
        assert stored or not things, (n, things)
        seen.add((bool(stored), bool(things)))
    assert (True, True) in seen, "none was killed late enough to have an image"


# The golden sessions ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("rate", [1000, 500])
def test_the_golden_session_is_what_it_is_said_to_be(examples, rate):
    """What wl-xsavefile will build its reader on (`tools/make_golden_session.py`). Skipped until Task 15a makes them (`examples` in `conftest.py`)."""
    what = json.loads((examples / "files-v2" / "what.json").read_text())
    session, period = files.open(examples / "files-v2" / f"{rate}" / "xgaze" / "1", examples / "files-v2" / "storage", session=f"example-{rate}"), 1000 // rate
    assert session.check() == []
    rig, ms = what["rig"], np.arange(what["seconds"] * rate) * period
    assert (session.trusted == ((ms >= 500 + period) & (ms < rig["set_at_ms"] + 10))).mean() > 0.97
    assert (np.flatnonzero(session.promised) * period).max() in range(780, 810) and session.promised.sum() * period > 200
    assert [e["why"] for e in session.events if e["event"] == "run"] == [
        "the recording began", "the rig's clock turned out to be another"]
    assert session.exchanges.came_ns[session.exchanges.offer == 2].tolist() == [sessions.START_NS + (rig["set_at_ms"] + 10) * MS]
    rows, first = session.rows, what["first_pulse"]
    assert session.about["rate_hz"] == rate and len(rows) == what["seconds"] * rate and (rows.sent == 1).all()
    assert (rows.pulse == first + np.arange(len(rows))).all()
    said = {Mark.BLINK: "shut_ms", Mark.P4_LOST: "p4_lost_ms"}
    for name, eye in EYES:
        has, marks = what["eyes"][name], rows[f"{name}_fine_mark"]
        for mark, where in said.items():
            at = np.flatnonzero(marks == mark) * period
            assert len(at) and (np.diff(at) == period).all(), "one stretch"
            start, end = has[where]
            if mark == Mark.BLINK:
                assert start - 30 <= at[0] < start and end <= at[-1] < end + 80
                pads = np.flatnonzero(rows[f"{name}_blink_padded"]) * period
                assert at[0] - pads[0] == 50 and pads[-1] - at[-1] == 80
            else:
                assert (at[0], at[-1]) == (start, end - period)
                assert (rows[f"{name}_coarse_mark"][at // period] == Mark.GOOD).all()
        assert (np.flatnonzero(marks == Mark.NO_IMAGE) * period).tolist() == [has["dropped_ms"]]
        assert (np.flatnonzero(marks == Mark.LATE) * period).tolist() == [has["late_ms"]]
        assert np.isfinite(rows[f"{name}_refused_fine_x"][has["late_ms"] // period])
        # A late image's exposure began on time, as a real camera's does: its camera's clock steps one period a pulse (2(iii)).
        came = rows[f"{name}_came"] == 1
        assert (np.diff(rows[f"{name}_camera_ns"][came]) == np.diff(rows.pulse[came].astype(np.int64)) * period * MS).all()
        late = has["late_ms"] // period
        assert rows[f"{name}_arrived_ns"][late] - rows[f"{name}_arrived_ns"][late - 1] == period * MS * 3 // 2
        assert set(marks.tolist()) == {Mark.GOOD, Mark.BLINK, Mark.P4_LOST, Mark.NO_IMAGE, Mark.LATE}
        assert len(list(session.video(eye))) - what["video_images"][f"{rate}"] in (0, 1)
    patched = [n for n in range(len(rows)) if session.patches(n)["left"].p4 is not None]
    assert what["patches_ms"] - period <= patched[-1] * period <= what["patches_ms"]
    for code in what["barcodes"]:
        bits = [rows.barcode[(code["starts_ms"] + 20 + 5 * k + 2) // period] for k in range(32)]
        assert int("".join(map(str, bits)), 2) == code["value"]
    assert (rows.barcode[: 500 // period] == Barcode.LOW).all()
    assert session.about["barcode"]["read_at"] == {"ns": 0, "error_ns": 1000}
    clock, until = [e for e in session.events if e["event"] == "lab_clock"], what["lab_clock"][f"{rate}"]["synchronized_until_ms"]
    assert [e["state"] for e in clock] == (["synchronized", "not synchronized"] if until else ["unknown"])
    assert [e["most_ns"] is None for e in clock] == [e["state"] == "unknown" for e in clock]
    if until:
        assert until <= (clock[1]["lab_ns"] - rows.lab_ns[0]) / MS + 1 < 2000, "it is looked at once a second"


def test_the_golden_killed_session_is_what_it_is_said_to_be(examples):
    """Killed and started again: two recordings, whose pulses are the same numbers, and a gap."""
    what = json.loads((examples / "files-v2" / "what.json").read_text())["killed"]
    session = files.whole(examples / "files-v2" / "killed" / "xgaze", examples / "files-v2" / "storage", session="example-killed")
    (first, second), (gap,) = session.recordings, session.gaps
    assert [one.about["closed"] is None for one in (first, second)] == [True, False]
    assert second.check() == [] and first.check()[0].startswith("not closed: the recording stopped without its end, after pulse 5")
    began, again = what["recordings"]
    assert (first.rows.pulse == began["first_pulse"] + np.arange(len(first.rows))).all() and len(first.rows) > 100
    assert (second.rows.pulse == again["first_pulse"] + np.arange(len(second.rows))).all() and len(second.rows) == again["seconds"] * what["rate_hz"]
    assert set(first.rows.run) & set(second.rows.run) == set(), "another run"
    assert (gap.after, gap.before, gap.closed) == (1, 2, False)
    period = 1000 // what["rate_hz"]
    assert round(gap.seconds * 1000) == again["starts_ms"] - period * (len(first.rows) - 1)
    killed = (began["starts_ms"] + what["killed_ms"]) / 1000
    assert killed - 0.7 < (gap.from_ns - first.rows.lab_ns[0]) / 1e9 < killed, "the rows it still held went with it"
    assert first.events[-1]["event"] != "closed"
    for one in (first, second):
        assert (one.rows.left_fine_mark == Mark.GOOD).all() and (one.rows.right_fine_mark == Mark.GOOD).all()


def running_codes(rows, ms) -> dict[int, int]:
    """The barcodes whole in these rows, by their start in the session's ms; `ms` is each row's time there."""
    at = dict(zip(ms.tolist(), rows.barcode.tolist(), strict=True))
    found = {}
    for n in range(int(ms.max()) // 1000 + 1):
        start = 100 + 1000 * n
        places = [start + 20 + 5 * k + (2 if k % 2 == 0 else 1) for k in range(32)]
        if all(p in at for p in places) and all(at[start + m] == 1 for m in (0, 8, 190, 198)):
            found[start] = int("".join(str(at[p]) for p in places), 2)
    return found


def test_the_golden_pieces_session_is_what_it_is_said_to_be(examples):
    """Version 1's, for wl-xpreproc (XY-087): two recordings, the first in two pieces, every piece over 2 s with the barcode
    running the whole way; a row's barcode 2, for both its reasons; and wl-xcon's `session_over` in the last recording only."""
    what = json.loads((examples / "files-v2" / "what.json").read_text())["version_1"]
    rate, period, plan = what["rate_hz"], 1000 // what["rate_hz"], what["pieces"]
    session = files.whole(examples / "files-v2" / "pieces" / "xgaze", examples / "files-v2" / "storage", session="example-pieces")
    first, second = session.recordings
    assert first.check() == [] and second.check() == [] and len(session.gaps) == 1
    for one, recording in zip((first, second), plan["recordings"], strict=True):
        rows, ms, trigger = one.rows, [], 0
        for restarts, piece in enumerate(recording["pieces"]):
            mine = rows.restarts == restarts
            n = round(piece["seconds"] * rate)
            assert mine.sum() == n >= 2 * rate, "a piece of 2 s and more"
            assert (rows.pulse[mine] == piece["first_pulse"] + np.arange(n)).all()
            trigger += round(piece.get("after_ms", 0) / period) if restarts else 0
            ms += [recording["starts_ms"] + (trigger + k) * period for k in range(n)]
            trigger += n
        assert set(rows.restarts.tolist()) == set(range(len(recording["pieces"])))
        assert (rows.left_came == 1).all() and (rows.right_came == 1).all()
        ms = np.array(ms)
        codes = running_codes(rows, ms)
        whole = [start for start in range(100, int(ms.max()) - 200, 1000) if (np.isin(start + np.arange(0, 200, 2), ms)).all()]
        assert sorted(codes) == whole and len(whole) >= 2, "a code each second, wherever a piece holds one whole"
        assert all(value == 0x5EED0000 + (start - 100) // 1000 for start, value in codes.items())
    rows = first.rows
    unknown, opposite = plan["barcode_unknown_ms"], plan["right_barcode_opposite_ms"]
    two = np.flatnonzero(rows.barcode == Barcode.UNKNOWN)
    assert (two * period).tolist() == list(range(unknown[0], opposite[1], period))
    assert (rows.left_barcode[two] == Barcode.UNKNOWN).sum() == (unknown[1] - unknown[0]) // period
    assert (rows.right_barcode[two] != rows.left_barcode[two]).sum() == (opposite[1] - opposite[0]) // period
    over = [(n, e["who"]) for n, one in enumerate((first, second), 1) for e in one.events if e["event"] == "session_over"]
    assert over == [(2, plan["recordings"][1]["session_over"])]
    assert [e["why"] for e in first.events if e["event"] == "run"][-1] == "the pulse count started over"


def test_the_golden_absent_session_is_what_it_is_said_to_be(examples):
    """Version 1's: 1 s, then 11 s in which neither camera gives an image, which has no rows and one `absent`, then 1 s."""
    what = json.loads((examples / "files-v2" / "what.json").read_text())["version_1"]
    rate, first_pulse, plan = what["rate_hz"], what["first_pulse"], what["absent"]
    one = files.open(examples / "files-v2" / "absent" / "xgaze" / "1", examples / "files-v2" / "storage", session="example-absent")
    assert one.check() == []
    before, silent = plan["before_s"] * rate, plan["silent_s"] * rate
    assert one.rows.pulse.tolist() == [*range(first_pulse, first_pulse + before),
                                       *range(first_pulse + before + silent, first_pulse + 2 * before + silent)]
    assert [(e["first"], e["last"]) for e in one.events if e["event"] == "absent"] == [(first_pulse + before, first_pulse + before + silent - 1)]
    assert set(one.rows.restarts.tolist()) == {0}
    # More than 2 s without an image by the camera's clock: it is learned again, and the files say so, at the first image after.
    assert sorted(told(one, "camera_clock_set")) == [("left", first_pulse + before + silent), ("right", first_pulse + before + silent)]


def test_the_golden_missed_session_is_what_it_is_said_to_be(examples):
    """Version 1's, with no eye box: a trigger both cameras missed is a row without either image, one the left camera alone missed
    is a row without its image, and the rest stays on one trigger a row, though the right camera's clock began 7 s after the
    left's (the PI, 2026-12-21). In the second recording the right camera's clock is set back, and that is said."""
    what = json.loads((examples / "files-v2" / "what.json").read_text())["version_1"]
    first_pulse, (one, two) = what["first_pulse"], what["missed"]["recordings"]
    session = files.whole(examples / "files-v2" / "missed" / "xgaze", examples / "files-v2" / "storage", session="example-missed")
    first, second = session.recordings
    assert first.check() == [] and second.check() == []
    rows = first.rows
    assert rows.pulse.tolist() == list(range(first_pulse, first_pulse + round(one["seconds"] * what["rate_hz"])))
    for name, _ in EYES:
        assert (rows.pulse[rows[f"{name}_came"] == 0] - first_pulse).tolist() == one["missed"][name]
    both = (rows.left_came == 1) & (rows.right_came == 1)
    assert set((rows.right_camera_ns - rows.left_camera_ns)[both].tolist()) == {one["right_clock_ahead_ns"] + 1}
    assert told(first, "camera_clock_set") == [] and told(first, "trigger_unsure") == []
    for recording in (first, second):
        assert (recording.rows.box_pulse == 4294967295).all() and not [e for e in recording.events if e["event"] == "eye_box"]
        assert recording.about["eye_box"]["read"] == "none is built yet (XY-003)"
    rows, set_at = second.rows, two["right_clock_set"]
    assert (rows.pulse == first_pulse + np.arange(round(two["seconds"] * what["rate_hz"]))).all()
    assert (rows.left_came == 1).all() and (rows.right_came == 1).all()
    assert told(second, "camera_clock_set") == [("right", first_pulse + set_at["at_trigger"])]
    apart = (rows.right_camera_ns - rows.left_camera_ns).tolist()
    assert apart == [1] * set_at["at_trigger"] + [1 + set_at["by_ns"]] * (len(rows) - set_at["at_trigger"])


def test_recordings_json_of_another_version_is_refused(tmp_path):
    """`recordings.json` of another version, or not one at all, is not read as one."""
    path, said = tmp_path / "xgaze" / "recordings.json", {"format": "xgaze-recordings", "version": 2}
    path.parent.mkdir()
    path.write_text(json.dumps(said))
    assert files.recordings_json(path.parent) == said and files.FORMAT_VERSION == 2
    for change in ({"version": 1}, {"version": 3}, {"format": "xeyes-recordings"}, {"format": "other"}):
        path.write_text(json.dumps(said | change))
        with pytest.raises(files.FormatError, match="not the recordings of xgaze, version 2"):
            files.recordings_json(path.parent)
    path, text = path.parent / "DONE", "schema_version: 1\nsystem: xgaze\nfiles:\n"
    path.write_text(text)
    assert files.done(path.parent)["system"] == "xgaze"
    path.write_text(text.replace("system: xgaze", "system: xeyes"))
    with pytest.raises(files.FormatError, match="not a DoneMarker of xgaze, version 1"):
        files.done(path.parent)


def golden_recordings(examples) -> list[files.Session]:
    return [files.open(examples / "files-v2" / name / "xgaze" / str(n), examples / "files-v2" / "storage") for name, n in (("1000", 1), ("500", 1), ("killed", 1), ("killed", 2))]


def test_no_golden_exposure_ends_after_its_image_came(examples):
    """Their middles were once 0.95 ms after the arrival, in every timed row: the simulation said its images came as the exposure began."""
    looked = 0
    for one in golden_recordings(examples):  # the killed one's first recording ends before its half second is over, and has none
        rows = one.rows
        for eye, _ in EYES:
            timed = (rows[f"{eye}_came"] == 1) & (rows.mid_pc_ns != 0)
            exposure = rows[f"{eye}_exposure_ns"][timed].astype(np.int64)
            assert (rows[f"{eye}_arrived_ns"][timed] - rows.mid_pc_ns[timed] >= exposure // 2).all(), (one.folder, eye)
            looked += timed.sum()
    assert looked > 2 * (1500 + 750)


def test_the_golden_sessions_say_what_the_hardware_said(examples):
    """What only the session itself could have written down (the completeness review of 2026-12-13): the same in each."""
    what = json.loads((examples / "files-v2" / "what.json").read_text())
    assert set(what["hardware"]) == {"cameras", "eye_box", "pc", "optics"}
    for one in golden_recordings(examples):
        about, rows, events = one.about, one.rows, one.events
        program = about["program"]
        assert program["name"] == "wl-xgaze" and re.fullmatch(r"\d+\.\d+\.\d+", program["version"])
        assert set(program["libraries"]) == {"zstd", "libzmq", "cppzmq", "nlohmann_json", "tomlplusplus"}
        assert program["commit"] is None or re.fullmatch("[0-9a-f]{40}", program["commit"])
        assert about["viewing"] == "both" and about["barcode"]["protocol"]
        # The id anyone can work out again from the file, without our code.
        assert about["optical_setup"] == optical_setup_of(about) != 0
        stated = live.unpack((ROOT / "tests" / "golden" / "live-v1" / "optical_setup_stated.bin").read_bytes())
        assert stated.optical_setup == about["optical_setup"], "the live sample's example is these sessions' id"
        assert about["eye_box"]["model"] == "simulated" and about["motors"]["positions"] is None
        for eye, _ in EYES:
            told = about["eyes"][eye]
            assert told["camera_read"]["model"] == "simulated" and told["camera_read"]["roi"]["width"] == told["camera"]["width_px"]
            assert told["side"] == "the animal's own"
            # By the scale the tracker used, the camera file's: the person's measured one is recorded beside it, not used (XY-0xx).
            assert told["patch_mm"] == pytest.approx(24 * told["camera"]["um_per_px"] / 1000)
            warm = [e for e in events if e["event"] == "camera_temperature" and e["eye"] == eye]
            assert warm and warm[0]["sensor_c"] == 30.0 and warm[0]["board_c"] is None
        assert not [e for e in events if e["event"] == "pc_temperature"], what["hardware"]["pc"]
        assert (rows.box_pulse == rows.pulse % 0xFFFFFFFF).all() and (rows.box_apart_100ns == 0).all()
        counts = [e for e in events if e["event"] == "eye_box"]
        assert counts and all(e["left_exposures"] == e["right_exposures"] == e["pulses"] and e["mismatches"] == 0 for e in counts)
        assert [e["pulses"] for e in counts] == sorted(e["pulses"] for e in counts)


def test_the_golden_rows_have_the_lab_clocks_error(examples):
    """While the lab's clock is synchronized, its largest error, and the middle's on this PC's clock where the time is not an arrival."""
    for one in golden_recordings(examples):
        rows, clock = one.rows, [e for e in one.events if e["event"] == "lab_clock"]
        synchronized = clock[0]["state"] == "synchronized"
        if not synchronized:
            assert (rows.lab_error_ns == live.ERROR_UNKNOWN).all()
            continue
        first = rows[: 100]  # the clock is looked at once a second, and it is synchronized at first
        arrival = (first.sample_flags & Flag.ARRIVAL_TIME) != 0
        assert (first.lab_error_ns[arrival] == clock[0]["most_ns"]).all()
        known = ~arrival & (first.mid_pc_error_ns != live.ERROR_UNKNOWN)
        assert (first.lab_error_ns[known] == clock[0]["most_ns"] + first.mid_pc_error_ns[known]).all()


def test_the_golden_killed_session_says_it_was_started_again(examples):
    first, second = (files.open(examples / "files-v2" / "killed" / "xgaze" / str(n), examples / "files-v2" / "storage") for n in (1, 2))
    assert not [e for e in first.events if e["event"] == "restarted"]
    (again,) = [e for e in second.events if e["event"] == "restarted"]
    assert again["value"] == 1 and "killed" in again["why"]


def test_the_golden_session_has_todays_columns(examples, ran):
    """If not: `tools/make_golden_session.py`, and the document, and wl-xpreproc is told."""
    today = opened(ran[0])
    golden = files.open(examples / "files-v2" / "1000" / "xgaze" / "1", examples / "files-v2" / "storage")
    assert golden.about["rows"] == today.about["rows"] and golden.about["exchanges"] == today.about["exchanges"]
    assert golden.about["version"] == today.about["version"]
    assert golden.about["patches"] == today.about["patches"]


def test_the_golden_sessions_fit_a_repository(examples):
    """5 MB until version 1, whose sessions for wl-xpreproc's reader need pieces of 2 s and more: 440 kB of rows a piece at 500/s."""
    assert sum(p.stat().st_size for p in (examples / "files-v2").rglob("*") if p.is_file()) < 10_000_000


def test_the_golden_deeper_session_is_what_it_is_said_to_be(examples):
    """Cameras of 10 bits, condensed with each kind of image it keeps, copied and packed, and the DONE that the copy wrote
    (`tools/make_golden_session.py`): what wl-xpreproc builds the rest of its reader on."""
    what = json.loads((examples / "deeper-v2" / "what.json").read_text())
    session = files.open(examples / "deeper-v2" / "session" / "xgaze" / "1", examples / "deeper-v2" / "storage")
    assert session.check() == [] and len(session.rows) == what["pulses"]
    assert session.about["patches"]["bits"] == {"left": what["bits"], "right": what["bits"]}
    assert session.patches(0)["left"].p4.pixels.dtype == np.uint16 and session.patches(0)["left"].p4.pixels.max() < 1 << what["bits"]
    stretches = [(e["pulse"], e["pulses"]) for e in session.events if e["event"] == "audit"]
    assert len(stretches) == 3 and all(n == 100 for _, n in stretches)
    rule = session.about["video"]["condensed"]
    assert (rule["every_ms"], rule["audit_s"], rule["audit_every_s"], rule["every_pulses"]) == (100, 0.1, 0.5, 100)
    for _, eye in EYES:
        images = list(session.video(eye))
        assert {(r.bits, r.pixel_format) for r in images} == {(10, rawvideo.PixelFormat.MONO10P)}
        assert set(np.flatnonzero(session.condensed_keeps()).tolist()) == {r.pulse for r in images}
        assert [r.pulse for r in session.video(eye, every=True)]
    # A description's packing version is its blocks': raw video of version 2 is packed in version 1.
    for about in sorted((examples / "deeper-v2" / "storage").rglob("video/*.json")):
        with packed.zstd.open(about.with_suffix(".ximz"), "rb") as file:
            first = packed._HEAD.unpack(file.read(packed._HEAD.size))
        assert json.loads(about.read_text())["packed"]["version"] == first[1] == packed.FORMAT_VERSION_DEEP, about.name
    done = files.recordings_json(examples / "deeper-v2" / "session" / "xgaze")
    assert [(r["number"], r["state"], r["closed"]) for r in done["recordings"]] == [(1, "whole", True)]
    assert files.check_done(examples / "deeper-v2" / "session" / "xgaze", examples / "deeper-v2" / "storage") == []
    assert sum(p.stat().st_size for p in (examples / "deeper-v2").rglob("*") if p.is_file()) < 2_000_000
