#!/usr/bin/env python3
"""Plot VV/VH medians and interquartile ranges for the provisional patches."""

from __future__ import annotations

import csv
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/sft-matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)
os.environ.setdefault("XDG_CACHE_HOME", "/tmp/sft-matplotlib-cache")
Path(os.environ["XDG_CACHE_HOME"]).mkdir(parents=True, exist_ok=True)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "data/outputs/patch_summary.csv"
OUTPUT = ROOT / "data/outputs/provisional_patch_comparison.png"
PATCH_IDS = ["site", *(f"cropland_{index}" for index in range(1, 7))]
LABELS = ["Site", *(f"C{index}" for index in range(1, 7))]


def main() -> int:
    with SUMMARY.open(encoding="utf-8", newline="") as stream:
        rows = {row["patch_id"]: row for row in csv.DictReader(stream)}
    missing = set(PATCH_IDS) - rows.keys()
    if missing:
        raise SystemExit(f"Patch summary is missing: {', '.join(sorted(missing))}")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharex=True, constrained_layout=True)
    x = np.arange(len(PATCH_IDS))
    for ax, polarization in zip(axes, ("vv", "vh")):
        medians = np.array([float(rows[patch][f"{polarization}_median_db"]) for patch in PATCH_IDS])
        q25 = np.array([float(rows[patch][f"{polarization}_p25_db"]) for patch in PATCH_IDS])
        q75 = np.array([float(rows[patch][f"{polarization}_p75_db"]) for patch in PATCH_IDS])
        counts = [int(rows[patch][f"{polarization}_valid_pixels"]) for patch in PATCH_IDS]

        for index, (median, low, high, count) in enumerate(zip(medians, q25, q75, counts)):
            color = "#d62728" if index == 0 else "#4c78a8"
            ax.errorbar(index, median, yerr=[[median - low], [high - median]], fmt="o",
                        color=color, ecolor=color, capsize=4,
                        markersize=8 if index == 0 else 6, linewidth=1.6)
            ax.annotate(f"n={count}", (index, median), xytext=(0, 9),
                        textcoords="offset points", ha="center", fontsize=8, color="#333333")

        ax.set_xticks(x, LABELS)
        ax.set_ylabel("Backscatter (dB)")
        ax.set_title(f"Sentinel-1 {polarization.upper()} — median and interquartile range")
        ax.grid(axis="y", alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)

    fig.suptitle("Single-scene exploratory comparison — site/control patches are provisional", fontsize=12)
    fig.savefig(OUTPUT, dpi=180)
    plt.close(fig)
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
