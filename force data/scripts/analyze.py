"""Noise profile of KUKA LBR FRI force/torque estimates (estimated_ft_sensor wrench + per-joint external_torque).

Noise is characterised only on stationary windows (arm joints move < TOL rad within +-0.1 s),
with each window's linear trend removed, so arm motion / dynamics-model error is excluded.
Between-window offset spread is reported separately as "bias variability".

Run extract.py first (one npz per bag), then: python3 analyze.py
"""
import json, csv
import numpy as np
from scipy import signal, stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

FS = 100.0          # FRI state rate recorded in all bags (dt_med = 10 ms)
TOL = 2e-4          # rad, stationarity threshold
EDGE = 0.3          # s trimmed off each end of a static window (settling)
MINLEN = 1.0        # s

BAGS = [  # (npz, dynamic_joint_states prefix, arms, has wrench topic, estimated_ft trustworthy)
    ('gp_113040', 'lbr_two_control', ['lbr_two'], True, True),
    ('gp_113945', 'lbr_two_control', ['lbr_two'], True, True),
    ('gp_113537', 'lbr_two_control', ['lbr_two'], True, True),
    ('pb_top',    'lbr_one_control', ['lbr_one'], True, True),
    ('pl_new',    'lbr_dual_arm',    ['lbr_one', 'lbr_two'], False, False),  # single shared estimated_ft slot for 2 arms
]
WAX = ['fx', 'fy', 'fz', 'tx', 'ty', 'tz']
EFT = ['force.x', 'force.y', 'force.z', 'torque.x', 'torque.y', 'torque.z']


def static_mask(d, prefix, arm):
    J = [f'djs/{prefix}/{arm}_A{i}/position' for i in range(1, 8)]
    t = d[J[0]][:, 0]
    Q = np.stack([d[j][:, 2] for j in J], 1)
    k = 10
    from numpy.lib.stride_tricks import sliding_window_view
    Qp = np.pad(Q, ((k, k), (0, 0)), mode='edge')
    win = sliding_window_view(Qp, 2 * k + 1, axis=0)
    dq = (win.max(-1) - win.min(-1)).max(1)
    return t, dq < TOL


def windows_from_mask(t, m):
    out, i = [], 0
    while i < len(m):
        if m[i]:
            j = i
            while j < len(m) and m[j]:
                j += 1
            a, b = t[i] + EDGE, t[j - 1] - EDGE
            if b - a >= MINLEN:
                out.append((a, b))
            i = j
        else:
            i += 1
    return out


def intersect(w1, w2):
    return [(max(a, c), min(b, e)) for a, b in w1 for c, e in w2 if min(b, e) - max(a, c) >= MINLEN]


def segments(series, wins):
    """Return list of linearly-detrended segments + their means."""
    t, v = series[:, 0], series[:, 2]
    segs, means = [], []
    for a, b in wins:
        s = (t >= a) & (t <= b)
        if s.sum() < MINLEN * FS * 0.8:
            continue
        x = v[s]
        means.append(x.mean())
        segs.append(signal.detrend(x, type='linear'))
    return segs, np.array(means)


def allan(x, fs):
    taus, adev = [], []
    n = len(x)
    for m in np.unique(np.logspace(0, np.log10(n // 3), 25).astype(int)):
        k = n // m
        avg = x[:k * m].reshape(k, m).mean(1)
        if len(avg) < 3:
            break
        taus.append(m / fs)
        adev.append(np.sqrt(0.5 * np.mean(np.diff(avg) ** 2)))
    return np.array(taus), np.array(adev)


def profile(series, wins, raw_full=None):
    segs, means = segments(series, wins)
    if not segs:
        return None, None
    x = np.concatenate(segs)
    diffs = np.abs(np.diff(np.sort(np.unique(series[:, 2]))))
    q = float(diffs[diffs > 0].min()) if (diffs > 0).any() else 0.0
    ac1 = float(np.mean([np.corrcoef(s[:-1], s[1:])[0, 1] for s in segs if len(s) > 10 and s.std() > 0])) if x.std() > 0 else float('nan')
    # Welch PSD averaged over segments (length-weighted)
    nper = int(min(256, min(len(s) for s in segs)))
    psds = []
    for s in segs:
        f, p = signal.welch(s, fs=FS, nperseg=nper)
        psds.append((len(s), p))
    P = sum(w * p for w, p in psds) / sum(w for w, _ in psds)
    longest = max(segs, key=len)
    tau, ad = allan(longest, FS)
    hf = f > 10
    res = dict(
        n_samples=int(len(x)), n_windows=len(segs), static_seconds=round(len(x) / FS, 1),
        std=float(x.std()), mad_sigma=float(1.4826 * np.median(np.abs(x - np.median(x)))),
        p2p=float(np.ptp(x)), p99_abs=float(np.percentile(np.abs(x), 99)),
        kurtosis_excess=float(stats.kurtosis(x)), skew=float(stats.skew(x)),
        lag1_autocorr=ac1, quant_step=q,
        white_floor_density=float(np.sqrt(np.median(P[hf]))) if hf.any() else float('nan'),  # units/sqrt(Hz), from 10-50 Hz
        frac_power_below_2Hz=float(P[f < 2].sum() / P.sum()) if P.sum() > 0 else float('nan'),
        bias_spread_between_windows=float(means.std()) if len(means) > 1 else float('nan'),
        mean_level=float(means.mean()),
    )
    extras = dict(x=x, f=f, P=P, tau=tau, adev=ad, segs=segs)
    return res, extras


def main():
    rows, extras_all, report = [], {}, {}
    for name, prefix, arms, has_wrench, eft_ok in BAGS:
        d = np.load(name + '.npz')
        win = {}
        for arm in arms:
            t, m = static_mask(d, prefix, arm)
            win[arm] = windows_from_mask(t, m)
        both = win[arms[0]] if len(arms) == 1 else intersect(win['lbr_one'], win['lbr_two'])
        report[name] = {a: [(round(a_ - d[f'djs/{prefix}/{a}_A1/position'][0, 0], 2), round(b - d[f'djs/{prefix}/{a}_A1/position'][0, 0], 2)) for a_, b in w] for a, w in win.items()}

        def add(kind, arm, ch, key, wins, unit, note=''):
            if key not in d.files:
                return
            r, e = profile(d[key], wins)
            if r is None:
                return
            r.update(bag=name, kind=kind, arm=arm, channel=ch, unit=unit, note=note)
            rows.append(r)
            extras_all[(name, kind, arm, ch)] = e

        for arm in arms:
            # estimated wrench: prefer the WrenchStamped topic, else the DJS interface
            for ax, efn in zip(WAX, EFT):
                unit = 'N' if ax[0] == 'f' else 'Nm'
                if has_wrench:
                    add('wrench', arm, ax, f'wrench/{arm}/{ax}', win[arm], unit)
                elif not eft_ok and arm == arms[0]:
                    add('wrench', 'shared?', ax, f'djs/{prefix}/estimated_ft_sensor/{efn}', both, unit,
                        'single estimated_ft_sensor slot shared by both arms - source arm ambiguous')
            for j in range(1, 8):
                add('ext_torque', arm, f'A{j}', f'djs/{prefix}/{arm}_A{j}/external_torque', win[arm], 'Nm')

    # ---------- write tables ----------
    keys = ['bag', 'kind', 'arm', 'channel', 'unit', 'static_seconds', 'n_windows', 'std', 'mad_sigma', 'p2p', 'p99_abs',
            'kurtosis_excess', 'skew', 'lag1_autocorr', 'quant_step', 'white_floor_density', 'frac_power_below_2Hz',
            'bias_spread_between_windows', 'mean_level', 'note']
    with open('noise_profile_per_bag.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, keys, extrasaction='ignore')
        w.writeheader()
        for r in rows:
            w.writerow({k: (f'{r[k]:.5g}' if isinstance(r.get(k), float) else r.get(k, '')) for k in keys})

    # pooled summary per (kind, arm, channel): pool detrended samples across bags (excluding ambiguous / frozen)
    pooled = {}
    for (bag, kind, arm, ch), e in extras_all.items():
        if arm == 'shared?':
            continue
        if e['x'].std() == 0:   # frozen channel (pb_top torques)
            continue
        pooled.setdefault((kind, arm, ch), []).append((bag, e))
    summary = []
    for (kind, arm, ch), lst in sorted(pooled.items()):
        x = np.concatenate([e['x'] for _, e in lst])
        P = sum(len(e['x']) * e['P'] for _, e in lst if len(e['P']) == len(lst[0][1]['P'])) / sum(len(e['x']) for _, e in lst if len(e['P']) == len(lst[0][1]['P']))
        f = lst[0][1]['f']
        bias = [r['mean_level'] for r in rows if r['kind'] == kind and r['arm'] == arm and r['channel'] == ch and r['arm'] != 'shared?']
        summary.append(dict(kind=kind, arm=arm, channel=ch, unit='N' if ch.startswith('f') else 'Nm', bags=[b for b, _ in lst],
                            static_seconds=round(len(x) / FS, 1), std=float(x.std()),
                            mad_sigma=float(1.4826 * np.median(np.abs(x - np.median(x)))),
                            p99_abs=float(np.percentile(np.abs(x), 99)), kurtosis_excess=float(stats.kurtosis(x)),
                            white_floor_density=float(np.sqrt(np.median(P[f > 10]))),
                            frac_power_below_2Hz=float(P[f < 2].sum() / P.sum()),
                            bias_spread_across_bags=float(np.std(bias)) if len(bias) > 1 else None))
    with open('noise_profile_summary.json', 'w') as fh:
        json.dump(dict(fs_hz=FS, stationarity_tol_rad=TOL, edge_trim_s=EDGE, static_windows_s=report,
                       pooled=summary, per_bag=rows), fh, indent=1, default=float)

    # ---------- plots ----------
    plt.rcParams.update({'font.size': 8})
    # 1) wrench PSD + histograms (lbr_two pooled, lbr_one pb_top)
    for kind, chans in [('wrench', WAX), ('ext_torque', [f'A{j}' for j in range(1, 8)])]:
        arms_present = sorted({a for (k, a, c) in pooled if k == kind})
        fig, axs = plt.subplots(len(arms_present), 2, figsize=(11, 3.6 * len(arms_present)), squeeze=False)
        for i, arm in enumerate(arms_present):
            for ch in chans:
                if (kind, arm, ch) not in pooled:
                    continue
                lst = pooled[(kind, arm, ch)]
                x = np.concatenate([e['x'] for _, e in lst])
                e0 = max(lst, key=lambda be: len(be[1]['x']))[1]
                axs[i, 0].semilogy(e0['f'], np.sqrt(e0['P']), label=ch, lw=1)
                axs[i, 1].hist(x, bins=80, histtype='step', density=True, label=f'{ch} σ={x.std():.3f}')
            u = 'N or Nm' if kind == 'wrench' else 'Nm'
            axs[i, 0].set(title=f'{kind} {arm}: amplitude spectral density (static, detrended)', xlabel='Hz', ylabel=f'{u}/√Hz')
            axs[i, 1].set(title=f'{kind} {arm}: distribution of static noise (pooled over bags)', xlabel=u)
            axs[i, 0].legend(ncol=2); axs[i, 1].legend(ncol=2)
            axs[i, 0].grid(alpha=.3, which='both')
        fig.tight_layout(); fig.savefig(f'01_{kind}_psd_hist.png', dpi=130); plt.close(fig)

    # 2) Allan deviation
    fig, axs = plt.subplots(1, 2, figsize=(11, 4))
    for (kind, arm, ch), lst in pooled.items():
        ax = axs[0] if kind == 'wrench' else axs[1]
        e = max(lst, key=lambda be: len(be[1]['x']))[1]
        ax.loglog(e['tau'], e['adev'], label=f'{arm} {ch}', lw=1)
    axs[0].set(title='Allan deviation - estimated wrench (longest static window)', xlabel='τ [s]', ylabel='N / Nm')
    axs[1].set(title='Allan deviation - joint external_torque', xlabel='τ [s]', ylabel='Nm')
    for a in axs:
        a.grid(alpha=.3, which='both'); a.legend(fontsize=6, ncol=2)
    fig.tight_layout(); fig.savefig('02_allan_deviation.png', dpi=130); plt.close(fig)

    # 3) time series with static windows shaded, per bag (wrench or ext torque)
    for name, prefix, arms, has_wrench, eft_ok in BAGS:
        d = np.load(name + '.npz')
        fig, axs = plt.subplots(len(arms) + 1, 1, figsize=(12, 2.8 * (len(arms) + 1)), sharex=True)
        t0 = None
        for i, arm in enumerate(arms):
            t, m = static_mask(d, prefix, arm); t0 = t[0] if t0 is None else t0
            for j in range(1, 8):
                s = d[f'djs/{prefix}/{arm}_A{j}/external_torque']
                axs[i].plot(s[:, 0] - t0, s[:, 2], lw=.6, label=f'A{j}')
            for a, b in windows_from_mask(t, m):
                axs[i].axvspan(a - t0, b - t0, color='g', alpha=.08)
            axs[i].set(ylabel='Nm', title=f'{name} {arm} external_torque (green = static windows used)')
            axs[i].legend(ncol=7, fontsize=6)
        if has_wrench:
            for ax_ in WAX[:3]:
                s = d[f'wrench/{arms[0]}/{ax_}']
                axs[-1].plot(s[:, 0] - t0, s[:, 2], lw=.6, label=ax_)
            axs[-1].set(title=f'{name} {arms[0]} estimated wrench (force)', ylabel='N')
        else:
            for efn in EFT[:3]:
                s = d[f'djs/{prefix}/estimated_ft_sensor/{efn}']
                axs[-1].plot(s[:, 0] - t0, s[:, 2], lw=.6, label=efn)
            axs[-1].set(title=f'{name} estimated_ft_sensor force (SHARED slot, arm ambiguous)', ylabel='N')
        axs[-1].legend(ncol=3, fontsize=6); axs[-1].set_xlabel('t [s]')
        fig.tight_layout(); fig.savefig(f'03_timeseries_{name}.png', dpi=110); plt.close(fig)

    # console summary
    print(f"{'kind':10s} {'arm':8s} {'ch':4s} {'σ':>8s} {'MADσ':>8s} {'p99':>8s} {'kurt':>6s} {'ASD>10Hz':>9s} {'P<2Hz':>6s} {'static s':>8s}")
    for s in summary:
        print(f"{s['kind']:10s} {s['arm']:8s} {s['channel']:4s} {s['std']:8.4f} {s['mad_sigma']:8.4f} {s['p99_abs']:8.4f} {s['kurtosis_excess']:6.2f} {s['white_floor_density']:9.5f} {s['frac_power_below_2Hz']:6.2f} {s['static_seconds']:8.1f}")
    print('\nper-bag wrench + lag1/quant:')
    for r in rows:
        if r['kind'] == 'wrench':
            print(f"  {r['bag']:10s} {r['arm']:8s} {r['channel']} σ={r['std']:.4f} ac1={r['lag1_autocorr']:.2f} q={r['quant_step']:.2g} bias_spread={r['bias_spread_between_windows']:.3f} mean={r['mean_level']:.2f}")


if __name__ == '__main__':
    main()
