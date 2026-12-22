"""B2 - IC al 95% di P, R e F1 del fuzzy matcher (canonical renaming) con cluster bootstrap sui dataset.

Schema principale:
  - unita' di ricampionamento: il dataset (VAR_CODE); una coppia distinta presente in k dataset pesa 1/k
    in ciascuno, cosi' la stima puntuale resta quella della Tab. 3;
  - strati: domini (TAG del catalogo config/info_<FONTE>.json); i domini con meno di 5 dataset sono
    accorpati in un solo strato; i VAR_CODE assenti dal catalogo prendono il TAG delle varianti con
    suffisso numerico (AASL_STAFFDIP_TIPO -> AASL_STAFFDIP_TIPO1/TIPO2), se univoco;
  - riscalamento di Rao-Wu: in ogni strato di n dataset se ne estraggono n-1 con reinserimento e i pesi
    si moltiplicano per n/(n-1) (corregge la varianza ridotta del fattore (n-1)/n);
  - per ogni replica P, R e F1 micro-averaged sui totali pesati; F1 calcolato sulla replica;
  - B = 2.000, seed 20261101, intervalli percentili al 95%.
Predizione alla soglia della piattaforma: decision in {renamed, joined}. Curva 80-95: ratio >= soglia e
coppia non bloccata per altri motivi (stessa regola di B_fuzzy_eval/b4_stats.py, righe 34-36 e 103-112).
Stesse repliche per tutte le soglie dentro uno schema.

Sensibilita' (stesso seed per ogni schema): bootstrap delle coppie stratificato per classe (MATCH/NON_MATCH);
bootstrap delle coppie non stratificato; dataset senza strati; dataset con strati senza Rao-Wu; coppia
intera assegnata al primo dataset in cui compare; cluster per famiglia di dataset (primi due token del
VAR_CODE); BCa dello schema principale; bootstrap multinomiale delle coppie (B = 10.000).
Between-file e sheets: solo conteggi (ogni replica darebbe R = 0, oppure P = R = 1: IC degenere).

Input (sola lettura):
  experiments/B_fuzzy_eval/out/fuzzy_annotato_2026.xlsx (foglio Annotazione)
  config/info_AIFA.json, info_ISTAT.json, info_MINIS.json
  experiments/B_fuzzy_eval/out/b4_risultati.xlsx (foglio curva, solo per il controllo)
Output: out/b2_cluster_bootstrap.xlsx nella cartella di questo script.
Conta e ricampiona, non misura tempi. I percorsi sono relativi a pipeline/.

Uso (da pipeline/):
    python experiments/B_rev_bootstrap/b2_cluster_bootstrap.py
"""
import argparse
import json
from datetime import date
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
MEDITA = HERE.parents[1]
DEF_GS = MEDITA / "experiments" / "B_fuzzy_eval" / "out" / "fuzzy_annotato_2026.xlsx"
DEF_B4 = MEDITA / "experiments" / "B_fuzzy_eval" / "out" / "b4_risultati.xlsx"
DEF_CONFIG = MEDITA / "config"
DEF_OUT = HERE / "out" / "b2_cluster_bootstrap.xlsx"

B, SEED, SOGLIA_STRATI = 2000, 20261101, 5
SOGLIE = list(range(80, 96))
POSITIVE = {"renamed", "joined"}
BLOCKED = {"not_renamed_suffix", "not_renamed_target_already_in_table", "above_threshold_not_in_dictionary",
           "target_already_in_table", "above_threshold_in_dictionary"}
ATTESI = {"TP": 24, "FP": 2, "FN": 9, "TN": 295}                      # Tab. 3, canonical
IC_TAB3 = {"P": (0.800, 1.000), "R": (0.571, 0.871), "F1": (0.694, 0.912)}  # bootstrap multinomiale, solo controllo
METRICHE = ("P", "R", "F1")
PIATT = "piattaforma"
ND = NormalDist()


# ----------------------------------------------------------------------------- dati
def carica_gs(path, step):
    d = pd.read_excel(path, sheet_name="Annotazione")
    d = d[(d["step"] == step) & d["LABEL"].isin(["MATCH", "NON_MATCH"])].copy()
    d["pair"] = d["item_a"].astype(str) + " || " + d["item_b"].astype(str)
    d["y"] = (d["LABEL"] == "MATCH").astype(int)
    d["var_code"] = d["var_code"].astype(str)
    incoerenti = d.groupby("pair")[["LABEL", "decision", "ratio"]].nunique().gt(1).any(axis=1).sum()
    if incoerenti:
        raise SystemExit(f"{step}: {incoerenti} coppie con etichetta, decisione o ratio non univoci.")
    return d


def tabella_coppie(d):
    """Una riga per coppia distinta, nell'ordine in cui compare nel gold standard."""
    p = d.drop_duplicates("pair").set_index("pair")
    out = pd.DataFrame(index=p.index)
    out["y"] = p["y"].to_numpy()
    out["ratio"] = p["ratio"].astype(float).to_numpy()
    out["decision"] = p["decision"].astype(str).to_numpy()
    out["primo_var_code"] = p["var_code"].to_numpy()
    return out


def predizioni(cp):
    blocc = cp["decision"].isin(BLOCKED).to_numpy()
    yh = {PIATT: cp["decision"].isin(POSITIVE).to_numpy().astype(float)}
    for t in SOGLIE:
        yh[t] = ((cp["ratio"].to_numpy() >= t) & ~blocc).astype(float)
    return yh


def catalogo(config_dir):
    tags, fonte = {}, {}
    for s in ("AIFA", "ISTAT", "MINIS"):
        for e in json.load(open(Path(config_dir) / f"info_{s}.json", encoding="utf-8")):
            v, t = e["VAR_CODE"], e.get("TAG")
            if v in tags and tags[v] != t:
                raise SystemExit(f"Catalogo: VAR_CODE {v} con TAG diversi ({tags[v]}, {t}).")
            tags[v], fonte[v] = t, s
    return tags


def tag_di(v, tags):
    """TAG del catalogo; se manca, quello (univoco) delle varianti v + cifre (es. ..._TIPO1, ..._TIPO2)."""
    if tags.get(v):
        return tags[v], "catalogo"
    cand = {t for c, t in tags.items() if c.startswith(v) and c[len(v):].isdigit() and t}
    if len(cand) == 1:
        return cand.pop(), "varianti con suffisso numerico"
    return "(senza TAG)", "assente"


# ----------------------------------------------------------------------------- pesi e ricampionamento
def pesi(d, cp, col):
    """Matrice cluster x coppie: una coppia presente in k cluster distinti pesa 1/k in ciascuno."""
    u = d.drop_duplicates(["pair", col])
    k = u.groupby("pair")[col].transform("nunique").to_numpy()
    cl = list(dict.fromkeys(u[col]))
    ci, pi = {c: i for i, c in enumerate(cl)}, {p: i for i, p in enumerate(cp.index)}
    W = np.zeros((len(cl), len(cp)))
    for p, c, kk in zip(u["pair"], u[col], k):
        W[ci[c], pi[p]] += 1.0 / kk
    return cl, W


def pesi_prima_occorrenza(cp):
    cl = list(dict.fromkeys(cp["primo_var_code"]))
    ci = {c: i for i, c in enumerate(cl)}
    W = np.zeros((len(cl), len(cp)))
    for j, c in enumerate(cp["primo_var_code"]):
        W[ci[c], j] = 1.0
    return cl, W


def celle(W, y, yh):
    return np.stack([W @ (y * yh), W @ ((1 - y) * yh), W @ (y * (1 - yh)), W @ ((1 - y) * (1 - yh))], axis=1)


def metriche(S):
    tp, fp, fn = S[..., 0], S[..., 1], S[..., 2]
    with np.errstate(all="ignore"):
        return {"P": tp / (tp + fp), "R": tp / (tp + fn), "F1": 2 * tp / (2 * tp + fp + fn)}


def moltiplicatori(n, strati, rao_wu, rng):
    """Matrice B x n: quante volte (con il peso di Rao-Wu) ogni cluster entra in ogni replica."""
    C = np.zeros((B, n))
    gruppi = [np.arange(n)] if strati is None else [np.flatnonzero(strati == s) for s in dict.fromkeys(strati)]
    for g in gruppi:
        nh = len(g)
        m = nh - 1 if (rao_wu and nh > 1) else nh
        f = nh / m
        idx = rng.integers(0, nh, size=(B, m))
        np.add.at(C, (np.repeat(np.arange(B), m), g[idx].ravel()), f)
    return C


def bootstrap(W, y, yhat, strati=None, rao_wu=False, soglie=None):
    rng = np.random.default_rng(SEED)
    C = moltiplicatori(W.shape[0], strati, rao_wu, rng)
    out = {}
    for th in (soglie or [PIATT] + SOGLIE):
        S = celle(W, y, yhat[th])
        out[th] = dict(stima=metriche(S.sum(0)), rep=metriche(C @ S), S=S)
    return out


def percentile(v):
    ok = v[~np.isnan(v)]
    lo, hi = np.quantile(ok, [0.025, 0.975])
    return float(lo), float(hi), int(np.isnan(v).sum())


def bca(v, theta, S):
    """BCa: z0 dalla quota di repliche sotto la stima (pareggi a meta'); a dal jackknife che toglie un cluster."""
    ok = v[~np.isnan(v)]
    p0 = (ok < theta).mean() + 0.5 * (ok == theta).mean()
    z0 = ND.inv_cdf(min(max(p0, 1e-6), 1 - 1e-6))
    jack = metriche(S.sum(0)[None, :] - S)
    out = {}
    for k in METRICHE:
        j = jack[k][~np.isnan(jack[k])]
        jm = j.mean()
        den = 6 * (((jm - j) ** 2).sum()) ** 1.5
        out[k] = ((jm - j) ** 3).sum() / den if den > 0 else 0.0
    return z0, out


def intervallo_bca(v, theta, z0, a):
    ok = v[~np.isnan(v)]
    q = []
    for al in (0.025, 0.975):
        z = ND.inv_cdf(al)
        q.append(float(np.quantile(ok, ND.cdf(z0 + (z0 + z) / (1 - a * (z0 + z))))))
    return q


def txt(lo, hi, dec):
    return f"[{lo:.{dec}f}, {hi:.{dec}f}]"


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gs", default=str(DEF_GS))
    ap.add_argument("--b4", default=str(DEF_B4))
    ap.add_argument("--config", default=str(DEF_CONFIG))
    ap.add_argument("--out", default=str(DEF_OUT))
    a = ap.parse_args()

    tags = catalogo(a.config)
    d = carica_gs(a.gs, "canonical")
    cp = tabella_coppie(d)
    y = cp["y"].to_numpy().astype(float)
    yhat = predizioni(cp)
    controlli = []

    def ctrl(voce, atteso, ottenuto, fatale=True):
        esito = "OK" if atteso == ottenuto else "DIVERSO"
        controlli.append(dict(controllo=voce, atteso=str(atteso), ottenuto=str(ottenuto), esito=esito))
        if esito != "OK" and fatale:
            raise SystemExit(f"Controllo fallito: {voce}: atteso {atteso}, ottenuto {ottenuto}.")

    # --- controlli sui conteggi
    c0 = celle(np.ones((1, len(cp))), y, yhat[PIATT])[0]
    ctrl("coppie distinte (canonical)", 330, len(cp))
    ctrl("TP/FP/FN/TN alla soglia della piattaforma", tuple(ATTESI.values()), tuple(int(x) for x in c0))
    ctrl("predizione a 90 = decisione della piattaforma", True, bool((yhat[90] == yhat[PIATT]).all()))
    if Path(a.b4).exists():
        cv = pd.read_excel(a.b4, sheet_name="curva")
        cv = cv[cv["step"] == "canonical"].set_index("soglia")
        diff = [t for t in SOGLIE if tuple(int(x) for x in celle(np.ones((1, len(cp))), y, yhat[t])[0])
                != tuple(int(cv.loc[t, c]) for c in ("TP", "FP", "FN", "TN"))]
        ctrl("curva 80-95 uguale a b4_risultati.xlsx (soglie diverse)", "[]", str(diff))
    else:
        controlli.append(dict(controllo="curva uguale a b4_risultati.xlsx", atteso="", ottenuto="file assente",
                              esito="NON ESEGUITO"))

    # --- dataset, domini, strati
    cl, W = pesi(d, cp, "var_code")
    ctrl("somma dei pesi 1/k = coppie distinte", 330.0, round(float(W.sum()), 6))
    ctrl("celle pesate = celle delle coppie", tuple(ATTESI.values()),
         tuple(int(round(x)) for x in celle(W, y, yhat[PIATT]).sum(0)))
    fonte = d.drop_duplicates("var_code").set_index("var_code")["source"]
    tg = [tag_di(v, tags) for v in cl]
    dom = np.array([t for t, _ in tg])
    ndom = pd.Series(dom).value_counts()
    strati = np.array([t if ndom[t] >= SOGLIA_STRATI else "Domini accorpati" for t in dom])
    S_p = celle(W, y, yhat[PIATT])
    ds = pd.DataFrame({"var_code": cl, "fonte": [fonte[v] for v in cl], "dominio": dom,
                       "origine_TAG": [o for _, o in tg], "strato": strati,
                       "famiglia": ["_".join(v.split("_")[:2]) for v in cl],
                       "coppie_pesate": W.sum(1), "TP": S_p[:, 0], "FP": S_p[:, 1], "FN": S_p[:, 2], "TN": S_p[:, 3],
                       "con_MATCH": (W @ y > 0)})
    st = (ds.groupby("strato", sort=False)
          .agg(dataset=("var_code", "size"), domini=("dominio", lambda s: ", ".join(dict.fromkeys(s))),
               dataset_con_MATCH=("con_MATCH", "sum"), TP=("TP", "sum"), FP=("FP", "sum"), FN=("FN", "sum"))
          .sort_values("dataset", ascending=False).reset_index())

    # --- schemi
    fam_d = d.assign(famiglia=d["var_code"].str.split("_").str[:2].str.join("_"))
    clf, Wf = pesi(fam_d, cp, "famiglia")
    cl1, W1 = pesi_prima_occorrenza(cp)
    s1 = np.array([dict(zip(cl, strati))[v] for v in cl1])
    schemi = {
        "PRINCIPALE: dataset 1/k, strati di dominio, Rao-Wu": (W, strati, True),
        "coppie, stratificato per classe": (np.eye(len(cp)), cp["y"].to_numpy(), False),
        "coppie, non stratificato": (np.eye(len(cp)), None, False),
        "dataset 1/k, senza strati": (W, None, False),
        "dataset 1/k, strati di dominio, senza Rao-Wu": (W, strati, False),
        "coppia intera nel primo dataset, strati, Rao-Wu": (W1, s1, True),
        "famiglie di dataset 1/k, senza strati": (Wf, None, False),
    }
    ncl = {"PRINCIPALE: dataset 1/k, strati di dominio, Rao-Wu": len(cl), "coppie, stratificato per classe": len(cp),
           "coppie, non stratificato": len(cp), "dataset 1/k, senza strati": len(cl),
           "dataset 1/k, strati di dominio, senza Rao-Wu": len(cl),
           "coppia intera nel primo dataset, strati, Rao-Wu": len(cl1), "famiglie di dataset 1/k, senza strati": len(clf)}
    ris = {n: bootstrap(Wm, y, yhat, s, rw) for n, (Wm, s, rw) in schemi.items()}
    PRINC = next(iter(schemi))

    # --- bootstrap multinomiale delle coppie (confronto)
    rng = np.random.default_rng(SEED)
    n = sum(ATTESI.values())
    mm = rng.multinomial(n, np.array(list(ATTESI.values())) / n, size=10_000).astype(float)
    att = metriche(mm[:, :3])
    attuali = {}
    for k in METRICHE:
        lo, hi, _ = percentile(att[k])
        attuali[k] = (lo, hi)
        ctrl(f"IC multinomiale di {k} riprodotto", IC_TAB3[k], (round(lo, 3), round(hi, 3)), fatale=False)

    # --- tabelle di output
    r0 = ris[PRINC][PIATT]
    tab3 = []
    for k in METRICHE:
        lo, hi, nn = percentile(r0["rep"][k])
        tab3.append(dict(metrica=k, stima=float(r0["stima"][k]), ic_lo=lo, ic_hi=hi, ampiezza=hi - lo,
                         IC_2_decimali=txt(lo, hi, 2), IC_3_decimali=txt(lo, hi, 3), repliche_indefinite=nn,
                         IC_multinomiale=txt(*attuali[k], 3), ampiezza_multinomiale=attuali[k][1] - attuali[k][0]))
    tab3 = pd.DataFrame(tab3)

    curva = []
    for t in SOGLIE:
        r = ris[PRINC][t]
        S = r["S"].sum(0)
        row = dict(soglia=t, TP=int(round(S[0])), FP=int(round(S[1])), FN=int(round(S[2])), TN=int(round(S[3])))
        for k in METRICHE:
            lo, hi, nn = percentile(r["rep"][k])
            row.update({k: float(r["stima"][k]), f"{k}_lo": lo, f"{k}_hi": hi, f"{k}_IC_2_decimali": txt(lo, hi, 2)})
            row[f"{k}_repliche_indefinite"] = nn
        curva.append(row)
    curva = pd.DataFrame(curva)

    sens, sens_c = [], []
    amp_princ = {k: percentile(r0["rep"][k])[1] - percentile(r0["rep"][k])[0] for k in METRICHE}
    for nome, rr in ris.items():
        for k in METRICHE:
            lo, hi, nn = percentile(rr[PIATT]["rep"][k])
            sens.append(dict(schema=nome, metrica=k, stima=float(rr[PIATT]["stima"][k]), ic_lo=lo, ic_hi=hi,
                             ampiezza=hi - lo, ampiezza_su_principale=(hi - lo) / amp_princ[k],
                             IC_2_decimali=txt(lo, hi, 2), cluster=ncl[nome], repliche_indefinite=nn))
        for t in SOGLIE:
            lo, hi, _ = percentile(rr[t]["rep"]["F1"])
            sens_c.append(dict(schema=nome, soglia=t, F1=float(rr[t]["stima"]["F1"]), F1_lo=lo, F1_hi=hi, ampiezza=hi - lo))
    for k in METRICHE:
        sens.append(dict(schema="coppie, multinomiale (B = 10.000)", metrica=k,
                         stima=float(r0["stima"][k]), ic_lo=attuali[k][0], ic_hi=attuali[k][1],
                         ampiezza=attuali[k][1] - attuali[k][0],
                         ampiezza_su_principale=(attuali[k][1] - attuali[k][0]) / amp_princ[k],
                         IC_2_decimali=txt(*attuali[k], 2), cluster=len(cp), repliche_indefinite=0))
    sens = pd.DataFrame(sens)
    sens_c = pd.DataFrame(sens_c).pivot_table(index="soglia", columns="schema", values="ampiezza").reset_index()

    z0s, bc = {}, []
    for k in METRICHE:
        v, th = r0["rep"][k], float(r0["stima"][k])
        ok = v[~np.isnan(v)]
        p0 = (ok < th).mean() + 0.5 * (ok == th).mean()
        z0 = ND.inv_cdf(min(max(p0, 1e-6), 1 - 1e-6))
        _, acc = bca(v, th, r0["S"])
        blo, bhi = intervallo_bca(v, th, z0, acc[k])
        plo, phi, _ = percentile(v)
        bc.append(dict(metrica=k, stima=th, z0=z0, accelerazione=acc[k], bca_lo=blo, bca_hi=bhi,
                       perc_lo=plo, perc_hi=phi, quota_repliche_uguali_stima=float((ok == th).mean())))
    bc = pd.DataFrame(bc)

    # --- A2: between-file e sheets (solo conteggi)
    a2 = []
    for step in ("files", "sheets"):
        ds2 = carica_gs(a.gs, step)
        c2 = tabella_coppie(ds2)
        yy = c2["y"].to_numpy().astype(float)
        cc = celle(np.ones((1, len(c2))), yy, predizioni(c2)[PIATT])[0]
        mt = metriche(cc)
        vc_m = ds2.loc[ds2["y"] == 1, "var_code"].nunique()
        nota = ("TP + FP = 0: P indefinita; ogni replica, con qualsiasi schema, da' R = 0 (IC [0, 0])."
                if step == "files" else "P = R = 1: ogni replica da' 1 (IC [1, 1]); BCa non calcolabile.")
        a2.append(dict(step=step, coppie=len(c2), TP=int(cc[0]), FP=int(cc[1]), FN=int(cc[2]), TN=int(cc[3]),
                       P=float(mt["P"]), R=float(mt["R"]), F1=float(mt["F1"]), dataset=ds2["var_code"].nunique(),
                       dataset_con_MATCH=vc_m, fonti=", ".join(sorted(ds2["source"].unique())), nota=nota))
    a2 = pd.DataFrame(a2)

    readme = pd.DataFrame({"voce": [
        "data", "gold standard", "cataloghi", "controllo curva", "unita' di valutazione", "schema principale",
        "strati", "B", "seed", "intervallo", "predizione", "curva", "sensibilita'", "A2", "nota"],
        "valore": [
            date.today().isoformat(), a.gs, a.config, a.b4,
            f"coppia distinta (item_a, item_b), step canonical, LABEL MATCH/NON_MATCH: {len(cp)} coppie",
            "cluster bootstrap sui dataset (VAR_CODE); coppia presente in k dataset = peso 1/k in ciascuno; "
            "P, R, F1 micro sui totali pesati di ogni replica",
            f"domini (TAG del catalogo); domini con meno di {SOGLIA_STRATI} dataset accorpati; "
            f"{st.shape[0]} strati; riscalamento di Rao-Wu (n-1 dataset estratti per strato, pesi x n/(n-1))",
            B, SEED, "percentile al 95% (2,5 e 97,5); BCa solo come sensibilita' (foglio bca)",
            "soglia della piattaforma: decision in {renamed, joined}",
            "soglia t: ratio >= t e coppia non bloccata (b4_stats.py); stesse repliche per tutte le soglie",
            "ogni schema con lo stesso seed; ampiezze confrontate con lo schema principale",
            "between-file e sheets: solo conteggi, IC degenere",
            "chiavi e percorsi relativi a pipeline/"]})

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(a.out) as w:
        readme.to_excel(w, sheet_name="README", index=False)
        pd.DataFrame(controlli).to_excel(w, sheet_name="controlli", index=False)
        tab3.round(4).to_excel(w, sheet_name="tab3_canonical", index=False)
        curva.round(4).to_excel(w, sheet_name="curva_80_95", index=False)
        sens.round(4).to_excel(w, sheet_name="sensibilita", index=False)
        sens_c.round(4).to_excel(w, sheet_name="sensibilita_curva_F1", index=False)
        bc.round(4).to_excel(w, sheet_name="bca", index=False)
        st.round(3).to_excel(w, sheet_name="strati", index=False)
        ds.round(3).to_excel(w, sheet_name="dataset", index=False)
        a2.round(4).to_excel(w, sheet_name="A2_files_sheets", index=False)

    pd.set_option("display.width", 220)
    print(pd.DataFrame(controlli).to_string(index=False))
    print(f"\nStrati ({st.shape[0]}):\n" + st[["strato", "dataset", "dataset_con_MATCH"]].to_string(index=False))
    print("\nTab. 3 (canonical, schema principale):\n" + tab3[["metrica", "stima", "IC_2_decimali", "IC_3_decimali",
                                                                  "IC_multinomiale", "repliche_indefinite"]].round(3).to_string(index=False))
    print("\nSensibilita' (ampiezza dell'IC di F1 alla soglia della piattaforma):")
    print(sens[sens.metrica == "F1"][["schema", "IC_2_decimali", "ampiezza", "ampiezza_su_principale"]].round(3).to_string(index=False))
    print(f"\nScritto: {a.out}")


if __name__ == "__main__":
    main()
