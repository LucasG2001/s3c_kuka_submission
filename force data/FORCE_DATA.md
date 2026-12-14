# KUKA cell: force data

**Date:** 2026-12-14
**Scope:** What force/torque data exists in the recorded real-rig rosbags, and the noise profile of that data.
**Short answer:** No bag contains data from a physical F/T sensor. All force data is the **FRI model-based
estimate** (from the joint torque sensors). Its noise is tiny, but it has a pose- and payload-dependent **offset
of 0.1–1 N, and about 4–5 N on fz at rest**, so the offset is what limits it, not the noise.

Contents of this folder:
- `plots/01_wrench_psd_hist.png`, `plots/01_ext_torque_psd_hist.png`: amplitude spectral density and histograms of the static noise
- `plots/02_allan_deviation.png`: Allan deviation (drift vs averaging time)
- `plots/03_timeseries_<bag>.png`: raw signals, with the static windows used shaded green
- `tables/noise_profile_summary.json` (pooled + per bag), `tables/noise_profile_per_bag.csv`
- `scripts/extract.py`, `scripts/analyze.py`: reproduce it (see §5)

---

## 1. Which bags have force data

| Bag | Length | Arms moving | Force data |
|---|---|---|---|
| `~/Grasp_Planning/rosbag2_2026_09_01-11_30_40` | 36 s | lbr_two | `lbr_two` wrench topic + `estimated_ft_sensor` + 7× `external_torque` |
| `~/Grasp_Planning/rosbag2_2026_09_01-11_39_45` | 33 s | lbr_two | same |
| `~/Grasp_Planning/rosbag2_2026_09_01-11_35_37` | 31 s | lbr_two | same |
| `~/pb:_top` (copy: `Grasp_Planning/artifacts/rosbags/pb_top_plumbers_block_part3`) | 5 s | neither | `lbr_one` wrench; forces live, **torques frozen at 0** |
| `~/pl_new` | 207 s | both | 14× `external_torque` (both arms). Its single `estimated_ft_sensor` is **unusable**, see §4 |
| other `Grasp_Planning/rosbag2_2026_09_01-*`, `artifacts/rosbags/policy_*` | 25–55 s | one arm | single-arm runs (not analysed here) |

- **Topic:** `/lbr_dual_arm/<arm>_control/<arm>_force_torque_broadcaster/wrench` (`geometry_msgs/WrenchStamped`, frame
  `<arm>_link_ee`, 100 Hz).
- **Same data twice:** this topic is identical (same min/max on every axis) to the `estimated_ft_sensor` pseudo-joint in
  `dynamic_joint_states`, so it is the FRI estimate republished, not a separate sensor.
- **In the 09_01 bags `lbr_one` is completely idle:** every position sample is identical and it has no wrench.
- **No physical F/T data:** the only physical F/T data on this PC is Franka data (`~/emre_data`, `ft_compensation.csv`), not KUKA.

## 2. Method

- **Stationary windows only:** all 7 joints of the arm move < 2·10⁻⁴ rad within ±0.1 s. 0.3 s is trimmed off each end of a
  window, and windows must be ≥ 1 s. That gives 64 s of static wrench data for `lbr_two`, 4 s for `lbr_one`,
  and 108 s / 157 s of static joint-torque data for `lbr_two` / `lbr_one`.
- **Noise:** each window is linearly detrended; the residual is the noise.
- **Bias spread:** the std of the window means, i.e. how much the resting value shifts from one pose to the next.

## 3. Results

### 3.1 Estimated wrench, `lbr_two` (pooled over the three 09_01 bags)

| Axis | σ | 99 % of samples within | Spread of the resting value between poses (per bag) | Resting mean |
|---|---|---|---|---|
| fx | 0.0025 N | 0.008 N | 0.54 / 0.60 / 1.10 N | −0.14 … 0.65 N |
| fy | 0.0010 N | 0.004 N | 0.76 / 0.26 / 0.06 N | −0.32 … 0.31 N |
| fz | 0.0101 N | 0.030 N | 0.35 / 0.08 / 0.47 N | **4.09 … 4.15 N** |
| tx | 0.0050 Nm | 0.017 Nm | 0.41 / 0.18 / 0.37 Nm | −0.48 … −0.21 Nm |
| ty | 0.0018 Nm | 0.006 Nm | 0.14 / 0.10 / 0.07 Nm | 0.14 … 0.21 Nm |
| tz | 0.0013 Nm | 0.004 Nm | 0.11 / 0.04 / 0.13 Nm | 0.06 … 0.10 Nm |

- **`lbr_one`** (from `pb:_top`, 4 s only): fx σ 0.0009 N, fy 0.0004 N, fz 0.0064 N; resting fz = **5.21 N**.
  Its torque channels are exactly 0 for the whole bag.
- **During motion:** the estimate swings by about ±1 N (fz up to about 5 N, see `plots/03_timeseries_gp_113040.png`).

### 3.2 Per-joint `external_torque`, σ when static

| Joint | A1 | A2 | A3 | A4 | A5 | A6 | A7 |
|---|---|---|---|---|---|---|---|
| lbr_two [Nm] | 0.0095 | 0.0093 | 0.0064 | 0.0049 | 0.0028 | 0.0022 | 0.0007 |
| lbr_one [Nm] (`pl_new`) | 0.027 | 0.032 | 0.019 | 0.015 | 0.004 | 0.006 | 0.002 |

`lbr_one` is about 3× noisier. Its A1 and A2 show spiky jitter even at rest (`plots/03_timeseries_pl_new.png`).

### 3.3 Character of the noise

- **Already filtered.** Consecutive samples are strongly correlated (lag-1 autocorrelation 0.75–0.95), so this is not white noise.
- **Band-limited.** Most of the power is at 5–15 Hz, with peaks around 6, 12 and 15 Hz. That looks like
  controller or structural vibration, not sensor noise. Above 20 Hz the floor is about 1·10⁻⁴ N/√Hz on fz and about 1·10⁻⁵ on the other axes.
- **Heavy-tailed.** Excess kurtosis is 3–38 for the wrench and up to about 175 for single joints: occasional spikes.
- **Drift.** The Allan deviation rises again beyond τ ≈ 0.2 s, so averaging longer does not make it more accurate.
- **No quantization step** is visible (float64, steps < 10⁻⁷).

## 4. Implications and caveats

1. **Contact thresholds must clear the offset, not the noise.** The noise (about 0.03 N) is irrelevant compared with the
   0.1–1 N shift between poses and the ±1 N swing during motion. A practical contact threshold is about 1–2 N above
   the resting value, or re-zero (tare) the estimate at the start of each contact phase.
2. **Interaction with `--yield` (to verify on the rig).** `fri_cartesian_impedance_yielding.yaml` applies a per-axis deadband
   of `force_deadband_n: 4.0` N **without tare**. In these bags the resting fz is 4.1–5.2 N with nothing in contact
   (probably the gripper mass / payload model), so at 1000 N/m the arm could yield about 0.1–1.2 mm on z
   in free space. The bags are from Sep 2026, so the payload configuration may have changed since. Check
   `ros2 topic echo /lbr_dual_arm/dynamic_joint_states` at rest before an insert, or tare at the start of each phase.
3. **The `pl_new` estimated wrench is unusable.** That recording has a single pseudo-joint `estimated_ft_sensor` for both arms,
   and it reads exactly 0 almost the whole time. That is consistent with a name collision between the two arms or a deadband. The current stack
   publishes `lbr_one_estimated_ft_sensor` / `lbr_two_estimated_ft_sensor` separately (TUTORIAL §5 preflight),
   so this looks like a bug that was fixed later. The per-joint `external_torque` in `pl_new` is fine.
4. **The `pb:_top` torque channels are frozen at 0.** Treat that bag's torques as missing.
5. **No dual-arm bag with a real F/T sensor exists.** For ground-truth contact forces a physical sensor would need to be added.

## 5. Reproduce

```bash
source /opt/ros/humble/setup.bash
cd scripts
python3 extract.py ~/Grasp_Planning/rosbag2_2026_09_01-11_30_40 gp_113040.npz   # repeat per bag (see BAGS in analyze.py)
python3 analyze.py        # writes the tables and plots into the current folder
```
Uses only stock Humble message types plus numpy, scipy and matplotlib. A working copy with the extracted `.npz` files is in `~/ft_noise_profile/`.
