# KUKA dual-arm cell: plumbers-block demo, open-loop plan only

**Operator tutorial and software reference (flow A only)**
State of the code checked on 2026-12-15. This is the open-loop version of `TUTORIAL.md`. It
leaves out the live fixture relocation (flow B) and every package that only flow B needs.

This document covers the real-robot run of the plumbers-block assembly (plan
`plumbers_block_new_3`) on two KUKA LBR iiwa 7 arms. Each arm runs **KUKA's own Cartesian
impedance controller on the Sunrise cabinet**, while ROS streams joint-position setpoints over
FRI. The offline Fabrica plan is replayed **exactly as it was planned**, with the servo grippers
(`--gripper`) and force yielding on the insertion phases (`--yield`).

**Requirement:** the ArUco fixture must sit at the pose the plan was made for
(`fixture/nominal_world_pose.json` in the plan directory). Nothing in this flow measures the
fixture. If it may have moved, use flow B in `TUTORIAL.md`.

> Values marked **`[FILL IN]`** are not recorded anywhere in the code or docs. The operator
> must fill them in.

---

## Contents

1. [Do we need any vision packages?](#1-do-we-need-any-vision-packages)
2. [Software packages and what they do](#2-software-packages-and-what-they-do)
3. [Repositories and GitHub links](#3-repositories-and-github-links)
4. [One-time setup](#4-one-time-setup)
5. [Running the open-loop plan](#5-running-the-open-loop-plan)
6. [Failure modes](#6-failure-modes)
7. [What could not be reconstructed on the analysis machine](#7-what-could-not-be-reconstructed-on-the-analysis-machine)
8. [Summary and next actions](#8-summary-and-next-actions)

---

## 1. Do we need any vision packages?

**No vision software is used in the open-loop flow.** One package with "realsense" in its name
must still be installed, because the robot model needs it to build.

| Package | Needed? | Evidence |
|---|---|---|
| `realsense2_description` (apt `ros-humble-realsense2-description`) | **Yes, but URDF/meshes only.** No driver, no camera. | `pdz_gripper_description/urdf/pdz_gripper_macro.xacro:3` has an unconditional `<xacro:include filename="$(find realsense2_description)/urdf/_d405.urdf.xacro"/>`, and `lbr_dual_arm.xacro` always includes that macro. Running xacro with the package hidden fails with `PackageNotFoundError: package 'realsense2_description' not found` (tested 2026-12-15), so `hardware.launch.py` cannot build `robot_description` without it. |
| `realsense2_camera`, librealsense SDK, `librealsense2-dkms` | **No** | Nothing in the open-loop path starts a camera driver. |
| `mv_launch`, `zed-ros2-wrapper`, `zed-ros2-interfaces`, ZED SDK | **No** | Only used by `launch_host_realsense.sh` (flow B). |
| `~/Masterthesis-vision` (cameras, extrinsics, `publish_camera_scene_objects`) | **No** | See the note below. The URDF does not read its extrinsics either: the camera offsets in `lbr_dual_arm.xacro` / `y_gripper.xacro` / `pdz_gripper_macro.xacro` are hard-coded numbers; Masterthesis-vision appears only in comments. |
| `~/fixture-relocation-scan` (ArUco detection, OpenCV) | **No** | Flow B only. |
| MoveIt at run time (`move_group`, `compute_ik`) | **No** | The executor sends `FollowJointTrajectory` goals straight to the JTC. |
| OpenCV / `cv2` | **No** | Not imported by the executor, its base class, `plan_selection.py`, `trajectory_timing_config.py`, `quintic_trajectory.py` or `plumbers_block_kdl_parser.py`. |
| Conda env `fabrica-kuka-pdz8` / Fabrica code | **No** (unless you use the optional start re-seed, §5.4) | `motion.pkl` unpickles with plain numpy: only `numpy.dtype` and `numpy.core.multiarray.scalar` are referenced (checked on all local KUKA plans). |

What the executor imports (`fri_cartesian_impedance_plan_executor_node.py` and
`plan_executor_node.py` at `lbr_dual_arm_pdz` commit `46f6b9d`): `rclpy`, `numpy`, `yaml`,
`control_msgs`, `trajectory_msgs`, `sensor_msgs`, `std_msgs`, `std_srvs`,
`ament_index_python`; and, **only with `--yield`**, `PyKDL` plus `kdl_parser_py` or the bundled
`plumbers_block_kdl_parser.py`. `scipy` and `ros_gz_interfaces` are imported lazily and only
for Gazebo.

**The one vision action in `hardware.launch.py`.** Once the JTC is active, the launch file
runs `python3 -m src.calibration.publish_camera_scene_objects --dual-arm` with
`cwd=/home/pdzuser/Masterthesis-vision`
(`lbr_dual_arm_bringup/launch/hardware.launch.py:18`, `:154-165`). It only publishes camera
collision boxes for MoveIt, which the open-loop flow doesn't use.

- If the checkout is **present**, it runs and does no harm.
- If it is **missing**, ROS 2 Humble's `launch` catches the start failure
  (`launch/actions/execute_local.py:550-563`). It logs
  `exception occurred while executing process` and the rest of the launch keeps running. The
  robot and the controllers are already up at that point. **This error is expected in the
  open-loop flow and can be ignored.**
- Cleaner fix for the archive: put the action behind a launch argument (for example
  `camera_scene:=false`) or remove it.

**Keep the cameras off.** Besides not being needed, a running right-wrist RealSense is the main
suspect for one arm dropping out of `COMMANDING_ACTIVE` (§6 #1).

---

## 2. Software packages and what they do

### 2.1 Signal path at run time

```
Fabrica-pdz plan directory (motion.pkl), used as-is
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

### 2.2 What is needed

✔ = used at run time ◐ = needed only so the code builds or `rosdep` resolves, not used

| Component | Need | Role |
|---|:-:|---|
| **`lbr_dual_arm_pdz_bringup`** | ✔ | `fri_cartesian_impedance_plan_executor_node`: replays `motion.pkl` on the combined JTC, with `--yield` and `--gripper`. Also `plan_executor_node.py` (waypoint timing, exact-spline acceleration limiter, seam anchoring, gripper interface), `config/plan_selection.yaml`, `config/fri_cartesian_impedance_yielding.yaml`, `config/trajectory_timing.yaml`, and `plumbers_block_kdl_parser.py` (URDF→KDL fallback when `kdl_parser_py` is not installed). |
| **`lbr_dual_arm_bringup`** | ✔ | `hardware.launch.py`: `robot_state_publisher`, `ros2_control_node` in namespace `/lbr_dual_arm`, `joint_state_broadcaster`, then the combined `joint_trajectory_controller`. |
| `lbr_dual_arm_description` | ✔ | `lbr_dual_arm.xacro`, `dual_arm_controllers.yaml`, `lbr_{one,two}_system_config.yaml` (FRI ports 30200/30201, `client_command_mode: position`, `estimated_ft_sensor` enabled). |
| `pdz_gripper_description` | ✔ | PDZ Slim gripper and D405 URDF and meshes. |
| `realsense2_description` (apt) | ✔ | D405 URDF macro included by `pdz_gripper_description` (§1). |
| `lbr_description` (fork, submodule) | ✔ | iiwa 7 URDF and `lbr_system_interface.xacro`, which wires the FRI hardware plugin and the estimated F/T sensor that `--yield` reads. |
| `lbr_bringup` | ✔ | `LBRROS2ControlMixin` launch helpers. |
| `lbr_ros2_control` | ✔ | ros2_control `SystemInterface`. Publishes `lbr_{one,two}_estimated_ft_sensor` on `/lbr_dual_arm/dynamic_joint_states`, the force source for `--yield`. |
| `lbr_fri_ros2`, `lbr_fri_idl` (`fri-1`), `fri` (SDK 1.15) | ✔ | FRI client, UDP loop, state machine, `CommandGuard`. |
| **`~/gripper` → `ros2/servo_gripper`** | ✔ (for `--gripper`) | `open_close_node`, `dual_grippers.launch.py` (`/left`, `/right`), `setup_gripper_env.sh`. Needs only `rclpy`, `std_srvs`, `std_msgs`, `control_msgs`; the serial port is driven through `termios`, no pyserial. |
| **Fabrica plan directory** `logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/` | ✔ | `motion.pkl`. The Fabrica **code** is not needed. |
| `python3-pykdl` | ✔ (for `--yield`) | Jacobian and IK for the yield layer. |
| `lbr_dual_arm_moveit_config` (+ `moveit_msgs`, `shape_msgs`) | ◐ | `exec_depend` of `lbr_dual_arm_bringup`. Not used at run time. |
| `plumbers_block_description`, `kuka_lbr_control` (`cartesian_impedance_controller`) | ◐ | Gazebo-only `exec_depend`s of `lbr_dual_arm_pdz_bringup`. |
| `python3-torch`, `ros_gz_sim`, `ros_gz_bridge`, `ros_gz_interfaces` | ◐ | `exec_depend`s of `lbr_dual_arm_pdz_bringup` for the RL executor and Gazebo. Not used here. |

**Not needed:** `~/Masterthesis-vision`, `~/fixture-relocation-scan`, `mv_launch`,
`realsense2_camera`, librealsense, ZED wrapper and SDK, MoveIt `move_group`, conda, the
Fabrica-pdz code (§5.4 has the one optional exception), `run_corrected_plan.sh`,
`move_group_ns.launch.py`.

### 2.3 System packages (ROS 2 Humble, apt)

`controller_manager`, `joint_trajectory_controller`, `joint_state_broadcaster`,
`robot_state_publisher`, `xacro`, `control_msgs`, `trajectory_msgs`, `std_srvs`,
`realsense2_description`, `python3-pykdl`, `python3-numpy`, `python3-yaml`.
`ros-humble-kdl-parser-py` is optional; `--yield` falls back to the bundled parser.

---

## 3. Repositories and GitHub links

*State* is the rig PC's checkout compared with its GitHub remote, taken from `TUTORIAL.md`
§2 (checked 2026-12-14), plus the remote checks on 2026-12-15 noted below.

| Repo (local path on the rig) | GitHub | Branch | Rig commit | State |
|---|---|---|---|---|
| `franka_ros2_ws/src/lbr_fri_ros2_stack` | <https://github.com/lbr-stack/lbr_fri_ros2_stack> | `humble` | `c9a7c8e` | **No fork yet.** Five local commits and the submodule pointers exist only on the rig PC. |
| ↳ `lbr_demos/lbr_dual_arm` (`lbr_dual_arm_bringup`, `_description`, `_moveit_config`, `_pdz_bringup`) | <https://github.com/LucasG2001/lbr_dual_arm_pdz> | `main` | `46f6b9d` | `46f6b9d` is on GitHub (confirmed 2026-12-15) and contains the executor. **~25 uncommitted changes on the rig** (executor sources, launch files, xacro, SRDF). |
| ↳ `lbr_description` (submodule) | <https://github.com/LucasG2001/lbr_description_pdz> | `main` | `e6e595c` | Pushed (confirmed 2026-12-15). 1 uncommitted file (`lbr_system_interface.xacro`, the F/T sensor wiring). |
| `franka_ros2_ws/src/lbr_fri_idl` | <https://github.com/lbr-stack/lbr_fri_idl> | `fri-1` | `e422bff` | Clean upstream. |
| `franka_ros2_ws/src/fri` | <https://github.com/lbr-stack/fri> | `fri-1.15` | `dc7d613` | Clean upstream. |
| `franka_ros2_ws` (outer repo; holds `pdz_gripper_description`, `plumbers_block_description`) | <https://github.com/LucasG2001/serl_franka_ros2_controllers> | `main` | `1a5b370` | 8 unpushed commits, ~3,600 uncommitted paths. These packages have no repo of their own yet. |
| `franka_ros2_ws/src/kuka_lbr_control` | <https://github.com/LucasG2001/kuka_lbr_control_pdz> | `main` | `3ab26e7` | Gazebo-only (◐). 1 unpushed commit. |
| `~/Fabrica-pdz` (**plan data only**) | <https://github.com/JulienCasalini/Fabrica-pdz> | `kuka-learning-port` | `e38d4f1` | **Branch not on GitHub** (remote still has only `main` and `dual-arm-kuka`, confirmed 2026-12-15). The plan directory (~142 MB) is git-ignored and exists only on the rig PC. |
| `~/gripper` | <https://github.com/chriswe12/gripper> | `new_gripper` | `c679b01` | Remote `new_gripper` is at `c679b01` (confirmed 2026-12-15). 9 uncommitted files on the rig. |

Dropped from the full tutorial because flow A doesn't need them: `Masterthesis-vision`,
`fixture-relocation-scan`, `mv_launch`, `zed-ros2-wrapper`, `zed-ros2-interfaces`.

---

## 4. One-time setup

### 4.1 Expected layout on disk

```
~/franka_ros2_ws/                     ROS 2 workspace (colcon)
~/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/   plan directory (only motion.pkl is read)
~/gripper/ros2/                       servo_gripper workspace
```

The plan directory can live anywhere; you pass it to the executor as a positional argument.
Only `motion.pkl` is read (`traj.npy` is only for Gazebo held-part visualisation).

### 4.2 Build

```bash
# ROS workspace
cd ~/franka_ros2_ws
source /opt/ros/humble/setup.bash
sudo apt install ros-humble-realsense2-description python3-pykdl     # URDF meshes + --yield
rosdep install --from-paths src/lbr_fri_ros2_stack --ignore-src --recursive -y
colcon build --symlink-install
source ~/franka_ros2_ws/install/setup.bash
ros2 run lbr_dual_arm_pdz_bringup fri_cartesian_impedance_plan_executor_node --help   # smoke test

# Servo gripper (its own colcon workspace)
cd ~/gripper/ros2 && source /opt/ros/humble/setup.bash && colcon build --symlink-install
```

No conda env, camera drivers or vision repos need to be installed.

**Leaner build (not tested).** To avoid pulling in Gazebo, torch and MoveIt through `rosdep`,
skip the keys that are only ◐ in §2.2. colcon tolerates `exec_depend`s that are not in the
workspace. Those packages are still listed as dependencies, so check that
`hardware.launch.py` and the executor start.

```bash
rosdep install --from-paths src/lbr_fri_ros2_stack --ignore-src --recursive -y \
  --skip-keys "python3-torch ros_gz_sim ros_gz_bridge ros_gz_interfaces cartesian_impedance_controller plumbers_block_description lbr_dual_arm_moveit_config"
```

### 4.3 Robot and network (KUKA side)

| | Left arm | Right arm |
|---|---|---|
| ROS name / plan role | `lbr_one` / **hold** | `lbr_two` / **move** |
| Controller IP | `192.170.10.2` | `192.170.20.2` |
| FRI port (`LBRServer` app) | `30200` | `30201` |
| Gripper namespace | `/left` | `/right` |
| Gripper serial adapter | `usb-1a86_…5B3D047592` | `usb-1a86_…5B3D044069` |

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

### 4.4 Placing the fixture

The open-loop plan assumes the fixture is exactly at `fixture/nominal_world_pose.json`.
Nothing in this flow checks that.

- How the fixture is located on the table (dowel pins, stops, marked outline): **`[FILL IN]`**
- Tolerance the plan tolerates without patching: not measured. Flow B was tested with
  corrections of "a few cm and a few degrees", so treat anything beyond about 5 mm / 1° as
  untested in open loop.

---

## 5. Running the open-loop plan

Three terminals. **Source the gripper environment first in every terminal.** It sets
`ROS_DOMAIN_ID` (from `DUAL_ROBOT_ROS_DOMAIN_ID`, default 0),
`RMW_IMPLEMENTATION=rmw_fastrtps_cpp` and `ROS_LOCALHOST_ONLY=0`. If the terminals disagree on
these, the executor won't see the controllers or the gripper services.

```bash
source ~/gripper/ros2/servo_gripper/setup_gripper_env.sh
source ~/franka_ros2_ws/install/setup.bash
PLAN_DIR=~/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3
```

Don't activate a conda env in these terminals. Conda's Python shadows the ROS Python (§6 #26).

### 5.1 KUKA side

1. Put the fixture at its nominal pose (§4.4).
2. Configure both smartPads as in [§4.3](#43-robot-and-network-kuka-side).
3. Start the FRI / LBRServer application on both arms. Both cabinets should be waiting for an
   FRI client.
4. Keep the E-stop in reach for the whole run.
5. Make sure no camera driver is running on the host (§1).

### 5.2 Terminal 1: robot bringup

```bash
ros2 launch lbr_dual_arm_bringup hardware.launch.py
#  (defaults: robot_name:=lbr_dual_arm arms:=both use_gripper:=true; rig version also gripper:=pdz, see §7)
```

Wait until:

- both arms log `LBR switched from 'COMMANDING_WAIT' to 'COMMANDING_ACTIVE'`;
- `joint_state_broadcaster` and then `joint_trajectory_controller` are active;
- neither cabinet shows a protective stop.

If `~/Masterthesis-vision` is not checked out, an `exception occurred while executing process`
error for `publish_camera_scene_objects` follows. This is expected (§1).

### 5.3 Terminal 2: grippers

Move both grippers by hand to their **open** endpoints first.

```bash
ros2 launch servo_gripper dual_grippers.launch.py \
  left_initial_endpoint:=open right_initial_endpoint:=open
```

If you don't know that a gripper is open, leave out its `*_initial_endpoint:=open`
argument (default `unknown`). Only one process may hold each serial adapter, so don't start a
second gripper node.

### 5.4 Terminal 3: preflight, then run

```bash
# --- preflight ---
ros2 control list_controllers -c /lbr_dual_arm/controller_manager   # both 'active'
ros2 topic echo /lbr_dual_arm/joint_states --once
ros2 topic info /lbr_dual_arm/robot_description --verbose            # --yield needs it (transient-local)
ros2 topic echo /lbr_dual_arm/dynamic_joint_states --once            # must contain lbr_one_estimated_ft_sensor and lbr_two_estimated_ft_sensor, with finite force.x/y/z
ros2 service list | grep -E '^/(left|right)/gripper_controller/(calibrate|open|close|stop)$'
test -r $PLAN_DIR/motion.pkl && echo "plan OK"
```

**Re-latch the held setpoint (required).** Cycle the JTC so that `state.desired` equals the
measured pose. A stale setpoint makes the first goal step, and that step triggers a cabinet
protective stop. Flow B's wrapper does this automatically; in open loop you must do it by
hand.

```bash
ros2 control set_controller_state joint_trajectory_controller inactive -c /lbr_dual_arm/controller_manager
ros2 control set_controller_state joint_trajectory_controller active   -c /lbr_dual_arm/controller_manager
```

**Smooth the first move.** The executor bridges from the current pose to the plan start in a
single segment. If that gap is about 20° on A2, the start lurches and can trigger a Level-1
stop. Two options:

- **No extra software (recommended):** before running, bring both arms close to the plan's
  start configuration, either by jogging on the smartPad or with a short slow JTC move. Then
  cycle the JTC again.
- **Fabrica re-seed (optional, needs Fabrica-pdz code and the `fabrica-kuka-pdz8` conda env):**
  this mirrors flow B's wrapper but **has not been tested on its own in the open-loop path**.
  The `planning.reseed_corrected_plan_start` module is only on the rig (§7). Commands below.

```bash
# optional Fabrica re-seed of the plan start (on a copy of the plan)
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

Always pass the plan directory positionally. `--plan plumbers_block_new` also works (that
entry's `log_dir` is the same directory), but `active_plan` in `plan_selection.yaml` is
`plumbers_block_old`, so running without either picks the wrong plan. Never pass `plan:=…` to
`ros2 run`.

**Check the startup banner before anything moves:**

```
[plan_executor] PLAN = ...  (via positional)
[plan_executor] log_dir = /home/pdzuser/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3
```

Expect these during the run:

- Startup homes both grippers (`~/calibrate`, then `~/open`).
- Each plan entry logs `seam anchor = last commanded config (max drift … <= 5.0 deg)`.
- `exact spline accel limiting stretched …` warnings are normal.
- `GOAL_TOLERANCE_VIOLATED` at the end of a segment is tolerated when the miss is within
  `--divergence-tol-deg` (the arms are compliant). The joint residual is logged and the plan
  continues.
- Any other failure, or a miss larger than `--divergence-tol-deg` (10°), stops the plan
  (`--on-failure raise`) and calls `~/stop` on both grippers.

Useful executor flags (checked against the code at `46f6b9d`):

| Flag | Default | Meaning |
|---|---|---|
| `--time-scale K` | `1.0` | Stretches every segment by K. Use 2.5 for first runs. |
| `--seam-anchor commanded\|measured` | `commanded` | Keeps the setpoint continuous when each goal is accepted. Leave it at `commanded`. |
| `--divergence-tol-deg` | `10` | Path and goal tolerance per joint (commanded − measured). |
| `--on-failure raise\|continue` | `raise` | Whether a failed goal stops the plan. |
| `--exact-spline-acceleration-limit` | `7.5` rad/s² | Per-run override of the timing YAML. |
| `--yield-config PATH` | packaged YAML | Advanced yield settings (filter, singularity guard, DLS, force sign and staleness). |
| `--robot-name` | `lbr_dual_arm` | Controller-manager and `joint_states` namespace. |

### 5.5 Shutdown

1. If the executor is still running, press Ctrl-C. It stops the grippers, which **drops the
   part** if one is held.
2. Ctrl-C the gripper launch.
3. Ctrl-C the robot bringup.
4. Stop the FRI application on both smartPads.

If you see unexpected motion or contact force, **use the cabinet stop or E-stop, not the
terminal**.

---

## 6. Failure modes

These are the flow-A rows of `TUTORIAL.md` §7, renumbered. Camera, scan, patch and
validation failures are left out.

**No real-robot runs have been logged since 2026-09-15**, and the logged runs were all flow B.
**Status:** **OPEN** = not fixed · **FIXED** = fix applied and seen working on the rig ·
**FIXED\*** = fix coded but not yet confirmed on the rig · **MITIG** = operational workaround
only · **DESIGN** = intended behaviour.

### 6.1 Rig bringup and FRI

| # | Symptom (log text) | Cause | What to do | Status |
|---|---|---|---|---|
| 1 | `LBR left COMMANDING_ACTIVE. Please re-run lbr_bringup`: one arm (usually the right) drops out of commanding during bringup | Not confirmed. Main suspect: the `realsense_2` USB on the right wrist re-enumerating and starving the FRI real-time thread. | **Don't run any camera driver in flow A.** `sudo cpupower frequency-set -g performance`; restart bringup. | **OPEN** |
| 2 | `controller desired is X deg from measured at startup; refusing this stale anchor`, or `no joint_trajectory_controller/state received after 3 s`; or a protective stop on the first goal | JTC `state.desired` is stale | Cycle the JTC (§5.4). **Flow A needs this done by hand.** | FIXED (guard) |
| 3 | Lurch or Level-1 stop on the very first move | Bridge from the measured pose to the plan start is ~20–27° on A2 | Bring the arms near the start pose first, or use the optional re-seed (§5.4) | **OPEN** in flow A |
| 4 | `joint_trajectory_controller action server not available after Ns`, or `goal rejected by the controller` | Bringup not up, JTC not active, wrong `--robot-name`, or the terminals use different `ROS_DOMAIN_ID` / RMW | Check `ros2 control list_controllers -c /lbr_dual_arm/controller_manager`; source `setup_gripper_env.sh` in every terminal | MITIG |
| 5 | `ros2_control_node` dies with `Invalid command.` / `Velocity not in limits for joint …` (`CommandGuard`) | Commanded step faster than the URDF velocity limit | Velocity blending at 30 % of v_max is built in. **Don't raise the URDF limits.** Restart bringup. | FIXED (known causes) |
| 6 | `exception occurred while executing process` for `publish_camera_scene_objects` | `~/Masterthesis-vision` not at `/home/pdzuser/Masterthesis-vision` | Expected in flow A; ignore (§1) | DESIGN |
| 7 | `PackageNotFoundError: package 'realsense2_description' not found` from xacro | The apt package is missing | `sudo apt install ros-humble-realsense2-description` | MITIG |

### 6.2 Grippers

| # | Symptom | Cause | What to do | Status |
|---|---|---|---|---|
| 8 | `/{left,right}/gripper_controller/<svc> not available` (executor exits at startup) | Gripper node not running, or this shell lacks the gripper DDS env | Source `setup_gripper_env.sh` in **every** shell; start `dual_grippers.launch.py` | MITIG |
| 9 | `OSError: [Errno 16] Device or resource busy: '/dev/serial/by-id/usb-1a86_…'` | Two gripper nodes on one serial adapter | Run only one gripper node; check `ros2 node list`; kill stray `open_close_node` | MITIG |
| 10 | `position command rejected: run ~/calibrate first` / `home with ~/open first`, or `did not settle within 30s` | Node restarted and has no multi-turn zero | The executor homes at startup with `--gripper`. Pass `*_initial_endpoint:=open` only if the gripper really is open. | MITIG |
| 11 | `close … settled: state='stopped'` instead of `'holding'` (empty grasp) | Missed part or gripper fault | **The executor doesn't check the grasp.** Watch every grasp and E-stop if one is missed. | **OPEN** |
| 12 | Holder re-grip drags the assembly; a part is nudged during a pre-shape `open` with ratio < 0.98 | Plan-side: the holder `open` only cracks the jaws by a few mm | Needs a fix in the Fabrica planner | **OPEN** |
| 13 | `servo communication error`, `servo protection 0x..; reset retry`, `serial reconnect n/N`, `premature stall` | USB or serial problem, or overload | Retries are built in. **Swapping the cables swaps the roles and the calibrations.** | MITIG |
| 14 | Part falls when the run is aborted | Executor calls `~/stop` on both grippers on any exception or Ctrl-C | Expected. Keep the area under the carry path clear. | DESIGN |

### 6.3 Executor motion and cabinet protective stops

| # | Symptom | Cause | What to do | Status |
|---|---|---|---|---|
| 15 | Level-1 stop on a goal seam, especially the post-grasp carry; `/joint_states` frozen while the JTC desired keeps playing | Point 0 re-anchored on the null-space-drifted measured pose | Keep `--seam-anchor commanded` (default) | FIXED |
| 16 | **After a cabinet stop the executor keeps going**; `seam anchor = measured pose: arm is 43 deg …` on the next entry | No feedback watchdog (removed by decision, 2026-09-14); `--divergence-tol-deg` can't fire on frozen feedback | **Ctrl-C the executor immediately**, re-enable on the smartPad, cycle the JTC, restart the plan from the beginning | **OPEN** (by decision) |
| 17 | Tracking dips or stops while carrying a heavy part | Payload deflects the cabinet impedance spring; no payload compensation | `--time-scale` 1.5–2.5 | **OPEN** |
| 18 | `spline acceleration limiting did not converge; trajectory not sent`, `non-finite quintic acceleration`; warnings `stretched N segment(s) beyond 1.5x/2x` | Exact-spline limiter at 7.5 rad/s². Warnings are normal. | Errors mean a bad plan segment; inspect it in Fabrica | FIXED (limiter) |
| 19 | `trajectory execution failed (error_code=-4)` (`PATH_TOLERANCE_VIOLATED`), or a goal miss over 10° | Arm blocked or collided, or a cabinet stop. **In open loop, a fixture off its nominal pose is a likely cause at the pickups.** | Find the cause before re-running; re-check the fixture placement | DESIGN |
| 20 | `GOAL_TOLERANCE_VIOLATED` → `goal tolerance not met (impedance control, expected) -- continuing` | The arm is compliant | Harmless when the miss is ≤ `--divergence-tol-deg` | DESIGN |
| 21 | Diagnosing any cabinet stop | — | Read the smartPad log for the monitoring function and the axis. Application-level limits (`setMaxPathDeviation`, `setMaxControlForce`, stiffness) are changed in the Java app; safety-configuration thresholds need a new checksum and acceptance. | — |

### 6.4 Force yielding (`--yield`)

| # | Symptom | Cause | What to do | Status |
|---|---|---|---|---|
| 22 | `ImportError: --yield requires PyKDL and kdl_parser_py` | `kdl_parser_py` missing | Falls back to the bundled `plumbers_block_kdl_parser.py`. `python3-pykdl` is still required. | FIXED |
| 23 | `robot_description not received within N s`; `KDL chain … has N joints; expected 7` | `/lbr_dual_arm/robot_description` missing; wrong chain names (`lbr_{one,two}_link_0` → `_link_ee`) | Check the preflight; check `fri_cartesian_impedance_yielding.yaml` | MITIG |
| 24 | `external force stale/missing for >Xs; yield request forced to zero` | `*_estimated_ft_sensor` not on `/lbr_dual_arm/dynamic_joint_states`; depends on the **uncommitted** `lbr_system_interface.xacro` change on the rig | Check the preflight; the arm then runs rigidly (safe) | MITIG |
| 25 | Arm yields the wrong way | `force_sign` convention | Flip `force_sign` in the YAML | MITIG |
| — | `yielding suppressed: Jacobian sigma_min=… < guard` | Near a singularity | Expected; the offset decays smoothly | DESIGN |
| — | `RuntimeError: yielding stream divergence: <joint> commanded-measured X deg > 10 deg` | Contact or jam during an insert phase | Aborts by design. Check the insertion. | DESIGN |
| — | Little real-rig experience | No logged run used `--yield` | First run: arm only, `--time-scale 2.5`, conservative `--yield-max-offset-mm` | **OPEN** |

### 6.5 Environment and plan selection

| # | Symptom | Cause | What to do |
|---|---|---|---|
| 26 | `--yield` fails, or Python modules are missing, in a conda shell | Conda's Python shadows the ROS Python | Don't activate conda in any of the three terminals |
| 27 | Executor runs `plumbers_block_old` | `active_plan` in `plan_selection.yaml` | Pass the plan directory positionally; check the banner |
| 28 | `plan:=…` given to `ros2 run` → error | It is a launch-file argument | Use `--plan` or the positional directory |
| 29 | `OSError: Read-only file system: ~/.ros/log/…` | Sandboxed or read-only shell | Run from a normal terminal, or set `ROS_LOG_DIR` |
| 30 | `cartesian_impedance_controller` doesn't compile | Work in progress in `kuka_lbr_control`; not on this path | `colcon build --packages-skip cartesian_impedance_controller` |

---

## 7. What could not be reconstructed on the analysis machine

This document was checked on a development machine, not on the rig PC. The executor and
config were read from `LucasG2001/lbr_dual_arm_pdz` at `46f6b9d` (fetched from GitHub on
2026-12-15); the local working copy there is older and lacks the FRI executor. The gripper
was read from `chriswe12/gripper` at `c679b01`. These items exist **only on the rig PC** and
must be fetched from there before the open-loop run can be reproduced elsewhere:

| # | Missing item | Why it matters for flow A | Where it lives |
|---|---|---|---|
| 1 | **Plan directory `logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/`** (`motion.pkl`, `fixture/nominal_world_pose.json`) | Without it there is nothing to replay. Not on this machine (searched the whole disk), not on GitHub. The local `~/Fabrica_pdz` is a different repo (`LucasG2001/Fabrica_pdz`) without it. | Rig: `~/Fabrica-pdz` (`kuka-learning-port`, git-ignored) |
| 2 | **Uncommitted changes in `lbr_dual_arm`** (~25 files, including launch files and `lbr_dual_arm.xacro`) | The committed `hardware.launch.py` at `46f6b9d` has **no `gripper` launch argument**, and the committed xacro defaults to `gripper:=y_gripper`. `TUTORIAL.md` lists `gripper` (`pdz`) as a launch arg, so the rig launch file differs from GitHub. Which gripper model the rig URDF uses, and so the KDL tip and collision geometry, can't be confirmed here. `realsense2_description` is required either way: the include is unconditional. | Rig: `franka_ros2_ws/src/lbr_fri_ros2_stack/lbr_demos/lbr_dual_arm` |
| 3 | **Uncommitted `lbr_system_interface.xacro`** (2-line diff) in the `lbr_description` fork | Wires the estimated F/T sensor that `--yield` reads. The upstream file on this machine already has an `estimated_ft_sensor` block; the content of the rig's diff is unknown. | Rig: `lbr_fri_ros2_stack/lbr_description` |
| 4 | **Five local commits in `lbr_fri_ros2_stack`** (`c9a7c8e`) | Contents unknown. They may touch `lbr_ros2_control` / `lbr_fri_ros2`, which flow A uses directly. This machine has upstream `52f816b`. | Rig only (no fork) |
| 5 | **`pdz_gripper_description`, `plumbers_block_description`** as run on the rig | A copy of `pdz_gripper_description` exists here in `~/kuka_ros2_ws/src`, but it is not under git, so it can't be matched to the rig version. | Rig: outer `franka_ros2_ws` repo |
| 6 | **9 uncommitted files in `~/gripper`** | `c679b01` on GitHub has the launch args and services used here; the uncommitted changes may alter defaults (ports, torque, speeds). | Rig: `~/gripper` |
| 7 | **`planning.reseed_corrected_plan_start`** | Only for the optional start re-seed (§5.4). Its dependencies can't be checked here. | Rig: `~/Fabrica-pdz` (`kuka-learning-port`) |
| 8 | **Cabinet settings** (§4.3) and **fixture placement method** (§4.4) | Not recorded anywhere | Operator / smartPad |

The vision verdict in §1 does not depend on items 1–7: the executor, the base executor, the
servo gripper and `hardware.launch.py` at the GitHub commits contain no vision imports. The
rig's uncommitted versions could in principle add one, so `grep -nE 'cv2|realsense|camera|aruco'`
over the rig's `lbr_dual_arm_pdz_bringup` and `lbr_dual_arm_bringup/launch` before archiving.

---

## 8. Summary and next actions

**Flow A needs:** the FRI ROS stack, `lbr_dual_arm_{bringup,description,pdz_bringup}`,
`pdz_gripper_description`, the apt package `realsense2_description` (URDF only), `python3-pykdl`,
the servo-gripper workspace, and the plan directory. **It needs no camera drivers, no
Masterthesis-vision, no fixture-relocation-scan, no MoveIt at run time, no conda, and no
Fabrica code.**

**Before the next open-loop run**

1. Fill in the `[FILL IN]` cabinet values (§4.3) and the fixture placement method (§4.4).
2. Put the fixture at its nominal pose.
3. Qualification run in this order:
    1. Arm only, `--time-scale 2.5`.
    2. Add `--gripper`.
    3. Add `--yield` with a conservative `--yield-max-offset-mm`.
    4. Lower to `--time-scale 1.0`.
4. Keep the cameras off (§6 #1).

**Before archiving the open-loop code**

1. Copy the plan directory `plumbers_block_new_3/` off the rig (Git LFS or a release asset).
2. Commit and push `lbr_dual_arm` and `lbr_description`; fork `lbr_fri_ros2_stack` and push
   `humble`.
3. Commit and push `~/gripper`.
4. Split `pdz_gripper_description` out of the outer workspace repo.
5. Put `camera_scene_publisher` in `hardware.launch.py` behind a launch argument, so a clean
   open-loop install doesn't log an error for a repo it doesn't need.
6. Optional: put the D405 include in `pdz_gripper_macro.xacro` behind a global xacro argument
   (the include sits at file level, so the macro's `use_camera` parameter can't gate it). Then
   `realsense2_description` is only needed when the camera mesh is wanted.
