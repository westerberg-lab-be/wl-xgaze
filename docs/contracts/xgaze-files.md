# The files a session leaves (`xgaze-files`, version 2)

What wl-xgaze writes while it runs: one row for every image pulse, why each refused number was refused, small patches of
the images, and the video. For wl-xsavefile (called wl-xpreproc before), for wl-xcon, and for anybody who reads a session years later. **This page is enough
to build a reader from**; nothing on it needs another version's page.

- Written by `Recorder` (`include/xgaze/record.hpp`), `xgaze-track` and `xgaze-copy`; read by `wl_xgaze.files`. `files.open(folder, storage)` is one recording,
  and its `check()` says in words everything that is missing, cut or damaged; an empty list is a whole recording.
  `files.recordings(…)` lists a session's, and `files.whole(…)` reads them as one, with the gaps between them named.
- **The files describe themselves.** A reader can be built from the JSON alone, and ours is. The tables below are for
  people; `tests/test_files.py` holds them to the files, both ways: every column, event and key that a program writes is here, and nothing else.
- In the tables of keys, `a.b` is the key `b` in the object `a`, a name that begins with a point goes on from the first one of its row, `[]` is each member of
  a list, and `<eye>`, `<setting>`, `<file>` stand for any such name.
- **There are no example sessions of version 2 yet** (Task 15a of [the plan](../superpowers/plans/2026-12-25-files-v2.md) makes them).
- All numbers are little-endian. `f32` is IEEE 754 single precision. There is nothing between columns or rows.
- Ours. Nothing here comes from another eye tracker's files.

## What is settled, and what may change

**Version 2 is being built** (`docs/superpowers/plans/2026-12-25-files-v2.md`; the design is `docs/superpowers/specs/2026-12-23-files-v2-design.md`). This page says what the
programs write today, and nothing that is still to come. Each step of the plan writes its own part here.

| What | How far it is settled |
|---|---|
| The names, `version`, and the rules of this section | Settled |
| The measurements: every file in the session's folder, and `storage.json` | **Provisional until the review that ends the plan's phase A (Task 15b).** Columns, events and files are still added. After that only additions, by the rule below |
| Everything under `video/`, packed or not, its descriptions, and what is kept of it | **Not settled until Task 29** |

**What a reader must refuse**, and nothing more than the fault touches:

- a recording whose `live.json` has another `format` than `xgaze-files` or another `version` than 2; and, for what it holds, each other JSON file whose keys are listed here
  and whose `format` is not the one given for it, or whose `version` is not 2. They all have one version, and go up together;
- a session whose folder is not named `xgaze`, or whose `DONE` does not have `system` `xgaze`;
- the piece of a recording in which a row's `time_of` is above 2, names an eye whose `came` is 0, or is 0 though an image came; or, where the row shows whose image arrived first, names the other eye ([whose time a row carries](#whose-time-a-row-carries));
- the piece in which bit 0 or 1 of an eye's `found_flags` is on beside a P1 (`found_p1_x` a number), or where its `came` is 0;
- a count, or the whole recording, that a line `eyes_compared` speaks of as it cannot be ([which lines](#what-a-reader-refuses-of-these-lines));
- a recording whose `live.json` has no `pulse_from`, or another value than `"camera"` and `"box"`, null too: nobody can say then what its `pulse` and `in_doubt` mean.

**What a program that writes, copies or removes must refuse is more.** One that meets such a file in a version it does not know, or one that is damaged or could not be read, stops
before it changes anything, and says why. Nothing is lost while a session waits. So:

- `xgaze-copy` copies, changes and removes nothing of a session if one of these is such a file: a recording's `storage.json` or video description, here or on the lab's storage; `live.json`,
  `session_over.json`, `recordings.json` or `lamp_dim_band.<lab_ns>.json` in the folder that `--session` names; or the lab's storage's own mark, `xgaze-lab-storage.json`. A description that is only
  damaged keeps its own video here and stops nothing else. **It looks at all of them again just before each original goes**, of the descriptions at that original's own; and at all of them,
  every description too, after the last one, before it writes `recordings.json` over, and just before `DONE`. One that has changed by then stops it, and nothing more is removed. What changes
  after that last look is not seen;
- `xgaze-track --record` and the console's `open` begin no recording in a folder, the session's or the one under the storage root, that holds such a file, video descriptions aside;
- `xgaze-track --session-over` and `close` with `over` write no `session_over.json` in a folder that is not named `xgaze`, or that holds such a file.

**One thing is not refused:** a session that goes on by itself after a restart of the tracker is recorded beside whatever lies there. `xgaze-copy` then refuses the session, with nothing lost.

Version 1 is another format, with other names (its folder is called `xeyes`), and only simulated sessions were ever written in it. No program of version 2 reads it. Its page is `xeyes-files.md`, which is frozen.

**What may be added without a new version** (agreed with wl-xsavefile, 2026-12-23): an event, a JSON key, a column or a bit of a flag, if a reader that does not know it still reads
everything else rightly. So a reader:

- takes each column's offset and the row's size from `live.json`, never from this page: a column more may make the row longer;
- never refuses an event, a key, a column or a flag's bit that it does not know. It keeps the event as a note and passes over the rest. In a killed recording an unknown name can also be a damaged one ([what then](#whether-the-two-eyes-stand-on-one-trigger));
- never refuses a `revision` that it does not know.

**`revision`**, in `live.json`, is a whole number, never null: which additions the program could write. Without it, a file that has no line of some event could not say
whether the thing never happened or the program could not tell of it yet. **Everything else is another version:** a changed meaning, unit, type or name, something taken away, and
anything that a reader must know in order not to go wrong.

| `revision` | Since | What it added |
|---|---|---|
| 1 | 2026-12-26 | The first of version 2: everything on this page. Until Task 15b the steps of the plan add to it and it stays 1 |

The packing of video has a `version` of its own ("Packed video"), and so have the records in a video file (`raw-video.md`), `improved/` (`improved.md`, 0 until it is agreed) and the `schema_version` of `DONE`.

## Two places

```
<session>/xgaze/recordings.json   written by xgaze-copy first, when the session is over and all of it is on the lab's storage ("DONE", below)
<session>/xgaze/DONE              wl-xsavefile's DoneMarker v1, YAML, written last and once by xgaze-copy ("DONE", below)
<session>/xgaze/session_over.json wl-xcon's word that the session is over, where no recording could take it ("DONE", below); seldom there
<session>/xgaze/lamp_dim_band.<lab_ns>.json  changes of the lamp warning's band that no recording could take (below); seldom there
<session>/xgaze/<n>/              in the session's own folder: recording 1, 2, ...
    live.json                     what the columns are, the program, the cameras as they said, the optics, the settings, how it ended
    live.bin                      one row a pulse
    events.jsonl                  what happened, one line each
    settings.jsonl                every change of a setting, one line each
    exchanges.bin                 every exchange of times with the rig
    patches.bin                   the pixels around P1 and P4, of 8 or 16 bits as live.json says
<storage root>/<under>/<n>/       for video alone, outside the session's folder, the same number: too large for what archives it
    storage.json                  the same `recording` id, and what the video came to
    video/left-0001.ximg          one minute of one eye
    video/left-0001.json          what is in it
    video/left-every-0001.ximg    condensed only: the image every `condensed_every_ms`, never let go
    improved/<n>/                 the same measurements read again afterward: docs/contracts/improved.md. Not copied: one
                                  made here before the copy stays here (XY-034)
```

**Patches lie beside the rows, not beside the video:** a video drive that fails, fills or is not there costs video, and no patch.

After a session `xgaze-copy` takes the second place to the lab's storage, with the video packed ("On the lab's storage", below).

**Each recording has a folder of its own in both places, always, also when a session has only one.** `number` in `live.json` and `storage.json`
says which it is, and the folder's name does. A session has more than one when somebody closed it and opened it again, or when the program stopped and was
started again (`docs/contracts/faults.md`). Each recording is complete by itself, and **none is ever written to again**, closed or killed:
the next takes the number after the highest in either place. A number may be missing or hold nothing: that program was stopped before it had begun.

**Between two recordings nothing is known, and nothing is put there.** Each counts its rows, its `restarts` and perhaps its pulses from its own
beginning, so **a row of a session is named by `number`, `restarts` and `pulse`**, and another recording's samples carried another `run`. The gap
is the time from one recording's last `lab_ns` to the next one's first; if the first of the two has `closed: null`, its program was stopped.

`live.json` names the storage root and gives the path under it, number and all (`storage`). **Where that root is on a given machine is in no
file**: the reader is told. Where it is in the lab is not decided yet, and the recorder has no default for it.

**Whose files these are, they say themselves.** `session` in `live.json` and in `storage.json` is the session's id as wl-xcon gives
it, and `animal` in `live.json` the animal's. So a folder copied to the wrong place is caught: `files.open(folder, session="…")`
refuses the files of another session, and files that name none, and the recorder refuses to put a recording beside another session's. Both are `null` for a recording started by hand without them; a
console cannot open one without (`docs/contracts/control.md`).

## How to read a row: good, refused, and not there

**Use a number only where its mark is good.** `fine_x`, `fine_y` are numbers exactly where `fine_mark` is 0, and `coarse_x`,
`coarse_y` exactly where `coarse_mark` is 0; elsewhere they are NaN. Everything that was refused is in columns of its own:

| Columns | What they hold |
|---|---|
| `fine_*`, `coarse_*`, `p1_*`, `pupil_mm`, `lid_*_mm`, the marks `fine_mark`, `coarse_mark` | What was sent live, bit for bit |
| `refused_fine_*`, `refused_coarse_*` | The number found, only where the live mark is **not** good; NaN if nothing was found |
| `judged_fine_mark`, `judged_coarse_mark` | What the image itself says. Differs from the live mark for an image that came too late: live mark 5, judged mark 0 is a **good number that was late**. 5 here: the image came and was never looked at |
| `found_*` | What the finder found, believed or not. Never use one without a mark |

Marks: 0 good, 1 blink, 2 P1 lost, 3 P4 lost, 4 pupil lost, 5 late, 6 not believable, 7 no image. **Fine** is P1 − P4 and
**coarse** is pupil − P1, in the camera's pixels, x to the image's right and y **down**; an image is not mirrored, so looking to
the subject's right moves everything to the image's left. `docs/contracts/live-sample.md` has the rules of both.

**Blinks.** The marks have no pads. `blink_padded` is a separate column: 1 from 50 ms before to 80 ms after an image judged
a blink, in that eye (`blink_pad` in `live.json`). Use it or pads of your own, not both. Our blink begins when the lid
starts down, earlier than the loss of the pupil that those two numbers were measured from.

**Why there is no P1: `found_flags`.** The eye's mark says already that the image gave nothing to use; these bits say why, and there is nothing to mark by them. They are what the
finder said of the image itself, so an image that was found too late for its sample has them too:

| Bit | P1 is not given for this image, because |
|---|---|
| 0 (value 1) | Two or more spots could each be it, and nothing told which. Also where there are more such spots than the finder looks at. The finder then takes neither |
| 1 (value 2) | A spot that would be it, by the P4 it has, is less than half as bright as P1 was when it was last believed |

- Where either bit is on, `found_p1_*` and `found_p4_*` are NaN, there is no fine and no coarse number, sent or refused, and the judged marks are 2, or 1 in a blink. Both can be on.
- **Both off does not say that P1 was there.** A P1 that is hidden, or whose spot has not P1's shape or width, sets neither: mark 2 says that it was lost.
- 0 where `came` is 0 or nobody looked (judged mark 5). Bits 2 to 7 are 0 today; pass over one that you do not know.
- **What no bit tells: a wrong spot can be taken for P1, with both bits off and good marks.** Three cases are known, all in simulated eyes:
  - P1 is hidden, or in one patch with a neighbor that is too large for P1, and another spot stands alone in its place (XY-123).
  - The lamp is so dim that a second spot stands out enough to be looked at and P1 does not (XY-132).
  - **Two spots are so near each other that they are one patch** (XY-163): seen at 0.04 to 0.15 mm apart. Fine was then good and up to 1.2 degrees off in some images; of two alike 0.08 to 0.10 mm apart, about 3 in 100.
    Two alike from 0.16 to 1.2 mm apart, both in view and the pupil traced, gave no wrong fine value in our tests; nor, with the pupil lost, did any two of which both were looked at. That is no proof that a real eye never does.

**A lid at rest over part of the pupil** is no blink while P1 and P4 are clearly seen under it: fine is 0 (good) and coarse is
4 (pupil lost), though `found_*` still has the pupil as far as it was traced. When both are 1, the lid was moving down, or
over the pupil's middle, or near P4, within the last 10 ms.

## What `live.json` says of the program and the rig

What only the session itself could have written down: by the next day a lens has been swapped or a camera's firmware updated, and
nobody can say any more how it was (the completeness review of 2026-12-13). **Each is what the thing itself said, or null; never a copy of
the settings' file.** Every key is in the tables after these.

- **`program`**: `name`, `version`, `commit` (git's, of the tree it was built from), `dirty` (that tree had changes no commit holds), `build`
  (`type`, `compiler`, `sanitizers`), `libraries` (each one's version as it says itself when the program runs, or as its headers say where it
  does not: `zstd`, `libzmq`, `cppzmq`, `nlohmann_json`, `tomlplusplus`) and `system` (the kernel's name and release). `commit` and `dirty` are null for
  a program built outside git. **`back_ends`**: the camera back ends from outside this repository that it was built with (`docs/xcore.md`), a list of `{"name", "commit"}`, empty where there are
  none. `commit` is git's, with `-dirty` where that folder had changes no commit holds, or "not a checkout". `storage.json` has the same.
- **Each eye's `camera_read`**: what the camera said of itself once it was open, read back from it. `read` says how it was asked, or why
  nothing is known: a video file and images pushed by another program say nothing of the camera that made them, and every other field is then
  null. **`back_end`** is the one of `program.back_ends` that read this camera, in the same form, and null for a built-in camera. The rest: `maker`, `model`, `serial`, `firmware`; `gain_mode`, `gain_db`, `black_level`; `pixel_format`, `bits`; `roi` (`x`, `y`,
  `width`, `height` on the sensor); `binning`; `flip_x`, `flip_y`; `trigger` (`source`, `edge`, `delay_ns`); `exposure_mode`; `pixel_repair` and
  `repaired_pixels` (column, row of each); `corrections` (in words: what the camera does to a picture before it is sent); `lines` (`barcode_bit`,
  `exposure_out`, `feeds_sync_box`: which of its lines does what); **`time_stamp`** (`marks`: what moment of the exposure the camera's stamp is,
  and `error_ns`); and `features`, anything else its maker's interface names, as text. The simulated camera's come from its model.
- **Each eye's `side`**: "the animal's own". `left` is always the animal's left eye, whatever side of the image or the rig it is on. Whether its
  image is mirrored is in `optics` (`mirrored`) and `camera_read` (`flip_x`, `flip_y`).
- **Each eye's `optics`** and **`lamp`**: as a person wrote them in the settings' file (`[left.optics]`, `[right.optics]`, `[lamp]`;
  `include/xgaze/setup.hpp` names each). The whole is null where nobody wrote any, and a name that was not written is not there. Optics: `camera` (which one, by the lab's own name), `lens`, `focal_mm`,
  `f_number`, `rings` (extension rings), `filter`, `um_per_px` and `um_per_px_measured` (how and when that scale was measured), `camera_below_deg`,
  `camera_side_deg`, `camera_distance_mm`, `mirrored` (a mirror in the path). Lamp: `led`, `diffuser`, `nd_od`, `cap_ma` (the driver's current
  limit), `meter_w_m2` and `meter_read` (the irradiance at the eye, and how it was read), `below_deg`, `side_deg`, `distance_mm`. **`um_per_px`
  here is recorded, not used**: the tracker's own scale is the camera file's (`camera.um_per_px`) (XY-049).
- **Each eye's `patch_mm`**: how wide a patch (24 pixels) is at the eye, by that scale.
- **`optical_setup`**: one number for all of the above that a person wrote. **The same while the setup, both eyes' optics and the lamp stay as
  they were, another as soon as anything there changes**, so a calibration made under one is not taken for another. It is the CRC-32 (zlib's)
  of `{"lamp": …, "left": …, "right": …, "setup": …}` as JSON with the keys sorted at every level and no spaces, `setup` the setup number and the
  other three as in this file: **text in UTF-8, not escaped** (`Ø` is its two bytes, never `\u00d8`), and **each number as this file writes
  it**, so a focal length written 50 in the settings is `50.0` here and in the text the sum is taken of (Python's `json.dumps(…,
  sort_keys=True, separators=(",", ":"), ensure_ascii=False)` of what it read from this file gives that text); and never 0, which is **not stated**: unless both eyes' optics and the lamp are written down, nobody could tell
  a change. Anyone can work it out again from `live.json` (`tests/test_files.py` does, in Python). Every live sample carries it too
  (`live-sample.md`), and wl-xcon keeps its calibration maps under it (`docs/asks/wl-xcon.md`).
- **`viewing`**: "both", "left" or "right", the eyes that see the screen, where a filter put by hand covers the other; null where nobody said.
  Said when the session is opened (`control.md`) or by `xgaze-track --viewing`.
- **`motors`**: where each slide is. `positions` is null, and `why` says so: no slide reports where it is (XY-004). What each was asked to move
  by is in the events, `motors`.
- **`eye_box`**: `read`, `maker`, `model`, `serial`, `firmware`, as it said; none is built (XY-003), so outside the simulation `read` says so and
  the rest is null.
- **`clocks`** says in words what each clock is; **`pc_boot`** is the PC's boot id (Linux's, `/proc/sys/kernel/random/boot_id`), null where the
  system has none. Times on this PC's clock from two recordings compare only where it is the same.

Temperatures, the eye box's counts and runs, a camera's exposure, gain and black level, and the slides' moves change during a session: they are events (below).

### The keys of `live.json`

| Key | What |
|---|---|
| `format`, `version`, `revision` | `"xgaze-files"`, 2, and the additions the program knew (above) |
| `recording` | the recording's id, drawn at random; `storage.json` and every video description have the same |
| `session`, `animal` | their ids as wl-xcon gives them, or null |
| `number` | which recording of the session this is, from 1 |
| `program.name`, `.version`, `.commit`, `.dirty`, `.build.type`, `.build.compiler`, `.build.sanitizers`, `.libraries.zstd`, `.libraries.libzmq`, `.libraries.cppzmq`, `.libraries.nlohmann_json`, `.libraries.tomlplusplus`, `.system`, `.back_ends` | above |
| `opened_lab_ns` | when the recording was opened, by the lab's clock |
| `rate_hz` | trigger pulses a second |
| `setup` | the number of the arrangement of cameras and lamp, as in every sample; 0 not stated |
| `optical_setup` | above; 0 not stated |
| `settings_number` | the settings number at the opening; each row has its own, `settings`; 0 not stated |
| `viewing` | above |
| `byte_order` | `"little"` |
| `pulse_from` | what the rows' `pulse` was counted by: `"camera"`, each camera's own clock and count ([which pulse an image is](#words-that-sound-alike)). It is always that today, with the simulated eye box too. `"box"`, the eye box's own number, comes with the box (XY-003) |
| `rows.file`, `.bytes`, `.columns[].name`, `.columns[].type`, `.columns[].shape`, `.columns[].offset`, `.columns[].unit`, `.columns[].clock`, `.columns[].means` | `live.bin`: how many bytes a row has, and its columns. `type` is `u`, `i` or `f` and the bits; `shape` is there only where a column holds more than one number; `offset` is in bytes from the row's beginning; `unit` and `clock` are null where there is none |
| `exchanges.file`, `.bytes`, `.columns[].name`, `.columns[].type`, `.columns[].shape`, `.columns[].offset`, `.columns[].unit`, `.columns[].clock`, `.columns[].means` | the same of `exchanges.bin` |
| `patches.file`, `.bytes`, `.columns[].name`, `.columns[].type`, `.columns[].shape`, `.columns[].offset`, `.columns[].unit`, `.columns[].clock`, `.columns[].means` | the same of `patches.bin` |
| `patches.bits.<eye>` | how many bits a pixel of that camera has |
| `marks` | the eight marks in words, from 0 |
| `clocks.rig`, `.pc`, `.lab`, `.camera` | above |
| `pc_boot` | above |
| `barcode.line_bit`, `.inverted`, `.protocol`, `.read_at.ns`, `.read_at.error_ns` | how the cameras read the barcode line ("The lab's time", below) |
| `blink_pad.before_ms`, `.after_ms` | how far `blink_padded` reaches |
| `longest_filled_s` | neither camera silent for longer than this: each pulse still has its row. Longer is one `absent` line |
| `storage.root`, `.path` | the storage root's name, and this recording's folder under it |
| `video.kept`, `.condensed.start_s`, `.condensed.end_s`, `.condensed.around_s`, `.condensed.every_ms`, `.condensed.every_pulses`, `.condensed.audit_s`, `.condensed.audit_every_s`, `.condensed.audit_pulses`, `.minute_s` | what the video began as, `"full"` or `"condensed"`; what condensed keeps ("`video/`", below; there also for full); and how long one file is |
| `space.warn_hours`, `.condense_minutes`, `.patches_hours`, `.rows_hours`, `.condensed_part`, `.condensed_more` | when each step is due as the drive fills (below); the part of full video that condensed is reckoned to keep near losses, and the part it keeps whatever the eye does |
| `eyes.<eye>.camera.name`, `.width_px`, `.height_px`, `.pixel_um`, `.um_per_px`, `.rate_hz`, `.exposure_ms`, `.bits`, `.pixel_format`, `.read_noise_e`, `.well_e`, `.dn_per_e`, `.qe_850`, `.camera_below_deg`, `.lamp_below_deg`, `.image_delay_ms` | the camera's file, `cameras/<model>.toml`, as the tracker used it: what it was told, not what the camera said. `image_delay_ms` is a list of the least and the most, or null: how long after an exposure's end the quickest image of half a second comes |
| `eyes.<eye>.settings.<setting>` | each setting of the finder and the judge at the opening, by its own name: a number, or a list of them. Changes are in `settings.jsonl` |
| `eyes.<eye>.side` | above |
| `eyes.<eye>.camera_read.read`, `.back_end`, `.maker`, `.model`, `.serial`, `.firmware`, `.gain_mode`, `.gain_db`, `.black_level`, `.pixel_format`, `.bits`, `.roi.x`, `.roi.y`, `.roi.width`, `.roi.height`, `.binning`, `.flip_x`, `.flip_y`, `.trigger.source`, `.trigger.edge`, `.trigger.delay_ns`, `.exposure_mode`, `.pixel_repair`, `.repaired_pixels`, `.corrections`, `.lines.barcode_bit`, `.lines.exposure_out`, `.lines.feeds_sync_box`, `.time_stamp.marks`, `.time_stamp.error_ns`, `.features` | above. `features` is an object of names and texts, empty where there are none |
| `eyes.<eye>.optics.camera`, `.lens`, `.focal_mm`, `.f_number`, `.rings`, `.filter`, `.um_per_px`, `.um_per_px_measured`, `.camera_below_deg`, `.camera_side_deg`, `.camera_distance_mm`, `.mirrored` | above |
| `eyes.<eye>.patch_mm` | above |
| `lamp.led`, `.diffuser`, `.nd_od`, `.cap_ma`, `.meter_w_m2`, `.meter_read`, `.below_deg`, `.side_deg`, `.distance_mm` | above |
| `motors.positions`, `.why` | above |
| `eye_box.read`, `.maker`, `.model`, `.serial`, `.firmware` | above |
| `closed.lab_ns` | when the recording ended. **`closed` is null until then** ("How it ends", below) |
| `closed.live.bin.bytes`, `.crc32` | the size of `live.bin` and its CRC-32, as text: `"0x"` and 8 hex digits. The key in `closed` is the file's name, `live.bin` |
| `closed.events.jsonl.bytes`, `.crc32` | the same of `events.jsonl` |
| `closed.settings.jsonl.bytes`, `.crc32` | the same of `settings.jsonl` |
| `closed.exchanges.bin.bytes`, `.crc32` | the same of `exchanges.bin` |
| `closed.patches.bin.bytes`, `.crc32` | the same of `patches.bin`. **`closed.patches.bin` is null where not all of them could be written** ("How it ends", below) |
| `closed.patches`, `.patches_lost` | how many patch records were written, and how many could not be |
| `closed.rows`, `.rows_lost`, `.notes_lost`, `.video_kept` | how many rows it has and how many could not be written; how many events and changes of settings could not be, in the whole recording; and what the video had become, `"full"` or `"condensed"` |

### `storage.json`

| Key | What |
|---|---|
| `format`, `version` | `"xgaze-storage"`, 2 |
| `recording`, `session`, `number`, `opened_lab_ns`, `byte_order` | as in `live.json` |
| `program.name`, `.version`, `.commit`, `.dirty`, `.build.type`, `.build.compiler`, `.build.sanitizers`, `.libraries.zstd`, `.libraries.libzmq`, `.libraries.cppzmq`, `.libraries.nlohmann_json`, `.libraries.tomlplusplus`, `.system`, `.back_ends` | as in `live.json` |
| `closed.lab_ns`, `.images.<eye>`, `.images_lost.<eye>` | null until the recording ended; then when, and how many images were written, and could not be |
| `copied.whole`, `.lab_ns`, `.program.name`, `.program.version` | only on the lab's storage ("On the lab's storage", below) |

## Words that sound alike

**Four things are called "trusted" or "good"; they are not one.** An analysis rests on the one it needs:
- **The clock is trusted**: `sample_flags` bit 1. The sample's `mid_ns` was on the rig's clock within `mid_error_ns`, as far as anybody could tell
  then. Live only.
- **`promised`**: `files.open(…).promised`, offline. The same, less the last second before each loss of trust (above). **Use this one for timing.**
- **A good mark**: mark 0. The signal was measured and believed; it says nothing of time.
- **Measured**: `said_by` 1. The tracker measured it, against 2, inferred by another tracker. It says nothing of how good it is.

**`fine_confidence` and `coarse_confidence` are not probabilities.** Fine's is 1 − `p4_min_snr` × the image's noise ÷ P4's height, so it depends
on a setting and compares only within one `settings` number; coarse's is 1 − the share of the pupil's edge that was hidden. Both 0 to 1
(`src/validity.cpp`).

**Pixels are the image's, as it was sent**: column and row from the image's first pixel, a pixel's center at a whole number. With a sensor ROI
the image starts at `camera_read.roi`'s `x`, `y` on the sensor. Positions (`p1_*`, `found_*`, a patch's corner) are in the image; differences
(`fine_*`, `coarse_*`) are the same either way.

**Which pulse an image is: its trigger, by its camera's own clock** (the PI, 2026-12-21; `src/trigger_match.hpp`). A camera back end counts the
images it gives (for the simulated cameras and a video file, the image's frame number), and the tracker places each image from it and the
camera's clock: an image's `pulse` is the image before's plus the whole number of trigger periods (1 / `rate_hz`) between the two exposures'
starts (`camera_ns`), wherever that step lies within a quarter of a period of a whole number and spans no more than 250 periods. So:

- **A trigger neither camera saw** (no eye box to count it) is a row of its own with `came` 0 in both eyes, like an image lost on the way,
  wherever both cameras saw an image within 250 periods on either side of it. Every later row stays on its own trigger.
- **A trigger one camera saw and the other did not** is a row with `came` 0 in the eye that missed it, and the rest of the count stays on
  one trigger a row in both eyes.
- **An image that came incomplete**, as its camera says, is a row with `came` 0 in that eye too: nothing is measured on it and nothing of it is kept. The row
  itself is that of an image that never came. **The events tell the two apart** (`image_incomplete`, ["Why an eye has no whole image"](#why-an-eye-has-no-whole-image)).
- **Two images, one an eye, that their clocks put at one trigger are one row with both eyes**, whatever either camera's clock says in
  itself: each is placed by its own camera's steps, never by the two clocks against each other.
- **Where the clock cannot say, the back end's count is taken, and it is said** (`trigger_unsure`, below). That is an image whose step from
  that eye's image before lies more than a quarter of a period from a whole number, or that the clock puts past the back end's count (a
  trigger that camera missed) before this PC knows how soon that camera's images come (below). One line for each run of such images in a row of one eye.
- **A trigger that camera missed is placed only once this PC knows how soon that camera's images come after their exposures**: the least
  time from an image's `camera_ns` to its `arrived_ns` over the last 32 to 40 images that were placed. That takes the first 32 images of
  a count, and again after a clock set or more than 250 periods without an image; until then, a miss takes the count's step and is
  `trigger_unsure`. Nothing has to be measured for it, and no setting is read.
- **A camera's clock set forward is said, not read as missed triggers.** The clock says triggers the count did not see, and the image came half a period or more sooner after its
  exposure than this camera's recent images. Then its arrival decides:
  - It came when the count says, within half a period; or later than that, and also half a period or more sooner than this camera's images usually come, runs of late images left out: **the clock
    was set forward** (`camera_clock_set`), and the image takes the count's step. If a trigger was missed at that moment, the eye stands early by it from there on.
  - It came sooner than the count says: a run of late images ended, and the triggers were missed.

  (Ours, 2026-12-25.) A step forward of less than half a period is no miss and moves no row; more than a quarter is
  a `trigger_unsure`.
- **A late image can hide such a step.** The image at which the clock was set forward came late by half a period or more: it came no sooner than any other, so it reads as one after missed triggers, and its row stands
  too far ahead. The first image on time shows the step, if it comes within 32 images, and has a sentence of its own under `camera_clock_set`: **the images from the late one on may stand too far ahead, and this one and its count's after it too**,
  for the place is not taken back. This sentence stands there too where the check of a camera whose `image_delay_ms` is known finds the step first. The late one follows a row with `came` 0 in that eye. Between the last such row and
  the line's `pulse` lie 32 images at most, but it need not be that row: if 32 images or fewer lie between it and the one before, it may be the one before, and so on back, since triggers truly missed may have followed. (Ours, 2026-12-25.)
- **Whatever else is found of that clock within those 32 images ends the search for a hidden step:** the clock was set, forward or back; the clock could not place an image; the camera gave no time; or no image came for more than 250 periods. After
  that no image can show the step. So a `trigger_unsure` line with a sentence of its own, the sixth, is written beside the line for what was found, if it has one: **if a late image had hidden a step there, the eye's images from its `pulse` on stand too far ahead**, by `value` triggers
  at most. If the triggers were truly missed, nothing is off. The eye's own images cannot say which; compare the two eyes' arrivals (below). Its `pulse` is the first image after the first of those misses, or this eye's first image in the recording if that began later. (Ours, 2026-12-26.)
- **What this camera's own images cannot tell**, and the other eye's `arrived_ns` may (compare them as below):
  - Where the images were late from the first one known on, and more triggers are missed than the images were late, it is taken for a clock set forward (XY-154). So the eye stands early by them, under the first sentence of a clock set forward. "Known"
    is a count's first image, or the first after a `trigger_unsure` or a `camera_clock_set`. The same holds where about as many triggers were missed at the end of a run of 32 late images or more as the periods they were late.
  - A step that a late image hid is not said if no image comes on time within 32 and nothing else is found of the clock in them, nor if the camera's count starts over or the recording ends before.
  - After thousands of late images on end, or a delay that went down again only part of the way, a clock set forward by one period just as a trigger was missed can read as missed triggers, with no line (XY-156).
- **A camera's clock set back** by a period or more is said (`camera_clock_set`, "the camera's clock ran backward…"), by less than that and more than a quarter of one is a `trigger_unsure`, and a smaller step moves no row.
  **Unless that camera's images were missing just then**, triggers it missed or images lost on the way: a step of whole periods, no more of them than the gap has, only makes the gap look shorter, no line is written at it, and the eye stands early by the step from there on.
  In that eye's own images, all that shows it is that they come later after their exposures from then on, by a whole number of periods. **What is said of that comes late, or not at all:**
  - After 256 such images on end, one `trigger_unsure` line, the fifth of its sentences: **the eye's images from its `pulse` on may stand early**, or they only take longer now, and nothing is off. One image among them that comes less than half a period later
    than before starts the 256 again, so with one in every 256 there is never a line; nor is there if a clock set or an image that cannot be placed comes first, or the count starts over.
  - Where the camera's `image_delay_ms` is known closely enough, also a `camera_clock_set` line about half a second after the step, "its images came later than its clock allows…", which says that the eye may stand early. **Its `pulse` is where that was found, not where the step was:** look back from there.
    How closely depends on how far apart its least and most are and on how long the camera has run: in our simulations at 1000/s, always with one exact delay, with 1.0 to 1.5 ms only for a step some seconds after the start (not at image 2000, but at 5000), and with 1.0 to 2.0 ms never.
    Where it is known closely enough, both lines are written at 1000/s; at 500/s half a second is about 250 images, so this line comes first and the fifth sentence never does. Where it is not, the fifth sentence is all there is.
  - Nothing, if the recording ends before either (XY-158).

  **What a reader can look at, with two cameras,** from the first image after the step on: that eye's `arrived_ns` lies later against the other eye's than before, by the whole periods of the step. Where both cameras' `image_delay_ms` are known and their clocks were learned (half a second of images),
  `sample_flags` bit 0 is off too, though both eyes have an image; `cameras_apart` may have its line much later (in our tests, at the end of the recording). And an image that now comes too late for its sample has the live mark 5 in that eye. (Ours, 2026-12-26.)
- A camera whose `image_delay_ms` is known has a second check of its clock (`camera_clock_set`, below).
- **After more than 250 periods without an image** of that eye, two clocks 500 parts per million apart (`ClockPair::kFastest`) may have
  drifted an eighth of a period, so the clock first checks the count: one it agrees with, within an eighth of a period and the drift, is
  taken and nothing said. Where they disagree, both eyes must come to one answer, and each camera's clock drifts its own way, so the trigger
  is, in this order: the periods between this PC's two arrivals, which both eyes share, where the clock agrees with them within a quarter
  of a period and its drift; else the camera's clock, rounded, while its drift cannot reach a quarter of a period (500 periods, 1 s at
  500/s); else the back end's count. Each is a `trigger_unsure` line, whose `why` says which. The arrivals are counted thus: the image
  before the silence's lateness (its delay after its exposure over the camera's quickest recent one) is taken out, and the image after
  it is taken as up to three quarters of a period late, never early, since lateness only adds. **What still splits the eyes:**
  - The image after the silence came three quarters of a period or more late in one eye: that eye stands one trigger late for the rest of
    the count, under the same `why` as the other's. Its lateness is known 32 images later, and a `trigger_unsure` with a sentence of its own says so at that
    image's pulse, for any lateness of half a period or more ("…may stand a trigger late", `value` its lateness in periods).
  - It came so late, or the arrivals are so far off, that the clock does not agree with them, past 500 periods: that eye takes its count
    and the other the arrivals, the whole silence apart; the two lines' `why`s differ.

  **So after every `trigger_unsure` of a silence, compare the two eyes' `left_arrived_ns` and `right_arrived_ns`** over the rows after
  it: the least of their absolute difference over 32 rows lies within half a period of 0 where the eyes are on one trigger, and about a period or
  more from it where they are not.
- **One timestamp off moves nothing after it.** A stamp late by more than half a period reads as a clock set forward and one early by a period
  or more as a clock run backward (`camera_clock_set`, at that image or the next); one off by less takes its count (`trigger_unsure`); and a
  miss is counted only from an image the clock placed, so the image after an unsure one is never moved by it. Each of those images takes the
  count's step. One case stands a trigger off in its one row: an image whose stamp is a whole period early just after one lost on the way
  (its count rose by 2 and its clock by 1) is read one trigger early; the image after it is placed right again.
- **A camera that gives no time of its own** (a `camera_ns` of ±2⁶¹ or past it): each such image takes its back end's count, and a run of them
  is one `camera_clock_set` ("…gave no time of its own…"). No real back end does this yet.
- **A back end counter that goes round** at 2¹⁶ or 2³² is counted on, where the clock says the count stepped by as many as it went round;
  every other count that goes down starts over (`run`, "the pulse count started over").
- **`pulse` counts trigger periods by the camera's clock, not triggers sent.** If the box stops triggering for less than 250 periods within a
  count, each eye has as many rows with `came` 0 as the pause was long, and `pulse` from there is ahead of the box's count (`box_pulse`) by
  that many; a longer pause is placed as the bullet on 250 periods says, by this PC's arrivals as a rule, and so the same. A reader that needs the triggers sent reads `box_pulse` (below), once a box is built.
- **The first image of each eye in a count takes the back end's count**, so a trigger one camera missed before its first image is not seen.
  That moment has its own line already: `run`, "the recording began" or "the pulse count started over".
- **An eye that had no whole image as the count started over** can be told only by the other eye that it did, for its own numbers need not have fallen. In one count,
  an image's arrival less its back end's count in periods is the same moment in both eyes. **It goes over only to a count that surely began anew:** the other eye's
  first two images of it both put its beginning 512 periods or more after any moment that eye's images gave before (1.02 s at 500/s), and this eye's image lies nearer to
  that beginning than to the old one. Then it takes its back end's count, and its first image is `not believable` until a second agrees, as after every loss of 10 ms. After one wrong count, or a slip of a few, nobody goes over: the other eye's images are left out,
  64 of them, before it is believed again.
  - **What is then missing or wrong:** where the new count began sooner than that, where **neither** eye had a whole image until its own numbers had passed its last one (the
    silence then reads as missed triggers, in both eyes), or where images have no `arrived_ns`, an eye's images may lie in rows of the count before, or in none (`no_row`), up
    to 64 of them or to the count's end. So may those looked at before the other eye's second one of the new count.
  - **An eye whose camera missed triggers while it was away stands so many rows behind** from its first image on, as after a trigger missed before any eye's first image:
    its count is all there is. The live samples then lack `in step` once 32 images of each eye have come.
  - After one count too low in a camera whose clock went on, that eye's `pulse` counts on from the wrong count, and the other's from its own (XY-169).
- `frame` stays the camera's own number, as its back end gave it, and the video's records carry the row's `pulse`.

**`pulse` is this, with an eye box or without one** (XY-003): the box's own count of the same trigger is `box_pulse`, beside it. Until a box is built, `box_pulse` is 4294967295, "not known", in every
row of a real rig.

**`camera_ns` is always the start of the exposure.** A camera whose stamp marks another moment has it moved there by its back end, by what
`camera_read.time_stamp` says it marks. `frame` is the camera's frame number as its back end gives it; one that wraps (16 or 32 bits on some
cameras) is counted on by the tracker where the camera's clock agrees ("Which pulse an image is", above), and a back end may count on across
it itself, which no real one does yet (XY-050).

**An image twice**: an image of one eye whose back end's count is the one before it's (a counter that stands still; the clock is not asked) is kept in the video, is not
measured, and has no row of its own; the row is the first image's. The tracker counts them (`repeated` in `Tracker::Counts`), and the files do
not: two video records with one pulse show them. An image of a pulse whose row has gone by is `no_row`'s (below).

## `live.bin`, 440 bytes a row

Pulses rise by 1 from row to row, so a pulse with no image has its row all the same (`came` 0, marks 7). Two things only break
the rise, and each has its line in `events.jsonl`: the pulse count started over (`restarts` rises by 1), and `absent`, when
neither camera gave an image for more than 10 s.

**`run` is not what names a row; `restarts` and `pulse` are.** `run` is the run number the samples carried. It also changes in the
middle of a count, when the rig's clock turns out to be another than was thought (nearly always once, as the rig first answers). The
pulses go on then, no row is missing or double, and the event `run` says which of the two it was.

| Offset | Type | Column | Unit | Clock | Meaning |
|---|---|---|---|---|---|
| 0 | u64 | `pulse` |  |  | the pulse count: one a row, rising by 1 until it starts over |
| 8 | i64 | `mid_ns` | ns | rig | middle of the exposure, as sent; its arrival where sample_flags has bit 2; 0 without a sample |
| 16 | i64 | `sent_ns` | ns | rig | when the sample was sent, as it said; 0 without one |
| 24 | i64 | `mid_pc_ns` | ns | pc | middle of the exposure on this PC's clock, by the camera's own; 0 not known |
| 32 | i64 | `sent_pc_ns` | ns | pc | when the sample was sent, on this PC's clock; 0 without one |
| 40 | i64 | `lab_ns` | ns | lab | the moment of mid_ns on the lab's clock; 0 not known |
| 48 | u32 | `mid_error_ns` | ns |  | error of mid_ns, plus or minus; 4294967295 unknown |
| 52 | u32 | `mid_pc_error_ns` | ns |  | error of mid_pc_ns, plus or minus; 4294967295 unknown |
| 56 | u32 | `lab_error_ns` | ns |  | error of lab_ns, plus or minus: the lab clock's largest, and mid_pc_error_ns unless lab_ns is an arrival; 4294967295 unknown |
| 60 | u32 | `run` |  |  | the run number the samples carried. A new one: the pulse count started over, or the rig's clock was another |
| 64 | u32 | `restarts` |  |  | how many times the pulse count had started over: with pulse, it names a row |
| 68 | u32 | `settings` |  |  | the settings number in use; 0 not stated |
| 72 | u32 | `box_pulse` |  |  | the eye box's own count of this pulse; 4294967295 not known |
| 76 | u16 | `gap` |  |  | pulses before this one with no sample, as sent |
| 78 | i16 | `box_apart_100ns` | 100 ns | box | how long after the left camera's exposure the right one's began, as the eye box saw it; -32768 not known |
| 80 | u8 | `sent` |  |  | 0 no sample, 1 sent, 2 not taken by the network (the next messages repeat it), 3 refused by the format |
| 81 | u8 | `sample_flags` |  |  | as sent. Bit 0: both eyes in step; bit 1: the clock is trusted; bit 2: mid_ns is arrival time |
| 82 | u8 | `barcode` |  |  | the barcode line: 0 low, 1 high, 2 unknown or the two cameras differ |
| 83 | u8 | `time_of` |  |  | whose image mid_ns and lab_ns are of: 1 left, 2 right; 0 neither eye's image came |
| 84 | u8 | `left_in_doubt` |  |  | by how many pulses the left image's pulse may be wrong: 0 proved, 1 to 252 so many, 253 that or more, or no bound known; 254 no image of this eye came; 255 nobody checks it (pulse_from) |
| 85 | u8 | `right_in_doubt` |  |  | by how many pulses the right image's pulse may be wrong: 0 proved, 1 to 252 so many, 253 that or more, or no bound known; 254 no image of this eye came; 255 nobody checks it (pulse_from) |
| 86 | u8 × 2 | `reserved` |  |  | 0 |

Then each eye, 176 bytes, the left from byte 88 and the right from byte 264. The names below carry `left_` or `right_` in the file:

| Offset | Type | Column | Unit | Clock | Meaning |
|---|---|---|---|---|---|
| 0 | u64 | `frame` |  |  | the camera's frame number as its back end gives it, if an image came |
| 8 | i64 | `camera_ns` | ns | camera | start of the exposure, whatever the camera's stamp marks (camera_read.time_stamp) |
| 16 | i64 | `arrived_ns` | ns | pc | when the image arrived; 0 not known |
| 24 | u32 | `exposure_ns` | ns |  | how long the exposure was |
| 28 | f32 | `fine_x` | px |  | P1 - P4 as sent: a number only where fine_mark is good |
| 32 | f32 | `fine_y` | px |  | P1 - P4 as sent, down |
| 36 | f32 | `coarse_x` | px |  | pupil - P1 as sent: a number only where coarse_mark is good |
| 40 | f32 | `coarse_y` | px |  | pupil - P1 as sent, down |
| 44 | f32 | `fine_confidence` |  |  | 0 to 1, as sent |
| 48 | f32 | `coarse_confidence` |  |  | 0 to 1, as sent |
| 52 | f32 | `pupil_mm` | mm |  | the pupil's long axis, as sent |
| 56 | f32 | `lid_upper_mm` | mm |  | upper lid from the pupil's center, up positive, as sent |
| 60 | f32 | `lid_lower_mm` | mm |  | lower lid from the pupil's center, up positive, as sent |
| 64 | f32 | `torsion_deg` | deg |  | not measured yet: NaN |
| 68 | f32 | `p1_x` | px |  | P1 as sent |
| 72 | f32 | `p1_y` | px |  | P1 as sent, down |
| 76 | f32 | `refused_fine_x` | px |  | P1 - P4 as found, only where fine_mark is NOT good: judged_fine_mark says why |
| 80 | f32 | `refused_fine_y` | px |  | the same, down |
| 84 | f32 | `refused_coarse_x` | px |  | pupil - P1 as found, only where coarse_mark is NOT good |
| 88 | f32 | `refused_coarse_y` | px |  | the same, down |
| 92 | f32 | `found_p1_x` | px |  | P1 as found, believed or not |
| 96 | f32 | `found_p1_y` | px |  | P1 as found, believed or not, down |
| 100 | f32 | `found_p1_height` | gray level |  | its brightest above its background |
| 104 | f32 | `found_p1_sigma_px` | px |  | its width, SD |
| 108 | f32 | `found_p1_misfit` |  |  | what the fit left, in noises |
| 112 | f32 | `found_p4_x` | px |  | P4 as found, believed or not |
| 116 | f32 | `found_p4_y` | px |  | P4 as found, believed or not, down |
| 120 | f32 | `found_p4_height` | gray level |  | its brightest above its background |
| 124 | f32 | `found_p4_sigma_px` | px |  | its width, SD |
| 128 | f32 | `found_p4_misfit` |  |  | what the fit left, in noises |
| 132 | f32 | `found_pupil_x` | px |  | the pupil's center as found, believed or not |
| 136 | f32 | `found_pupil_y` | px |  | the pupil's center as found, believed or not, down |
| 140 | f32 | `found_long_px` | px |  | the pupil's long axis, its full width |
| 144 | f32 | `found_short_px` | px |  | the pupil's short axis, its full width |
| 148 | f32 | `found_angle_rad` | rad |  | the long axis from the image's x, toward down |
| 152 | f32 | `found_noise_dn` | gray level |  | the image's noise in the dark pupil, SD |
| 156 | f32 | `found_lid_upper_mm` | mm |  | upper lid from the pupil's center, as found |
| 160 | f32 | `found_lid_lower_mm` | mm |  | lower lid from the pupil's center, as found |
| 164 | u16 | `found_rays` |  |  | how many points of the pupil's edge were used |
| 166 | u8 | `came` |  |  | 1 if this eye's image of this pulse came |
| 167 | u8 | `fine_mark` |  |  | the live mark of fine, as sent; see marks |
| 168 | u8 | `coarse_mark` |  |  | the live mark of coarse, as sent; see marks |
| 169 | u8 | `judged_fine_mark` |  |  | what the image itself says of fine, though it came late; late: nobody looked |
| 170 | u8 | `judged_coarse_mark` |  |  | what the image itself says of coarse, though it came late |
| 171 | u8 | `said_by` |  |  | 1 measured, 2 inferred |
| 172 | u8 | `lamp` |  |  | lamp number |
| 173 | u8 | `barcode` |  |  | the barcode line as this camera read it: 0 low, 1 high, 2 unknown |
| 174 | u8 | `blink_padded` |  |  | 1 from blink_pad.before_ms before a judged blink to blink_pad.after_ms after it |
| 175 | u8 | `found_flags` |  |  | why this image gave no P1. Bit 0: two spots could each be it; bit 1: the spot that would be it is too dim beside what P1 was; 0 where nobody looked |

**The two widths, `found_p1_sigma_px` and `found_p4_sigma_px`,** are the SD across of the shape that fitted: for P4 a round bell, for P1 the better of a
round bell and a blurred square (the square's own spread and its blur together). Where the eye turned during the exposure they have the spread of the streak in them too. The
judge takes the streak out before it holds a width to its limit, and no file has the streak's length: so its test of the width cannot be made again from a row (XY-111).

### Whose time a row carries

A row has two images at most and one time. `time_of` says whose image `mid_ns` and `lab_ns` are of. It says what was done when the row was made, and nothing of how the two eyes stand to
each other, so it stays right whatever is found out later. (Ours, 2026-12-23, and what is said here of an image measured late, of equal times and of `mid_pc_ns`, 2026-12-27.)

| The row | `time_of` | `mid_ns` | `mid_pc_ns` | `lab_ns` |
|---|---|---|---|---|
| A sample (`sent` not 0) with the exposure's middle: `sample_flags` bit 2 off | of the eyes whose image had reached the pairing when the sample was sent, the one whose camera's clock gave that middle with the smaller error. Where only one of those clocks gave any, it is that eye, though both images had come. Left where the errors are equal | that middle, on the rig's clock | the same middle, on this PC's | the same middle, on the lab's |
| A sample with an arrival: bit 2 on | of the eyes whose measurement is in the sample (live mark neither 5 nor 7), the one whose image arrived first; left where both arrived at the same ns. **An image that was measured too late for the sample does not count, though it may have arrived before the other** | that arrival, on the rig's clock | 0, or a middle that may be **the other eye's** (below) | that arrival |
| No sample (`sent` 0), and an image came | the eye whose image arrived first (`arrived_ns`); left where both arrived at the same ns | 0 | 0 | that arrival |
| No image came | 0 | 0 | 0 | 0 |

- **The surer camera's image can reach the pairing only after the sample has left.** The time is then the other eye's, and `time_of` rightly names that one. The late image's `came` is 1 all the same, since the row is written later: **live mark 7 can
  stand beside `came` 1.** So neither the marks nor `came` say which eye should have been named with bit 2 off.
- **`time_of` can change from row to row.** Where one eye's image did not come, the time is the other's, and so it is where one camera's clock became the surer.
- **`mid_pc_ns` beside bit 2.** While the rig's clock is not known yet, or in a session without a rig, the sample carries an arrival though this PC knows the exposure's middle. `mid_pc_ns` has that middle,
  chosen by the first line of the table, and `time_of` speaks of the arrival. The row does not say whose the middle is. Where both cameras' clocks gave one, the two lay within the sum of their errors and
  0.02 ms of each other, or `mid_pc_ns` would be 0.
- **0 is exactly where `came` is 0 in both eyes.** An image whose `arrived_ns` is 0, not known, is still named if no other came. The row then has no time: `lab_ns` is 0.
- Where the recorder lost a word on the way (`not_noted`), a row can name an eye whose `came` is 0 though the image came. Then its `came` is what is wrong; the piece is refused all the same.
- The value 1 or 2 is not the video's number of an eye, which is 0 or 1.
- **For the barcode, take one eye's column, `left_barcode` or `right_barcode`, through a whole stretch,** and never follow `time_of` from row to row. Where the two eyes are not on one trigger, that would join
  two readings that are triggers apart.

### Whether an image's pulse is proved

`left_in_doubt` and `right_in_doubt` say it for each eye's image, as it stood when the row was written:

| Value | Meaning |
|---|---|
| 0 | Proved |
| 1 to 252 | The pulse may be wrong by so many |
| 253 | By that or more, or nobody knows by how many |
| 254 | No image of this eye came: exactly where its `came` is 0 |
| 255 | Nobody checks it |

**Only an eye box can prove a pulse, and none is built. So today every row has 255 where the eye's image came and 254 where it did not**, and `live.json` says `pulse_from: "camera"`. **255 is not "certain".** What
the tracker itself doubts is in the events `trigger_unsure` and `camera_clock_set`, and the bytes do not repeat it. 0 to 253 come with the box (Task 32 of the plan). In a recording whose `pulse_from` is `"box"`, take 255 in a row that has
the image as unproved, with no bound.

**What became of a doubt: the event `pulses_judged`.** A row is written before everything about it is known, and is never changed. A line `pulses_judged` says later what a stretch of one eye's images turned out to be:

| Field | Type | Meaning | Null when |
|---|---|---|---|
| `eye` | text | `"left"` or `"right"` | never |
| `restarts` | whole number | which count of this recording, as in the rows | never |
| `first`, `last` | whole number | the `pulse` of the first and the last row it is about, both with it | never |
| `state` | text | `"right"`: the images are of their rows' pulses. `"wrong"`: they are of others, by `off`. `"not known"`: nothing proves it, or no longer | never |
| `off` | whole number | the image's true pulse is its row's `pulse` + `off`. Never 0, and never further from 0 than 4294967295 | `state` is not `"wrong"` |
| `why` | text | in words, for a person | never |

**An eye's image is proven** if its `came` is 1 and

- the last line `pulses_judged` in the file that covers its row, in its count and for its eye, says `"right"` or `"wrong"`; or
- no such line covers it, `pulse_from` is `"box"`, and the row's `in_doubt` is 0.

A line that covers it and says `"not known"` takes the proof back, though `in_doubt` be 0. Where `pulse_from` is `"camera"`, an `in_doubt` of 0 proves nothing and cannot be right; a line `pulses_judged` proves there all the same.
**No program writes `pulses_judged` yet** (Task 32 of the plan). It is here so that a reader is built for it.

### Whether the two eyes stand on one trigger

**A row has the images of one `pulse`, and that does not prove that they are of one trigger.** If one camera missed its first trigger, its first image has the number 0 all the same. Its images are then of
later triggers than the other eye's in the same rows: that eye is **behind**. By k means: in row `p` the eye behind has the image of trigger `p + k`, where the other has that of trigger `p`. It was exposed k periods later.

The event `eyes_compared` says how the two stand, for a stretch of rows, from its `first` on. (Ours, 2026-12-23.)

| Field | Type | Meaning | Null when |
|---|---|---|---|
| `restarts` | whole number | which count of this recording the line is about, as in the rows | never |
| `first` | whole number | the first `pulse` of that count that it holds for | never |
| `state` | text | `"together"` or `"apart"`: proven. `"not known"`: anything else | never |
| `behind` | text | `"left"` or `"right"`: the eye that is behind | `state` is not `"apart"` |
| `triggers` | whole number | by how many triggers: 0 if together, 1 or more if apart | `state` is `"not known"` |
| `by` | text | what proved it: `"box"`, the eye box, or `"barcode"`, both cameras' readings of the barcode line | `state` is `"not known"` |
| `suspected_behind` | text | a hint by the images' arrivals: the eye that may be behind | there is no hint, or it is 0; always where `state` is not `"not known"` |
| `suspected_triggers` | whole number | the hint's number. 0: by arrivals they seem together | there is no hint; always where `state` is not `"not known"` |
| `why` | text | the same in words, for a person | never |

`lab_ns`, `run` and `pulse` say when it was found out, not what it holds for: a line can speak of rows written long before it, and a later one can correct it. Rows are never changed for it.

**What is written today.** Only an eye box can prove how the eyes stand, and none is built; nothing compares the two barcodes either (XY-151). So each count that has a row has one line, `"not known"` from its first row in the file on, with no hint, and nothing else is ever said.
A count has none if the program was killed just then, or if events were lost (`notes_lost`). The line is written as that first row is, about 0.3 s after its image at 1000/s, or as the count ends. `"together"` and `"apart"` come with the box (Task 32 of the plan), the hint and `"barcode"` with XY-151. A reader is built for all of them now.

In every line that is read here, **a key that is missing is as one that is null**, and **a whole number is written without a point or an exponent**: `1.0` is none, nor is `true`.

**Which line holds for a row:**

1. Take the lines `eyes_compared` whose `restarts` is the row's, and whose `first` is at or below its `pulse`.
2. Of these, those with the greatest `first`.
3. Of these, the last in the file.

**If there is none, the answer is `"not known"`.** A killed recording has its lines up to then, and may have a line about a count of which no row was written yet.

**A line that was lost or damaged may have said that what was proven no longer holds.** So nothing is proven in the whole recording, and every row's answer is `"not known"`, if any of these is so:

- `closed` is there, and `events.jsonl` has not the size and the CRC-32 that it gives;
- `closed` is there, and its `notes_lost` is not 0, or not there; or a line `notes_lost` stands in `events.jsonl`;
- a line, other than the cut last one, is not a JSON object with a text as its `event`. That is so whatever else can be read of it: a damaged line break makes one line of two;
- `closed` is null, and a line has an `event` that this page does not name, though the recording's `revision` is not above the ones listed here. One byte of a name is then damaged. (Where `closed` is there, the CRC-32 says that nothing is damaged. Where the `revision` is higher,
  the event may be new. In both, pass over it);
- `closed` is null, and a line has an `event` whose name, as its bytes stand in the file, is `eyes_compared`, `pulses_judged` or `notes_lost` but for one byte, **whatever the `revision`**. No event will ever have such a name;
- `closed` is null, and a line of another event has the key `off`, which only `pulses_judged` has, or `suspected_triggers`, which only `eyes_compared` has: it is two lines run together. No other event will ever have either.

**The cut last line** is what stands after the last line break of a recording with `closed` null, if it is no whole object. A kill leaves the front of a line as it was written. **So it must be one:** text that some rest would make one whole JSON object, in whole UTF-8 letters but for the last,
without a control character, zeros included, and without one of those two keys that is not its own. After a power cut a file can end in zeros, or in two lines run together, and a line that took an answer back can be under them. Then every row of the recording is `"not known"`. Of a front, what can be read counts:

- its `event` is another than `eyes_compared`, `pulses_judged` and `notes_lost`, and this page names it, or the `revision` is higher and it is not one byte from these three: it changes nothing;
- `eyes_compared`, and both `restarts` and `first` can be read, each whole with the `,` or `}` after it: take it as a line `"not known"` from there on. If only `restarts` can, that whole count is `"not known"`;
- `pulses_judged`: no image of its count is proven, or none of the recording if `restarts` cannot be read;
- anything else: every row of the recording is `"not known"`.

**What no reader can find.** In a recording that was killed (`closed` is null) a few pairs can be wrong, and nobody can tell which. This needs a damaged file, or a proof that was still to be taken back when the program stopped.
**Where one wrong pair would matter, do not use the pairs of such recordings;** each eye is good by itself.
The reason: with `closed` null there is no sum. If a byte there was damaged so that the line still reads, such as a digit of `first`, if the file was cut just at a line's end, or if the program was killed before it could write what it had found, nothing shows it for certain.
Nor does anything where two lines were run together so that they still make one whole object, or the front of one, and neither of those two keys is in what is left; nor, at a `revision` higher than the reader's, where more than one byte of a name is damaged: it looks like a new event.
That is why a pair needs a second proof of its own (below). Nothing helps where the second proof is what was damaged unseen: a digit in a line `pulses_judged`, a byte of a row, or a line `pulses_judged` that would have taken a proof back and was never written.

**How to pair the two eyes' images of one trigger. A pair needs two proofs, neither of which rests on the other** (decided 2026-12-27):

1. **The line that holds** says which rows belong together:

   | `state` | Pair them? |
   |---|---|
   | `"together"` | the two images of one row |
   | `"apart"` | row `p + triggers` of the eye that is **not** behind with row `p` of the eye behind |
   | `"not known"` | **no, and never by the hint.** Arrivals cannot tell a camera that missed a trigger from one that is only slower. Each eye is good by itself |

2. **Each of the two images is itself proven** ([how](#whether-an-images-pulse-is-proved)), and both are of one pulse: the left row's `pulse` + its `off` is the right row's `pulse` + its `off`, `off` being 0 where the image is of its row's pulse. Where the two come out different, the files contradict
   themselves: no pair. **Never shift by `off` besides:** it only confirms.

So a line `eyes_compared` that takes an answer back and was lost, damaged or never written leaves no rows paired whose own images were in doubt.

- For example, the right eye behind by 1: its image in row 212 is of trigger 213, and so is the left eye's in row 213. The right eye's `off` is then 1, and the left's 0.
- Both rows must be of one count and **have the same line**. The next stretch is placed by its own proof, so a pair never reaches over a stretch's end: the eye behind has no partner for its last k rows, nor the other for its first k.
- Both rows must be there, and `came` must be 1 for the image taken from each.
- A count whose `pulse` does not rise from row to row gives no pair.
- A line is about the two eyes only. It does not say which of the triggers sent a row is.
- **No recording of today has a pair**, for no line proves anything yet.

`files.open(…).eyes(restarts, pulse)` gives what the line that holds says, and `files.open(…).pairs()` the two rows, left and right, of each pair that has both proofs. `files.open(…).check()` says where the two contradict each other. `cameras_apart` is the warning that a person saw;
`eyes_compared` and `pulses_judged` are what a reader goes by.

#### What a reader refuses of these lines

| What the line has | What is refused |
|---|---|
| a `state`, `behind` or `by` that is not in the table above | the count |
| `"apart"` without `behind`, or with `triggers` that is no whole number of 1 or more; `"together"` with `triggers` other than 0, or with `behind`; either without `by`, or with a `suspected_` field; `"not known"` with `behind`, `triggers` or `by` | the count |
| a `first` that is no whole number | the count |
| a `restarts` that is no whole number, or that no row of the recording has. **Not refused:** one above the last row's, where `closed` is null or its `rows_lost` is not 0. That count's rows were not written, and the line is passed over | the recording |
| a `first` before that count's first row in the file | the recording |
| `live.json` with a `revision` that is no whole number from 1 on: nobody can say which events the recording may have | the recording's pairs; its rows are good all the same |
| in a line `pulses_judged`: an `eye` or a `state` that is not in its table; a `first` or `last` that is no whole number, or `last` before `first`; `"wrong"` without an `off` as its table has it; another `state` with an `off` | the proof of every image of that count: no pairs in it |
| in a line `pulses_judged`: a `restarts` that is no whole number, or that no row has, with the same exception as above | the proof of every image of the recording |

**A line `"not known"` or `"apart"` refuses nothing**: each eye is good by itself. Nor does a hint that makes no sense, since nothing goes by it. `files.open(…).check()` names each refused line by its number in `events.jsonl`; `eyes` raises for a refused
count, and `pairs` gives nothing of it. A negative `restarts` in the cut last line is no number of a count, so it is as one that cannot be read.

### Why an eye has no whole image

Where an eye's `came` is 0, either no image of it came, or one came that was not whole: a line was lost on the cable, say. **A camera does not say which pulse an incomplete image was of**, so
`image_incomplete` says between which whole images they came, and how many. `files.open(…).why_not_whole(eye, row)` puts the two together:

| Answer | Meaning |
|---|---|
| `"incomplete"` | An image came for this pulse, and was not whole |
| `"never came"` | None came: the camera missed the trigger, or the image was lost on the way. Or a whole one came that has no row (`no_row` counts those), or that the program could not note (`not_noted` does) |
| `"one of them"` | One of the two; the files cannot say which |
| `None` | A whole image came |

**"Never came" needs the files to account for it. Wherever they may not, the answer is "one of them".** So triggers that a camera missed at the very start of a count are not told from incomplete images, unless a line accounts for
exactly those pulses: until its first whole image an eye's camera need not have seen that the count started over, and its lines may then name the count before. An eye without any whole image in a count has "one of them" in all of it.

A reader of its own takes these steps, for the lines of that eye with one `restarts`:
1. A line's stretch is the pulses between `after` and `before`, neither in it. Where `after` is null, it begins with pulse 0. Where `before` is null, it ends at the eye's next row with `came` 1 after the line's
   `pulse`, in that count, also where `after` is null. Lines whose stretches overlap are one stretch, with their counts added; two that only touch, at a whole image, are two.
2. Its places are the pulses in it without a row whose `came` is 1. **As many as `count`: each of them was incomplete. Fewer: "one of them" for all.** Also "one of them" where the row that it begins after has not `came` 1, except
   in the recording's first count, which the recording may have joined on the way.
3. Where no such row follows in that count, where the row at `before` has not `came` 1, or where `count` is more than the places, the next whole image
   was of a later count, which that eye's camera had not seen begin. Nobody knows how many places there are: "one of them" to the count's end.
4. In no stretch: "one of them" in each count before that eye's first row with `came` 1; after it, never came. **But "one of them" where a line may be missing**: a line of that eye whose `restarts` is null; a `notes_lost`; a damaged line; a closed recording whose last line is not `closed`; and in a recording
   that nobody closed, the last 3 s of rows, and every row from the first on whose image came (`arrived_ns`) within 3 s of the newest.

## The rig's time, and what it promises

A row has each time twice: **as it was sent**, on the rig's clock, bit for bit (`mid_ns`, `mid_error_ns`, `sent_ns`, `run`,
`sample_flags`), and **on this PC's own clock** (`mid_pc_ns`, `mid_pc_error_ns`, `sent_pc_ns`, each eye's `arrived_ns`). What the bits and
the error mean is in `docs/contracts/time-messages.md`. `sent_ns` is never before `mid_ns` and never runs backward, so it can differ by a
little from `sent_pc_ns` put on the rig's clock.

**For an analysis, use `mid_ns` only where `files.open(…).promised` is true.** There the middle of the exposure is within `mid_error_ns`.
`trusted` is the live flag alone, and it can be wrong just before a clock's being set was noticed. A reader of its own takes the same steps:

1. Of the rows with a sample (`sent` not 0), in order, find each one that follows a trusted one and is itself not trusted or has
   another `run`.
2. From each, take back the trust of every row whose `sent_pc_ns` is 1 s (1,000,000,000 ns) or less before that row's. A row sent
   exactly 1 s before is dropped too.

Nothing comes after a file's last second that could show a clock's being set in it. Where that matters, leave that second out too.

**`mid_pc_ns` is 0 for the first half second, and why.** A camera stamps each image on a clock of its own, and this PC knows only
when the image arrived, which is later by a delay that differs from image to image. What is known of that delay is how long the *quickest* image of
any half second takes (`image_delay_ms`, `docs/contracts/time-messages.md`). So the camera's clock can be placed on this PC's only after half a second of
images, and before that nobody can say the middle of an exposure, only when its image came (`arrived_ns`). It is so again after each `restarts`. The file
keeps what was known at the time. **Afterward it can be worked back**, and `files.open(…).middles` does, with its error:

1. For an eye, an exposure's middle on its camera's clock is `camera_ns + exposure_ns / 2`.
2. Take the count's first row with a `mid_pc_ns`. An earlier row's is that `mid_pc_ns` less the difference of the two rows' middles on the camera's clock.
3. Its error is that row's `mid_pc_error_ns`, and 0.02 ms for the two cameras, and 0.52 µs for each ms between: two clocks' rates differ by no more (ASSUMED,
   as in `time-messages.md`).

In a row with no sample (`sent` 0) all these are 0, the errors are unknown, and `lab_ns` is the first image's arrival, if one came; `time_of` says whose.

**The lab's time.** `lab_ns` is this PC's calendar clock at the moment of `mid_ns`, an image of the eye that `time_of` names. **Where `sample_flags` has bit 2, or `sent` is 0, that
moment is the image's arrival, not the exposure's middle**: about half an exposure and the camera's delay later. A count's first half second is so,
and so is every row of a camera whose `image_delay_ms` nobody measured (above, and `time-messages.md`). `lab_error_ns` is the lab clock's largest
error (`most_ns` of the last `lab_clock` line) while it is synchronized, plus `mid_pc_error_ns` where `lab_ns` is not an arrival, for that
moment's place on this PC's clock; an arrival is this PC's own moment. Unknown while the clock is not synchronized or nobody knows how it stands,
and on a Mac. How that clock stood is told in the events, `lab_clock`: at the opening, when it became synchronized or no longer was, and once a
minute (`lab_clock_every_s` in the settings file). To place a session among
other recordings there are two ways: the barcode line, `barcode` in every row, and `lab_ns`. `live.json`'s `barcode` says which of
the camera's bits the line is (`line_bit`), whether it is `inverted`, and when the camera reads it, `read_at`: `ns` from the start of the exposure and `error_ns`,
plus or minus. Each is null where nobody has said; `read_at` is whole or null, since a time without its error is not known. `protocol` names
the frame the line carries (`barcode_protocol` in the settings' file), null where nobody has said; what wl-sync's frame is, is wl-sync's to say.

## `exchanges.bin`, 40 bytes a record

Every answer of the rig's to a question of ours, ten a second, also one with times no exchange can have. **With them and `mid_pc_ns`
the rig's time can be worked out again** where `mid_ns` is wrong or has no promise: in the first second, after a clock was set, or
by a better rule than ours. In one exchange the rig was ahead of this PC by no more than `received_ns − asked_ns`, and by no less
than `answered_ns − came_ns`.

| Offset | Type | Column | Unit | Clock | Meaning |
|---|---|---|---|---|---|
| 0 | i64 | `asked_ns` | ns | pc | when the question left |
| 8 | i64 | `received_ns` | ns | rig | when the rig had it |
| 16 | i64 | `answered_ns` | ns | rig | when the rig's answer left |
| 24 | i64 | `came_ns` | ns | pc | when the answer came |
| 32 | u32 | `sequence` |  |  | the question's number, rising by 1: one that is missing had no answer |
| 36 | u8 | `offer` |  |  | 0 used, 1 refused: no exchange can have these times, 2 used, and all before it dropped: a clock was set |
| 37 | u8 × 3 | `reserved` |  |  | 0 |

A session with no rig to ask has the file, empty.

## `patches.bin`, 2344 or 4648 bytes a record

One record for each row in which P1 or P4 was found in either eye, believed or not, in the order of the rows. `row` says which.
A P4 that was believed, fitted again from its patch, lands where the row says it was, within 0.002 pixel.

**A pixel is a `u8` where both cameras send 8 bits, and a `u16` where either sends more** (decided per camera, the PI 2026-12-13): every
bit the camera sent is kept, a 10-bit camera's values from 0 to 1023. `live.json`'s `patches` says which: its columns, as for any
binary file, and `bits`, `{"left": 8, "right": 10}`, each camera's. The table is the `u8` one; in the other each patch is `u16 × 24 × 24`,
little-endian, from offset 40 on, and a record is 4648 bytes. **The finder sees 8 bits whatever the camera sends** (the top 8 of each
pixel), so the rows' positions do not change with the depth; the patches and the video keep the rest.

| Offset | Type | Column | Unit | Clock | Meaning |
|---|---|---|---|---|---|
| 0 | u64 | `row` |  |  | which row of live.bin, from 0 |
| 8 | u64 | `pulse` |  |  | that row's pulse |
| 16 | u32 | `run` |  |  | that row's run |
| 20 | u8 × 4 | `reserved` |  |  | 0 |
| 24 | i16 × 2 | `left_p1_at` | px |  | column and row in the image of the patch's first pixel; -1 no patch |
| 28 | i16 × 2 | `left_p4_at` | px |  | the same, around P4 |
| 32 | i16 × 2 | `right_p1_at` | px |  | column and row in the image of the patch's first pixel; -1 no patch |
| 36 | i16 × 2 | `right_p4_at` | px |  | the same, around P4 |
| 40 | u8 × 24 × 24 | `left_p1` | gray level |  | 24 rows of 24 pixels around P1 as found |
| 616 | u8 × 24 × 24 | `left_p4` | gray level |  | 24 rows of 24 pixels around P4 as found |
| 1192 | u8 × 24 × 24 | `right_p1` | gray level |  | 24 rows of 24 pixels around P1 as found |
| 1768 | u8 × 24 × 24 | `right_p4` | gray level |  | 24 rows of 24 pixels around P4 as found |

## `video/`

**Not settled until Task 29 of [the plan](../superpowers/plans/2026-12-25-files-v2.md).** What follows is what is written today. Another way of keeping images during a session, and other files here, are being built.

One file for each minute and eye, as records of `docs/contracts/raw-video.md`, every image whole and as it came. A new file
also begins when the pulse count starts over. Beside it lies its description (below). Each image keeps its camera's depth and layout,
`bits` and `pixel_format` in its own header (`raw-video.md`), and `pixel_format` is in `live.json`'s cameras.

**Full** keeps every image. **Condensed** keeps both eyes' first and last 2 minutes, and 0.5 s to both sides of every pulse at which
either eye had a live mark that is not good or no sample was sent. And two kinds of image **that nothing the tracker sees has a part in**,
so that what it did not lose can be checked as well as what it did (the PI, 2026-12-13), both for both eyes alike:

- **One image every `condensed_every_ms`** (100 if the settings' file leaves it out): the image of each pulse that is a whole multiple of
  `every_pulses` from the recording's first, `every_pulses` the rate times `condensed_every_ms`, rounded, at least 1. Arithmetic, on the
  pulse alone. One that nothing else keeps is written to files of its own, `left-every-0001.ximg` and the same beside it, with `kept` "yes"
  and `rule` "every", numbered like the others, and none is ever let go; one that is kept anyway stays where it is. Read them with
  `video(eye, every=True)`. An image that came with no pulse of its own (`no_row`) is never one of them.
- **An audit stretch** of `condensed_audit_s` (2) out of every `condensed_audit_every_s` (60): by the lab's clock, the first row whose
  `lab_ns` lies in the first `condensed_audit_s` of a span of `condensed_audit_every_s` counted from 1970 begins one, once in each span, and
  it holds as many pulses from there as `condensed_audit_s` at the rate, for both eyes. A row with no lab time begins none. Each has its
  line in the events, `audit`, with the `run`, `restarts` and `pulse` it begins at and `pulses`, how many; its images are in the ordinary
  files, kept for good. **An image is an audit image if its pulse lies in a stretch an `audit` line names, and a loss image otherwise**;
  `Session.condensed_keeps()` reads it so, and `Session.audits()` gives the stretches.

All of them are settings of the settings' file. `condensed_audit_s` 0 has no stretches; `condensed_audit_s` longer than
`condensed_audit_every_s` is refused. `video` in `live.json` has the numbers, `video.condensed` with `every_ms`, `every_pulses`,
`audit_s`, `audit_every_s` and `audit_pulses` among them. The rest is written too,
in files of up to 10 s, each removed once that eye's video is 2 minutes past it, whatever is kept after it: every later image of
the eye, written or refused, says how far it has come. Until a session ends, nobody knows which 2 minutes are its last. An eye
whose camera goes silent leaves its last such files until the session ends, and after `video_stopped` the last 2 minutes are
counted back from the stop. Numbers
missing from the files are those. Full may become condensed during a session; what is already written stays. Back is refused.
**Only the video is condensed.** Rows and patches are kept for every image.

An image that belongs to no row (one eye's count slipped, or it came more than 256 pulses after the other eye's) is in the video
all the same, and `no_row` in the events counts it.

### The description beside a video file

| Key | What |
|---|---|
| `format`, `version` | `"xgaze-video"`, 2 |
| `recording` | as in `live.json` |
| `file`, `eye`, `number` | the `.ximg` file's name, `"left"` or `"right"`, and which of its kind it is, from 1 |
| `restarts` | as in the rows of its images |
| `kept` | `"yes"` for a file that stays, `"for now"` for one that may still be let go |
| `rule` | `"every"` in the files of one image every `condensed_every_ms`; elsewhere it is not there |
| `images`, `image_bytes`, `bytes`, `crc32` | how many images, the bytes of one with its header, and the size and CRC-32 of the `.ximg` file |
| `first.frame`, `.pulse`, `.camera_ns`, `.arrived_ns`, `.lab_ns`, `.lab_error_ns` | its first image: the camera's frame number, the row's pulse, the camera's time, the arrival on this PC, and that arrival by the lab's clock with its error |
| `last.frame`, `.pulse`, `.camera_ns`, `.arrived_ns`, `.lab_ns`, `.lab_error_ns` | the same of its last |
| `finished` | false, and only for a file that a killed program left without a description: `xgaze-copy` writes one, on the lab's storage alone, without `number`, `restarts`, `kept`, `images`, `image_bytes`, `first` and `last` |
| `sum_taken` | "when it was copied", and only for such a file (below) |
| `packed.file`, `.bytes`, `.blake3`, `.form`, `.version`, `.checked_lab_ns`, `.program.name`, `.program.version` | only on the lab's storage: the packed file ("On the lab's storage", below). `form` is `"xgaze-packed-video"` |

## Packed video, `.ximz`

**Not settled until Task 29 of [the plan](../superpowers/plans/2026-12-25-files-v2.md)**, like everything under `video/`.

What `xgaze-copy` makes of an `.ximg` file: the same bytes, every one, in about half the room. Written by `src/packed.hpp`, read by
`wl_xgaze/packed.py`; `files.open(…)` reads either kind alike. **The description beside it speaks of the unpacked file:** `bytes` and
`crc32` are the `.ximg`'s, as they were taken while it was recorded.

A file is zstd frames one after another (RFC 8878), each with its unpacked size and zstd's own checksum in it. Each frame stands alone and
holds one block. `zstd -d` gives the blocks, not yet the video. A block, little-endian:

| Offset | Type | What |
|---|---|---|
| 0 | u8 × 4 | `XIMZ` |
| 4 | u16 | version: 0 for records of `raw-video.md`'s version 1, 1 for those of its version 2 |
| 6 | u16 | `n`, how many images, at most 32; **0: what follows is bytes as they were**, for whatever is not whole images of one size, such as a killed program's last, cut one |
| 8 | u16, u16 | the first one's width and height in pixels, and the others have as many pixels; 0, 0 with `n` 0 |
| 12 | u32 | `size`, the bytes of the `.ximg` file that the block holds, at most 128 MiB |
| 16 | u8 × `size` | with `n` 0: those bytes. The block ends here |
| 16 | u8 × 48 × `n` | the images' headers, as they are in `docs/contracts/raw-video.md`; 72 bytes each in version 1 |
| | u8 × `p` | the picture they have in common: the mean of the `n` images, byte by byte, rounded |
| | u8 × `p` × `n` | each image less that picture, byte by byte, modulo 256 |

`p` is an image's bytes of pixels: width × height in version 0, and in version 1 `size` / `n` less 72, whatever the pixels' depth and
layout, since a deeper image's bytes are taken one by one like any other's. Every image of a block has the same header size and as many
bytes. A version 1 block with `n` 0 is refused: bytes as they were are always version 0.

**To unpack:** for each image its header, then its differences plus the common picture, modulo 256. Why this way and why zstd:
`docs/measurements/dev-mac/2026-12-12-compress.md`, on simulated images; real ones may pack better or worse.

## On the lab's storage

`xgaze-copy` gives each recording's storage folder a place there, with the same names beneath. **It copies video, and nothing of the session's own folder**: rows and
patches travel with that.

```
<lab's storage>/xgaze-lab-storage.json     made once, by a person: `xgaze-copy --mark`. Without it nothing is copied or removed
<lab's storage>/<path>/
    storage.json                           as on the recording PC, and `copied`
    video/left-0001.ximz                   packed
    video/left-0001.json                   as it was, and `packed`
```

**A name that ends in `.part` is not a copy.** Every other file there has been read back from that storage, unpacked and compared with the sum
that was taken while it was recorded, before it got its name.

- `storage.json`'s **`copied`**: `whole`, true once every file of the recording is there and was checked, and `lab_ns`, when that was;
  `program`. **Until `whole` is true the rest is still on the recording PC.** On the PC there is no
  `copied`.
- A description's **`packed`**: `file`, `bytes` of the packed file, `form` and `version` of the packing (that of its blocks of images: 1 for raw video
  of version 2, which is all the tracker writes now, and 0 for version 1, as "Packed video" says), `checked_lab_ns`, `program`, and
  `blake3`, the packed file's sum as it was read back from the lab's storage. `recordings.json` takes it.
- **`sum_taken`: "when it was copied"** stands where a killed program left a file without a sum: its last video files, which have a description
  without `images`, `first` and `last`. Their copies were compared with two readings of the original. Whether the
  original was whole, nobody knows. `closed` stays null there too.

**On the recording PC** stay `storage.json`, the descriptions, and `copies.jsonl`. A file that is not there and has a `checked` line in it is on the lab's storage.

**Who may have a recording.** While a recorder writes it holds a shared lock (`flock`) on the recording's storage folder and on the storage root,
from before the first file until after the last. `xgaze-copy` wants the recording's folder for itself, and does nothing while anybody holds
a shared lock on it, on a numbered recording beside it, or on a folder above it on the same drive. **The system lets a lock go when its program ends, however it ends**:
so `closed: null` with no lock is a killed recording, and is copied like any other.

### `copies.jsonl`

One line for each thing that `xgaze-copy` did, each with `lab_ns` and `event`:

| `event` | Further fields | When |
|---|---|---|
| `checked` | `file`, `bytes`, `stored_bytes` | A file is on the lab's storage and was read back from there: its size here, and there |
| `kept` | `file`, `why` | A file stays on the recording PC, for now |
| `stopped` | `why` | Nothing further was tried in that run |

### `xgaze-lab-storage.json`

| Key | What |
|---|---|
| `format`, `version` | `"xgaze-lab-storage"`, 2 |
| `id` | drawn at random as `xgaze-copy --mark` made it; `recordings.json` names it |
| `means` | in words, for a person who finds the file |

## `events.jsonl` and `settings.jsonl`

One JSON object a line, in the order they were written. A reader passes over what it does not know.

### `events.jsonl`

**Each line has `lab_ns`, `run`, `pulse` and `event`**: when, by the lab's clock; the run number then; the newest row's pulse, or the one that the line is about, as its row here says; and what. Before the first row `run` and `pulse` are 0. The further fields of each event are here, all of them; one that a line does not need is
not there, and the last column says so where it matters. `who` is a person as the console names them, or "automatic"; `eye` is "left" or "right".

| `event` | Further fields | When |
|---|---|---|
| `opened` | `video`, `hours_left` | The start. `video`: "full" or "condensed"; `hours_left`: an object with those two names, for how many hours the drive has room either way |
| `closed` |  | The end. The last line of a recording that ended; what it held is in `live.json`'s `closed` |
| `run` | `why` | The first pulse of a new run number. `why`: "the recording began", "the pulse count started over" or "the rig's clock turned out to be another" |
| `absent` | `first`, `last` | Pulses that have no row |
| `eyes_compared` | `restarts`, `first`, `state`, `behind`, `triggers`, `by`, `suspected_behind`, `suspected_triggers`, `why` | Whether the two eyes stand on one trigger, from the row `first` of count `restarts` on ([its fields, which line holds, and how to pair](#whether-the-two-eyes-stand-on-one-trigger)). Each is always there, and null as said there. Today one line for each count, `"not known"`, as its first row is written |
| `no_row` | `eye`, `count`, `first`, `last` | Images that have none, at most one line a second |
| `audit` | `restarts`, `pulses` | Condensed only: an audit stretch begins at `pulse` ("`video/`", above), `pulses` long. `lab_ns` is that row's |
| `condensed` | `who`, `why`, `value` | Full became condensed. `why` and `value` only where the recorder did it itself (below) |
| `refused` | `who`, `why` | The way back from condensed to full was asked for |
| `video_stopped` | `why`, `left_from`, `right_from`, `who`, `value` | No more video, from these pulses on, one for each eye. `who` and `value` only where the recorder did it itself (below) |
| `patches_stopped` | `why`, `from_row`, `who`, `value` | No more patches, from this row of `live.bin` on. `who` and `value` as there |
| `space_low` | `who`, `why`, `value` | The drive that video goes to has room for less than `space.warn_hours` more of it |
| `measurements_low` | `who`, `why`, `value` | The drive with the rows has room for less than `space.warn_hours` more of them. **After that rows are lost.** `value`: the hours left |
| `cannot_write` | `file`, `why` | A disk that is full, a folder that is gone. `file` is a name, or "video of the left eye", "video of the right eye" |
| `writing_again` | `file` | It can be written again |
| `rows_lost`, `patches_lost`, `notes_lost`, `exchanges_lost`, `not_noted` | `count` | Could not be written, since the last such line. `notes`: events and settings. `not_noted`: what the program had to say of an image or a sample while the recorder stood still |
| `video_lost` | `count`, `eye` | The same, of images |
| `video_unfinished` | `why` | The video had not finished 10 s after its turn came as the recording ended, so the rows were closed before it. It goes on after them. Images lost from here on are in `storage.json`'s `closed.images_lost` only |
| `lab_clock` | `state`, `offset_ns`, `error_ns`, `most_ns` | How this PC's calendar clock stands, below. `state`: "synchronized", "not synchronized" or "unknown"; the others are null where it does not say |
| `opened_by`, `closed_by` | `who` | A person asked for it at the console |
| `lamp_level` | `value` | The lamp's level for the whole session, W/m² at the eye. No such line: no lamp was asked |
| `automatic` | `value`, `who` | Suggested settings are taken up between trials without asking (1), or no more (0) |
| `lamp_dim_band` | `value`, `who`, `why` | A person changed how far above `lamp_dim_part` P1 must be back before `lamp_dim` ends (`warn`, [control.md](control.md#the-lamps-warning-warn)). Asked while the recording was open: at once, without `why`. Asked while the session was not recorded since a restart: only the last band asked, in the recording it goes on in, after `restarted`, or after `opened_by` where a person opened the session again, and `why` says "asked while the session was not recorded since a restart: the last of N, asked from lab_ns A to B". One no recording could take has a file of its own ("`lamp_dim_band.<lab_ns>.json`", below). The band in force at a recording's start is not written (XY-077) |
| `worse_since_change` | `why` | At least twice as many samples are lost since the settings changed. The ones before are offered. Again in the first lines of a recording begun while the offer stands |
| `not_taken_up` | `why` | What a restart could not take up from before, as `state` says it: the settings, the lamp's level, or the lamp warning's band; and a `lamp_dim_band` of the settings' file that was narrowed. The first lines of every recording while it is shown ([faults.md](faults.md)) |
| `restarted` | `why`, `value`, `who` | `value`: how many restarts; `who` if somebody asked for it. A recording that goes on with a session after its program stopped ([faults.md](faults.md)). Not its first line: after the recorder's own first lines (`opened` and those it writes with it), this program's come in this order: `lamp_level` if a lamp was asked, each `not_taken_up`, `worse_since_change` if that offer stands, then `restarted`, then the last `lamp_dim_band` asked while it was not recorded. Lines of the images, such as `run`, may fall between them |
| `camera_lost`, `images_dropped`, `lamp_dim` | `eye`, `why` | A camera gave no more images; more than 1% of them did not come, over 10 s; P1 is less bright than 0.7 of what it was (`lamp_dim_part` in the settings' file), and `lamp_dim` is held while it stays below 0.7 plus `lamp_dim_band` (0.05). Its `fault_over` comes when P1 is back at that or above, is found in fewer than a quarter of that eye's images, or the camera is lost; or when the lamp's level or the speed is set again. A restart does not end it, and an eye without images holds it (XY-072, [control.md](control.md#the-lamps-warning-warn)). `lamp_dim` without an eye: neither shows P1 at all. Judged at the once-a-second look and whenever the console's `state` is asked: **every warning shown is recorded** (PI, 2026-12-13), however briefly |
| `p1_dim`, `p1_two`, `p1_too_dim`, `image_soft`, `eye_moved` | `eye`, `why` | What the console warned of in one eye's images, judged over the last 10 s (`--lost-over`, 10 if left out), at the same moments as `lamp_dim`. That window can reach back past the `open`, so a recording can begin with a warning from images before it; `why` is the console's sentence, whole, with its numbers as the warning began. **`p1_dim`**: P1 no longer fills the camera's range in 10% or more of the images that show it; it is still measured there. **`p1_two`**: in at least one image two spots could each be P1, so that image gives no signal (`found_flags`, bit 0). **`p1_too_dim`**: in 10% or more of the images P1 is not taken, since the spot that would be it is too dim beside what P1 was (bit 1). **`image_soft`**: P1 or P4 has become wider by half of the way to the width at which it is lost. **`eye_moved`**: the eye's place in the image, gaze taken out, has moved by 0.5 mm or more. `fault_over` comes at the first judgement at which the console says it no more. **That is not always "put right": it may have got worse.** `p1_dim` ends also when no image shows P1 any more, and `image_soft` and `eye_moved` when the reflection that had become wider, or the eye's place, is found in fewer than a quarter of the images: look at the marks in the rows. **There is no dead band, so a value at its limit can begin and end often**. The last two compare with the first whole window after the session was opened in which P1, P4 and the eye's place are each found in a quarter of the images or more; before that they are not judged. So each `open` begins that comparison anew, and a restart does not. After a restart all five are judged again from the images that come |
| `cameras_apart` | `why` | The two cameras put one exposure at two times, or started a count on different triggers (`faults.md`). Those rows have flag bit 0 off |
| `console_silent` | `why`, `value` | `value`: seconds; `pulse`: the newest as it began. This program's console went unanswered for at least 5 s in one stretch: past the time after which `xgaze-run` would answer `state` for it (its `--answer-within`, if left out). Whether a request came meanwhile, or an `xgaze-run` was there to answer it, is not known here. Samples went on. Written once it answers again. **Only one unbroken silence is recorded, and xgaze-run warns of one request's wait:** a wait split across turns of the console's loop is shown and not recorded, such as a `tick` that stalls 3.9 s followed by an answer that takes 1.5 s, or a backlog of requests from two consoles (XY-076) ([faults.md](faults.md)) |
| `fault_over` | `why`, `eye` | `why` is the name of one of these nine: `camera_lost`, `images_dropped`, `lamp_dim`, `p1_dim`, `p1_two`, `p1_too_dim`, `image_soft`, `eye_moved`, `cameras_apart`. The console says it no more. For `p1_dim`, `image_soft` and `eye_moved` it may have got worse, past judging (above). A fault that is there when the recording begins has its line at the first look or `state` after that, within a second; one that lasts to the end has no `fault_over` |
| `camera_temperature` | `eye`, `sensor_c`, `board_c`, `powered_s` | `powered_s`: since the camera was powered. Each is null where the camera does not say. At the opening, then every `temperature_every_s` of the settings' file (60 if left out, at least 1). A camera that says nothing has no line |
| `pc_temperature` | `cpu_c`, `cpu_mhz_least`, `cpu_mhz_most` | Each is null where the PC does not say it, `cpu_c` or the two of the cores, while the other is given. `cpu_c`: the warmest of the processor's sensors (its thermal zones, and hwmon's k10temp or coretemp; read on a made-up `/sys` only, XY-062); the others: of its cores now. When: as `camera_temperature`. A PC whose system says neither has no line (a Mac) |
| `eye_box` | `pulses`, `left_exposures`, `right_exposures`, `mismatches` | Its counts since it was started. At the opening and once a second, from a box that counts. As last read, so the rows' pulses may be ahead of it |
| `box_run` | `restarts`, `box_boot`, `box_run`, `box_pulse` | Where a run of the eye box's pulses begins: at the first row it knows the pulse of, and at each new run. `box_boot`: its count of its own starts; `box_run`: of its runs since; `box_pulse`: its own count at the row of `restarts` and `pulse`. So up to the next such line a row's `pulse` is this `pulse` + its `box_pulse` − this `box_pulse`. A line stands too where only the cameras' count starts over (`restarts`), for a row's `pulse` then stands for another of the box's. Today only the simulated box has any |
| `camera_set` | `eye`, `changes`, `exposure_us`, `gain_db`, `black_level` | How this eye's camera makes its images: at its first image in the recording, and when any of the three changes, all three again; no line while they stay. **At most one line for each eye a second.** The first change is written at once; those within a second of the last line wait, and are one line with the newest values. `changes`: how many changes the line stands for, 0 at the first image. `pulse`: the first image that is so. **Where `changes` is more than 1, the values in between are lost**, but for the exposure, which is in every row; a program that is killed also loses what waited. The exposure and the gain are what the images themselves say, the gain otherwise what the camera said when it was opened (`camera_read`). The black level is what it said then, or says since, asked once a second: so its change is written up to a second late. Each is null where the camera does not say |
| `image_incomplete` | `eye`, `count`, `restarts`, `after`, `before`, `why` | `count` images of this eye came incomplete, within a second of the first: `lab_ns` is when that one came. One line for all of them, whatever came whole in between, so the counts of the lines add up. `restarts`: the count they came in, as the rows have it; null where no row has it, or nobody can say: the eye had no whole image before them and the count has started over, or its count was numbered anew among them. `after`, `before`: the pulses of the last whole image before them and of the first one after; null where none came, had come yet, or it is of another count. **`pulse`**: of the last whole image before the last of them, 0 where none came. `why`: what the camera said of the first of them. The first line of a recording may begin before it, with those since that eye's last whole image. What it means for a row: ["Why an eye has no whole image"](#why-an-eye-has-no-whole-image) |
| `motors` | `slide`, `um`, `who`, `moved_lab_ns` | A slide was moved since the recording before: the first lines of the next one. Where it is now, nobody can read (XY-004) |
| `session_over` | `who` | wl-xcon said, as it closed this recording, that nothing more of the session will be recorded (`close` with `over`, `control.md`). After `closed_by`. Where no recording takes it, `session_over.json` does (below) |
| `camera_clock_set` | `eye`, `why`, `count` | Something was found of that camera's clock at that image, and that image took its back end's step ([which pulse an image is](#words-that-sound-alike)). `why` is one of these eight, word for word: "the camera's clock ran backward"; "the camera's clock ran backward or stood still while its count rose"; "the clock said triggers the count did not see, and the image came half a period or more sooner after its exposure than this camera's recent quickest: the camera's clock was set forward"; "the image came half a period or more sooner after its exposure than this camera's quickest before the triggers last counted as missed: the camera's clock was set forward there, a late image hid it, and the images from there on, this one and this count's after it too, may stand too far ahead"; "the camera gave no time of its own with these images: each took its back end's count"; and, only for a camera whose `image_delay_ms` is known, "an image came sooner than any image can: the camera's clock was set", "its images came later than its clock allows, for half a second together: it was set, or ran off. If it was set back while images of this camera were missing, this count's images from there on, this one too, may stand early" and "no image for more than 2 s by the camera's clock: its rate to this PC's is learned again" (this last says the clock was not seen set, its image was placed like any other, and it has no `count`). `pulse` is the first image's. **One line for each run of images in a row of one eye with the same `why`**, `count` of them, written when that eye's next image says something else, when its count starts over, when the recording changes or when the camera ends: a clock that stands still costs one line. Its `lab_ns` is when the run's first image came, its `run` that image's count's (or, if the rows have not come to that count 2 s later, theirs then). **Where that camera's `image_delay_ms` is known** and the check that comes with it found the step, what this PC knew of the camera's clock was dropped at that image, and `mid_pc_ns` is 0 for about half a second after, where it was known before. That is so for the first and the last three of the eight, always, and for the step that a late image hid if that check found it too; for the others nothing is dropped. **Its `camera_ns` from there on is on another footing**: a reader that compares `camera_ns` with the pulses starts again at that image. For the step that a late image hid, it was so from the late image on |
| `trigger_unsure` | `eye`, `why`, `count`, `value` | Which trigger these images belong to is not certain. `why` is one of these six, word for word. Of a run of images, `count` of them, `pulse` the first one's and `value` the largest of their steps, each from that eye's image before, in trigger periods by its camera's clock: "the camera's clock could not say which trigger these images are: each took its back end's count"; "after more than 250 periods without an image the count disagreed with the camera's clock: the whole periods between this PC's two arrivals were taken, which the clock agreed with"; "after more than 250 periods without an image the count disagreed with the camera's clock, and the arrivals could not say: the clock's place was taken, within 500 periods". Of one image, which stands for those after it, `count` 1: "the first image after more than 250 periods without one came half a period or more later than this camera's quickest since: it, and this count's images after it, may stand a trigger late", written 32 images after the image it names in `pulse`, `value` how late that one was, in periods; "triggers were counted as missed, and soon after, before that could be borne out, the camera's clock was found set, could not say which trigger an image is, or went long without one: if what was counted was the clock set forward, which a late image hides, this image and this count's after it stand too far ahead", written at the image at which that was found, `pulse` the first image after the first of those misses, or this eye's first image in the recording if that began later, and `value` how many triggers were counted as missed; and "this camera's images have come a whole number of periods later after their exposures than before, 256 of them on end: if it missed a trigger as its clock was set back, this image and this count's after it stand a trigger early", written at the last of the 256: `pulse` is the first such image, or this eye's first image in the recording if that began later, and `value` how much later they come, in periods ([which pulse an image is](#words-that-sound-alike)). **One line for each run of such images in a row of one eye**, written when that eye's next image says something else, when its count starts over, when the recording changes or when the camera ends: a clock that cannot be read costs one line, not one an image. Its `lab_ns` is when the run's first image came, its `run` that image's count's (or, if the rows have not come to that count 2 s later, theirs then); the last three sentences' `lab_ns` is when the image came at which they were written |

**`lab_clock`** is what the system itself says, on Linux the kernel's own count (`adjtimex`, read and never set; [its page](https://man7.org/linux/man-pages/man2/adjtimex.2.html),
2026-12-13): `offset_ns` is what the clock still has to be moved by, `error_ns` the estimated error (`esterror`) and `most_ns` the largest (`maxerror`). It is looked
at once a second, so a change is told at most that late. **"unknown" is never "fine":** it stands on a Mac, and wherever the system does not say, with three nulls.
The time service must keep the kernel's count up; that chrony does so only with its `rtcsync` setting is UNVERIFIED, and is tried with the tracker PC's recipe (XY-001).

**As a drive fills** the recorder takes these steps itself, with `who` "automatic", each once and never back: `space_low`, `condensed`, `video_stopped`, `patches_stopped`,
`measurements_low`. `value` has the hours of video left in the first three, and in the other two the hours until the rows' drive is full. Rows are written to the last byte.

- **Where video and the measurements are on one drive** the steps come in that order.
- **Where they are on two, each drive is judged by its own room.** The first three are of the drive that video goes to, and video stops there a minute of full video before it is full.
  The last two are of the measurements' drive. Neither drive costs what lies on the other, and `why` names the one that is short.

When each is due is in
`live.json`'s `space` (`SpaceLimits` in `include/xgaze/space.hpp`). The room it goes by is what the drive has free less what waits in
memory to be written there, so that what is kept for the rows after `patches_stopped` is theirs. `patches.bin` is closed once
the rows measured before `patches_stopped` are written, and the video files once `video_stopped` is: a drive may keep room for a
file that is open.

### `settings.jsonl`

`{"lab_ns":…,"run":…,"pulse":5210,"setting":"p4_min_snr","eye":"left","was":8,"is":10,"who":"…","number":15}`

| Key | What |
|---|---|
| `lab_ns`, `run` | as in `events.jsonl` |
| `pulse` | the first pulse that the change holds for |
| `setting`, `eye` | which, by the name it has in `live.json`'s `eyes`, and of which eye |
| `was`, `is` | a number, or a list of them |
| `who` | a person or "automatic" |
| `number` | the settings number from that pulse on |

`pulse` is the first one it holds for, in both eyes, and `number` what the rows' `settings` say from that pulse on; a
change of several settings has a line for each, with the same two. If the pulse count starts over
before that pulse, the change holds from the new count's start, and the rows' `settings` show it. The settings at the start are in `live.json`, under `eyes`.

## How it ends, and how it may not

`live.json` and `storage.json` are written when the session opens, with `"closed": null`, and again when it ends, `live.json` with the size
and CRC-32 (zlib's) of every file beside it. A video file's are in its own description. So:

- **`closed` is null:** the program was killed, or could not write everything. Every whole row, record, image and line still
  reads. Rows are held back until no blink can still reach them, about 0.3 s at 1000/s, so a killed program's `live.bin` ends that
  much before its video.
- **What could not be written** is counted in `rows_lost` and its like, in the events, and by the program on stderr. The program never
  waits for a disk: what does not fit in memory while the disk stands still is dropped and counted, and writing goes on when it can.
- The two ends are apart on purpose: a storage drive that goes away leaves a whole, closed `xgaze/`, patches and all. And patches that could not all be written
  leave whole, closed rows: `closed.patches.bin` is null then, and `patches_lost` says how many are missing.
- **Rows never wait for patches**, though both go to one drive. Each has its own memory and its own writing thread, and patches hold back while more than about 5 s of rows wait.
  A drive too slow for both loses patches, which is said and counted.
- **A close takes as long as the rows' drive goes on taking what waits**, however slowly: up to 18 MB of rows, events, settings and exchanges. A drive of 1 MB a second takes 18 s for a full memory;
  one that keeps up, no time. It gives up on a file only after 3 s without a write that succeeded (or as long as a write itself hangs). Then come patches, for 3 s at most once it is their turn, and the video, for 10 s
  in all at most.
- **Video keeps the rows open for no longer than that.** If it had not finished by then, slow or not, `live.json` is closed with every sum, `events.jsonl` has a line `video_unfinished`, and the rest of the video
  is written after that, for as long as it takes. What was lost of it then is in `storage.json` alone (`closed.images_lost`); a drive that never answers leaves that one's `closed` null.
- **A description is written after its video file is on the drive** for the files that end with the recording, and for one cut at its
  front: those are synced first, and a file that cannot be is left with none, as a killed program's would be. A file finished during the
  session is described without that, for now (XY-061).

**`session_over`** is wl-xcon's word that the session is over; the recording that has it is its last. `DONE` (below) is written by the copy
tool once that recording and every one before it are whole on the lab's storage, never by the recorder: until then, a session may still be going
on, or its files may still be on their way.

## `DONE` and `recordings.json`

`<session>/xgaze/DONE` is **wl-xsavefile's DoneMarker, version 1**: YAML, and its presence means the session is over and every file of it is on the
lab's storage, checked. `<session>/xgaze/` travels to the lab's session storage like every system folder, and wl-xsavefile's watcher reads `xgaze/DONE`
(answered 2026-12-13). `xgaze-copy --session <session>/xgaze` writes both files (the PI, 2026-12-13), at the end of a run that copied every
recording of the session it found and kept nothing back, and only if:

- **wl-xcon has said the session is over**: the highest-numbered recording that began, the one with a `live.json`, has a `session_over` line in its
  `events.jsonl`, **or `session_over.json` covers it**. Without either a session may yet go on, under the next number. The copy says why it wrote
  none, and ends with 1.
- **every recording that began is whole on the lab's storage**: it was among those this run copied, by its `recording` id, and its `storage.json`
  there has `copied.whole` true. None is being recorded, and no file of it stayed on the recording PC.
- **every recording's `patches.bin` is there and is what was recorded**: its size and CRC-32 are those in `live.json`'s `closed`, unless that has none, as after a kill or
  where not all could be written. It is not copied, so nothing else would notice a damaged one.
- **there is no `DONE` yet.** It is written once and never again, nor changed: under a name of its own first, `DONE.<random>.part`, made to disk,
  then given the name `DONE` by a second link that fails if the name is had, and the first taken away. A reader that sees `DONE` sees all of it.
  A `.part` left by a stopped program is no `DONE`. **A `DONE` that is there, whoever wrote it, is left as it is**: one written in error is taken
  away by a person, never by a program.

**Order.** `recordings.json` first (under a name of its own and renamed, so whole or not at all), and then `DONE`, last, once every file it lists is in
place. `DONE` lists `recordings.json` like any other file.

**`session_over.json`** is wl-xcon's word where no recording can take it: `close` with `over` while the session is not being recorded, after a restart
that has not recorded it again or while no tracker runs (`faults.md`), or when the recorder had no room left for the line. The tracker writes it, and
while none runs `xgaze-run` has `xgaze-track --session-over` do so, as a process of its own. Under a name of its own first, synced, then renamed, and
the folder synced. It counts for every recording up to `after`, the highest-numbered folder there was as it was written: a recording begun after it
needs its own `session_over` line. `DONE` lists it like any other file. Its keys are below.

### `DONE`

Exactly these keys, in this order, as wl-xsavefile's `DoneMarker` has them:

| Key | What |
|---|---|
| `schema_version` | `1` |
| `system` | `xgaze` |
| `transfer_finished_at` | when it was written: ISO 8601, in UTC with its offset (`2026-12-13T14:08:14.104341+00:00`), never without a zone |
| `files[].path`, `.bytes`, `.blake3` | **every file in `<session>/xgaze/`** but `DONE` itself, in the order of their paths |

`path` is relative to `<session>/xgaze/`, POSIX, never absolute and never holding `..`; `blake3` is the lowercase hex of the whole file (the 32 bytes
of the standard output). The copy writes the YAML itself, strings in double quotes, so a hex sum is never read as a number. Anything in the folder
that is no file (a link, say) stops `DONE`, and it is said: wl-xsavefile frees the folder only when every file is listed.

### `recordings.json`

| Key | What |
|---|---|
| `format`, `version` | `"xgaze-recordings"`, 2 |
| `session` | the session's id, as the recordings' `live.json` say it; null if they name none |
| `lab_ns` | when it was written |
| `program.name`, `.version` | by which program |
| `sums` | in words: BLAKE3 (the 32 bytes of its standard output, in lowercase hex) of each file's bytes as they lie |
| `session_folder` | where the session's `xgaze/` folder was, on the PC that wrote it |
| `storage.root`, `.id` | the lab's storage: where it was, and the id in its `xgaze-lab-storage.json` |
| `recordings[].number`, `.state`, `.why` | **one for every number from 1 to the highest folder**, in order, also those that hold nothing. `why` is null for a whole one |
| `recordings[].recording`, `.closed` | below |
| `recordings[].session_files.<file>.bytes`, `.blake3` | below |
| `recordings[].stored.path`, `.files.<file>.bytes`, `.files.<file>.blake3` | below |

A recording's entry has `number` and `state`, and `why` in words where it is not `"whole"`:

- `"whole"`: `recording`, its id; `closed`, false for one whose program was killed; `session_files`, each file of `<session>/xgaze/<n>/` and of the
  folders in it by its path from there, with its `bytes` and `blake3`; and `stored`, with `path`, the recording's folder under the storage root, and
  `files`: each `video/*.ximz`, **the packed file as it is stored, not the video it unpacks to**, with `bytes` and `blake3`.
- `"missing"`: there is no folder of that number. None was begun under it, or it was taken away; the next recording took the number after it all the same.
- `"empty"`: its folder holds no `live.json`. Its program stopped before the recording began, and nothing of it is on the lab's storage.

**A killed recording** is whole like any other once it is copied: its `closed` is false, and its sums are of what its files held when `DONE` was
written, which is what was copied. Whether its last bytes are all that the program meant to write, nobody can tell, `DONE` or not.

**Every file that `live.json` has a sum of is compared with it first**: `live.bin`, `events.jsonl`, `settings.jsonl`, `exchanges.bin` and `patches.bin` of each closed recording. If one is gone, cut or
damaged there is no `DONE`, a person is told which, and the originals stay as they are.

**What is summed, and what not.** `DONE` lists every file in the session's folder, as it is. `recordings.json` adds, on the lab's storage, only
the packed video. The descriptions there (`video/*.json`) and `storage.json` are not:
a later run of `xgaze-copy --keep` writes them again (XY-055). **Each sum on the lab's storage is the one taken when that file was read back after its
copy**, in this run or an earlier one, as long as its size there is the one it had then; only a file with no such sum is read now. So a stored file
damaged since without a change of size keeps the earlier sum in `recordings.json`, and only a reading of every byte, as `check_done` does, finds it.
**`DONE` never lists an unfinished file**: a `DONE.<hex>.part`, `recordings.json.<hex>.part` or `session_over.json.<hex>.part` that a killed program
left is taken away before the sums are taken, and one left beside a `DONE` that is there is taken away if it is that same file under its first name.
`files.check_done(session, storage)` sums every file again in Python and says what differs: a file `DONE` lists that is not there, a file in the
folder that `DONE` does not list, and each sum of `recordings.json`.

### `session_over.json`

| Key | What |
|---|---|
| `format`, `version` | `"xgaze-session-over"`, 2 |
| `event`, `who` | `"session_over"`, and who said it, as in the line |
| `after` | the highest recording number there was |
| `lab_ns` | when it was written, by the PC's calendar clock |
| `by` | which program wrote it, and why no recording took it, in words |

### `lamp_dim_band.<lab_ns>.json`

A change of the lamp warning's band that no recording could take. Never half written: `DONE` lists no unfinished one.

| Key | What |
|---|---|
| `format`, `version` | `"xgaze-lamp-dim-band"`, 2 |
| `event`, `value`, `who` | `"lamp_dim_band"`, and as in the line |
| `after` | the highest recording number there was |
| `lab_ns` | when it was written, as in the file's name |
| `asks`, `first_lab_ns`, `last_lab_ns` | how many were asked while the session was not recorded, of which this is the last; when the first and the last were asked |

## Size

Sums, not measurements; video for the example camera, 800 × 620 pixels, 8 bits, not packed. A camera of more bits doubles `patches.bin`, to
8.4 and 16.7 GB, and its video's pixels by what `raw-video.md` says of its layout: 10 bits packed is 1.25 times, 16 bits twice.

| One hour | at 500/s | at 1000/s |
|---|---|---|
| `live.bin` | 0.79 GB | 1.58 GB |
| `exchanges.bin` | 1.4 MB | 1.4 MB |
| `patches.bin`, something found in every image | 4.2 GB | 8.4 GB |
| Full video, both eyes (**bursts only**: real sessions record condensed, PI 2026-12-13) | 1.79 TB | 3.57 TB |

The drives are 4 TB per eye (PI, 2026-12-13): full video fills one in about an hour at 1000/s, which is why a session records condensed and full is
for short bursts in testing and development.

Condensed video depends on the animal: 4 minutes of every session, and 1 s and more for each blink or loss. At 1000/s a minute of
both eyes is 59.5 GB. On top of what an animal costs, the images that nothing the tracker sees chooses: with the settings' defaults
one image in 100 at 1000/s (1 in 50 at 500/s) and 2 s of every 60, 0.043 of full video (0.053), 155 GB an hour at 1000/s, 95 at 500/s.
Beside the 0.21 the design reckons for losses (XY-030), that is 21% more at 1000/s and 25% at 500/s, a little less where a stretch falls
on a loss. The recorder counts both in the hours it says are left.
