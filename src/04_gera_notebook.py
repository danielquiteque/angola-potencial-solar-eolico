"""Monta notebooks/projeto_guiado.ipynb a partir dos scripts, com explicações passo a passo."""
import re
from pathlib import Path

import nbformat as nbf

RAIZ = Path(__file__).resolve().parents[1]
src = (RAIZ / "src" / "02_analise.py").read_text(encoding="utf-8")
etl = (RAIZ / "src" / "01_etl_nasa_power.py").read_text(encoding="utf-8")

# separa o script nos blocos marcados com "# ------- título"
partes = re.split(r"\n# -{10,} (.+)\n", src)
cabecalho, blocos = partes[0], dict(zip(partes[1::2], partes[2::2]))
cabecalho = cabecalho.split('"""', 2)[2].replace('matplotlib.use("Agg")\n', "")
cabecalho = cabecalho.replace('RAIZ = Path(__file__).resolve().parents[1]', 'RAIZ = Path.cwd()  # a célula de preparação já deixou o notebook na raiz do projeto')

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
nb = nbf.v4.new_notebook()
c = nb.cells

c.append(md("""# ☀️🌬️ Onde o sol e o vento podem eletrificar Angola?
**Projeto guiado: Future Tech Leaders Brasil, Space Tech Bootcamp 2026 (PNUD)** · Autor: Daniel Quiteque

Este notebook percorre o projeto **passo a passo**. Cada etapa começa com uma explicação do *porquê* e depois mostra o código e o resultado.

| Passo | O que fazemos | Técnica |
|---|---|---|
| 0 | Contexto e pergunta de pesquisa | — |
| 1 | Baixar dados de satélite/reanálise (NASA POWER) para uma grade sobre Angola | ETL, API REST, geoprocessamento |
| 2 | Carregar e checar a qualidade dos dados | EDA |
| 3 | Transformar clima em **energia**: produtividade solar e fator de capacidade eólico | Engenharia de atributos |
| 4 | Resumir 35 anos por ponto: médias, sazonalidade, tendência e complementaridade | Séries temporais |
| 5 | Agrupar o território em **zonas de recurso** | ML não supervisionado (k-means) |
| 6 | **Prever** o mês seguinte de sol e vento | ML supervisionado + validação cruzada temporal |
| 7 | Mapas e gráficos | Cartografia |
| 8 | Exportar para a página web (GitHub Pages) | Deploy |
"""))

c.append(md("""## Preparação do ambiente (rode esta célula primeiro)
Funciona **no Google Colab, no Jupyter local ou no VS Code**:
- se os dados já estiverem na pasta (repositório clonado), não faz nada;
- se você abriu o notebook sozinho (por exemplo, no **Colab**, que começa na pasta vazia `/content`), ela **clona o repositório do GitHub**, que já traz os dados processados, e entra na pasta do projeto;
- instala o `geopandas` se ele não estiver disponível.

[![Abrir no Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/danielquiteque/angola-potencial-solar-eolico/blob/main/notebooks/projeto_guiado.ipynb)
"""))
c.append(code("""import os, subprocess, sys
from pathlib import Path

REPO = "https://github.com/danielquiteque/angola-potencial-solar-eolico.git"
ARQ = Path("data/processed/power_mensal.csv")

if ARQ.exists():
    pass                                   # já está na raiz do projeto
elif (Path("..") / ARQ).exists():
    os.chdir("..")                         # notebook aberto de dentro de notebooks/
else:
    if not Path("angola-potencial-solar-eolico").exists():
        subprocess.run(["git", "clone", "-q", "--depth", "1", REPO], check=True)
    os.chdir("angola-potencial-solar-eolico")

try:
    import geopandas  # noqa: F401
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "geopandas"], check=True)

print("Pasta do projeto:", Path.cwd())
print("Dados encontrados:", ARQ.exists())"""))

c.append(md("""## Passo 0 · Contexto
- Angola gera a maior parte da eletricidade em **hidrelétricas no norte** (rio Kwanza), e só cerca de **48% da população tem acesso à eletricidade** (Banco Mundial, WDI 2022).
- O sul e o leste são extensos, pouco servidos pela rede e expostos a secas, que também reduzem a geração hidrelétrica.
- **Pergunta:** *onde estão os melhores recursos solar e eólico do país, como eles variam ao longo do ano e dá para antecipar o próximo mês?*
- **ODS:** 7 (energia limpa e acessível), 13 (ação climática) e 9 (inovação e infraestrutura).
"""))

c.append(md("""## Passo 1 · Coleta dos dados (ETL)
**Fonte:** API **NASA POWER** (*Prediction Of Worldwide Energy Resources*), que combina satélite (CERES/GEWEX para radiação) e reanálise MERRA-2 (vento e temperatura). Atenção: a reanálise é um modelo que assimila observações, e não uma medição direta por satélite. É gratuita e não exige cadastro.

**Dado geoespacial:** criamos uma **grade regular de 0,5°** (cerca de 55 km), mantemos só os pontos dentro do contorno de Angola (geoBoundaries) e associamos cada ponto à sua **província** por *spatial join*.

**Variáveis mensais (1991–2025):**

| Código NASA | Nome no projeto | Unidade |
|---|---|---|
| `ALLSKY_SFC_SW_DWN` | `ghi` irradiação global horizontal | kWh/m²/dia |
| `CLRSKY_SFC_SW_DWN` | `ghi_ceu_limpo` irradiação sem nuvens | kWh/m²/dia |
| `WS50M`, `WS10M` | `vento50`, `vento10` | m/s |
| `T2M` | `temp` temperatura a 2 m | °C |

O download de 415 pontos leva de 1 a 3 minutos (6 requisições em paralelo). Os dados já estão em `data/processed/`. Para baixar de novo, mude `BAIXAR = True`.
"""))
c.append(code("BAIXAR = False\nif BAIXAR:\n    %run src/01_etl_nasa_power.py"))
c.append(md("<details><summary><b>Ver o código completo do ETL</b> (<code>src/01_etl_nasa_power.py</code>)</summary>\n\n```python\n" + etl + "\n```\n</details>"))

c.append(md("""## Passo 2 · Carregar e checar os dados
Carregamos o arquivo longo (uma linha por **ponto × mês**) e as fronteiras das províncias. Conferimos o tamanho e se há valores faltantes (a NASA usa `-999` para faltante, que viram `NaN` no ETL). Se aparecer alguma lacuna, ela é preenchida por interpolação dentro da série de cada ponto.
"""))
c.append(code("%matplotlib inline\n" + cabecalho.strip()))
c.append(code("df.head()"))
c.append(code('print("Pontos por província:")\ndf.groupby("provincia")["id"].nunique().sort_values(ascending=False)'))

c.append(md("""## Passo 3 · De clima para energia (engenharia de atributos)
Irradiação e vento sozinhos não dizem quanta energia sai de um painel ou de uma turbina. Por isso criamos atributos com significado físico.

**Solar fotovoltaico**
- Temperatura da célula: $T_{cel} \\approx T_{ar} + 0{,}03 \\cdot \\bar G$ (com $\\bar G \\approx 550$ W/m² no período diurno).
- *Performance ratio*: $PR = 0{,}86\\,[1 - 0{,}004\\,(T_{cel}-25)]$. O fator 0,86 representa as perdas do sistema, e 0,4 %/°C é a perda térmica do silício.
- Produtividade: $Y = GHI \\cdot PR$ (kWh/kWp/dia), multiplicada por 365 para chegar ao valor anual.
- Índice de claridade = GHI / GHI de céu limpo, uma medida de nebulosidade.

**Eólico**
- **Cisalhamento medido em cada ponto:** com o vento a 10 m e a 50 m, calculamos $\\alpha = \\ln(v_{50}/v_{10})/\\ln 5$ e extrapolamos $v_{100} = v_{50}\\,(100/50)^{\\alpha}$. Isso evita usar um valor fixo (0,14).
- **Densidade do ar:** o planalto angolano fica a cerca de 1 000 m, onde o ar é mais leve. Calculamos $\\rho = p(z)/(R\\,T)$ com a altitude do pixel e a temperatura local, e usamos a velocidade equivalente $v\\,(\\rho/1{,}225)^{1/3}$ na curva de potência (norma IEC 61400-12-1).
- A velocidade varia dentro do mês. Supomos uma **distribuição de Rayleigh** (Weibull com k = 2), que é o padrão quando só se tem a média (Justus et al., 1978).
- **Fator de capacidade** = $\\int P(v)\\,f(v)\\,dv$, com uma curva de turbina genérica: partida em 3 m/s, potência nominal a 12 m/s, corte em 25 m/s.
"""))
c.append(code(blocos["engenharia de atributos"].strip()))
c.append(code('df[["data", "provincia", "ghi", "temp", "pr", "pv_kwh_kwp_dia", "vento50", "vento100", "fc_eolico"]].sample(5, random_state=1)'))

c.append(md("""## Passo 4 · Resumo por ponto (séries temporais)
Para cada um dos 415 pontos condensamos 420 meses em indicadores:
- **médias de longo prazo** (produtividade FV anual, vento a 100 m, fator de capacidade);
- **amplitude sazonal** relativa: quanto o recurso oscila entre o melhor e o pior mês;
- **complementaridade**: correlação entre o ciclo anual do sol e o do vento. Quando é negativa, um recurso cobre o outro, o que é ideal para usinas híbridas (Jurasz et al., 2020);
- **tendência linear por década**, a partir das médias anuais.
"""))
c.append(code(blocos["climatologia por ponto"].strip()))
c.append(code('pts.describe().T[["mean", "min", "max"]].round(3)'))

c.append(md("""## Passo 5 · Zonas de recurso com k-means (ML não supervisionado)
Queremos dividir o país em regiões com **perfis energéticos parecidos**, sem rótulos prévios.
1. Usamos 7 atributos por ponto, **padronizados** (média 0, desvio 1) para que nenhuma unidade domine.
2. Testamos k de 2 a 8 e escolhemos pelo **coeficiente de silhouette**, que mede o quanto os pontos estão mais próximos do próprio grupo do que dos outros. Impomos k ≥ 3 para ter interpretação regional.
3. Renumeramos as zonas da maior para a menor produtividade solar.

Também calculamos um **índice híbrido (0–100)**: 50 % solar + 50 % eólico, normalizados, com bônus de até 10 pontos quando há complementaridade.
"""))
c.append(code(blocos["ML 1: zonas de recurso (k-means)"].strip()))
c.append(code("resumo_zonas"))
c.append(md("### Análise de sensibilidade do índice híbrido\nO ranking das províncias muda se mudarmos os pesos? Testamos 9 combinações (peso solar de 30 %, 50 % e 70 %; bônus de 0, 10 e 20) e comparamos com o ranking base pela correlação de Spearman."))
c.append(code("sensib"))

c.append(md("""## Passo 6 · Previsão do mês seguinte (ML supervisionado)
**Objetivo:** prever a irradiação e o vento do **próximo mês** em qualquer ponto. Isso ajuda no despacho de energia e na operação de mini-redes.

- **Modelo global**, um só para todos os pontos: `HistGradientBoostingRegressor` (scikit-learn).
- **Atributos sem vazamento de informação:** valores defasados (t-1, t-2, t-3, t-12, t-24, t-36), climatologia dos 3 anos anteriores, anomalia recente, a outra variável e a temperatura do mês anterior, mês codificado em seno e cosseno, latitude e longitude.
- **Divisão temporal:** treino de 1994 a 2022 e **teste de 2023 a 2025**, que o modelo nunca vê.
- **Validação cruzada temporal:** 5 dobras de janela expansível, cada uma validando 24 meses à frente.
- **Busca em grade de hiperparâmetros:** 8 combinações; vence a de menor MAE médio na validação cruzada.
- **Baselines para comparação:** *ingênuo sazonal* (mesmo mês do ano anterior) e *climatologia* (média dos 3 anos anteriores).
- **Métricas:** MAE, RMSE, R² e MAPE, além do **R² dentro de cada ponto** (mediana dos 415 pontos). O R² com todos os pontos juntos fica inflado pelas diferenças entre regiões; o R² por ponto mede só a habilidade temporal.
- **Baseline honesto:** comparamos principalmente com a climatologia, que é o baseline forte.

> Este passo leva de 3 a 4 minutos, porque são 2 alvos × 8 combinações × 5 dobras de treino.
"""))
c.append(code(blocos["ML 2: previsão mensal (1 mês à frente)"].strip()))
c.append(md("### Tabela de hiperparâmetros (validação cruzada)"))
c.append(code('cv_tab.sort_values(["alvo", "mae_cv"])'))
c.append(md("### Desempenho no teste (2023–2025)"))
c.append(code("met_tab"))

c.append(md("""## Passo 7 · Mapas e gráficos (cartografia)
Geramos os mapas de cada indicador sobre os limites das províncias, a sazonalidade por zona, a série anual nacional e o gráfico de previsão com a importância das variáveis. Tudo fica salvo em `figures/`.
"""))
c.append(code(blocos["figuras"].strip()))
c.append(code('from IPython.display import Image, display\nfor f in ["mapa_pv.png", "mapa_fc_eolico.png", "mapa_zonas.png", "mapa_indice_hibrido.png", "mapa_complementaridade.png", "sazonalidade_zonas.png", "serie_anual.png", "previsao_importancia.png"]:\n    display(Image(filename=str(FIG / f), width=640))'))

c.append(md("""## Passo 8 · Exportar para a página web
Salvamos um JSON com os indicadores de cada ponto, as zonas, as métricas e o ranking das províncias. O script `src/03_pagina_web.py` coloca esses dados dentro de `docs/index.html`, que o **GitHub Pages** publica: um mapa interativo (Leaflet) e gráficos (Chart.js).
"""))
c.append(code(blocos["dados para a página web"].strip()))
c.append(code("%run src/03_pagina_web.py"))

c.append(md("""## Conclusões
1. **O sul é o grande polo renovável de Angola.** Cunene, Cuando Cubango, Huíla e Namibe somam a maior produtividade fotovoltaica (cerca de 1 750 a 1 860 kWh/kWp/ano) com os melhores ventos do país.
2. **O recurso solar é abundante e estável em todo o território**, inclusive onde a rede não chega. Isso favorece mini-redes solares.
3. **O vento é moderado** (fator de capacidade médio de 13,5 % e máximo de cerca de 25 % com uma turbina genérica, já corrigido pela densidade do ar) e fica concentrado no sul e no planalto leste. Os candidatos para eólica ou usinas híbridas estão aí.
4. **O ML tem ganho real, porém modesto:** reduz o erro em cerca de 8 % (sol) e 10 % (vento) frente à climatologia. A variável mais importante é a própria climatologia recente, ou seja, a sazonalidade domina.
5. **O ranking é robusto:** Cunene e Cuando Cubango ficam no top 3 em todas as combinações de pesos testadas.

**Limitações:** resolução de 0,5°, curva de turbina genérica, médias mensais e vento de reanálise. O projeto mede o recurso, não a demanda. Os números servem para **comparar regiões**, e não substituem medições locais.

**Próximos passos:** incluir distância à rede elétrica e densidade populacional para priorizar mini-redes; dados horários; validação com estações em solo.
"""))

nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
saida = RAIZ / "notebooks" / "projeto_guiado.ipynb"
saida.parent.mkdir(exist_ok=True)
nbf.write(nb, saida)
print("ok", saida, len(nb.cells), "células")
