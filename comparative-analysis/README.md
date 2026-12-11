# Rezultate si teste statistice comparative - SportsMate

Componenta prelucreaza rezultatele benchmark-urilor celor patru implementari SportsMate (`monolith`, `monolith-design-patterns`, `microservices`, `microservices-design-patterns`), aplica testele statistice comparative si genereaza automat tabele, grafice si interpretari. Nu ruleaza benchmark-uri si nu contine masuratori: rezultatele apar numai dupa ce datele reale sunt puse in `data/`.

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

## Utilizare

```bash
cd comparative-analysis
pip install -r requirements.txt
```

1. Se completeaza `data/runs.csv` (un rand pe rulare) sau `data/requests.csv` (un rand pe cerere), conform `DATA_FORMAT.md`.
2. Se ruleaza analiza, fie interactiv:

   ```bash
   jupyter notebook analysis.ipynb
   ```

   fie automat:

   ```bash
   python run_analysis.py --data data --out results
   python run_analysis.py --data data --out results --warmup 30 --focus-concurrency 100
   ```

3. Rezultatele se gasesc in `results/report.md` (interpretari), `results/tables/` si `results/figures/`.

## Ce face analiza

| Pas | Metoda |
|---|---|
| Validarea datelor | schema, valori, design complet, numar minim de rulari |
| Statistici descriptive | mediana cu II 95% bootstrap, IQR, medie, abatere standard, coeficient de variatie |
| Verificarea ipotezelor | Shapiro-Wilk, Brown-Forsythe |
| Test omnibus | Kruskal-Wallis, ε² |
| Efectul arhitecturii, al design patterns si interactiunea | ART ANOVA 2x2 (principal), ANOVA pe logaritm (sensibilitate), η² partial |
| Comparatii planificate | Mann-Whitney U, corectie Holm, δ lui Cliff, schimbarea procentuala a medianei cu II 95% |
| Impact global | media geometrica a rapoartelor pe toate scenariile, numarul de efecte semnificative |

Justificarea fiecarei alegeri se afla in `METHODOLOGY.md`.

## Verificare

```bash
python -m pytest
```

Testele verifica formulele (Holm, δ lui Cliff, ANOVA), controlul erorii de tip I sub ipoteza nula, capacitatea ART ANOVA de a separa efectele, validarea datelor, generarea raportului si rularea completa a notebook-ului. Datele din `tests/synthetic.py` sunt sintetice si servesc exclusiv testarii codului.

Implementarile originale ale aplicatiei nu sunt modificate; componenta depinde doar de fisierele de date.
