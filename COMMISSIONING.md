# CBC commissioning checklist

This section maps the **CBC Commissioning Checklist Agreement (Open Call 2.1)** onto the delivered documentation, and records what is still outstanding.

Checklist items **1–3** (commissioning and operation, adaptability, demonstration) and **8** (media) are commissioning *events* rather than documents and are handled separately; they are out of scope here. This section covers items **4, 5, 6 and 7**.

**Status key** — **DELIVERED**: complete and handed over · **PARTIAL**: some evidence exists, named below, but the item is not complete · **OPEN**: nothing delivered yet.

| # | Checklist item | Status | Where the evidence is |
|---|---|---|---|
| 4 | Operating documentation | **PARTIAL** | Operation, error handling and process flowchart delivered; transport and maintenance missing |
| 5 | Engineering documentation | **PARTIAL** | Control architecture delivered; CAD partial; electrical and circuit diagrams missing |
| 6 | Software handover | **PARTIAL** | Package roles and operation delivered; repository archive incomplete, Sunrise application undocumented |
| 7 | Safety and validation | **OPEN** | No risk assessment, no safety documents, no test report |

## 4. Operating documentation

*Checklist: "Instruction manual covering operation, transport, adaptation, error handling and maintenance, plus the process flowchart."*

### 4.1 Operation — DELIVERED

Covered by the operator tutorial in this document: packages to install, repositories, build, external files, one-time robot and network setup, the three-terminal run procedure and shutdown. The two-flow variant (open loop and live fixture relocation) is in `TUTORIAL.md`.

### 4.2 Process flowchart — DELIVERED

The end-to-end flowchart and the runtime control chain are in the project overview section of this document. The package-level dependency graph is in `DEPENDENCY_SCHEMATIC.md`.

### 4.3 Error handling — DELIVERED

`TUTORIAL.md` §7 holds the failure-mode catalogue: **55 documented entries**, grouped into rig bringup and FRI, cameras and scan, the patcher, grippers, executor motion and cabinet protective stops, force yielding, and environment/plan selection. Each entry carries the log text, the cause, the operator action, a status (**OPEN / FIXED / FIXED\* / MITIG / DESIGN**) and the flow it applies to.

**Known problems in the open-loop demo.** The tables below list every known problem that applies to the open-loop demo (flow A). Problems that concern only the cameras, the fixture-relocation scan or the plan patcher (flow B) are left out. The numbers refer to the full entries in TUTORIAL.md §7; entries marked *new* were found while preparing this document and are not yet in that catalogue. Status: OPEN = not fixed · FIXED = fixed and seen working on the rig · MITIG = operating workaround only · DESIGN = intended behaviour.

**Bring-up and FRI**

| **#** | **Symptom** | **Cause, and what to do** | **Status** |
|---|---|---|---|
| 2 | Protective stop on the first goal, or `controller desired is X deg from measured at startup; refusing this stale anchor` | The trajectory controller still holds a setpoint from an earlier run, or the arm was moved by hand. Cycle the controller (inactive, then active) before **every** run (tutorial §6.4). | FIXED (guard); manual step |
| 3 | Lurch or Level-1 stop on the very first move | The first goal bridges up to 20–27° on A2 from standstill. Jog both arms close to the plan's start pose on the smartPad, then cycle the controller. | MITIG |
| 4 | `joint_trajectory_controller action server not available after 20s`, or `goal rejected` | Bring-up not running, controller not active, or wrong `--robot-name`. Check `ros2 control list_controllers -c /lbr_dual_arm/controller_manager`. | MITIG |
| 5 | `ros2_control_node` dies with `Invalid command.` / `Velocity not in limits for joint …` | A commanded step was faster than the URDF limit (`CommandGuard`). The 30 % velocity limiting is built in. Do not raise the URDF limits; restart the bring-up. | FIXED (known causes) |
| 1 | One arm drops out of `COMMANDING_ACTIVE` during bring-up | Cause not confirmed; the main suspect is the wrist-camera USB starving the FRI thread. Do not start the cameras for this demo. Run `sudo cpupower frequency-set -g performance` and restart the bring-up. | OPEN |
| 55 | `hardware.launch.py` fails on a new machine with a path under `/home/pdzuser/Masterthesis-vision` | Hard-coded path for `camera_scene_publisher`, which this demo does not need. Clone that repository to the path, or remove the action from the launch file. | OPEN |
| new | The plan runs, but parts are missed or collide at pickup | The fixture is not where the plan assumes; in open loop nothing measures it. Screw it down at the marked pose and re-check after any bump. If it has moved, re-plan (§3.1) or use flow B. | DESIGN |

**Grippers**

| **#** | **Symptom** | **Cause, and what to do** | **Status** |
|---|---|---|---|
| 11 | Executor exits at start: `/{left,right}/gripper_controller/<svc> not available` | Gripper launch not running, or this shell lacks the gripper DDS settings. Source `setup_gripper_env.sh` in every terminal and start `dual_grippers.launch.py`. | MITIG |
| 12 | `Device or resource busy: /dev/serial/by-id/usb-1a86_…` | Two gripper nodes are using one adapter. Run only one gripper launch; check with `ros2 node list`. | MITIG |
| 13 | `run ~/calibrate first` / `did not settle within 30s` | The node restarted without a multi-turn zero. The executor only opens the grippers at start-up; it does not calibrate them. Call `~/calibrate` on that gripper by hand (`ros2 service call /left/gripper_controller/calibrate std_srvs/srv/Trigger`), and pass `*_initial_endpoint:=open` only if the gripper really is open. | MITIG |
| 14 | A grasp ends in `stopped` instead of `holding` | Missed part or gripper fault. **The executor does not check grasps** and carries on with an empty gripper. Watch every grasp and stop the robot if one is missed. | OPEN |
| 15 | The holder's re-grip drags the assembly; a part is nudged when the jaws widen before a grasp | A problem in the plan: the holder's `open` only cracks the jaws by a few mm. Needs a fix in the planner. | OPEN |
| 16 | `servo communication error`, `servo protection`, `serial reconnect n/N`, `premature stall` | USB-serial problem or overload. Retries are built in. Check the adapters (left `…5B3D047592`, right `…5B3D044069`): swapping the cables swaps the roles and the calibrations. | MITIG |
| 17 | A part falls when the run is aborted | Ctrl-C or any error calls `~/stop` on both grippers. Intended behaviour: keep the area under the carry path clear. | DESIGN |
| new | Every run that completes the plan ends with `run aborted (RuntimeError)`. The left gripper logs `closing: premature stall … closing failed: unconfirmed stall`. | One of the last two plan steps, a gripper's park close (`~/close`), stalls before the closed end stop, the service reports failure, and the executor aborts. This comes after all assembly motion, so the part is not affected. Seen in all 27 complete runs of 15 and 28 September (left gripper 25 times, right twice); the cause is not yet found. Until it is fixed, a run that ends here counts as complete. | OPEN |

**Executor motion and cabinet protective stops**

| **#** | **Symptom** | **Cause, and what to do** | **Status** |
|---|---|---|---|
| 36 | Level-1 stop where one goal hands over to the next, especially on the carry after a grasp | Starting a goal from the measured pose made the setpoint jump. Keep `--seam-anchor commanded` (the default); the log then shows `no seam step`. | FIXED |
| 37 | After a cabinet stop the executor keeps going; the next entry logs `arm is 43 deg from the last commanded config` | No watchdog on the feedback, removed by decision. The 10° check cannot fire while the feedback is frozen. **Press Ctrl-C at once**, re-enable on the smartPad, cycle the controller and restart the plan from the beginning. | OPEN (by decision) |
| 38 | Tracking lags or stops while a heavy part is carried | The payload deflects the impedance spring, and there is no payload compensation. Use `--time-scale` 1.5–2.5. A real fix needs per-part load data or a torque or wrench command mode. | OPEN |
| 39 | `spline acceleration limiting did not converge; trajectory not sent` | The acceleration limiter rejected a plan segment; inspect that segment in Fabrica. Warnings that segments were stretched are normal. | FIXED (limiter) |
| 40 | `trajectory execution failed (error_code=-4)`, or a goal missed by more than 10° | Arm blocked, a collision, or a cabinet stop. The plan stops (`--on-failure raise`). Find the cause before you run it again. | DESIGN |
| 41 | `goal tolerance not met (impedance control, expected) -- continuing` | The arm is compliant. Harmless while the miss is under `--divergence-tol-deg`. | DESIGN |
| 42 | Any cabinet protective stop | Read the smartPad log for the monitoring function and axis. Application limits (`setMaxPathDeviation`, `setMaxControlForce`, stiffness) are changed in the Java application. Safety-configuration thresholds need a new checksum and a new acceptance. | — |

**Force yielding (`--yield`)**

| **#** | **Symptom** | **Cause, and what to do** | **Status** |
|---|---|---|---|
| new | `--yield` is accepted, but no phase ever yields | Yielding acts only on phases whose description contains `insert`. This plan names its insertions `assembly`. The logs of the 22 runs on 28 September, all with `--yield`, confirm it: every insertion ran as a normal goal. Add `--yield-token assembly`; that combination has not yet been run on the rig (see #49). | OPEN |
| new | Yielding is softer than documented (750 N/m, 3 N instead of 1,000 N/m, 4 N) | The installed `fri_cartesian_impedance_yielding.yaml` is loaded automatically and overrides the code defaults. Check the `YIELD:` line printed at start, or pass `--yield-stiffness` and `--yield-force-threshold`. | MITIG |
| 43 | `ImportError: --yield requires PyKDL and kdl_parser_py` | The executor now falls back to its bundled URDF parser; `python3-pykdl` is still required. | FIXED |
| 44 | `robot_description not received within N s`, or `KDL chain … has N joints; expected 7` | Bring-up not running, or wrong chain names. Check the bring-up, and the `kinematics.chains` entry in the yield YAML. | MITIG |
| 45 | `external force stale/missing … yield request forced to zero` | The estimated force is not published. It depends on the **uncommitted** change to `lbr_system_interface.xacro` (§6.2). The arm then runs without yielding, which is safe. | MITIG |
| 46 | The arm gives way in the wrong direction | Force sign convention. Flip `force_sign` in the YAML. | MITIG |
| 47 | `yielding suppressed: Jacobian sigma_min=… < guard` | Near a singularity; the offset fades out smoothly. Expected. | DESIGN |
| 48 | `RuntimeError: yielding stream divergence … > 10 deg` | Contact or jam during an insertion. Stops by design; check the insertion. | DESIGN |
| 49 | Little experience with `--yield` on the rig | The runs of 28 September used `--yield`, but because of the token mismatch it never acted, so yielding is still untested on the rig. First run arm-only at `--time-scale 2.5` with a small `--yield-max-offset-mm`. | OPEN |

**Choosing the plan, environment and build**

| **#** | **Symptom** | **Cause, and what to do** | **Status** |
|---|---|---|---|
| 50 | The executor runs `plumbers_block_old` | `active_plan` in `plan_selection.yaml` is still `plumbers_block_old`. Pass the plan directory as an argument, or `--plan plumbers_block_new`, and check the `PLAN =` banner. | MITIG |
| 51 | `plan:=…` given to `ros2 run` is rejected | That is launch-file syntax; use `--plan`. | DESIGN |
| 52 | `--yield` fails, or Python modules are missing | A conda environment shadows the ROS Python. Do not activate conda in the demo terminals. | MITIG |
| 53 | `OSError: Read-only file system: ~/.ros/log/…` | Sandboxed or read-only shell. Use a normal terminal, or set `ROS_LOG_DIR`. | MITIG |
| 54 | `cartesian_impedance_controller` does not compile | Work in progress in `kuka_lbr_control`, not used by this demo. Build with `--packages-skip cartesian_impedance_controller`. | OPEN |

### 4.4 Transport and installation — OPEN

**`[TO BE PROVIDED]`** — nothing on transport or re-installation exists. The following must be written:

- Cell mass, dimensions, centre of gravity, designated lifting points and lifting equipment.
- Packing and transport securing: arm transport positions, cabinet transport locks, gripper and camera removal or protection, fixture removal.
- Environmental limits in transit and storage (temperature, humidity, shock).
- Installation at the destination: floor flatness and loading, anchoring or levelling, required clearances and the working envelope.
- Supply connections: mains supply and protection, compressed air if used, network drops.
- Re-commissioning after transport: power-up order, arm mastering check, re-levelling, fixture re-mounting and its pose verification, hand-eye re-calibration if cameras are used, and a documented verification run with its acceptance criterion.
- Who is qualified to perform each step.

### 4.5 Adaptation to a new workpiece — PARTIAL

The mechanism exists and is described in the project overview: a new assembly is produced by re-running the Fabrica planning pipeline on the new part CAD, which regenerates both the plan and the fixture. In outline:

1. Place the part meshes in the Fabrica assets directory for the new assembly.
2. Run the six-stage pipeline (`planning/run_planning.sh EXP_NAME ASSEMBLY_NAME`), which writes a new plan directory containing `motion.pkl` and the generated fixture.
3. Export the printable fixture (`real_robot/prepare_fixture_printing.py`) and print it.
4. Export the nominal fixture pose (`planning.tools.export_fixture_nominal_pose`), mount the fixture, and run the plan.

**`[TO BE PROVIDED]`** — what is missing to make this an operator-usable procedure:

- A written, step-by-step adaptation procedure with the exact commands, expected runtimes per stage, and the hardware/compute required (the planning stages are not run on the cell PC).
- The configuration that must be changed per cell (`planning/robot/workcell.py`, `planning/robot/geometry.py`) and when.
- Acceptance criteria for a newly generated plan before it is run on hardware, and the offline checks available (IK review, FK validation).
- Known limits: which part geometries, sizes, weights and tolerances the planner and the PDZ gripper can handle.
- Re-validation required after adaptation, and who signs it off.

### 4.6 Maintenance — OPEN

**`[TO BE PROVIDED]`** — no maintenance documentation exists. The following must be written:

- Scheduled maintenance for the two LBR iiwa 7 arms and the Sunrise cabinets, following the KUKA manuals: mastering checks, brake tests, battery and lubricant intervals, cabinet filters.
- Servo gripper maintenance: jaw and drive inspection, re-calibration procedure and interval, expected wear parts, behaviour after a `servo protection` or `premature stall` fault.
- Serial and USB infrastructure: the two adapters are identified by stable `by-id` paths (`usb-1a86_…5B3D047592` left, `usb-1a86_…5B3D044069` right); **swapping the cables swaps the roles and the calibrations**, so the replacement procedure must state this explicitly.
- Fixture inspection and replacement criteria (wear, deformation, print quality), and when a fixture must be re-printed.
- Calibration intervals: fixture nominal pose, and hand-eye extrinsics if the camera flow is used. Note that `FLANGE_TO_FINGERTIP_M = 0.1505` has never been checked against CAD (`TUTORIAL.md` §7 #25).
- Software maintenance: backup and restore of the Sunrise project, the ROS workspace and the conda environment; procedure and re-validation after any update.
- Inspection schedule, logbook format, and the spare-parts list with order references.

## 5. Engineering documentation

*Checklist: "Relevant technical drawings/CAD models, circuit diagrams, and electrical, control and communication architectures are delivered."*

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

- Cell layout / general-arrangement drawing: footprint, arm base positions and orientations, table and fixture location, working envelopes, operator position and clearances.
- Mechanical interface drawings: arm base plates and anchoring, gripper-to-flange adapter, camera bracket, fixture mounting interface and its locating features.
- Dimensioned part drawings for the plumbers-block parts, with tolerances.
- The source CAD (STEP or native) for all custom parts; only meshes and URDF are currently handed over, which are not dimensionally authoritative.
- A drawing or documented method defining how the fixture is located on the table — this is the same open point as the fixture placement method in the tutorial.

### 5.2 Electrical and circuit diagrams — OPEN

**`[TO BE PROVIDED]`** — no electrical documentation exists. The following must be delivered:

- Mains supply, distribution and protection for both cabinets and the cell PC.
- Emergency-stop circuit: the E-stop devices, their category, the safety relay or cabinet safety I/O wiring, and the resulting stop behaviour on both arms.
- Safety I/O: any interlocks, enabling devices, light curtains or guards, and their wiring to the Sunrise safety configuration.
- Gripper electrical: supply, servo drive wiring, the USB-to-serial adapters and their topology.
- Camera power and USB topology, if the camera flow is commissioned.
- Network hardware: switch, ports, cabling type.
- Earthing and bonding, and the terminal/I/O assignment list.

### 5.3 Control architecture — DELIVERED

The control chain is documented in the project overview (runtime diagram) and in `DEPENDENCY_SCHEMATIC.md`:

```
plan executor  →  joint_trajectory_controller (one 14-joint goal per plan entry)
               →  lbr_ros2_control SystemInterface  →  lbr_fri_ros2 / FRI SDK
               →  UDP, 10 ms, POSITION command mode
               →  KUKA Sunrise cabinets running CARTESIAN_IMPEDANCE_CONTROL
```

The division of responsibility is the key point: **ROS streams position setpoints; the compliance is the cabinet's Cartesian impedance controller.** The optional `--yield` layer adds a software force-offset term at 100 Hz on insertion phases, driven by the FRI-estimated external force.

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

- A network diagram showing the host, both cabinets, the switch and any cameras, with the full IP plan including the host-side addresses and subnet masks.
- Any VLAN, firewall or routing configuration, and whether the cell network is isolated.
- Real-time provisions for the 10 ms FRI loop: CPU governor (`cpupower frequency-set -g performance` is already a documented mitigation), network interface dedication, and any kernel/latency tuning.
- Bandwidth and determinism budget, and the documented behaviour on packet loss or FRI timeout.
- Time synchronisation between the host and the cabinets, if required.

## 6. Software handover

*Checklist: "Teach-pendant/program instructions and a description of files, variables and functions are delivered, together with the commented software package or repository. Simulation environment: optional."*

### 6.1 Repository inventory — PARTIAL

The repositories, branches and their roles are listed in the tutorial (Repositories) and in `DEPENDENCY_SCHEMATIC.md`. Those lists are complete and accurate as of 2026-12-15.

### 6.2 Code completeness — OPEN (blocking)

**This is the most significant open item in the whole checklist.** `ARCHIVE_GAPS.md` records nine issues; the handover is **not reproducible on a clean machine** until they are closed. The ones that block reproduction outright:

| Gap | Consequence |
|---|---|
| **Fabrica-pdz branch `kuka-learning-port` was never pushed** (closed) | Pushed on 2026-12-17 (`JulienCasalini/Fabrica-pdz`, head `54d6e7a`). The planner that generated the demo plan and fixture is now public. |
| **The plan directory was git-ignored** (closed) | Committed in `54d6e7a` on `kuka-learning-port`: `motion.pkl`, the other planner outputs, the fixture print set and `nominal_world_pose.json` (`traj.npy`, backups and scan data excluded). |
| `~/fixture-relocation-scan` is not a git repository | The ArUco scan used by flow B has no version control and no remote |
| `lbr_dual_arm` has ~25 uncommitted changes | Includes the executor sources and launch files actually used on the rig |
| `lbr_description`: uncommitted `lbr_system_interface.xacro` | Wires the estimated F/T sensor that `--yield` depends on |
| `lbr_fri_ros2_stack`: 5 unpushed commits, origin is upstream | No fork exists to push to |
| `pdz_gripper_description` etc. only inside the outer workspace repo | ~3,600 dirty paths; no standalone repository |
| `~/gripper`: 9 uncommitted files | Gripper defaults on the rig may differ from the published commit |

**`[TO BE PROVIDED]`** — in addition to closing those gaps:

- A top-level manifest (a `.repos` file for `vcs import`, or an equivalent README) pinning **every** repository to an exact commit SHA.
- The conda environment specification for the planner (`environment-kuka-pdz8.yml` and the bundled OMPL wheel).
- A verification record: `vcs import` → `rosdep install` → `colcon build` → smoke test, performed on a clean machine or container, with the result recorded.

### 6.3 Teach-pendant and Sunrise application — PARTIAL

**Delivered:** the required FRI/smartPad settings are tabulated in the tutorial (send period, client command mode, control mode, and the stiffness/damping fields).

**`[TO BE PROVIDED]`** — the teach-pendant side of the handover is otherwise undocumented:

- The **name of the Sunrise application** to start, and the operating mode it runs in. Both are still unfilled in the tutorial's smartPad table.
- The Sunrise Java project itself: source, a project archive or backup, and where it is version controlled. Nothing in this handover contains it.
- The **safety configuration**: its content, its checksum, and the record of its acceptance. `TUTORIAL.md` §7 #21 notes that changing safety-configuration thresholds requires a new checksum and a new acceptance, so the current configuration must be captured as a document.
- Application-level limits set in the Java application (`setMaxPathDeviation`, `setMaxControlForce`, stiffness), with their values and rationale.
- Step-by-step smartPad instructions: start, stop, recover from a protective stop, re-enable after an E-stop, and how to restore the cabinet backup.
- The load data actually configured on each arm (gripper and camera mass), currently recorded only as "Pre-Calibrated".

### 6.4 Description of files, variables and functions — DELIVERED

**Delivered:** package-level roles for every package (`DEPENDENCY_SCHEMATIC.md`), the executor's command-line interface and its defaults (tutorial), and the names and purposes of the configuration files:

| Configuration file | Purpose |
|---|---|
| `config/plan_selection.yaml` | Named plans and their log directories |
| `config/fri_cartesian_impedance_yielding.yaml` | Yield layer: filter, singularity guard, DLS, force sign and staleness |
| `config/trajectory_timing.yaml` | Waypoint timing and the exact-spline acceleration limit |
| `dual_arm_controllers.yaml` | Controller manager and JTC configuration |
| `lbr_{one,two}_system_config.yaml` | FRI ports, client command mode, `estimated_ft_sensor` enable |

The rest of this section is the file, function and parameter reference, written from the sources on the rig PC as of 2026-12-17.

**Where the files are (rig PC)**

| **Path** | **Repository / branch** | **What is there** |
|---|---|---|
| `~/franka_ros2_ws/src/lbr_fri_ros2_stack/lbr_demos/lbr_dual_arm/` | `LucasG2001/lbr_dual_arm_pdz`, `main` | `lbr_dual_arm_bringup` (`hardware.launch.py`), `lbr_dual_arm_description` (cell xacro, `ros2_control/*.yaml`), `lbr_dual_arm_moveit_config`, and `lbr_dual_arm_pdz_bringup` (executors, `config/`, `docs/`, `handoff_docs/`) |
| `~/franka_ros2_ws/src/lbr_fri_ros2_stack/lbr_description/` | `LucasG2001/lbr_description_pdz` | iiwa 7 URDF, the FRI hardware plugin and the estimated F/T sensor wiring (`lbr_system_interface.xacro`) |
| `~/franka_ros2_ws/src/lbr_fri_ros2_stack/` (`lbr_fri_ros2`, `lbr_ros2_control`) | `lbr-stack/lbr_fri_ros2_stack`, `humble` (+5 local commits) | The FRI client, `CommandGuard` and the `ros2_control` hardware interface |
| `~/franka_ros2_ws/src/pdz_gripper_description/` | outer workspace repository | PDZ gripper and D405 mount meshes and URDF |
| `~/gripper/ros2/servo_gripper/` | `chriswe12/gripper`, `new_gripper` | `open_close_node`, `dual_grippers.launch.py`, `setup_gripper_env.sh` |
| `~/Fabrica-pdz/` | `JulienCasalini/Fabrica-pdz`, `kuka-learning-port` | `planning/` (stages, `run_planning.sh`, `validate_assembly_motion.py`, `tools/`), `real_robot/`, `rendering/`, `assets/fabrica/<assembly>/`, `logs/` |

**Executor sources** (`lbr_dual_arm_pdz_bringup/lbr_dual_arm_pdz_bringup/`)

| **File** | **Lines** | **Contents** | **Main entry points** |
|---|---|---|---|
| `fri_cartesian_impedance_plan_executor_node.py` | 1,085 | The demo executor. `FriCartesianImpedancePlanExecutor` uses the combined FRI controller and accepts goal-tolerance misses. `CartesianImpedanceYieldMixin` adds force yielding. `YieldConfig` and `load_yield_config()` handle the yield settings. | `main()`, `_build_parser()`, `_send_arm_path()`, `_send_yielding_arm_path()`, `_local_yield_ik()` |
| `plan_executor_node.py` | 1,371 | Base class `PlanExecutor`, shared by all executors: loads `motion.pkl`, re-times waypoints, sends goals and handles results, and drives the grippers (sim or servo backend). Its module docstring documents the design. | `run()`, `_send_arm_path()`, `_timed_waypoints()`, `_run_goal()`, `_send_gripper_command_servo()`, `_release_grippers()` |
| `quintic_trajectory.py` | 104 | Quintic Hermite segments and their exact peak acceleration, with no ROS dependency. | `quintic_coefficients()`, `quintic_peak_acceleration()`, `limit_quintic_acceleration()` |
| `trajectory_timing_config.py` | 59 | Loads and validates `config/trajectory_timing.yaml`. | `load_trajectory_timing_config()` |
| `plan_selection.py` | 225 | Decides which plan directory to replay. | `resolve()`, `print_plans()`, `load_config()` |
| `plumbers_block_kdl_parser.py` | 99 | Minimal URDF-to-PyKDL parser, used when `kdl_parser_py` is not installed. | `tree_from_string()` |
| `plot_nominal_plan.py`, `plot_commanded_plan.py` | 233, 415 | Plot a `motion.pkl`, or the commands recorded during a run. | `main()` (console scripts) |
| `hardware_plan_executor_node.py`, `variable_impedance_plan_executor_node.py`, `fri_cartesian_impedance_plumbers_block_rl_executor_node.py`, `mujoco_plan_executor.py` | — | Other executors (position control, the project's own effort impedance, an RL residual, MuJoCo). Not used by the open-loop demo. | — |

**Constants in `plan_executor_node.py`**

| **Name** | **Value** | **Meaning** |
|---|---|---|
| `FPS` | 30 | Nominal waypoint rate of a `motion.pkl` path |
| `ROLE_TO_ARM` / `ROLE_TO_GRIPPER_NS` | hold → `lbr_one`, `/left`; move → `lbr_two`, `/right` | Maps plan roles to arms and grippers. If the grippers are physically swapped, swap the mapping here, not in the plan. |
| `JOINT_MAX_VELOCITY_RAD_S` | 1.71, 1.71, 1.75, 2.27, 2.44, 3.14, 3.14 rad/s | Per-joint limits (A1–A7) used for re-timing |
| `BLEND_VELOCITY_SAFETY_FACTOR` | 0.30 (from YAML) | Fraction of those limits a re-timed segment may use |
| `REANCHOR_MAX_DRIFT_RAD` | 5° | Largest drift at which a goal still starts from the held setpoint |
| `DIVERGENCE_TOL_RAD_DEFAULT` | 10° | Default `--divergence-tol-deg` |
| `GRIPPER_MOTION_TIMEOUT_S` / `GRIPPER_CLOSE_SETTLE_S` / `GRIPPER_POSITION_NOOP_GRACE_S` | 30 s / 2 s / 1.5 s | Gripper move timeout, settle time after a grasp, and how long a command that needs no motion waits before it counts as done |
| `GRIPPER_FULL_OPEN_RATIO` | 0.98 | At or above this opening, `~/open` is used instead of a position command |

**Format of `motion.pkl`.** The file is a Python pickle written by Fabrica's `run_motion_plan.py`. Load it only from a trusted source, because unpickling can run code. It holds a list of entries that the executor runs strictly in order. Each entry is a 5-element list `[motion_type, body_type, value, active_part, description]`:

| **Field** | **Type and values** | **Meaning** |
|---|---|---|
| `motion_type` | `'hold'` or `'move'` | The role. `hold` is the left arm `lbr_one` with the `/left` gripper; `move` is the right arm `lbr_two` with the `/right` gripper. |
| `body_type` | `'arm'` or `'gripper'` | Whether `value` is a joint path or a gripper opening |
| `value` (arm) | N × 7 list of joint angles in rad, joints A1…A7 | Joint path of the moving arm, nominally 1/30 s per row. Joint space only, so no frames are involved. `init` entries have N = 1. |
| `value` (gripper) | float `open_ratio`, 0 = closed … 1 = fully open | The servo command sent is 1 − `open_ratio`. 0.5 is the `init` value. |
| `active_part` | part id string (`'0'`…`'4'`) or `None` | The part being carried during this entry |
| `description` | arm: `init`, `switch`, `transport`, `assembly`; gripper: `init`, `open`, `close` | `init` is the start pose. `switch` is a free move to a (re-)grasp. `transport` is a carry (with `active_part` set) or a free move away. `assembly` is the insertion. The gripper routing and the `--yield` token both use this field. |

The other files in the plan directory: `commands.pkl` (the goal configuration of each step, used by the Fabrica tools and the press-down patch), `grasps.pkl` (grasp and IK metadata), `precedence.pkl`, `contact.pkl` and `tree_opt.pkl` (the planning graphs), `stats.json` and `validation.json` (planning statistics and the dense validation result), and `fixture/` (see §3.1). On the FRI rig the executor reads only `motion.pkl`. `traj.npy` is a render cache that only the Gazebo replay reads.

**Parameter reference: `config/trajectory_timing.yaml`** (shared by all executors)

| **Key** | **Value** | **Meaning** |
|---|---|---|
| `jtc_interpolation` | `quintic_hermite` | Documents the contract: every trajectory point carries position, velocity and acceleration. Changing the value does not change the behaviour. |
| `velocity_safety_factor` | 0.30 | Fraction of each joint's maximum velocity a segment may use. Valid range (0, 1]. |
| `blend_min_duration_s` | 0.50 s | Minimum duration of a start segment that closes a real gap. The first goal of a run uses three times this value. |
| `blend_min_duration_gap_deg` | 0.25° | A gap above this size counts as real and gets that minimum duration. |
| `exact_spline_acceleration_limit_rad_s2` | 7.5 rad/s² | Cap on the peak joint acceleration of every quintic segment. `--exact-spline-acceleration-limit` overrides it for one run. |
| `acceleration_acceptance_tolerance` | 1.001 | Numerical slack on that cap |
| `acceleration_duration_padding` | 1.05 | A segment over the cap is lengthened by 1.05 × √(peak / limit). |
| `max_acceleration_limit_passes` | 20 | If the limiter has not converged after this many passes, the goal is rejected. |

**Parameter reference: `config/fri_cartesian_impedance_yielding.yaml`** (read only with `--yield`; units m, N, N/m, s)

| **Key** | **Value** | **Meaning and valid range** |
|---|---|---|
| `yielding.phase_description_token` | `insert` | A phase yields if its description contains this string (any case). Must not be empty. This plan needs `assembly`. |
| `yielding.force_deadband_n` | 3.0 | Threshold F₀ per axis, subtracted from the force (≥ 0). `--yield-force-threshold` overrides it. |
| `yielding.stiffness_n_m` | 750 | Virtual spring K_y: offset = (\|F\| − F₀) / K_y (> 0). This moves the cabinet's rest point; it is not the cabinet stiffness. `--yield-stiffness` overrides it. |
| `yielding.force_sign` | +1 | Use −1 if the force estimate has the opposite sign convention. |
| `yielding.max_translation_m` | 0.010 | Largest offset per axis (≥ 0). `--yield-max-offset-mm` overrides it. |
| `yielding.offset_filter_tau_s` | 0.050 | Low-pass time constant on the offset (≥ 0; 0 turns it off). |
| `yielding.force_stale_s` | 0.100 | If no force sample is newer than this, the requested offset is set to zero (> 0). |
| `yielding.control_period_s` | 0.010 | Period of the streaming loop, i.e. 100 Hz (> 0). |
| `yielding.dls_lambda` | 0.03 | Damping of the damped least-squares IK (> 0). |
| `yielding.sigma_min_guard` | 0.05 | Below this smallest singular value of the Jacobian, no new offset is added (≥ 0). |
| `yielding.ik_iterations` | 2 | IK refinement steps per tick (≥ 1). |
| `yielding.joint_velocity_safety_factor` | 0.30 | Limit on the yielded joint step per tick, as a fraction of the joint velocity limits (0, 1]. |
| `kinematics.robot_description_timeout_s` | 10.0 | How long to wait for `robot_description` at start-up. |
| `kinematics.chains.lbr_one` / `.lbr_two` | `lbr_one_link_0 → lbr_one_link_ee` (and `lbr_two_…`) | KDL chain used for FK and the Jacobian; both links must exist in the URDF. |

The code defaults are the same as the YAML except `stiffness_n_m` (1000) and `force_deadband_n` (4.0). Settings are applied in this order, later ones winning: code defaults, then the YAML, then the command line.

**Parameter reference: `lbr_dual_arm_description/ros2_control/lbr_{one,two}_system_config.yaml`** (read by `lbr_system_interface.xacro`)

| **Key** | **Value** | **Meaning** |
|---|---|---|
| `hardware.fri_client_sdk` | 1.15 | FRI SDK version; it decides which state interfaces exist. |
| `hardware.client_command_mode` | `position` | What ROS sends (`position`, `torque` or `wrench`). Must match the smartPad's client command mode. |
| `hardware.port_id` | 30200 (`lbr_one`) / 30201 (`lbr_two`) | UDP port of that arm's FRI connection; must match the Sunrise application. |
| `hardware.remote_host` | `INADDR_ANY` | Accept the cabinet from any address. |
| `hardware.rt_prio` | 80 | Real-time priority of the FRI thread |
| `hardware.joint_position_tau` | 0.04 s | Smoothing time constant on the position commands |
| `hardware.command_guard_variant` | `default` | Behaviour when a command breaks the limits: `default` shuts the connection down, `safe_stop` stops safely. |
| `hardware.external_torque_tau` / `measured_torque_tau` | 0.04 s | Smoothing of the external and measured joint torques |
| `hardware.open_loop` | `true` | Position-control option; the FRI client turns it off by itself in Cartesian impedance mode. |
| `estimated_ft_sensor.enabled` / `update_rate` / `rt_prio` | `true` / 100 Hz / 30 | The force/torque estimate from the external torques, which `--yield` uses |
| `estimated_ft_sensor.chain_root` / `chain_tip` | `lbr_X_link_0` / `lbr_X_link_ee` | Frames in which the force is estimated |
| `estimated_ft_sensor.damping` | 0.2 | Damping of the Jacobian pseudo-inverse |
| `estimated_ft_sensor.force_{x,y,z}_th` / `torque_{x,y,z}_th` | 2.0 N / 0.5 Nm | Values below these thresholds are reported as zero. |

**Parameter reference: `lbr_dual_arm_description/ros2_control/dual_arm_controllers.yaml`**

| **Key** | **Value** | **Meaning** |
|---|---|---|
| `controller_manager.update_rate` | 100 | Control loop rate in Hz |
| `joint_trajectory_controller.joints` | `lbr_one_A1…A7`, `lbr_two_A1…A7` | All 14 joints are in one controller, so a single goal moves or holds both arms. |
| `command_interfaces` / `state_interfaces` | `position` / `position`, `velocity` | Position commands; the cabinet's impedance acts on them. |
| `state_publish_rate` / `action_monitor_rate` | 50 Hz / 20 Hz | Rates of the controller's state topic and action feedback |
| `allow_partial_joints_goal` | `true` | Goals may name a subset of the joints. The executor always sends all 14. |

**`config/plan_selection.yaml`.** The top-level `active_plan` names the default plan; it is currently `plumbers_block_old`, so always pass the plan explicitly. Each entry under `plans:` has `assembly` and `description` (both printed at start-up), `log_dir` (required: the plan directory), `part_model_names` (part id → Gazebo model), and optional `mujoco:` and `gazebo:` blocks that the simulators use. The demo's entry is `plumbers_block_new`, whose `log_dir` is `~/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3`. Its description still names the older `kuka_pdz8_pb_aruco` directory.

**Comments in the sources.** Every executor module begins with a docstring that explains its design and the incidents that shaped it (`plan_executor_node.py`: 66 lines). Constants carry inline comments, and every key in the YAML files above is commented. Longer references are in `lbr_dual_arm_pdz_bringup/docs/` (one Markdown file per executor, plus `plan_selection.md` and `SAFETY_TUNING.md`), and the incident write-ups are in `handoff_docs/`. Some of these documents are out of date; TUTORIAL.md §8 lists the known contradictions.

### 6.5 Simulation environment — OPEN (optional item)

A Gazebo path exists in the dependency tree (`plumbers_block_description`, `kuka_lbr_control` / `cartesian_impedance_controller`) but is undocumented, is not used by either flow, and `cartesian_impedance_controller` is noted as not compiling (`TUTORIAL.md` §7 #30). The checklist marks simulation as optional; **state explicitly whether it is in scope**, and if so document how to launch it.

## 7. Safety and validation

*Checklist: "Risk assessment and applicable safety documents are delivered. Test reports include repeated runs and suitable performance/error measures."*

> *This is the weakest area of the handover. Safety-relevant behaviour is documented, but no safety documents exist, and there is no validation report.*

### 7.1 Risk assessment and safety documents — OPEN

**`[TO BE PROVIDED]`** — none of the following exists:

- A machinery risk assessment to **ISO 12100** covering the dual-arm cell: hazard identification, risk estimation, the protective measures applied and the residual risks.
- A decision and justification on whether the cell is **collaborative** (operator sharing the workspace) or safeguarded by separation. If collaborative, the **ISO/TS 15066** force and pressure assessment for the reachable contact cases. If safeguarded, the guarding concept and the interlock architecture.
- **ISO 10218-1/-2** conformity considerations for the robot and the integrated cell.
- Safety-function specification and validation: E-stop category and stop time, the safety-rated limits configured in the Sunrise safety configuration, and a record of their verification.
- The safety configuration checksum and its acceptance record (see §6.3).
- The CE marking file and Declaration of Conformity for the cell as integrated, or an explicit statement that the cell is a laboratory setup not placed on the market.
- Operator training and authorisation records, and the required PPE.
- A documented list of residual risks that must be communicated to the operator.

### 7.2 Safety-relevant behaviour that is documented — PARTIAL

For completeness, these control measures are described in the delivered documentation and should be cited by, not substituted for, the risk assessment:

- The cabinet runs Cartesian impedance control, so the arms yield on contact rather than forcing a misaligned part.
- `CommandGuard` enforces per-joint position and velocity limits in `lbr_fri_ros2`; velocity blending at 30 % of v_max is built in, and the tutorial explicitly instructs operators **not** to raise the URDF limits.
- The executor aborts on a joint divergence above `--divergence-tol-deg` (default 10°) and on any failed goal (`--on-failure raise`), and the yield layer aborts on stream divergence above 10°.
- The operator is instructed to keep the E-stop within reach and to use the cabinet stop or E-stop, never the terminal, in case of unexpected motion or contact force.
- First runs are prescribed at `--time-scale 2.5`, arm-only, before grippers and yielding are added.

**Known safety-relevant open items**, which the risk assessment must address explicitly:

| Issue | Status in `TUTORIAL.md` |
|---|---|
| No feedback watchdog: after a cabinet protective stop the executor keeps playing the plan against frozen feedback; `--divergence-tol-deg` cannot fire | §7 #37 — **OPEN by decision** |
| No grasp verification: the executor does not check that a part was actually grasped and will continue with an empty gripper | §7 #14 — **OPEN** |
| Abort drops the part: on Ctrl-C or any exception the executor calls `stop` on both grippers, releasing a held part | §7 — DESIGN; the area under the carry path must be kept clear |
| Patcher bounds disabled: the documented 15 cm / 30° correction limit is disabled in code (`MAX_TRANSLATION_M = MAX_YAW_RAD = inf`), leaving the operator as the only check (flow B) | §7 #27 — **OPEN** |
| No payload compensation: tracking degrades while carrying a heavy part | §7 #38 — **OPEN** |

### 7.3 Test reports and performance measures — OPEN

**What exists:** a measurement study of the force/torque signal is delivered in `force data/` (amplitude spectral density, Allan deviation, per-bag noise profile, with the extraction and analysis scripts). Its finding is that all force data is the **FRI model-based estimate**, not a physical F/T sensor, with small noise but a pose- and payload-dependent offset of 0.1–1 N, and about 4–5 N on `fz` at rest. This characterises a *sensor*; it is not a validation of the cell.

**What the record actually shows:** the executor's own logs (`~/.ros/log`) contain 43 open-loop runs of `plumbers_block_new_3`, all with `--gripper`, `--time-scale 1.0` and `--divergence-tol-deg 10`: 21 on 2026-09-15 (without `--yield`) and 22 on 2026-09-28 (with `--yield`, which did not act; see §4.3). 27 of them executed all 22 arm motions. All 27 then ended with an abort at one of the two final gripper park closes (the left gripper 25 times, the right twice), after all assembly motion. The other 16 stopped earlier; their cause is not in the log files, because the executor prints exceptions only to the terminal. Separately, the three fixture-relocation runs (flow B) on the morning of 2026-09-15 ended part-way because no good plan existed for the relocated fixture. The logs do not record whether the parts were actually assembled, so this shows that the motion sequence repeats, not a validated success rate.

**`[TO BE PROVIDED]`** — a validation test report containing:

- A defined test procedure and pass/fail acceptance criteria agreed with S3C.
- **Repeated runs** of the full use case — a stated number of consecutive attempts under unchanged conditions — with the success rate reported.
- Per-run records: date, plan, executor flags and `--time-scale`, operator, outcome, and the failure mode where applicable.
- Performance measures: cycle time per run and per assembly step, and its spread.
- Error measures: insertion success rate per part, grasp success rate, number of protective stops, number of operator interventions, and positional/joint error statistics against the commanded trajectory.
- The conditions under which the result holds: fixture at nominal pose, time scale used, whether `--yield` was enabled.
- The raw logs or rosbags backing the report, archived with it.

## 8. Summary of open items

Ordered by what blocks acceptance first.

| Priority | Item | Checklist | Owner |
|---|---|---|---|
| 1 | Validation test report: repeated runs with performance and error measures | 7 | **`[TO BE PROVIDED]`** |
| 2 | Risk assessment and safety documents, incl. safety configuration record and CE/DoC decision | 7 | **`[TO BE PROVIDED]`** |
| 3 | Close the remaining archive gaps so the software is reproducible (details in §8.1) | 6 | **`[TO BE PROVIDED]`** |
| 4 | Sunrise application, safety configuration and smartPad procedures | 6 | **`[TO BE PROVIDED]`** |
| 5 | Electrical, E-stop and safety I/O diagrams | 5 | **`[TO BE PROVIDED]`** |
| 6 | Transport, installation and re-commissioning instructions | 4 | **`[TO BE PROVIDED]`** |
| 7 | Maintenance schedule, calibration intervals and spare parts | 4 | **`[TO BE PROVIDED]`** |
| 8 | Cell layout and mechanical interface drawings; source CAD for custom parts | 5 | **`[TO BE PROVIDED]`** |
| 9 | Written adaptation procedure for a new workpiece, with acceptance criteria | 4 | **`[TO BE PROVIDED]`** |
| 10 | Network diagram, IP plan and real-time provisions | 5 | **`[TO BE PROVIDED]`** |
| 11 | Decide whether the simulation environment is in scope | 6 | **`[TO BE PROVIDED]`** |

### 8.1 Open points in the software repositories

**`lbr_fri_ros2_stack`.** Upstream is `github.com/lbr-stack/lbr_fri_ros2_stack`, branch `humble`: the open-source ROS 2 driver for KUKA LBR arms over FRI. The rig's copy is upstream `humble` at `52f816b` (2026-06-13, still upstream's latest) plus 5 local commits from 2026-08-27 to 2026-09-15. They are not pushed anywhere: `origin` is upstream itself and there is no fork.

- `ff4bad9` and `1566cc9` turn `lbr_description` and `lbr_demos/lbr_dual_arm` into submodules that point at `LucasG2001/lbr_description_pdz` and `LucasG2001/lbr_dual_arm_pdz`.
- `216f923` and `2b3aa1e` are earlier dual-arm bring-up and executor work, since moved into the `lbr_dual_arm` submodule.
- `c9a7c8e` ("demo") holds the only changes to upstream C++ code. `lbr_ros2_control/src/system_interface.cpp` accepts sensor names that start with the robot name, and the state broadcaster reads `<robot>_auxiliary_sensor`; one line changes in the admittance controller. This is needed because two arms in one controller manager would otherwise both export `auxiliary_sensor` and `estimated_ft_sensor`.
- Both submodule pointers have local changes.

To do: fork the stack, push the 5 commits to the fork, and point the workspace at it.

**`lbr_description`.** Upstream is not a separate repository but the `lbr_description/` folder of `lbr_fri_ros2_stack`. The rig uses `LucasG2001/lbr_description_pdz`, a single commit (2026-08-27) that copies upstream and changes three files:

- `gazebo/lbr_gazebo.xacro` and `urdf/iiwa7/iiwa7_description.xacro` let the dual-arm model load a single Gazebo control plugin. This only matters in Gazebo.
- `ros2_control/lbr_system_interface.xacro` adds a Gazebo option for position or effort commands (committed), and renames the sensors to `${robot_name}_auxiliary_sensor` and `${robot_name}_estimated_ft_sensor` (**uncommitted**).

The uncommitted rename is the only change the real-rig demo depends on. It goes together with the C++ change in `c9a7c8e`, and `--yield` reads exactly these names (`lbr_one_estimated_ft_sensor`). A fresh clone has neither change, so the two arms' sensors clash and `--yield` gets no force. To do: commit and push the rename to `lbr_description_pdz`, together with the stack fork.

**`pdz_gripper_description`** (URDF and meshes of the PDZ gripper with its D405 camera mount).

- It has no repository of its own. The outer repository of the whole workspace (`LucasG2001/serl_franka_ros2_controllers`) stores it as a symlink to `/home/pdzuser/Fabrica/assets/pdz_gripper_description`. On disk it is now a real folder, so git sees the symlink as deleted and the real files as untracked.
- The version on GitHub does not contain it at all. The local outer repository has diverged from GitHub (8 commits ahead, 5 behind) and has 3,636 changed paths, mostly in `build/` and `install/`.
- The copy the symlink used to point to (`~/Fabrica`, repository `LucasG2001/Fabrica_pdz`) differs in 17 files, including every collision and visual mesh, the URDF macro and `package.xml`. No published version matches what the rig uses.
- It needs `ros-humble-realsense2-description` for the D405 model.

To do: give the package its own repository (or move it into `lbr_dual_arm_pdz`), commit the rig's copy, and remove the symlink and the outdated copy in `~/Fabrica`.

**`servo_gripper`** (`~/gripper`, from `github.com/chriswe12/gripper`, branch `new_gripper`, last commit 2026-08-26; a third-party repository).

- The demo depends on uncommitted work: 6 modified files (`open_close_node.py`, both launch files, `gripper.yaml`, two READMEs) and 3 new ones. The grasp-and-hold behaviour (the `holding` state) that the executor relies on exists only in the uncommitted code, so a clean clone would not hold parts.
- The defaults changed: the torque limits dropped from 500 to 200 (open and close from 250, calibration from 100), the minimum position speed rose from 100 to 200, and there are new `hold_speed` (50) and `hold_torque_limit` (200) settings. The parameters now apply to both `/left` and `/right`.
- Every complete run ends in an abort at the final park close of a gripper (Known problems, Grippers).
- The executor no longer calibrates the grippers at start-up. After a power cycle, `~/calibrate` must be called by hand.
- `~/franka_ros2_ws/install/` holds an old `servo_gripper` build (2026-08-26) whose source is gone. With the documented sourcing order (gripper environment first, then the workspace) the correct `~/gripper` build is used; the reverse order would load the old one. An unused package, `servo_gripper_julien`, also sits in `franka_ros2_ws/src`.

To do: fork the repository or open a pull request, commit the local changes, fix the park-close failure, and delete the old build from `install/`.
