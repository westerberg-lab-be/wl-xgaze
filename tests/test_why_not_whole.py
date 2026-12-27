"""Random recordings of which the truth is known: no answer of `why_not_whole` may contradict it.

Each plays, through the whole path, two cameras' images: whole, broken or never come, one by one and in long runs, in either eye or both, over
counts that start over, and now and then with the program killed. What the reader says of each row is then held to what was played."""

import random
import subprocess

import numpy as np
import pytest
from pictures import program

from wl_xgaze import files

RATE = 100  # so that a second, and the 3 s that a killed recording owes, are few images
GAP = 20    # periods between two counts, as `xgaze_record_tool script` has them
START_NS = 5_000_000_000


def an_eye(rng: random.Random, length: int) -> str:
    """What became of the images of one count: stretches of one kind, or of several mixed. In one count in two long whole stretches lie between them, and
    in some all that are not whole are of one kind: else few answers would be certain, for a line is of a second, and one second here has 100 pulses."""
    longest = rng.choice([40, 300])
    only = rng.choice(["bn", "bn", "bb", "nn"])
    out = ""
    if rng.random() < 0.08:  # nothing whole in the whole count
        return "".join(rng.choices("bn", (rng.random(), rng.random()), k=length))
    while len(out) < length:
        kind = rng.choice(["whole", "whole", "whole", "whole", "one", "one", "few", "flood", "mixed", "gone"])
        many = {"whole": rng.randint(1, longest), "one": 1, "few": rng.randint(2, 6), "flood": rng.randint(20, 330), "mixed": rng.randint(5, 150),
                "gone": rng.randint(1, 60)}[kind]
        weights = {"whole": (1, 0, 0), "one": (0, 1, 1), "few": (0, 1, 1), "flood": (0, 1, 0), "mixed": (3, 1, 1), "gone": (0, 0, 1)}[kind]
        out += "".join(rng.choices("wbn", weights, k=many))
    return out[:length].translate(str.maketrans("bn", only))


def a_recording(rng: random.Random) -> tuple[list[tuple[str, str]], int]:
    """The counts, each a letter a pulse for each eye, and when it is killed. A count that starts over is seen by one eye at least: that one had whole
    images beyond the new count's first."""
    counts = []
    for _ in range(rng.choice([1, 2, 2, 3, 4])):
        eyes = [an_eye(rng, rng.randint(60, 1000))]
        eyes.append(an_eye(rng, len(eyes[0])))
        sees = rng.randrange(2)
        eyes[sees] = rng.choice(["w", "bw", "nnw", "bnw"]) + eyes[sees][3:-3] + "www"
        eyes = [eye.ljust(max(map(len, eyes)), "w") for eye in eyes]
        if counts:  # the eye that sees it is one that saw the end of the count before
            k = next(k for k in (0, 1) if counts[-1][k].endswith("www"))
            eyes[k] = "w" + eyes[k][1:]
        counts.append((eyes[0], eyes[1]))
    whole = sum(len(left) + GAP for left, _ in counts)
    return counts, rng.randint(whole // 2, whole - GAP - 5) if rng.random() < 0.25 else 0


def play(folder, counts, kill) -> files.Session:
    (folder / "storage").mkdir(parents=True)
    run = subprocess.run([program("xgaze_record_tool"), "script", folder / "one" / "xgaze", "eyes", folder / "storage", "one", str(RATE), str(kill)],
                         input="".join(f"{left} {right}\n" for left, right in counts), capture_output=True, text=True, timeout=120)
    assert run.returncode == (-9 if kill else 0), run.stderr + run.stdout
    return files.open(folder / "one" / "xgaze" / "1", storage=folder / "storage" / "one" / "1")


def wrong_answers(session, counts) -> tuple[list[str], dict[str, int]]:
    """What contradicts the truth, and how often each answer was given."""
    rows, said, wrong = session.rows, {"incomplete": 0, "never came": 0, "one of them": 0, "left out": 0}, []
    places = np.cumsum([0] + [len(left) + GAP for left, _ in counts])
    noted = sum(e["count"] for e in session.events if e["event"] in ("no_row", "not_noted"))
    without_row = 0
    for k, side in enumerate(("left", "right")):
        came = rows[f"{side}_came"] == 1
        # An image of a new count may still lie in a row of the old one, also after its real end, if it is looked at before the other eye's first
        # of that count (these two cameras go up to two images apart). What is wrong there is the row.
        its = START_NS + (places[rows.restarts] + rows.pulse.astype(np.int64)) * (10**9 // RATE)
        beyond = rows.pulse >= np.array([len(left) for left, _ in counts])[rows.restarts]
        strange = {int(c) for c in rows.restarts[came & (beyond | (rows[f"{side}_arrived_ns"] != its))]}
        for row in np.flatnonzero(~came):
            count, pulse = int(rows.restarts[row]), int(rows.pulse[row])
            if count in strange or beyond[row]:
                said["left out"] += 1
                continue
            is_, says = counts[count][k][pulse:pulse + 1], session.why_not_whole(side, row)
            said[says] += 1
            if is_ == "w":
                without_row += 1  # a whole one that the files say elsewhere they have no row for
            elif {"incomplete": "b", "never came": "n"}.get(says, is_) != is_:
                wrong.append(f"{side}, restarts {count}, pulse {pulse}: {says}, and it was {is_!r}")
    # Of those that waited for an eye's count to be believed again, the last is in its row but for `came`, and is not counted: one a count.
    if without_row > noted + len(counts) and session.about["closed"] is not None:
        wrong.append(f"{without_row} whole images have no row, and the events count {noted}")
    return wrong, said


def many(tmp_path, seeds) -> dict[str, int]:
    all_said: dict[str, int] = {}
    bad = {}
    for seed in seeds:
        counts, kill = a_recording(random.Random(seed))
        wrong, said = wrong_answers(play(tmp_path / str(seed), counts, kill), counts)
        if wrong:
            bad[seed] = (len(wrong), wrong[:3])
        for answer, times in said.items():
            all_said[answer] = all_said.get(answer, 0) + times
    assert not bad, f"{sum(n for n, _ in bad.values())} wrong answers in {len(bad)} of {len(seeds)} recordings: {bad}"
    return all_said


def test_no_answer_contradicts_what_was_played(tmp_path):
    said = many(tmp_path, range(12))
    assert said["never came"] > 100 and said["incomplete"] > 100, said


@pytest.mark.long
@pytest.mark.parametrize("part", range(8))
def test_no_answer_contradicts_what_was_played_in_many(tmp_path, part):
    said = many(tmp_path, range(1000 * part + 1000, 1000 * part + 1100))
    assert said["never came"] > 1000 and said["incomplete"] > 1000, said
