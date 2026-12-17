# KUKA cell: gaps to close before archiving to GitHub

Scope: real FRI run with KUKA cabinet Cartesian impedance,
`--plan plumbers_block_new_3 --gripper --yield`
(`~/Fabrica-pdz/scripts/live_fixture_relocation/03_corrected_plan.sh` →
`lbr_dual_arm_pdz_bringup/tools/run_corrected_plan.sh` →
`fri_cartesian_impedance_plan_executor_node`).

State checked on 2026-12-14. Re-check with `git status` / `git log @{u}..HEAD` before acting.

---

## 1. `~/fixture-relocation-scan` is not a git repository
- It has no `.git` and no remote. It holds `fixture_relocation_scan.scan_fixture` and `fixture_scan.*`,
  which produce `fixture_pose_correction.json` from the ArUco board.
- **Action:** run `git init` and add a `.gitignore` (scan captures, `__pycache__`). Create a GitHub repo and push.
  Pin the Python deps (rclpy, cv2, numpy, scipy, yaml, moveit_msgs) in `requirements.txt`.

## 2. ~~Fabrica-pdz branch `kuka-learning-port` was never pushed, and the plan logs are git-ignored~~ (closed)
- (Was:) remote `JulienCasalini/Fabrica-pdz` only had `main` and `dual-arm-kuka`; `dual-arm-kuka` was also fast-forwarded to `a43d666` (ArUco fixture commits) on 2026-12-17.
- `.gitignore` excludes `logs/*` except `logs/kuka_pdz8_table111x115/`. That leaves
  `logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/` (~142 MB: `motion.pkl`, `traj.npy`,
  `commands.pkl`, `fixture/` incl. `approved_pickup_candidates_*.json`) out of git.
- **Done (2026-12-17):** Fabrica-pdz commit `54d6e7a` on `kuka-learning-port` whitelists the
  plan directory in `.gitignore` and tracks `motion.pkl`, `commands.pkl`, `grasps.pkl`, the planning
  graphs, `stats.json`/`validation.json`, the fixture print set with `markers.json`, `pickup.json`
  and `nominal_world_pose.json`, and the two press-down patch scripts (5.5 MB, no LFS needed).
  `traj.npy`, backups, scan captures and `fixture.zip` stay ignored.
- **Done (2026-12-17):** `kuka-learning-port` pushed to `JulienCasalini/Fabrica-pdz` (head `54d6e7a`).
  Note: on the rig PC the plain `github.com` SSH key is MatteoR1103's, which has no access to this repo;
  push with `git push git@github.com-LucasG2001:JulienCasalini/Fabrica-pdz.git kuka-learning-port`.
- **Action:** also archive the conda env (`environment-kuka-pdz8.yml`, bundled `ompl-2.0.1-*.whl`).

## 3. `lbr_dual_arm` (`LucasG2001/lbr_dual_arm_pdz`) has ~25 uncommitted changes
- These include the executor sources (`plan_executor_node.py`,
  `fri_cartesian_impedance_plumbers_block_rl_executor_node.py`,
  `variable_impedance_plan_executor_node.py`), `lbr_dual_arm_bringup/launch/*.py`,
  `lbr_dual_arm.xacro`, the SRDF and the impedance controller yaml. Untracked: `chomp_planning.yaml`, several `*.zip`, `.claude/`.
- `__pycache__/*.pyc` files are tracked.
- **Action:** run `git rm -r --cached '**/__pycache__'` and add `__pycache__/` and `*.zip` to `.gitignore`. Then commit and push.

## 4. `lbr_description` submodule: modified `lbr_system_interface.xacro` not committed
- Repo `LucasG2001/lbr_description_pdz`, 2-line diff in `ros2_control/lbr_system_interface.xacro`.
  This file wires the FRI hardware plugin and `estimated_ft_sensor`, which `--yield` depends on.
- **Action:** commit and push in the submodule, then commit the new submodule pointer in the parent.

## 5. `lbr_fri_ros2_stack`: `origin` is upstream `lbr-stack` and 5 local commits are unpushed
- Branch `humble`. `.gitmodules` points `lbr_description` and `lbr_demos/lbr_dual_arm` at the LucasG2001 forks.
  You cannot push to upstream.
- **Action:** fork `lbr-stack/lbr_fri_ros2_stack`, then add the fork as a remote and push `humble`, including the submodule pointers.
  `lbr_fri_idl` (`fri-1`) and `fri` (`fri-1.15`) are clean upstream checkouts. Record their commit SHAs.

## 6. Packages only tracked inside the outer `franka_ros2_ws` repo
- `pdz_gripper_description`, `plumbers_block_description` and `mv_launch` are only versioned in
  `~/franka_ros2_ws` (remote `LucasG2001/serl_franka_ros2_controllers`). That repo has ~3,600 dirty paths
  and 8 unpushed commits.
- **Action:** split each into its own repo, or add a clean `kuka_cell` repo/branch that contains only these.
  `plumbers_block_description` and `kuka_lbr_control` (`cartesian_impedance_controller`) are only
  `exec_depend` of `lbr_dual_arm_pdz_bringup` for Gazebo. Archive them anyway so `rosdep`/colcon resolve.

## 7. `~/gripper` has 9 dirty files
- Repo `chriswe12/gripper`, branch `new_gripper`. `ros2/servo_gripper` holds `open_close_node`,
  `dual_grippers.launch.py` and `setup_gripper_env.sh` (DDS/domain env).
- **Action:** commit and push. If you lack push rights, fork it.

## 8. `~/Masterthesis-vision` has 29 dirty files
- Repo `Moreno-Nautilus/Masterthesis-vision`, branch `lucas`. Holds `scripts/launch_host_realsense.sh`,
  `config/camera_extrinsics_realsense.yaml` and `src/calibration/publish_camera_scene_objects.py`.
  `hardware.launch.py` runs the last one.
- **Action:** commit and push. Make sure the current calibrated extrinsics yaml is included.

## 9. Hardcoded absolute paths and a naming mismatch
- `lbr_dual_arm_bringup/launch/hardware.launch.py`: `MASTERTHESIS_VISION_DIR = "/home/pdzuser/Masterthesis-vision"`.
- `tools/run_corrected_plan.sh`: `FABRICA_PDZ_DIR=$HOME/Fabrica-pdz`, `CONDA_ENV=fabrica-kuka-pdz8`
  (both env-overridable). The docs assume `~/gripper/ros2` and `~/fixture-relocation-scan`.
- `config/plan_selection.yaml` has **no** entry named `plumbers_block_new_3`. The `plumbers_block_new`
  entry's `log_dir` points at `logs/kuka_pdz8_cm_aruco/plumbers_block_new_3`, while
  `03_corrected_plan.sh --plan` treats `PLAN` as a directory name under `logs/kuka_pdz8_cm_aruco/`.
- **Action:** document the expected checkout layout in the archive README, or make the paths
  launch arguments / env vars. Consider adding an explicit `plumbers_block_new_3` plan entry.
