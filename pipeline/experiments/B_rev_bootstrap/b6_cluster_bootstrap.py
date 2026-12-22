# -*- coding: utf-8 -*-
r"""
B6 - Differenza di AUC tra baseline e fuzzy (canonical renaming) con lo stesso bootstrap della Tab. 3.

Schema: quello principale di b2_cluster_bootstrap.py, importato da li' (dataset ricampionati, coppia presente in
k dataset = peso 1/k, strati di dominio, Rao-Wu, B = 2.000, seed 20261101). Appaiato: stesse repliche per tutti
i metodi. AUC e AP pesate, per la Tab. 3 (fuzzy) e la Tab. S6 (tutti i metodi); intervalli percentili al 95%. La F1 della Fig. 3b (cross-validation) non cambia.

Input (sola lettura): B_baseline/out/b6_baseline_<data_ora>.xlsx, il piu' recente (fogli punteggi e metriche),
B_fuzzy_eval/out/fuzzy_annotato_2026.xlsx, config/info_<FONTE>.json.
Output: out/b6_cluster_bootstrap.xlsx (fogli dAUC e AUC_AP). La figura si disegna con paper/make_all.py.

Uso (da pipeline/):
  python experiments/B_rev_bootstrap/b6_cluster_bootstrap.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b2_cluster_bootstrap as b2  # noqa: E402

_b6 = sorted((HERE.parent / "B_baseline" / "out").glob("b6_baseline_*.xlsx"))
if not _b6:
    raise SystemExit("B_baseline/out/b6_baseline_*.xlsx mancante: eseguire prima B_baseline/b6_baseline.py")
IN_B6 = _b6[-1]
METODI = ["coma", "jaro_winkler", "embedding", "cupid", "token_set", "sflooding", "cupid_ita"]


def main():
    d = b2.carica_gs(b2.DEF_GS, "canonical")
    cp = b2.tabella_coppie(d)
    cl, W = b2.pesi(d, cp, "var_code")
    tags = b2.catalogo(b2.DEF_CONFIG)
    dom = np.array([b2.tag_di(v, tags)[0] for v in cl])
    n_dom = pd.Series(dom).value_counts()
    strati = np.array([t if n_dom[t] >= b2.SOGLIA_STRATI else "Domini accorpati" for t in dom])

    s = pd.read_excel(IN_B6, sheet_name="punteggi")
    s = s[s["step"] == "canonical"].copy()
    s["pair"] = s["item_a"].astype(str) + " || " + s["item_b"].astype(str)
    s = s.set_index("pair").loc[cp.index]
    y = cp["y"].to_numpy()
    if len(s) != 330 or not (s["y"].to_numpy() == y).all():
        raise SystemExit("STOP: punteggi e gold standard non corrispondono.")
    met = pd.read_excel(IN_B6, sheet_name="metriche")
    met_c = met[met["step"] == "canonical"].set_index("metodo")

    def confronti(v):  # 1 se il MATCH supera il NON_MATCH, 1/2 a pari merito
        p, n = v[y == 1], v[y == 0]
        return (p[:, None] > n[None, :]) + 0.5 * (p[:, None] == n[None, :])

    def auc_pesata(K, w):
        wp, wn = w[:, y == 1], w[:, y == 0]
        with np.errstate(all="ignore"):
            return ((wp @ K) * wn).sum(1) / (wp.sum(1) * wn.sum(1))

    def ap_pesata(v, w):  # average precision con pesi; i pari merito formano un solo passo, come in scikit-learn
        o = np.argsort(-v, kind="stable")
        fine = np.r_[np.flatnonzero(np.diff(v[o])), len(v) - 1]
        tp = np.cumsum(w[:, o] * y[o], axis=1)[:, fine]
        tot = np.cumsum(w[:, o], axis=1)[:, fine]
        with np.errstate(all="ignore"):
            prec = np.where(tot > 0, tp / tot, 0.0)
            return (np.diff(tp, axis=1, prepend=0.0) * prec).sum(1) / tp[:, -1]

    K = {m: confronti(s[m].to_numpy(float)) for m in ["fuzzy"] + METODI}
    for m in K:
        if abs(K[m].mean() - met_c.loc[m, "AUC"]) > 1e-4:
            raise SystemExit(f"STOP: AUC di {m} diversa da b6_baseline ({K[m].mean()} / {met_c.loc[m, 'AUC']}).")
    righe = []
    for schema, st, rw in (("PRINCIPALE (come Tab. 3)", strati, True), ("dataset, senza strati", None, False)):
        w = b2.moltiplicatori(len(cl), st, rw, np.random.default_rng(b2.SEED)) @ W
        base = auc_pesata(K["fuzzy"], w)
        for m in METODI:
            q = auc_pesata(K[m], w) - base
            lo, hi = np.nanquantile(q, [0.025, 0.975])
            righe.append(dict(schema=schema, metodo=m, AUC=K[m].mean(), dAUC=K[m].mean() - K["fuzzy"].mean(),
                              ic_lo=lo, ic_hi=hi, esclude_zero=bool(lo > 0 or hi < 0),
                              ic_lo_coppie=met_c.loc[m, "dAUC_ci_low"], ic_hi_coppie=met_c.loc[m, "dAUC_ci_high"],
                              repliche_indefinite=int(np.isnan(q).sum())))
    r = pd.DataFrame(righe)
    w = b2.moltiplicatori(len(cl), strati, True, np.random.default_rng(b2.SEED)) @ W
    uno, righe = np.ones((1, len(y))), []
    for m in K:
        v = s[m].to_numpy(float)
        ap0 = float(ap_pesata(v, uno)[0])
        if abs(ap0 - met_c.loc[m, "AP"]) > 1e-4:
            raise SystemExit(f"STOP: AP di {m} diversa da b6_baseline ({ap0} / {met_c.loc[m, 'AP']}).")
        x = dict(metodo=m)
        for nome, st0, rep in (("AUC", K[m].mean(), auc_pesata(K[m], w)), ("AP", ap0, ap_pesata(v, w))):
            lo, hi = np.nanquantile(rep, [0.025, 0.975])
            x.update({nome: st0, f"{nome}_lo": lo, f"{nome}_hi": hi,
                      f"{nome}_lo_coppie": met_c.loc[m, f"{nome}_ci_low"], f"{nome}_hi_coppie": met_c.loc[m, f"{nome}_ci_high"]})
        righe.append(x)
    ua = pd.DataFrame(righe)
    leg = pd.DataFrame({"voce": ["schema", "dataset", "strati", "B", "seed", "ic_*_coppie"], "valore": [
        "b2_cluster_bootstrap.py, schema principale; repliche appaiate tra i metodi", len(cl), len(set(strati)), b2.B,
        b2.SEED, "ricampionamento delle coppie (b6_baseline.py)"]})
    out = HERE / "out" / "b6_cluster_bootstrap.xlsx"
    out.parent.mkdir(exist_ok=True)
    with pd.ExcelWriter(out) as xw:
        leg.to_excel(xw, sheet_name="legenda", index=False)
        r.round(6).to_excel(xw, sheet_name="dAUC", index=False)
        ua.round(6).to_excel(xw, sheet_name="AUC_AP", index=False)
    print(r.drop(columns=["AUC", "repliche_indefinite"]).round(3).to_string(index=False))
    print("\n" + ua.round(3).to_string(index=False))
    print(f"\nScritto {out}")


if __name__ == "__main__":
    main()
