# Metodologia analizei statistice comparative

Acest document descrie cum sunt prelucrate rezultatele benchmark-urilor SportsMate, ce teste statistice se aplica si de ce au fost alese. Colectarea masuratorilor (rularea benchmark-urilor) nu face parte din aceasta componenta; aici sunt definite doar cerintele pe care datele trebuie sa le indeplineasca pentru ca analiza sa fie valida.

## 1. Intrebari de cercetare

- **I1 - Arhitectura.** Difera performanta (latenta, debit, rata de erori, consum de resurse) intre implementarea monolitica si cea cu microservicii?
- **I2 - Design patterns.** Modifica introducerea design patterns performanta aplicatiei?
- **I3 - Interactiunea.** Este efectul design patterns acelasi in monolit si in microservicii?

## 2. Obiectul comparatiei

Analiza codului din cele cinci arhive arata patru implementari experimentale; `SportsMate-main` este versiunea initiala a arhitecturii cu microservicii (difera de `SportsMate-microservices` doar prin corecturi si ajustari functionale), deci nu constituie o varianta separata.

| Varianta | Arhitectura | Design patterns | Fisiere Python backend* | Linii de cod backend* | Teste unitare* |
|---|---|---|---|---|---|
| `monolith` | un proces Flask; modulele `auth`, `event`, `trust`, `social` apeleaza direct functiile din `data/` | - | 12 | 2148 | 83 |
| `monolith-design-patterns` | idem | Repository, State, Strategy, Chain of Responsibility, Circuit Breaker | 18 | 2615 | 114 |
| `microservices` | 5 servicii Flask (`io`, `auth`, `event`, `trust`, `social`) care comunica sincron prin HTTP; numai `io-service` acceseaza PostgreSQL | - | 13 | 2612 | 73 |
| `microservices-design-patterns` | idem | aceleasi cinci patterns, in `event-service` si `trust-service` | 19 | 3089 | 104 |

\* Numarate din arhive, fara directoarele `tests/` (pentru fisiere si linii) si fara frontend.

Elemente comune tuturor variantelor, care fac comparatia echitabila: aceeasi interfata publica prin Kong 3.9 (rutele `/api/auth`, `/api/events`, `/api/trust-scores`, `/api/friendships`, `/api/messages`, `/api/users`), aceeasi schema PostgreSQL 15, aceeasi imagine de baza `python:3.12-slim`, acelasi server (`python app.py`, serverul de dezvoltare Flask) si aceeasi logica de business.

Design patterns introduse (identice ca intentie in ambele arhitecturi):

| Pattern | Fisier (monolit / microservicii) | Rol |
|---|---|---|
| Repository | `event_repository.py`, `trust_repository.py` / `repository.py` | acces la date printr-o interfata abstracta |
| State | `states.py` | tranzitiile de stare ale evenimentelor si participantilor |
| Strategy | `scoring.py` | algoritmul de calcul al Trust Score (`weighted`, `attendance_only`) |
| Chain of Responsibility | `join_validators.py` | validarea inscrierii la un eveniment |
| Circuit Breaker | `circuit_breaker.py` | protejarea apelului catre serviciul de incredere |

Diferenta de comunicare este principalul mecanism prin care arhitectura poate influenta performanta. De exemplu, inscrierea la un eveniment public (`POST /api/events/{id}/join`) genereaza in microservicii cinci cereri HTTP interne (event -> io: evenimentul, event -> io: evenimentele utilizatorului, event -> trust -> io: scorul, event -> io: adaugarea participantului), in timp ce in monolit aceleasi operatii sunt apeluri de functii in acelasi proces. Aceasta este o observatie din citirea codului si motiveaza alegerea scenariilor; efectul real se stabileste numai din masuratori.

## 3. Designul experimental

| Element | Definitie |
|---|---|
| Factorul A - arhitectura | monolit, microservicii |
| Factorul B - design patterns | fara, cu |
| Blocuri | combinatiile scenariu x nivel de incarcare (utilizatori concurenti), analizate separat |
| Unitatea experimentala | **rularea**: o executie completa si independenta a unui scenariu pe o varianta |
| Variabile dependente | latenta p50, p95, p99 (ms), debitul (cereri reusite/s), rata de erori, CPU (%), memorie (MB) |
| Variabila principala | latenta p95 (configurabila prin `PRIMARY_METRIC`) |
| Nivel de semnificatie | alpha = 0,05, teste bilaterale |

**De ce rularea si nu cererea este unitatea experimentala.** Cererile din aceeasi rulare nu sunt independente: impart starea bazei de date, cozile de conexiuni, cache-urile si zgomotul masinii gazda din acel interval. Tratarea a zeci de mii de cereri ca observatii independente ar produce valori p artificial de mici (pseudo-replicare). Variabilitatea relevanta pentru generalizare este cea dintre rulari (Georges et al., 2007; Kalibera si Jones, 2013), de aceea fiecare rulare este redusa la indicatori (percentile, debit, rata de erori), iar testele compara distributiile acestor indicatori intre variante.

**Cerinte pentru date** (verificate automat de `validate_design`):

- toate cele patru variante pentru fiecare scenariu si nivel de incarcare (altfel comparatiile lipsa sunt omise, iar analiza factoriala nu se poate face);
- minimum 10 rulari per varianta si combinatie; tabelul de mai jos arata de ce un numar mic de rulari nu poate produce rezultate semnificative, indiferent de marimea diferentei;
- rulari independente: repornirea stack-ului sau readucerea bazei de date la aceeasi stare, incalzire exclusa din masurare, ordinea rularilor intercalata sau aleatoare intre variante, pentru ca deriva sistemului gazda sa nu se confunde cu efectul variantei.

Valoarea p minima posibila a testului Mann-Whitney exact (bilateral, grupuri egale de n rulari) si dupa corectia Holm pentru patru comparatii:

| n rulari per varianta | 3 | 4 | 5 | 6 | 8 | 10 |
|---|---|---|---|---|---|---|
| p minim | 0,100 | 0,029 | 0,0079 | 0,0022 | 0,00016 | 0,000011 |
| p minim Holm (x4) | 0,400 | 0,114 | 0,032 | 0,0087 | 0,00062 | 0,000043 |

Cu 3 sau 4 rulari nicio diferenta nu poate fi declarata semnificativa; cu 5 rulari este posibil doar la limita. Pragul de 10 rulari lasa o marja rezonabila si pentru cazurile in care distributiile se suprapun partial.

## 4. Ipoteze statistice

Pentru fiecare combinatie scenariu x incarcare x metrica:

- **Comparatiile planificate** (Mann-Whitney): H₀ - distributiile metricii in varianta A si in varianta B sunt identice; H₁ - una dintre variante tinde sa aiba valori mai mari (P(X_B > X_A) ≠ P(X_A > X_B)).
- **Analiza factoriala**: H₀ separate pentru efectul principal al arhitecturii, efectul principal al design patterns si interactiunea lor; H₁ - efectul este nenul.
- **Testul omnibus** (Kruskal-Wallis): H₀ - cele patru variante au aceeasi distributie.

## 5. Prelucrarea datelor

1. **Validare.** Schema si tipurile coloanelor, variantele permise, unicitatea cheii, valori nenegative, `p50 ≤ p95 ≤ p99`, `requests_failed ≤ requests_total` (erorile opresc analiza); designul incomplet, numarul mic de rulari si ratele de erori peste 5% genereaza avertismente.
2. **Agregare** (doar pentru `requests.csv`). Eliminarea incalzirii, percentile pe cererile reusite, durata ferestrei de masurare, debitul cererilor reusite.
3. **Variabile derivate.** `error_rate = requests_failed / requests_total`; `throughput_rps`, daca lipseste; factorii `architecture` si `patterns` din numele variantei.
4. **Statistici descriptive.** n, medie, abatere standard, coeficient de variatie (stabilitatea intre rulari), mediana cu interval de incredere 95% bootstrap, quartile, minim, maxim.

## 6. Testele alese si justificarea lor

### 6.1 Abordarea neparametrica ca analiza principala

Latentele sunt pozitive, asimetrice la dreapta si sensibile la rulari atipice (de exemplu o pauza a masinii gazda), iar percentilele mari (p95, p99) accentueaza aceste proprietati. In plus, numarul de rulari este mic (ordinul zecilor), ceea ce face nesigura atat verificarea normalitatii, cat si teorema limita centrala. Testele bazate pe ranguri nu presupun o anumita distributie, sunt robuste la valori extreme si isi pastreaza rata de erori de tip I pentru esantioane mici.

Testele sunt **fixate inainte de analiza**. Alegerea testului in functie de rezultatul unui test preliminar de normalitate modifica rata reala a erorilor de tip I (Zimmerman, 2004). Shapiro-Wilk (normalitate) si Brown-Forsythe (omogenitatea variantelor) sunt raportate doar ca informatie despre date si pentru a sustine sau nuanta analiza de sensibilitate parametrica.

### 6.2 Comparatiile planificate: Mann-Whitney U cu corectia Holm

Dintre cele sase perechi posibile de variante, doar patru raspund direct la intrebarile de cercetare, pentru ca difera printr-un singur factor:

| Comparatie (A -> B) | Intrebare |
|---|---|
| `monolith` -> `microservices` | I1, fara patterns |
| `monolith-design-patterns` -> `microservices-design-patterns` | I1, cu patterns |
| `monolith` -> `monolith-design-patterns` | I2, in monolit |
| `microservices` -> `microservices-design-patterns` | I2, in microservicii |

Celelalte doua perechi (de exemplu `monolith` -> `microservices-design-patterns`) schimba ambii factori simultan si nu pot fi atribuite unei cauze, de aceea nu sunt testate. Restrangerea la comparatii planificate creste puterea testelor si face interpretarea directa; ele nu sunt conditionate de rezultatul testului omnibus.

- **Testul Mann-Whitney U** (bilateral, implementarea `scipy.stats.mannwhitneyu`; distributia exacta a statisticii U cand nu exista valori egale, altfel aproximarea normala cu corectie pentru egalitati si pentru continuitate) compara doua grupuri independente de rulari.
- **Corectia Holm** (Holm, 1979) controleaza probabilitatea de a obtine cel putin un fals pozitiv in familia celor patru comparatii dintr-o combinatie scenariu x incarcare x metrica. Este uniform mai puternica decat Bonferroni si nu presupune independenta testelor. Scenariile, nivelurile de incarcare si metricile sunt tratate ca intrebari distincte si raportate separat; sinteza globala (sectiunea 6.6) indica explicit in cate combinatii apare un efect, ceea ce permite cititorului sa evalueze consistenta, nu doar rezultate izolate.

### 6.3 Marimea efectului

Un rezultat semnificativ nu spune cat de mare este diferenta, iar unul nesemnificativ nu dovedeste absenta ei. De aceea fiecare comparatie raporteaza:

- **δ lui Cliff** = P(X_B > X_A) - P(X_B < X_A), calculat din statistica U: δ = 2U/(n_A·n_B) - 1. Este marimea de efect naturala pentru Mann-Whitney (aceeasi informatie ordinala). Praguri (Romano et al., 2006): |δ| < 0,147 neglijabil, < 0,33 mic, < 0,474 mediu, altfel mare.
- **Schimbarea relativa a medianei**, (mediana_B / mediana_A - 1) x 100%, cu interval de incredere 95% bootstrap percentilic (5000 de reesantionari independente in fiecare grup, samanta fixa 42; Efron si Tibshirani, 1993). Este forma cea mai usor de comunicat („microserviciile au latenta p95 cu X% mai mare”). Pentru rata de erori, unde mediana poate fi 0, se raporteaza diferenta medianelor.
- **Estimatorul Hodges-Lehmann** (mediana diferentelor pe perechi B - A), in tabelul complet `contrasts.csv`.

Intervalele de incredere sunt per comparatie (necorectate pentru multiplicitate), de aceea o comparatie poate avea un interval care nu include 0 si totusi sa nu fie semnificativa dupa Holm. Decizia de semnificatie se ia exclusiv pe baza valorii p corectate.

### 6.4 Analiza factoriala 2x2

Comparatiile simple nu pot raspunde la I3. Pentru aceasta se foloseste un model factorial cu cei doi factori si interactiunea lor, aplicat in fiecare combinatie scenariu x incarcare x metrica in care toate cele patru variante au cel putin doua rulari.

- **ART ANOVA - Aligned Rank Transform** (Wobbrock et al., 2011), analiza principala. Pentru fiecare efect, raspunsul este „aliniat” (se elimina toate efectele cu exceptia celui testat: rezidualul fata de media celulei plus efectul estimat), valorile aliniate sunt transformate in ranguri, iar pe ranguri se aplica ANOVA factoriala, din care se citeste doar testul efectului respectiv. Simpla transformare in ranguri urmata de ANOVA nu este valida pentru interactiuni (Sawilowsky, 1990); alinierea corecteaza aceasta problema, pastrand robustetea neparametrica.
- **ANOVA pe logaritmul metricii**, analiza de sensibilitate parametrica. Logaritmul stabilizeaza varianta metricilor pozitive si asimetrice si transforma efectele multiplicative in efecte aditive. Cu codificarea efectelor ±1, coeficientii modelului dau direct rapoarte ale mediilor geometrice: e^(2β_A) pentru microservicii/monolit, e^(2β_B) pentru cu/fara patterns si e^(4β_AB) pentru interactiune (de cate ori difera raportul cu/fara patterns intre microservicii si monolit). Se aplica doar metricilor strict pozitive (nu ratei de erori cu valori 0). Normalitatea rezidualelor este raportata in coloana `residual_shapiro_p`.

Ambele analize folosesc sume de patrate de tip III, obtinute prin compararea modelului complet cu modelul fara termenul testat (testul F pentru modele imbricate). Pentru designul echilibrat acestea coincid cu formulele clasice; pentru designuri neechilibrate rezultatul nu depinde de ordinea termenilor. Marimea efectului este η² partial.

**Interpretare:** daca interactiunea este semnificativa, efectele principale nu se interpreteaza izolat, ci prin comparatiile simple din 6.2 (de exemplu, design patterns pot avea cost neglijabil in monolit, dar masurabil in microservicii).

### 6.5 Testul omnibus Kruskal-Wallis

Extensia neparametrica a ANOVA cu un factor pentru cele patru variante, raportat pentru completitudine impreuna cu ε² = H/(n - 1) (Tomczak si Tomczak, 2014). Nu conditioneaza comparatiile planificate.

### 6.6 Sinteza globala a impactului

Pentru fiecare metrica si comparatie, rapoartele medianelor din toate combinatiile scenariu x incarcare sunt sintetizate prin **media geometrica**, singura medie consistenta pentru rapoarte normalizate (Fleming si Wallace, 1986): de exemplu, +20% si -16,7% se anuleaza (1,2 x 0,833 = 1), ceea ce media aritmetica nu respecta. Se raporteaza si intervalul (minim-maxim) si numarul de combinatii cu efect semnificativ in fiecare directie, pentru a arata cat de consistent este efectul intre scenarii.

## 7. Reguli pentru interpretarea automata

Textele generate in `report.md` si in notebook urmeaza reguli fixe:

1. O diferenta este numita *semnificativa* numai daca p Holm < 0,05.
2. Directia este exprimata in termeni de performanta: pentru latenta, erori, CPU si memorie valoarea mai mica este mai buna; pentru debit, valoarea mai mare.
3. Un rezultat semnificativ cu |δ| < 0,147 este marcat ca neglijabil din punct de vedere practic.
4. Un rezultat nesemnificativ cu efect estimat mediu sau mare este marcat ca neconcludent (lipsa semnificatiei nu inseamna echivalenta), cu recomandarea de a creste numarul de rulari.
5. Daca interactiunea din analiza factoriala este semnificativa, textul trimite la comparatiile simple in locul efectelor principale.

## 8. Grafice generate

| Grafic | Ce arata |
|---|---|
| `distributie_<metrica>.png` | box plot cu toate rularile, pe scenarii si niveluri de incarcare |
| `scalabilitate_<metrica>.png` | mediana in functie de numarul de utilizatori, cu banda II 95% |
| `interactiune_<metrica>.png` | graficul de interactiune 2x2 (linii neparalele = interactiune) |
| `efecte_<metrica>.png` | forest plot al schimbarii procentuale cu II 95%, pentru cele patru comparatii |
| `ecdf_latenta.png` | functia de distributie empirica a latentei cererilor (daca exista `requests.csv`) |

Codificarea vizuala este constanta: culoarea indica arhitectura (albastru - monolit, portocaliu - microservicii), iar hasura, linia intrerupta si marcajul patrat indica prezenta design patterns, astfel incat variantele raman distincte si pentru cititorii cu deficiente de vedere a culorilor sau la tiparirea alb-negru.

## 9. Amenintari la validitate

- **Validitate interna.** Toate containerele ruleaza pe aceeasi gazda, deci microserviciile concureaza pentru aceleasi resurse CPU; rezultatele masoara arhitectura *in aceasta configuratie de deployment*. Starea bazei de date (numarul de evenimente, participanti) influenteaza latenta si trebuie readusa la aceeasi stare inaintea fiecarei rulari. Ordinea rularilor poate introduce deriva (incalzirea gazdei, fragmentarea memoriei), de aceea se recomanda intercalarea variantelor.
- **Validitatea constructiei.** Latenta este masurata la client, prin Kong, si include gateway-ul (comun tuturor variantelor). Percentila p99 este instabila pentru rulari scurte: o rulare cu 1000 de cereri are doar 10 cereri peste p99, de aceea rularile trebuie sa contina cateva mii de cereri pentru ca p99 sa fie interpretabil. Pentru variantele cu microservicii, consumul de resurse trebuie insumat pe toate serviciile aplicatiei.
- **Validitate externa.** Toate variantele folosesc serverul de dezvoltare Flask (`python app.py`), nu un server WSGI de productie; comparatia dintre variante este echitabila, dar valorile absolute nu sunt reprezentative pentru productie. Rezultatele depind de hardware, de Docker Compose vs. Docker Swarm si de volumul de date.
- **Validitatea concluziilor.** Numarul de metrici si scenarii creste probabilitatea unui rezultat izolat; acesta este motivul pentru care sinteza globala raporteaza consistenta efectelor, iar fiecare afirmatie este insotita de marimea efectului. Circuit Breaker are efect observabil doar in scenarii cu defecte (de exemplu `join-event-trust-down`); in functionare normala se masoara doar costul sau suplimentar.

## 10. Reproductibilitate

- toate calculele sunt deterministe (samanta bootstrap fixa, `SEED = 42` in `sportsmate_stats/config.py`);
- parametrii (α, numarul de reesantionari, pragul de rulari, comparatiile) sunt centralizati in `config.py`;
- `python run_analysis.py --data data --out results` si notebook-ul produc aceleasi tabele, grafice si raport;
- corectitudinea implementarii este verificata prin `pytest` (`tests/`): calcule comparate cu formule independente (Holm, δ lui Cliff, ANOVA echilibrata), controlul ratei erorilor de tip I sub ipoteza nula prin simulare, detectarea izolata a fiecarui efect factorial de catre ART ANOVA, validarea datelor si rularea completa a notebook-ului. Datele folosite de teste sunt sintetice, generate in `tests/synthetic.py`, si nu reprezinta rezultate ale SportsMate.

## Bibliografie

- Efron, B., Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*. Chapman & Hall.
- Fleming, P. J., Wallace, J. J. (1986). How not to lie with statistics: the correct way to summarize benchmark results. *Communications of the ACM*, 29(3), 218-221.
- Georges, A., Buytaert, D., Eeckhout, L. (2007). Statistically rigorous Java performance evaluation. *OOPSLA '07*, 57-76.
- Holm, S. (1979). A simple sequentially rejective multiple test procedure. *Scandinavian Journal of Statistics*, 6(2), 65-70.
- Kalibera, T., Jones, R. (2013). Rigorous benchmarking in reasonable time. *ISMM '13*, 63-74.
- Mann, H. B., Whitney, D. R. (1947). On a test of whether one of two random variables is stochastically larger than the other. *Annals of Mathematical Statistics*, 18(1), 50-60.
- Romano, J., Kromrey, J. D., Coraggio, J., Skowronek, J. (2006). Appropriate statistics for ordinal level data: should we really be using t-test and Cohen's d for evaluating group differences on the NSSE and other surveys? *Annual meeting of the Florida Association of Institutional Research*.
- Sawilowsky, S. S. (1990). Nonparametric tests of interaction in experimental design. *Review of Educational Research*, 60(1), 91-126.
- Tomczak, M., Tomczak, E. (2014). The need to report effect size estimates revisited. *Trends in Sport Sciences*, 1(21), 19-25.
- Wobbrock, J. O., Findlater, L., Gergle, D., Higgins, J. J. (2011). The aligned rank transform for nonparametric factorial analyses using only ANOVA procedures. *CHI '11*, 143-146.
- Zimmerman, D. W. (2004). A note on preliminary tests of equality of variances. *British Journal of Mathematical and Statistical Psychology*, 57(1), 173-181.
