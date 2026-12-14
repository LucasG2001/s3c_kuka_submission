# KUKA cell: handoff

**Date:** 2026-12-14
**Scope:** Archive all code needed to reproduce the real-rig run:
dual KUKA iiwa7 over FRI, **KUKA cabinet Cartesian impedance**, live ArUco fixture correction,
plan `plumbers_block_new_3`, servo grippers (`--gripper`), and force yielding on insert phases (`--yield`).

Companion files in this folder:
- `DEPENDENCY_SCHEMATIC.md`: graph and role of every package/repo
- `ARCHIVE_GAPS.md`: the 9 issues to fix before the archive is complete

---

## 1. How the run works

| Term | Command | Notes |
|---|---|---|
| A, cameras | `cd ~/Masterthesis-vision && scripts/launch_host_realsense.sh` | wrist RealSense (+ ZED). Needs `/realsense_{1,2}/camera/color/...` at ≥25 Hz |
| B, robot | `ros2 launch lbr_dual_arm_bringup hardware.launch.py` | Set each smartPad to FRI **10 ms / POSITION / CARTESIAN_IMPEDANCE_CONTROL** |
| C, MoveIt | `ros2 launch lbr_dual_arm_pdz_bringup move_group_ns.launch.py mode:=hardware use_cartesian_impedance:=true` | serves `/lbr_dual_arm/compute_ik` etc. for the IK review |
| D, grippers | `source ~/gripper/ros2/servo_gripper/setup_gripper_env.sh && ros2 launch servo_gripper dual_grippers.launch.py` | `/left` + `/right` `gripper_controller` |
| Scan | `~/Fabrica-pdz/scripts/live_fixture_relocation/01_left_hold_lockon.sh`, `02_right_move_lockon.sh` | uses `~/fixture-relocation-scan` → `{hold,move}_board_pose.json` |
| Execute | `~/Fabrica-pdz/scripts/live_fixture_relocation/03_corrected_plan.sh --plan plumbers_block_new_3 --gripper --yield` | combine → patch → validate → `lbr_dual_arm_pdz_bringup/tools/run_corrected_plan.sh` → `fri_cartesian_impedance_plan_executor_node` |

Env for scan/patch shells: `conda activate fabrica-kuka-pdz8`, then
`source /opt/ros/humble/setup.bash && source ~/franka_ros2_ws/install/setup.bash`
(+ `setup_gripper_env.sh` for any shell that talks to the grippers).

Operator references:
- `lbr_dual_arm_pdz_bringup/QUICKSTART.md` (sections "Live ArUco fixture correction", "Real FRI hardware: cabinet Cartesian impedance", "Grippers")
- `lbr_dual_arm_pdz_bringup/fri_cartesian_impedance_plan_executor_node.md`
- `~/Fabrica-pdz/docs/live_fixture_relocation_QUICKSTART.md`

## 2. What `run_corrected_plan.sh` does (safety-relevant)
1. Patches `motion.pkl` into a fresh `/tmp/..._corrected_*` scratch dir. It never touches `LOG_DIR`.
2. Re-verifies `correction_report.json`: status `validated`, the sha256 of the corrected motion, and all pickups `passed`.
3. Cycles the JTC so `state.desired` equals the measured pose. This avoids a goal-seam step, which triggers a cabinet protective stop.
4. Re-seeds the first move with a slow ramp from the measured pose.
5. `ros2 run lbr_dual_arm_pdz_bringup $EXECUTOR $SCRATCH_DIR ...`

`--yield` needs `/lbr_dual_arm/robot_description` (transient-local) and the
`lbr_{one,two}_estimated_ft_sensor` pseudo-joints on `/lbr_dual_arm/dynamic_joint_states`.
The latter come from `lbr_ros2_control`, enabled in `lbr_{one,two}_system_config.yaml`.

## 3. Repositories to archive (state on 2026-12-14)

| Repo / path | Remote | Branch | State |
|---|---|---|---|
| `franka_ros2_ws/src/lbr_fri_ros2_stack` | `lbr-stack/lbr_fri_ros2_stack` (upstream!) | `humble` | 5 unpushed, submodules modified → needs own fork |
| ↳ `lbr_demos/lbr_dual_arm` (submodule) | `LucasG2001/lbr_dual_arm_pdz` | `main` | ~25 dirty, `.pyc` tracked |
| ↳ `lbr_description` (submodule) | `LucasG2001/lbr_description_pdz` | `main` | 1 dirty (`lbr_system_interface.xacro`) |
| `franka_ros2_ws/src/lbr_fri_idl` | `lbr-stack/lbr_fri_idl` | `fri-1` | clean, record SHA |
| `franka_ros2_ws/src/fri` | `lbr-stack/fri` | `fri-1.15` | clean, record SHA |
| `franka_ros2_ws` (outer, holds `pdz_gripper_description`, `plumbers_block_description`, `mv_launch`) | `LucasG2001/serl_franka_ros2_controllers` | `main` | ~3,600 dirty, 8 unpushed → split out |
| `franka_ros2_ws/src/kuka_lbr_control` | `LucasG2001/kuka_lbr_control_pdz` | `main` | clean (Gazebo-only dep) |
| `~/Fabrica-pdz` | `JulienCasalini/Fabrica-pdz` | `kuka-learning-port` | **never pushed**; plan logs git-ignored (142 MB) |
| `~/fixture-relocation-scan` | none | none | **not a git repo** |
| `~/Masterthesis-vision` | `Moreno-Nautilus/Masterthesis-vision` | `lucas` | 29 dirty |
| `~/gripper` | `chriswe12/gripper` | `new_gripper` | 9 dirty |

Details and fix actions: `ARCHIVE_GAPS.md`.

## 4. Suggested archive order
1. Snapshot first. Before cleaning anything, `tar` the dirty trees (`~/fixture-relocation-scan`,
   `~/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/plumbers_block_new_3`).
2. Leaf repos first: `fixture-relocation-scan` (init), `gripper`, `Masterthesis-vision`, `Fabrica-pdz` (+ LFS for plan logs).
3. Submodules: `lbr_description`, then `lbr_dual_arm`. Push both before the parent.
4. Parent: fork `lbr_fri_ros2_stack` and push `humble` with the updated submodule pointers.
5. Split `pdz_gripper_description` / `plumbers_block_description` / `mv_launch` out of the outer ws repo.
6. Write a top-level `kuka_cell` README (or `.repos` file for `vcs import`) pinning every repo to its
   commit SHA. Include `DEPENDENCY_SCHEMATIC.md`, the expected `~/` layout, and the conda env file.
7. Verify on a clean machine or container: `vcs import` → `rosdep install` → `colcon build` →
   `ros2 run lbr_dual_arm_pdz_bringup fri_cartesian_impedance_plan_executor_node --help`.

## 5. Known caveats
- Hardcoded paths: `MASTERTHESIS_VISION_DIR` in `hardware.launch.py`. `FABRICA_PDZ_DIR` / `CONDA_ENV` defaults in `run_corrected_plan.sh`.
- `plan_selection.yaml` has no `plumbers_block_new_3` entry. `plumbers_block_new` points at that log dir, and `03_corrected_plan.sh --plan` uses the log-dir name.
- `servo_gripper` has no sim/mock. `--gripper` moves real hardware even when the arms are mock. Run arm-only at reduced speed (`EXEC_TIME_SCALE`) before adding `--gripper`.
- `python3-torch` in `lbr_dual_arm_pdz_bringup/package.xml` is only for the RL executor and is not needed for this run.
