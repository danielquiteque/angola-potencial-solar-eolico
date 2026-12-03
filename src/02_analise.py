"""Análise: engenharia de atributos, EDA, zonas de recurso (k-means) e previsão mensal (ML).

Entrada: data/processed/power_mensal.csv, grade_pontos.csv
Saídas : figures/*.png, data/processed/*.csv, docs/data/painel.json
"""
import json
from itertools import product
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, silhouette_score
from sklearn.preprocessing import StandardScaler

RAIZ = Path(__file__).resolve().parents[1]
PROC, FIG = RAIZ / "data" / "processed", RAIZ / "figures"
WEB = RAIZ / "docs" / "data"
FIG.mkdir(exist_ok=True); WEB.mkdir(parents=True, exist_ok=True)
SEED = 42

plt.rcParams.update({"figure.dpi": 130, "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlesize": 12})
AZUL, LARANJA, VERDE, CINZA = "#1C4676", "#E8833A", "#2A9D74", "#8A96A3"
CORES_ZONA = ["#E8833A", "#2A9D74", "#1C4676", "#B5473A", "#8C6BB1", "#C9A227", "#5AA9E6", "#7A7A7A"]

df = pd.read_csv(PROC / "power_mensal.csv", parse_dates=["data"])
prov = gpd.read_file(RAIZ / "data" / "raw" / "angola_adm1.geojson")
df["ano"], df["mes"] = df["data"].dt.year, df["data"].dt.month
print("linhas:", len(df), "| pontos:", df["id"].nunique(), "| faltantes:\n", df.isna().sum())
df = df.sort_values(["id", "data"])
for c in ["ghi", "ghi_ceu_limpo", "vento50", "vento10", "temp"]:
    df[c] = df.groupby("id")[c].transform(lambda s: s.interpolate(limit_direction="both"))

# ---------------------------------------------------------------- engenharia de atributos
# Solar: produtividade fotovoltaica (kWh/kWp/ano) com correção de temperatura da célula
df["t_celula"] = df["temp"] + 0.03 * df["ghi"] * 100          # ~550 W/m² médios no período diurno
df["pr"] = 0.86 * (1 - 0.004 * (df["t_celula"] - 25))         # perdas do sistema + coef. térmico do silício
df["pv_kwh_kwp_dia"] = df["ghi"] * df["pr"]
df["indice_claridade"] = df["ghi"] / df["ghi_ceu_limpo"]

# Eólico (1): cisalhamento do vento MEDIDO em cada ponto a partir de 10 m e 50 m (lei de potência)
#   alfa = ln(v50/v10) / ln(50/10)  ->  v100 = v50 · (100/50)^alfa
grade = pd.read_csv(PROC / "grade_pontos.csv")[["id", "elevacao"]]
df = df.merge(grade, on="id")
alfa = df.groupby("id").apply(lambda g: np.log(g["vento50"].mean() / g["vento10"].mean()) / np.log(5), include_groups=False)
df["alfa"] = df["id"].map(alfa.clip(0.05, 0.45))
df["vento100"] = df["vento50"] * (100 / 50) ** df["alfa"]
# Eólico (2): densidade do ar pela altitude (atmosfera padrão ISA) e temperatura local -> rho = p / (R·T)
df["rho"] = 101325 * (1 - 2.25577e-5 * df["elevacao"]) ** 5.25588 / (287.05 * (df["temp"] + 273.15))
# Eólico (3): velocidade equivalente ao nível do mar para usar a curva de potência (IEC 61400-12-1)
df["vento100_eq"] = df["vento100"] * (df["rho"] / 1.225) ** (1 / 3)
v = np.linspace(0, 30, 601)
curva = np.where(v < 3, 0, np.where(v < 12, (v**3 - 27) / (12**3 - 27), np.where(v < 25, 1, 0)))


def fator_capacidade(media):
    """Distribuição de Rayleigh (Weibull k=2) com a média mensal -> fator de capacidade."""
    media = np.asarray(media, dtype=float)
    saida = np.empty(len(media))
    for i in range(0, len(media), 20000):  # em blocos, para economizar memória
        m = media[i:i + 20000, None]
        pdf = (np.pi * v / (2 * m**2)) * np.exp(-np.pi * v**2 / (4 * m**2))
        saida[i:i + 20000] = np.trapezoid(pdf * curva, v, axis=1)
    return saida


df["fc_eolico"] = fator_capacidade(df["vento100_eq"].clip(lower=0.1).to_numpy())
df["fc_eolico_nivel_mar"] = fator_capacidade(df["vento100"].clip(lower=0.1).to_numpy())  # só para comparação
df["densidade_potencia"] = 0.5 * df["rho"] * (6 / np.pi) * df["vento100"] ** 3   # W/m², E[v³] Rayleigh
print(f"alfa medido: mediana {alfa.median():.3f} (p10 {alfa.quantile(.1):.3f} – p90 {alfa.quantile(.9):.3f}) | "
      f"rho média {df['rho'].mean():.3f} kg/m³ | FC médio {df['fc_eolico_nivel_mar'].mean():.3f} -> {df['fc_eolico'].mean():.3f} com densidade real")

# ---------------------------------------------------------------- climatologia por ponto
pts = df.groupby(["id", "lon", "lat", "provincia"], as_index=False).agg(
    ghi=("ghi", "mean"), claridade=("indice_claridade", "mean"), temp=("temp", "mean"),
    pv_dia=("pv_kwh_kwp_dia", "mean"), vento50=("vento50", "mean"), vento100=("vento100", "mean"),
    fc_eolico=("fc_eolico", "mean"), densidade=("densidade_potencia", "mean"),
    alfa=("alfa", "first"), rho=("rho", "mean"), elevacao=("elevacao", "first"))
pts["pv_ano"] = pts["pv_dia"] * 365
clim = df.groupby(["id", "mes"])[["ghi", "vento100"]].mean().unstack("mes")
pts["amp_ghi"] = (clim["ghi"].max(axis=1) - clim["ghi"].min(axis=1)).values / pts["ghi"].values
pts["amp_vento"] = (clim["vento100"].max(axis=1) - clim["vento100"].min(axis=1)).values / pts["vento100"].values
pts["complementaridade"] = [np.corrcoef(clim["ghi"].loc[i], clim["vento100"].loc[i])[0, 1] for i in pts["id"]]

# tendência (por década) das médias anuais, 1991-2025
anual = df.groupby(["id", "ano"])[["ghi", "vento100"]].mean().reset_index()
tend = anual.groupby("id").apply(lambda g: pd.Series({
    "tend_ghi": np.polyfit(g["ano"], g["ghi"], 1)[0] * 10,
    "tend_vento": np.polyfit(g["ano"], g["vento100"], 1)[0] * 10}), include_groups=False).reset_index()
pts = pts.merge(tend, on="id")

# ---------------------------------------------------------------- ML 1: zonas de recurso (k-means)
ATR = ["pv_ano", "claridade", "fc_eolico", "amp_ghi", "amp_vento", "complementaridade", "temp"]
X = StandardScaler().fit_transform(pts[ATR])
sil = {k: silhouette_score(X, KMeans(k, n_init=20, random_state=SEED).fit_predict(X)) for k in range(2, 9)}
K = max(range(3, 9), key=lambda k: sil[k])  # pelo menos 3 zonas para interpretação
km = KMeans(K, n_init=50, random_state=SEED).fit(X)
pts["zona"] = km.labels_
ordem = pts.groupby("zona")["pv_ano"].mean().sort_values(ascending=False).index
pts["zona"] = pts["zona"].map({z: i + 1 for i, z in enumerate(ordem)})
resumo_zonas = pts.groupby("zona").agg(n=("id", "size"), pv_ano=("pv_ano", "mean"), ghi=("ghi", "mean"),
                                       fc_eolico=("fc_eolico", "mean"), vento100=("vento100", "mean"),
                                       complementaridade=("complementaridade", "mean"), temp=("temp", "mean"),
                                       provincias=("provincia", lambda s: ", ".join(s.value_counts().index[:3]))).round(3)
print("silhouette:", {k: round(s, 3) for k, s in sil.items()}, "-> K =", K)
print(resumo_zonas)

# índice híbrido de aptidão (0-100)
norm = lambda s: (s - s.min()) / (s.max() - s.min())
pts["indice_solar"] = (100 * norm(pts["pv_ano"])).round(1)
pts["indice_eolico"] = (100 * norm(pts["fc_eolico"])).round(1)
pts["indice_hibrido"] = (0.5 * pts["indice_solar"] + 0.5 * pts["indice_eolico"]
                         + 10 * (-pts["complementaridade"]).clip(lower=0)).round(1)

# análise de sensibilidade do índice: o ranking das províncias muda se os pesos mudarem?
def ranking(w_sol, bonus):
    ind = w_sol * pts["indice_solar"] + (1 - w_sol) * pts["indice_eolico"] + bonus * (-pts["complementaridade"]).clip(lower=0)
    return ind.groupby(pts["provincia"]).mean().sort_values(ascending=False)


base = ranking(0.5, 10)
sensib = []
for w_sol, bonus in product([0.3, 0.5, 0.7], [0, 10, 20]):
    r = ranking(w_sol, bonus)
    sensib.append({"peso_solar": w_sol, "peso_eolico": round(1 - w_sol, 1), "bonus": bonus,
                   "spearman_vs_base": round(r.rank().corr(base.rank().reindex(r.index), method="spearman"), 3),
                   "top3": ", ".join(r.index[:3])})
sensib = pd.DataFrame(sensib)
sensib.to_csv(PROC / "sensibilidade_indice.csv", index=False)
print(sensib)

# ---------------------------------------------------------------- ML 2: previsão mensal (1 mês à frente)
def prepara(alvo):
    d = df[["id", "data", "ano", "mes", "lat", "lon", alvo, "ghi" if alvo != "ghi" else "vento100", "temp"]].copy()
    outro = "ghi" if alvo != "ghi" else "vento100"
    g = d.groupby("id")
    for l in (1, 2, 3, 12, 24, 36):
        d[f"lag{l}"] = g[alvo].shift(l)
    d["clim3"] = d[["lag12", "lag24", "lag36"]].mean(axis=1)
    d["anom1"] = d["lag1"] - g[alvo].shift(13)  # anomalia do último mês em relação ao mesmo mês do ano anterior
    d[f"{outro}_lag1"] = g[outro].shift(1)
    d["temp_lag1"] = g["temp"].shift(1)
    d["mes_sin"], d["mes_cos"] = np.sin(2 * np.pi * d["mes"] / 12), np.cos(2 * np.pi * d["mes"] / 12)
    return d.dropna().reset_index(drop=True)


FEATS_BASE = ["lag1", "lag2", "lag3", "lag12", "lag24", "lag36", "clim3", "anom1", "temp_lag1", "mes_sin", "mes_cos", "lat", "lon"]
GRADE = {"learning_rate": [0.03, 0.1], "max_depth": [4, 8], "max_iter": [300, 600], "min_samples_leaf": [40]}
TESTE_DESDE = pd.Timestamp("2023-01-01")
resultados, cv_tab, previsoes, importancias = {}, [], {}, {}

for alvo, nome in [("ghi", "Irradiação solar (kWh/m²/dia)"), ("vento100", "Vento a 100 m (m/s)")]:
    d = prepara(alvo)
    feats = FEATS_BASE + [c for c in d.columns if c.endswith("_lag1") and c not in ("temp_lag1",) and c != "lag1"]
    treino, teste = d[d["data"] < TESTE_DESDE], d[d["data"] >= TESTE_DESDE]
    # validação cruzada temporal (janela expansível, 5 dobras de 24 meses)
    datas = np.sort(treino["data"].unique())
    cortes = [datas[-24 * (5 - i)] for i in range(5)]
    melhor = None
    for lr, md, mi, msl in product(*GRADE.values()):
        maes = []
        for c in cortes:
            tr, va = treino[treino["data"] < c], treino[(treino["data"] >= c) & (treino["data"] < c + pd.DateOffset(months=24))]
            m = HistGradientBoostingRegressor(learning_rate=lr, max_depth=md, max_iter=mi, min_samples_leaf=msl,
                                              random_state=SEED).fit(tr[feats], tr[alvo])
            maes.append(mean_absolute_error(va[alvo], m.predict(va[feats])))
        linha = dict(alvo=alvo, learning_rate=lr, max_depth=md, max_iter=mi, min_samples_leaf=msl,
                     mae_cv=np.mean(maes), mae_cv_dp=np.std(maes))
        cv_tab.append(linha)
        if melhor is None or linha["mae_cv"] < melhor["mae_cv"]:
            melhor = linha
    print(alvo, "melhor:", melhor)
    modelo = HistGradientBoostingRegressor(learning_rate=melhor["learning_rate"], max_depth=melhor["max_depth"],
                                           max_iter=melhor["max_iter"], min_samples_leaf=melhor["min_samples_leaf"],
                                           random_state=SEED).fit(treino[feats], treino[alvo])
    p = modelo.predict(teste[feats])

    def met(y, yhat):
        return dict(MAE=mean_absolute_error(y, yhat), RMSE=mean_squared_error(y, yhat) ** 0.5, R2=r2_score(y, yhat),
                    MAPE=float(np.mean(np.abs((y - yhat) / y)) * 100))
    resultados[alvo] = {"Ingênuo sazonal (t-12)": met(teste[alvo], teste["lag12"]),
                        "Climatologia (média 3 anos)": met(teste[alvo], teste["clim3"]),
                        "Gradient Boosting": met(teste[alvo], p)}
    teste = teste.assign(prev=p)
    previsoes[alvo] = teste
    # R² DENTRO de cada ponto (36 meses de teste por ponto): mede a habilidade temporal sem o efeito
    # das diferenças entre regiões, que inflam o R² calculado com todos os pontos juntos.
    for nome_m, col in [("Ingênuo sazonal (t-12)", "lag12"), ("Climatologia (média 3 anos)", "clim3"), ("Gradient Boosting", "prev")]:
        r2p = teste.groupby("id").apply(lambda g: r2_score(g[alvo], g[col]), include_groups=False)
        resultados[alvo][nome_m]["R2_ponto"] = float(r2p.median())
    for nome_m in resultados[alvo]:
        resultados[alvo][nome_m]["ganho_vs_clim_%"] = (1 - resultados[alvo][nome_m]["MAE"]
                                                       / resultados[alvo]["Climatologia (média 3 anos)"]["MAE"]) * 100
    # importância por permutação (amostra)
    from sklearn.inspection import permutation_importance
    amostra = teste.sample(min(8000, len(teste)), random_state=SEED)
    pi = permutation_importance(modelo, amostra[feats], amostra[alvo], n_repeats=5, random_state=SEED,
                                scoring="neg_mean_absolute_error")
    importancias[alvo] = pd.Series(pi.importances_mean, index=feats).sort_values(ascending=False)

cv_tab = pd.DataFrame(cv_tab).round(4)
cv_tab.to_csv(PROC / "cv_hiperparametros.csv", index=False)
met_tab = pd.concat({a: pd.DataFrame(r).T for a, r in resultados.items()}).round(4)
met_tab.to_csv(PROC / "metricas_teste.csv")
print(met_tab)
pts.round(4).to_csv(PROC / "pontos_indicadores.csv", index=False)

# ---------------------------------------------------------------- figuras
def mapa(col, titulo, cmap, rotulo, arquivo, discreto=False):
    fig, ax = plt.subplots(figsize=(7, 7))
    prov.boundary.plot(ax=ax, color="#5B6B7D", linewidth=0.6, zorder=3)
    if discreto:
        for z in sorted(pts[col].unique()):
            m = pts[col] == z
            ax.scatter(pts.loc[m, "lon"], pts.loc[m, "lat"], color=CORES_ZONA[z - 1], marker="s", s=58,
                       linewidths=0, zorder=2, label=f"Zona {z}")
        ax.legend(loc="lower left", frameon=False)
    else:
        sc = ax.scatter(pts["lon"], pts["lat"], c=pts[col], cmap=cmap, marker="s", s=58, linewidths=0, zorder=2)
        cb = fig.colorbar(sc, ax=ax, shrink=0.6, pad=0.02); cb.set_label(rotulo)
    ax.set_title(titulo); ax.set_aspect("equal"); ax.set_axis_off()
    fig.tight_layout(); fig.savefig(FIG / arquivo, bbox_inches="tight"); plt.close(fig)


mapa("pv_ano", "Produtividade fotovoltaica estimada", "YlOrRd", "kWh/kWp/ano", "mapa_pv.png")
mapa("vento100", "Velocidade média do vento a 100 m", "GnBu", "m/s", "mapa_vento.png")
mapa("fc_eolico", "Fator de capacidade eólico estimado", "PuBu", "fração (0–1)", "mapa_fc_eolico.png")
mapa("zona", f"Zonas de recurso (k-means, k={K})", "tab10", "", "mapa_zonas.png", discreto=True)
mapa("complementaridade", "Complementaridade sol × vento (correlação sazonal)", "RdBu_r", "r (negativo = complementar)", "mapa_complementaridade.png")
mapa("indice_hibrido", "Índice híbrido de aptidão (0–100)", "viridis", "índice", "mapa_indice_hibrido.png")

# sazonalidade por zona
fig, axs = plt.subplots(1, 2, figsize=(11, 4))
cl = df.merge(pts[["id", "zona"]], on="id").groupby(["zona", "mes"])[["ghi", "vento100"]].mean().reset_index()
for z, g in cl.groupby("zona"):
    axs[0].plot(g["mes"], g["ghi"], marker="o", ms=3, color=CORES_ZONA[z - 1], label=f"Zona {z}")
    axs[1].plot(g["mes"], g["vento100"], marker="o", ms=3, color=CORES_ZONA[z - 1], label=f"Zona {z}")
axs[0].set(title="Irradiação solar média por mês", ylabel="kWh/m²/dia", xticks=range(1, 13))
axs[1].set(title="Vento a 100 m médio por mês", ylabel="m/s", xticks=range(1, 13))
axs[0].legend(frameon=False, fontsize=8)
fig.tight_layout(); fig.savefig(FIG / "sazonalidade_zonas.png"); plt.close(fig)

# série anual nacional
an = df.groupby("ano")[["ghi", "vento100"]].mean()
fig, ax = plt.subplots(figsize=(10, 3.6)); ax2 = ax.twinx()
ax.plot(an.index, an["ghi"], color=LARANJA, marker="o", ms=3, label="Irradiação (kWh/m²/dia)")
ax2.plot(an.index, an["vento100"], color=AZUL, marker="s", ms=3, label="Vento 100 m (m/s)")
ax.set_ylabel("kWh/m²/dia", color=LARANJA); ax2.set_ylabel("m/s", color=AZUL); ax2.spines["right"].set_visible(True)
ax.set_title("Médias anuais em Angola, 1991–2025 (NASA POWER)")
fig.tight_layout(); fig.savefig(FIG / "serie_anual.png"); plt.close(fig)

# previsão x observado (ponto com maior índice híbrido) e importância
top_id = int(pts.sort_values("indice_hibrido", ascending=False)["id"].iloc[0])
fig, axs = plt.subplots(2, 2, figsize=(12, 7))
for j, (alvo, rot) in enumerate([("ghi", "kWh/m²/dia"), ("vento100", "m/s")]):
    t = previsoes[alvo]; t1 = t[t["id"] == top_id]
    hist = df[(df["id"] == top_id) & (df["data"] >= "2019-01-01")]
    axs[0, j].plot(hist["data"], hist[alvo], color=CINZA, lw=1, label="Observado")
    axs[0, j].plot(t1["data"], t1["prev"], color=LARANJA if alvo == "ghi" else AZUL, lw=2, label="Previsto (teste)")
    axs[0, j].axvline(TESTE_DESDE, color="k", ls=":", lw=1)
    axs[0, j].set(title=f"{'Irradiação' if alvo == 'ghi' else 'Vento 100 m'} — ponto de maior aptidão", ylabel=rot)
    axs[0, j].legend(frameon=False, fontsize=8)
    imp = importancias[alvo].head(8)[::-1]
    axs[1, j].barh(imp.index, imp.values, color=LARANJA if alvo == "ghi" else AZUL)
    axs[1, j].set(title="Importância por permutação (Δ MAE)")
fig.tight_layout(); fig.savefig(FIG / "previsao_importancia.png"); plt.close(fig)

# silhouette
fig, ax = plt.subplots(figsize=(5, 3.2))
ax.plot(list(sil), list(sil.values()), marker="o", color=AZUL); ax.axvline(K, color=LARANJA, ls="--")
ax.set(title="Escolha de k (silhouette)", xlabel="k", ylabel="silhouette")
fig.tight_layout(); fig.savefig(FIG / "silhouette.png"); plt.close(fig)

# ---------------------------------------------------------------- dados para a página web
clim_g = clim["ghi"].round(2); clim_v = clim["vento100"].round(2)
pontos_web = []
for r in pts.itertuples():
    pontos_web.append({"id": int(r.id), "lon": r.lon, "lat": r.lat, "provincia": r.provincia, "zona": int(r.zona),
                       "ghi": round(r.ghi, 2), "pv_ano": round(r.pv_ano), "vento100": round(r.vento100, 2),
                       "fc_eolico": round(r.fc_eolico, 3), "densidade": round(r.densidade), "temp": round(r.temp, 1), "elevacao": int(r.elevacao), "alfa": round(r.alfa, 3), "rho": round(r.rho, 3),
                       "complementaridade": round(r.complementaridade, 2), "tend_ghi": round(r.tend_ghi, 3),
                       "tend_vento": round(r.tend_vento, 3), "indice_solar": r.indice_solar,
                       "indice_eolico": r.indice_eolico, "indice_hibrido": r.indice_hibrido,
                       "clim_ghi": clim_g.loc[r.id].tolist(), "clim_vento": clim_v.loc[r.id].tolist()})
prov_tab = pts.groupby("provincia").agg(pv_ano=("pv_ano", "mean"), fc_eolico=("fc_eolico", "mean"),
                                        vento100=("vento100", "mean"), indice_hibrido=("indice_hibrido", "mean"),
                                        n=("id", "size")).round(3).sort_values("indice_hibrido", ascending=False)
prov_tab.to_csv(PROC / "provincias.csv")
painel = {
    "pontos": pontos_web,
    "zonas": resumo_zonas.reset_index().to_dict(orient="records"),
    "silhouette": {str(k): round(s, 4) for k, s in sil.items()}, "k": K,
    "metricas": {a: {m: {k: round(v, 4) for k, v in mm.items()} for m, mm in r.items()} for a, r in resultados.items()},
    "melhores_hiper": cv_tab.loc[cv_tab.groupby("alvo")["mae_cv"].idxmin()].to_dict(orient="records"),
    "anual": {"ano": an.index.tolist(), "ghi": an["ghi"].round(3).tolist(), "vento100": an["vento100"].round(3).tolist()},
    "provincias": prov_tab.reset_index().to_dict(orient="records"),
    "resumo": {"n_pontos": len(pts), "n_meses": int(df["data"].nunique()), "periodo": "1991–2025",
               "pv_medio": round(pts["pv_ano"].mean()), "pv_max": round(pts["pv_ano"].max()),
               "fc_medio": round(pts["fc_eolico"].mean(), 3), "fc_max": round(pts["fc_eolico"].max(), 3),
               "ghi_medio": round(pts["ghi"].mean(), 2), "vento_medio": round(pts["vento100"].mean(), 2),
               "pv_min": round(pts["pv_ano"].min()), "alfa_mediana": round(float(alfa.median()), 3),
               "rho_medio": round(pts["rho"].mean(), 3), "elev_media": round(pts["elevacao"].mean()),
               "fc_medio_nivel_mar": round(float(df.groupby("id")["fc_eolico_nivel_mar"].mean().mean()), 3)},
    "sensibilidade": sensib.to_dict(orient="records"),
}
(WEB / "painel.json").write_text(json.dumps(painel, ensure_ascii=False), encoding="utf-8")
prov.to_file(WEB / "provincias.geojson", driver="GeoJSON")
print(json.dumps(painel["resumo"], ensure_ascii=False))
print(prov_tab.head(6))
print("top híbrido:\n", pts.sort_values("indice_hibrido", ascending=False)[["lon", "lat", "provincia", "pv_ano", "fc_eolico", "indice_hibrido"]].head(8))
