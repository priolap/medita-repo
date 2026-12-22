# -*- coding: utf-8 -*-
"""Experiment B (Transform): Table 3 (matching quality), Table 4 (ablation), Tables S3 (gold standard by
stratum), S4 (resampling schemes), S5 (threshold), S6 (baselines), S7 (superkey times), S8 (scalability),
Figure 2 (b2_threshold_curve_ci_f1.pdf) and Figure 3 (b6_baselines_cluster.pdf).

Input : results/experiments/B_fuzzy_eval/b4_risultati__{confusione,curva}.csv (b4_stats.py)
        results/experiments/B_fuzzy_eval/fuzzy_annotato_2026__Annotazione.csv (gold standard)
        results/experiments/B_baseline/b6_baseline__metriche.csv (b6_baseline.py)
        results/experiments/B_rev_bootstrap/b2_cluster_bootstrap__*.csv (b2_cluster_bootstrap.py)
        results/experiments/B_rev_bootstrap/b6_cluster_bootstrap__{AUC_AP,dAUC}.csv (b6_cluster_bootstrap.py)
        results/experiments/B_ablation/b3_sintesi_ablation__{sintesi,controllo_full}.csv (ablation_transform.py)
        results/experiments/B_superkey/superkey_tests__{tempi_sintetici,tempi_reali}.csv (superkey_tests.py)
        results/experiments/B_scalabilita/b5_scalabilita__{sintesi,pulizia}.csv (b5_scalabilita.py)
Output: tables/tab_matching_quality, tab_goldstandard_strata, tab_bootstrap_sensitivity, tab_threshold,
        tab_baselines, tab_ablation, tab_superkey_times, tab_scalability (.csv/.tex);
        figures/b2_threshold_curve_ci_f1, b6_baselines_cluster (.pdf/.png)
The 95% intervals of the canonical renaming come from the cluster bootstrap over the 79 datasets (nine domain
strata, Rao-Wu rescaling, B = 2,000, seed 20261101), the same resamples for all measures and methods.
"""
import logging

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from exp_common import Checks, ci, f, read, rnd, save_fig, write_table

FZ, BL, AB, SK, SC = "B_fuzzy_eval", "B_baseline", "B_ablation", "B_superkey", "B_scalabilita"
RV = "B_rev_bootstrap"  # REPO_V020: cluster bootstrap
logging.getLogger("fontTools").setLevel(logging.ERROR)  # "timestamp seems very low": fixed date of the PDF files
PLATFORM = 90
METHODS = {"fuzzy": "Fuzzy (MEDITA)", "coma": "COMA", "jaro_winkler": "Jaro-Winkler", "embedding": "Embedding",
           "cupid": "Cupid (EN WordNet)", "token_set": "Token-set ratio", "sflooding": "Similarity Flooding",
           "cupid_ita": "Cupid (IT WordNet)"}
PAPER_FONT = {"font.family": "serif", "font.serif": ["cmr10"], "mathtext.fontset": "cm",
              "axes.formatter.use_mathtext": True, "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8,
              "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7, "pdf.fonttype": 42,
              "axes.linewidth": 0.8, "xtick.major.width": 0.8, "ytick.major.width": 0.8}
sci = lambda x: r"{\scriptsize " + x + "}"


# ---------------------------------------------------------------- matching quality and threshold
def matching_quality(chk):
    c = read(FZ, "b4_risultati__confusione.csv").set_index("step")
    m = read(BL, "b6_baseline__metriche.csv")
    fz = m[m["metodo"] == "fuzzy"].set_index("step")
    can, fil = c.loc["canonical"], c.loc["files"]
    prf = read(RV, "b2_cluster_bootstrap__tab3_canonical.csv").set_index("metrica")
    ua = read(RV, "b6_cluster_bootstrap__AUC_AP.csv").set_index("metodo").loc["fuzzy"]
    rows = [["Pairs", int(can.coppie), "", int(fil.coppie), ""]]
    for k in ("TP", "FP", "FN", "TN"):
        rows.append([k, int(can[k]), "", int(fil[k]), ""])
    for k, lab in (("P", "Precision"), ("R", "Recall"), ("F1", "F1")):
        chk.eq(f"matching {lab}: bootstrap estimate = confusion", prf.loc[k, "stima"], can[k], 5e-4)
        rows.append([lab, f(can[k]), sci(prf.loc[k, "IC_2_decimali"]), f(fil[k]), "--"])
    for k in ("AUC", "AP"):
        rows.append([k, f(fz.loc["canonical", k]), sci(ci(ua[f"{k}_lo"], ua[f"{k}_hi"], 2)),
                     f(fz.loc["files", k]), sci(ci(fz.loc["files", f"{k}_ci_low"], fz.loc["files", f"{k}_ci_high"]))])
    write_table("tab_matching_quality", rows,
                ["Measure", "Canonical renaming", "95% CI", "Between files", "95% CI"],
                "Attribute matching performance on the gold standard", "tab:matching_quality",
                note="distinct pairs of the gold standard. Canonical renaming: cluster bootstrap over the 79 datasets "
                     "(2,000 resamples), nine domain strata, Rao--Wu rescaling. Between files: no interval for "
                     "precision, recall and F1, because no pair is accepted at 90; AUC and AP resample the pairs "
                     "within classes.")
    paper = {"Pairs": ("330", "138"), "TP": ("24", "0"), "FP": ("2", "0"), "FN": ("9", "7"), "TN": ("295", "131"),
             "Precision": ("0.923", "--"), "Recall": ("0.727", "0.000"), "F1": ("0.814", "0.000"),
             "AUC": ("0.955", "0.933"), "AP": ("0.666", "0.356")}
    for r in rows:
        chk.eq(f"matching {r[0]} canonical", str(r[1]), paper[r[0]][0])
        chk.eq(f"matching {r[0]} files", str(r[3]), paper[r[0]][1])
    for lab, exp in (("Precision", "[0.78, 1.00]"), ("Recall", "[0.51, 0.87]"), ("F1", "[0.63, 0.91]"),
                     ("AUC", "[0.91, 0.98]"), ("AP", "[0.41, 0.92]")):
        chk.eq(f"matching CI {lab}", next(r for r in rows if r[0] == lab)[2], sci(exp))
    chk.eq("matching CI AUC files", rows[-2][4], sci("[0.876, 0.977]"))
    chk.eq("matching CI AP files", rows[-1][4], sci("[0.234, 0.678]"))


# ---------------------------------------------------------------- gold standard by stratum, resampling schemes
POOLED = "Domini accorpati"
STRATA_EN = {"Salute Mentale": "Mental Health", "Farmaceutica": "Pharmaceuticals", "Dati Ospedalieri": "Hospital Data",
             "Sistema Sanitario Nazionale": "National Health System", "Salute e Mortalit\u00e0": "Health and Mortality",
             "Personale del SSN": "NSS Personnel", "Dispositivi Medici": "Medical Devices",
             "Importazioni Alimentari": "Food", POOLED: "Other domains (pooled)"}
SCHEMES = [  # scheme in the sheet 'sensibilita' -> label in the paper
    ("PRINCIPALE: dataset 1/k, strati di dominio, Rao-Wu", "Datasets, nine domain strata, Rao--Wu rescaling (Table~3)"),
    ("dataset 1/k, strati di dominio, senza Rao-Wu", "Datasets, nine domain strata, no rescaling"),
    ("dataset 1/k, senza strati", "Datasets, no strata"),
    ("coppia intera nel primo dataset, strati, Rao-Wu", "Whole pair in its first dataset, strata, Rao--Wu"),
    ("famiglie di dataset 1/k, senza strati", "Dataset families, no strata"),
    ("coppie, stratificato per classe", "Pairs, stratified by class"),
    ("coppie, non stratificato", "Pairs, unstratified"),
    ("coppie, multinomiale (B = 10.000)", "Pairs, multinomial, 10,000 resamples")]


def goldstandard_strata(chk):
    ds = read(RV, "b2_cluster_bootstrap__dataset.csv")
    gs = read(FZ, "fuzzy_annotato_2026__Annotazione.csv", keep_default_na=False)
    gs = gs[(gs["step"] == "canonical") & gs["LABEL"].isin(["MATCH", "NON_MATCH"])].copy()
    gs["pair"] = gs["item_a"].astype(str) + " || " + gs["item_b"].astype(str)
    gs["strato"] = gs["var_code"].map(dict(zip(ds["var_code"], ds["strato"])))
    match = gs.groupby("pair")["LABEL"].first().eq("MATCH")
    rows = []
    for s, g in ds.groupby("strato"):
        p = gs[gs["strato"] == s]["pair"].unique()
        rows.append([s, ", ".join(sorted(g["fonte"].unique())), len(g), int(g["con_MATCH"].sum()), len(p), int(match[p].sum())])
    rows.sort(key=lambda r: (r[0] == POOLED, -r[2], r[0]))
    rows = [[STRATA_EN[r[0]]] + r[1:] for r in rows]
    total = ["All", "AIFA, ISTAT, MINIS", len(ds), int(ds["con_MATCH"].sum()), gs["pair"].nunique(), int(match.sum())]
    write_table("tab_goldstandard_strata", rows + [r"\midrule", total],
                ["Stratum", "Sources", "Datasets", "With matches", "Pairs", "Matching"],
                "Composition of the canonical-renaming gold standard by domain stratum", "tab:goldstd_strata",
                colspec="llrrrr", note="a pair found in datasets of different strata is counted in each, so the strata "
                                       "add up to more than the 330 distinct pairs.")
    paper = {"Mental Health": "14 3 14 3", "Hospital Data": "9 0 33 0", "Pharmaceuticals": "9 4 73 7",
             "National Health System": "8 4 36 4", "Health and Mortality": "7 0 70 0", "NSS Personnel": "6 0 6 0",
             "Medical Devices": "5 2 22 6", "Food": "5 5 11 6", "Other domains (pooled)": "16 4 113 8"}
    chk.eq("strata", sorted(r[0] for r in rows).__str__(), sorted(paper).__str__())
    for r in rows:
        chk.eq(f"strata {r[0]}", " ".join(map(str, r[2:])), paper[r[0]])
    chk.eq("strata total", " ".join(map(str, total[2:])), "79 22 330 33")


def bootstrap_sensitivity(chk):
    s = read(RV, "b2_cluster_bootstrap__sensibilita.csv").set_index(["schema", "metrica"])
    b = read(RV, "b2_cluster_bootstrap__bca.csv").set_index("metrica")
    width = lambda k: s.loc[(k, "F1"), "ic_hi"] - s.loc[(k, "F1"), "ic_lo"]
    w0 = width(SCHEMES[0][0])
    rows = [[lab, int(s.loc[(k, "F1"), "cluster"])] + [sci(s.loc[(k, m), "IC_2_decimali"]) for m in ("P", "R", "F1")]
            + [f(width(k), 2), f(width(k) / w0, 2)] for k, lab in SCHEMES]
    wb = b.loc["F1", "bca_hi"] - b.loc["F1", "bca_lo"]
    rows += [r"\midrule", ["Datasets, nine domain strata, Rao--Wu, BCa intervals", 79]
             + [sci(ci(b.loc[m, "bca_lo"], b.loc[m, "bca_hi"], 2)) for m in ("P", "R", "F1")] + [f(wb, 2), f(wb / w0, 2)]]
    write_table("tab_bootstrap_sensitivity", rows, ["Resampling scheme", "Units", "Precision", "Recall", "F1", "Width", "Rel."],
                "Confidence intervals of precision, recall and F1 under alternative resampling schemes",
                "tab:boot_sensitivity", colspec="p{4.4cm}rcccrr",
                note="percentile intervals from 2,000 resamples, unless otherwise stated. Width: width of the F1 "
                     "interval; Rel.: ratio to the first row.")
    paper = ["79 0.63, 0.91 0.27 1.00", "79 0.65, 0.90 0.26 0.93", "79 0.64, 0.91 0.27 0.98", "62 0.62, 0.91 0.29 1.06",
             "65 0.62, 0.92 0.29 1.07", "330 0.69, 0.92 0.23 0.82", "330 0.68, 0.91 0.23 0.83", "330 0.69, 0.91 0.22 0.79",
             "79 0.67, 0.92 0.26 0.93"]
    for r, e in zip([r for r in rows if not isinstance(r, str)], paper):
        chk.eq(f"sensitivity {r[0]}", f"{r[1]} {r[4][14:-2]} {r[5]} {r[6]}", e)


def threshold(chk):
    c = read(FZ, "b4_risultati__curva.csv")
    c = c[(c["step"] == "canonical") & c["soglia"].between(80, 95)].sort_values("soglia").reset_index(drop=True)
    i = read(RV, "b2_cluster_bootstrap__curva_80_95.csv").sort_values("soglia").reset_index(drop=True)
    chk.eq("threshold: counts of the bootstrap = b4", bool((c[["soglia", "TP", "FP", "FN", "TN"]].astype(int)
                                                           == i[["soglia", "TP", "FP", "FN", "TN"]].astype(int)).all().all()), True)
    rows = []
    for k, r in c.iterrows():
        cells = [str(int(r.soglia))]
        for m in ("P", "R", "F1"):
            cells += [f(r[m]), sci(i.loc[k, f"{m}_IC_2_decimali"])]
        rows.append([rf"\textbf{{{x}}}" for x in cells] if int(r.soglia) == PLATFORM else cells)
    write_table("tab_threshold", rows, ["Threshold", "Precision", "95% CI", "Recall", "95% CI", "F1", "95% CI"],
                "Sensitivity of the canonical renaming to the similarity threshold.", "tab:threshold",
                note="330 distinct pairs; cluster bootstrap of Table~3, the same resamples at every threshold. "
                     "The platform threshold is in bold.")
    exp_f1 = {80: 0.675, 81: 0.732, 82: 0.743, 83: 0.743, 84: 0.776, 85: 0.776, 86: 0.812, 87: 0.825, 88: 0.839,
              89: 0.833, 90: 0.814, 91: 0.786, 92: 0.717, 93: 0.612, 94: 0.522, 95: 0.455}
    exp_p = {80: 0.591, 84: 0.765, 86: 0.839, 88: 0.897, 90: 0.923, 92: 0.950, 95: 0.909}
    exp_ci = {80: "[0.47, 0.80]", 84: "[0.59, 0.87]", 88: "[0.66, 0.93]", 90: "[0.63, 0.91]", 92: "[0.45, 0.86]",
              95: "[0.21, 0.61]"}
    for k, r in c.iterrows():
        t = int(r.soglia)
        chk.eq(f"threshold F1 {t}", rnd(r.F1, 3), exp_f1[t])
        if t in exp_p:
            chk.eq(f"threshold P {t}", rnd(r.P, 3), exp_p[t])
        if t in exp_ci:
            chk.eq(f"threshold CI F1 {t}", i.loc[k, "F1_IC_2_decimali"], exp_ci[t])
    return c, i


def fig_threshold(c, i):
    """Figure 2: precision, recall and F1 by threshold, with the 95% band of F1."""
    series = [("P", "Precision", "#257de0", "o"), ("R", "Recall", "#f47230", "s"), ("F1", "F1", "#00b894", "^")]
    with plt.rc_context(PAPER_FONT):
        fig, ax = plt.subplots(figsize=(105 / 25.4, 62 / 25.4))
        x = c["soglia"].to_numpy()
        ax.axvline(PLATFORM, color="black", lw=0.8, ls="--", zorder=1)
        ax.fill_between(x, i["F1_lo"].to_numpy(), i["F1_hi"].to_numpy(), color="#00b894", alpha=0.15, lw=0, zorder=2)
        for col, lab, colr, mk in series:
            ax.plot(x, c[col].to_numpy(), color=colr, lw=1.0, ls="-", marker=mk, ms=4, markerfacecolor="white",
                    markeredgewidth=1.0, label=lab, zorder=3)
        ylo = max(0.0, np.floor(i["F1_lo"].min() * 10) / 10)
        ax.set_xlim(x.min() - 0.5, x.max() + 0.5)
        ax.set_ylim(ylo, 1.02)
        ax.set_xticks(x)
        ax.set_yticks(np.round(np.arange(ylo, 1.0001, 0.1), 1))
        ax.set_xlabel("Similarity threshold")
        ax.set_ylabel("Score")
        ax.legend(loc="lower left", frameon=True, fancybox=False, edgecolor="black", framealpha=1.0)
        fig.tight_layout(pad=0.4)
        save_fig(fig, "b2_threshold_curve_ci_f1", transparent=True)
        plt.close(fig)


# ---------------------------------------------------------------- baselines
def baselines(chk):
    m = read(BL, "b6_baseline__metriche.csv")
    m = m[(m["step"] == "canonical") & m["metodo"].isin(METHODS)].copy()
    m["_ord"] = np.where(m["metodo"] == "fuzzy", 9.0, m["AUC"])
    m = m.sort_values("_ord", ascending=False).reset_index(drop=True)
    # REPO_V020: intervals of the cluster bootstrap (paired across methods) instead of those of the pairs
    ua = read(RV, "b6_cluster_bootstrap__AUC_AP.csv").set_index("metodo")
    da = read(RV, "b6_cluster_bootstrap__dAUC.csv")
    da = da[da["schema"].str.startswith("PRINCIPALE")].set_index("metodo")
    for k in ("AUC", "AP"):
        m[f"{k}_ci_low"], m[f"{k}_ci_high"] = m["metodo"].map(ua[f"{k}_lo"]), m["metodo"].map(ua[f"{k}_hi"])
    m["dAUC_ci_low"], m["dAUC_ci_high"] = m["metodo"].map(da["ic_lo"]), m["metodo"].map(da["ic_hi"])
    sci = lambda lo, hi, sign=False: r"{\scriptsize[" + f(lo, 3, sign) + ", " + f(hi, 3, sign) + "]}"
    rows = []
    for _, r in m.iterrows():
        fzr = r["metodo"] == "fuzzy"
        rows.append([METHODS[r["metodo"]], f(r.AUC), f(r.AP), "--" if fzr else f(r.dAUC_vs_fuzzy, 3, True),
                     f(r.P_cv), f(r.R_cv), f(r.F1_cv)])
        rows.append(["", sci(r.AUC_ci_low, r.AUC_ci_high), sci(r.AP_ci_low, r.AP_ci_high),
                     "" if fzr else sci(r.dAUC_ci_low, r.dAUC_ci_high, True), "", "", ""])
    write_table("tab_baselines", rows, ["Method", "AUC", "AP", r"\(\Delta\)AUC", "P (cv)", "R (cv)", "F1 (cv)"],
                "Fuzzy matching versus schema matching baselines on the canonical renaming", "tab:baselines",
                note="95% confidence intervals below the values, cluster bootstrap of Table~3, on the same resamples for "
                     "all methods; P, R and F1 with the threshold selected "
                     "by 5-fold stratified cross-validation repeated 20 times (mean over repetitions).")
    paper = {"Fuzzy (MEDITA)": ("0.955", "0.666", "--", "0.819"), "COMA": ("0.962", "0.712", "+0.008", "0.755"),
             "Jaro-Winkler": ("0.920", "0.571", "$-$0.035", "0.662"), "Embedding": ("0.903", "0.643", "$-$0.052", "0.624"),
             "Cupid (EN WordNet)": ("0.901", "0.525", "$-$0.053", "0.466"),
             "Token-set ratio": ("0.895", "0.409", "$-$0.060", "0.620"),
             "Similarity Flooding": ("0.888", "0.542", "$-$0.066", "0.480"),
             "Cupid (IT WordNet)": ("0.885", "0.487", "$-$0.070", "0.455")}
    chk.eq("baselines order", ",".join(r[0] for r in rows[::2]), ",".join(paper))
    for r in rows[::2]:
        for got, exp, what in zip((r[1], r[2], r[3], r[6]), paper[r[0]], ("AUC", "AP", "dAUC", "F1cv")):
            chk.eq(f"baselines {r[0]} {what}", got, exp)
    paper_ci = {"Fuzzy (MEDITA)": ("0.911, 0.983", "0.406, 0.921", None), "COMA": ("0.932, 0.985", "0.563, 0.879", "$-$0.011, +0.037"),
                "Jaro-Winkler": ("0.846, 0.965", "0.313, 0.858", "$-$0.077, $-$0.012"),
                "Embedding": ("0.835, 0.973", "0.499, 0.822", "$-$0.123, +0.033"),
                "Cupid (EN WordNet)": ("0.846, 0.963", "0.374, 0.735", "$-$0.107, +0.024"),
                "Token-set ratio": ("0.838, 0.952", "0.278, 0.591", "$-$0.113, +0.012"),
                "Similarity Flooding": ("0.829, 0.962", "0.413, 0.736", "$-$0.126, +0.027"),
                "Cupid (IT WordNet)": ("0.823, 0.954", "0.339, 0.678", "$-$0.131, +0.017")}
    num = lambda t: [float(v) for v in t.replace("$-$", "-").replace(r"{\scriptsize[", "").replace("]}", "").split(",")]
    for v, w in zip(rows[::2], rows[1::2]):
        for got, exp, what in zip(w[1:4], paper_ci[v[0]], ("AUC", "AP", "dAUC")):
            if exp is not None:
                for a, b, end in zip(num(got), num(exp), ("low", "high")):
                    chk.eq(f"baselines CI {v[0]} {what} {end}", a, b)
    return m


def fig_baselines(m):
    """Figure 3: difference in AUC from the fuzzy matcher (cluster bootstrap) and cross-validated F1."""
    BLU, INK = "#1f77b4", "black"
    m = m.copy()
    m["label"] = m["metodo"].map(METHODS)
    is_fz = (m["metodo"] == "fuzzy").to_numpy()
    m.loc[is_fz, ["dAUC_vs_fuzzy", "dAUC_ci_low", "dAUC_ci_high"]] = 0.0
    with plt.rc_context(PAPER_FONT):
        fig, (ax1, ax2) = plt.subplots(1, 2, sharey=True, figsize=(131 / 25.4, 62 / 25.4),
                                       gridspec_kw={"width_ratios": [1.35, 1], "wspace": 0.14})
        y = np.arange(len(m))[::-1]
        ax1.axvline(0, color="black", lw=0.8, ls="--", zorder=1)
        for yi, (_, r), fz in zip(y, m.iterrows(), is_fz):
            if fz:
                ax1.plot(0, yi, marker="D", ms=4.5, color=INK, zorder=3)
                ax1.annotate("reference", (0, yi), xytext=(5, 0), textcoords="offset points", va="center",
                             fontsize=7, color=INK)
                continue
            lo, hi, d = r["dAUC_ci_low"], r["dAUC_ci_high"], r["dAUC_vs_fuzzy"]
            excl = hi < 0 or lo > 0
            ax1.plot([lo, hi], [yi, yi], color=BLU, lw=1.5, solid_capstyle="round", zorder=2)
            ax1.plot(d, yi, marker="o", ms=4.5, zorder=3, color=BLU, markerfacecolor=BLU if excl else "white",
                     markeredgewidth=1.2)
        ax1.set_xlim(-0.14, 0.05)
        ax1.set_xticks([-0.12, -0.08, -0.04, 0, 0.04])
        ax1.set_xlabel(r"$\Delta$AUC vs fuzzy [95% CI]")
        ax1.set_title("(a) Ranking quality", loc="left")
        for yi, (_, r), fz in zip(y, m.iterrows(), is_fz):
            col = INK if fz else BLU
            ax2.plot([r["F1_cv"] - r["F1_cv_sd"], r["F1_cv"] + r["F1_cv_sd"]], [yi, yi], color=col, lw=1.5,
                     solid_capstyle="round", zorder=2)
            ax2.plot(r["F1_cv"], yi, marker="D" if fz else "o", ms=4.5, color=col, zorder=3)
            ax2.annotate(f"{r['F1_cv']:.3f}", (r["F1_cv"] + r["F1_cv_sd"], yi), xytext=(4, 0),
                         textcoords="offset points", va="center", fontsize=7, color=INK)
        ax2.set_xlim(0.4, 1.0)
        ax2.set_xticks([0.4, 0.5, 0.6, 0.7, 0.8, 0.9])
        ax2.set_xlabel("F1 (cross-validated)")
        ax2.set_title("(b) Decision quality", loc="left")
        ax1.set_yticks(y)
        ax1.set_yticklabels(m["label"])
        for t, fz in zip(ax1.get_yticklabels(), is_fz):
            if fz:
                t.set_fontfamily("cmb10")  # Computer Modern bold
        ax1.set_ylim(-0.6, len(m) - 0.4)
        for ax in (ax1, ax2):
            ax.set_axisbelow(True)
            for s in ("top", "right", "left"):
                ax.spines[s].set_visible(False)
            ax.tick_params(axis="x", direction="out", color="black", width=0.8, length=3)
            ax.tick_params(axis="y", length=0)
        fig.subplots_adjust(left=0.215, right=0.98, top=0.92, bottom=0.15)
        save_fig(fig, "b6_baselines_cluster", transparent=True)
        plt.close(fig)


# ---------------------------------------------------------------- ablation
CONFIG_EN = [("no_structure", "w/o structure mapping"), ("no_fuzzy", "w/o fuzzy matching"),
             ("no_dictionary", "w/o vocabulary"), ("no_dictionary_no_fuzzy", "w/o vocabulary and fuzzy"),
             ("no_harmonization", "w/o harmonization"), ("no_numfmt", "w/o number format")]
NOT_APPLIED = {("ISTAT", "no_structure"), ("ISTAT", "no_fuzzy")}  # structure mapping and fuzzy are not ISTAT steps


def human(x, sign=True):
    """+35, +2,608, -135.0 k, +25.3 M (rows of tab:ablation)."""
    if pd.isna(x):
        return "--"
    x = float(x)
    a = abs(x)
    s = "" if x == 0 or not sign else ("+" if x > 0 else "$-$")
    if a >= 1e6:
        return f"{s}{rnd(a / 1e6, 1):.1f} M"
    if a >= 1e4:
        return f"{s}{rnd(a / 1e3, 1):.1f} k"
    return f"{s}{int(a):,}"


def ablation(chk):
    s = read(AB, "b3_sintesi_ablation__sintesi.csv")
    full_ok = read(AB, "b3_sintesi_ablation__controllo_full.csv")
    ef = read(AB, "b3_sintesi_ablation__var_code_con_effetto.csv")
    # REPO_V020: the key of the full table applies to no table of the source (AIFA: chiave_assente = 1 on one table)
    no_key = {k: bool((g["chiave_assente"] > 0).all()) for k, g in ef.groupby(["fonte", "config"])}
    rows = []
    for src in ("MINIS", "AIFA", "ISTAT"):
        g = s[s["fonte"] == src].set_index("config")
        fu = g.loc["full"]
        rows.append(r"\multicolumn{7}{@{}l}{\textit{" + src + "} (full pipeline: " + f"{int(fu.tabelle)} "
                    + ("table" if int(fu.tabelle) == 1 else "tables") + f", {rnd(fu.righe / 1e6, 1):.1f} M rows)" + r"} \\")
        for cfg, lab in CONFIG_EN:
            r = g.loc[cfg]
            if (src, cfg) in NOT_APPLIED:
                rows.append([lab, r"\multicolumn{6}{c}{no effect (step not applied to ISTAT)}", "", "", "", "", ""])
                continue
            a = r"\(^{a}\)" if int(r.var_code_errore) > 0 else ""
            dv = r["delta_valori_num_%"]
            dvs = ("+" if dv > 0 else "") + f(dv, 1) + (r"\(^{b}\)" if src == "ISTAT" and dv > 0 else "")
            rows.append([lab + a, human(r.delta_righe), "--" if cfg == "no_structure" or (src == "AIFA" and no_key.get((src, cfg))) else human(r.dup_chiave, False),
                         human(r.righe_cod_non_valido, False), int(r.senza_codice_regione), int(r.indicatori_persi), dvs])
        if src != "ISTAT":
            rows.append(r"\midrule")
    write_table("tab_ablation", rows, ["Configuration", r"\(\Delta\)Rows", "Dup. key", "Non-NUTS rows", "No region",
                                       "Ind. lost", r"\(\Delta\)Values (\%)"],
                "Ablation study of the Transform phase: downstream effects when disabling each step, with respect "
                "to the full pipeline", "tab:ablation", colspec="lrrrrrr",
                note=r"\(^{a}\)Two MINIS indicators stop the Transform with an error; deltas on the other 59. "
                     r"\(^{b}\)More values because national, macro-area and provincial records are not discarded. "
                     "--: keys cannot be compared, because the tables differ from the full ones or lack an "
                     "attribute of the key.")
    by = {}
    src = None
    for r in rows:
        if isinstance(r, str):
            for k in ("MINIS", "AIFA", "ISTAT"):
                if r"\textit{" + k + "}" in r:
                    src = k
            continue
        by[(src, r[0].replace(r"\(^{a}\)", ""))] = r
    paper = {("MINIS", "w/o fuzzy matching"): ["+2", "716.8 k", "0", 0, 3, "$-$51.0"],
             ("MINIS", "w/o vocabulary"): ["+2,608", "31", "0", 4, 16, "$-$5.2"],
             ("MINIS", "w/o vocabulary and fuzzy"): ["+2,251", "31", "0", 4, 19, "$-$6.6"],
             ("MINIS", "w/o harmonization"): ["$-$135.0 k", "0", "6.9 M", 0, 0, "$-$1.3"],
             ("MINIS", "w/o number format"): ["$-$194.1 k", "0", "0", 0, 0, "$-$67.9"],
             ("MINIS", "w/o structure mapping"): ["+35", "--", "0", 0, 0, "0.0"],
             ("AIFA", "w/o fuzzy matching"): ["0", "--", "0", 0, 0, "0.0"],
             ("AIFA", "w/o vocabulary"): ["$-$54.5 k", "--", "0", 1, 0, "$-$4.2"],
             ("AIFA", "w/o vocabulary and fuzzy"): ["$-$54.5 k", "--", "0", 1, 0, "$-$4.2"],
             ("AIFA", "w/o harmonization"): ["$-$54.5 k", "0", "1.2 M", 0, 0, "$-$4.2"],
             ("ISTAT", "w/o vocabulary"): ["+25.3 M", "0", "0", 17, 0, r"+306.5\(^{b}\)"],
             ("ISTAT", "w/o harmonization"): ["+25.3 M", "2,546", "29.2 M", 0, 0, r"+306.5\(^{b}\)"],
             ("ISTAT", "w/o number format"): ["0", "0", "0", 0, 0, "0.0"]}
    for k, exp in paper.items():
        for got, e, col in zip(by[k][1:], exp, ("rows", "dup", "nonnuts", "noregion", "lost", "values")):
            chk.eq(f"ablation {k[0]} {k[1]} {col}", got, e)
    chk.eq("ablation control: full = production (tables)",
           f"{int(full_ok.righe_uguali.sum())}/{int(full_ok.tabelle.sum())}", "81/81")
    chk.eq("ablation MINIS tables w/o structure", int(s[(s.fonte == "MINIS") & (s.config == "no_structure")].tabelle.iloc[0]), 242)


# ---------------------------------------------------------------- superkey
def secs(x):
    if x < 1:
        return f"{rnd(x, 2):.2f} s"
    if x < 100:
        return f"{rnd(x, 1):.1f} s"
    return f"{rnd(x, 0):.0f} s"


def superkey(chk):
    t = read(SK, "superkey_tests__tempi_sintetici.csv", dtype={"secondi": str})
    t["s"] = pd.to_numeric(t["secondi"].str.replace(">", "", regex=False), errors="coerce")
    t["timeout"] = t["secondi"].str.startswith(">")
    Ns = [1000, 10000, 100000]
    first = t[t.tipo == "chiave_prima"]
    rows = [[r"Key in the first column (any \(n\))", r"\multicolumn{3}{c}{\(\leq\) "
             + f"{rnd(first.s.max() * 1000, 1):.1f} ms" + "}", "", ""]]
    last = t[(t.tipo == "chiave_ultime_2") & (t.n_colonne == 16)].set_index("n_righe")
    rows.append([r"Key in the last two columns, \(n = 16\)"] + [secs(last.loc[n, "s"]) for n in Ns])
    none = t[t.tipo == "nessuna"]
    for n in (10, 12, 14, 16):
        g = none[none.n_colonne == n].set_index("n_righe")
        rows.append([rf"No key, \(n = {n}\)"] + [(r"\(>\) " + g.loc[N, "secondi"].lstrip(">") + " s (time-out)")
                                                 if g.loc[N, "timeout"] else secs(g.loc[N, "s"]) for N in Ns])
    write_table("tab_superkey_times", rows, ["Case", r"\(N = 1{,}000\)", r"\(N = 10{,}000\)", r"\(N = 100{,}000\)"],
                r"Superkey search time on synthetic tables, by number of descriptive columns \(n\), number of rows "
                r"\(N\) and position of the key.", "tab:superkey_times", colspec="lccc",
                note=r"\texttt{find\_super\_key} only (file reading excluded), controlled session.")
    paper = {(16, 1000): 24, (16, 10000): 54, (14, 100000): 104, (12, 100000): 24.5, (10, 100000): 5.1,
             (10, 1000): 0.26, (12, 1000): 1.2, (14, 10000): 11.9}
    for (n, N), exp in paper.items():
        got = none[(none.n_colonne == n) & (none.n_righe == N)].s.iloc[0]
        tol = 0.5 if exp >= 20 and float(exp).is_integer() else 0.5 * 10 ** -(len(str(exp).split(".")[1]) if "." in str(exp) else 0)
        chk.eq(f"superkey no key n={n} N={N}", got, exp, tol)
    chk.eq("superkey key in first column <= 1.5 ms", bool(first.s.max() <= 0.0015), True)
    chk.eq("superkey timeout n=16 N=100k", bool(none[(none.n_colonne == 16) & (none.n_righe == 100000)].timeout.iloc[0]), True)
    for N, exp in zip(Ns, (0.03, 0.06, 0.32)):
        chk.eq(f"superkey last two N={N}", rnd(last.loc[N, "s"], 2), exp)


# ---------------------------------------------------------------- scalability
MODES = [("python", "pandas (Python)"), ("c", "pandas (C)"), ("dask_sync", "Dask (1 thread)"), ("dask", "Dask")]


def scalability(chk):
    s = read(SC, "b5_scalabilita__sintesi.csv")
    p = read(SC, "b5_scalabilita__pulizia.csv")
    s = s[s["fonte"] == "ISTAT"]
    p = p[p["fonte"] == "ISTAT"].set_index("volume_mb_reale")
    rows = []
    for vol, g in s.groupby("volume_mb_reale", sort=True):
        g = g.set_index("modo")
        pipe = dict(MODES)[g["modo_della_pipeline"].iloc[0]]
        clean = f"{rnd(p.loc[vol, 'secondi_pulizia'], 1):,.1f}" if vol in p.index else "--"
        rows.append([f"{rnd(vol, 0):,.0f}"] + [f(g.loc[m, "mediana_s"], 2) for m, _ in MODES] + [pipe, clean])
    full = s[s.volume_mb_reale == s.volume_mb_reale.max()].set_index("modo")
    peaks = "; ".join(f"{lab} {rnd(full.loc[m, 'picco_mb_mediana'], 0):,.0f}" for m, lab in MODES)
    rows.append(r"\midrule")
    rows.append(r"\multicolumn{7}{l}{Peak memory on the whole file (MiB): " + peaks + r"} \\")
    write_table("tab_scalability", rows, ["Volume (MiB)"] + [lab for _, lab in MODES] + ["Pipeline mode", "Cleaning"],
                "Reading and cleaning time (s) on growing prefixes of the ISTAT death file, by reading mode.",
                "tab:scalability", colspec="rrrrrlr",
                note="median of three repetitions, each in a separate process; cleaning measured once per volume. "
                     "The paper table shows the cleaning time for 50, 300, 1,200 MiB and the whole file only.")
    paper = {"50": ["1.03", "0.31", "0.58", "0.57", "pandas (Python)", "42.5"],
             "300": ["7.20", "1.77", "3.34", "2.72", "Dask", "277.0"],
             "1,200": ["33.97", "7.01", "14.02", "11.54", "Dask", "1,203.4"],
             "2,932": ["484.61", "17.46", "34.48", "28.04", "Dask", "3,105.6"],
             "150": ["3.61", "0.89", "1.70", "1.45", "pandas (Python)", None],
             "600": ["15.79", "3.57", "6.93", "5.52", "Dask", None]}
    for r in rows:
        if isinstance(r, str):
            continue
        for got, e, i in zip(r[1:], paper[r[0]], range(6)):
            if e is not None:
                chk.eq(f"scalability {r[0]} col{i}", got, e)
    # paper: 12,086; 3,010; 5,826; 6,370 MiB. pandas (C) is 3,010.5 MiB: half-up rounding gives 3,011,
    # the paper printed 3,010 (round-half-even), hence the tolerance of 0.5 MiB
    for (m_, _), e in zip(MODES, (12086, 3010, 5826, 6370)):
        chk.eq(f"scalability peak {m_}", full.loc[m_, "picco_mb_mediana"], e, 0.5)
    chk.eq("harmonization whole file s", f(p.loc[p.index.max(), "secondi_armonizzazione"], 1), "19.4")


def main():
    chk = Checks("B transform")
    matching_quality(chk)
    goldstandard_strata(chk)
    bootstrap_sensitivity(chk)
    c, i = threshold(chk)
    fig_threshold(c, i)
    m = baselines(chk)
    fig_baselines(m)
    ablation(chk)
    superkey(chk)
    scalability(chk)
    chk.done()


if __name__ == "__main__":
    main()
