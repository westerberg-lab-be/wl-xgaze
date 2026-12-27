# Licenses

Two licenses, the PI's choice (2026-12-19).

| What | License | Text |
|---|---|---|
| The boards' design files: everything under `hardware/` except code, that is KiCad schematics, boards, symbols, footprints and 3D bodies made here, the fabrication outputs, parts lists, pictures and 3D models | CERN Open Hardware Licence Version 2, Permissive (SPDX `CERN-OHL-P-2.0`) | `LICENSE-HARDWARE` |
| Everything else: the tracker, the firmware (`firmware/`), tools, tests, the programs that make the boards' files (`hardware/gen/`), and the documentation | Apache License 2.0 (SPDX `Apache-2.0`) | `LICENSE` |

A file that says otherwise in its own header follows its header. A file copied from another project keeps that project's license, named where the
copy is declared (`wl.yaml`, `tools:`) and in `docs/dependencies.md`.

The pictures and 3D models of a board hold KiCad's own 3D bodies of common parts. KiCad's library license (CC-BY-SA 4.0) sets a design made with its libraries,
and the files made from that design, free of its terms. No maker's own 3D file is in this repository.

`LICENSE-HARDWARE` is the license text as published by SPDX's license-list-data (`text/CERN-OHL-P-2.0.txt`), unmodified; it was copied from wl-xmultitap on 2026-12-27.
