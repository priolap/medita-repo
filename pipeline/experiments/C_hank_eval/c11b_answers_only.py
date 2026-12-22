# -*- coding: utf-8 -*-
r"""
C11b - HANK: allucinazioni nelle risposte senza astensione e metriche sulle domande con contesto sufficiente.

Stesso schema di c11_bootstrap_ci.py: ricampionamento delle domande, stratificato per livello e appaiato tra i
modelli, B = 10.000, seed 20261101, intervalli percentili al 95%. Dati: c4_metrics.xlsx, foglio per_answer.
  - "non-abstaining": risposte che non sono astensioni (MOD_ABS falso; per Llama-3 formula di astensione assente);
  - "sufficient context": domande il cui riferimento non e' un'astensione (GOLD_ABS falso).
Controllo: gli IC del tasso di allucinazione su 300 domande devono coincidere con la tabella del paper.

Uso (da pipeline/):
  python experiments/C_hank_eval/c11b_answers_only.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
IN = HERE / "out" / "kaggle_c4" / "out" / "c4_metrics.xlsx"
OUT = HERE / "out" / "c11b_answers_only.xlsx"
B, SEED = 10_000, 20261101

p = pd.read_excel(IN, sheet_name="per_answer")
d = {m: p[p.MODEL == m].set_index("ID") for m in ("gemma2", "llama3")}
d["llama3"] = d["llama3"].loc[d["gemma2"].index]
liv = d["gemma2"].LEVEL.to_numpy()
rng = np.random.default_rng(SEED)
idx = np.hstack([rng.choice(np.flatnonzero(liv == k), (B, int((liv == k).sum()))) for k in ("LOW", "MID", "HIGH")])
righe = []


def misura(nome, col, filtro):
    st, rep, n = {}, {}, {}
    for m, x in d.items():
        v, f = x[col].to_numpy(float), filtro(x).astype(float)
        st[m], n[m] = (v * f).sum() / f.sum(), int(f.sum())
        rep[m] = (v * f)[idx].sum(1) / f[idx].sum(1)
    q = lambda a: np.quantile(a, [0.025, 0.975])
    r = dict(misura=nome, n_gemma2=n["gemma2"], n_llama3=n["llama3"])
    for m in d:
        r[m] = st[m]; r[f"{m}_lo"], r[f"{m}_hi"] = q(rep[m])
    r["diff"] = st["gemma2"] - st["llama3"]
    r["diff_lo"], r["diff_hi"] = q(rep["gemma2"] - rep["llama3"])
    righe.append(r)


tutte = lambda x: np.ones(len(x), bool)
risposte = lambda x: ~x.MOD_ABS.to_numpy(bool)
suff = lambda x: ~x.GOLD_ABS.to_numpy(bool)
misura("Hallucination rate, 300 questions (controllo)", "IS_HALL", tutte)
misura("Hallucination rate, non-abstaining responses", "IS_HALL", risposte)
for nome, col in (("ROUGE-1 F1", "ROUGE1_REF_F1"), ("ROUGE-L F1", "ROUGEL_REF_F1"), ("BLEU-4", "BLEU"),
                  ("METEOR", "METEOR"), ("BERTScore F1", "BERT_F1"), ("Hallucination rate", "IS_HALL")):
    misura(nome + ", sufficient context", col, suff)
for k in ("LOW", "MID", "HIGH"):
    misura(f"ROUGE-1 F1, sufficient context, {k}", "ROUGE1_REF_F1", lambda x, k=k: suff(x) & (x.LEVEL == k).to_numpy())
r = pd.DataFrame(righe)
c = r.iloc[0]
if [round(c[k], 3) for k in ("gemma2_lo", "gemma2_hi", "llama3_lo", "llama3_hi")] != [0.050, 0.113, 0.247, 0.353]:
    raise SystemExit("STOP: gli IC di controllo non coincidono con la tabella del paper.")
r.round(4).to_excel(OUT, index=False)
print(r.round(3).to_string(index=False))
print(f"\nControllo OK. Scritto {OUT}")
