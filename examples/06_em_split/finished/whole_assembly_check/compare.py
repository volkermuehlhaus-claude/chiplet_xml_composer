# Compares the split assembly, joined, with the whole assembly simulated as one model: first the EM results, then
# the circuits with the PDK's rsil put back.
#
#   python compare.py
#
# Needs:
# - the Palace results of the two pieces (t582_assembly_split_pieces/) and of whole_assembly.py (this folder);
# - the S-parameters of the two circuits from ngspice: ../t582_gsg_ngspice.s2p (the example's testbench,
#   ../tb_gsg_ngspice.cir) and whole_assembly_gsg_ngspice.s2p (tb_gsg_ngspice_whole.cir in this folder).
#
# Joins the pieces with setupEM, the same join that setupEM's Start Simulation does, and compares the two 6-port EM
# results. Then compares the two circuits as GSG 2-ports, and their series resistance at 1 GHz. Writes
# split_vs_whole.png into this folder.

import os

import numpy as np
import skrf as rf

from setupEM.join_pieces import join

HERE = os.path.dirname(os.path.abspath(__file__))
SET = os.path.join(HERE, "..", "t582_assembly_split.simcfg")
CIRCUITS = {"split, joined": os.path.join(HERE, "..", "t582_gsg_ngspice.s2p"),
            "whole assembly": os.path.join(HERE, "whole_assembly_gsg_ngspice.s2p")}


def need(path, what):
    if not os.path.isfile(path):
        raise SystemExit(f"no {os.path.basename(path)}: {what}")
    return path


def whole(kind):
    return rf.Network(need(os.path.join(HERE, "palace_model", "whole_assembly_data", "output", "whole_assembly",
                                        f"whole_assembly{kind}.s6p"), "run whole_assembly.py first"))


def largest(diff, f):
    return "  ".join(f"up to {fmax} GHz: {diff[f <= fmax].max():.4f}" for fmax in (10, 30, 60, 110))


def series_resistance(network):
    """Re of the series impedance (ABCD B) of a 2-port: the resistance from probe to probe"""
    return network.a[:, 0, 1].real


# the EM results, 6 ports: the four probe gap ports and the rsil's two device ports
for kind, label in (("_dc", "with the 0 Hz point"), ("_dc_deembedded", "gap port inductance removed")):
    _, joined, messages = join(SET, kind, write=False)
    for m in messages:
        print(m)
    reference = whole(kind)
    if not np.allclose(joined.f, reference.f):
        raise SystemExit("the pieces and the whole assembly must use the same frequencies")
    f = joined.f / 1e9
    print(f"EM, {label}: largest |S(split, joined) - S(whole)| of the 36 S-parameters")
    print("  " + largest(np.abs(joined.s - reference.s), f))

# the circuits from Create Circuit, in ngspice: one 50 ohm GSG probe at each end
circuits = {name: rf.Network(need(path, "run its ngspice testbench first")) for name, path in CIRCUITS.items()}
joined, reference = circuits.values()
f = joined.f / 1e9
diff = np.abs(joined.s - reference.s)
print("\ncircuits with the rsil, GSG probe to GSG probe: largest |S(split, joined) - S(whole)|")
print("  " + largest(diff, f))
for name, n in circuits.items():
    s21 = 20 * np.log10(np.abs(n.s[:, 1, 0]))
    print(f"  {name}: series resistance {series_resistance(n)[0]:.2f} ohm at {f[0]:g} GHz;"
          f" S21 {s21[f == 10][0]:.2f} dB at 10 GHz, {s21[f == 100][0]:.2f} dB at 100 GHz")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

fig, axes = plt.subplots(2, 3, figsize=(15, 8))
for row, ((i, j), color) in enumerate((((0, 0), "C0"), ((1, 0), "C1"))):
    label = f"S{i + 1}{j + 1}"
    ax_db, ax_phase, ax_diff = axes[row]
    ax_db.plot(f, 20 * np.log10(np.abs(reference.s[:, i, j])), color=color, label="whole assembly")
    ax_db.plot(f, 20 * np.log10(np.abs(joined.s[:, i, j])), "--", color="k", label="split, joined")
    ax_phase.plot(f, np.degrees(np.angle(reference.s[:, i, j])), color=color, label="whole assembly")
    ax_phase.plot(f, np.degrees(np.angle(joined.s[:, i, j])), "--", color="k", label="split, joined")
    ax_diff.plot(f, diff[:, i, j], color=color)
    ax_db.set_ylabel(f"|{label}| (dB)")
    ax_phase.set_ylabel(f"phase of {label} (degree)")
    ax_phase.set_ylim(-180, 180)
    ax_phase.set_yticks(range(-180, 181, 90))
    ax_diff.set_ylabel(f"|{label}(split, joined) - {label}(whole)|")
    ax_diff.set_ylim(bottom=0)
    ax_db.legend(fontsize=8)
    ax_phase.legend(fontsize=8)
for ax in axes.flat:
    ax.set_xlabel("frequency (GHz)")
    ax.grid(True, alpha=0.4)
fig.suptitle("T582 assembly with the PDK's rsil (ngspice), GSG probe to GSG probe: split at the bumps and joined,"
             " against the whole assembly")
fig.tight_layout()
fig.savefig(os.path.join(HERE, "split_vs_whole.png"), dpi=110)
print("written split_vs_whole.png")
