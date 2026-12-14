# KUKA cell: dependency schematic

Run: real FRI, KUKA cabinet Cartesian impedance, `--plan plumbers_block_new_3 --gripper --yield`.
Renders on GitHub (Mermaid). Solid arrows = code/build/data dependency, dashed = runtime/indirect.

```mermaid
flowchart LR
  subgraph EXT["Outside franka_ros2_ws"]
    FAB["Fabrica-pdz<br/>plan logs · patcher · 03_corrected_plan.sh<br/>(conda fabrica-kuka-pdz8)"]
    FRS["fixture-relocation-scan<br/>ArUco board pose"]
    MVR["Masterthesis-vision<br/>RealSense launch · extrinsics · cam collision objs"]
    SG["gripper/ros2/servo_gripper<br/>/left /right gripper_controller"]
  end
  subgraph WS["franka_ros2_ws/src"]
    PDZ["lbr_dual_arm_pdz_bringup<br/>fri_cartesian_impedance_plan_executor_node<br/>run_corrected_plan.sh"]
    BR["lbr_dual_arm_bringup<br/>hardware.launch.py"]
    MC["lbr_dual_arm_moveit_config"]
    DESC["lbr_dual_arm_description"]
    PG["pdz_gripper_description"]
    LD["lbr_description (fork)"]
    LB["lbr_bringup"]
    LRC["lbr_ros2_control<br/>SystemInterface + est. F/T"]
    LFR["lbr_fri_ros2"]
    IDL["lbr_fri_idl"]
    FRI["fri (FRI SDK 1.15)"]
    MVL["mv_launch"]
    ZED["zed-ros2-wrapper"]
  end
  KUKA[("KUKA cabinets<br/>Cartesian impedance")]

  FAB -->|"motion.pkl (patched)"| PDZ
  FRS -->|"fixture_pose_correction.json"| FAB
  FRS -. "camera images · MoveIt" .-> MVR
  FAB -. "IK review: compute_ik" .-> MC
  PDZ -->|"/joint_trajectory · --yield: F/T, robot_description"| BR
  PDZ -->|"--gripper: Trigger srvs"| SG
  BR --> DESC
  BR --> LB
  BR --> MC
  BR -. "hardcoded path" .-> MVR
  MC --> DESC
  DESC --> LD
  DESC --> PG
  LD -->|"hardware plugin"| LRC
  LRC --> LFR --> IDL
  LFR --> FRI
  FRI <-->|"UDP 30200/…"| KUKA
  MVR --> MVL --> ZED
```

## Package roles

### In `~/franka_ros2_ws/src`
| Package | Role in this run | Depends on |
|---|---|---|
| `lbr_dual_arm_pdz_bringup` | Executor: replays `motion.pkl` on the combined 14-joint JTC (`/lbr_dual_arm/joint_trajectory_controller`). `--yield` streams the reference at 100 Hz and offsets it by measured external force. `--gripper` calls the servo_gripper Trigger services. Also contains `tools/run_corrected_plan.sh`, `plan_selection.py`, `plumbers_block_kdl_parser.py`, `config/fri_cartesian_impedance_yielding.yaml` | numpy, yaml, PyKDL + kdl_parser_py (`--yield` only) |
| `lbr_dual_arm_bringup` | `hardware.launch.py`: robot_state_publisher, `ros2_control_node` (ns `/lbr_dual_arm`), joint_state_broadcaster → JTC; runs Masterthesis-vision camera collision publisher | lbr_bringup, lbr_dual_arm_description, lbr_dual_arm_moveit_config |
| `lbr_dual_arm_description` | `lbr_dual_arm.xacro` (2× iiwa7 + PDZ grippers), `dual_arm_controllers.yaml`, `lbr_{one,two}_system_config.yaml` (FRI ports, `estimated_ft_sensor`) | lbr_description, pdz_gripper_description, realsense2_description (apt) |
| `lbr_dual_arm_moveit_config` | SRDF/kinematics for `move_group_ns.launch.py`; Fabrica pickup-IK review calls `/lbr_dual_arm/compute_ik` | lbr_dual_arm_description, MoveIt |
| `pdz_gripper_description` | PDZ Slim gripper + D405 URDF/meshes | — |
| `lbr_description` (fork, submodule) | iiwa7 URDF, `lbr_system_interface.xacro` (hardware plugin wiring) | — |
| `lbr_bringup` | `LBRROS2ControlMixin` spawn helpers | — |
| `lbr_ros2_control` | Hardware SystemInterface (position cmd mode) + estimated F/T sensor → `/dynamic_joint_states` (`lbr_{one,two}_estimated_ft_sensor`), the force source for `--yield` | lbr_fri_ros2 |
| `lbr_fri_ros2` | FRI client wrapper, UDP loop, CommandGuard | lbr_fri_idl, fri |
| `lbr_fri_idl` | FRI state/command message definitions (branch `fri-1`) | — |
| `fri` | KUKA FRI client SDK 1.15 | — |
| `mv_launch` | `zed_realsense_trio.launch.py` (camera terminal) | realsense2_camera, zed_wrapper |
| `plumbers_block_description`, `kuka_lbr_control` | Gazebo-only `exec_depend`s; keep for rosdep/build | — |

### Outside the workspace
| Repo | Role |
|---|---|
| `~/Fabrica-pdz` (`kuka-learning-port`) | Plan source `logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/motion.pkl`; `planning.patch_motion_for_fixture_correction`, `planning.reseed_corrected_plan_start`, `scripts/live_fixture_relocation/0[0-3]_*.sh`; conda env `fabrica-kuka-pdz8` |
| `~/fixture-relocation-scan` | ArUco board pose scan → `fixture/fixture_pose_correction.json` |
| `~/Masterthesis-vision` (`lucas`) | `launch_host_realsense.sh`, camera extrinsics, `publish_camera_scene_objects` |
| `~/gripper` (`new_gripper`) → `ros2/servo_gripper` | `open_close_node`, `dual_grippers.launch.py`, `setup_gripper_env.sh` |

### System (ROS 2 Humble apt + vendor)
controller_manager, joint_trajectory_controller, joint_state_broadcaster, robot_state_publisher,
xacro, control_msgs, trajectory_msgs, std_srvs, MoveIt, realsense2_description / realsense2_camera,
python3-pykdl, kdl_parser_py, ZED SDK.
