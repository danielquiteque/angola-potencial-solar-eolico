"""Deck cinematográfico (fundo azul em degradê alternado): HTML 1920×1080 -> PNG (Edge headless) -> PPTX com notas.

Uso: python src/06_slides_cinematograficos.py
"""
import base64
import json
import os
import subprocess
import time
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import qrcode
from matplotlib.colors import LinearSegmentedColormap
from pptx import Presentation
from pptx.util import Emu

RAIZ = Path(__file__).resolve().parents[1]
OUT = RAIZ / "apresentacao"
BUILD = OUT / "_build"
BUILD.mkdir(parents=True, exist_ok=True)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
LOGOS = RAIZ.parent / "_ftl_assets" / "logos_parceiros.png"   # faixa de logos extraída do template oficial
URL_PAGINA = "https://danielquiteque.github.io/angola-potencial-solar-eolico/"

D = json.loads((RAIZ / "docs" / "data" / "painel.json").read_text(encoding="utf-8"))
R = D["resumo"]
pts = pd.read_csv(RAIZ / "data" / "processed" / "pontos_indicadores.csv")
prov = gpd.read_file(RAIZ / "data" / "raw" / "angola_adm1.geojson")
br = lambda x, d=0: f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
CORES_ZONA = ["#FFAD6B", "#62D6A9", "#8CC8FF"]

# ------------------------------------------------------------------ figuras em tema escuro (fundo transparente)
plt.rcParams.update({"text.color": "#E3EAF5", "axes.labelcolor": "#C9D6E8", "xtick.color": "#AFC2DA",
                     "ytick.color": "#AFC2DA", "axes.edgecolor": "#5B7BA6", "font.size": 13,
                     "font.family": ["Segoe UI", "DejaVu Sans"]})


def mapa_escuro(col, cmap, arq, cat=False, vmin=None, vmax=None):
    fig, ax = plt.subplots(figsize=(8, 8))
    fig.patch.set_alpha(0); ax.set_facecolor("none")
    if cat:
        for z in sorted(pts[col].unique()):
            m = pts[col] == z
            ax.scatter(pts.loc[m, "lon"], pts.loc[m, "lat"], color=CORES_ZONA[z - 1], marker="s", s=118, linewidths=0)
    else:
        ax.scatter(pts["lon"], pts["lat"], c=pts[col], cmap=cmap, marker="s", s=118, linewidths=0, vmin=vmin, vmax=vmax)
    prov.boundary.plot(ax=ax, color="#0B1E3D", linewidth=1.1, alpha=.9)
    prov.dissolve().boundary.plot(ax=ax, color="#E3EAF5", linewidth=1.6)
    ax.set_aspect("equal"); ax.set_axis_off()
    fig.savefig(BUILD / arq, transparent=True, bbox_inches="tight", dpi=160); plt.close(fig)


sol = LinearSegmentedColormap.from_list("sol", ["#FFF1C1", "#FDC66B", "#F28C38", "#D2492A", "#8E1B1B"])
vento = LinearSegmentedColormap.from_list("vento", ["#16345F", "#2C6CB0", "#5AA9E6", "#A9E1FF", "#F4FBFF"])
hib = LinearSegmentedColormap.from_list("hib", ["#1E2A5A", "#3B528B", "#21918C", "#5EC962", "#FDE725"])
mapa_escuro("pv_ano", sol, "d_pv.png")
mapa_escuro("fc_eolico", vento, "d_fc.png")
mapa_escuro("indice_hibrido", hib, "d_hib.png")
mapa_escuro("zona", None, "d_zonas.png", cat=True)
mapa_escuro("complementaridade", LinearSegmentedColormap.from_list("c", ["#62D6A9", "#1C4676", "#FF6B6B"]), "d_comp.png", vmin=-1, vmax=1)

# grade de pontos (slide de dados)
fig, ax = plt.subplots(figsize=(8, 8)); fig.patch.set_alpha(0)
prov.plot(ax=ax, color="#1C4676", edgecolor="#8CC8FF", linewidth=.8)
ax.scatter(pts["lon"], pts["lat"], s=14, color="#62D6A9")
ax.set_aspect("equal"); ax.set_axis_off()
fig.savefig(BUILD / "d_grade.png", transparent=True, bbox_inches="tight", dpi=160); plt.close(fig)

# sazonalidade por zona
men = pd.read_csv(RAIZ / "data" / "processed" / "power_mensal.csv", usecols=["id", "data", "ghi", "vento50"])
men["mes"] = pd.to_datetime(men["data"]).dt.month
men["vento100"] = men["vento50"] * 2 ** 0.14
cl = men.merge(pts[["id", "zona"]], on="id").groupby(["zona", "mes"])[["ghi", "vento100"]].mean().reset_index()
fig, axs = plt.subplots(1, 2, figsize=(13, 4.6)); fig.patch.set_alpha(0)
for z, g in cl.groupby("zona"):
    axs[0].plot(g["mes"], g["ghi"], marker="o", lw=3, color=CORES_ZONA[z - 1], label=f"Zona {z}")
    axs[1].plot(g["mes"], g["vento100"], marker="o", lw=3, color=CORES_ZONA[z - 1], label=f"Zona {z}")
MES = list("JFMAMJJASOND")
for ax, t, u in [(axs[0], "Irradiação solar", "kWh/m²/dia"), (axs[1], "Vento a 100 m", "m/s")]:
    ax.set_facecolor("none"); ax.set_title(t, fontsize=17, fontweight="bold", color="#F4F7FB", loc="left")
    ax.set_ylabel(u); ax.set_xticks(range(1, 13), MES); ax.grid(alpha=.15)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
axs[0].legend(frameon=False, fontsize=13)
fig.tight_layout(); fig.savefig(BUILD / "d_sazon.png", transparent=True, dpi=160); plt.close(fig)

qrcode.make(URL_PAGINA, border=2).save(BUILD / "qr.png")


def uri(p):
    p = Path(p)
    if not p.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()


IMG = {k: uri(BUILD / f"{k}.png") for k in ["d_pv", "d_fc", "d_hib", "d_zonas", "d_comp", "d_grade", "d_sazon", "qr"]}
IMG["prev"] = uri(RAIZ / "figures" / "previsao_importancia.png")
LOGO = uri(LOGOS)

# ------------------------------------------------------------------ estilo
FUNDOS = {"escuro": "linear-gradient(160deg,#071631 0%,#0D2348 55%,#12305A 100%)",
          "principal": "linear-gradient(160deg,#12305A 0%,#1C4676 100%)",
          "alt": "linear-gradient(200deg,#1A4272 0%,#245388 100%)"}
CSS = """
@page{size:1920px 1080px;margin:0}*{box-sizing:border-box;margin:0;padding:0}
body{width:1920px;height:1080px;overflow:hidden;font-family:Inter,"Segoe UI",sans-serif;color:#E3EAF5;font-variant-ligatures:none}
.s{position:relative;width:1920px;height:1080px;overflow:hidden;padding:110px 120px 90px}
.s:before{content:"";position:absolute;inset:0;background:radial-gradient(circle at 85% 15%,rgba(140,200,255,.16),transparent 45%),radial-gradient(circle at 10% 95%,rgba(98,214,169,.10),transparent 40%);pointer-events:none}
.grao{position:absolute;inset:0;opacity:.07;background-image:radial-gradient(#fff 1px,transparent 1px);background-size:4px 4px;pointer-events:none}
h1,h2,.num{font-family:"Space Grotesk",Inter,sans-serif;font-variant-ligatures:none}
.kicker{font-size:22px;letter-spacing:4px;text-transform:uppercase;color:#62D6A9;font-weight:700;margin-bottom:22px}
h2{font-size:78px;line-height:1.02;color:#F4F7FB;font-weight:700;letter-spacing:-1.5px}
h2 em{font-style:normal;color:#FFAD6B}
.lead{font-size:30px;line-height:1.45;color:#C9D6E8;margin-top:26px;max-width:1100px}
.logo{position:absolute;top:34px;right:44px;background:#fff;border-radius:16px;padding:8px 18px;height:78px;display:flex;align-items:center;box-shadow:0 8px 30px rgba(0,0,0,.25)}
.logo img{height:62px}
.rod{position:absolute;left:120px;right:120px;bottom:34px;display:flex;justify-content:space-between;font-size:18px;color:#8FA6C4;letter-spacing:1px}
.barra{position:absolute;left:0;bottom:0;height:8px;width:100%;background:linear-gradient(90deg,#FFAD6B,#F2B544,#62D6A9,#8CC8FF)}
.card{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.14);border-radius:26px;padding:34px 38px;backdrop-filter:blur(4px)}
.num{font-size:84px;font-weight:700;color:#fff;line-height:1}
.num small{font-size:32px;color:#C9D6E8;font-weight:500;margin-left:8px}
.rot{font-size:23px;color:#AFC2DA;margin-top:12px;line-height:1.4}
.sol{color:#FFAD6B}.vento{color:#8CC8FF}.menta{color:#62D6A9}.ouro{color:#F2B544}
.chip{display:inline-block;font-size:20px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;padding:8px 18px;border-radius:999px;background:rgba(98,214,169,.16);color:#62D6A9;margin-bottom:18px}
table{border-collapse:collapse;width:100%;font-size:25px}th{color:#8FA6C4;font-size:18px;text-transform:uppercase;letter-spacing:1px;text-align:right;padding:10px 14px;border-bottom:1px solid rgba(255,255,255,.2)}
td{padding:13px 14px;text-align:right;border-bottom:1px solid rgba(255,255,255,.09)}th:first-child,td:first-child{text-align:left}
tr.top td{color:#fff;font-weight:700;background:rgba(98,214,169,.13)}
"""


def slide(fundo, corpo, rodape=True):
    rod = ('<div class="rod"><span>DANIEL QUITEQUE · SPACE TECH BOOTCAMP 2026</span>'
           '<span>FUTURE TECH LEADERS BRASIL · PNUD</span></div>') if rodape else ""
    logo = f'<div class="logo"><img src="{LOGO}"></div>' if LOGO else ""
    return (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600;700&display=swap">'
            f'<style>{CSS}</style></head><body><div class="s" style="background:{FUNDOS[fundo]}"><div class="grao"></div>'
            f'{logo}{corpo}{rod}<div class="barra"></div></div></body></html>')


M, H = D["metricas"], {h["alvo"]: h for h in D["melhores_hiper"]}
P = D["provincias"]
red_s = M["ghi"]["Gradient Boosting"]["ganho_vs_clim_%"]        # ganho sobre o baseline FORTE (climatologia)
red_v = M["vento100"]["Gradient Boosting"]["ganho_vs_clim_%"]
SENS = D["sensibilidade"]
SP_MIN = br(np.floor(min(r["spearman_vs_base"] for r in SENS) * 100) / 100, 2)  # truncado, nunca arredondado para cima

S = []  # (nome, fundo, html, notas)

S.append(("01_capa", "escuro", f"""
<img src="{IMG['d_pv']}" style="position:absolute;right:40px;top:120px;height:920px;filter:drop-shadow(0 0 60px rgba(255,140,60,.35))">
<div style="position:relative;max-width:1080px;margin-top:120px">
  <div class="kicker">Uma nova geração de especialistas em tecnologia</div>
  <h2 style="font-size:104px">Onde o <em>sol</em> e o <span class="vento">vento</span> podem eletrificar Angola?</h2>
  <p class="lead" style="font-size:32px">Potencial solar e eólico com 35 anos de dados de satélite e reanálise da NASA, geoprocessamento e machine learning.</p>
  <div style="margin-top:60px;display:flex;gap:22px;align-items:center">
    <div style="width:6px;height:78px;background:#62D6A9;border-radius:3px"></div>
    <div><div style="font-size:36px;font-weight:700;color:#fff">Daniel Quiteque</div>
    <div style="font-size:23px;color:#AFC2DA;margin-top:6px">Projeto final · Space Tech Bootcamp 2026 · Future Tech Leaders Brasil (PNUD)</div></div>
  </div>
</div>""", "Boa noite! Sou o Daniel Quiteque. Vou apresentar meu projeto final do Space Tech Bootcamp: como usar dados de satélite da NASA para descobrir onde o sol e o vento podem levar eletricidade a Angola. O mapa ao fundo já é um resultado: a produtividade solar estimada em cada ponto do país."))

S.append(("02_contexto", "principal", f"""
<div class="kicker">Contexto</div>
<h2>Muito sol, muito território…<br><em>e metade do país no escuro.</em></h2>
<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:30px;margin-top:70px">
  <div class="card"><div class="num ouro">~48%</div><div class="rot">da população angolana <b style="color:#fff">tem acesso à eletricidade</b>; o restante, sobretudo no interior e no sul, vive sem rede.<br><span style="font-size:17px;color:#8FA6C4">Fonte: Banco Mundial, WDI (2022)</span></div></div>
  <div class="card"><div class="num vento">Norte</div><div class="rot">concentra a geração, com <b style="color:#fff">hidrelétricas no rio Kwanza</b>, vulneráveis a secas.</div></div>
  <div class="card"><div class="num sol">Diesel</div><div class="rot">abastece vilas e serviços fora da rede: <b style="color:#fff">caro, poluente</b> e dependente de logística.</div></div>
</div>
<div class="card" style="margin-top:34px;display:flex;gap:30px;align-items:center;border-color:rgba(98,214,169,.4)">
  <div class="num menta" style="font-size:60px">🛰️</div>
  <div class="rot" style="margin:0;font-size:27px;color:#E3EAF5"><b>Oportunidade espacial:</b> satélites e reanálises medem sol e vento em <b>todo o país</b>, inclusive onde não existe estação meteorológica.</div>
</div>""", "Angola tem um paradoxo: muito sol e um território enorme, mas cerca de metade da população sem eletricidade. A geração está concentrada nas hidrelétricas do norte, e as secas do sul afetam justamente quem já está longe da rede. Muitas vilas dependem de diesel. A tecnologia espacial permite olhar o país inteiro de uma vez."))

S.append(("03_objetivos", "alt", """
<div class="kicker">Objetivos</div>
<h2>Responder com dados abertos:<br><em>onde investir em sol e vento?</em></h2>
<div style="display:grid;grid-template-columns:repeat(5,1fr);gap:22px;margin-top:80px">
""" + "".join(f'<div class="card" style="padding:36px 30px;min-height:440px;border-top:6px solid {c}"><div class="num" style="font-size:96px;color:{c}">{i}</div><div class="rot" style="font-size:29px;line-height:1.45;color:#E3EAF5;margin-top:26px">{t}</div></div>'
              for i, (c, t) in enumerate([("#62D6A9", "Construir um <b>pipeline reprodutível</b> em Python sobre a API NASA POWER"),
                                          ("#FFAD6B", "Converter clima em <b>energia</b>: kWh/kWp e fator de capacidade"),
                                          ("#8CC8FF", "Agrupar o país em <b>zonas de recurso</b> e ranquear as províncias"),
                                          ("#F2B544", "<b>Prever</b> o próximo mês de sol e vento com ML"),
                                          ("#C9A7FF", "Publicar uma <b>página web interativa</b> no GitHub Pages")], 1)) + "</div>",
          "O objetivo geral é descobrir onde estão os melhores recursos solar e eólico. Ele se divide em cinco passos que seguem o pipeline: dados, física, zonas, previsão e entrega na web."))

S.append(("04_ods", "escuro", """
<div class="kicker">Relação com os ODS</div>
<h2>Energia limpa como <em>infraestrutura de desenvolvimento</em></h2>
<div style="display:grid;grid-template-columns:1.25fr 1fr 1fr;gap:28px;margin-top:70px;min-height:520px">
  <div class="card" style="padding:44px;background:linear-gradient(160deg,#FCC30B,#E2A800);color:#2B2100;border:none"><div class="num" style="color:#2B2100">ODS 7</div><div style="font-size:30px;font-weight:700;margin-top:14px">Energia limpa e acessível</div><div style="font-size:24px;margin-top:14px;line-height:1.45">Indica onde instalar mini-redes solares e usinas híbridas (metas 7.1 e 7.2): acesso para quem não tem e mais renováveis na matriz.</div></div>
  <div class="card" style="padding:44px;background:linear-gradient(160deg,#3F7E44,#2F6234);border:none"><div class="num">ODS 13</div><div style="font-size:28px;font-weight:700;margin-top:14px;color:#fff">Ação climática</div><div style="font-size:23px;margin-top:14px;line-height:1.45;color:#E8F3E9">Menos diesel e menos dependência de chuva: mais resiliência às secas do sul.</div></div>
  <div class="card" style="padding:44px;background:linear-gradient(160deg,#FD6925,#D9541A);border:none"><div class="num">ODS 9</div><div style="font-size:28px;font-weight:700;margin-top:14px;color:#fff">Inovação e infraestrutura</div><div style="font-size:23px;margin-top:14px;line-height:1.45;color:#FFF0E8">Dados espaciais abertos e código aberto como ferramenta de planejamento.</div></div>
</div>""", "O ODS principal é o 7: energia acessível e limpa. O projeto também toca o 13, porque reduz diesel e dependência hídrica, e o 9, porque mostra como dados espaciais abertos viram ferramenta de planejamento de infraestrutura."))

S.append(("05_dados", "principal", f"""
<img src="{IMG['d_grade']}" style="position:absolute;right:90px;top:150px;height:820px">
<div style="max-width:1000px">
<div class="kicker">Metodologia · fonte dos dados</div>
<h2>NASA POWER:<br><em>35 anos</em> vistos do espaço</h2>
<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:22px;margin-top:56px">
  <div class="card" style="padding:26px"><div class="num" style="font-size:66px">415</div><div class="rot">pontos numa grade de 0,5° (≈55 km)</div></div>
  <div class="card" style="padding:26px"><div class="num" style="font-size:66px">420</div><div class="rot">meses (1991–2025)</div></div>
  <div class="card" style="padding:26px"><div class="num menta" style="font-size:66px">174k</div><div class="rot">registros, 0 faltantes</div></div>
</div>
<div class="card" style="margin-top:28px;font-size:24px;line-height:1.6;color:#E3EAF5">
  <b class="sol">☀ Irradiação</b> global e de céu limpo (satélite CERES) · <b class="vento">🌬 Vento</b> a 10 e 50 m (reanálise MERRA-2) · <b style="color:#F2B544">🌡 Temperatura</b> a 2 m<br>
  <span style="color:#AFC2DA">Fronteiras: geoBoundaries (18 províncias) · API pública, sem cadastro · Python: requests + geopandas</span>
</div></div>""", "Os dados vêm da API NASA POWER, que combina o satélite CERES para radiação e a reanálise MERRA-2 para vento e temperatura. Criei uma grade de 415 pontos recortada pelo contorno de Angola e baixei 420 meses para cada um: 174 mil registros, sem nenhum faltante. É o dado geoespacial do projeto."))

passos = [("#62D6A9", "ETL", "API → grade 0,5° → spatial join com províncias"),
          ("#FFAD6B", "Física", "FV: GHI × PR(T<sub>célula</sub>)<br>Vento 100 m com α medido + densidade do ar pela altitude → fator de capacidade"),
          ("#8CC8FF", "EDA", "Sazonalidade, tendência, claridade, complementaridade"),
          ("#C9A7FF", "k-means", "7 atributos padronizados<br>k = 3 por silhouette"),
          ("#F2B544", "Gradient Boosting", "Mês seguinte · busca em grade<br>CV temporal 5 dobras"),
          ("#FF8FA3", "Deploy", "Página no GitHub Pages<br>notebook guiado")]
S.append(("06_metodologia", "alt", """
<div class="kicker">Metodologia · tipo de análise e método</div>
<h2>Geoespacial + séries temporais + <em>machine learning</em></h2>
<div style="display:flex;gap:0;margin-top:90px;align-items:stretch">""" + "".join(
    f'<div style="flex:1;display:flex;align-items:center"><div class="card" style="flex:1;height:300px;padding:28px 24px;border-top:6px solid {c}">'
    f'<div style="font-size:18px;color:#8FA6C4;font-weight:700;letter-spacing:2px">PASSO {i}</div>'
    f'<div style="font-family:Space Grotesk;font-size:36px;font-weight:700;color:{c};margin:10px 0 14px">{t}</div>'
    f'<div style="font-size:21px;line-height:1.45;color:#E3EAF5">{d}</div></div>'
    + ('<div style="font-size:40px;color:#5B7BA6;padding:0 6px">›</div>' if i < 6 else "") + "</div>"
    for i, (c, t, d) in enumerate(passos, 1)) + """</div>
<p class="lead" style="margin-top:50px;font-size:26px">Treino 1994–2022 · <b style="color:#fff">teste fora da amostra 2023–2025</b> · métricas MAE, RMSE, R², MAPE · comparação com baselines ingênuo sazonal e climatologia.</p>""",
          "O método tem seis passos. ETL com a grade; física para transformar irradiação em kWh por kWp e vento em fator de capacidade; análise exploratória; k-means para as zonas; gradient boosting para prever o mês seguinte, com validação cruzada temporal para não vazar informação do futuro; e o deploy na web."))

S.append(("07_sol", "escuro", f"""
<img src="{IMG['d_pv']}" style="position:absolute;left:60px;top:110px;height:900px;filter:drop-shadow(0 0 50px rgba(255,140,60,.3))">
<div style="position:absolute;left:1000px;top:150px;width:800px">
  <div class="kicker">Resultado 1 · Solar</div>
  <h2>O país inteiro é <em>solar</em>.<br>O sul é excepcional.</h2>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:50px">
    <div class="card"><div class="num sol">{br(R['pv_medio'])}</div><div class="rot">kWh/kWp/ano em média</div></div>
    <div class="card"><div class="num sol">{br(R['pv_max'])}</div><div class="rot">kWh/kWp/ano no melhor ponto</div></div>
    <div class="card"><div class="num">{br(R['ghi_medio'], 2)}</div><div class="rot">kWh/m²/dia de irradiação</div></div>
    <div class="card"><div class="num">{br(pts["pv_ano"].min())}</div><div class="rot">kWh/kWp/ano até no ponto menos favorável</div></div>
  </div>
  <p class="lead" style="font-size:25px">Namibe, Cunene e Huíla passam de 1.750 kWh/kWp/ano em média, um nível alto para padrões internacionais.</p>
</div>""", f"Primeiro resultado: o país inteiro tem bom recurso solar. A média é de {br(R['pv_medio'])} kWh por kWp por ano, e o sul chega a {br(R['pv_max'])}. Mesmo o ponto menos favorável, no norte mais nublado, fica perto de 1.170. Ou seja, mini-redes solares são viáveis em praticamente todo o território."))

S.append(("08_vento", "principal", f"""
<img src="{IMG['d_fc']}" style="position:absolute;right:60px;top:110px;height:900px;filter:drop-shadow(0 0 50px rgba(140,200,255,.3))">
<div style="position:absolute;left:120px;top:150px;width:860px">
  <div class="kicker">Resultado 2 · Eólico</div>
  <h2>O vento é moderado,<br>mas <span class="vento">concentrado no sul</span>.</h2>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:50px">
    <div class="card"><div class="num vento">{br(R['vento_medio'], 2)}<small>m/s</small></div><div class="rot">vento médio a 100 m</div></div>
    <div class="card"><div class="num vento">{br(R['fc_max'] * 100, 1)}<small>%</small></div><div class="rot">fator de capacidade máximo (turbina genérica)</div></div>
  </div>
  <p class="lead" style="font-size:25px">Cuando Cubango, Cunene e o planalto do Moxico têm os melhores ventos. O litoral norte tem pouco vento, e lá o solar distribuído é a aposta.</p>
  <p class="lead" style="font-size:21px;color:#8FA6C4">Já corrigido: cisalhamento medido em cada ponto (α mediano {br(R['alfa_mediana'], 2)}) e densidade do ar pela altitude (média {br(R['rho_medio'], 2)} kg/m³ a ~{br(R['elev_media'])} m). Sem essa correção, o FC médio seria {br(R['fc_medio_nivel_mar'] * 100, 1)}% em vez de {br(R['fc_medio'] * 100, 1)}%.</p>
</div>""", f"Segundo resultado: o vento. Em média ele é moderado, {br(R['vento_medio'], 2)} metros por segundo a 100 metros, mas no sul e no planalto leste o fator de capacidade chega a {br(R['fc_max'] * 100, 1)}%. É ali que faz sentido pensar em eólica."))

Z = D["zonas"]
S.append(("09_zonas", "alt", f"""
<div class="kicker">Resultado 3 · Zonas de recurso (k-means) e complementaridade</div>
<h2 style="font-size:66px">No sul, <em>sol e vento se revezam</em> ao longo do ano.</h2>
<img src="{IMG['d_zonas']}" style="position:absolute;left:90px;top:340px;height:660px">
<div style="position:absolute;left:760px;top:340px;width:1040px">
  <img src="{IMG['d_sazon']}" style="width:100%">
  <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:14px">""" + "".join(
    f'<div class="card" style="padding:18px 22px;border-left:6px solid {CORES_ZONA[z["zona"] - 1]}"><div style="font-size:24px;font-weight:700;color:{CORES_ZONA[z["zona"] - 1]}">Zona {z["zona"]}</div>'
    f'<div style="font-size:19px;color:#C9D6E8;line-height:1.4;margin-top:4px">{br(z["pv_ano"])} kWh/kWp · FC {br(z["fc_eolico"] * 100, 1)}%<br>{z["provincias"]}</div></div>' for z in Z) + """
  </div></div>""", "O k-means separou três zonas. A zona 1, no sul, tem o melhor sol e o melhor vento. O gráfico mostra o mais interessante: no sul, o vento é mais forte no meio do ano, justamente quando a irradiação cai um pouco. Os recursos se complementam, o que é perfeito para usinas híbridas mais estáveis."))

top = P[:8]
mx = max(p["indice_hibrido"] for p in top)
S.append(("10_provincias", "escuro", f"""
<img src="{IMG['d_hib']}" style="position:absolute;right:60px;top:200px;height:720px;filter:drop-shadow(0 0 40px rgba(94,201,98,.25))">
<div style="width:1080px">
<div class="kicker">Resultado 4 · Ranking das províncias</div>
<h2 style="font-size:66px">Onde priorizar:<br><em>índice híbrido</em> sol + vento</h2>
<div style="margin-top:46px;display:flex;flex-direction:column;gap:13px">""" + "".join(
    f'<div style="display:flex;align-items:center;gap:18px"><div style="width:250px;font-size:25px;{"color:#fff;font-weight:700" if i < 3 else "color:#C9D6E8"}">{i + 1}. {p["provincia"]}</div>'
    f'<div style="flex:1;height:44px;background:rgba(255,255,255,.06);border-radius:10px;overflow:hidden"><div style="height:100%;width:{p["indice_hibrido"] / mx * 100:.1f}%;background:{"linear-gradient(90deg,#21918C,#5EC962,#FDE725)" if i < 3 else "linear-gradient(90deg,#2C4F80,#3E6AA3)"};border-radius:10px"></div></div>'
    f'<div style="width:90px;text-align:right;font-family:Space Grotesk;font-size:28px;font-weight:700;color:#fff">{br(p["indice_hibrido"], 1)}</div></div>'
    for i, p in enumerate(top)) + """</div>""" + f"""
<p class="lead" style="font-size:22px;margin-top:22px">Índice 0–100: 50% solar + 50% eólico, com bônus de complementaridade. <b style="color:#62D6A9">Robusto:</b> em 9 combinações de pesos (solar 30–70%, bônus 0–20), Cunene e Cuando Cubango ficam sempre no top 3 (Spearman ≥ {SP_MIN}).</p></div>""",
          "Juntando tudo num índice híbrido, o ranking aponta Cunene, Cuando Cubango e Huíla como prioridades. São províncias do sul, com rede elétrica limitada e expostas a secas. É exatamente onde a energia renovável teria mais impacto."))

linhas = "".join(f'<tr class="{"top" if k == "Gradient Boosting" else ""}"><td>{k.replace(" (média 3 anos)", "").replace(" (t-12)", "")}</td><td>{br(M["ghi"][k]["MAE"], 3)}</td><td>{br(M["ghi"][k]["R2_ponto"], 2)}</td><td>{br(M["vento100"][k]["MAE"], 3)}</td><td>{br(M["vento100"][k]["R2_ponto"], 2)}</td></tr>' for k in M["ghi"])
S.append(("11_ml", "principal", f"""
<div class="kicker">Resultado 5 · Previsão do mês seguinte (machine learning)</div>
<h2 style="font-size:60px">Ganho <em>real, porém modesto</em>, sobre o baseline forte</h2>
<div style="display:grid;grid-template-columns:830px 1fr;gap:36px;margin-top:44px">
  <div>
    <div class="card" style="padding:22px 26px"><table><tr><th>Teste 2023–2025</th><th>MAE sol</th><th>R² ponto* sol</th><th>MAE vento</th><th>R² ponto* vento</th></tr>{linhas}</table><div style="font-size:16px;color:#8FA6C4;margin-top:10px">*R² dentro de cada ponto (mediana de 415): só a habilidade temporal. R² geral: {br(M["ghi"]["Gradient Boosting"]["R2"], 2)} (sol) e {br(M["vento100"]["Gradient Boosting"]["R2"], 2)} (vento).</div></div>
    <div class="card" style="padding:22px 26px;margin-top:20px"><table style="font-size:22px"><tr><th>Hiperparâmetro (CV temporal)</th><th>Sol</th><th>Vento</th></tr>
      <tr><td>learning_rate</td><td>{br(H['ghi']['learning_rate'], 2)}</td><td>{br(H['vento100']['learning_rate'], 2)}</td></tr>
      <tr><td>max_depth · max_iter</td><td>{H['ghi']['max_depth']} · {H['ghi']['max_iter']}</td><td>{H['vento100']['max_depth']} · {H['vento100']['max_iter']}</td></tr>
      <tr><td>MAE validação (5 dobras)</td><td>{br(H['ghi']['mae_cv'], 3)}</td><td>{br(H['vento100']['mae_cv'], 3)}</td></tr></table></div>
  </div>
  <div style="align-self:start">
  <div style="background:#fff;border-radius:22px;padding:16px;box-shadow:0 20px 60px rgba(0,0,0,.35)"><img src="{IMG['prev']}" style="width:100%;display:block"></div>
    <div style="display:flex;gap:20px;margin-top:20px">
      <div class="card" style="flex:1;padding:20px 24px"><div class="num sol" style="font-size:58px">−{br(red_s)}%</div><div class="rot" style="font-size:20px">de erro no sol vs. climatologia</div></div>
      <div class="card" style="flex:1;padding:20px 24px"><div class="num vento" style="font-size:58px">−{br(red_v)}%</div><div class="rot" style="font-size:20px">de erro no vento vs. climatologia</div></div>
    </div>
  </div>

</div>""", f"Aqui sou honesto com os números. O baseline forte é a climatologia, a média dos três anos anteriores para o mesmo mês. Contra ela, o gradient boosting reduz o erro em {br(red_s)}% no sol e {br(red_v)}% no vento, no teste de 2023 a 2025 que o modelo nunca viu. Medido dentro de cada ponto, o R² passa de {br(M['ghi']['Climatologia (média 3 anos)']['R2_ponto'], 2)} para {br(M['ghi']['Gradient Boosting']['R2_ponto'], 2)} no sol e de {br(M['vento100']['Climatologia (média 3 anos)']['R2_ponto'], 2)} para {br(M['vento100']['Gradient Boosting']['R2_ponto'], 2)} no vento. O R² geral é maior, {br(M['ghi']['Gradient Boosting']['R2'], 2)} e {br(M['vento100']['Gradient Boosting']['R2'], 2)}, porque inclui as diferenças entre regiões. Conclusão: o ganho é real, mas a maior parte da previsibilidade vem da sazonalidade. Os hiperparâmetros foram escolhidos com validação cruzada temporal."))

S.append(("12_conclusao", "alt", f"""
<div style="width:1180px">
<div class="kicker">Conclusão</div>
<h2>O sul de Angola é um <em>polo renovável</em> esperando para ser ligado.</h2>
<div style="display:flex;flex-direction:column;gap:16px;margin-top:46px">""" + "".join(
    f'<div class="card" style="padding:20px 28px;display:flex;gap:22px;align-items:center"><div style="font-size:40px">{ic}</div><div style="font-size:25px;line-height:1.4;color:#E3EAF5">{t}</div></div>'
    for ic, t in [("☀️", "<b>Sol abundante em todo o país:</b> mini-redes solares viáveis até nas regiões mais nubladas."),
                  ("🌬️", "<b>Sol + vento complementares no sul:</b> Cunene, Cuando Cubango e Huíla são prioridade para usinas híbridas."),
                  ("🤖", f"<b>O ML reduz o erro em {br(red_s)}–{br(red_v)}%</b> frente à climatologia: um ganho real, mas modesto; a sazonalidade domina."),
                  ("🔭", "<b>Próximos passos:</b> cruzar com população e distância à rede (demanda); dados horários; validação com estações em solo.")]) + f"""</div></div>
<div style="position:absolute;right:120px;top:260px;width:460px;text-align:center">
  <div style="background:#fff;border-radius:26px;padding:24px;box-shadow:0 20px 60px rgba(0,0,0,.35)"><img src="{IMG['qr']}" style="width:100%;display:block"></div>
  <div style="font-size:24px;color:#62D6A9;font-weight:700;margin-top:22px;letter-spacing:1px">EXPLORE O MAPA INTERATIVO</div>
  <div style="font-size:19px;color:#AFC2DA;margin-top:8px">danielquiteque.github.io/<br>angola-potencial-solar-eolico</div>
</div>""", "Para concluir: o sol é abundante em todo o país; no sul, sol e vento se complementam, e Cunene, Cuando Cubango e Huíla são as prioridades, um resultado robusto à escolha de pesos; e o ML traz um ganho modesto, mas real. Limitações: resolução de meio grau, turbina genérica, e vento vindo de reanálise. O projeto mede o recurso, e não a demanda. SE PERGUNTAREM SOBRE DEMANDA OU REDE: é o próximo passo. A ideia é cruzar estes mapas com população (WorldPop) e com a rede de transmissão para priorizar mini-redes onde há gente sem acesso e muito recurso. SE PERGUNTAREM SOBRE SATÉLITE: a radiação vem do satélite CERES; vento e temperatura vêm da reanálise MERRA-2, que assimila observações de satélite num modelo. O QR code leva à página interativa. Vou mostrá-la rapidamente."))

S.append(("13_obrigado", "escuro", f"""
<img src="{IMG['d_hib']}" style="position:absolute;right:80px;top:120px;height:880px;opacity:.55;filter:blur(1px)">
<div style="position:absolute;left:120px;top:300px">
  <div class="kicker">Future Tech Leaders Brasil · Space Tech Bootcamp 2026</div>
  <h2 style="font-size:150px">Obrigado!</h2>
  <div style="font-family:Space Grotesk;font-size:64px;color:#8CC8FF;margin-top:10px">Thank you!</div>
  <div style="margin-top:60px;font-size:26px;color:#C9D6E8;line-height:1.6">Daniel Quiteque<br><span style="color:#62D6A9">github.com/danielquiteque/angola-potencial-solar-eolico</span></div>
</div>""", "Obrigado! Fico à disposição para perguntas."))

# ------------------------------------------------------------------ render
pngs = []
for nome, fundo, corpo, _ in S:
    h = BUILD / f"{nome}.html"
    h.write_text(slide(fundo, corpo), encoding="utf-8")
    png = BUILD / f"{nome}.png"
    png.unlink(missing_ok=True)
    r = subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--window-size=1920,1080", "--allow-file-access-from-files",
                        f"--user-data-dir={os.environ['TEMP']}\\edge-slides-{nome}", "--virtual-time-budget=6000",
                        f"--screenshot={png}", h.as_uri()], check=False, capture_output=True, timeout=120)
    for _ in range(120):  # o Edge pode gravar o arquivo de forma assíncrona
        if png.exists() and png.stat().st_size > 0:
            break
        time.sleep(0.5)
    else:
        print(r.stderr.decode(errors="ignore")[-800:])
    time.sleep(0.5)
    pngs.append(png)
    print("ok", nome, png.exists())

prs = Presentation()
prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
for png, (_, _, _, nota) in zip(pngs, S):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.shapes.add_picture(str(png), 0, 0, prs.slide_width, prs.slide_height)
    s.notes_slide.notes_text_frame.text = nota
destino = OUT / "Apresentacao_FTL_Angola_Solar_Eolico.pptx"
prs.save(destino)

# PDF: uma página por slide (imagens)
pdf_html = BUILD / "_deck.html"
pdf_html.write_text('<!doctype html><html><head><style>@page{size:1920px 1080px;margin:0}body{margin:0}img{display:block;width:1920px;height:1080px;page-break-after:always}</style></head><body>'
                    + "".join(f'<img src="{p.name}">' for p in pngs) + "</body></html>", encoding="utf-8")
subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--allow-file-access-from-files",
                f"--user-data-dir={os.environ['TEMP']}\\edge-slides-pdf", f"--print-to-pdf={OUT / 'Apresentacao_FTL_Angola_Solar_Eolico.pdf'}",
                pdf_html.as_uri()], check=False, capture_output=True, timeout=180)
print("salvo", destino)
