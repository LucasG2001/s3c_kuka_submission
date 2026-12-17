# KUKA dual-arm cell — plumbers-block demo with KUKA cabinet Cartesian impedance

**Operator tutorial and software reference**
State of the code checked on 2026-12-14. Companion files in this folder: `HANDOFF.md`,
`DEPENDENCY_SCHEMATIC.md`, `ARCHIVE_GAPS.md`.

This document covers the real-robot run of the plumbers-block assembly (plan
`plumbers_block_new_3`) on two KUKA LBR iiwa 7 arms. Each arm runs **KUKA's own Cartesian
impedance controller on the Sunrise cabinet**, while ROS streams joint-position setpoints over
FRI. It describes two ways to run the demo:

| Flow | What it does | When to use it |
|---|---|---|
| **A: open-loop plan** | Replays the offline Fabrica plan exactly as it was planned. | The ArUco fixture sits at the pose the plan was made for. |
| **B: live fixture relocation** | Scans the fixture with the wrist cameras, patches the grasp part of the plan to the measured fixture pose, validates the patch, then replays the corrected plan. | The fixture has moved since the plan was made. |

Both flows end in the same executor (`fri_cartesian_impedance_plan_executor_node`). Both use
the servo grippers (`--gripper`) and force yielding on the insertion phases (`--yield`).

> Values marked **`[FILL IN]`** are not recorded anywhere in the code or docs. The operator
> must fill them in.

---

## Contents

1. [Software packages and what they do](#1-software-packages-and-what-they-do)
2. [Repositories and GitHub links](#2-repositories-and-github-links)
3. [Which code is needed for which flow](#3-which-code-is-needed-for-which-flow)
4. [One-time setup](#4-one-time-setup)
5. [Tutorial A: open-loop plan](#5-tutorial-a-open-loop-plan)
6. [Tutorial B: live fixture relocation](#6-tutorial-b-live-fixture-relocation)
7. [Failure modes](#7-failure-modes)
8. [Appendix: stale or contradictory documentation](#8-appendix-stale-or-contradictory-documentation)
9. [Summary and next actions](#9-summary-and-next-actions)

---

## 1. Software packages and what they do

### 1.1 Signal path at run time

```
Fabrica-pdz plan (motion.pkl)
   │   (flow B: patched to the measured fixture pose by the ArUco scan and the Fabrica patcher)
   ▼
lbr_dual_arm_pdz_bringup: fri_cartesian_impedance_plan_executor_node
   │  FollowJointTrajectory goals (one combined 14-joint goal per plan entry)
   │  --yield: 100 Hz streamed reference on "insert" phases, offset by the measured force
   │  --gripper: Trigger services and /position_command to servo_gripper
   ▼
/lbr_dual_arm/joint_trajectory_controller   (lbr_dual_arm_bringup/hardware.launch.py)
   ▼
lbr_ros2_control SystemInterface  →  lbr_fri_ros2 (CommandGuard, UDP loop)  →  FRI SDK
   ▼  UDP, 10 ms, POSITION command mode
KUKA Sunrise cabinets running CARTESIAN_IMPEDANCE_CONTROL (lbr_one: left/hold, lbr_two: right/move)
```

### 1.2 Packages inside `~/franka_ros2_ws/src`

| Package | Role in this demo |
|---|---|
| **`lbr_dual_arm_pdz_bringup`** | The demo package. It holds: **`fri_cartesian_impedance_plan_executor_node`**, which replays `motion.pkl` on the combined JTC, with `--yield` force yielding and `--gripper` servo-gripper control; `plan_executor_node.py`, the base executor that provides waypoint timing, the exact-spline acceleration limiter, seam anchoring and the gripper interface; `config/plan_selection.yaml`, the named plans; `config/fri_cartesian_impedance_yielding.yaml` and `config/trajectory_timing.yaml`; **`tools/run_corrected_plan.sh`**, which patches, verifies and executes the corrected plan in flow B; `launch/move_group_ns.launch.py`, the namespaced MoveIt used for IK in flow B; and `plumbers_block_kdl_parser.py`, a URDF→KDL fallback used when `kdl_parser_py` is not installed. |
| **`lbr_dual_arm_bringup`** | `hardware.launch.py` starts `robot_state_publisher`, `ros2_control_node` in namespace `/lbr_dual_arm`, `joint_state_broadcaster` and then the combined `joint_trajectory_controller`. After the controllers are up it also runs Masterthesis-vision's camera collision-object publisher. Launch args: `robot_name`, `arms` (`both`/`lbr_one`/`lbr_two`), `use_gripper`, `gripper` (`pdz`). |
| `lbr_dual_arm_description` | `lbr_dual_arm.xacro`: two iiwa 7 arms with PDZ grippers and D405 cameras. Also `dual_arm_controllers.yaml` and `lbr_{one,two}_system_config.yaml` (FRI ports, `client_command_mode: position`, `estimated_ft_sensor`). |
| `lbr_dual_arm_moveit_config` | SRDF and kinematics. Built because `lbr_dual_arm_bringup` depends on it. At run time it is used only by flow B's `move_group_ns.launch.py` (`/lbr_dual_arm/compute_ik`, RViz IK review). |
| `pdz_gripper_description` | URDF and meshes for the PDZ Slim gripper and the D405 camera. |
| `lbr_description` (fork, submodule) | iiwa 7 URDF and `lbr_system_interface.xacro`, which connects the FRI hardware plugin and the estimated F/T sensor that `--yield` reads. |
| `lbr_bringup` | Launch helpers for spawning controllers (`LBRROS2ControlMixin`). |
| `lbr_ros2_control` | ros2_control `SystemInterface` for the iiwa. It publishes the pseudo-joints `lbr_{one,two}_estimated_ft_sensor` on `/lbr_dual_arm/dynamic_joint_states`, the force source for `--yield`. |
| `lbr_fri_ros2` | FRI client wrapper: UDP loop, state machine (`MONITORING_* → COMMANDING_*`), and `CommandGuard`, the per-joint position and velocity limits. |
| `lbr_fri_idl` | FRI state and command message definitions (branch `fri-1`). |
| `fri` | KUKA FRI client SDK 1.15. |
| `mv_launch` | `zed_realsense_trio.launch.py`: the camera driver launch used by `launch_host_realsense.sh` (flow B). |
| `zed-ros2-wrapper`, `zed-ros2-interfaces` | ZED2i driver, started by `mv_launch`. This pipeline doesn't need the ZED, and `--realsense-only` drops it. |
| `plumbers_block_description`, `kuka_lbr_control` | Gazebo-only `exec_depend`s of `lbr_dual_arm_pdz_bringup`. They are not used on the real rig, but `rosdep` and `colcon` must be able to resolve them. |

### 1.3 Repositories outside the workspace

| Repo | Role in this demo |
|---|---|
| **`~/Fabrica-pdz`** | Offline assembly planner. It supplies the plan directory `logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/`, which contains `motion.pkl`, `traj.npy`, `fixture/` (including `nominal_world_pose.json` and `fixture_body.stl`) and the pickup records. For flow B it also holds `planning.patch_motion_for_fixture_correction`, `planning.tools.validate_corrected_fixture_plan`, `planning.tools.review_fixture_pickup_ik`, `planning.reseed_corrected_plan_start`, `planning.tools.export_fixture_nominal_pose` and the operator scripts `scripts/live_fixture_relocation/0[0-4]_*.sh`. Flow B runs these from the conda env `fabrica-kuka-pdz8` (`environment-kuka-pdz8.yml`). |
| **`~/fixture-relocation-scan`** | Flow B only. `fixture_scan.run_viewpoint_planner` plans the camera viewpoints with CHOMP. `fixture_relocation_scan.scan_fixture` drives the arm and detects the ArUco board, writing `{hold,move}_board_pose.json`; its `combine_into_correction` writes `fixture_pose_correction.json`. Tuning is in `config/viewpoint_planner.yaml`. |
| **`~/Masterthesis-vision`** | `scripts/launch_host_realsense.sh` (a tmux session with the camera drivers and rectification), `config/camera_extrinsics_realsense.yaml` (hand-eye calibration), and `src/calibration/publish_camera_scene_objects.py`, which `hardware.launch.py` runs. |
| **`~/gripper` → `ros2/servo_gripper`** | Servo-gripper driver for the ST3215 servos over USB serial: `open_close_node`, `dual_grippers.launch.py` (namespaces `/left` and `/right`), and `setup_gripper_env.sh` (DDS and domain environment). Real hardware only; there is no sim or mock version. |

### 1.4 System packages (ROS 2 Humble, apt)

`controller_manager`, `joint_trajectory_controller`, `joint_state_broadcaster`,
`robot_state_publisher`, `xacro`, `control_msgs`, `trajectory_msgs`, `std_srvs`, MoveIt
(`ros-humble-moveit`), `realsense2_camera` / `realsense2_description`, `python3-pykdl`. The ZED
SDK is needed only if the ZED is started.
`ros-humble-kdl-parser-py` is **not** installed on the rig. That is fine: `--yield` falls back to
the bundled `plumbers_block_kdl_parser.py` (checked 2026-12-14).

---

## 2. Repositories and GitHub links

All links below were checked on 2026-12-14 and are publicly reachable. *State* compares the
local checkout on the rig PC with its GitHub remote. If the code that actually ran is not on
GitHub yet, the State column says so.

| Repo (local path) | GitHub | Branch | Local commit | State |
|---|---|---|---|---|
| `franka_ros2_ws/src/lbr_fri_ros2_stack` | <https://github.com/lbr-stack/lbr_fri_ros2_stack> | `humble` | `c9a7c8e` | **No fork yet.** `origin` is the upstream `lbr-stack` repo. Five local commits and the updated submodule pointers exist only on the rig PC. |
| ↳ `lbr_demos/lbr_dual_arm` (submodule: `lbr_dual_arm_bringup`, `_description`, `_moveit_config`, `_pdz_bringup`) | <https://github.com/LucasG2001/lbr_dual_arm_pdz> | `main` | `46f6b9d` | Commit pushed, but **~25 uncommitted changes** (executor sources, launch files, xacro, SRDF), so this code is not on GitHub yet. |
| ↳ `lbr_description` (submodule) | <https://github.com/LucasG2001/lbr_description_pdz> | `main` | `e6e595c` | Pushed. 1 uncommitted file (`lbr_system_interface.xacro`, the F/T sensor wiring). |
| `franka_ros2_ws/src/lbr_fri_idl` | <https://github.com/lbr-stack/lbr_fri_idl> | `fri-1` | `e422bff` | Clean upstream. |
| `franka_ros2_ws/src/fri` | <https://github.com/lbr-stack/fri> | `fri-1.15` | `dc7d613` | Clean upstream. |
| `franka_ros2_ws` (outer repo; holds `pdz_gripper_description`, `plumbers_block_description`) | <https://github.com/LucasG2001/serl_franka_ros2_controllers> | `main` | `1a5b370` | **8 unpushed commits, ~3,600 uncommitted paths.** These two packages have no repo of their own yet. |
| `franka_ros2_ws/src/mv_launch` | <https://github.com/LucasG2001/mv_launch> | `main` | `323fa63` | Pushed. 1 uncommitted file. |
| `franka_ros2_ws/src/kuka_lbr_control` | <https://github.com/LucasG2001/kuka_lbr_control_pdz> | `main` | `3ab26e7` | 1 unpushed commit. Gazebo-only dependency. |
| `franka_ros2_ws/src/zed-ros2-wrapper` / `zed-ros2-interfaces` | <https://github.com/stereolabs/zed-ros2-wrapper> / <https://github.com/stereolabs/zed-ros2-interfaces> | `master` | `6545933` / `e970087` | Upstream vendor. |
| `~/Fabrica-pdz` | <https://github.com/JulienCasalini/Fabrica-pdz> | `kuka-learning-port` | `e38d4f1` | **Branch not on GitHub.** The remote has only `main` and `dual-arm-kuka`. The plan directory `logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/` (~142 MB) is git-ignored and exists only on the rig PC. |
| `~/fixture-relocation-scan` | <https://github.com/LucasG2001/fixture_relocation_scan> | `main` | `4814c82` | Clean and pushed. |
| `~/Masterthesis-vision` | <https://github.com/Moreno-Nautilus/Masterthesis-vision> | `lucas` | `d5cb7d9` | Pushed, but **29 uncommitted files**. The current calibrated extrinsics may be among them. |
| `~/gripper` | <https://github.com/chriswe12/gripper> | `new_gripper` | `c679b01` | Pushed, but **9 uncommitted files**. |

The full clean-up list is in `ARCHIVE_GAPS.md`. Some of its items are now out of date; see
[§8](#8-appendix-stale-or-contradictory-documentation).

---

## 3. Which code is needed for which flow

✔ = required ◐ = needed only so the code builds or launches cleanly, not used functionally — = not needed

| Component | Flow A: open-loop | Flow B: relocation | Why |
|---|:-:|:-:|---|
| `lbr_fri_ros2_stack` (`lbr_bringup`, `lbr_ros2_control`, `lbr_fri_ros2`, `lbr_description` fork) + `lbr_fri_idl` + `fri` | ✔ | ✔ | FRI connection and hardware interface |
| `lbr_dual_arm_bringup`, `lbr_dual_arm_description`, `pdz_gripper_description` | ✔ | ✔ | `hardware.launch.py` and the robot model |
| `lbr_dual_arm_pdz_bringup` | ✔ | ✔ | Executor, and `run_corrected_plan.sh` for flow B |
| `lbr_dual_arm_moveit_config` + MoveIt | ◐ (build dependency) | ✔ | Flow B: `move_group_ns.launch.py` provides `compute_ik` and the RViz IK review. Flow A doesn't use MoveIt. |
| `plumbers_block_description`, `kuka_lbr_control` | ◐ | ◐ | Gazebo-only `exec_depend`s |
| `~/gripper/ros2/servo_gripper` | ✔ (for `--gripper`) | ✔ | Gripper driver |
| `~/Fabrica-pdz`: **plan data only** (`logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/`) | ✔ | ✔ | Source of `motion.pkl` |
| `~/Fabrica-pdz`: **code**, plus conda env `fabrica-kuka-pdz8` | — (optional start re-seed, see §5.4) | ✔ | Patcher, validator, IK review, re-seed, run scripts |
| `~/fixture-relocation-scan` | — | ✔ | Viewpoint planning, ArUco lock-on, correction |
| `~/Masterthesis-vision`: cameras and extrinsics | — | ✔ | Wrist RealSense images and the hand-eye calibration |
| `~/Masterthesis-vision`: checkout present at `/home/pdzuser/Masterthesis-vision` | ◐ | ✔ | `hardware.launch.py` starts `publish_camera_scene_objects` from this **hard-coded path** after the controllers are up. It only adds camera collision boxes to the MoveIt scene, so flow A doesn't use it. If you leave the checkout out, check that the launch survives without it, or remove the `camera_scene_publisher` action. |
| `mv_launch`, `realsense2_camera`, (`zed-ros2-wrapper`) | — | ✔ (ZED optional) | Camera drivers |
| PyKDL (`python3-pykdl`) | ✔ (for `--yield`) | ✔ (for `--yield`) | Jacobian and IK for the yield layer |

In short, **flow A needs only the ROS workspace, the servo gripper, and the Fabrica plan
directory.** It needs no cameras, no MoveIt, no conda, and no fixture-relocation-scan.

---

## 4. One-time setup

### 4.1 Expected layout on disk

The scripts assume these paths. Most of them can be overridden with environment variables.

```
~/franka_ros2_ws/                     ROS 2 workspace (colcon)
~/Fabrica-pdz/                        FAB_DIR / FABRICA_PDZ_DIR
~/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/   plan directory (LOG_ROOT/PLAN)
~/fixture-relocation-scan/            SCAN_DIR
~/Masterthesis-vision/                hard-coded in hardware.launch.py
~/gripper/ros2/                       servo_gripper workspace; GRIPPER_ENV=.../servo_gripper/setup_gripper_env.sh
~/miniconda3/                         CONDA_SH; env fabrica-kuka-pdz8 (CONDA_ENV)
```

### 4.2 Build

```bash
# ROS workspace
cd ~/franka_ros2_ws
source /opt/ros/humble/setup.bash
rosdep install --from-paths src/lbr_fri_ros2_stack --ignore-src --recursive -y
colcon build --symlink-install
source ~/franka_ros2_ws/install/setup.bash
ros2 run lbr_dual_arm_pdz_bringup fri_cartesian_impedance_plan_executor_node --help   # smoke test

# Servo gripper (its own colcon workspace)
cd ~/gripper/ros2 && source /opt/ros/humble/setup.bash && colcon build --symlink-install

# Flow B only: Fabrica conda env
conda env create -f ~/Fabrica-pdz/environment-kuka-pdz8.yml      # creates fabrica-kuka-pdz8
pip install -r ~/fixture-relocation-scan/requirements.txt         # inside that env
```

### 4.3 Robot and network (KUKA side)

| | Left arm | Right arm |
|---|---|---|
| ROS name / plan role | `lbr_one` / **hold** | `lbr_two` / **move** |
| Controller IP | `192.170.10.2` | `192.170.20.2` |
| FRI port (`LBRServer` app) | `30200` | `30201` |
| Gripper namespace | `/left` | `/right` |
| Wrist camera | `realsense_1` | `realsense_2` |

On **each** smartPad, in the FRI / LBRServer application:

| Setting | Value |
|---|---|
| Sunrise application name | **`[FILL IN]`** |
| Operating mode (T1 / T2 / AUT) | **`[FILL IN]`** |
| FRI send period | `10 ms` |
| FRI client command mode | `POSITION` |
| FRI control mode | `CARTESIAN_IMPEDANCE_CONTROL` |
| Cartesian stiffness X / Y / Z [N/m] | **`[FILL IN]`** (left) · **`[FILL IN]`** (right) |
| Rotational stiffness A / B / C [Nm/rad] | **`[FILL IN]`** (left) · **`[FILL IN]`** (right) |
| Damping ratio | **`[FILL IN]`** |
| Null-space stiffness / damping | **`[FILL IN]`** |
| Load data (gripper and camera mass) | **`[FILL IN]`** |

---

## 5. Tutorial A: open-loop plan

The plan is replayed exactly as Fabrica made it. **The ArUco fixture must be at the pose the
plan was made for** (`fixture/nominal_world_pose.json` in the plan directory). If you aren't
sure it is, use flow B.

Each terminal must source:

```bash
source /opt/ros/humble/setup.bash && source ~/franka_ros2_ws/install/setup.bash
```

Do **not** activate the conda env in terminals 1–3.

```bash
PLAN_DIR=~/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3
```

### 5.1 KUKA side

1. Configure both smartPads as in [§4.3](#43-robot-and-network-kuka-side).
2. Start the FRI / LBRServer application on both arms. Both cabinets should be waiting for an
   FRI client.
3. Keep the E-stop in reach for the whole run.

### 5.2 Terminal 1: robot bringup

```bash
ros2 launch lbr_dual_arm_bringup hardware.launch.py
#  (defaults: robot_name:=lbr_dual_arm arms:=both use_gripper:=true gripper:=pdz)
```

Wait until:

- both arms log `LBR switched from 'COMMANDING_WAIT' to 'COMMANDING_ACTIVE'`;
- `joint_state_broadcaster` and then `joint_trajectory_controller` are active;
- neither cabinet shows a protective stop.

### 5.3 Terminal 2: grippers

Move both grippers by hand to their **open** endpoints first.

```bash
source ~/gripper/ros2/servo_gripper/setup_gripper_env.sh
ros2 launch servo_gripper dual_grippers.launch.py \
  left_initial_endpoint:=open right_initial_endpoint:=open
```

If you don't know that a gripper is open, leave out its `*_initial_endpoint:=open`
argument. Only one process may hold each serial adapter, so don't start a second gripper node
(for example `00_start_grippers.sh`) at the same time.

### 5.4 Terminal 3: preflight, then run

```bash
source ~/gripper/ros2/servo_gripper/setup_gripper_env.sh    # needed for --gripper
source ~/franka_ros2_ws/install/setup.bash

# --- preflight ---
ros2 control list_controllers -c /lbr_dual_arm/controller_manager   # both 'active'
ros2 topic echo /lbr_dual_arm/joint_states --once
ros2 topic info /lbr_dual_arm/robot_description --verbose            # --yield needs it (transient-local)
ros2 topic echo /lbr_dual_arm/dynamic_joint_states --once            # must contain lbr_one_estimated_ft_sensor and lbr_two_estimated_ft_sensor, with finite force.x/y/z
ros2 service list | grep -E '^/(left|right)/gripper_controller/(calibrate|open|close|stop)$'
test -r $PLAN_DIR/motion.pkl && echo "plan OK"
```

**Re-latch the held setpoint.** Cycle the JTC so that `state.desired` equals the measured
pose. A stale setpoint makes the first goal step, and that step triggers a cabinet protective
stop.

```bash
ros2 control set_controller_state joint_trajectory_controller inactive -c /lbr_dual_arm/controller_manager
ros2 control set_controller_state joint_trajectory_controller active   -c /lbr_dual_arm/controller_manager
```

**Optional: smooth the first move.** This is recommended when the arms are parked far from
the plan's start pose. The executor bridges from the current pose to the plan start in a
single segment. If that gap is about 20° on A2, the start lurches and can trigger a Level-1
stop. Flow B avoids this by re-seeding the plan start. You can do the same on a copy of the
plan. This mirrors flow B's wrapper but **has not been tested on its own in the open-loop
path**:

```bash
RUN_DIR=/tmp/plumbers_block_new_3_openloop_$(date +%Y%m%d_%H%M%S)
cp -a $PLAN_DIR $RUN_DIR
(cd ~/Fabrica-pdz && conda run -n fabrica-kuka-pdz8 --no-capture-output \
   python -m planning.reseed_corrected_plan_start --scratch-dir $RUN_DIR --robot-ns lbr_dual_arm)
PLAN_DIR=$RUN_DIR
```

**First run: arm only, slow.**

```bash
ros2 run lbr_dual_arm_pdz_bringup fri_cartesian_impedance_plan_executor_node \
  $PLAN_DIR --time-scale 2.5
```

**Full run: grippers and force yielding.**

```bash
ros2 run lbr_dual_arm_pdz_bringup fri_cartesian_impedance_plan_executor_node \
  $PLAN_DIR --gripper --yield --time-scale 2.5
#  once qualified: --time-scale 1.0
#  yield tuning (defaults 1000 N/m, 4 N, 10 mm, token "insert"):
#    --yield-stiffness 800 --yield-force-threshold 3 --yield-max-offset-mm 10
```

Instead of the positional `$PLAN_DIR`, you can pass `--plan plumbers_block_new`. That entry in
`config/plan_selection.yaml` points at the same directory. Never pass `plan:=…` to `ros2 run`.

**Check the startup banner before anything moves:**

```
[plan_executor] PLAN = ...  (via positional)
[plan_executor] log_dir = /home/pdzuser/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3
```

Expect these during the run:

- Startup homes both grippers (`~/calibrate`, then `~/open`).
- Each plan entry logs `seam anchor = last commanded config (max drift … <= 5.0 deg)`.
- `exact spline accel limiting stretched …` warnings are normal.
- `GOAL_TOLERANCE_VIOLATED` at the end of a segment is tolerated (the arms are compliant). The
  joint residual is logged and the plan continues.

- Any other failure, or a miss larger than `--divergence-tol-deg` (10°), stops the plan
  (`--on-failure raise`) and calls `~/stop` on both grippers.

Useful executor flags:

| Flag | Default | Meaning |
|---|---|---|
| `--time-scale K` | `1.0` | Stretches every segment by K. Use 2.5 for first runs. |
| `--seam-anchor commanded\|measured` | `commanded` | Keeps the setpoint continuous when each goal is accepted. Leave it at `commanded`. |
| `--divergence-tol-deg` | `10` | Path and goal tolerance per joint (commanded − measured). |
| `--on-failure raise\|continue` | `raise` | Whether a failed goal stops the plan. |
| `--exact-spline-acceleration-limit` | `7.5` rad/s² | Per-run override of the timing YAML. |
| `--yield-config PATH` | packaged YAML | Advanced yield settings (filter, singularity guard, DLS, force sign and staleness). |

### 5.5 Shutdown

1. If the executor is still running, press Ctrl-C. It stops the grippers.
2. Ctrl-C the gripper launch.
3. Ctrl-C the robot bringup.
4. Stop the FRI application on both smartPads.

If you see unexpected motion or contact force, **use the cabinet stop or E-stop, not the
terminal**.

---

## 6. Tutorial B: live fixture relocation

The wrist RealSense cameras find the printed ArUco board. The two arms' measurements are
combined into a planar correction (`dx`, `dy`, `dyaw`). Fabrica then patches only the
grasp-related part of the plan: a corrected hover 5 cm above each grasp, the vertical
descent and lift regenerated in the corrected frame, and blends back into the nominal
transport. The patch is validated (report status, plan hash, all five pickups, offline FK),
and the result runs through the same executor as in flow A.

The scripts take care of the conda env, ROS and workspace sourcing, logging, and the review
gates. Each script writes its log to `$FIX/relocation_runs/<script>_<timestamp>.log` and ends
with a `RESULT` block.

```
LOG = ~/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3
FIX = $LOG/fixture
```

### 6.1 Rig bringup (four terminals)

Configure the KUKA side as in [§5.1](#51-kuka-side).

```bash
# A: cameras (tmux session "mv_host_realsense")
cd ~/Masterthesis-vision && scripts/launch_host_realsense.sh
#   lean run: --no-visualize --no-foxglove ;  without the ZED: --realsense-only
#   need /realsense_{1,2}/camera/color/image_rect (+ aligned depth) at >= ~25 Hz on both wrist cameras

# B: robot (same checks as in §5.2)
source /opt/ros/humble/setup.bash && source ~/franka_ros2_ws/install/setup.bash
ros2 launch lbr_dual_arm_bringup hardware.launch.py

# C: namespaced MoveIt (serves /lbr_dual_arm/compute_ik, compute_fk, check_state_validity, ...)
source /opt/ros/humble/setup.bash && source ~/franka_ros2_ws/install/setup.bash
ros2 launch lbr_dual_arm_pdz_bringup move_group_ns.launch.py mode:=hardware use_cartesian_impedance:=true

# D: grippers (start once and leave running; the scripts detect a running node and use it)
~/Fabrica-pdz/scripts/live_fixture_relocation/00_start_grippers.sh
#   (equivalent to: source ~/gripper/ros2/servo_gripper/setup_gripper_env.sh && ros2 launch servo_gripper dual_grippers.launch.py)
```

Read-only checks: controllers `active`; `/lbr_dual_arm/joint_states` publishing; the
`/realsense_{1,2}/camera/color/{image_rect,camera_info}` topics live;
`/lbr_dual_arm/compute_ik` present (`ros2 service list | grep compute_ik`).

### 6.2 One-time steps (only when something changed)

**New hand-eye calibration.** Copy the `left`/`right` blocks of
`~/fixture-relocation-scan/tools/camera_transforms_recalibrated.yaml` into
`~/Masterthesis-vision/config/camera_extrinsics_realsense.yaml` (`realsense_1` ← left,
`realsense_2` ← right) and into `~/fixture-relocation-scan/tools/camera_transforms.yaml`.
Change the contents only, never the paths, and keep timestamped backups.

**New fixture generation.** Export the nominal pose. The scripts also do this automatically
when the file is missing; to force it, set `FORCE_NOMINAL=1`.

```bash
cd ~/Fabrica-pdz && conda activate fabrica-kuka-pdz8
python -m planning.tools.export_fixture_nominal_pose --log-dir logs/kuka_pdz8_cm_aruco/plumbers_block_new_3
```

### 6.3 Step 1: lock on with the left (hold) arm — MOTION

```bash
cd ~/Fabrica-pdz
scripts/live_fixture_relocation/01_left_hold_lockon.sh --plan plumbers_block_new_3
```

| Stage | What happens |
|---|---|
| `[0/5]` | Checks that `realsense_1` is publishing (about 5 s). If it isn't, the scan is **skipped**, not failed, and any old `hold_board_pose.json` is moved aside. |
| `[1/5]` | Plans viewpoints from the live pose with CHOMP. No motion; this step is slow. Check: scored survivors ≥ ~80, IK-feasible ≥ 8, reserve > 0, all segments `chomp`. |
| `[2/5]` | Keeps the first 7 viewpoints (`LOCKON_N_VIEWPOINTS`). |
| `[3/5]` | Stale-start guard: the first trajectory point must be within 1° of the live joints (`SEAM_TOL_DEG`). |
| `[4/5]` | Cycles the JTC, then drives the viewpoints at `--jtc-time-scale 4` (**MOTION**). |
| `[5/5]` | RESULT: `T_base_board`, `reproj_err_px` (expect < ~1 px), PASS / REVIEW / FAIL. Writes `$FIX/hold_board_pose.json`. |

### 6.4 Step 2: lock on with the right (move) arm — MOTION

```bash
scripts/live_fixture_relocation/02_right_move_lockon.sh --plan plumbers_block_new_3
```

Same stages with `lbr_two` and `realsense_2`. Writes `$FIX/move_board_pose.json`.

### 6.5 Step 3: correct, review, execute — MOTION

```bash
scripts/live_fixture_relocation/03_corrected_plan.sh --plan plumbers_block_new_3 --gripper --yield
#  first pass slower:  EXEC_TIME_SCALE=2.5 scripts/live_fixture_relocation/03_corrected_plan.sh --plan plumbers_block_new_3 --gripper --yield
#  arm-only qualification run: leave out --gripper
```

| Stage | What happens | Gate |
|---|---|---|
| `[1/4]` | Combines the board poses into `$FIX/fixture_pose_correction.json`. With both poses they are averaged; with one, a single-arm correction is used; with none, the script aborts. | **REVIEW GATE:** the two arms' `dx`/`dy` should agree to a few mm and `dyaw` to < ~0.5°. If they disagree by > ~1° in yaw, re-run with `ZERO_YAW=1`. ⚠️ The documented 15 cm / 30° limit is **disabled** in the code (`MAX_TRANSLATION_M = MAX_YAW_RAD = inf` since 2026-09-15), so **you are the only check on the size of the correction**. |
| `[2/6]` | MoveIt/RViz review of the ranked corrected pickup IK goals (plan only). Auto-accepts the top candidate unless `INTERACTIVE_MOVEIT=1`. | (interactive mode only) |
| `[3/6]` | Patches hover, descent, grasp and lift into `$SCRATCH` (`/tmp/plumbers_block_new_3_corrected_<ts>`). | — |
| `[4/6]` | Verifies `correction_report.json`: status `validated`, sha256, all five pickups `passed`. | fails closed |
| `[5/6]` | Offline FK validation of hover, descent, grasp and lift. | fails closed |
| `[6/6]` | Runs `run_corrected_plan.sh` on a fresh `${SCRATCH}_execution` directory: patch again → verify → **cycle JTC** → **re-seed the start with a 2.5 s ramp** → `fri_cartesian_impedance_plan_executor_node $SCRATCH_execution --time-scale $EXEC_TIME_SCALE [--gripper] [--yield]`. | **REVIEW GATE** before motion: type `yes` |

At each pickup, check that the fixture alignment finishes **at the hover**, before the
vertical descent and gripper close.

Options (environment variables): `PLAN`, `EXEC_TIME_SCALE` (default 1), `JTC_TIME_SCALE`
(default 4), `ZERO_YAW`, `ASSUME_YES` (skips every gate; never use it on a first run),
`RESEED_START` and `RESEED_RAMP_SECONDS`, `INTERACTIVE_MOVEIT`, `PREVIEW_MOVEIT`, `SCRATCH`,
`EXEC_SCRATCH`.

### 6.6 Manual equivalent of steps 1–3 (for debugging)

Full commands are in `~/Fabrica-pdz/docs/live_fixture_relocation_QUICKSTART.md`, §4–7. In
short:

```bash
# per arm (hold, then move), from ~/fixture-relocation-scan with conda + ROS + workspace sourced
python3 -m fixture_scan.run_viewpoint_planner --arm hold --nominal-pose $FIX/nominal_world_pose.json \
  --motion-pkl $LOG/motion.pkl --out $FIX/scan_program_hold.json
#   ... keep the first 7 viewpoints -> scan_program_hold_lockon.json, cycle the JTC, then:
python3 -m fixture_relocation_scan.scan_fixture --arm hold --scan-program $FIX/scan_program_hold_lockon.json \
  --nominal-pose $FIX/nominal_world_pose.json --motion-pkl $LOG/motion.pkl --out-dir $FIX \
  --no-capture-depth --jtc-time-scale 4
# combine (fixture_relocation_scan.scan_fixture.combine_into_correction) -> $FIX/fixture_pose_correction.json
# patch:     python -m planning.patch_motion_for_fixture_correction --log-dir $LOG --assembly-dir assets/fabrica/plumbers_block --correction $FIX/fixture_pose_correction.json --out-dir $SCRATCH
# validate:  python -m planning.tools.validate_corrected_fixture_plan --source-log-dir $LOG --corrected-dir $SCRATCH
# execute:   EXECUTOR=fri_cartesian_impedance_plan_executor_node \
#            ~/franka_ros2_ws/src/lbr_fri_ros2_stack/lbr_demos/lbr_dual_arm/lbr_dual_arm_pdz_bringup/tools/run_corrected_plan.sh \
#            $LOG /tmp/<new-dir> --time-scale 2.5 --gripper --yield
```

### 6.7 Offline checks (no robot)

```bash
cd ~/Fabrica-pdz && conda activate fabrica-kuka-pdz8
python -m pytest planning/tests/test_fixture_correction_paths.py planning/tests/test_motion_semantics.py \
  planning/tests/test_legacy_fixture_boundaries.py
python -m unittest planning.tests.test_fixture_correction_runtime
cd ~/fixture-relocation-scan && python3 tools/funnel_smoke.py      # viewpoint-planner tuning sanity, ~4 s
# MuJoCo phase-3 simulation of the correction (no rig):
~/Fabrica-pdz/scripts/live_fixture_relocation/04_mujoco_corrected_plan.sh --viewer --realtime
```

### 6.8 Shutdown

Same as [§5.5](#55-shutdown), plus: Ctrl-C terminal C (MoveIt) and terminal D (grippers), and
`tmux kill-session -t mv_host_realsense` for the cameras.

---

## 7. Failure modes

Sources:

- the bringup package's `docs/` and `handoff_docs/` (2026-09-01 → 09-14);
- Fabrica `docs/` and the scripts README;
- `servo_gripper` and RealSense notes;
- the Desktop handoffs;
- the 293 run logs in `$FIX/relocation_runs/` (2026-09-07 → 2026-09-15).

**Last logged real-robot runs:** flow B (relocation) on 2026-09-15; flow A (open loop) on 2026-09-28. The executor logs in `~/.ros/log` hold 43 open-loop runs (21 on 2026-09-15, 22 on 2026-09-28); 27 executed all arm motions and then aborted at a final gripper park close (see the gripper table below).
**Status:** **OPEN** = not fixed · **FIXED** = fix applied and seen working on the rig · **FIXED\*** = fix coded but not yet confirmed on the rig · **MITIG** = operational workaround only · **DESIGN** = intended behaviour.
**Flow:** A = open-loop, B = relocation.

### 7.0 What ended the last real runs (2026-09-15)

The three corrected-plan runs on 2026-09-15 (08:32, 08:42, 08:55; `--gripper`, `--time-scale 1`,
no `--yield`) all ended part-way through the plan. **The cause was that no good plan existed for
the relocated fixture.**

- The relocation was large: a correction of about **−3.5 cm / −11.2 cm / 8.2°** is still on disk, and the Desktop summary records about −3.3 / −15.0 cm / 10.4°. That is at or beyond the old 15 cm limit.
- For **part 4**, the corrected grasp lands on a **different wrist IK branch** from the nominal continuation, with a wrist swing of 145–192°. RRT-Connect needed 60–65 s to bridge it, and the result was not usable.
- The 08:32 run shows lbr_two **43° away from its last command** (`seam anchor = measured pose: arm is 43.2 deg from the last commanded config`), followed by a 39° blended jump. The arm had stopped tracking a goal; a cabinet stop is the likely cause (§7.6).
- Earlier attempts (2026-09-10 → 09-14) failed in the patcher before any motion:
  - `corrected pickup IK failed for part N (hold arm): no pose-accurate, in-bounds solution … refusing to patch` (4×)
  - `lift-to-continuation plan failed for part N (move arm)` (2×)
  - `N cm hover IK branch drift for part N` (2×)
  - `FAIL: correction exceeds the patcher bounds` (2×, before the bounds were disabled)

**What to do:**

- Keep the fixture close to its nominal pose. Corrections of a few centimetres and a few degrees are the case that has been tested.
- For large relocations, **re-plan offline in Fabrica** for the new fixture pose. Don't patch.
- The open fix is a least-motion / same-IK-branch guard on lift → continuation; see `~/Desktop/patcher_parallelization_multiprocessing_handoff_2026-09-14.md`.

### 7.1 Rig bringup and FRI

| # | Symptom (log text) | Cause | What to do | Status | Flow |
|---|---|---|---|---|---|
| 1 | `LBR left COMMANDING_ACTIVE. Please re-run lbr_bringup`: one arm (usually the right) drops out of commanding during bringup | Not confirmed. The ZED was ruled out (`--realsense-only` still drops). Main suspect: the `realsense_2` USB on the right wrist re-enumerating and starving the FRI real-time thread on the same host. | `sudo cpupower frequency-set -g performance`; isolate with `--rs1-only` / `--rs2-only`; check the right-wrist USB cable; restart bringup. In flow A, don't run the cameras at all. | **OPEN** | B (A if cameras run) |
| 2 | `controller desired is X deg from measured at startup; refusing this stale anchor`, or `no joint_trajectory_controller/state received after 3 s`; or a protective stop on the first goal | JTC `state.desired` is stale (left over from an earlier run, scan, or the arm being moved by hand) | Cycle the JTC (§5.4). Flow B does this automatically; **flow A needs it done by hand.** | FIXED (guard) | A, B |
| 3 | Lurch or Level-1 stop on the very first move | The bridge from the measured pose to the plan start is ~20–27° on A2, starting from a standstill | Flow B re-seeds the start with a 2.5 s ramp (`RESEED_START=1`). In flow A, run the re-seed by hand (§5.4) or drive the arms near the start pose first. | FIXED\* (B) | A, B |
| 4 | `joint_trajectory_controller action server not available after Ns`, or `goal rejected by the controller` | Bringup not up, JTC not active, or wrong `--robot-name` | Check `ros2 control list_controllers -c /lbr_dual_arm/controller_manager` | MITIG | A, B |
| 5 | `ros2_control_node` dies with `Invalid command.` / `Velocity not in limits for joint …` (lbr_fri_ros2 `CommandGuard`) | Commanded step faster than the URDF velocity limit | Velocity blending at 30 % of v_max is built in. **Don't raise the URDF limits.** Restart bringup. | FIXED (known causes) | A, B |

### 7.2 Cameras (flow B)

| # | Symptom | Cause | What to do | Status |
|---|---|---|---|---|
| 6 | `dmesg`: `can't set config #1, error -71`; `rs-enumerate-devices`: "No device detected" | Old `librealsense2-dkms` `uvcvideo` patch on kernel 6.8, plus old D405 firmware | Firmware 5.17.0.10, reseat the camera (`~/Desktop/Realsense_fixes.md`) | FIXED 2026-09-05 |
| 7 | The `realsense_2` D405 (right arm) drops off USB as soon as streaming starts | Unknown: driver stack or hardware | A full software wipe was done (`~/Desktop/realsense_clean_wipe_20260905.md`). Next steps: clean install without dkms, then swap cable and port, and RMA if it still drops. | **OPEN** |
| 8 | `no image on /realsense_X/… -- camera not connected/publishing`, then `skipping the <arm> scan sequence` | Camera not publishing | Designed fallback: with one camera, 03 makes a single-arm correction; with none it aborts (`no board pose captured for either arm`) | DESIGN |
| 9 | `flange pose is stale` (throttled) | `hardware.launch.py` not running, so the wrist-camera TF is missing | Start terminal B before terminal A | MITIG |
| 10 | `TimeoutError: no ArUco lock-on within Ns` (8× in logs) | Board not visible from the viewpoints, or a low camera frame rate | Check image rate ≥ 25 Hz, lighting, and that the board is in view; re-run 01/02 | MITIG |

### 7.3 Grippers

| # | Symptom | Cause | What to do | Status | Flow |
|---|---|---|---|---|---|
| 11 | `/{left,right}/gripper_controller/<svc> not available` (executor exits at startup) | Gripper node not running, or this shell lacks the gripper DDS env | `source ~/gripper/ros2/servo_gripper/setup_gripper_env.sh` in **every** shell; start `dual_grippers.launch.py` | MITIG | A, B |
| 12 | `OSError: [Errno 16] Device or resource busy: '/dev/serial/by-id/usb-1a86_…'`, or `ERR gripper node did not start` | Two gripper nodes are fighting over one serial adapter (for example terminal D and a node started by a script) | Run only one gripper node. Check with `ros2 node list`; kill stray `open_close_node` processes. | MITIG | A, B |
| 13 | `position command rejected: run ~/calibrate first` / `home with ~/open first`, or `did not settle within 30s` | The node was restarted and has no multi-turn zero | The executor only opens the grippers at startup; it does **not** call `~/calibrate`. Call it by hand (`ros2 service call /left/gripper_controller/calibrate std_srvs/srv/Trigger`, same for `/right`). When starting by hand, pass `*_initial_endpoint:=open` only if the gripper really is open. | MITIG | A, B |
| 14 | `close … settled: state='stopped'` instead of `'holding'` (empty grasp) | Missed part or gripper hardware fault | **The executor doesn't check the grasp.** It carries on with an empty gripper. Watch every grasp and E-stop if one is missed. | **OPEN** | A, B |
| 15 | Holder re-grip drags the assembly; a part is nudged during a pre-shape `open` with ratio < 0.98 | Plan-side: the holder `open` only cracks the jaws by a few mm, and `open_ratio` 0.3 is about 70 % closed | Fixed only for the old fixture. Needs a fix in the Fabrica planner. | **OPEN** | A, B |
| 16 | `servo communication error`, `servo protection 0x..; reset retry`, `serial reconnect n/N`, `premature stall` | USB or serial problem, or overload | Retries are built in. Check the adapters (left `…5B3D047592`, right `…5B3D044069`): **swapping the cables swaps the roles and the calibrations.** | MITIG | A, B |
| 17 | Part falls when the run is aborted | On any exception or Ctrl-C the executor calls `~/stop` on both grippers, which drops the holding torque | Expected. Keep the area under the carry path clear. | DESIGN | A, B |
| 17b | Every run that completes the plan ends with `run aborted (RuntimeError)`; the gripper logs `closing failed: unconfirmed stall` | A final park close (`~/close`) stalls before the end stop and the executor aborts. Happens after all assembly motion (all 27 complete runs of 15 and 28 Sept). | Treat a run that ends here as complete; cause not yet found. | **OPEN** | A |

### 7.4 Fixture scan and lock-on (flow B)

| # | Symptom | Cause | What to do | Status |
|---|---|---|---|---|
| 18 | `traj[0] is > 1.0 deg from the live <arm> arm -- stale lead-in` | The arm moved between viewpoint planning and execution | Cycle the JTC and re-run the same script (`SEAM_TOL_DEG` overrides the threshold) | FIXED (guard) |
| 19 | RESULT `reproj_err_px` in REVIEW (1.0–1.5 px) or FAIL (≥ 1.5 px) | Poor lock-on | Re-run. If only the yaw is noisy, use `ZERO_YAW=1` in 03. | MITIG |
| 20 | `viewpoint planner wrote no …json`; `[move] CHOMP planning failed`; `straight-line clear of collision but interior wp … TCP z < …` | Too few IK-feasible viewpoints, or CHOMP used up its reselection budget. A known bug drops the source viewpoint instead of the destination when a segment between viewpoints fails. | Raise `workspace_filter.max_tcp_base_dist_m` in `config/viewpoint_planner.yaml` first; check offline with `tools/funnel_smoke.py` | **OPEN** (bug) |
| 21 | Protective stop while the idle arm parks during a scan | Scan motion too fast for the cabinet impedance | Keep `JTC_TIME_SCALE=4` | MITIG |
| 22 | `compute_ik not available after Ns -- is the namespaced move_group up?` (5×) | Terminal C not running | Start `move_group_ns.launch.py mode:=hardware use_cartesian_impedance:=true` | MITIG |
| 23 | The fixture moves during the run and later pickups miss | The correction is one-shot; nothing tracks the fixture live | Screw the fixture down; re-scan after any bump | **OPEN** |
| 24 | One bad arm estimate spoils the correction | `combine_into_correction` averages both arms equally, with no weighting by reprojection error | Review the per-arm `dx`/`dy`/`dyaw` at the gate | **OPEN** (design) |
| 25 | Wrong aim or pose offset that no setting explains | `FLANGE_TO_FINGERTIP_M = 0.1505` (pure +Z) has never been checked against CAD; the hand-eye extrinsics may be stale (Masterthesis-vision has 29 uncommitted files) | Recalibrate (§6.2) | **OPEN** |

### 7.5 Combine, patch and validate (flow B)

| # | Symptom | Cause | What to do | Status |
|---|---|---|---|---|
| 26 | No usable corrected plan for a large relocation (see §7.0) | IK branch change at a pickup | Re-plan offline, or move the fixture back toward nominal | **OPEN** |
| 27 | Very large corrections are accepted | Patcher magnitude bound set to `inf` (Fabrica commit `e38d4f1 demo`); the pickup drift guard is 300° (combined L2 over 7 joints) | Review at the `[1/4]` gate; consider restoring 15 cm / 30° | **OPEN** |
| 28 | Collision between the corrected path and the fixture, other parts, or the parked arm | The patch is checked only against the robot and workcell, not the full scene; the RRT/STOMP blend fallback skips scene meshes | Do an arm-only run at `EXEC_TIME_SCALE=2.5` first and watch it | **OPEN** (Task 7) |
| 29 | IK knot rejected (> 2° single-joint step, or inverse condition < 0.02) | Corrected local lift passes near a singularity or a branch change | Fails closed by design. Choose another pickup candidate (`INTERACTIVE_MOVEIT=1`). | DESIGN |
| 30 | `blending oversized jump before waypoint N … stretching` near liftoff | Splice from hover to the rest of the lift | Fixed with `_bridge_lift_seam`; no new bag recorded yet | FIXED\* |
| 31 | `correction report status is …`, `corrected motion hash does not match`, `one or more pickup validations … failed`, `execution scratch already exists` | Partial, stale or reused scratch directory | Fails closed by design. Use a fresh `SCRATCH` and re-run 03. | DESIGN |
| 32 | `motion semantics hash mismatch for planning/legacy_fixture_boundaries/plumbers_block_new_3.json` | `motion.pkl` in the plan directory no longer matches its semantics manifest (likely after the 5 mm Pb_top press-down edit; `motion.pkl.prepressdown_bak` exists) — not checked | Regenerate the manifest, or restore the matching `motion.pkl` | MITIG |
| 33 | The candidate shown in RViz was never actually approved by anyone | `[2/6]` auto-accepts the top candidate by default | Use `INTERACTIVE_MOVEIT=1` on first runs | DESIGN |
| 34 | Patch step takes 80–110 s | Patcher runtime; `--parallel` saves about 25–30 % | Wait. `BrokenProcessPool` handling in `--parallel` is untested. | **OPEN** |
| 35 | `ModuleNotFoundError: No module named 'mpmath'` / `No backends available for boolean operations` | Conda env incomplete | Recreate from `environment-kuka-pdz8.yml` | MITIG |

### 7.6 Executor motion and cabinet protective stops

| # | Symptom | Cause | What to do | Status | Flow |
|---|---|---|---|---|---|
| 36 | Level-1 stop on a goal seam, especially the post-grasp carry. Telltale: `/joint_states` frozen while the JTC desired keeps playing. | Point 0 was re-anchored on the null-space-drifted measured pose, giving a one-cycle 1–2° step (bag `rosbag2_2026_09_01-15_12_58`) | Keep `--seam-anchor commanded` (the default). Expect `seam anchor = last commanded config … no seam step` in the log. | FIXED | A, B |
| 37 | **After a cabinet stop the executor keeps going**; `seam anchor = measured pose: arm is 43 deg …` on the next entry | There is no feedback watchdog (removed at the user's request, 2026-09-14). `--divergence-tol-deg` can't fire because the feedback is frozen. | **Ctrl-C the executor immediately**, re-enable on the smartPad, cycle the JTC, then restart the plan from the beginning | **OPEN** (by decision) | A, B |
| 38 | Tracking dips or stops while carrying a heavy part | The grasped payload deflects the cabinet impedance spring; there is no payload compensation | Use `--time-scale` 1.5–2.5. A real fix needs per-part load data or WRENCH/TORQUE command mode. | **OPEN** | A, B |
| 39 | `spline acceleration limiting did not converge; trajectory not sent`, `non-finite quintic acceleration`; warnings `stretched N segment(s) beyond 1.5x/2x` | The exact-spline limiter at 7.5 rad/s² (`config/trajectory_timing.yaml`). The warnings are normal. | Errors mean a bad plan segment; inspect it in Fabrica | FIXED (limiter) | A, B |
| 40 | `trajectory execution failed (error_code=-4)` (`PATH_TOLERANCE_VIOLATED`), or a goal miss over 10° | The arm is blocked or collided, or a cabinet stop | Stops the plan under `--on-failure raise`. Find the cause before re-running. | DESIGN | A, B |
| 41 | `GOAL_TOLERANCE_VIOLATED` → `goal tolerance not met (impedance control, expected) -- continuing` | The arm is compliant | Harmless when the miss is ≤ `--divergence-tol-deg` | DESIGN | A, B |
| 42 | Diagnosing any cabinet stop | — | Read the smartPad log for the monitoring function and the axis. If it is an application-level limit (`setMaxPathDeviation`, `setMaxControlForce`, stiffness), change the Java app; that needs no safety acceptance. If it is a safety-configuration threshold, it needs a new checksum and acceptance. The ROS caps in `SAFETY_TUNING.md` **don't apply** to cabinet impedance. | — | A, B |

### 7.7 Force yielding (`--yield`)

| # | Symptom | Cause | What to do | Status |
|---|---|---|---|---|
| 43 | `ImportError: --yield requires PyKDL and kdl_parser_py` (run of 2026-09-10) | `ros-humble-kdl-parser-py` not installed | Fixed: falls back to the bundled `plumbers_block_kdl_parser.py` (import checked 2026-12-14). `python3-pykdl` is still required. | FIXED |
| 44 | `robot_description not received within N s; cannot build yielding Jacobians`; `KDL chain … has N joints; expected 7` | `/lbr_dual_arm/robot_description` missing or not transient-local; wrong chain names | Check bringup is up (§5.4 preflight); check the KDL chains in `fri_cartesian_impedance_yielding.yaml` | MITIG |
| 45 | `external force stale/missing for >Xs; yield request forced to zero` | `*_estimated_ft_sensor` not on `/lbr_dual_arm/dynamic_joint_states`. It depends on the **uncommitted** change to `lbr_system_interface.xacro`. | Check the preflight; the arm then runs rigidly (safe) | MITIG |
| 46 | Arm yields the wrong way | `force_sign` convention | Flip `force_sign` in the YAML | MITIG |
| 47 | `yielding suppressed: Jacobian sigma_min=… < guard` | Near a singularity | The offset decays smoothly; this is expected | DESIGN |
| 48 | `RuntimeError: yielding stream divergence: <joint> commanded-measured X deg > 10 deg` | Contact or jam during an insert phase | Aborts by design. Check the insertion. | DESIGN |
| 49 | Little real-rig experience | The 2026-09-28 runs used `--yield`, but it never acted: this plan names its insertions `assembly`, not `insert` (one earlier attempt crashed on #43) | First run: arm-only, `--time-scale 2.5`, conservative `--yield-max-offset-mm`. Yielding only acts on phases whose description contains `insert`. | **OPEN** (qualification) |

### 7.8 Environment, build and selecting the plan

| # | Symptom | Cause | What to do |
|---|---|---|---|
| 50 | Executor runs `plumbers_block_old` | `active_plan` in `plan_selection.yaml` is still `plumbers_block_old` | Always pass the plan directory positionally or with `--plan plumbers_block_new`; check the banner |
| 51 | `plan:=…` given to `ros2 run` → error | It is a launch-file argument | Use `--plan` with `ros2 run` |
| 52 | `--yield` fails, or Python modules are missing, in a conda shell | The conda Python shadows the ROS Python | Don't activate conda in the executor shell (the wrapper handles conda itself) |
| 53 | `OSError: Read-only file system: ~/.ros/log/…` | Sandboxed or read-only shell | Run from a normal terminal, or set `ROS_LOG_DIR` |
| 54 | `cartesian_impedance_controller` doesn't compile (`'ImpedanceTarget' has no member named 'damping'`) | Work in progress in `kuka_lbr_control`; not on the cabinet-impedance path | `colcon build --packages-skip cartesian_impedance_controller`, or ignore |
| 55 | `hardware.launch.py` error about `/home/pdzuser/Masterthesis-vision` on a new machine | Hard-coded path | Clone it to that path, or remove the `camera_scene_publisher` action |

---

## 8. Appendix: stale or contradictory documentation

These are things to fix in the archive. When a document and the code disagree, **this
tutorial follows the code.**

**`kuka cell submission/` files**

- `ARCHIVE_GAPS.md` #1 says `~/fixture-relocation-scan` is not a git repo. It is now on GitHub (`LucasG2001/fixture_relocation_scan`, clean).
- `ARCHIVE_GAPS.md` #6 lists `mv_launch` as tracked only in the outer workspace repo. It has its own repo, `LucasG2001/mv_launch`.
- `HANDOFF.md` lists `kuka_lbr_control` as clean. It has 1 unpushed commit.

**Bringup package docs**

- `QUICKSTART.md` links `fri_cartesian_impedance_plan_executor_node.md` and `plan_executor_node.md` in the package root. They are in `docs/`.
- `plan_selection.yaml`, entry `plumbers_block_new`: the description says `kuka_pdz8_pb_aruco`, but `log_dir` is `kuka_pdz8_cm_aruco/plumbers_block_new_3`. There is no plan entry called `plumbers_block_new_3`.
- `fri_cartesian_impedance_plan_executor_node.md`, `GOAL_TOLERANCE_VIOLATED`:
  - It says this is "always tolerated, 6D residual logged".
  - The code tolerates it only within `--divergence-tol-deg`.
  - The residual is joint-space only.
- `FINDINGS_command_path_and_jump_2026-09-01.md` and `plan_executor_node.md` still say `--seam-anchor commanded` was "not run on the rig". It is the fix in use.
- `SAFETY_TUNING.md` calls the ROS-side caps "implemented". The controller that carries them doesn't build, and they don't apply to cabinet impedance.

**Fabrica docs**

- **Patcher bounds:** the relocation handoff, the test protocol and the execution-order doc §13 say the patcher refuses corrections beyond 15 cm / 30°. The code has `inf`.
- **Drift guard:** the execution-order doc §19.1 says "abort > 25°". The code uses 300°.
- **`FIXTURE_CLEAR_MARGIN_CM`:** the Desktop summary says it changed 5.0 → 2.0. The code has 5.0.
- **Lock-on viewpoints:** the execution-order doc §12 says viewpoint 0 only. The scripts keep 7.
- **Executor:**
  - The test protocol (2026-09-06) says position control with `hardware_plan_executor_node`.
  - The relocation handoff says `plan_executor_node`.
  - What actually runs is `fri_cartesian_impedance_plan_executor_node` in `CARTESIAN_IMPEDANCE_CONTROL`.
- **Gripper terminal D:** the docs variously call it required, not needed, or "start once, leave running" (`_lib.sh`). In practice the scripts use a running node, or start their own if none is found.
- **Broken link:** `live_fixture_relocation_handoff.md` links `live_fixture_relocation_quickstart.md` (lowercase). The file is `_QUICKSTART.md`.

---

## 9. Summary and next actions

**Where things stand (2026-12-14).**

- Both flows are fully scripted. The executor, the yield fallback parser and all GitHub remotes were checked.
- **Flow A** (open-loop) has the fewest dependencies and is the recommended demo when the fixture is at its nominal pose.
- **Flow B** (relocation) works end-to-end for small corrections. The last real runs (2026-09-15) failed because no good corrected plan existed for a large relocation (§7.0).
- `--yield` has not yet been qualified on the rig (§7.7 #49).

**Before the next real-robot run**

1. Fill in the `[FILL IN]` cabinet values in §4.3.
2. Put the fixture at its nominal pose, or within a few cm / degrees of it. For anything larger, re-plan offline in Fabrica.
3. Do a qualification run in this order:
    1. Flow A, arm only, `--time-scale 2.5`.
    2. Add `--gripper`.
    3. Add `--yield` with a conservative `--yield-max-offset-mm`.
    4. Lower to `--time-scale 1.0`.
4. Decide whether to restore the patcher bound (15 cm / 30°, §7.5 #27). Also decide whether to bring back a feedback watchdog that notices cabinet stops (§7.6 #37).
5. Keep the cameras off during flow A to avoid the FRI `COMMANDING_ACTIVE` drop (§7.1 #1).

**Before archiving the code** (details in `ARCHIVE_GAPS.md`, corrected in §8)

1. Commit and push `lbr_dual_arm` (~25 files) and `lbr_description` (`lbr_system_interface.xacro`, which `--yield` needs). Then fork `lbr_fri_ros2_stack` and push `humble` with the new submodule pointers.
2. Push Fabrica-pdz `kuka-learning-port`. Archive `logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/` (~142 MB) with Git LFS or as a release asset.
3. Commit and push `Masterthesis-vision` (with the current extrinsics) and `gripper`.
4. Split `pdz_gripper_description` and `plumbers_block_description` out of the outer workspace repo.
5. Pin every repo at the commits in §2, in a `.repos` file.

