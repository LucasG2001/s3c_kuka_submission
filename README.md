# s3c_kuka_submission

Submission documents for the KUKA dual-arm cell: two KUKA LBR iiwa 7 arms over FRI, with KUKA cabinet Cartesian impedance, running the plumbers-block plan `plumbers_block_new_3`.

| File | Contents |
|---|---|
| [`PROJECT_OVERVIEW.md`](PROJECT_OVERVIEW.md) | **Start here.** What the project does and its scope: CAD-only input, the six offline Fabrica planning stages, automatic fixture generation, and how the plan becomes compliant motion on the arms |
| [`TUTORIAL.md`](TUTORIAL.md) / [`TUTORIAL.pdf`](TUTORIAL.pdf) | Operator tutorial: software packages, GitHub links, which code each flow needs, bringup commands for the open-loop and live-fixture-relocation flows, failure modes |
| [`TUTORIAL_OPEN_LOOP.md`](TUTORIAL_OPEN_LOOP.md) / [`TUTORIAL_OPEN_LOOP.pdf`](TUTORIAL_OPEN_LOOP.pdf) | Open-loop plan only (flow A): which packages are needed (no vision drivers; `realsense2_description` URDF only), bringup, failure modes, and what exists only on the rig PC |
| [`COMMISSIONING.md`](COMMISSIONING.md) | CBC Commissioning Checklist (Open Call 2.1) items 4–7 mapped onto the delivered documentation, with every open item listed and marked |
| [`HANDOFF.md`](HANDOFF.md) | Handoff summary of the real-rig run |
| [`DEPENDENCY_SCHEMATIC.md`](DEPENDENCY_SCHEMATIC.md) | Dependency graph and the role of every package and repo |
| [`ARCHIVE_GAPS.md`](ARCHIVE_GAPS.md) | What remains to be pushed or cleaned up before the code archive is complete |
| [`force data/`](force%20data/FORCE_DATA.md) | Noise profile of the FRI-estimated force/torque recorded in the rig rosbags (plots, tables, scripts) |

`TUTORIAL_OPEN_LOOP_editable.docx` is the master and is edited in Word. After editing it, run `python3 docx_to_md.py` to regenerate `PROJECT_OVERVIEW.md`, `TUTORIAL_OPEN_LOOP.md` and `COMMISSIONING.md` from it, then `python3 make_pdf.py` to rebuild `TUTORIAL_OPEN_LOOP.pdf` from those (needs Chrome). The diagrams are Graphviz sources in `figures/src/` (`dot -Tpng -Gdpi=220 figures/src/<name>.dot -o figures/<name>.png`).
