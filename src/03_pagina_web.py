"""Gera a página estática docs/index.html (GitHub Pages) a partir do template e dos resultados."""
import json
import shutil
from pathlib import Path

import geopandas as gpd

RAIZ = Path(__file__).resolve().parents[1]
DOCS = RAIZ / "docs"
(DOCS / "figures").mkdir(parents=True, exist_ok=True)

painel = (DOCS / "data" / "painel.json").read_text(encoding="utf-8")
prov = gpd.read_file(RAIZ / "data" / "raw" / "angola_adm1.geojson")[["shapeName", "geometry"]]
prov["geometry"] = prov.geometry.simplify(0.01, preserve_topology=True)
prov_json = prov.to_json(drop_id=True)

html = (RAIZ / "src" / "pagina_template.html").read_text(encoding="utf-8")
html = html.replace("__PAINEL__", painel).replace("__PROVINCIAS__", prov_json)
(DOCS / "index.html").write_text(html, encoding="utf-8")
for f in (RAIZ / "figures").glob("*.png"):
    shutil.copy(f, DOCS / "figures" / f.name)
(DOCS / ".nojekyll").write_text("")
print(f"docs/index.html: {len(html) / 1024:.0f} KB")
