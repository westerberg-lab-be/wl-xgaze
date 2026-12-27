"""Reads what a session left: `docs/contracts/xgaze-files.md` is the format, `include/xgaze/record.hpp` writes it.

    storage = "/where/the/storage/root/is/here"
    one = files.open("SESSION/xgaze/1", storage)                      # one recording
    good = one.rows[one.rows.left_fine_mark == Mark.GOOD]
    print("\\n".join(one.check()) or "whole")
    for one in files.recordings("SESSION/xgaze", storage): ...        # each of them, in order
    session = files.whole("SESSION/xgaze", storage)                   # or all as one
    print(session.gaps)                                               # and where it has nothing
    for left, right in one.pairs(): ...                               # the rows of one trigger's two images, only where that is proven

The columns come from `live.json`, not from this file, and nothing here changes a recording. Video that `xgaze-copy` has packed
is read as if it were not; `storage` is then where the lab's storage is here."""

from __future__ import annotations

import codecs
import json
import math
import os
import re
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property
from pathlib import Path, PurePosixPath

import numpy as np

from wl_xgaze import packed, rawvideo
from wl_xgaze.live import Flag, Mark
from wl_xgaze.rawvideo import Eye, Record

FORMAT = "xgaze-files"
#: What a session's own folder is called, wherever it lies.
FOLDER = "xgaze"
#: Of every file of a session. **Version 1, whose names said `xeyes`, is not read:** no session of an animal has it. An addition has `Session.revision`.
FORMAT_VERSION = 2
#: What two cameras on one trigger may differ by (`kTogetherNs`), and what a camera's clock may gain on this PC's in 1 s
#: (`ClockPair::kFastest` and `kWander`): for `Session.middles`.
TOGETHER_NS, FASTEST = 20_000, 520e-6
#: How long before the trust in the rig's clock ended no sample counts as promised (`docs/contracts/time-messages.md`).
DOUBTED_NS = 1_000_000_000
#: How long before the end of a recording that nobody closed the line of an incomplete image (`image_incomplete`) may not be written yet:
#: it is due a second after the image, and may wait 2 s more in the recorder.
OWED_S = 3

#: The additions that this reader knows (`Session.revision`), and every event that they can have; `tests/test_files.py` holds it to the page and to the
#: programs. **A name that is not here is a damaged one** where no sum says otherwise and the recording's revision is no higher: an event more gets its name here.
REVISION = 1
EVENTS = frozenset("""
    absent audit automatic box_run camera_clock_set camera_lost camera_set camera_temperature cameras_apart cannot_write closed closed_by condensed
    console_silent exchanges_lost eye_box eye_moved eyes_compared fault_over image_incomplete image_soft images_dropped lab_clock lamp_dim
    lamp_dim_band lamp_level measurements_low motors no_row not_noted not_taken_up notes_lost opened opened_by p1_dim p1_too_dim p1_two patches_lost
    patches_stopped pc_temperature pulses_judged refused restarted rows_lost run session_over space_low trigger_unsure video_lost video_stopped
    video_unfinished worse_since_change writing_again
    """.split())
#: The events that can take a proof back. **No event is ever to have a name one byte from one of these:** it counts as a damaged one, at any revision.
_TAKING_BACK = (b"eyes_compared", b"pulses_judged", b"notes_lost")
#: A key that one event alone has, and none may ever have besides: in a line of another it is the rest of a second line, whose front is gone.
_OWN_KEYS = {"off": "pulses_judged", "suspected_triggers": "eyes_compared"}
#: No true pulse is further from its row's than the eye box can count (u32).
FURTHEST_OFF = 0xFFFFFFFF

_IMAGE_HEADER_V1 = [
    ("magic", "S4"), ("version", "<u2"), ("eye", "u1"), ("barcode", "u1"), ("frame", "<u8"), ("pulse", "<u8"),
    ("camera_ns", "<i8"), ("exposure_ns", "<u4"), ("width", "<u2"), ("height", "<u2"), ("arrived_ns", "<i8"),
]
#: Version 2, which `Looked.headers` has whatever the file's: version 1's as raw video's contract reads them.
_IMAGE_HEADER = [
    *_IMAGE_HEADER_V1, ("bits", "u1"), ("pixel_format", "u1"), ("lines", "<u2"), ("lines_read", "<u2"), ("reserved", "<u2"),
    ("triggers", "<u8"), ("gain_mdb", "<i4"), ("more_reserved", "<u4"),
]
_IMAGE_HEADERS = {1: _IMAGE_HEADER_V1, 2: _IMAGE_HEADER}
PACKED = ".ximz"


class FormatError(ValueError):
    """Not a session of this format."""


@dataclass(frozen=True)
class Patch:
    """`pixels[0, 0]` is the image's pixel at column `at[0]`, row `at[1]`."""

    at: tuple[int, int]
    pixels: np.ndarray


@dataclass(frozen=True)
class EyePatches:
    """Around P1 and P4 as one image gave them; None where one was not found, or no patch was kept."""

    p1: Patch | None = None
    p4: Patch | None = None


@dataclass(frozen=True)
class VideoFile:
    """One file of one eye's video, packed or not, and what its description says; None if it was never finished."""

    path: Path
    eye: Eye
    number: int
    about: dict | None

    @property
    def packed(self) -> bool:
        return self.path.suffix == PACKED

    def records(self) -> Iterator[Record]:
        """Each whole image, in order. A cut file raises `rawvideo.CutShort` after them, a damaged packed one `packed.Damaged`."""
        return rawvideo.records(packed.Unpacked(self.path), self.path) if self.packed else rawvideo.read(self.path)

    @cached_property
    def looked(self) -> Looked:
        """What is in it, every byte read."""
        headers, held, size, crc, wrong = [], b"", 0, 0, ""
        pieces = packed.blocks(self.path) if self.packed else _pieces(self.path)
        try:
            for piece in pieces:
                crc, size = zlib.crc32(piece, crc), size + len(piece)
                held = _headers(held + piece, headers)
        except packed.Damaged as e:
            wrong = str(e.__cause__ or e)
        return Looked(np.concatenate([np.empty(0, _IMAGE_HEADER), *headers]), len(held), size, crc, wrong)


@dataclass(frozen=True)
class Looked:
    """What a video file holds, unpacked: each whole image's header, the bytes of a cut one after them, and the sum of all."""

    headers: np.ndarray
    over: int
    bytes: int
    crc32: int
    wrong: str  #: why not all of it can be unpacked; empty if it can


def _description(path: Path) -> dict:
    """What the description beside a video file says. Raises `FormatError` for one of another version, or that is damaged."""
    try:
        about = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise FormatError(f"{path}: no video file's description: {e}") from e
    if not isinstance(about, dict) or about.get("format") != "xgaze-video" or about.get("version") != FORMAT_VERSION:
        raise FormatError(f"{path}: not xgaze-video version {FORMAT_VERSION}")
    return about


def _known_by(pulse: np.ndarray, camera_ns: np.ndarray, arrived_ns: np.ndarray) -> np.ndarray:
    """What an image is known by, a line each: its pulse and its camera's time, for pulses repeat once their count starts over; and
    when it arrived, where its camera gave no time (else 0)."""
    return np.stack([pulse.astype(np.int64), camera_ns, np.where(rawvideo.knows_time(camera_ns), 0, arrived_ns)], 1)


def _headers(data: bytes, out: list[np.ndarray]) -> bytes:
    """Puts the headers of the whole images in `data` into `out`, and gives what is left after them."""
    while len(data) >= 6:
        try:
            header_bytes = rawvideo.header_bytes(data[:6])
        except rawvideo.FormatError:
            return data
        if len(data) < header_bytes:
            return data
        fields = _IMAGE_HEADERS[1 if header_bytes == rawvideo.HEADER_BYTES[1] else 2]
        head = np.frombuffer(data, fields, count=1)[0]
        deep = "pixel_format" in head.dtype.names
        pixel_format = int(head["pixel_format"]) if deep else 0
        if pixel_format not in iter(rawvideo.PixelFormat):
            return data
        size = header_bytes + rawvideo.pixel_bytes(int(head["width"]), int(head["height"]), rawvideo.PixelFormat(pixel_format))
        count = len(data) // size
        if not count:
            return data
        some = np.frombuffer(data, np.dtype([*fields, ("pixels", "u1", (size - header_bytes,))]), count=count)
        same = (some["magic"] == b"XIMG") & (some["version"] == head["version"]) & (some["height"] == head["height"]) & (
            some["width"] == head["width"])
        if deep:
            same &= some["pixel_format"] == head["pixel_format"]
        count = count if same.all() else int(np.argmin(same))
        kept = np.zeros(count, _IMAGE_HEADER)
        if not deep:
            kept["bits"], kept["triggers"], kept["gain_mdb"] = 8, rawvideo.TRIGGERS_UNKNOWN, rawvideo.GAIN_UNKNOWN
        for name, _ in fields:
            kept[name] = some[name][:count]
        out.append(kept)
        data = data[count * size :]
    return data


def _pieces(path: Path) -> Iterator[bytes]:
    with path.open("rb") as file:
        while piece := file.read(1 << 24):
            yield piece


@dataclass(frozen=True)
class Compared:
    """How the two eyes stand to each other from one row on, as a line `eyes_compared` says it. **Only `together` and `apart` are proven**;
    `suspected_*` is a hint, and nothing may go by it."""

    state: str  #: "together", "apart" or "not known"
    behind: str | None = None  #: apart: "left" or "right", whose image in one row is of the later trigger,
    triggers: int | None = None  #: by so many; 0 together
    by: str | None = None  #: what proved it: "barcode" or "box"
    suspected_behind: str | None = None
    suspected_triggers: int | None = None
    why: str = ""
    first: int | None = None  #: the first pulse it holds for; None where no line holds


@dataclass(frozen=True)
class _Lines:
    """What `events.jsonl` proves of the two eyes in one recording. In each, None stands for every count."""

    of: dict[int, list[Compared]]  #: `eyes_compared` by count, by the pulse they hold from; of those from one pulse, the last in the file alone
    judged: dict[int, list[dict]]  #: `pulses_judged` by count, in the file's order
    dark: dict[int | None, str]  #: counts of which nothing is known, and why
    unproved: set[int | None]  #: counts of which no image is proven, for a line `pulses_judged` cannot be, or was cut
    refused: dict[int | None, list[str]]  #: counts whose lines `eyes_compared` cannot be, and what is wrong with each; None is the whole recording
    wrong: list[str]  #: what else cannot be


def _cannot_be(line: dict) -> str:
    """Why a line `eyes_compared` cannot be, or nothing (the contract's page, "Whether the two eyes stand on one trigger")."""
    state = line.get("state")
    for name, known in (("state", ("together", "apart", "not known")), ("behind", ("left", "right", None)), ("by", ("barcode", "box", None))):
        if line.get(name) not in known:
            return f"{name} {json.dumps(line.get(name))} is not known here"
    triggers, whole = line.get("triggers"), type(line.get("triggers")) is int  # no `true`, and no 1.0
    fits = {"triggers": triggers is None if state == "not known" else whole and (triggers >= 1 if state == "apart" else triggers == 0),
            "behind": (line.get("behind") is not None) == (state == "apart"), "by": (line.get("by") is not None) == (state != "not known")}
    if state != "not known":  # a hint stands only where nothing is proven
        fits |= {name: line.get(name) is None for name in ("suspected_behind", "suspected_triggers")}
    for name, good in fits.items():
        if not good:
            return f"{state}, and {name} is {json.dumps(line.get(name))}"
    return "" if type(line.get("first")) is int else f"first is {json.dumps(line.get('first'))}"


def _cannot_be_judged(line: dict) -> str:
    """Why a line `pulses_judged` cannot be, or nothing (the page, "Whether an image's pulse is proved")."""
    for name, known in (("eye", ("left", "right")), ("state", ("right", "wrong", "not known"))):
        if line.get(name) not in known:
            return f"{name} {json.dumps(line.get(name))} is not known here"
    first, last, off, state = (line.get(name) for name in ("first", "last", "off", "state"))
    for name in ("first", "last"):
        if type(line.get(name)) is not int:
            return f"{name} is {json.dumps(line.get(name))}"
    if last < first:
        return f"last is {last}, before first, {first}"
    fits = type(off) is int and 0 < abs(off) <= FURTHEST_OFF if state == "wrong" else off is None
    return "" if fits else f"{state}, and off is {json.dumps(off)}"


def _object_of(text: bytes) -> dict | None:
    """The JSON object of a line, if it is one that names its event."""
    try:
        line = json.loads(text)
    except ValueError:
        return None
    return line if isinstance(line, dict) and isinstance(line.get("event"), str) else None


#: What can be missing where a JSON text was cut: the rest of a string, of an escape in it, of a number or a word, and a key's value.
_REST_OF_A_STRING = [rest + end for rest in ("", "n", "0", "00", "000", "0000") for end in ('"', '":0')]
_REST_OF_ANOTHER = ["", "0", ":0", '"":0', "rue", "ue", "alse", "lse", "se", "e", "ull", "ll", "l"]


def _is_front(text: bytes) -> bool:
    """Whether that can be the beginning of one JSON object, cut before its end, as a killed program leaves its last line. Two lines in one, zeros or any
    other control character, and broken text are none. It is one if some rest makes it whole."""
    try:
        reads = codecs.getincrementaldecoder("utf-8")()
        said = reads.decode(text)
        said += "\u00b5" if reads.getstate()[0] else ""  # a letter that was cut is no broken one: any other stands for it
    except UnicodeDecodeError:
        return False
    if not said.startswith("{") or any(letter < " " for letter in said):
        return False
    ends, quoted = [], False
    for one in re.finditer(r'\\.|["{}\[\]]', said):
        if one[0] == '"':
            quoted = not quoted
        elif not quoted and one[0] in "{[":
            ends.append("}" if one[0] == "{" else "]")
        elif not quoted and one[0] in "}]" and (not ends or ends.pop() != one[0]):
            return False
    return bool(ends) and any(_is_json(said + rest + "".join(ends[::-1])) for rest in (_REST_OF_A_STRING if quoted else _REST_OF_ANOTHER))


def _is_json(text: str) -> bool:
    def refuse(name):
        raise ValueError(f"{name} is no JSON")

    try:
        json.loads(text, parse_constant=refuse)
    except (ValueError, RecursionError):
        return False
    return True


def _event_in(text: bytes) -> bytes | None:
    """The name of a line's event as it stands in the file, if it is whole."""
    name = re.search(rb'"event"\s*:\s*"([^"]*)"', text)
    return name[1] if name else None


def _is_two(event: str | None, text: bytes) -> bool:
    """Whether that line has a key that only another event has, so that it is two lines whose line break was lost."""
    return any(its != event and re.search(rb'"%s"\s*:' % key.encode(), text) for key, its in _OWN_KEYS.items())


def _is_nearly(name: bytes | None) -> bool:
    """Whether that is, but for one byte, the name of an event that can say that something is proven no longer."""
    return name is not None and any(len(name) == len(one) and sum(a != b for a, b in zip(name, one, strict=True)) == 1 for one in _TAKING_BACK)


def dtype_of(described: dict) -> np.dtype:
    """A row's layout, from what the JSON says of its columns."""
    columns = described["columns"]
    return np.dtype({
        "names": [c["name"] for c in columns],
        "formats": [(f"<{c['type'][0]}{int(c['type'][1:]) // 8}", tuple(c.get("shape", ()))) for c in columns],
        "offsets": [c["offset"] for c in columns],
        "itemsize": described["bytes"],
    })


def _rows_of(path: Path, dtype: np.dtype) -> np.ndarray:
    """Every whole row, read from the file as it is used."""
    count = path.stat().st_size // dtype.itemsize if path.is_file() else 0
    if not count:
        return np.empty(0, dtype=dtype)
    return np.memmap(path, dtype=dtype, mode="r", shape=(count,))


def _lines(path: Path) -> tuple[list[dict], list[str]]:
    """Every whole line, and what is wrong with the others."""
    if not path.is_file():
        return [], [f"{path.name}: not there"]
    text = path.read_bytes()
    *whole, rest = text.split(b"\n")
    lines, wrong = [], [f"{path.name}: cut {len(rest)} bytes into its last line"] if rest else []
    for number, line in enumerate(whole, 1):
        try:
            lines.append(json.loads(line))
        except ValueError:
            wrong.append(f"{path.name}: line {number} is damaged")
    return lines, wrong


def open(folder: str | Path, storage: str | Path | None = None, session: str | None = None) -> Session:
    """The recording in that folder, `SESSION/xgaze/1`. `storage` is where the storage root that `live.json` names is on
    this machine; without it there are the measurements, patches among them, and no video. **`session` is the id of the session it
    should be:** files of another, or that name none, are then refused. Raises `FormatError`."""
    folder = Path(folder)
    if not (folder / "live.json").is_file() and (there := _numbers(folder)):
        raise FormatError(f"{folder}: no live.json here, but the recordings {', '.join(map(str, there))}. "
                          f"Open one of them, {folder / str(there[0])}, or all with files.whole")
    try:
        about = json.loads((folder / "live.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise FormatError(f"{folder}: no session's live.json: {e}") from e
    if not isinstance(about, dict) or about.get("format") != FORMAT or about.get("version") != FORMAT_VERSION:
        raise FormatError(f"{folder}: not {FORMAT} version {FORMAT_VERSION}")
    _named(Path(os.path.abspath(folder)).parent)
    if session is not None and about.get("session") != session:
        raise FormatError(f"{folder}: the files of session {about.get('session')}, not of {session}")
    return Session(folder, about, None if storage is None else Path(storage))


def _named(session: str | Path) -> Path:
    """That folder, if it has the name of a session's own: files under another were moved there, or are another version's."""
    if Path(os.path.abspath(session)).name != FOLDER:
        raise FormatError(f"{session}: not named {FOLDER}, so it is no session's folder")
    return Path(session)


def _numbers(folder: Path) -> list[int]:
    """The recordings that have a folder there, whatever is in it."""
    if not folder.is_dir():
        return []
    return sorted(int(p.name) for p in folder.iterdir() if p.is_dir() and re.fullmatch(r"[1-9]\d{0,8}", p.name))


def recordings(folder: str | Path, storage: str | Path | None = None, session: str | None = None) -> list[Session]:
    """Every recording of the session in that `xgaze/` folder, in order. One that was killed before it had written what it is
    has no measurement, and is left out: `whole(...).check()` names it."""
    folder = Path(folder)
    there = _numbers(folder)
    if not there:
        raise FormatError(f"{folder}: no recordings there: no folder 1, 2, ...")
    return [open(folder / str(n), storage, session) for n in there if (folder / str(n) / "live.json").is_file()]


def whole(folder: str | Path, storage: str | Path | None = None, session: str | None = None) -> Whole:
    """The same, read as one."""
    return Whole(Path(folder), tuple(recordings(folder, storage, session)))


@dataclass(frozen=True)
class Gap:
    """A time between two recordings of which nothing is known. **Nothing is ever put there.** By the lab's clock: from the
    last row before it to the first one after, so a killed recording's last 0.3 s, whose rows it still held, are in it."""

    after: int  #: that recording's number
    before: int
    from_ns: int
    until_ns: int
    closed: bool  #: whether the recording before it ended in order, as by a person's word. If not, its program was stopped

    @property
    def seconds(self) -> float:
        return (self.until_ns - self.from_ns) / 1e9


@dataclass(frozen=True)
class Whole:
    """A session's recordings one after another. `rows` is a copy of them all; for a long session take them one by one.

    **A row is named by its recording, its `restarts` and its `pulse`:** each recording counts from its own beginning."""

    folder: Path
    recordings: tuple[Session, ...]

    @cached_property
    def rows(self) -> np.recarray:
        if not self.recordings:
            raise FormatError(f"{self.folder}: no recording there that can be read")
        every = [one.rows for one in self.recordings]
        if len(every) == 1:
            return every[0]
        if any(rows.dtype != every[0].dtype for rows in every):
            raise FormatError(f"{self.folder}: the recordings have different columns. Read them one by one")
        return np.concatenate(every).view(np.recarray)

    @cached_property
    def recording(self) -> np.ndarray:
        """Which recording each row is of."""
        return np.repeat([one.number for one in self.recordings], [len(one.rows) for one in self.recordings])

    @cached_property
    def trusted(self) -> np.ndarray:
        return np.concatenate([np.empty(0, bool), *(one.trusted for one in self.recordings)])

    @cached_property
    def promised(self) -> np.ndarray:
        return np.concatenate([np.empty(0, bool), *(one.promised for one in self.recordings)])

    @cached_property
    def gaps(self) -> list[Gap]:
        """Between each recording that has rows and the next one that has, in order."""
        out, last = [], None
        for one in self.recordings:
            at = one.rows["lab_ns"][one.rows["lab_ns"] != 0]
            if len(at):  # what a recording has nothing of belongs to the gap
                if last is not None:
                    out.append(Gap(last.number, one.number, int(until), int(at[0]), last.about["closed"] is not None))
                last, until = one, at[-1]
        return out

    def check(self) -> list[str]:
        """Each recording's own list, with its number, and what they do not agree on."""
        wrong = [f"{one.number}: {what}" for one in self.recordings for what in one.check()]
        read = [int(one.folder.name) for one in self.recordings]
        wrong += [f"{n}: no live.json: its program was stopped before it had begun" for n in _numbers(self.folder) if n not in read]
        for one in self.recordings:
            if one.number != int(one.folder.name):
                wrong.append(f"{one.folder.name}: says that it is recording {one.number}")
            for name in ("session", "animal"):
                if one.about[name] != self.recordings[0].about[name]:
                    wrong.append(f"{one.number}: of {name} {one.about[name]}, and recording {read[0]} of {self.recordings[0].about[name]}")
        return wrong


@dataclass(frozen=True)
class Session:
    """One recording."""

    folder: Path
    about: dict  #: live.json
    storage_root: Path | None = None

    @property
    def number(self) -> int:
        """Which of the session's recordings this is."""
        return self.about["number"]

    @property
    def revision(self) -> int:
        """Which additions the program that recorded it knew: 1 is the first, and it only goes up. **One you do not know is read all the same**;
        what it added is there under its own name, or in a flag bit that means nothing to `trusted`."""
        return self.about["revision"]

    @cached_property
    def rows(self) -> np.recarray:
        """One row for every image pulse: the columns `live.json` names, as `rows.left_fine_x`."""
        return _rows_of(self.folder / "live.bin", dtype_of(self.about["rows"])).view(np.recarray)

    @cached_property
    def exchanges(self) -> np.recarray:
        """Every exchange of times with the rig: what `mid_ns` was made with, and can be made with again from `mid_pc_ns`."""
        return _rows_of(self.folder / "exchanges.bin", dtype_of(self.about["exchanges"])).view(np.recarray)

    @cached_property
    def trusted(self) -> np.ndarray:
        """Which rows' samples said that their time may be trusted, as they said it live."""
        return (self.rows["sample_flags"] & Flag.CLOCK_TRUSTED) != 0

    @cached_property
    def promised(self) -> np.ndarray:
        """**Which rows' `mid_ns` is right within `mid_error_ns`: the mask for an analysis.** Those that were trusted, less
        the whole second before the trust ended or the run number changed: a clock that was set shows only in the next answer,
        so the last samples before it may be wrong and not know (`docs/contracts/time-messages.md`)."""
        out, sampled = self.trusted.copy(), np.flatnonzero(self.rows["sent"])
        trusted, run, sent = out[sampled], self.rows["run"][sampled], self.rows["sent_pc_ns"][sampled]
        ends = np.flatnonzero(trusted[:-1] & (~trusted[1:] | (run[1:] != run[:-1]))) + 1
        for end in ends:
            out[sampled[np.searchsorted(sent, sent[end] - DOUBTED_NS) : end]] = False
        return out

    @cached_property
    def middles(self) -> tuple[np.ndarray, np.ndarray]:
        """`mid_pc_ns` and `mid_pc_error_ns`, with **a count's first half second worked back** from the first row that has them.
        Nobody can know them while it goes on: a camera's clock is placed on this PC's by the quickest image of half a second.
        Where they stay unknown it is 0 and 4294967295, as in the rows. An image whose camera gave no time of its own says nothing of
        its middle: the other eye's does, or nobody."""
        rows = self.rows
        middle, error = np.array(rows["mid_pc_ns"]), np.array(rows["mid_pc_error_ns"])
        shutters = {eye: rows[f"{eye}_camera_ns"] + rows[f"{eye}_exposure_ns"].astype(np.int64) // 2 for eye in ("left", "right")}
        timed = {eye: (rows[f"{eye}_came"] == 1) & rawvideo.knows_time(rows[f"{eye}_camera_ns"]) for eye in shutters}
        for count in np.unique(rows["restarts"]):
            of = np.flatnonzero(rows["restarts"] == count)
            first = int((middle[of] != 0).argmax())
            if middle[of[first]] == 0:
                continue
            made, off = np.zeros((2, first), np.int64), np.full((2, first), np.inf)
            for k, (eye, shutter) in enumerate(shutters.items()):
                came = timed[eye][of]
                early, anchors = np.flatnonzero(came[:first]), first + np.flatnonzero(came[first:] & (middle[of[first:]] != 0))
                if not len(anchors):
                    continue
                at = of[anchors[0]]
                before = shutter[at] - shutter[of[early]]
                made[k, early] = middle[at] - before
                off[k, early] = float(error[at]) + TOGETHER_NS + np.ceil(FASTEST * before)
            apart = np.isfinite(off).all(0) & (np.abs(made[0] - made[1]) > TOGETHER_NS + off.min(0))
            good = np.flatnonzero(np.isfinite(off).any(0) & ~apart)
            best = off[:, good].argmin(0)
            middle[of[good]], error[of[good]] = made[best, good], off[best, good]
        return middle, error

    @cached_property
    def settings(self) -> list[dict]:
        """Each change of a setting, in order."""
        return _lines(self.folder / "settings.jsonl")[0]

    @cached_property
    def events(self) -> list[dict]:
        return _lines(self.folder / "events.jsonl")[0]

    @cached_property
    def storage(self) -> Path | None:
        """This session's folder for video; None if it was not said where the root is."""
        return None if self.storage_root is None else self.storage_root / self.about["storage"]["path"]

    @cached_property
    def _stored(self) -> dict:
        if self.storage is None:
            name = self.about["storage"]["root"]
            raise FormatError(f"say where the storage root {name!r} is: files.open(folder, storage=...)")
        try:
            stored = json.loads((self.storage / "storage.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise FormatError(f"{self.storage}: no storage.json: {e}") from e
        if not isinstance(stored, dict) or stored.get("format") != "xgaze-storage" or stored.get("version") != FORMAT_VERSION:
            raise FormatError(f"{self.storage / 'storage.json'}: not xgaze-storage version {FORMAT_VERSION}")
        if stored.get("recording") != self.about["recording"]:
            raise FormatError(f"{self.storage}: another session's video")
        return stored

    @cached_property
    def copies(self) -> list[dict]:
        """What `xgaze-copy` did with the files that were recorded here, line by line; empty on the lab's storage."""
        path = self.storage / "copies.jsonl"
        return _lines(path)[0] if path.is_file() else []

    @cached_property
    def moved(self) -> set[str]:
        """Files that are not here any more, since their copy on the lab's storage was checked: "video/left-0001.ximg"."""
        checked = {line["file"] for line in self.copies if line.get("event") == "checked"}
        return {name for name in checked if not (self.storage / name).is_file()}

    @cached_property
    def _patch_rows(self) -> np.ndarray:
        return _rows_of(self.folder / "patches.bin", dtype_of(self.about["patches"]))

    def patches(self, row: int) -> dict[str, EyePatches]:
        """The patches of that row of `rows`, by eye: "left" and "right". They lie beside the rows, so no storage is needed."""
        row = range(len(self.rows))[row]  # an IndexError for a row that is not there, and -1 is the last
        kept = self._patch_rows
        at = int(np.searchsorted(kept["row"], row))
        if at == len(kept) or kept["row"][at] != row:
            return {"left": EyePatches(), "right": EyePatches()}
        one = kept[at]

        def patch(name: str) -> Patch | None:
            x, y = one[f"{name}_at"].tolist()
            return None if x < 0 else Patch((x, y), np.array(one[name]))

        return {eye: EyePatches(patch(f"{eye}_p1"), patch(f"{eye}_p4")) for eye in ("left", "right")}

    def why_not_whole(self, eye: Eye | str, row: int) -> str | None:
        """Why that row of `rows` has no whole image of that eye (`Eye.LEFT` or "left"): `"incomplete"`, one came and was not whole; `"never came"`;
        or `"one of them"`, where the files cannot say which. None if a whole one came.

        A camera does not say which pulse an incomplete image was of, so a line counts those between two whole images. Where that is as many as there
        are pulses without one in between, each of them was incomplete; where it is not, there were both kinds, and nobody knows which was where."""
        side = eye if isinstance(eye, str) else Eye(eye).name.lower()
        if side not in ("left", "right"):
            raise ValueError(f"no eye: {eye!r}")
        return (None, "never came", "incomplete", "one of them")[self._not_whole[side][range(len(self.rows))[row]]]

    @cached_property
    def _not_whole(self) -> dict[str, np.ndarray]:
        return {side: self._not_whole_of(side) for side in ("left", "right")}

    def _not_whole_of(self, side: str) -> np.ndarray:
        """For each row 0 where that eye's image came whole, else the place of `why_not_whole`'s answer among its four."""
        came, pulses, restarts = self.rows[f"{side}_came"] == 1, self.rows["pulse"].astype(np.int64), self.rows["restarts"]
        lines = [e for e in self.events if e["event"] == "image_incomplete" and e["eye"] == side]
        out = np.where(came, 0, 1).astype(np.uint8)
        damaged = any("damaged" in wrong for wrong in _lines(self.folder / "events.jsonl")[1])
        closed = self.about.get("closed") is not None
        if (damaged or any(e["event"] == "notes_lost" for e in self.events) or any(e["restarts"] is None for e in lines)
                or closed and (not self.events or self.events[-1]["event"] != "closed")):
            out[~came] = 3  # a line that is not there, or does not say of which count it is, may be about any of them
        elif not closed:
            # By the rows, and by when the images came: an image put too far on makes rows of pulses that never were.
            arrived = np.maximum(self.rows["left_arrived_ns"], self.rows["right_arrived_ns"])
            late = np.flatnonzero(arrived > arrived.max(initial=0) - OWED_S * 1e9)
            owed = min(max(0, len(out) - math.ceil(OWED_S * self.about["rate_hz"])), late[0] if len(late) else len(out))
            out[owed:][~came[owed:]] = 3
        for count in np.unique(restarts):
            first, end = np.searchsorted(restarts, count), np.searchsorted(restarts, count, side="right")
            its, whole = pulses[first:end], pulses[first:end][came[first:end]]
            # Up to this eye's first whole image here, its camera need not have seen yet that the count started over: a line that tells of
            # these may name an earlier count.
            here, gone = out[first:end], ~came[first:end]
            here[its < (whole[0] if len(whole) else math.inf)] = 3

            def before(line: dict, whole=whole) -> float:
                if line["before"] is not None:
                    return line["before"]
                # The line was written before the next whole image came, if one did; `pulse` is the last whole one's before that, or 0.
                at = np.searchsorted(whole, line["pulse"], side="right")
                return int(whole[at]) if at < len(whole) else math.inf

            # Between which two whole images, neither of them in it, and how many; those that share a gap are one.
            stretches: list[list] = []
            for low, high, many in sorted((-1 if e["after"] is None else e["after"], before(e), e["count"]) for e in lines if e["restarts"] == count):
                if stretches and low < stretches[-1][1]:
                    stretches[-1][1:] = max(high, stretches[-1][1]), stretches[-1][2] + many
                else:
                    stretches.append([low, high, many])
            for low, high, many in stretches:
                places = high - low - 1 - np.count_nonzero((whole > low) & (whole < high))
                # More than there are places, or no row where it ends: that whole image was of a later count, which this eye had not seen begin.
                if high in whole and many <= places:
                    # Where it begins there is a row, or the recording began within it; else it may be of another count too.
                    here[gone & (its > low) & (its < high)] = 2 if many == places and (low in whole or first == 0) else 3
                    continue
                # Nobody knows how many places there are. They may have been the next count's too: up to its first whole one, which is said above.
                here[gone & (its > low)] = 3
        return out

    def video_files(self, eye: Eye, every: bool = False) -> list[VideoFile]:
        """That eye's files, in order. With `every`, instead those of the images condensed video keeps so often whatever the
        eye does (`left-every-0001.ximg`): the same images may lie in a file of the others too, where the session's end kept them."""
        self._stored  # noqa: B018
        side, out = Eye(eye).name.lower(), []
        pattern = re.compile(rf"{side}-every-(\d+)" if every else rf"{side}-(\d+)")
        # An original beside its own packed copy goes first.
        paths = {path.stem: path for ending in (PACKED, ".ximg") for path in (self.storage / "video").glob(f"{side}-*{ending}")}
        for path in paths.values():
            if not (number := pattern.fullmatch(path.stem)):
                continue
            about = path.with_suffix(".json")
            out.append(VideoFile(path, Eye(eye), int(number[1]),
                                 _description(about) if about.is_file() else None))
        return sorted(out, key=lambda file: file.number)

    def video(self, eye: Eye, every: bool = False) -> Iterator[Record]:
        """Every whole image that was kept of that eye, in the order they came; with `every`, those of `video_files(every=True)`."""
        files = self.video_files(eye, every)
        if gone := self._moved_of(Eye(eye).name.lower()):
            raise FormatError(f"{self.storage}: {len(gone)} files of this video are on the lab's storage now, and not here. Say where that is")
        for file in files:
            try:
                yield from file.records()
            except rawvideo.CutShort:
                continue  # `check` names it

    def position(self) -> np.ndarray:
        """Each row's place in the session, in pulses from the first, though the pulse count starts over."""
        restarts, pulse = self.rows["restarts"], self.rows["pulse"].astype(np.int64)
        step = np.where(restarts[1:] == restarts[:-1], pulse[1:] - pulse[:-1], 1)
        return np.r_[0, step.cumsum()][: len(pulse)]

    # Whether the two eyes stand on one trigger --------------------------------------------------------

    @cached_property
    def _compared(self) -> _Lines:
        """Read from the file itself, for a line that is lost or cannot be read counts here: it may have said that what was proven holds no longer."""
        restarts, pulse, closed = self.rows["restarts"], self.rows["pulse"], self.about["closed"]
        begins = {int(restarts[at]): int(pulse[at]) for at in np.unique(restarts, return_index=True)[1]}
        rows_gone = closed is None or closed.get("rows_lost") != 0  # there may have been a count after the last row
        path = self.folder / "events.jsonl"
        texts = path.read_bytes().split(b"\n") if path.is_file() else [b""]
        of: dict[int, dict[int, Compared]] = {}
        out = _Lines({}, {}, {}, set(), {}, [])
        if type(self.revision) is not int or self.revision < 1:  # nobody can say then which events it may have
            out.refused[None] = [f"live.json: revision is {json.dumps(self.revision)}, and it is a whole number from 1 on. No two eyes are paired"]
            return out
        known = self.revision <= REVISION  # then so is every event that it can have
        if closed is not None:
            if _sum_differs(path, closed.get("events.jsonl") or {"bytes": None}):
                out.dark[None] = "events.jsonl is not as it was written, and a line that is lost or damaged may have said how the two eyes stand here"
            elif type(closed.get("notes_lost")) is not int or closed["notes_lost"] != 0:
                out.dark[None] = "events were lost while recording, and one may have said how the two eyes stand here"
        for number, text in enumerate(texts, 1):
            if not text and number == len(texts):
                break
            line, at = _object_of(text), f"events.jsonl, line {number}"
            unread = f"{at}, cannot be read, and may have said how the two eyes stand here"
            if line is None:
                if closed is not None or number < len(texts) or not _is_front(text):
                    out.dark.setdefault(None, unread)
                else:
                    self._read_cut(text, unread, known, of, out)
                continue
            event = line["event"]
            if event == "notes_lost":
                out.dark.setdefault(None, f"{at}: events were lost while recording, and one may have said how the two eyes stand here")
            elif closed is None and _is_two(event, text):
                out.dark.setdefault(None, unread)
                out.wrong.append(f"{at}: two lines in one: it has a key that no event {json.dumps(event)} has, so nothing is proven of the two eyes")
            elif event not in EVENTS and closed is None and (known or _is_nearly(_event_in(text))):
                out.dark.setdefault(None, unread)
                how = (f"no program of revision {self.revision} writes an event {json.dumps(event)}" if known
                       else f"the event {json.dumps(event)} is one byte from a known one")
                out.wrong.append(f"{at}: {how}: damaged, so nothing is proven of the two eyes")
            if event not in ("eyes_compared", "pulses_judged"):
                continue
            count, eyes = line.get("restarts"), event == "eyes_compared"
            whole, what = None, ""
            if type(count) is not int:
                what = f"it does not say which count it is about: restarts is {json.dumps(count)}"
            elif count not in begins:
                if rows_gone and count > max(begins, default=-1):
                    continue  # that count's first row was never written
                what = f"it is about count {count}, which the recording does not have"
            elif eyes and type(line.get("first")) is int and line["first"] < begins[count]:
                what = f"first is {line['first']}, before count {count}'s first row, {begins[count]}"
            else:
                whole, what = count, _cannot_be(line) if eyes else _cannot_be_judged(line)
            if what and eyes:
                whose = "The recording" if whole is None else f"Count {whole}"
                out.refused.setdefault(whole, []).append(f"{at}: eyes_compared cannot be read: {what}. {whose} is refused")
            elif what:
                whose = "the recording" if whole is None else f"count {whole}"
                out.unproved.add(whole)
                out.wrong.append(f"{at}: pulses_judged cannot be read: {what}. No image of {whose} is proven")
            elif eyes:
                of.setdefault(count, {})[line["first"]] = Compared(
                    line["state"], *(line.get(name) for name in ("behind", "triggers", "by", "suspected_behind", "suspected_triggers")), line.get("why") or "",
                    line["first"])
            else:
                out.judged.setdefault(count, []).append(line)
        out.of.update({count: [lines[first] for first in sorted(lines)] for count, lines in of.items()})
        return out

    @staticmethod
    def _read_cut(text: bytes, unread: str, known: bool, of: dict[int, dict[int, Compared]], out: _Lines) -> None:
        """What the last line of a killed recording may have said, by its front, which is as it was written."""
        name = _event_in(text)
        event = name.decode("utf-8", "replace") if name is not None else None
        # A number counts only with what comes after it: its digits may have gone on.
        count, first = (int(found[1]) if (found := re.search(rb'"%s"\s*:\s*(\d+)\s*[,}]' % key, text)) else None for key in (b"restarts", b"first"))
        if _is_two(event, text):
            out.dark.setdefault(None, unread)
        elif event == "pulses_judged":
            out.unproved.add(count)
        elif event == "eyes_compared" and count is not None and first is not None:
            of.setdefault(count, {})[first] = Compared("not known", why=unread, first=first)
        elif event == "eyes_compared":
            out.dark.setdefault(count, unread)
        elif event in (None, "notes_lost") or (event not in EVENTS and (known or _is_nearly(name))):
            out.dark.setdefault(None, unread)

    def eyes(self, restarts: int, pulse: int) -> Compared:
        """How the two eyes stand to each other in that row: by the last line of its count with the greatest `first` at or below its pulse. **`not known`
        where no line says**, and where one that was lost or cannot be read may have. It is the first of the two proofs that a pair needs (`pairs`).
        Raises `FormatError` where the count's lines, or the recording's, cannot be."""
        lines = self._compared
        for about in (None, int(restarts)):
            if about in lines.refused:
                raise FormatError(f"{self.folder}: {lines.refused[about][0]}")
        for about in (None, int(restarts)):
            if about in lines.dark:
                return Compared("not known", why=lines.dark[about])
        hold = [one for one in lines.of.get(int(restarts), ()) if one.first <= int(pulse)]
        return hold[-1] if hold else Compared("not known")

    def pairs(self) -> Iterator[tuple[int, int]]:
        """Each trigger that both eyes have an image of, where it is proven which images those are: the left image's row and the right one's, as places in
        `rows`. Together they are one row, and apart by k, row `p + k` of the eye that is not behind and row `p` of the one behind.

        **It takes two proofs that do not rest on each other:** the line that holds (`eyes`), and each image's own (`in_doubt`, and `pulses_judged` over it),
        which must come to the same pulse. So a line that took an answer back and was lost leaves no wrong pair whose images were in doubt.

        **Nothing where it is `not known`, whatever is suspected**, and nothing over the end of a stretch: the next one is placed by its own proof. Nothing
        either of a count whose lines, or whose pulses, cannot be: `check` names it. Raises `FormatError` where that is the whole recording."""
        if None in self._compared.refused:
            raise FormatError(f"{self.folder}: {self._compared.refused[None][0]}")
        for left, right, agree in self._by_the_lines():
            yield from zip(left[agree].tolist(), right[agree].tolist(), strict=True)

    def _by_the_lines(self) -> Iterator[tuple[np.ndarray, np.ndarray, np.ndarray]]:
        """For each stretch, the rows of the pairs whose images are both proven, and whether those proofs come to one pulse too."""
        lines, rows = self._compared, self.rows
        if None in lines.dark or None in lines.unproved:
            return
        for count in sorted(lines.of):
            if count in lines.refused or count in lines.dark or count in lines.unproved:
                continue
            at = np.flatnonzero(rows["restarts"] == count)
            pulse = rows["pulse"][at].astype(np.int64)
            if not len(at) or (np.diff(pulse) <= 0).any():
                continue
            proven, true = self._proven(count, at, pulse)
            last = int(pulse[-1])
            begin = [int(np.searchsorted(pulse, one.first)) if one.first <= last else len(at) for one in lines.of[count]]
            for one, start, end in zip(lines.of[count], begin, [*begin[1:], len(at)], strict=True):
                if one.state == "not known" or start == end or (shift := one.triggers) > last:
                    continue
                stretch = pulse[start:end]
                other = np.searchsorted(stretch, stretch + shift)  # the row of the eye not behind, for each row of the one behind
                here = np.flatnonzero(other < len(stretch))
                here = here[stretch[other[here]] == stretch[here] + shift]
                left, right = start + here, start + other[here]
                if one.behind == "right":
                    left, right = right, left
                both = proven["left"][left] & proven["right"][right]
                left, right = left[both], right[both]
                yield at[left], at[right], true["left"][left] == true["right"][right]

    def _proven(self, count: int, at: np.ndarray, pulse: np.ndarray) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
        """By eye, for the rows `at` of a count: whether its image's pulse is proven, and which it is. The last line that covers a row wins over its `in_doubt`."""
        proven, true, last = {}, {}, int(pulse[-1])
        for eye in ("left", "right"):
            sure = (self.rows[f"{eye}_in_doubt"][at] == 0) & (self.about.get("pulse_from") == "box")
            off = np.zeros(len(at), np.int64)
            for line in self._compared.judged.get(count, ()):
                if line["eye"] == eye and line["first"] <= last and line["last"] >= 0:
                    stretch = slice(np.searchsorted(pulse, max(line["first"], 0)), np.searchsorted(pulse, min(line["last"], last), "right"))
                    sure[stretch], off[stretch] = line["state"] != "not known", line.get("off") or 0
            proven[eye], true[eye] = sure & (self.rows[f"{eye}_came"][at] == 1), pulse + off
        return proven, true

    # What is wrong -------------------------------------------------------------------------------------

    def check(self) -> list[str]:
        """Everything that is missing, cut or damaged, in words; an empty list for a whole recording. It reads
        every byte, the video's too. Without `storage` it says that video was not looked at."""
        wrong = [*self._check_session(), *self._check_rows(), *self._check_losses(), *self._check_patches(), *self._check_compared()]
        if self.storage is None:
            root = self.about["storage"]["root"]
            return [*wrong, f"video: not looked at, for it was not said where the storage root {root!r} is"]
        try:
            return [*wrong, *self._check_copying(), *self._check_video(Eye.LEFT), *self._check_video(Eye.RIGHT)]
        except FormatError as e:
            return [*wrong, str(e)]

    def _check_session(self) -> list[str]:
        closed, rows = self.about["closed"], self.rows
        wrong = []
        if closed is None:
            last = f"after pulse {rows['pulse'][-1]} of run {rows['run'][-1]}" if len(rows) else "before the first row"
            wrong.append(f"not closed: the recording stopped without its end, {last}")
        size = (self.folder / "live.bin").stat().st_size if (self.folder / "live.bin").is_file() else None
        if size is None:
            wrong.append("live.bin: not there")
        elif over := size % self.about["rows"]["bytes"]:
            wrong.append(f"live.bin: cut {over} bytes into row {len(rows)}")
        for name in ("events.jsonl", "settings.jsonl"):
            wrong += _lines(self.folder / name)[1]
        met = self.folder / "exchanges.bin"
        if not met.is_file():
            wrong.append("exchanges.bin: not there")
        elif over := met.stat().st_size % self.about["exchanges"]["bytes"]:
            wrong.append(f"exchanges.bin: cut {over} bytes into record {len(self.exchanges)}")
        for name in ("live.bin", "events.jsonl", "settings.jsonl", "exchanges.bin") if closed else ():
            wrong += _sum_differs(self.folder / name, closed[name])
        return wrong

    def _check_rows(self) -> list[str]:
        rows, wrong = self.rows, []
        if self.about.get("pulse_from") not in ("camera", "box"):
            wrong.append(f"live.json: pulse_from is {self.about.get('pulse_from')!r}, and neither camera nor box")
        if not len(rows):
            return wrong
        run, pulse = rows["run"], rows["pulse"]
        told = {(e["run"], e["first"], e["last"]) for e in self.events if e.get("event") == "absent"}
        same = rows["restarts"][1:] == rows["restarts"][:-1]
        for at in np.flatnonzero(same & (pulse[1:] != pulse[:-1] + 1)):
            before, after = int(pulse[at]), int(pulse[at + 1])
            if after <= before:
                wrong.append(f"live.bin: row {at + 1} goes back from pulse {before} to {after}")
            elif (int(run[at]), before + 1, after - 1) not in told:
                wrong.append(f"live.bin: no rows for pulses {before + 1} to {after - 1} of run {run[at]}")
        # No exposure ends after its image is here: a middle after every image of its row came is a clock placed wrong
        # (pitfall P46). After the last of them, since two exposures need not begin together and the row's middle is either's.
        came = [(rows[f"{eye}_came"] == 1, rows[f"{eye}_arrived_ns"].astype(np.int64)) for eye in ("left", "right")]
        last = np.maximum(*(np.where(here, arrived, -1) for here, arrived in came))
        late = (came[0][0] | came[1][0]) & (rows["mid_pc_ns"] != 0) & (rows["mid_pc_ns"].astype(np.int64) > last)
        if late.any():
            wrong.append(f"live.bin: the middle of the exposure after its images came, in {int(late.sum())} rows, first in row {int(late.argmax())}")
        wrong += self._check_time_of(*came)
        for eye in ("left", "right"):
            for signal in ("fine", "coarse"):
                good = rows[f"{eye}_{signal}_mark"] == Mark.GOOD
                x, y = (np.isfinite(rows[f"{eye}_{signal}_{axis}"]) for axis in "xy")
                refused = np.isfinite(rows[f"{eye}_refused_{signal}_x"])
                for bad, what in (((good != x) | (good != y), "a mark and its number disagree"),
                                  (good & refused, "a refused number beside a good mark")):
                    if bad.any():
                        wrong.append(f"live.bin: {eye} {signal}: {what}, first in row {int(bad.argmax())}")
        return wrong

    def _check_time_of(self, *came: tuple[np.ndarray, np.ndarray]) -> list[str]:
        """Whose time each row carries, how sure each image's pulse is, and why there is no P1, against whose image came, when, and what it gave.
        `came`: for each eye, whether its image came, and when."""
        rows, of = self.rows, self.rows["time_of"]
        (left, left_at), (right, right_at) = came
        bad = [(of > 2, "time_of is above 2"), ((of == 1) & ~left | (of == 2) & ~right, "time_of names an eye whose image did not come"),
               ((of == 0) & (left | right), "time_of is 0, and an image came")]
        # An arrival is the first one's. Of a sample, only the images in it count; and the exposure's middle is of the surer clock, which no row shows.
        no_sample, arrival = rows["sent"] == 0, (rows["sample_flags"] & Flag.ARRIVAL_TIME) != 0
        known = [np.where(at != 0, at, np.iinfo(np.int64).max) for at in (left_at, right_at)]
        in_it = [~np.isin(rows[f"{eye}_fine_mark"], (Mark.LATE, Mark.NO_IMAGE)) for eye in ("left", "right")]
        both = left & right & np.where(no_sample, True, arrival & in_it[0] & in_it[1] & (left_at != 0) & (right_at != 0))
        first = np.where(both, np.where(known[0] <= known[1], 1, 2), 0)
        for k in range(2):  # both came, and one of them was not in the sample
            first[left & right & ~no_sample & arrival & in_it[k] & ~in_it[1 - k]] = k + 1
        bad.append(((first != 0) & (of != first) & np.isin(of, (1, 2)), "time_of is not the eye whose image arrived first"))
        for eye, came in (("left", left), ("right", right)):
            why = (rows[f"{eye}_found_flags"] & 3) != 0  # the bits that this reader knows
            bad += [(why & ~came, f"{eye}_found_flags says why there is no P1, and no image came"),
                    (why & came & np.isfinite(rows[f"{eye}_found_p1_x"]), f"{eye}_found_flags says why there is no P1, beside a P1")]
            doubt = rows[f"{eye}_in_doubt"]
            bad.append(((doubt == 254) == came, f"{eye}_in_doubt and {eye}_came disagree on whether an image came"))
            if self.about.get("pulse_from") == "camera":
                bad.append((came & (doubt < 254), f"{eye}_in_doubt says how sure a pulse is, and nothing here could check it"))
        return [f"live.bin: {what}, in {int(where.sum())} rows, first in row {int(where.argmax())}" for where, what in bad if where.any()]

    def _check_losses(self) -> list[str]:
        """What the recorder itself said it could not write."""
        names = {"rows_lost": "rows", "patches_lost": "patches", "video_lost": "images of the video",
                 "notes_lost": "events or settings' changes", "not_noted": "words on images or samples",
                 "exchanges_lost": "exchanges of times with the rig"}
        wrong: list[str] = []
        lost: dict[str, int] = {}
        for event in self.events:
            if event.get("event") in names:
                what = names[event["event"]] + (f", {event['eye']} eye" if "eye" in event else "")
                lost[what] = lost.get(what, 0) + event["count"]
        # The rows may be closed before the video has ended (`video_unfinished`): what was lost after that is said by its own side alone.
        if self.storage is not None and self.about["closed"]:
            try:
                closed = self._stored["closed"]
            except FormatError:  # `_check_copying` says it
                closed = {"images_lost": {}}
            if closed is None:
                wrong.append("video: never finished, though the rows were closed: its drive, or the program, stopped first")
            else:
                lost |= {f"images of the video, {eye} eye": count for eye, count in closed["images_lost"].items() if count}
        closed, notes = self.about["closed"], names["notes_lost"]
        if closed is not None:
            if type(closed.get("notes_lost")) is not int:
                return [*wrong, *self._said_lost(lost), "live.json: closed does not say how many events were lost (notes_lost)"]
            if closed["notes_lost"] > lost.get(notes, 0):  # the last ones had no line any more
                lost[notes] = closed["notes_lost"]
        return [*wrong, *self._said_lost(lost)]

    @staticmethod
    def _said_lost(lost: dict[str, int]) -> list[str]:
        return [f"lost while recording: {count} {what}" for what, count in lost.items()]

    def _check_compared(self) -> list[str]:
        """The lines on how the two eyes stand to each other, and on whose pulse is proven, that cannot be; and where the two contradict each other."""
        lines = self._compared
        wrong = [*(what for whats in lines.refused.values() for what in whats), *lines.wrong]
        if None in lines.refused:
            return wrong
        against = [(int(left[~agree][0]), int(right[~agree][0]), int((~agree).sum())) for left, right, agree in self._by_the_lines() if not agree.all()]
        if against:
            left, right, _ = against[0]
            wrong.append(f"events.jsonl: eyes_compared and what is proven of each image contradict each other, in {sum(n for *_, n in against)} pairs, "
                         f"first of rows {left} (left) and {right} (right). None of them is a pair")
        return wrong

    def _check_copying(self) -> list[str]:
        wrong, copied = [], self._stored.get("copied")
        if copied and not copied["whole"]:
            wrong.append("the copying to this storage has not come to its end. Run `xgaze-copy` again")
        for part in sorted([*self.storage.glob("*.part"), *(self.storage / "video").glob("*.part")]):
            wrong.append(f"{part.name}: never finished, or a copy that was never checked. Not used")
        return wrong

    def _check_patches(self) -> list[str]:
        path, rows, wrong, closed = self.folder / "patches.bin", self.rows, [], self.about["closed"]
        if not path.is_file():
            return ["patches.bin: not there"]
        kept = self._patch_rows
        if over := path.stat().st_size % self.about["patches"]["bytes"]:
            wrong.append(f"patches.bin: cut {over} bytes into record {len(kept)}")
        if closed and closed["patches.bin"] is None:
            wrong.append("patches.bin: not all of it could be written")
        elif closed:
            wrong += _sum_differs(path, closed["patches.bin"])
        found = np.zeros(len(rows), dtype=bool)
        for name in ("left_found_p1_x", "left_found_p4_x", "right_found_p1_x", "right_found_p4_x"):
            found |= np.isfinite(rows[name])
        stopped = [e["from_row"] for e in self.events if e.get("event") == "patches_stopped"]
        found[min(stopped, default=len(rows)):] = False
        at = kept["row"][kept["row"] < len(rows)].astype(np.int64)
        if (np.diff(at) <= 0).any() or (rows["pulse"][at] != kept["pulse"][: len(at)]).any():
            return [*wrong, "patches.bin: not in the order of the rows"]
        found[at] = False
        if found.any():
            wrong.append(f"patches.bin: none for {int(found.sum())} rows with something found, "
                         f"rows {int(found.argmax())} to {len(found) - 1 - int(found[::-1].argmax())}")
        return wrong

    def _check_video(self, eye: Eye) -> list[str]:
        side, wrong, there, twice = eye.name.lower(), [], [], 0
        for every in (False, True):
            wrong += self._check_files(self.video_files(eye, every), there)
            have = np.concatenate(there) if there else np.empty((0, 3), np.int64)
            twice += len(have) - len(np.unique(have, axis=0))
            if not every:
                kept, there = have, []
        gone = self._moved_of(side)
        if gone:
            wrong.append(f"video of the {side} eye: {len(gone)} files are on the lab's storage, where their copies were checked, and not here")
        for about in (self.storage / "video").glob(f"{side}-*.json"):
            if about.stem not in gone and not any(about.with_suffix(ending).is_file() for ending in (".ximg", PACKED)):
                if _description(about)["kept"] != "for now":
                    wrong.append(f"{about.stem}.ximg: not there")
        if twice:
            wrong.append(f"video of the {side} eye: {twice} images are there twice")
        return wrong + self._missing_images(side, np.concatenate([kept, *there]) if there else kept)

    @staticmethod
    def _check_files(files: list[VideoFile], there: list[np.ndarray]) -> list[str]:
        """What is wrong with each file, alone; what each one's images are known by goes into `there`."""
        wrong = []
        for file in files:
            name, about, looked = file.path.name, file.about, file.looked
            images = looked.headers
            there.append(_known_by(images["pulse"], images["camera_ns"], images["arrived_ns"]))
            if looked.wrong:
                wrong.append(f"{name}: damaged: {looked.wrong}")
            elif about is not None:
                wrong += _differs(name, looked.bytes, looked.crc32, about)
            if file.packed and about is None:
                wrong.append(f"{name}: a copy without its description: the copying was stopped. Run `xgaze-copy` again")
                continue
            if about is None or "images" not in about:
                cut = f", cut {looked.over} bytes into the next" if looked.over else ""
                wrong.append(f"{name}: not finished: {len(images)} whole images{cut}")
                continue
            first, last = about["first"], about["last"]
            if not looked.wrong and (len(images) != about["images"] or
                    (images["pulse"][0], images["pulse"][-1]) != (first["pulse"], last["pulse"])):
                wrong.append(f"{name}: holds other images than its description says")
        return wrong

    def _moved_of(self, side: str) -> set[str]:
        """That eye's video files that went to the lab's storage, by name without ending."""
        return {Path(name).stem for name in self.moved if name.startswith(f"video/{side}-")}

    def _missing_images(self, side: str, have: np.ndarray) -> list[str]:
        """Images that came, belong in the video as it was to be kept, and are not in it."""
        rows = self.rows
        wanted = rows[f"{side}_came"] == 1
        wanted[self._video_stops(side):] = False
        if any(e.get("event") == "condensed" for e in self.events) or self.about["video"]["kept"] == "condensed":
            wanted &= self.condensed_keeps()
        images = _known_by(rows["pulse"], rows[f"{side}_camera_ns"], rows[f"{side}_arrived_ns"])
        three = [("pulse", "i8"), ("camera_ns", "i8"), ("arrived_ns", "i8")]
        in_video = np.isin(images.copy().view(three).ravel(), have.copy().view(three).ravel())
        for stem in self._moved_of(side):
            if stem.startswith(f"{side}-every-"):
                continue  # one image in so many of its stretch: no image of the rest is known by it
            about = self.storage / "video" / f"{stem}.json"
            if not about.is_file():
                continue  # the last file of a killed program, which had none
            about = _description(about)
            in_video |= ((rows["restarts"] == about["restarts"]) & (rows["pulse"] >= about["first"]["pulse"]) &
                         (rows["pulse"] <= about["last"]["pulse"]))
        missing = np.flatnonzero(wanted & ~in_video)
        if not len(missing):
            return []
        return [f"video of the {side} eye: {len(missing)} images are not in it, "
                f"pulses {rows['pulse'][missing[0]]} to {rows['pulse'][missing[-1]]}"]

    def _video_stops(self, side: str) -> int:
        """The first row whose image was not wanted any more, as somebody or something stopped the video."""
        for event in self.events:
            if event.get("event") == "video_stopped":
                run = np.flatnonzero(self.rows["run"] == event["run"])
                if not len(run):
                    return 0
                count = np.flatnonzero(self.rows["restarts"] == self.rows["restarts"][run[0]])  # its pulses rise, whatever the run
                return int(count[0] + np.searchsorted(self.rows["pulse"][count], event[f"{side}_from"]))
        return len(self.rows)

    def condensed_keeps(self) -> np.ndarray:
        """Which rows' images condensed video holds for good: the first and last part, around every row where either
        eye has no good signal, and the stretches kept for an audit (`audits`). `live.json` says how long each is. Not
        the images it keeps so often whatever the eye does: those are in files of their own (`video_files(every=True)`)."""
        rows, place = self.rows, self.position()
        rule, rate = self.about["video"]["condensed"], self.about["rate_hz"]
        start, end, around = (math.ceil(rule[name] * rate - 1e-9) for name in ("start_s", "end_s", "around_s"))
        lost = rows["sent"] == 0
        for eye in ("left", "right"):
            lost = lost | (rows[f"{eye}_fine_mark"] != Mark.GOOD) | (rows[f"{eye}_coarse_mark"] != Mark.GOOD)
        at = place[lost]
        near = np.searchsorted(at, place + around, "right") > np.searchsorted(at, place - around, "left")
        stops = max(self._video_stops("left"), self._video_stops("right"))  # the video's end, and its last part before it
        length = place[stops - 1] + 1 if stops else 0
        return near | (place < start) | (place >= length - end) | self.audits()

    def audits(self) -> np.ndarray:
        """The rows whose images condensed video kept for an audit, and for nothing the tracker saw: a stretch at the start of
        each minute of the lab's clock, the same rows for both eyes (`audit` in `events.jsonl`). An image kept near a loss may
        lie in one too."""
        rows, place = self.rows, self.position()
        out = np.zeros(len(rows), dtype=bool)
        for event in self.events:
            if event.get("event") != "audit":
                continue
            first = np.flatnonzero((rows["restarts"] == event["restarts"]) & (rows["pulse"] == event["pulse"]))
            if len(first):
                out |= (place >= place[first[0]]) & (place < place[first[0]] + event["pulses"])
        return out


def _sum_differs(path: Path, said: dict) -> list[str]:
    """Whether the file is the one that was written."""
    if not path.is_file():
        return [f"{path.name}: not there"]
    crc, size = 0, 0
    with path.open("rb") as file:
        while block := file.read(1 << 22):
            crc, size = zlib.crc32(block, crc), size + len(block)
    return _differs(path.name, size, crc, said)


def _differs(name: str, size: int, crc: int, said: dict) -> list[str]:
    if size != said["bytes"]:
        return [f"{name}: {size} bytes, not the {said['bytes']} that were written"]
    return [] if f"0x{crc:08x}" == said["crc32"] else [f"{name}: damaged: its bytes are not those that were written"]


# A session's DONE ------------------------------------------------------------------------------------------------------


def done(session: str | Path) -> dict | None:
    """What `<session>/xgaze/DONE` says, or None while there is none: wl-xsavefile's DoneMarker, version 1, YAML, which `xgaze-copy --session`
    writes last, once the session is over and each recording is whole on the lab's storage (`docs/contracts/xgaze-files.md`, "DONE")."""
    import yaml  # tests and tools only: nothing in a session reads DONE

    path = _named(session) / "DONE"
    if not path.is_file():
        return None
    said = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(said, dict) or said.get("system") != "xgaze" or said.get("schema_version") != 1:
        raise FormatError(f"{path}: not a DoneMarker of xgaze, version 1")
    return said


def recordings_json(session: str | Path) -> dict | None:
    """What `<session>/xgaze/recordings.json` says, or None: each recording whole, missing or empty with its reason, and the sums of the
    stored files; written by the same run as DONE, and listed in it."""
    path = _named(session) / "recordings.json"
    if not path.is_file():
        return None
    said = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(said, dict) or said.get("format") != "xgaze-recordings" or said.get("version") != FORMAT_VERSION:
        raise FormatError(f"{path}: not the recordings of xgaze, version {FORMAT_VERSION}")
    return said


def check_done(session: str | Path, storage: str | Path) -> list[str]:
    """DONE and recordings.json against the folders, summed again with BLAKE3 by Python alone (`wl_xgaze.blake3`): what differs, in words; an
    empty list if nothing does. A file DONE lists that is not there fails, and so does a file there that DONE does not list. `storage` is
    where the lab's storage root that recordings.json names is here. Slow: it reads every byte in Python."""
    from wl_xgaze import blake3

    session = Path(session)
    said = done(session)
    if said is None:
        return [f"{session}: no DONE"]
    wrong: list[str] = []
    if list(said) != ["schema_version", "system", "transfer_finished_at", "files"]:
        wrong.append(f"DONE: its keys are {list(said)}")
    when = said.get("transfer_finished_at")
    if not isinstance(when, datetime) or when.tzinfo is None:
        wrong.append("DONE: transfer_finished_at has no time zone")
    listed: set[str] = set()
    for one in said.get("files", []):
        name = one["path"]
        if name.startswith("/") or ".." in PurePosixPath(name).parts or name in listed:
            wrong.append(f"DONE: {name}: not a path of the folder, or listed twice")
            continue
        listed.add(name)
        wrong += _same(session / name, name, one, blake3)
    for path in sorted(session.rglob("*")):
        name = path.relative_to(session).as_posix()
        if path.is_file() and name != "DONE" and name not in listed:
            wrong.append(f"{name}: there, and DONE does not list it")
    if "recordings.json" not in listed:
        return list(dict.fromkeys(wrong + ["DONE: does not list recordings.json"]))
    said = recordings_json(session)
    numbers = [one["number"] for one in said["recordings"]]
    if numbers != list(range(1, len(numbers) + 1)):
        wrong.append(f"recordings.json: the recordings are numbered {numbers}, not 1 to {len(numbers)}")
    there = {int(p.name) for p in session.iterdir() if p.is_dir() and p.name.isdigit()}
    if there - set(numbers):
        wrong.append(f"recordings.json: says nothing of recordings {sorted(there - set(numbers))}")
    for one in said["recordings"]:
        n = one["number"]
        if one["state"] != "whole":
            if n in there and (session / str(n) / "live.json").is_file():
                wrong.append(f"{n}: recordings.json says {one['state']}, and it holds a recording")
            continue
        for name, sum_ in one["session_files"].items():
            wrong += _same(session / str(n) / name, f"{n}/{name}", sum_, blake3)
        stored = Path(storage) / one["stored"]["path"]
        for name, sum_ in one["stored"]["files"].items():
            wrong += _same(stored / name, f"{one['stored']['path']}/{name}", sum_, blake3)
    return list(dict.fromkeys(wrong))  # a file that both name is told once


def _same(path: Path, name: str, sum_: dict, blake3) -> list[str]:
    if not path.is_file():
        return [f"{name}: not there"]
    if path.stat().st_size != sum_["bytes"] or blake3.of_file(path) != sum_["blake3"]:
        return [f"{name}: not the bytes DONE was written for"]
    return []
