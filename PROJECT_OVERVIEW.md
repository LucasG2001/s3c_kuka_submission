# Project overview: autonomous dual-arm assembly from CAD

**Scope.** Given nothing but the **CAD geometry of the parts**, the system automatically works out
*how* to assemble the object, *designs and prints a fixture* to hold it, and *executes* the
assembly on two KUKA LBR iiwa 7 arms. There are **no human demonstrations, no teach-in, and no
per-assembly tuning**. Everything — assembly order, grasps, fixture shape, and both arms' motions —
is computed offline. At run time the arms track that plan under a **compliant controller**, which
is what absorbs the contact forces during the insertions.

The offline half is the **Fabrica-pdz** package. The online half is the ROS 2 workspace, which
turns Fabrica's plan into joint commands, low-level control, and FRI traffic to the KUKA cabinets.

---

## 1. End-to-end flow

```mermaid
flowchart TB
  CAD["<b>Part CAD</b> — mesh file per part<br/><i>the only per-assembly input</i>"]
  CELL["<b>Cell description</b>, configured once<br/>arm · gripper · workcell geometry"]

  FAB["<b>① Fabrica-pdz — offline planning</b><br/>precedence · grasps · sequence · optimisation<br/>fixture generation · dual-arm motion planning<br/><i>no demonstrations, no teach-in, no per-part tuning</i>"]

  ART["<b>② Plan directory — the handoff</b><br/><b>motion.pkl</b> · <b>fixture_body.stl</b> · <b>nominal_world_pose.json</b><br/><i>plain files; the cell never imports Fabrica</i>"]

  PRINT["<b>3D-printed fixture</b><br/>bolted into the cell at its nominal pose"]

  ROS["<b>③ ROS 2 cell stack</b><br/>plan executor → joint trajectory controller<br/>→ ros2_control → FRI, 10 ms, position mode"]

  KUKA[("<b>KUKA Sunrise cabinets</b><br/>CARTESIAN_IMPEDANCE_CONTROL<br/><i>compliance absorbs the contact forces</i>")]

  CAD --> FAB
  CELL -.-> FAB
  FAB --> ART
  ART --> PRINT
  ART -->|motion.pkl| ROS
  PRINT -.->|"plan is valid only if the pose matches"| ROS
  ROS <-->|UDP 30200 / 30201| KUKA
  KUKA -.->|"estimated external force → <code>--yield</code>"| ROS

  classDef off fill:#eef3fb,stroke:#3b6ea5,stroke-width:2px
  classDef art fill:#fdf6e3,stroke:#d8a800,stroke-width:2px
  classDef on fill:#eef9f0,stroke:#3a8c5a,stroke-width:2px
  class FAB off
  class ART,PRINT art
  class ROS on
```

---

## 2. What is automated, and what is not

**Automated from CAD alone** — assembly order, which arm holds and which arm moves, grasp poses
and their IK, the fixture's shape, and every trajectory. None of this requires a demonstration,
a teleoperated trace, or hand-written waypoints, and none of it is specific to the plumbers block.

**Configured once per cell, not per assembly** — the arm model, the gripper model and the workcell
geometry (`planning/robot/workcell.py`, `planning/robot/geometry.py`). This is a description of the
hardware, not knowledge about the task.

**Left to the operator** — printing and bolting in the fixture, placing it at the pose the plan
assumes, the cabinet impedance settings, and supervising the run.

---

## 3. The offline planner (Fabrica-pdz)

`run_planning.sh EXP_NAME ASSEMBLY_NAME` runs all six stages in order and writes one plan
directory. For this cell that directory is
`logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/`.

| # | Stage | Produces |
|---|---|---|
| 1 | Precedence planning | Directed graph of which parts must precede which |
| 2 | Grasp planning + arm IK | Candidate grasps per part, filtered for reachability |
| 3 | Sequence planning | A feasible assembly sequence with hold/move arm roles |
| 4 | Sequence optimisation | The sequence refined for fewer re-grips and fixture changes |
| 5 | **Fixture generation** | `fixture.obj` — a holder synthesised to constrain the sub-assembly |
| 6 | Arm motion planning | Collision-free dual-arm trajectories → `motion.pkl` |

**Fabrica-pdz is a port.** Upstream Fabrica (MIT CSAIL, CoRL 2025) targets a Franka Emika Panda via
frankapy; the `kuka-learning-port` branch retargets stages 2 and 6 at the dual-iiwa cell and the PDZ
gripper. The planning method is unchanged.

---

## 4. The handoff: what crosses the boundary

The ROS 2 side never imports Fabrica. It only reads files, which is why the cell runs without the
conda environment or any Fabrica code present.

| Artifact | Produced by | Consumed by |
|---|---|---|
| `motion.pkl` | Stage 6 | `fri_cartesian_impedance_plan_executor_node`, replayed as `FollowJointTrajectory` goals |
| `fixture_body.stl` | Stage 5 → `prepare_fixture_printing.py` | The 3D printer, then the physical cell |
| `nominal_world_pose.json` | Stage 5 | The operator (open-loop), or the ArUco scan that patches the plan (flow B) |
| `traj.npy` | Stage 6 | Gazebo held-part visualisation only |

`motion.pkl` unpickles with plain NumPy — no Fabrica classes are referenced — which is what makes
the handoff a clean file boundary rather than a code dependency.

---

## 5. Run time: how the plan becomes motion

The executor sends one combined 14-joint trajectory goal per plan entry to a single
`joint_trajectory_controller`, so both arms stay synchronised. Below that, `lbr_ros2_control`
presents the arms as a ros2_control `SystemInterface`, and `lbr_fri_ros2` runs the 10 ms FRI UDP
loop to the two Sunrise cabinets.

```mermaid
flowchart TB
  MOT["<b>motion.pkl</b> — the offline plan"]
  EXE["<b>lbr_dual_arm_pdz_bringup</b><br/>fri_cartesian_impedance_plan_executor_node<br/><code>--gripper</code> · <code>--yield</code>"]
  JTC["<b>joint_trajectory_controller</b><br/>one combined 14-joint goal per plan entry"]
  RC["<b>lbr_ros2_control</b> — SystemInterface<br/>+ estimated F/T sensor"]
  FRI["<b>lbr_fri_ros2</b> → <b>fri</b> SDK<br/>UDP · 10 ms · POSITION command mode"]
  GRIP["<b>servo_gripper</b><br/>/left · /right"]
  KUKA[("<b>KUKA Sunrise cabinets</b><br/>CARTESIAN_IMPEDANCE_CONTROL")]

  MOT --> EXE
  EXE --> JTC --> RC --> FRI
  EXE -.->|Trigger services| GRIP
  FRI <--> KUKA
  KUKA -.->|"external force estimate"| RC
  RC -.->|"feeds <code>--yield</code>"| EXE

  classDef on fill:#eef9f0,stroke:#3a8c5a,stroke-width:2px
  class EXE,JTC,RC,FRI,GRIP on
```

**Compliance lives in the cabinet, not in ROS.** Each cabinet runs KUKA's own
`CARTESIAN_IMPEDANCE_CONTROL` while ROS streams *position* setpoints over FRI. The arm therefore
yields on contact instead of forcing a misaligned part — the property that makes the insertion
phases survive the millimetre-scale errors that a purely offline plan inevitably carries.

Two optional layers sit on top:

- `--gripper` drives the servo grippers through their Trigger services.
- `--yield` reads the FRI-estimated external force and offsets the streamed reference at 100 Hz
  during `insert` phases, adding a second, software-side compliance term.

### A note on the learned policy

Upstream Fabrica also trains **two-part assembly policies in Isaac Gym** and runs them as a
*residual* on top of the planned motion (`run.py --residual --checkpoint-path …`). **The delivered
KUKA flows do not use this.** Both documented flows replay the plan open-loop and rely on cabinet
impedance for compliance; `python3-torch` appears in `package.xml` for an RL executor that this run
does not invoke. Treat the learned-policy path as an upstream capability that has not been brought
over to this cell.

---

## 6. The two execution flows

| Flow | What it adds | Use when |
|---|---|---|
| **A — open loop** | Nothing. Replays the plan exactly as planned. | The fixture is at its nominal pose. See [`TUTORIAL_OPEN_LOOP.md`](TUTORIAL_OPEN_LOOP.md). |
| **B — live fixture relocation** | Scans the fixture with wrist cameras (ArUco), patches the grasp portion of the plan to the measured pose, validates, then replays. | The fixture may have moved. See [`TUTORIAL.md`](TUTORIAL.md). |

Flow A is the one this submission documents in detail, and it needs no cameras, no vision
packages, no MoveIt at run time, and no conda.

---

## 7. Where to look next

| Question | Document |
|---|---|
| How do I run the demo? | [`TUTORIAL_OPEN_LOOP.md`](TUTORIAL_OPEN_LOOP.md) |
| Both flows, all failure modes | [`TUTORIAL.md`](TUTORIAL.md) |
| What every package and repo does | [`DEPENDENCY_SCHEMATIC.md`](DEPENDENCY_SCHEMATIC.md) |
| State of the real-rig run | [`HANDOFF.md`](HANDOFF.md) |
| What still has to be pushed or cleaned up | [`ARCHIVE_GAPS.md`](ARCHIVE_GAPS.md) |
| Noise characteristics of the FRI force estimate | [`force data/FORCE_DATA.md`](force%20data/FORCE_DATA.md) |
