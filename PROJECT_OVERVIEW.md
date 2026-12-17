# Project overview: autonomous dual-arm assembly from CAD

**Scope.** Given nothing but the **CAD geometry of the parts**, the system automatically works out *how* to assemble the object, *designs and prints a fixture* to hold it, and *executes* the assembly on two KUKA LBR iiwa 7 arms. There are **no human demonstrations, no teach-in, and no per-assembly tuning**. Everything — assembly order, grasps, fixture shape, and both arms' motions — is computed offline. At run time the arms track that plan under a **compliant controller**, which is what absorbs the contact forces during the insertions.

The offline half is the **Fabrica-pdz** package. The online half is the ROS 2 workspace, which turns Fabrica's plan into joint commands, low-level control, and FRI traffic to the KUKA cabinets.

### Automation Details

**Automated from CAD alone** — assembly order, which arm holds and which arm moves, grasp poses and their IK, the fixture's shape, and every trajectory. None of this requires a demonstration, a teleoperated trace, or hand-written waypoints, and none of it is specific to the plumbers block.

**Configured once per cell, not per assembly** — the arm model, the gripper model and the workcell geometry (`planning/robot/workcell.py`, `planning/robot/geometry.py`). This is a description of the hardware, not knowledge about the task.

**Left to the operator** — printing and bolting in the fixture, placing it at the pose the plan assumes, the cabinet impedance settings, and supervising the run.

## General

For the purpose of this research, the robots are named from the perspective of a spectator looking at the robot cell. The “left” robot is on your left-hand side, on the network 192.170.10.x (robot controller 192.170.10.2), and the “right” robot is on your right-hand side, on 192.170.20.x (robot controller 192.170.20.2). They are labelled this way on the control panels.

## Quickstart Guide

1. Startup both robots by connecting them to power supply and switching on the control boxes
2. Make sure the parts are put in the correct place in the fixture. Make sure the fixture is screwed at the correct place on the table (marked). If you have to reposition the fixture jump to 8)
3. When the system finished starting up, select “cartesian_impedance_load” program on both robot arms. 
4. Log into the workstation (pw: *123pdz123*)
5. Make sure each Ethernet cable goes to the correct robot. On this workstation the **left** robot is on the USB Ethernet adapter (`enx607d093982ab`, connection profile “Kuka Left”, PC address 192.170.10.1) and the **right** robot is on the built-in PCI port (`enp3s0`, connection profile “RJ45_KukaRight”, PC address 192.170.20.1). Test both links:  
   `ping 192.170.10.2`   (left controller)  
   `ping 192.170.20.2`   (right controller)
6. When the connection is established, start the impedance program on both smartPads. Select the 10 ms send period, then the impedance profile: the high-stiffness profile CART_IMP_CTRL_5k_1.5k_250 on the left arm and the low-stiffness **2.5k** profile on the right arm. Finally select the “POSITION” client command mode: ROS streams a 7-joint position target to each arm. The right arm is softer because it is the inserter. Both arms use the KUKA-internal Cartesian impedance controller (Figure 1).
7. Open three terminals (or Terminator panes). In **each** of them first run:  
   `source ~/gripper/ros2/servo_gripper/setup_gripper_env.sh`  
   `source ~/franka_ros2_ws/install/setup.bash`  
   Terminal 1, robot bring-up (wait until both arms log COMMANDING_ACTIVE):  
   `ros2 launch lbr_dual_arm_bringup hardware.launch.py`  
   Terminal 2, grippers (open both grippers by hand first):  
   `ros2 launch servo_gripper dual_grippers.launch.py left_initial_endpoint:=open right_initial_endpoint:=open`  
   Terminal 3, re-latch the controller setpoint, then start the executor:  
   `ros2 control set_controller_state joint_trajectory_controller inactive -c /lbr_dual_arm/controller_manager`  
   `ros2 control set_controller_state joint_trajectory_controller active -c /lbr_dual_arm/controller_manager`  
   `ros2 run lbr_dual_arm_pdz_bringup fri_cartesian_impedance_plan_executor_node --plan plumbers_block_new --gripper --time-scale 2.5`  
   `--plan plumbers_block_new` resolves to `plumbers_block_new_3`; check the `PLAN =` line. Once the run is qualified, drop `--time-scale 2.5`. The details are in §6 of the tutorial.
8. (ONLY ON FIRST TIME Fixture Positioning). You can leave the program running until the pb_top is picked up. You can position the fixture, so that the gripper is centered in the    fixture cutout for the gripper. Then stop by stopping all terminals with ctrl + c and reposition the robots near starting position with the manual teaching mode. 
9. Leave the robots running. After finishing the assembly, they will go back to the home positions. After it is done you can disassemble the construction and put it back in the fixture for reuse. 

![Figure 1: Startup Steps on the Teach Pendant](figures/startup_guide.png)

*Figure 1: Startup Steps on the Teach Pendant*

## 1. Overview

The cell turns the CAD of an assembly into a finished assembly in four stages (Figure 2). Only the first stage depends on the assembly. The other three are the same for every plan the planner produces.

**A — Offline planning (Fabrica-pdz).** A Python pipeline runs once per assembly on any Linux workstation. Its inputs are one mesh per part and a fixed description of the cell: two LBR iiwa 7 arms on bases 84 cm apart, the PDZ gripper with 8 mm pads, and the 111 × 115 cm table. The pipeline finds an order in which the parts can be inserted (precedence) and grasps that the arms can reach (grasps and IK). It then picks a sequence that gives every step to the **hold** arm (left, `lbr_one`) or the **move** arm (right, `lbr_two`), and designs a fixture that holds each part at a known pickup pose. Finally it plans collision-free joint paths for both arms and replays every insertion densely to check them. Nothing in this stage is taught or demonstrated.

**B — Plan directory (the hand-over).** The planner writes one directory, and two things in it reach the cell. `motion.pkl` is the complete joint-space timeline of the demo. The fixture print set comes with the pose at which the fixture was planned (`fixture/nominal_world_pose.json`). The fixture is printed and screwed to the table at that pose. No Fabrica code runs on the cell PC: the ROS side only reads files.

**C — Execution (ROS 2).** On the cell PC a single node, `fri_cartesian_impedance_plan_executor_node`, reads `motion.pkl` and works through it in order. It re-times each arm path for the real robot and sends it as one 14-joint `FollowJointTrajectory` goal to the `joint_trajectory_controller`. Each gripper entry becomes a service call or command to that arm's servo gripper. The executor waits for every step to finish before it starts the next, so the demo is one sequential script with only one arm moving at a time. Chapter 6 describes this node and the nodes around it.

**D — Compliant control (KUKA cabinets).** The `joint_trajectory_controller` samples the trajectory at 100 Hz. `lbr_ros2_control` streams the resulting joint positions to both Sunrise cabinets over FRI every 10 ms. Each cabinet runs KUKA's `CARTESIAN_IMPEDANCE_CONTROL`, which treats the streamed configuration as the rest point of a Cartesian spring–damper. When a part touches its mate, the arm gives way instead of forcing it. This compliance lets an open-loop plan complete its insertions even though fixture placement, print tolerance and calibration leave millimetre-scale errors.

*Open loop* means that nothing on the ROS side measures the parts or the fixture to correct the plan: the plan is replayed exactly as it was planned. Only two kinds of feedback are used at run time. The arms' joint states anchor each trajectory and stop the run if an arm falls too far behind. With the optional `--yield` flag, the force estimated from the joint torques also moves the reference during insertions.

![Figure 2: End-to-end pipeline, from part CAD to compliant motion on the two arms. Only the plan directory crosses from planning to execution.](figures/fig_pipeline.png)

*Figure 2: End-to-end pipeline, from part CAD to compliant motion on the two arms. Only the plan directory crosses from planning to execution.*

## 2. What happens during one run

The demo plan `plumbers_block_new_3` has **43 entries**: 22 arm paths and 21 gripper commands. The arm paths hold 6,010 waypoints, about 200 s of motion at the nominal 30 fps; `--time-scale 2.5` stretches this to about 8 minutes. The five parts are 0 pipe, 1 screw A, 2 base, 3 top and 4 screw B. A run goes through these phases:

1. **Start-up.** The executor finds the plan directory, loads `motion.pkl` and waits for the controller's action server. With `--gripper` it also waits for both grippers' services and opens both grippers. It does **not** calibrate them: if a gripper has lost its calibration, for example after a power cycle, call `~/calibrate` by hand first. It skips the plan's own `init` gripper entries, because the grippers have just been put in a known state.
2. **Start pose (entries 0–1).** Both arms move to the shared start configuration. The first goal starts from wherever the arms are standing, so jog them close to this pose before you start (tutorial §6.4).
3. **Holder takes the base (entries 4–7).** The left arm opens, moves to the fixture, grasps part 2 (base) and carries it to the assembly pose. It holds it there while the right arm works.
4. **Mover inserts the parts (entries 8–38).** The right arm handles part 3 (top), part 1 (screw A), part 0 (pipe) and part 4 (screw B), in that order. For each part it widens the jaws, moves to the part's pickup in the fixture (`switch`), closes on it, carries it over (`transport`), inserts it (`assembly`), lets go and moves away. Before part 4, the left arm re-grips the sub-assembly (entries 29–31).
5. **Release and park (entries 39–42).** The left arm lets go of the finished assembly and moves away, and both grippers close to their park position.
6. **End.** The executor opens both grippers so that no part is left clamped, and exits. If you press Ctrl-C, or anything fails at any point, it calls `~/stop` on both grippers instead, which also drops a part that is being held. In every logged run that got this far, the run ended one step earlier: the final park close of a gripper failed and the executor aborted (see Known problems, Grippers).

The insertions are the four `assembly` entries: short, mostly straight moves of the right arm, for example 30 waypoints (1 s) for the top. During these moves the cabinet impedance takes up the contact. The top insertion (entry 12) was made a few millimetres deeper after planning, using the press-down scripts that are kept in the plan directory (§3.1, step 8).

## 3. The offline planner (Fabrica-pdz)

`planning/run_planning.sh EXP_NAME ASSEMBLY kuka-pdz-8` runs all six stages in order and writes one plan directory, logs/EXP_NAME/ASSEMBLY/. The third argument selects the arm and gripper; without it the script plans for a Franka Panda. With the PDZ gripper, stages 3 and 4 are done together by run_regrasp_seq_plan.py. The demo uses the plan directory `logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/`.

| # | Stage | Produces |
|---|---|---|
| 1 | Precedence planning | Directed graph of which parts must precede which |
| 2 | Grasp planning + arm IK | Candidate grasps per part, filtered for reachability |
| 3 | Sequence planning | A feasible assembly sequence with hold/move arm roles |
| 4 | Sequence optimisation | The sequence refined for fewer re-grips and fixture changes |
| 5 | **Fixture generation** | `fixture.obj` — a holder synthesised to constrain the sub-assembly |
| 6 | Arm motion planning | Collision-free dual-arm trajectories → `motion.pkl` |

### 3.1 Tutorial: making a plan and handing it to the cell

The planner runs on Ubuntu 22.04 (x86-64) and needs no GPU. It does not have to run on the cell PC. The rig PC has a working copy at `~/Fabrica-pdz` with the conda environment `fabrica-kuka-pdz8`. The steps below are the ones that produced `plumbers_block_new_3`. The full references are `REPRODUCE_KUKA_PDZ8.md` and `docs/aruco_pickup_fixture_quickstart.md` in the repository.

**Branches.** Use branch `kuka-learning-port` (head of 2026-12-17). It has the planner as it was for the demo on 2026-09-15, including the nominal-pose export (step 6) and the demo plan itself. `dual-arm-kuka` (last commit 2026-09-02) has the planner, the two reviewed reference plans (`logs/kuka_pdz8_table111x115/`) and the ArUco fixture option (step 4), but not the nominal-pose export or the demo plan.

**Step 1 — Install.** Do this once per machine. Do not source ROS in this shell, because the ROS Python shadows the conda packages.

```
git clone --recurse-submodules --branch kuka-learning-port \
    https://github.com/JulienCasalini/Fabrica-pdz.git
cd Fabrica-pdz            # rig PC: already at ~/Fabrica-pdz
sudo apt-get install -y build-essential cmake pkg-config ffmpeg graphviz xvfb \
    libgl1-mesa-dev libglu1-mesa-dev libx11-dev libxi-dev libxrandr-dev \
    libxinerama-dev libxcursor-dev libxxf86vm-dev
conda env create -f environment-kuka-pdz8.yml
conda activate fabrica-kuka-pdz8
python -m pip install ./simulation                      # builds the RedMax simulator
python planning/check_kuka_pdz8_reproduction.py         # fast preflight
python planning/check_kuka_pdz8_reproduction.py --deep  # dense replay of the shipped plans
```

The deep check should report `fresh dense validation passes` for both shipped plans.

**Step 2 — Look at an existing plan.** This needs a desktop session with OpenGL.

```
bash rendering/run_rendering_opengl.sh kuka_pdz8_cm_aruco plumbers_block \
    --run plumbers_block_new_3 --paused
```

Space plays and pauses, S and F change the speed, and you orbit with the mouse. The viewer also writes `traj.npy`, which only the Gazebo replay uses.

**Step 3 — Plan a new assembly from CAD.** Put one OBJ per part, named `0.obj` … `N.obj`, in `assets/fabrica/<assembly>/`. The meshes are in centimetres and placed in their assembled positions. Then run all six stages:

```
bash planning/run_planning.sh my_exp <assembly> kuka-pdz-8
# -> logs/my_exp/<assembly>/  precedence.pkl  grasps.pkl  tree_opt.pkl  fixture/  motion.pkl
```

Precedence planning is the stage that varies most between machines. For the two reviewed assemblies (plumbers block, cooling manifold), use `NUM_PROC=8 bash planning/run_kuka_pdz8_targets.sh my_exp` instead: it reuses the reviewed precedence graphs and recomputes everything else. Budget 30–60 minutes. The motion-planning stage alone takes about 5 minutes for the plumbers block. RRT run times differ between CPUs.

**Step 4 — Make the ArUco fixture and re-plan the motion.** This is how the demo plan was made. It reuses the reviewed sequence and grasps, rebuilds the fixture with an ArUco board and 8 mm mounting holes on a 5 cm grid, then re-plans the pickup and transport motions for the new fixture. The driver refuses to write into a directory that is not empty.

```
REF=logs/kuka_pdz8_table111x115/plumbers_block
OUT=logs/kuka_pdz8_cm_aruco/my_plumbers_block
python planning/prepare_kuka_pdz8_reproduction.py --reference-dir "$REF" --output-dir "$OUT"
cp "$REF"/grasps.pkl "$REF"/tree_opt.pkl "$OUT"/
python planning/run_fixture_gen.py --assembly-dir assets/fabrica/plumbers_block \
    --log-dir "$OUT" --optimized --markers aruco          # 25 x 20 cm board (default)
python planning/run_motion_plan_reliable.py --assembly-dir assets/fabrica/plumbers_block \
    --log-dir "$OUT" --optimized --seeds 0,1,2,3,4
```

`run_motion_plan_reliable.py` tries the seeds in order and keeps the first plan that passes the dense insertion replay. If every seed fails, it restores the previous files unchanged. For an assembly with more parts, pass `--marker-max-footprint 30 30` to the fixture step. Never go above 30 × 30 cm, the largest fixture the cell's table model allows.

**Step 5 — Validate.** Run an independent dense collision and insertion replay:

```
python -c "from planning.validate_assembly_motion import validate; \
print(validate('assets/fabrica/plumbers_block', 'logs/kuka_pdz8_cm_aruco/my_plumbers_block'))"
```

Accept the plan only if this prints `success: True` and `failures: []`. For the plumbers block it checks 4 insertion segments with 952 samples. `stats.json` and `validation.json` in the plan directory record the result.

**Step 6 — Export the nominal fixture pose.** This writes `fixture/nominal_world_pose.json`, which gives the board pose in the world frame and in both arm-base frames:

```
python -m planning.tools.export_fixture_nominal_pose --log-dir "$OUT"
```

**Step 7 — Print and mount the fixture.** Print `fixture/fixture.3mf`, the three-material set: body, light marker inlay and black marker fill. The same parts are also available as `fixture_body.stl`, `fixture_markers_white.stl` and `fixture_markers_black.stl` (in millimetres). Use matte filaments and 0.15–0.20 mm layers. The ArUco markers are not used in the open-loop demo, but the board still marks the fixture's orientation. Screw the fixture down through the 8 mm holes at the pose from step 6. This placement is the plan's main assumption, and nothing at run time checks it.

**Step 8 — Optional: patch an insertion depth.** If a part does not seat fully on the rig, its insertion can be made deeper without re-planning. This was done for the top (part 3) of `plumbers_block_new_3`:

```
python logs/kuka_pdz8_cm_aruco/plumbers_block_new_3/patch_pb_top_pressdown_generalized.py \
    "$OUT" 0.2            # dry run: press 0.2 cm deeper; add --write to apply
```

The script re-solves IK for the 30 waypoints of entry 12 and keeps a backup of `motion.pkl` and `commands.pkl`. The patched entry is no longer covered by the step 5 validation.

**Step 9 — Hand the plan to the cell.** Copy the plan directory to the cell PC, or commit it as was done for `plumbers_block_new_3` (`.gitignore` exception, Fabrica-pdz commit `54d6e7a`). Then either pass the directory to the executor directly:

```
ros2 run lbr_dual_arm_pdz_bringup fri_cartesian_impedance_plan_executor_node \
    ~/Fabrica-pdz/logs/kuka_pdz8_cm_aruco/my_plumbers_block --time-scale 2.5
```

or add a named entry to `lbr_dual_arm_pdz_bringup/config/plan_selection.yaml` (`log_dir:` pointing at the directory) and run with `--plan <name>`. A new plan always runs first arm-only at `--time-scale 2.5` with the E-stop in hand. Add `--gripper` only after that.

**Safety boundary.** The planner's results are offline collision, kinematic and table-footprint checks. They do not authorise running the plan on the cell. Before a new plan runs on the cell, check the frames and calibration, payloads, cable clearance and speeds, and commission it supervised at low speed.

## 4. Interfaces

The ROS 2 side (execution) does not depend on the planner code. It only reads the trajectory and motion files generated at the previous step. 

| Artifact | Produced by | Consumed by |
|---|---|---|
| `motion.pkl` | Stage 6 | `fri_cartesian_impedance_plan_executor_node`, replayed as `FollowJointTrajectory` goals |
| `fixture_body.stl` | Stage 5 → `prepare_fixture_printing.py` | The 3D printer, then the physical cell |
| `traj.npy` | Stage 6 | Gazebo held-part visualisation only |

## 5. Run time Control

The executor sends one combined 14-joint trajectory goal per plan entry to a single `joint_trajectory_controller`, so both arms stay synchronised. Below that, `lbr_ros2_control` presents the arms as a ros2_control `SystemInterface`, and `lbr_fri_ros2` runs the 10 ms FRI UDP loop to the two Sunrise cabinets.

![Figure 3: The control chain for one plan entry. Green: the executor (once per entry). Blue: ros2_control at 100 Hz. Purple: the KUKA cabinet. Orange: the optional force-yielding layer.](figures/fig_control.png)

*Figure 3: The control chain for one plan entry. Green: the executor (once per entry). Blue: ros2_control at 100 Hz. Purple: the KUKA cabinet. Orange: the optional force-yielding layer.*

**Compliance lives in the cabinet, not in ROS.** Each cabinet runs KUKA's own `CARTESIAN_IMPEDANCE_CONTROL` while ROS streams *position* setpoints over FRI. The arm therefore yields on contact instead of forcing a misaligned part — the property that makes the insertion phases survive the millimetre-scale errors that a purely offline plan inevitably carries.

- `--yield` reads the FRI-estimated external force and offsets the streamed reference at 100 Hz during `insert` phases, adding a second, software-side compliance term.

Figure 3 follows one plan entry down the chain.

**Re-timing in the executor.** Fabrica plans the waypoints 1/30 s apart, without regard to the real arm's limits. Before sending a path, the executor lengthens every segment until no joint needs more than 30 % of its maximum velocity. This also applies to the first segment, which runs from the arm's actual pose to the start of the path. The executor then models the quintic spline the controller will build and lengthens any segment whose peak acceleration would exceed 7.5 rad/s². It never shortens a segment, and `--time-scale` slows everything down further. This step is needed because `lbr_fri_ros2`'s `CommandGuard` throws an error, which takes down the whole hardware interface, as soon as a commanded step implies a joint velocity above the limit. Consecutive plan entries do not always join up, and the first goal starts from wherever the arms happen to be.

**One goal per entry, both arms in it.** Every goal names all 14 joints. The arm that is not moving is held at its last commanded configuration, so both arms stay under one controller and cannot drift apart. Each goal starts from the setpoint the controller is already holding (`--seam-anchor commanded`), so the reference does not jump when a goal is accepted. A one-cycle jump of 1–2° at a goal start once caused a cabinet protective stop. The goal carries a path and goal tolerance of `--divergence-tol-deg` (10°). A larger lag between command and measurement stops the plan.

**Controller and hardware interface.** Every trajectory point carries a position, velocity and acceleration, so the `joint_trajectory_controller` interpolates with continuous acceleration (quintic). At each 100 Hz cycle it writes a position command. The `lbr_ros2_control` hardware interface smooths the command (time constant 0.04 s) and checks it against the URDF limits. It then sends it to the cabinet in FRI `POSITION` client command mode. When the cabinet reports Cartesian impedance mode, the FRI client turns off its open-loop position option by itself, so the ROS side needs no extra setting.

**Compliance in the cabinet.** The cabinet takes the streamed joint configuration, computes the Cartesian pose it describes, and pulls the tool towards that pose with a spring of stiffness K and a damper D. The null space and gravity are handled inside the cabinet. K and D come from the impedance profile picked on the smartPad when the application starts: a stiff profile for the holder (left) and a softer one for the inserter (right), see Figure 1 and §5.1 of the tutorial. A position error therefore turns into a bounded force instead of a fight. On the right arm (2,500 N/m), for example, a 2 mm misalignment pushes with only 5 N.

**What the compliance costs.** The same spring also gives under the weight of a carried part, so the arm lags the command during carry moves (about 1.8° on the worst joint has been seen). There is no payload compensation. For the same reason the arm rarely settles inside the controller's goal tolerance, so the executor accepts `GOAL_TOLERANCE_VIOLATED` as long as the remaining error is under `--divergence-tol-deg`.

**Optional force yielding (`--yield`).** This adds a second, software-side spring on top of the cabinet's. During insertion phases the executor streams the reference itself at 100 Hz. On each axis, any part of the estimated force above a threshold F₀ moves the reference by (|F| − F₀)/K_y, up to 10 mm. A damped inverse-kinematics step turns that offset into joint positions. The force comes from the cabinet's external joint torques, not from a force sensor (see `force data/` for its noise). The layer only acts on phases whose description contains the yield token. The default token is `insert`, but this plan calls its insertions `assembly`, so as delivered `--yield` changes nothing (see Known problems in §4.3 of the checklist).

### A note on the learned policy

Upstream Fabrica also trains **two-part assembly policies in Isaac Gym** and runs them as a *residual* on top of the planned motion (`run.py --residual --checkpoint-path …`). **The delivered KUKA flows do not use this.** Both documented flows replay the plan open-loop and rely on cabinet impedance for compliance; `python3-torch` appears in `package.xml` for an RL executor that this run does not invoke. Treat the learned-policy path as an upstream capability that has not been brought over to this cell.

Flow A is the one this submission documents in detail, and it needs no cameras, no vision packages, no MoveIt at run time, and no conda.

## 6. Nodes running in the demo

The demo uses three terminals. Figure 4 shows the ROS 2 nodes they start, arranged around the executor, which is the only node that knows about the plan. The other nodes are general-purpose and would serve any plan without changes. The numbers on the arrows refer to the interface table in §6.2.

![Figure 4: The nodes of the open-loop demo, arranged around the plan executor. Solid: commands. Dashed: feedback. Dotted: used only with --yield. Numbers refer to the table in §6.2.](figures/fig_nodes.png)

*Figure 4: The nodes of the open-loop demo, arranged around the plan executor. Solid: commands. Dashed: feedback. Dotted: used only with --yield. Numbers refer to the table in §6.2.*

| **Node** | **Started by** | **Role in the demo** |
|---|---|---|
| **`fri_cartesian_impedance_plan_executor_node`** | Terminal 3, `ros2 run lbr_dual_arm_pdz_bringup …` | The sequencer. It reads `motion.pkl`, re-times and sends every arm path, drives both grippers and applies the abort rules. It is the only node that knows the plan. |
| `controller_manager` (`ros2_control_node`) | Terminal 1, `lbr_dual_arm_bringup hardware.launch.py` | Runs the 100 Hz control loop and hosts the two controllers below plus one hardware interface per arm. |
| `joint_trajectory_controller` | Terminal 1 (spawned once the broadcaster is up) | Accepts the executor's 14-joint goals, interpolates them, and writes position commands for both arms every cycle. Checks path and goal tolerances. |
| `joint_state_broadcaster` | Terminal 1 | Publishes `joint_states` and `dynamic_joint_states`; the latter includes each arm's estimated force/torque. |
| `lbr_one` / `lbr_two` hardware interfaces | Terminal 1 (plugins inside the controller manager, not separate nodes) | One FRI client per arm, on UDP ports 30200 and 30201. Each sends the setpoint, reads the measured joints and external torques, estimates the end-effector force and runs `CommandGuard`. |
| `robot_state_publisher` | Terminal 1 | Publishes the URDF of both arms with the PDZ grippers on `robot_description`, and the TF tree. The executor reads the URDF only with `--yield`. |
| `camera_scene_publisher` (script from `Masterthesis-vision`) | Terminal 1, after the controllers | Adds the camera rig to the MoveIt planning scene. The open-loop demo does not use it, but `hardware.launch.py` fails if the repository is missing (see Known problems). |
| `/left/gripper_controller`, `/right/gripper_controller` (`servo_gripper` `open_close_node`) | Terminal 2, `servo_gripper dual_grippers.launch.py` | One node per gripper, each on its own USB-serial adapter. Calibrates, opens and closes the gripper, holds a part when the jaws stall on it, and publishes its state. |

### 6.1 The executor in detail

The executor is a Python (rclpy) node in the package `lbr_dual_arm_pdz_bringup`. Its class `FriCartesianImpedancePlanExecutor` combines the shared base class `PlanExecutor` (`plan_executor_node.py`, used by every executor variant) with `CartesianImpedanceYieldMixin` (force yielding). Compared with the position-control executor, it changes two things: it always uses the single combined 14-joint controller under `/lbr_dual_arm`, and it accepts goal-tolerance misses caused by the compliant arm. It sends no stiffness or damping to the cabinets; those stay on the smartPad.

**Start-up**

1. Parse the arguments. Launch-file syntax such as `plan:=…` passed to `ros2 run` is rejected, because ROS would otherwise drop it silently and run the wrong plan.
2. Find the plan, taking the first of: a plan directory given as an argument, then `--plan NAME` from `config/plan_selection.yaml`, then that file's `active_plan`, then a built-in default. Print `PLAN = … / log_dir = …`. Always check this banner.
3. Load the yield settings: code defaults, overridden by the installed `fri_cartesian_impedance_yielding.yaml`, overridden by the command line. Print a `YIELD:` line with the values in use.
4. Load `motion.pkl` and subscribe to `/lbr_dual_arm/joint_states`. Wait up to 20 s for the `follow_joint_trajectory` action server, then read the controller's held setpoint so that the first goal starts from it. If that setpoint is far from the measured pose, refuse to use it (stale-setpoint guard).
5. With `--gripper`: check that all four services exist on `/left` and `/right`, then call `~/open` on both grippers. `~/calibrate` is not called. If a gripper has lost its calibration, run `ros2 service call /left/gripper_controller/calibrate std_srvs/srv/Trigger` (and the same for `/right`) before starting.
6. With `--yield`: wait for `robot_description`, build the two arm chains for PyKDL and subscribe to `dynamic_joint_states`.

**Main loop.** The executor goes through the entries of `motion.pkl` in order and blocks on each one:

- **Arm entry.** Read the joint states again. Choose the start point: the last commanded configuration if the arm is within 5° of it, otherwise the measured pose, with a warning. Build the 14-joint path with the other arm held still. Re-time it (Figure 3) and send it as one goal. Wait for the result: `SUCCESSFUL` continues. `GOAL_TOLERANCE_VIOLATED` with an error under 10° logs the remaining error and continues. Anything else stops the plan, or is logged and skipped if `--on-failure continue` is set.
- **Insertion entry with `--yield`.** If the entry's description contains the yield token, the executor does not send a goal. It streams the nominal quintic at 100 Hz on the controller's `joint_trajectory` topic and adds the force offset at each tick. It stops if the command and the measurement drift more than 10° apart.
- **Gripper entry.** What happens depends on the description. `init` entries are skipped. A `close` that grasps a part (the part is carried next, or this grip is reopened later) sends a full-close position command. The executor waits for `holding` or `stopped`, then waits 2 s for the grip to settle. A `close` that is not a grasp calls `~/close` (park). An `open` of at least 0.98 calls `~/open`, and smaller openings send `~/position_command` = 1 − open_ratio. Each gripper motion times out after 30 s.

**End and abort.** When the plan is complete, the executor opens both grippers. On Ctrl-C or any exception it calls `~/stop` on both grippers and exits; a part that is being held then falls.

**What it does not do.** Each of these is listed under Known problems. The executor does not check that a grasp succeeded, and it has no watchdog that notices a cabinet protective stop while a goal is running. It does no collision checking at run time, and it does not measure the fixture or compensate the payload.

**Command-line options**

| **Option** | **Default** | **Effect** |
|---|---|---|
| `PLAN_DIR` (positional) | — | Plan directory with `motion.pkl`; overrides `--plan`. |
| `--plan NAME` / `--list-plans` / `--plan-config PATH` | `active_plan` | Choose a named plan from `plan_selection.yaml` / list the names / use another copy of that file. |
| `--gripper` | off | Drive the servo grippers. Without it, the run is arm-only and gripper entries are logged and skipped. |
| `--time-scale K` | 1.0 | Stretch every segment by K, applied after the velocity limiting. Use 2.5 for first runs. |
| `--divergence-tol-deg D` | 10 | Path and goal tolerance per joint. ≤ 0 turns the check off. |
| `--on-failure raise\|continue` | raise | Whether a failed goal stops the plan. |
| `--seam-anchor commanded\|measured` | commanded | Where each goal starts: the held setpoint, or the measured pose. |
| `--exact-spline-acceleration-limit A` | 7.5 rad/s² | Override the acceleration cap in `trajectory_timing.yaml` for this run. |
| `--yield` | off | Turn on force yielding for phases whose description contains the token. |
| `--yield-token STR` | `insert` | The phase-description substring for yielding. For this plan it has to be `assembly`. |
| `--yield-stiffness` / `--yield-force-threshold` / `--yield-max-offset-mm` | 750 N/m / 3 N / 10 mm | Yield gain, dead band and limit. These defaults come from the installed YAML; the values in the code are 1,000 N/m and 4 N. |
| `--yield-config PATH` | installed YAML | Use a different file for the advanced yield settings. |

### 6.2 Interfaces between the nodes

| **#** | **Name (under `/lbr_dual_arm` unless shown)** | **Type** | **Purpose** |
|---|---|---|---|
| ① | `/left\|right/gripper_controller/calibrate`, `/open`, `/close`, `/stop` | `std_srvs/Trigger` services | Opening both grippers at start-up, full open, park close, and dropping the grip on abort. `~/calibrate` is only called by hand. |
| ② | `/left\|right/gripper_controller/position_command` | `std_msgs/Float64` topic, 0 = open … 1 = closed | Pre-grasp widening, closing for a grasp (stalling on the part gives `holding`), releasing. |
| ③ | `/left\|right/gripper_controller/state` | `std_msgs/String`: stopped, opening, closing, holding | Tells the executor when a gripper move is finished. |
| ④ | `joint_trajectory_controller/follow_joint_trajectory` | `control_msgs/FollowJointTrajectory` action | One goal per arm entry. With `--yield`, insertion phases are streamed on `joint_trajectory_controller/joint_trajectory` instead. |
| ⑤ | `joint_trajectory_controller/state` | `control_msgs/JointTrajectoryControllerState` | The setpoint the controller holds, read at start-up to anchor the first goal and catch a stale setpoint. |
| ⑥ | `joint_states` | `sensor_msgs/JointState` | Measured pose, used to anchor goals, for the 5° drift check and in the residual reports. |
| ⑦ | `dynamic_joint_states` | `control_msgs/DynamicJointState` | Estimated force of each arm (`lbr_one_estimated_ft_sensor`, `lbr_two_estimated_ft_sensor`), used with `--yield` only. |
| ⑧ | `robot_description` | `std_msgs/String`, transient local | URDF for the yield Jacobians, used with `--yield` only. |

## 7. Where to look next

| Question | Document |
|---|---|
| How do I run the demo? | `TUTORIAL_OPEN_LOOP.md` |
| Both flows, all failure modes | `TUTORIAL.md` |
| What every package and repo does | `DEPENDENCY_SCHEMATIC.md` |
| State of the real-rig run | `HANDOFF.md` |
| What still has to be pushed or cleaned up | `ARCHIVE_GAPS.md` |
| Noise characteristics of the FRI force estimate | `force data/FORCE_DATA.md` |
