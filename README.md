# ☀️🌬️ Onde o sol e o vento podem eletrificar Angola?

**Potencial solar fotovoltaico e eólico de Angola com 35 anos de dados de satélite (NASA POWER), geoprocessamento e machine learning.**

Projeto final do **Future Tech Leaders Brasil – Space Tech Bootcamp 2026 (PNUD)** · Autor: **Daniel Quiteque**

🌐 **Página interativa:** https://danielquiteque.github.io/angola-potencial-solar-eolico/
📓 **Projeto guiado passo a passo:** [`notebooks/projeto_guiado.ipynb`](notebooks/projeto_guiado.ipynb)

---

## Objetivo
Mapear e comparar o potencial **solar** e **eólico** em todo o território angolano para apoiar decisões sobre usinas e mini-redes. O projeto:
1. constrói uma grade geoespacial de 0,5° (415 pontos) com séries mensais de 1991 a 2025;
2. converte variáveis climáticas em indicadores de energia: produtividade FV (kWh/kWp/ano) e fator de capacidade eólico;
3. agrupa o país em **zonas de recurso** (k-means) e ranqueia as 18 províncias;
4. **prevê** a irradiação e o vento do mês seguinte (Gradient Boosting com validação cruzada temporal);
5. publica tudo numa **página web interativa** (GitHub Pages).

**ODS:** 7 (energia limpa e acessível), 13 (ação climática) e 9 (indústria, inovação e infraestrutura).

## Principais resultados
| Indicador | Valor |
|---|---|
| Produtividade FV média / máxima | ~1 624 / 1 863 kWh/kWp/ano |
| Vento médio a 100 m | 4,85 m/s |
| Fator de capacidade eólico máximo (turbina genérica) | 23,4 % |
| Províncias com maior índice híbrido | Cunene, Cuando Cubango, Huíla |
| Previsão do mês seguinte (teste 2023–2025) | R² 0,72 (sol) e 0,83 (vento); MAE ~26 % menor que o baseline ingênuo sazonal |

## Estrutura
```
├── data/
│   ├── raw/angola_adm1.geojson        # fronteiras das províncias (geoBoundaries)
│   └── processed/                     # séries NASA POWER, indicadores por ponto, métricas, CV
├── src/
│   ├── 01_etl_nasa_power.py           # ETL: grade + download da API NASA POWER
│   ├── 02_analise.py                  # atributos, EDA, k-means, previsão (ML), figuras
│   ├── 03_pagina_web.py               # gera docs/index.html (GitHub Pages)
│   ├── 04_gera_notebook.py            # gera o notebook guiado
│   ├── 05_slides.py                   # slides cinematográficos (HTML → PNG → PPTX/PDF com notas)
│   └── pagina_template.html
├── notebooks/projeto_guiado.ipynb     # o projeto explicado passo a passo
├── figures/                           # mapas e gráficos (PNG)
├── docs/                              # site publicado no GitHub Pages
└── apresentacao/                      # slides (PPTX/PDF)
```

## Instalação
Requer **Python 3.10 ou superior**.
```bash
git clone https://github.com/danielquiteque/angola-potencial-solar-eolico.git
cd angola-potencial-solar-eolico
python -m venv .venv && source .venv/bin/activate   # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Como executar e reproduzir
```bash
python src/01_etl_nasa_power.py   # ~2 min: baixa 415 pontos × 420 meses (sem chave de API)
python src/02_analise.py          # ~4 min: atributos, k-means, validação cruzada e teste
python src/03_pagina_web.py       # gera docs/index.html
```
Para ver a página localmente, abra `docs/index.html` no navegador. Para seguir o raciocínio passo a passo, abra o notebook:
```bash
jupyter notebook notebooks/projeto_guiado.ipynb
```
A reprodutibilidade é garantida pela semente fixa (`random_state=42`) e pelos dados brutos versionados em `data/processed/power_mensal.csv`.

## Metodologia (resumo)
- **Dados:** NASA POWER, comunidade *Renewable Energy*: `ALLSKY_SFC_SW_DWN`, `CLRSKY_SFC_SW_DWN`, `WS10M`, `WS50M`, `T2M`, mensal, 1991–2025. Fronteiras ADM1 do geoBoundaries.
- **Engenharia de atributos:**
  - PR = 0,86 · [1 − 0,004 · (T_célula − 25)], com T_célula ≈ T_ar + 0,03 · Ḡ;
  - vento a 100 m = v₅₀ · 2^0,14;
  - fator de capacidade = ∫ P(v) f_Rayleigh(v) dv, com curva genérica (3 / 12 / 25 m/s);
  - complementaridade = correlação entre os ciclos anuais de sol e vento.
- **Não supervisionado:** k-means em 7 atributos padronizados, com k escolhido pelo coeficiente de silhouette.
- **Supervisionado:** `HistGradientBoostingRegressor` global com defasagens (1, 2, 3, 12, 24 e 36 meses), climatologia, sazonalidade e coordenadas.
  - Busca em grade de 8 combinações com validação cruzada temporal (janela expansível, 5 dobras de 24 meses).
  - Teste fora da amostra em 2023–2025, comparado com os baselines ingênuo sazonal e climatologia.
  - Métricas: MAE, RMSE, R² e MAPE.

| Hiperparâmetro | Valores testados |
|---|---|
| `learning_rate` | 0,03 · 0,1 |
| `max_depth` | 4 · 8 |
| `max_iter` | 300 · 600 |
| `min_samples_leaf` | 40 |

## Limitações
- A resolução de ~0,5° não capta efeitos locais de relevo e de litoral.
- O fator de capacidade usa densidade do ar ao nível do mar e uma curva de turbina genérica. Os valores servem para **comparar regiões**, e não substituem um estudo de viabilidade.
- As fronteiras são de 18 províncias, anteriores à reforma administrativa de 2024.

## Referências
1. NASA Langley Research Center. *POWER – Prediction Of Worldwide Energy Resources*. https://power.larc.nasa.gov
2. Gelaro, R. et al. (2017). The Modern-Era Retrospective Analysis for Research and Applications, Version 2 (MERRA-2). *Journal of Climate*, 30(14), 5419–5454.
3. Sparks, A. H. (2018). nasapower: A NASA POWER Global Meteorology, Surface Solar Energy and Climatology Data Client for R. *Journal of Open Source Software*, 3(30), 1035.
4. Jurasz, J. et al. (2020). A review on the complementarity of renewable energy sources. *Solar Energy*, 195, 703–724.
5. Justus, C. G. et al. (1978). Methods for estimating wind speed frequency distributions. *Journal of Applied Meteorology*, 17(3), 350–353.
6. Ministério da Energia e Águas de Angola (2015). *Atlas e Estratégia Nacional para as Novas Energias Renováveis*.
7. Pedregosa, F. et al. (2011). Scikit-learn: Machine Learning in Python. *JMLR*, 12, 2825–2830.
8. Runfola, D. et al. (2020). geoBoundaries: A global database of political administrative boundaries. *PLoS ONE*, 15(4), e0231866.

## Licença
Código sob licença MIT. Os dados da NASA POWER e do geoBoundaries são públicos e seguem as licenças das respectivas fontes.
