# CBC commissioning checklist: evidence and open items

This section maps the **CBC Commissioning Checklist Agreement (Open Call 2.1)** onto the delivered
documentation, and records what is still outstanding.

Checklist items **1–3** (commissioning and operation, adaptability, demonstration) and **8**
(media) are commissioning *events* rather than documents and are handled separately; they are out
of scope here. This section covers items **4, 5, 6 and 7**.

> Everything marked **`[TO BE PROVIDED]`** does not exist yet in any form. Each such block lists
> the specific points that must be addressed, so the gap can be closed without re-deriving it.

**Status key** — **DELIVERED**: complete and handed over · **PARTIAL**: some evidence exists, named
below, but the item is not complete · **OPEN**: nothing delivered yet.

| # | Checklist item | Status | Where the evidence is |
|---|---|:-:|---|
| 4 | Operating documentation | **PARTIAL** | Operation, error handling and process flowchart delivered; transport and maintenance missing |
| 5 | Engineering documentation | **PARTIAL** | Control architecture delivered; CAD partial; electrical and circuit diagrams missing |
| 6 | Software handover | **PARTIAL** | Package roles and operation delivered; repository archive incomplete, Sunrise application undocumented |
| 7 | Safety and validation | **OPEN** | No risk assessment, no safety documents, no test report |

---

## 4. Operating documentation

*Checklist: "Instruction manual covering operation, transport, adaptation, error handling and
maintenance, plus the process flowchart."*

### 4.1 Operation — DELIVERED

Covered by the operator tutorial in this document: packages to install, repositories, build,
external files, one-time robot and network setup, the three-terminal run procedure and shutdown.
The two-flow variant (open loop and live fixture relocation) is in `TUTORIAL.md`.

### 4.2 Process flowchart — DELIVERED

The end-to-end flowchart and the runtime control chain are in the project overview section of this
document. The package-level dependency graph is in `DEPENDENCY_SCHEMATIC.md`.

### 4.3 Error handling — DELIVERED (in `TUTORIAL.md`)

`TUTORIAL.md` §7 holds the failure-mode catalogue: **55 documented entries**, grouped into rig
bringup and FRI, cameras and scan, the patcher, grippers, executor motion and cabinet protective
stops, force yielding, and environment/plan selection. Each entry carries the log text, the cause,
the operator action, a status (**OPEN / FIXED / FIXED\* / MITIG / DESIGN**) and the flow it applies
to.

**Note on scope:** the open-loop tutorial in this document is deliberately abridged and does *not*
repeat that catalogue. For error handling, `TUTORIAL.md` is the reference document and must be
delivered alongside it.

### 4.4 Transport and installation — OPEN

**`[TO BE PROVIDED]`** — nothing on transport or re-installation exists. The following must be
written:

- Cell mass, dimensions, centre of gravity, designated lifting points and lifting equipment.
- Packing and transport securing: arm transport positions, cabinet transport locks, gripper and
  camera removal or protection, fixture removal.
- Environmental limits in transit and storage (temperature, humidity, shock).
- Installation at the destination: floor flatness and loading, anchoring or levelling, required
  clearances and the working envelope.
- Supply connections: mains supply and protection, compressed air if used, network drops.
- Re-commissioning after transport: power-up order, arm mastering check, re-levelling, fixture
  re-mounting and its pose verification, hand-eye re-calibration if cameras are used, and a
  documented verification run with its acceptance criterion.
- Who is qualified to perform each step.

### 4.5 Adaptation to a new workpiece — PARTIAL

The mechanism exists and is described in the project overview: a new assembly is produced by
re-running the Fabrica planning pipeline on the new part CAD, which regenerates both the plan and
the fixture. In outline:

1. Place the part meshes in the Fabrica assets directory for the new assembly.
2. Run the six-stage pipeline (`planning/run_planning.sh EXP_NAME ASSEMBLY_NAME`), which writes a
   new plan directory containing `motion.pkl` and the generated fixture.
3. Export the printable fixture (`real_robot/prepare_fixture_printing.py`) and print it.
4. Export the nominal fixture pose
   (`planning.tools.export_fixture_nominal_pose`), mount the fixture, and run the plan.

**`[TO BE PROVIDED]`** — what is missing to make this an operator-usable procedure:

- A written, step-by-step adaptation procedure with the exact commands, expected runtimes per
  stage, and the hardware/compute required (the planning stages are not run on the cell PC).
- The configuration that must be changed per cell (`planning/robot/workcell.py`,
  `planning/robot/geometry.py`) and when.
- Acceptance criteria for a newly generated plan before it is run on hardware, and the offline
  checks available (IK review, FK validation).
- Known limits: which part geometries, sizes, weights and tolerances the planner and the PDZ
  gripper can handle.
- Re-validation required after adaptation, and who signs it off.

### 4.6 Maintenance — OPEN

**`[TO BE PROVIDED]`** — no maintenance documentation exists. The following must be written:

- Scheduled maintenance for the two LBR iiwa 7 arms and the Sunrise cabinets, following the KUKA
  manuals: mastering checks, brake tests, battery and lubricant intervals, cabinet filters.
- Servo gripper maintenance: jaw and drive inspection, re-calibration procedure and interval,
  expected wear parts, behaviour after a `servo protection` or `premature stall` fault.
- Serial and USB infrastructure: the two adapters are identified by stable `by-id` paths
  (`usb-1a86_…5B3D047592` left, `usb-1a86_…5B3D044069` right); **swapping the cables swaps the
  roles and the calibrations**, so the replacement procedure must state this explicitly.
- Fixture inspection and replacement criteria (wear, deformation, print quality), and when a
  fixture must be re-printed.
- Calibration intervals: fixture nominal pose, and hand-eye extrinsics if the camera flow is used.
  Note that `FLANGE_TO_FINGERTIP_M = 0.1505` has never been checked against CAD (`TUTORIAL.md` §7
  #25).
- Software maintenance: backup and restore of the Sunrise project, the ROS workspace and the conda
  environment; procedure and re-validation after any update.
- Inspection schedule, logbook format, and the spare-parts list with order references.

---

## 5. Engineering documentation

*Checklist: "Relevant technical drawings/CAD models, circuit diagrams, and electrical, control and
communication architectures are delivered."*

### 5.1 CAD models and technical drawings — PARTIAL

**Delivered as machine-readable geometry** (in the repositories listed in §6.1):

| Geometry | Where |
|---|---|
| LBR iiwa 7 kinematics and meshes | `lbr_description` fork (`lbr_description_pdz`) |
| Dual-arm cell assembly, both arms and mounts | `lbr_dual_arm_description` (`lbr_dual_arm.xacro`) |
| PDZ Slim gripper and D405 camera mount | `pdz_gripper_description` |
| Plumbers-block parts | `plumbers_block_description`, and the Fabrica assets directory |
| Generated fixture | `fixture_body.stl` in the plan directory |

**`[TO BE PROVIDED]`** — the drawings an integrator or an auditor would expect are missing:

- Cell layout / general-arrangement drawing: footprint, arm base positions and orientations, table
  and fixture location, working envelopes, operator position and clearances.
- Mechanical interface drawings: arm base plates and anchoring, gripper-to-flange adapter, camera
  bracket, fixture mounting interface and its locating features.
- Dimensioned part drawings for the plumbers-block parts, with tolerances.
- The source CAD (STEP or native) for all custom parts; only meshes and URDF are currently handed
  over, which are not dimensionally authoritative.
- A drawing or documented method defining how the fixture is located on the table — this is the
  same open point as the fixture placement method in the tutorial.

### 5.2 Electrical and circuit diagrams — OPEN

**`[TO BE PROVIDED]`** — no electrical documentation exists. The following must be delivered:

- Mains supply, distribution and protection for both cabinets and the cell PC.
- Emergency-stop circuit: the E-stop devices, their category, the safety relay or cabinet safety
  I/O wiring, and the resulting stop behaviour on both arms.
- Safety I/O: any interlocks, enabling devices, light curtains or guards, and their wiring to the
  Sunrise safety configuration.
- Gripper electrical: supply, servo drive wiring, the USB-to-serial adapters and their topology.
- Camera power and USB topology, if the camera flow is commissioned.
- Network hardware: switch, ports, cabling type.
- Earthing and bonding, and the terminal/I/O assignment list.

### 5.3 Control architecture — DELIVERED

The control chain is documented in the project overview (runtime diagram) and in
`DEPENDENCY_SCHEMATIC.md`:

```
plan executor  →  joint_trajectory_controller (one 14-joint goal per plan entry)
               →  lbr_ros2_control SystemInterface  →  lbr_fri_ros2 / FRI SDK
               →  UDP, 10 ms, POSITION command mode
               →  KUKA Sunrise cabinets running CARTESIAN_IMPEDANCE_CONTROL
```

The division of responsibility is the key point: **ROS streams position setpoints; the compliance
is the cabinet's Cartesian impedance controller.** The optional `--yield` layer adds a software
force-offset term at 100 Hz on insertion phases, driven by the FRI-estimated external force.

### 5.4 Communication architecture — PARTIAL

**Delivered** (also in the tutorial's network section):

| Link | Detail |
|---|---|
| Host ↔ left cabinet (`lbr_one`) | FRI over UDP, controller `192.170.10.2`, port `30200` |
| Host ↔ right cabinet (`lbr_two`) | FRI over UDP, controller `192.170.20.2`, port `30201` |
| FRI timing and mode | 10 ms send period, `POSITION` client command mode, `CARTESIAN_IMPEDANCE_CONTROL` |
| ROS 2 middleware | DDS via `rmw_fastrtps_cpp`, `ROS_DOMAIN_ID` from `DUAL_ROBOT_ROS_DOMAIN_ID` (default 0), `ROS_LOCALHOST_ONLY=0`; set by `setup_gripper_env.sh` |
| Host ↔ grippers | USB serial, `/dev/serial/by-id/usb-1a86_…`, namespaces `/left` and `/right` |

**`[TO BE PROVIDED]`**:

- A network diagram showing the host, both cabinets, the switch and any cameras, with the full IP
  plan including the host-side addresses and subnet masks.
- Any VLAN, firewall or routing configuration, and whether the cell network is isolated.
- Real-time provisions for the 10 ms FRI loop: CPU governor
  (`cpupower frequency-set -g performance` is already a documented mitigation), network interface
  dedication, and any kernel/latency tuning.
- Bandwidth and determinism budget, and the documented behaviour on packet loss or FRI timeout.
- Time synchronisation between the host and the cabinets, if required.

---

## 6. Software handover

*Checklist: "Teach-pendant/program instructions and a description of files, variables and functions
are delivered, together with the commented software package or repository. Simulation environment:
optional."*

### 6.1 Repository inventory — PARTIAL

The repositories, branches and their roles are listed in the tutorial (Repositories) and in
`DEPENDENCY_SCHEMATIC.md`. Those lists are complete and accurate as of 2026-12-15.

### 6.2 Code completeness — OPEN (blocking)

**This is the most significant open item in the whole checklist.** `ARCHIVE_GAPS.md` records nine
issues; the handover is **not reproducible on a clean machine** until they are closed. The ones
that block reproduction outright:

| Gap | Consequence |
|---|---|
| `Fabrica-pdz` branch `kuka-learning-port` was **never pushed** | The planner that generates every plan and fixture exists only on the rig PC |
| The plan directory (~142 MB) is **git-ignored** | `motion.pkl`, the fixture and the nominal pose — i.e. the demo itself — are not in any repository |
| `~/fixture-relocation-scan` is **not a git repository** | The ArUco scan used by flow B has no version control and no remote |
| `lbr_dual_arm` has ~25 uncommitted changes | Includes the executor sources and launch files actually used on the rig |
| `lbr_description`: uncommitted `lbr_system_interface.xacro` | Wires the estimated F/T sensor that `--yield` depends on |
| `lbr_fri_ros2_stack`: 5 unpushed commits, origin is upstream | No fork exists to push to |
| `pdz_gripper_description` etc. only inside the outer workspace repo | ~3,600 dirty paths; no standalone repository |
| `~/gripper`: 9 uncommitted files | Gripper defaults on the rig may differ from the published commit |

**`[TO BE PROVIDED]`** — in addition to closing those gaps:

- A top-level manifest (a `.repos` file for `vcs import`, or an equivalent README) pinning **every**
  repository to an exact commit SHA.
- The conda environment specification for the planner (`environment-kuka-pdz8.yml` and the bundled
  OMPL wheel).
- A verification record: `vcs import` → `rosdep install` → `colcon build` → smoke test, performed
  on a clean machine or container, with the result recorded.

### 6.3 Teach-pendant and Sunrise application — PARTIAL

**Delivered:** the required FRI/smartPad settings are tabulated in the tutorial (send period,
client command mode, control mode, and the stiffness/damping fields).

**`[TO BE PROVIDED]`** — the teach-pendant side of the handover is otherwise undocumented:

- The **name of the Sunrise application** to start, and the operating mode it runs in. Both are
  still unfilled in the tutorial's smartPad table.
- The Sunrise Java project itself: source, a project archive or backup, and where it is version
  controlled. Nothing in this handover contains it.
- The **safety configuration**: its content, its checksum, and the record of its acceptance.
  `TUTORIAL.md` §7 #21 notes that changing safety-configuration thresholds requires a new checksum
  and a new acceptance, so the current configuration must be captured as a document.
- Application-level limits set in the Java application (`setMaxPathDeviation`, `setMaxControlForce`,
  stiffness), with their values and rationale.
- Step-by-step smartPad instructions: start, stop, recover from a protective stop, re-enable after
  an E-stop, and how to restore the cabinet backup.
- The load data actually configured on each arm (gripper and camera mass), currently recorded only
  as "Pre-Calibrated".

### 6.4 Description of files, variables and functions — PARTIAL

**Delivered:** package-level roles for every package (`DEPENDENCY_SCHEMATIC.md`), the executor's
command-line interface and its defaults (tutorial), and the names and purposes of the configuration
files:

| Configuration file | Purpose |
|---|---|
| `config/plan_selection.yaml` | Named plans and their log directories |
| `config/fri_cartesian_impedance_yielding.yaml` | Yield layer: filter, singularity guard, DLS, force sign and staleness |
| `config/trajectory_timing.yaml` | Waypoint timing and the exact-spline acceleration limit |
| `dual_arm_controllers.yaml` | Controller manager and JTC configuration |
| `lbr_{one,two}_system_config.yaml` | FRI ports, client command mode, `estimated_ft_sensor` enable |

**`[TO BE PROVIDED]`**:

- A parameter reference for each YAML above: every key, its meaning, units, valid range, default
  and the effect of changing it. Only a subset is currently described in prose.
- A file-level description of the executor sources (`plan_executor_node.py`,
  `fri_cartesian_impedance_plan_executor_node.py`, `plumbers_block_kdl_parser.py`): what each
  contains and the main entry points.
- The structure of `motion.pkl`: its fields, units, frames, and how phases and gripper actions are
  encoded. This is the central data artifact and it is currently undocumented.
- Confirmation that the delivered sources are commented to the standard the checklist requires.

### 6.5 Simulation environment — OPEN (optional item)

A Gazebo path exists in the dependency tree (`plumbers_block_description`, `kuka_lbr_control` /
`cartesian_impedance_controller`) but is undocumented, is not used by either flow, and
`cartesian_impedance_controller` is noted as not compiling (`TUTORIAL.md` §7 #30). The checklist
marks simulation as optional; **state explicitly whether it is in scope**, and if so document how
to launch it.

---

## 7. Safety and validation

*Checklist: "Risk assessment and applicable safety documents are delivered. Test reports include
repeated runs and suitable performance/error measures."*

> This is the weakest area of the handover. Safety-relevant *behaviour* is documented, but no
> safety *documents* exist, and there is no validation report.

### 7.1 Risk assessment and safety documents — OPEN

**`[TO BE PROVIDED]`** — none of the following exists:

- A machinery risk assessment to **ISO 12100** covering the dual-arm cell: hazard identification,
  risk estimation, the protective measures applied and the residual risks.
- A decision and justification on whether the cell is **collaborative** (operator sharing the
  workspace) or safeguarded by separation. If collaborative, the **ISO/TS 15066** force and
  pressure assessment for the reachable contact cases. If safeguarded, the guarding concept and the
  interlock architecture.
- **ISO 10218-1/-2** conformity considerations for the robot and the integrated cell.
- Safety-function specification and validation: E-stop category and stop time, the safety-rated
  limits configured in the Sunrise safety configuration, and a record of their verification.
- The safety configuration checksum and its acceptance record (see §6.3).
- The CE marking file and Declaration of Conformity for the cell as integrated, or an explicit
  statement that the cell is a laboratory setup not placed on the market.
- Operator training and authorisation records, and the required PPE.
- A documented list of residual risks that must be communicated to the operator.

### 7.2 Safety-relevant behaviour that *is* documented — PARTIAL

For completeness, these control measures are described in the delivered documentation and should be
cited by, not substituted for, the risk assessment:

- The cabinet runs Cartesian impedance control, so the arms yield on contact rather than forcing a
  misaligned part.
- `CommandGuard` enforces per-joint position and velocity limits in `lbr_fri_ros2`; velocity
  blending at 30 % of v_max is built in, and the tutorial explicitly instructs operators **not** to
  raise the URDF limits.
- The executor aborts on a joint divergence above `--divergence-tol-deg` (default 10°) and on any
  failed goal (`--on-failure raise`), and the yield layer aborts on stream divergence above 10°.
- The operator is instructed to keep the E-stop within reach and to use the cabinet stop or E-stop,
  never the terminal, in case of unexpected motion or contact force.
- First runs are prescribed at `--time-scale 2.5`, arm-only, before grippers and yielding are added.

**Known safety-relevant open items**, which the risk assessment must address explicitly:

| Issue | Status in `TUTORIAL.md` |
|---|---|
| **No feedback watchdog:** after a cabinet protective stop the executor keeps playing the plan against frozen feedback; `--divergence-tol-deg` cannot fire | §7 #37 — **OPEN by decision** |
| **No grasp verification:** the executor does not check that a part was actually grasped and will continue with an empty gripper | §7 #14 — **OPEN** |
| **Abort drops the part:** on Ctrl-C or any exception the executor calls `stop` on both grippers, releasing a held part | §7 — DESIGN; the area under the carry path must be kept clear |
| **Patcher bounds disabled:** the documented 15 cm / 30° correction limit is disabled in code (`MAX_TRANSLATION_M = MAX_YAW_RAD = inf`), leaving the operator as the only check (flow B) | §7 #27 — **OPEN** |
| **No payload compensation:** tracking degrades while carrying a heavy part | §7 #38 — **OPEN** |

### 7.3 Test reports and performance measures — OPEN

**What exists:** a measurement study of the force/torque signal is delivered in `force data/`
(amplitude spectral density, Allan deviation, per-bag noise profile, with the extraction and
analysis scripts). Its finding is that all force data is the **FRI model-based estimate**, not a
physical F/T sensor, with small noise but a pose- and payload-dependent offset of 0.1–1 N, and
about 4–5 N on `fz` at rest. This characterises a *sensor*; it is not a validation of the cell.

**What the record actually shows:** the last logged real-robot runs are from **2026-09-15**, and
all three ended part-way through the plan — the cause was that no good plan existed for the
relocated fixture, not a one-off disturbance. No runs have been logged since. **There is therefore
no evidence of a repeated, successful execution of the use case.**

**`[TO BE PROVIDED]`** — a validation test report containing:

- A defined test procedure and pass/fail acceptance criteria agreed with S3C.
- **Repeated runs** of the full use case — a stated number of consecutive attempts under
  unchanged conditions — with the success rate reported.
- Per-run records: date, plan, executor flags and `--time-scale`, operator, outcome, and the
  failure mode where applicable.
- Performance measures: cycle time per run and per assembly step, and its spread.
- Error measures: insertion success rate per part, grasp success rate, number of protective stops,
  number of operator interventions, and positional/joint error statistics against the commanded
  trajectory.
- The conditions under which the result holds: fixture at nominal pose, time scale used, whether
  `--yield` was enabled.
- The raw logs or rosbags backing the report, archived with it.

---

## 8. Summary of open items

Ordered by what blocks acceptance first.

| Priority | Item | Checklist | Owner |
|---|---|:-:|---|
| 1 | Validation test report: repeated runs with performance and error measures | 7 | **`[TO BE PROVIDED]`** |
| 2 | Risk assessment and safety documents, incl. safety configuration record and CE/DoC decision | 7 | **`[TO BE PROVIDED]`** |
| 3 | Close the nine archive gaps so the software is reproducible; publish the plan directory and the Fabrica branch | 6 | **`[TO BE PROVIDED]`** |
| 4 | Sunrise application, safety configuration and smartPad procedures | 6 | **`[TO BE PROVIDED]`** |
| 5 | Electrical, E-stop and safety I/O diagrams | 5 | **`[TO BE PROVIDED]`** |
| 6 | Transport, installation and re-commissioning instructions | 4 | **`[TO BE PROVIDED]`** |
| 7 | Maintenance schedule, calibration intervals and spare parts | 4 | **`[TO BE PROVIDED]`** |
| 8 | Cell layout and mechanical interface drawings; source CAD for custom parts | 5 | **`[TO BE PROVIDED]`** |
| 9 | Written adaptation procedure for a new workpiece, with acceptance criteria | 4 | **`[TO BE PROVIDED]`** |
| 10 | Parameter reference for the configuration files and the `motion.pkl` format | 6 | **`[TO BE PROVIDED]`** |
| 11 | Network diagram, IP plan and real-time provisions | 5 | **`[TO BE PROVIDED]`** |
| 12 | Decide whether the simulation environment is in scope | 6 | **`[TO BE PROVIDED]`** |
