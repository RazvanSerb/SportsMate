# Formatul datelor experimentale

Analiza citeste fisiere CSV (UTF-8, separator virgula, punct zecimal) din directorul `data/`. Este suficient **unul** dintre fisierele `runs.csv` sau `requests.csv`; `resources.csv` este optional. Sabloanele cu antetele corecte se afla in `data/*_template.csv`.

| Fisier | Rol | Obligatoriu |
|---|---|---|
| `runs.csv` | un rand pentru fiecare rulare (indicatori agregati) | da, daca lipseste `requests.csv` |
| `requests.csv` | un rand pentru fiecare cerere HTTP (date brute) | da, daca lipseste `runs.csv` |
| `resources.csv` | consumul de resurse per rulare | nu |

Daca exista `runs.csv`, acesta este sursa testelor statistice, iar `requests.csv` (daca exista) este folosit doar pentru graficul ECDF al latentei. Daca exista numai `requests.csv`, indicatorii per rulare sunt calculati automat.

## Cheia unei rulari

Fiecare rulare este identificata de combinatia:

| Coloana | Tip | Valori |
|---|---|---|
| `variant` | text | exact una dintre: `monolith`, `monolith-design-patterns`, `microservices`, `microservices-design-patterns` |
| `scenario` | text | identificatorul scenariului de incarcare (vezi recomandarile de mai jos) |
| `concurrency` | intreg | numarul de utilizatori virtuali concurenti |
| `run_id` | text sau intreg | identificatorul repetitiei (ex. `1`, `2`, ... sau `r01`) |

O rulare inseamna o executie completa si independenta a unui scenariu pe o varianta (ideal dupa repornirea stack-ului si o faza de incalzire). Cheia trebuie sa fie unica.

## `runs.csv`

| Coloana | Unitate | Obligatoriu | Descriere |
|---|---|---|---|
| `variant`, `scenario`, `concurrency`, `run_id` | - | da | cheia rularii |
| `duration_s` | s | da | durata ferestrei de masurare (fara incalzire) |
| `requests_total` | cereri | da | numarul total de cereri trimise in fereastra de masurare |
| `requests_failed` | cereri | da | cereri esuate |
| `latency_p50_ms` | ms | da | percentila 50 a latentei cererilor reusite |
| `latency_p95_ms` | ms | da | percentila 95 a latentei cererilor reusite |
| `latency_p99_ms` | ms | da | percentila 99 a latentei cererilor reusite |
| `latency_mean_ms` | ms | nu | latenta medie a cererilor reusite |
| `throughput_rps` | cereri/s | nu | cereri reusite pe secunda; daca lipseste se calculeaza ca `(requests_total - requests_failed) / duration_s` |
| `cpu_percent` | % | nu | utilizarea medie CPU, **insumata pe toate containerele aplicatiei** variantei |
| `memory_mb` | MB | nu | memoria medie (sau maxima, dar consecvent), **insumata pe toate containerele aplicatiei** |

Exemplu:

```csv
variant,scenario,concurrency,run_id,duration_s,requests_total,requests_failed,latency_p50_ms,latency_p95_ms,latency_p99_ms,throughput_rps,cpu_percent,memory_mb
monolith,list-events,50,1,60,12873,0,18.4,41.2,77.9,214.5,63.1,182.0
```

(randul ilustreaza doar formatul; valorile nu sunt masuratori.)

Rata de erori se calculeaza automat: `error_rate = requests_failed / requests_total`.

Pentru o comparatie corecta a consumului de resurse, CPU si memoria trebuie sa includa toate containerele care implementeaza logica aplicatiei: containerul `monolith` pentru variantele monolitice, respectiv `io-service`, `auth-service`, `event-service`, `trust-service` si `social-service` pentru variantele cu microservicii. Infrastructura comuna (Kong, PostgreSQL, Loki, Grafana etc.) se exclude sau se include identic la toate variantele, iar alegerea se mentioneaza in raport.

## `requests.csv`

| Coloana | Tip | Descriere |
|---|---|---|
| `variant`, `scenario`, `concurrency`, `run_id` | - | cheia rularii |
| `timestamp` | secunde Unix (real) sau ISO 8601 | momentul trimiterii cererii |
| `latency_ms` | real | timpul de raspuns masurat de client |
| `success` | `true`/`false` sau `1`/`0` | daca cererea a reusit |
| `status_code` | intreg | optional, codul HTTP |

La agregare: percentilele se calculeaza din cererile reusite (interpolare liniara, `numpy.percentile`), durata este intervalul dintre prima cerere si terminarea ultimei cereri, iar primele `WARMUP_S` secunde ale fiecarei rulari pot fi eliminate (`--warmup` in linia de comanda, `WARMUP_S` in notebook).

## `resources.csv`

| Coloana | Descriere |
|---|---|
| `variant`, `scenario`, `concurrency`, `run_id` | cheia rularii, identica cu cea din `runs.csv` / `requests.csv` |
| `cpu_percent` | ca in `runs.csv` |
| `memory_mb` | ca in `runs.csv` |

Daca `resources.csv` exista, valorile lui inlocuiesc coloanele `cpu_percent` si `memory_mb` din `runs.csv`.

## Corespondenta cu instrumentele uzuale de benchmarking

| Coloana noastra | k6 (`--out csv`) | Locust (`--csv`, istoric per cerere prin hook) | JMeter (`.jtl` CSV) |
|---|---|---|---|
| `timestamp` | `timestamp` (metrica `http_req_duration`) | momentul evenimentului `request` | `timeStamp` / 1000 |
| `latency_ms` | `metric_value` pentru `http_req_duration` | `response_time` | `elapsed` |
| `success` | `expected_response` sau `status < 500` | `exception is None` | `success` |
| `status_code` | `status` | `response.status_code` | `responseCode` |

Coloanele `variant`, `scenario`, `concurrency` si `run_id` se adauga la export (de exemplu din numele fisierului sau din tag-urile k6).

## Scenarii recomandate

Toate cele patru variante expun aceeasi interfata prin Kong (`http://localhost:8000/api/...`), deci aceleasi scenarii pot fi rulate pe fiecare. Identificatorii de mai jos sunt doar o conventie propusa; orice valoare text este acceptata.

| `scenario` | Cerere | Relevanta pentru comparatie |
|---|---|---|
| `auth-login` | `POST /api/auth/login` | 1 apel intern HTTP (`auth-service -> io-service`) in microservicii |
| `list-events` | `GET /api/events` | citire simpla, 1 apel intern HTTP in microservicii |
| `get-event` | `GET /api/events/{id}` | citire cu imbogatire (participanti, prieteni) |
| `create-event` | `POST /api/events` | scriere + crearea canalului de chat (`social-service`) |
| `join-event` | `POST /api/events/{id}/join` | fluxul cu cele mai multe apeluri interne (event -> io, event -> trust -> io); foloseste Chain of Responsibility, State si Circuit Breaker in variantele cu patterns |
| `trust-score` | `GET /api/trust-scores/{id}` | calculul Trust Score (Strategy in variantele cu patterns) |
| `submit-feedback` | `POST /api/trust-scores/feedback` | scriere + recalcularea scorului |
| `send-message` | `POST /api/messages` | serviciul social |
| `join-event-trust-down` | `join-event` cu `trust-service` oprit | evalueaza Circuit Breaker; are sens doar pentru `microservices` si `microservices-design-patterns`, iar analiza efectueaza automat numai comparatia disponibila |
