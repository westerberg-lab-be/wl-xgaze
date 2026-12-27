# Commands and answers (format version 1), and the small pictures

How a console runs `xgaze-track`, by itself or behind `xgaze-run`: it asks, and is answered; and it can watch a few pictures a second of each eye. For wl-xcon, and for
whoever writes another console.

- Written and read by `Control` (`include/xgaze/control.hpp`) and `Preview` (`include/xgaze/preview.hpp`).
- Examples: `tests/golden/control-v1/`, a request and its answer for every command, and for what is refused, as bytes and, in
  `pairs.json`, for people. `tests/test_control.py` holds today's program to them, and the table of commands below to the program.
- Ours, from the design's §3.2 to §3.4, §4.5, §5 and §6.

**Nothing here can make a sample late.** Commands are answered by a thread that finds and sends nothing. A console that is gone changes
nothing: the tracker goes on as it is.

## The way there

`xgaze-track --control HOST:PORT` opens a ZeroMQ `ROUTER` socket; connect with `DEALER` or `REQ`. It binds to the address it is given
and to no other. **Behind `xgaze-run`, that listens there in its place** and hands on what is asked, so a console does not lose its
connection when the tracker is started again ([what happens then](faults.md)). `127.0.0.1` is this machine alone, and on a rig it is the PC's end of the cable to the console. **There is no password:**
whoever can reach the port can give commands. A port of 0 takes one that is free, and stderr says which.

A request is one msgpack map, and so is its answer:

```
{"v": 1, "id": 7, "do": "set", "who": "…", "eye": "left", "settings": {"p4_min_snr": 9}}
{"v": 1, "id": 7, "ok": true, "why": "", "waiting": […]}
{"v": 1, "id": 7, "ok": false, "why": "p4_min_snr (Dimmest fine reflection) is 5 to 40 x noise, not 99"}
```

- **Every request has one answer**, in the order they came. `id` is a whole number of the asker's own, and comes back; 0 where none could
  be read.
- **`ok` false: nothing was done**, and `why` says why in words that can be shown as they are. With `ok` true, `why` is empty. One exception, from
  `xgaze-run` alone: a tracker that stopped, or stood still, before it answered may have done it; `why` says so, and `state` knows.
  **Where an open session is the reason**, the answer has its name beside `why`, as `open`: where `open` is
  refused because a session is open, still closing or not recorded since a restart, and where `close` named another. No other refusal has it.
  **The key itself says that a session is open.** It is null for one that a person began with `--record` and without a name: `why` then says "a session
  without a name", `state`'s `open` is there with `session` null, and `close` without `session` closes it.
- **Refused whole, with the reason:** what is not one whole msgpack value (also one more than 8 lists or maps deep, or with an extension
  type), another `v`, an unknown command, an unknown name of a value, a missing value, one of the wrong kind or outside its limits. A whole
  number is sent as one: 40.0 is not 40. A null is a value left out. Longer than 65,536 bytes is refused; longer than 1 MiB ends the
  connection, and is the one thing without an answer.
- **`who`** is the person who did it, for the files: 1 to 64 bytes of text. "automatic" is the program's own word, and refused.

## The commands

| `do` | Values | Gives | Refused, beside wrong values |
|---|---|---|---|
| `facts` | | What does not change: `program`, `commands`, `cameras`, `setup`, `speeds_hz`, `lamp` (`levels_w_m2`, `first_w_m2`, `absent`), `motors`, `settings` (below), `marks`, `pictures` (`port`, `topics`, `per_second`), `storage`, `warn` (below); and `back_ends`, only in a program with camera back ends from outside built in: the `name` and `commit` of each ([more](../xcore.md#camera-back-ends-from-elsewhere)) | |
| `state` | | How it goes now (below). Ask as often as once a second | |
| `open` | `who`, `session`, `animal`, `folder`; `under`, `video`, `viewing` | `recording`, `from` | Without a session's id. While one is open or still closing, **also another one that is not recorded since a restart, or the same one at another place** (below); while a change waits for its pulse; if another session's recordings lie there; while the drive for video does not answer; with no storage |
| `close` | `who`; `over`, `session` | `recording`, `until`; both null if the session was not being recorded any more, after a restart, or was closed by a refused `close` with `over` (below) | No session is open; **another is open than `session` names** |
| `restart` | `who` | | By an `xgaze-track` that runs by itself. [What it does](faults.md#restart) |
| `speed` | `who`, `rate_hz` | `rate_hz` | Anything but 500 or 1000; during a session; a camera that cannot |
| `lamp` | `who`, `level_w_m2` | `level_w_m2` | **Anything that is not on `facts`' list**; during a session; no lamp |
| `video` | `who`, `video` | `video` | From condensed back to full; once video was stopped; no session |
| `suggest` | `seconds` (1 to 10; 5 if left out), `again` | `stage`, `seconds_left`, `suggestion` | No pictures |
| `accept` | `who`, `suggestion` (its `id`) | `waiting` | Any but the newest; one that changes nothing |
| `set` | `who`, `eye` ("left", "right", "both"), `settings` (a map of names and values) | `waiting` | Outside its limits; settings that do not go together. All of them are taken, or none |
| `automatic` | `who`, `on` | `on` | |
| `apply` | `pulse` | `changed`, `number`, `from` | The change before it still waits for its pulse; a pulse more than 10 s ahead |
| `check` | `what` ("animal", "model eye"); `seconds`, `again` | `stage`, `seconds_left`, and each eye's numbers | "model eye": no motor turns one yet |
| | `what` "storage"; `hours`, as planned, up to 24 | `stage`, `hours`, `fits`, `video_fits`, `hours_left` and `video_hours_left`, each `full` and `condensed`; `measurements_fit`, `measurements_hours_left`, `waiting_for_nas`, `warnings` | A drive does not answer, or is not there; with no storage |
| `move` | `who`, `slide`, `um`, `person_at_rig` | | **During a session; unless `person_at_rig` is true**; more than 5000 µm; "no motors" |
| `warn` | `who`, `lamp_dim_band` | `lamp_dim_band` | Outside 0 to 0.2; with `lamp_dim_part`, more than 1 |

**"During a session"** is from `open` to `close`, also while the session is not recorded after a restart and waits for its drive ("IS NOT RECORDED
since the restart" in `warnings`): `speed`, `lamp` and `move` are refused then too, so the session goes on with the lamp, the speed and the cameras
where they were.

### Sessions: `open`, `close`, `video`

`folder` is **the session's own `xgaze` folder**, from the disk's root on, never a recording's inside it: its last part is `xgaze`,
and any other name is refused, `xeyes` too, which version 1 of the files had. The folder around it must be there. `session` is the session's id as wl-xcon has it, and `animal` the animal's; both go into the files. `under` is the session's folder
under the storage root (`xgaze-track --storage`), the session's id if left out. `video` is "full" or "condensed"; **condensed if left out**: real sessions record condensed video, and full video is for short bursts in testing
and development, chosen on the console (PI, 2026-12-13).
`viewing` is "both", "left" or "right": the eyes that see the screen, where a filter put by hand covers the other. It goes into the files
(`live.json`'s `viewing`), and is null there if left out; a restarted program keeps it.

`recording` is which of the session's recordings this is: 1, and after `close` the same session may be opened again, which gives the next number.
Each has a folder of its own, `xgaze/1/`, `xgaze/2/`. `from` is the first pulse
recorded, and `until` the first that is not. **`open` is refused where the session's folder, or the one under the storage root, holds a file of another version of the
files**, or one that is damaged or cannot be read (`xgaze-files.md`): `why` names the file. Another folder, and another `under`, is what helps. **An `open` that is refused leaves nothing behind**, and the same can be asked again: while a
copy to the lab's storage has the folder for itself, say, or when the drive is full.

**`close` takes the session's name, `session`, as `open` was given it, and then closes no other.** If another session is open, nothing is done, with
`over` or without: no recording ends, no word is written, and the answer has the open one's name as `open`. If none is open: "no session is
open". Left out, `close` is for whichever session is open.

**`open` does not drop a session that is open and not recorded since a restart.** Another session's is refused, with the open one's name as `open`, until
that one is closed. `open` of the same session is taken: it is recorded again from there, in its next recording, as after any `open`. **But only with the
same `folder`, `under` and `animal`**, or its recordings would lie in two places, of which one never hears that the session is over: `why` says where it is
open, or with which animal. Another way to the same place, such as a link, is the same place. To go on somewhere else, because the folder is gone, say,
`close` it first: without `over` that works also where nothing can be written.

**`state` says which session is open, as `open`**, for as long as it keeps another from being opened: while it is recorded, while it is not recorded
since a restart, and after `close` until its files are finished (`recorded` stays true until then). One exception: a tracker that does not answer
while it finishes them. `xgaze-run` then answers in its place, and its `open` is null, since it does not know of them
([more](faults.md#state-in-the-three-cases)): with `eyes` missing and `running` "running", null does not mean that another session can be opened. **A program whose `state` has the key `open`, null included, knows `session` in
`close` and refuses that `open`**; one whose `state` lacks it does neither, and refuses a `close` with `session` as an unknown name.

The recorder itself lets video go as the drive fills ([the steps](xgaze-files.md#eventsjsonl-and-settingsjsonl)). So `video` in an answer or
in `state` is what is kept now, whoever decided it: "full", "condensed" or "stopped".

**`over`, true, says that nothing more of this session will be recorded**: the recording gets a `session_over` line after `closed_by`, and
the copy tool may write the session's `DONE` once every recording is whole on the lab's storage (`xgaze-files.md`). **Where no recording can
take the word, the session's folder does**, `session_over.json`: when the session is not recorded since a restart, when no tracker runs
(`faults.md`), and when the recorder had no room left for the line. A close whose word could not be written anywhere, also because the folder holds a file of another version, a damaged one or one that cannot be read,
is refused with the reason. Left out or false, another `open` of the same session may follow. **A session that never says so gets no `DONE`**: each `xgaze-copy --session` of it copies what it can, says
that wl-xcon has not said the session is over, and ends with 1. Its files are all on the lab's storage, checked, all the same.

**After such a refusal, `close` without `over` leaves no session open**, and the end can still be said once the file is put right. These answers hold
without `session`, or with the name of the session that was refused; with another name, and none open, it is "no session is open":

| Who refused | The session after the refusal | `close` without `over` then | `over` again, once the file is put right | `state` then |
|---|---|---|---|---|
| The tracker, with a recording | Closed by the refusal itself | Yes, with `recording` and `until` null, until `over` has been written, the next `open` or the next restart | Yes, both null, until the next `open` or the next restart | `recording` with `closing` true, and `open` with the session, until its files are finished; then both null |
| The tracker, the session not recorded since a restart | **Still open** | Yes, both null: this closes it. If it is recorded again by then, it is closed as any other. Asked again, as in the row above | Yes, before the plain `close` and after it, until the next `open` or the next restart: both null, or the numbers of a recording that this closes | `recording` null, `open` with the session and `recorded` false, and `warnings` says that it is not recorded, until it is closed or recorded again |
| `xgaze-run`, while no tracker runs | Closed by the refusal itself | **Refused: "no session is open". After such a refusal that means that the session is closed** (XY-161) | Yes, both null, **until a tracker runs again**. From then on say it with `xgaze-track --session-over` and that session's `xgaze` folder: `close` with `over` writes nothing for this one. **With its name as `session` it does no harm**: refused, whether another session is open or none. Without a name it would end the session that is open then | `recording` and `open` null, `running` "restarting" or "stopped" |

Where the session is closed, a tracker that was started since knows of no refusal: it answers both with "no session is open", and no session is. The word is then written by hand, with `xgaze-track --session-over`.

`close` answers at once, and the files are finished after it. `state` has `recording` until they are, with `closing` true, and then
`last_recording`, whose `whole` says whether every file was closed in order. **On a slow drive that can take a minute or more**, and for as long as a drive
stands still it does not end ([how it ends](xgaze-files.md)). So a console waits as long as `closing` is true, and shows it: until then no session can be opened, and a program ended meanwhile loses the rows that wait.
**`xgaze-run --close-within` is 30 s unless it is given:** a tracker that a person ends has no longer than that.

### The drives

Video goes to one drive; rows and patches lie in the session's folder, on the same drive or on another. `state`'s `storage` says how it goes with both, once a second. **Before a session
nobody knows which drive its folder will be on:** it is then judged as if there were one, and what is the measurements' own is null.

- `hours_left`: how long video still fits before it has to stop, if all of it is kept (`full`) and if only `condensed` is. During a session, from
  now on; without one, for one opened now. With two drives, the lesser of the two's hours. Room for patches and measurements is kept back, and not counted. How much condensed video comes to
  depends on the animal's blinks, so `condensed` is an estimate.
- `video_hours_left`: the same two, of the drive that video goes to alone: until video would have to stop.
- `measurements_hours_left`: until the drive with the rows has no room for one more, with everything there going on and given up as it comes due. **After that rows are lost**, so this has a
  warning of its own: "ROWS ARE LOST SOON", from an hour before (`space_warn_hours`).
- `kept`: what is kept now, each by itself, whoever let the rest go: `video`, "full", "condensed" or "none", and `patches`, true or false. With two drives either can stop without the other.
- `step`: "enough", "low", "condensed", "no video" or "no patches": what the recorder has given up, or would at once in a session opened now.
  **Before a session it is judged by condensed video**, which a session opened now keeps, and so is its warning, which says beside how much
  full video fits, for bursts. During a session, by what is kept then. **One word cannot say two things:** where the room took several, it is the last of this list, so "no patches"
  says nothing of video where there are two drives. `kept` does.
- `waiting_for_nas`: files still to be copied to the lab's storage, of every session but the one being recorded. **The tracker finds this out
  itself**, and a console asks nobody else: `xgaze-copy` takes a file from the drive only once its copy has been checked, so it counts what is
  there, every ten seconds and when a session ends. What `--keep` left there with a checked copy does not count.

**What the recorder gave up by itself** is in `recording`'s `given_up`: those lines of `events.jsonl`, word for word, in order, with `who`
"automatic". One that a person asked for is there too, with their name. The automatic ones are in `warnings` as well, in words.

`check` with `what` "storage" and the planned `hours` answers at once, before a session is opened: whether `full` fits and whether `condensed`
does, and in `warnings` what to do if not; empty if all is well. During a session it also warns when the measurements do not fit for so long. **A warning is for condensed video**, which sessions keep: that full video does
not fit for the planned hours is in `fits` only, since full is for short bursts. **`fits` is of both drives.** `video_fits` (`full`, `condensed`) and `measurements_fit` say which of them is
short; the second is null before a session. It refuses nothing: a session may be opened all the same. `stage` is
"collecting" only in the first moment, before the drive was looked at.

Each drive is looked at by a thread of its own, and judged by its own age. **If one stands still**, or its folder is gone, its numbers are null, after 5 s in the first case; `warnings` says which
it is and for how long it has not answered, and everything else goes on:

| During a session | Null | Goes on |
|---|---|---|
| The drive that video goes to | `free_gb`, `hours_left`, `video_hours_left`, `waiting_for_nas` | `measurements_hours_left`, `kept`, `step`, and the warnings of the measurements' drive |
| The measurements' drive | `measurements_hours_left`, `hours_left` | `free_gb`, `video_hours_left`, `waiting_for_nas`, `kept`, `step`. The warning says that rows wait in memory, for less than a minute, and are lost then |
| Both, or the one there is stands still | Every one but `kept` and `step`, which say what the recorder keeps | The warning says of the rows what it says above |

Before a session all of them are null then, and an `open` is refused within a second.

### The lamp and the motors

**There is no command, setting or file that asks for a level off the list**, and the list is part of the program: 0, 2, 3, 4, 6, 8, 10, 12, 15, 20,
then steps of 5 to 70 W/m² at the eye (the PI, 2026-12-24). 70 is the most because all lamps share one allowance, and the behavior cameras' take
part of it. **`first_w_m2`, 2, is what a console offers first at setup. It is only offered:** the program never asks the lamp for it by itself,
until Task 15 of [the eye box's plan](../superpowers/plans/2026-12-25-eye-box.md) (Call 40), where opening a head-fixed session uses it when no level is known. A level is never rounded
to the nearest. It is set between sessions and stays; nothing sets it but this command, and a restart, **which asks again for the level the
session had, or for 0 if that is not known or not on the list any more**, and then `warnings` says so. `state`'s `lamp_w_m2` is the last level taken, null before the first. The cap itself is in the lamp's sealed current limits, not here.

`person_at_rig` is true only if a person at the rig has just confirmed **this** move. A console must not remember it.

### The lamp's warning: `warn`

**Welfare item 2, the warning only (XY-072; the PI, 2026-12-16: "Yes, small dead band").** `warnings` says that the lamp looks dim, and the files
get `lamp_dim`, when an eye's P1 is less bright than `lamp_dim_part` (0.7, in the settings' file) of what it was at this level of the lamp. **Once
said, it is held while P1 stays below `lamp_dim_part` plus `lamp_dim_band`**: a reading that hovers at the threshold does not turn the
warning on and off. Where it begins does not change. `lamp_dim_band` is 0.05 unless the settings' file or a person says otherwise, and 0 is
the rule without a band. **It changes nothing of the lamp**: no level, no cap, nothing the lamp is asked.

**It ends, with `fault_over`, in these cases and no others:**
- P1 is back at `lamp_dim_part` plus `lamp_dim_band` or above.
- P1 was found in fewer than a quarter of that eye's images in the window, so its brightness cannot be judged. When neither eye shows it,
  the `lamp_dim` without an eye says so.
- That eye's camera is lost (`camera_lost`).
- The lamp's level or the speed is set again, between sessions: the comparison begins anew.

**A restart does not end it.** The restarted program keeps whether it was on, with P1's usual brightness, and holds it. While no image of
that eye has come in the window, as just after a restart, nothing is judged and a warning that was on stays on. A new recording has its own
`lamp_dim` at its first look or `state`, as with every fault already there when it begins.

`warn` sets the band at once, between sessions or in one, since it changes no sample: from the next look or `state` on, also for a warning
that is on. `facts`' `warn` describes it as `settings` describes the finder's, and `state`'s `warn` has it as it is now. A band that would keep
the warning with P1 as bright as usual, `lamp_dim_part` and the band together above 1, is refused. 0.05 is an engineering default, set on
simulated eyes and measured on no real one (XY-031).

**Where a change is recorded** ([the files](xgaze-files.md#eventsjsonl-and-settingsjsonl)):
- While a recording is open: at once, as `lamp_dim_band` with `value` and `who`.
- While the session is open and not recorded since a restart: only the last band asked is kept, with who asked it, how many asks it stands
  for and the times of the first and last, so that a slider's every step neither lengthens what a restart keeps nor writes a file. It is
  recorded in the recording the session goes on in, after `restarted`, or after `opened_by` where a person opened it again, with those in `why`. Closed before that, or where that recording has
  no room for it, it is written beside the recordings, as `session_over.json` is: `lamp_dim_band.<lab_ns>.json`. If that cannot be written
  either, `warnings` says so. A `close` that `xgaze-run` answers while no tracker runs
  does not write them yet (XY-078).
- Between sessions: nowhere, and the band in force at a recording's start is not written yet (XY-077).

**A restarted program keeps the band** a person set. One it cannot use with the settings' file it starts with (outside 0 to 0.2, or with
`lamp_dim_part` above 1) leaves the file's band: `warnings` and the log say so, and every other setting is taken up as usual. The log is
written only if its reader takes it at once, so a reader that has stopped never holds up the restart's ask of the lamp.

**The settings' file** takes `lamp_dim_band` from 0 to 0.2, as the console does, and refuses another. Where it and `lamp_dim_part` come to more
than 1, so with a `lamp_dim_part` above 0.95 and no band of its own, the band is narrowed to what is left of 1, at least 0: `warnings` and the
log say so, and the program starts.

### Settings: `set`, `accept`, `automatic`, `apply`

**A setting changes between trials and never inside one.** `set` and `accept` put changes aside, where `state` shows them as `waiting`;
`apply`, sent when a trial ends, takes up all that waits. With `pulse`, the change holds from the first pulse after that one, or from the next
image if it has gone by. `from` is the first pulse it holds for: the same for both eyes, the samples' settings number and the files. **So a
console sends `apply` at the end of every trial**, whether it knows of a change or not; with nothing waiting, `changed` is empty.

`settings` in `facts` is what the console can show and change: for each its name, `label`, what it `means`, `unit`, `low`, `high`, `step`,
whether it is `whole`, how many `numbers` it has and its `usual` value. Setting one back to what it is now takes it off the list that waits.

`suggest` looks at both eyes for some seconds and then thinks: ask until `stage` is "ready". A suggestion has for each eye the share of open
images measured well now and with the new settings (`good_percent_now`, `good_percent_then`), and for each setting `was`, `is` and `why`.
Without `again` it gives the newest there is. **Nothing is taken up by itself:** a person accepts it, or sets what they like better.

With `automatic` on the program looks by itself, at once and then every minute, and the next `apply` takes the suggestion up, as
"automatic" in the files. It can be switched off at any time.

**After a change, twice as many lost samples** (and at least one in a hundred more) over the next 10 s bring the old settings back as a
suggestion, with `back` true and a warning in `state`. Only a person accepts that one, and nothing automatic happens until they have, or have
asked to look `again`.

## `state`

| Name | What it is |
|---|---|
| `running` | "running"; "restarting", until the first sample after a restart; "stopped", until a person says `restart`. [Who says which, and what else is there then](faults.md#state-in-the-three-cases) |
| `reason`, `restarts` | Why it was last started again, empty if never; and how often since `xgaze-run` was started |
| `run`, `rate_hz`, `newest_pulse`, `newest_age_ms` | The newest sample's, its age since it was sent. Null before the first |
| `clock` | `trusted`; `error_us`, null if unknown; `arrival_time`: times are this PC's, at arrival; `cameras_apart`: samples whose two cameras disagreed |
| `eyes.left`, `eyes.right` | `camera`: "running", or why it stopped; `signal`: "precise" where at least half of the last 10 s were, else "coarse" or "none"; `precise_lost_percent`, `coarse_lost_percent`, `dropped_percent` of the last 10 s; `p1_percent`: how bright P1 is, of what it was in the first 10 s at this level of the lamp, null until those are over; `lost`: samples by reason, of the session, or since the start without one; `images`, all that came whole since the start; `images_late` and `images_incomplete`, of the session, or since the start without one: those that were in no sample, and those that came and were not whole, which are in neither of the other two counts, and at whose pulse that eye has "no image" |
| `pulses_without_sample` | Pulses for which neither eye had anything |
| `settings` | Their `number`, and each eye's values |
| `waiting`, `last_changes`, `automatic` | Above |
| `look` | `stage`: "none", "collecting", "thinking", "ready"; the newest `suggestion`'s id; `back` |
| `recording`, `last_recording` | Null, or `session`, `animal`, `recording`, `from`, `video`, `given_up`, `rows`, `could_not_write` (0 in a whole one), `trouble` |
| `open` | Null, or the session that keeps another from being opened: `session`, `animal`, and `recorded`, false while it is not recorded since a restart. Also while its files are being closed, with `recorded` true. [What the key itself says](#sessions-open-close-video) |
| `storage` | `free_gb` of the drive that video goes to, `hours_left` and `video_hours_left` (`full` and `condensed`), `measurements_hours_left`, `kept` (`video`, `patches`), `step`, `waiting_for_nas`: [the drives](#the-drives) |
| `lamp_w_m2` | Above |
| `warn` | `lamp_dim_band`: [the lamp's warning](#the-lamps-warning-warn) |
| `warnings` | What a person should know now, in words; empty when all is well |

A name may be added without a new version. A console ignores the ones it does not know.

## The pictures

A ZeroMQ `PUB`-kind socket at `facts`' `pictures.port`, on the address of `--pictures` (this machine alone if left out). Subscribe to
`left/small`, `right/small`, and, for the one eye a person has enlarged, `left/full` or `right/full`. Five a second of each. Two parts: the
topic, and a msgpack map:

| Name | What it is |
|---|---|
| `v` | 1 |
| `eye`, `pulse`, `age_ms` | Whose, which, and how old the image was when this left |
| `number` | Counts this eye's pictures. A number left out is a picture dropped on the way |
| `width`, `height`, `pixels` | One byte a pixel, row by row from the top left. As the camera saw it: not mirrored |
| `shrink` | A pixel here is the mean of so many by so many: 4, or 1 in a full one |
| `um_per_px` | Of the full image, at the eye |
| `fine_mark`, `coarse_mark` | 0 good; the others in `facts`' `marks` |
| `found` | What was found **in this very image**, in the full image's pixels: `pupil`, its `axes` (full widths) and `angle_rad`, `p1`, `p4`, `lids_mm`; `p1_dn`, `p4_dn`, `noise_dn`, `p4_snr`; `p4_width_um`, the smaller the sharper. Null where not found. **Found is not believed:** the marks say what is |

To draw a found point on a small picture: `(x + 0.5) / shrink` pixels from its left edge, and the same from its top. **A reader that stops
reading loses pictures**, and nobody waits for it.

## Changing it

A command or a value may be added without a new version. Taking one away, or another meaning for one, takes version 2 and golden pairs in a
new folder.
