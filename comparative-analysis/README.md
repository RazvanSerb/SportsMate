# Rezultate si teste statistice comparative - SportsMate

## Structura

```
comparative-analysis/
├── analysis.ipynb          # notebook-ul de analiza, pas cu pas
├── run_analysis.py         # aceeasi analiza din linia de comanda
├── METHODOLOGY.md          # designul experimental, testele alese si justificarea lor
├── DATA_FORMAT.md          # formatul fisierelor de date si scenariile recomandate
├── requirements.txt
├── data/                   # aici se pun runs.csv / requests.csv / resources.csv
│   └── *_template.csv      # antetele corecte ale fisierelor
├── sportsmate_stats/
│   ├── config.py           # variante, metrici, comparatii, α, bootstrap
│   ├── data.py             # incarcare, validare, agregarea cererilor pe rulari
│   ├── stats.py            # statistici descriptive si teste statistice
│   ├── plots.py            # grafice
│   └── report.py           # interpretari automate si raportul Markdown
├── tests/                  # teste automate (pe date sintetice)
└── results/                # generat: report.md, tables/*.csv, figures/*.png
```

## Verificare

```bash
python -m pytest
```

Testele verifica formulele (Holm, δ lui Cliff, ANOVA), controlul erorii de tip I sub ipoteza nula, capacitatea ART ANOVA de a separa efectele, validarea datelor, generarea raportului si rularea completa a notebook-ului. Datele din `tests/synthetic.py` sunt sintetice si servesc exclusiv testarii codului.