# KUKA Dual-Arm Cell — Plumbers-Block Demo (Open-Loop)

**Tutorial for running the open-loop plumbers-block assembly plan (`plumbers_block_new_3`) on two KUKA LBR iiwa 7 arms.**

Each arm runs KUKA's own Cartesian impedance controller on the Sunrise cabinet, while ROS 2 streams joint-position setpoints over FRI. The plan is replayed exactly as it was recorded, with optional gripper control (`--gripper`) and force yielding on insertion phases (`--yield`).

> ***Requirement:*** *the ArUco fixture must be placed at the pose the plan was made for (`fixture/nominal_world_pose.json` in the plan directory). This flow does* ***not*** *measure or correct for fixture position.*

## Contents

1. Packages to install
2. Repositories
3. Building the workspaces
4. External files the demo needs
5. One-time robot and network setup
6. Running the demo
7. Shutdown

## 1. Packages to install

Install the following ROS 2 Humble (apt) and system packages:

```
source /opt/ros/humble/setup.bash
sudo apt install ros-humble-realsense2-description python3-pykdl
```

| Package | Why it's needed |
|---|---|
| `ros-humble-realsense2-description` | The gripper's D405 camera mount is defined in the robot URDF. The URDF fails to build without this package, even though no camera driver runs. This is for collision prevention |
| `python3-pykdl` | Jacobian/IK for force yielding (`--yield`). |

Everything else needed to build and run (control stack, message types, etc.) is pulled in by Rosdep (`rosdep install --from-paths src/lbr_fri_ros2_stack --ignore-src --recursive -y`) in the next steps.

## 2. Repositories

Clone these into a single ROS 2 workspace (`franka_ros2_ws/src/`). On the delivered OMEN machine everything is already pre-installed.

| Repo | GitHub | Branch | Contains |
|---|---|---|---|
| `lbr_fri_ros2_stack` | https://github.com/lbr-stack/lbr_fri_ros2_stack | `humble` | FRI ROS 2 stack (parent repo) |
| ↳ `lbr_demos/lbr_dual_arm` | https://github.com/LucasG2001/lbr_dual_arm_pdz | `main` | Bringup, description, and the plan executor (`lbr_dual_arm_pdz_bringup`) |
| ↳ `lbr_description` (submodule) | https://github.com/LucasG2001/lbr_description_pdz | `main` | iiwa 7 URDF with FRI hardware plugin and F/T sensor wiring |
| `lbr_fri_idl` | https://github.com/lbr-stack/lbr_fri_idl | `fri-1` | FRI message definitions |
| `fri` | https://github.com/lbr-stack/fri | `fri-1.15` | KUKA FRI SDK |
| Outer workspace repo | https://github.com/LucasG2001/serl_franka_ros2_controllers | `main` | `pdz_gripper_description` (gripper + camera URDF/meshes) |

Servo gripper (separate, standalone workspace):

| Repo | GitHub | Branch |
|---|---|---|
| `gripper` | https://github.com/chriswe12/gripper | `new_gripper` |

## 3. Building the workspaces

```
# ROS workspace
cd ~/franka_ros2_ws
source /opt/ros/humble/setup.bash
rosdep install --from-paths src/lbr_fri_ros2_stack --ignore-src --recursive -y
colcon build --symlink-install
source install/setup.bash

# Smoke test
ros2 run lbr_dual_arm_pdz_bringup fri_cartesian_impedance_plan_executor_node --help

# Servo gripper (its own colcon workspace)
cd ~/gripper/ros2
source /opt/ros/humble/setup.bash
colcon build --symlink-install
```

## 4. External files the demo needs

### 4.1 Expected layout on disk

```
~/franka_ros2_ws/                                             ROS 2 workspace (colcon)
~/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/   plan directory
~/gripper/ros2/                                               servo gripper workspace
```

### 4.2 The plan directory

The plan directory is produced offline by the **Fabrica** motion-planning tool and only **consumed** here — no Fabrica code needs to run on the rig for this flow.

| File | Produced by | Consumed by |
|---|---|---|
| `motion.pkl` | Fabrica (offline planning) | `fri_cartesian_impedance_plan_executor_node`, which replays it as a sequence of `FollowJointTrajectory` goals |
| `fixture/nominal_world_pose.json` | Fabrica (offline planning) | Defines the fixture pose the plan was made for. Not read automatically in this flow — the operator must physically place the fixture there (§5.2). |

The plan directory can be anywhere on disk; pass its path to the executor as the positional argument. Its planner outputs, the fixture and `nominal_world_pose.json` are in Fabrica-pdz, branch `kuka-learning-port` (commit `54d6e7a`, `logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/`), so a fresh clone of that branch has them. The render cache `traj.npy`, backups and scan data are not committed.

## 5. One-time robot and network setup

### 5.1 Network / FRI configuration

|  | Left arm | Right arm |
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
| Operating mode (T1 / T2 / AUT) | `AUT` |
| FRI send period | `10 ms` |
| FRI client command mode | `POSITION` |
| FRI control mode | `CARTESIAN_IMPEDANCE_CONTROL` |
| Cartesian stiffness X / Y / Z [N/m] | `5000` (left) · `2500` (right) |
| Rotational stiffness A / B / C [Nm/rad] | `300` (left) · `250` (right) |
| Damping ratio | `0.707` |
| Null-space stiffness / damping | `10` / `0.707` |
| Load data (gripper and camera mass) | Pre-Calibrated |

### 5.2 Placing the fixture

Place the ArUco fixture at the pose recorded in `fixture/nominal_world_pose.json` (how this is physically located on the table — dowel pins, stops, marked outline — is rig-specific:

Nothing in this flow checks the fixture position; if it may have moved, this flow is not applicable.

## 6. Running the demo

Three terminals. **Source the gripper environment first in every terminal** — it sets `ROS_DOMAIN_ID`, `RMW_IMPLEMENTATION`, and `ROS_LOCALHOST_ONLY` consistently so the executor, controllers, and gripper services can all see each other.

```
source ~/gripper/ros2/servo_gripper/setup_gripper_env.sh
source ~/franka_ros2_ws/install/setup.bash
PLAN_DIR=~/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3
```

Do not activate a conda environment in these terminals — it shadows the ROS Python.

### 6.1 KUKA cabinets

1. Place the fixture at its nominal pose (§5.2).
2. Configure both smartPads as in §5.1.
3. Start the LBRServer_impdance application on both arms — both cabinets should be waiting for an FRI client.
4. Select 10ms send period/Position command mode when prompted
5. Select the high impedance profile (5k) for the holder arm (left) and the low (2.5k) for the inserter (right)

### 6.2 Terminal 1 — robot bringup

```
ros2 launch lbr_dual_arm_bringup hardware.launch.py
```

Wait until both arms log `LBR switched from 'COMMANDING_WAIT' to 'COMMANDING_ACTIVE'`, the `joint_state_broadcaster` and `joint_trajectory_controller` are active, and neither cabinet shows a protective stop.

### 6.3 Terminal 2 — grippers

Move both grippers by hand to their **open** position first, then:

```
ros2 launch servo_gripper dual_grippers.launch.py \
  left_initial_endpoint:=open right_initial_endpoint:=open
```

If you're not sure a gripper is open, omit its `*_initial_endpoint:=open` argument.

### 6.4 Terminal 3 — preflight, then run

```
# --- preflight checks ---
ros2 control list_controllers -c /lbr_dual_arm/controller_manager   # both 'active'
ros2 topic echo /lbr_dual_arm/joint_states --once
ros2 service list | grep -E '^/(left|right)/gripper_controller/(calibrate|open|close|stop)$'
test -r $PLAN_DIR/motion.pkl && echo "plan OK"
```

**Re-latch the held setpoint (required every time).** This prevents a stale setpoint from triggering a protective stop on the first commanded move:

```
ros2 control set_controller_state joint_trajectory_controller inactive -c /lbr_dual_arm/controller_manager
ros2 control set_controller_state joint_trajectory_controller active   -c /lbr_dual_arm/controller_manager
```

**Smooth the first move.** Before running, jog both arms (on the smartPad) close to the plan's start configuration, then cycle the JTC again as above. This avoids a lurch on the first commanded step.

**First run — arm only, slow:**

```
ros2 run lbr_dual_arm_pdz_bringup fri_cartesian_impedance_plan_executor_node \
  $PLAN_DIR --time-scale 2.5
```

**Full run — grippers and force yielding:**

```
ros2 run lbr_dual_arm_pdz_bringup fri_cartesian_impedance_plan_executor_node \
  $PLAN_DIR --gripper --yield --time-scale 2.5
#  once qualified, drop to: --time-scale 1.0
```

Always pass the plan directory positionally — never `plan:=…`.

Useful flags:

| Flag | Default | Meaning |
|---|---|---|
| `--time-scale K` | `1.0` | Stretches every segment by K. Use 2.5 for first runs. |
| `--divergence-tol-deg` | `10` | Joint tolerance (commanded − measured) before the plan aborts. |
| `--on-failure raise\|continue` | `raise` | Whether a failed goal stops the plan. |
| `--yield-stiffness` / `--yield-force-threshold` / `--yield-max-offset-mm` | `750 / 3 / 10` | Force-yielding tuning (only with --yield). The defaults come from the installed fri_cartesian_impedance_yielding.yaml; the code defaults are 1000 / 4 / 10. |
| `--yield-token STR` | `insert` | Only phases whose description contains STR yield. This plan names its insertions 'assembly', so --yield needs --yield-token assembly to have any effect. |

**What `--time-scale` does.** It slows the whole plan down by a factor K. The executor first stretches each segment until no joint needs more than 30 % of its velocity limit and 7.5 rad/s² of peak acceleration, then multiplies every duration by K. K = 1.0 plays the plan at the planner's speed, about 200 s of arm motion for this plan. Larger values give the operator more time to react and reduce how far the soft right arm lags behind while it carries a part. Values below 1 cannot push the motion past those limits.

**What `--divergence-tol-deg` does.** It is the largest allowed difference between the commanded and the measured position on any joint. The executor gives it to the trajectory controller as the path and goal tolerance of every goal. A larger gap during a move aborts the goal (`PATH_TOLERANCE_VIOLATED`), and the executor stops the plan. It also separates normal compliance from failure at the end of a move: a missed goal tolerance below D is accepted, above D it stops the run. It catches a blocked or colliding arm. It cannot catch a cabinet protective stop, because the measured position freezes together with the arm (Known problems #37).

**What the demo used.** All logged demo runs (15 and 28 September 2026) used the defaults. `--time-scale` was 1.0: the flag was not passed, and the first 310-waypoint transport took 10.4 s (310/30 s) in every run. `--divergence-tol-deg` was 10°: it was not passed either, and no run was stopped by it. `--time-scale 2.5` was used only in one test run on 10 September. The 2.5 recommended above is for the first runs on a new set-up.

## 7. Shutdown

1. If the executor is still running, press Ctrl-C. It stops the grippers, which **drops the part** if one is held.
2. Ctrl-C the gripper launch.
3. Ctrl-C the robot bringup.
4. Stop the FRI application on both smartPads.

If you see unexpected motion or contact force, use the cabinet stop or E-stop, **not** the terminal.
