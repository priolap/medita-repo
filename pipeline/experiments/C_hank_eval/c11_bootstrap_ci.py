"""C11 - Bootstrap 95% CIs for HANK metrics (per-question means), Gemma-2 vs Llama-3.
Input : out/kaggle_c4/out/c4_metrics.xlsx (sheet per_answer), or the path given as argv[1]
Output: out/c11_bootstrap_ci.xlsx, or the path given as argv[2]
Percentile bootstrap over questions, stratified by LEVEL, paired between models,
B = 10,000, seed 20261101. paper/scripts/build_C_hank.py repeats the same computation."""
from pathlib import Path
import sys, numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
src = sys.argv[1] if len(sys.argv) > 1 else str(HERE / "out" / "kaggle_c4" / "out" / "c4_metrics.xlsx")
out = sys.argv[2] if len(sys.argv) > 2 else str(HERE / "out" / "c11_bootstrap_ci.xlsx")
B, SEED = 10_000, 20261101
M = {"EM":"EM","ROUGE-1 F1":"ROUGE1_REF_F1","ROUGE-2 F1":"ROUGE2_REF_F1","ROUGE-L F1":"ROUGEL_REF_F1",
     "BLEU-4":"BLEU","METEOR":"METEOR","BERTScore F1":"BERT_F1","Hallucination rate":"IS_HALL"}
pa = pd.read_excel(src, sheet_name="per_answer")
g = pa[pa.MODEL=="gemma2"].set_index("ID").sort_index(); l = pa[pa.MODEL=="llama3"].set_index("ID").sort_index()
assert (g.index==l.index).all() and len(g)==300
lev = g.LEVEL.values; rng = np.random.default_rng(SEED)
idx_by = {k: np.where(lev==k)[0] for k in np.unique(lev)}
boot = np.stack([np.concatenate([rng.choice(v, len(v)) for v in idx_by.values()]) for _ in range(B)])
rows=[]
for name,col in M.items():
    a=g[col].astype(float).values; b=l[col].astype(float).values
    ba=a[boot].mean(1); bb=b[boot].mean(1); bd=ba-bb
    q=lambda x: np.percentile(x,[2.5,97.5])
    rows.append(dict(metric=name,column=col,gemma2=a.mean(),gemma2_lo=q(ba)[0],gemma2_hi=q(ba)[1],
                     llama3=b.mean(),llama3_lo=q(bb)[0],llama3_hi=q(bb)[1],
                     diff=a.mean()-b.mean(),diff_lo=q(bd)[0],diff_hi=q(bd)[1]))
res=pd.DataFrame(rows)
with pd.ExcelWriter(out) as w:
    pd.DataFrame({"voce":["input","metodo","B","seed","nota"],
                  "valore":[src,"percentile bootstrap sulle domande, stratificato per LEVEL, appaiato tra modelli",B,SEED,
                            "le medie coincidono con il foglio classic"]}).to_excel(w,"README",index=False)
    res.to_excel(w,"ci",index=False)
print(res.round(3).to_string())
