"""ETL: baixa séries mensais da NASA POWER para uma grade de pontos sobre Angola.

Saída: data/processed/power_mensal.csv (formato longo: ponto x mês)
       data/processed/grade_pontos.csv (pontos com a província)
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from shapely.geometry import Point

RAIZ = Path(__file__).resolve().parents[1]
RAW, PROC = RAIZ / "data" / "raw", RAIZ / "data" / "processed"
PROC.mkdir(parents=True, exist_ok=True)

PARAMS = ["ALLSKY_SFC_SW_DWN", "CLRSKY_SFC_SW_DWN", "WS50M", "WS10M", "T2M"]
INICIO, FIM = 1991, 2025
PASSO = 0.5  # graus
URL = "https://power.larc.nasa.gov/api/temporal/monthly/point"

# 1) Fronteiras das 18 províncias (geoBoundaries ADM1)
prov = gpd.read_file(RAW / "angola_adm1.geojson")[["shapeName", "geometry"]].rename(columns={"shapeName": "provincia"})
pais = prov.dissolve().geometry.iloc[0]

# 2) Grade regular de pontos dentro de Angola
xmin, ymin, xmax, ymax = pais.bounds
lons = np.arange(np.floor(xmin), xmax + PASSO, PASSO)
lats = np.arange(np.floor(ymin), ymax + PASSO, PASSO)
pts = [Point(x, y) for x in lons for y in lats]
grade = gpd.GeoDataFrame(geometry=[p for p in pts if pais.contains(p)], crs=prov.crs)
grade["lon"], grade["lat"] = grade.geometry.x.round(3), grade.geometry.y.round(3)
grade = gpd.sjoin(grade, prov, how="left", predicate="within").drop(columns="index_right")
grade["id"] = range(len(grade))
grade[["id", "lon", "lat", "provincia"]].to_csv(PROC / "grade_pontos.csv", index=False)
print(f"{len(grade)} pontos na grade de {PASSO}°")


def baixa(row):
    q = dict(parameters=",".join(PARAMS), community="RE", longitude=row.lon, latitude=row.lat,
             start=INICIO, end=FIM, format="JSON")
    for tentativa in range(4):
        try:
            r = requests.get(URL, params=q, timeout=90)
            r.raise_for_status()
            js = r.json()
            p = js["properties"]["parameter"]
            df = pd.DataFrame(p)
            df.index.name = "yyyymm"
            df = df.reset_index()
            df = df[df["yyyymm"].str[-2:] != "13"]  # remove o "mês 13" (média anual)
            df.insert(0, "id", row.id)
            df["elevacao"] = js["geometry"]["coordinates"][2]  # altitude do pixel (m), usada na densidade do ar
            return df
        except Exception as e:  # noqa: BLE001
            time.sleep(2 + 3 * tentativa)
            erro = e
    print("falhou", row.id, erro)
    return None


partes = []
with ThreadPoolExecutor(max_workers=6) as ex:
    futs = [ex.submit(baixa, r) for r in grade.itertuples()]
    for i, f in enumerate(as_completed(futs), 1):
        d = f.result()
        if d is not None:
            partes.append(d)
        if i % 50 == 0:
            print(f"  {i}/{len(futs)}")

dados = pd.concat(partes, ignore_index=True)
dados["data"] = pd.to_datetime(dados["yyyymm"], format="%Y%m")
dados = dados.drop(columns="yyyymm").replace(-999, np.nan)
dados = dados.rename(columns={"ALLSKY_SFC_SW_DWN": "ghi", "CLRSKY_SFC_SW_DWN": "ghi_ceu_limpo", "WS10M": "vento10", "WS50M": "vento50", "T2M": "temp"})
dados = dados.merge(grade[["id", "lon", "lat", "provincia"]], on="id")
elev = dados.groupby("id")["elevacao"].first()
dados = dados.drop(columns="elevacao")
grade.assign(elevacao=grade["id"].map(elev).round(0))[["id", "lon", "lat", "provincia", "elevacao"]].to_csv(PROC / "grade_pontos.csv", index=False)
dados.to_csv(PROC / "power_mensal.csv", index=False)
print(dados.shape, dados["data"].min(), dados["data"].max())
print(dados.isna().mean().round(4))
