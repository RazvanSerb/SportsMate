# SportsMate: Benchmarking arhitectural comparativ

Am implementat aceeasi aplicatie in patru variante si le-am masurat in aceleasi conditii, ca sa vedem ce conteaza de fapt: arhitectura sau sabloanele de proiectare (design patterns, DP).

## Ce am comparat si cum am testat

| Varianta | Arhitectura | Sabloane de proiectare (DP) |
|---|---|---|
| Microservicii | 5 servicii Flask in spatele gateway-ului Kong | nu |
| Microservicii cu DP | aceleasi 5 servicii | Strategy, Chain of Responsibility, State, Circuit Breaker, Repository |
| Monolit | un singur proces Flask in spatele Kong | nu |
| Monolit cu DP | acelasi proces | aceleasi 5 sabloane |

---

## H1: Microserviciile izoleaza mai bine defectele si schimbarile - **Partial acceptata**

Am presupus ca, daca o componenta pica in microservicii, restul aplicatiei va functiona fara probleme, spre deosebire de monolit.

### Rezultatele relevante

<p align="center">
    <img src="../grafice/rezilienta_inscrieri.png" alt="Serviciul de scoruri oprit, scenariul cu inscrieri" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/rezilienta_scoruri.png" alt="Serviciul de scoruri oprit, trafic mixt" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/rezilienta_social.png" alt="Serviciul social oprit, trafic mixt" style="width:450px;"/>
</p>

- **Testul 1 - Serviciul de scoruri oprit (25 utilizatori cauta evenimente, se inscriu si se retrag):**
    - Microserviciile au dus 99-100 % din trafic: cautarile si retragerile au mers fara erori, iar inscrierile au fost trecute "in asteptare" in 10 pana la 15 ms.
    - Monolitul fara DP a dat eroare (HTTP 500) la toate inscrierile si a pastrat doar 66 % din trafic. Insa monolitul cu DP s-a comportat la fel ca microserviciile (100 % din trafic, inscrieri "in asteptare").
- **Testul 2 - Acelasi defect, dar pe trafic mixt (unde 5 % dintre cereri merg direct la scoruri si 15 % direct la social):**
    - Microserviciile au reusit doar 30-36 % dintre cereri cand a picat serviciul de scoruri si 12-14 % cand a picat cel social (in testul cu serviciul social, debitul a scazut de la 25 la 2 cereri/s in 20 s). Celelalte servicii nu au avut erori, dar gateway-ul Kong (neavand o limita scurta de timp configurata) a tinut utilizatorii blocati timp de 50-60 s pe cererile trimise catre serviciul oprit.
    - In monolit, partea defecta a raspuns cu eroare in ~5 ms, deci utilizatorii nu au ramas blocati si au putut folosi restul aplicatiei (75-96 % cereri reusite).
- **Intarzierea la revenire din cauza Circuit Breaker:** Dupa ce am repornit serviciul de scoruri, variantele fara DP au inceput sa confirme din nou inscrierile in 0,4-0,6 s (microservicii) si < 1 s (monolit). Cele cu DP au mai asteptat 9,6-30,6 s pana s-a inchis la loc circuitul.
- **Testul 3 - Oprirea fortata a intregului monolit:** Cand a picat tot procesul monolitului, toate functiile s-au oprit timp de ~1 s (pana la repornirea automata), iar 1,2-2,2 % dintre cererile din urmatoarele 30 s au esuat.

### Observatii in urma benchmark-ului

Izolarea exista in microservicii: serviciile neatinse merg normal, cu sau fara DP, iar caderea unui serviciu nu opreste toata aplicatia, cum se intampla la monolit. Totusi, fara un timeout scurt la gateway, cererile trimise direct catre serviciul oprit blocheaza utilizatorii aproape un minut. In monolit, comportamentul bun de la inscrieri (Testul 1) se datoreaza sabloanelor: fara DP toate inscrierile esueaza, cu DP raman "in asteptare".

Procentele din tabel sunt raportate la traficul dinaintea defectului. La monolitul cu DP, in Testul 1, raportul masurat a reiesit 1,01 (variatie normala intre cele doua intervale), asa ca l-am trecut ca 100 %.

| Ce se intampla la defecte (25 utilizatori, 3 rulari) | Microservicii | Microservicii cu DP | Monolit | Monolit cu DP |
|---|---|---|---|---|
| Testul 1 (scoruri oprit, inscrieri): trafic pastrat | 99 % | 100 % | 66 % | 100 % |
| Testul 1: ce se intampla cu inscrierile | in asteptare (~15 ms) | in asteptare (~10,5 ms) | esueaza (HTTP 500) | in asteptare (~7,5 ms) |
| Testul 2a (scoruri oprit, trafic mixt 5 %): cereri reusite | 30 % | 36 % | 75 % | 96 % |
| Testul 2b (social oprit, trafic mixt 15 %): cereri reusite | 12 % | 14 % | 83 % | 86 % |
| Timp de raspuns spre componenta oprita | 50-60 s (blocaj Kong) | 50-60 s (blocaj Kong) | ~5 ms (eroare rapida) | ~5 ms (eroare rapida) |
| Timp pana la confirmarea inscrierilor dupa repornire (s) | 0,6 / 0,4 / 0,4 | 10,0 / 29,6 / 9,6 | < 1 | 1,0 / 30,6 / 0,4 |
| Testul 3 (cadere totala proces monolit) | nu se aplica | nu se aplica | ~1 s cadere (1,2-2,2 % erori) | ~1 s cadere (1,2-2,2 % erori) |

---

## H2: Monolitul are latenta mai mica si consum mai mic de resurse - **Acceptata**

Am pornit de la ideea ca, avand aceleasi resurse de 2,5 CPU, monolitul va raspunde mai repede si va ocupa mai putina memorie decat cele 5 microservicii separate.

### Rezultatele relevante

<p align="center">
    <img src="../grafice/autentificare_timp.png" alt="Autentificare: timp median de raspuns" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/autentificare_debit.png" alt="Autentificare: autentificari reusite pe secunda" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/autentificare_erori.png" alt="Autentificare: cereri esuate" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/latenta_inscriere.png" alt="Inscriere la eveniment: latenta p95" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/latenta_trafic_mixt.png" alt="Trafic mixt: latenta p95" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/memorie.png" alt="Memorie folosita" style="width:450px;"/>
</p>

- **Mai rapid aproape peste tot:** Monolitul a avut un timp median mai mic in toate cele 12 masuratori si un p95 mai mic in 11 din 12 (singura egalitate a fost la traficul mixt cu 50 de utilizatori, in jur de 25 ms).
- **Autentificarea (unde bcrypt consuma mult procesor):** In microservicii, serviciul de autentificare are doar 0,5 CPU si termina cam 1 autentificare pe secunda inca de la 5 utilizatori. Monolitul foloseste tot 2,5 CPU si ajunge la 8,3 autentificari/s. La 50 de utilizatori, monolitul raspunde in 5,6 s, pe cand in microservicii se face coada: timpul median ajunge la 57,5 s, iar 44-48 % dintre cereri depasesc limita de 60 s si sunt abandonate de clientul de test.
- **Inscrierea si traficul mixt:** La inscriere (50 utilizatori), serviciul de date din microservicii ajunge la 43 % dintr-un nucleu (din 50 % permise), ceea ce urca p95 la 276-295 ms, fata de 17-18 ms in monolit. La trafic mixt cu 50 de utilizatori niciun serviciu nu este aproape de limita, de aceea p95 este egal (in jur de 25 ms). La 100 de utilizatori, p95 ajunge la 132-152 ms in microservicii fata de 26-27 ms in monolit.
- **Cum arata la 10 si la 100 de utilizatori**:
<p align="center">
    <img src="../grafice/autentificare_10.png" alt="Autentificare, 10 utilizatori" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/inscriere_10.png" alt="Inscriere la eveniment, 10 utilizatori" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/trafic_mixt_10.png" alt="Trafic mixt, 10 utilizatori" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/autentificare_100.png" alt="Autentificare, 100 utilizatori" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/inscriere_100.png" alt="Inscriere la eveniment, 100 utilizatori" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/trafic_mixt_100.png" alt="Trafic mixt, 100 utilizatori" style="width:450px;"/>
</p>

- **Memorie si containere:** La trafic mixt (50 utilizatori), monolitul foloseste 477-491 MB fata de 711-728 MB in microservicii (cu ~31 % mai putin la acest test si ~27 % mai putin in medie) si ruleaza in 3 containere in loc de 7.

### Observatii in urma benchmark-ului

Ipoteza se confirma clar. Cand imparti resursele in bucati fixe (cate 0,5 CPU per microserviciu), un singur serviciu aglomerat ramane in urma in timp ce restul stau aproape nefolosite. Monolitul imparte dinamic toate cele 2,5 CPU acolo unde e nevoie si nu consuma memorie pentru 4 procese Python suplimentare.

| Timpi de raspuns si resurse | Microservicii | Microservicii cu DP | Monolit | Monolit cu DP |
|---|---|---|---|---|
| Autentificare (10 utilizatori): p95 (ms) | circa 12.700 | circa 12.600 | circa 610 | circa 650 |
| Autentificare (25 utilizatori): timp median (s) | 23,5 | 23,3 | 2,2 | 2,3 |
| Autentificare (50 utilizatori): timp median (s) | 57,5 | 55,8 | 5,6 | 5,5 |
| Autentificare (50 utilizatori): p95 (ms) | 60.000 | 60.000 | 6.960 | 7.380 |
| Autentificare (50 utilizatori): cereri > 60 s (%) | 44 % | 48 % | 0 % | 0 % |
| Autentificare (100 utilizatori): p95 (ms) | > 60.000 | > 60.000 | circa 15.300 | circa 16.100 |
| Inscriere (10 utilizatori): p95 (ms) | circa 30 | circa 30 | circa 16 | circa 17 |
| Inscriere (50 utilizatori): timp median (ms) | 19,1 | 24,8 | 6,5 | 6,4 |
| Inscriere (50 utilizatori): p95 (ms) | 276 | 295 | 18 | 17 |
| Inscriere (100 utilizatori): p95 (ms) | circa 2.000 | circa 2.300 | circa 50 | circa 50 |
| Trafic mixt (10 utilizatori): p95 (ms) | circa 33 | circa 35 | circa 23 | circa 24 |
| Trafic mixt (50 utilizatori): timp median (ms) | 9,1 | 9,1 | 7,3 | 7,5 |
| Trafic mixt (50 utilizatori): p95 (ms) | 24,7 | 25,2 | 24,9 | 25,5 |
| Trafic mixt (100 utilizatori): p95 (ms) | 132 | 152 | 26 | 27 |
| Memorie folosita la trafic mixt, 50 utilizatori (MB) | 711 | 728 | 491 | 477 |
| Containere active (numar) | 7 | 7 | 3 | 3 |

---


## H3: Pattern-urile reduc efortul de mentenanta - **Respinsa**

Ideea de la care am plecat a fost ca, odata ce avem sabloane de proiectare, vom scrie mai putin cod si vom atinge mai putine fisiere atunci cand adaugam functionalitati noi.

### Rezultatele relevante

- **Mai mult cod de la inceput:** Introducerea celor 5 sabloane a adaugat 310 linii (+12,9 %) in microservicii (de la 2.394 la 2.704 linii) si 302 linii (+15,8 %) in monolit (de la 1.910 la 2.212 linii).
- **Trei cerinte noi** (o regula noua de inscriere, un algoritm nou de scor si o stare noua pentru eveniment):
    - Cu DP am scris cu 49 % mai multe linii in microservicii (82 fata de 55) si cu 63 % mai multe in monolit (80 fata de 49).
    - De exemplu, noul algoritm de scor a presupus 11 linii noi de cod cu DP fata de 5 linii fara DP (o clasa noua si inregistrarea ei, in loc de un simplu `if`).
- **Modificari mai bine grupate:** Numarul de locuri in care a trebuit repetata aceeasi modificare pentru cele trei cerinte a scazut de la 5 la 3 in ambele arhitecturi (regula de inscriere nu a mai trebuit scrisa de doua ori, separat pentru evenimente publice si private).
- **O cerinta pe care sabloanele nu o ajuta:** La redenumirea unei coloane din baza de date, toate cele patru variante au presupus un efort similar (13 pana la 15 linii).

### Observatii in urma benchmark-ului

Ipoteza pica daca ne uitam strict la cat cod trebuie scris: sabloanele cer clase noi si inregistrarea lor, deci mai multe linii si mai multe fisiere modificate (5 fata de 3 in microservicii, 6 fata de 5 in monolit). Castigul real este altul: aceeasi regula nu mai trebuie copiata in mai multe locuri, deci scade riscul de a uita un loc atunci cand facem o schimbare.

| Ce am masurat la mentenanta | Microservicii | Microservicii cu DP | Monolit | Monolit cu DP |
|---|---|---|---|---|
| Linii de cod de productie (inainte de cerintele noi) | 2.394 | 2.704 | 1.910 | 2.212 |
| Trei cerinte noi: total linii adaugate | 55 | 82 | 49 | 80 |
| - din care algoritm nou de scor (linii) | 5 | 11 | 5 | 11 |
| - din care regula inscriere + stare noua (linii) | 50 | 71 | 44 | 69 |
| Locuri in care se repeta aceeasi modificare | 5 | 3 | 5 | 3 |
| Trei cerinte noi: fisiere de productie modificate | 3 | 5 | 5 | 6 |
| Cerinta 4: redenumire coloana (linii) | 13 | 15 | 15 | 15 |

---

## H4: Pattern-urile imbunatatesc modularitatea - **Partial acceptata**

Ne-am asteptat ca sabloanele sa separe accesul la baza de date de restul logicii, sa faca functiile mai simple si sa scoata codul duplicat.

### Rezultatele relevante

<p align="center">
    <img src="../grafice/cod_complexitate.png" alt="Complexitate ciclomatica medie" style="width:450px;"/>
</p>

<p align="center">
    <img src="../grafice/cod_duplicat.png" alt="Cod duplicat" style="width:450px;"/>
</p>

- **Accesul la date:** In modulele in care am introdus sabloane (evenimente si scoruri), apelurile directe de acces la date din logica au disparut complet: au scazut de la 57 la 0 in microservicii si de la 42 la 0 in monolit, fiind inlocuite de Repository. Cele 33, respectiv 20 de apeluri ramase sunt in modulele de autentificare si social, de care nu ne-am atins.
- **Testarea fara server si fara baza de date:** Datorita Repository, am putut testa logica folosind date tinute in memorie: am urcat de la 1 singur test izolat la 30 in microservicii si la 33 in monolit. Acoperirea codului prin teste a crescut si ea de la 50,6 % la 59,4 %, respectiv de la 68,7 % la 75,6 %.
- **Complexitatea functiilor:** Media a scazut (de la 5,44 la 3,81 in microservicii si de la 5,09 la 3,55 in monolit), dar numai pentru ca in fiecare arhitectura au aparut 93 de functii si metode mici. Cele mai complicate functii au ramas la fel de grele (complexitate maxima 25, respectiv 21).
- **Codul duplicat:** Procentul scade (de la 18,0 % la 14,7 % si de la 8,5 % la 6,2 %), dar mai ales pentru ca a crescut volumul total de cod; in linii efective, scaderea e mica (de la 469 la 453 si de la 182 la 161). Totusi, regulile de inscriere scrise in mai multe locuri scad de la 3 la 1.

### Observatii in urma benchmark-ului

Ipoteza este doar partial adevarata. Separarea fata de baza de date si usurinta de a scrie teste unitare sunt castiguri clare. Pe de alta parte, functiile grele nu au devenit mai simple, iar numarul de legaturi dintre module nu a scazut, pentru ca fiecare sablon a adus clase si fisiere noi.

| Ce am masurat in structura codului | Microservicii | Microservicii cu DP | Monolit | Monolit cu DP |
|---|---|---|---|---|
| Complexitate ciclomatica medie | 5,44 | 3,81 | 5,09 | 3,55 |
| Complexitate ciclomatica maxima | 25 | 25 | 21 | 21 |
| Linii duplicate (%) | 18,0 % | 14,7 % | 8,5 % | 6,2 % |
| Linii duplicate (numar) | 469 | 453 | 182 | 161 |
| Apeluri directe de acces la date din logica (total) | 90 | 33 | 62 | 20 |
| - in modulele refacute (evenimente, scoruri) | 57 | 0 | 42 | 0 |
| - in modulele nemodificate (autentificare, social) | 33 | 33 | 20 | 20 |
| Locuri cu reguli de inscriere duplicate | 3 | 1 | 3 | 1 |
| Teste care ruleaza fara HTTP si fara BD | 1 | 30 | 1 | 33 |
| Acoperirea codului prin teste (%) | 50,6 % | 59,4 % | 68,7 % | 75,6 % |
| Clase in codul de productie | 7 | 32 | 7 | 32 |
| Functii si metode | 138 | 231 | 130 | 223 |

---

## H5: Pattern-urile introduc overhead - **Partial acceptata**

Am presupus ca straturile suplimentare de clase si apeluri din sabloane vor incetini usor fiecare cerere, dar nu vor scadea numarul total de cereri procesate pe secunda.

### Rezultatele relevante

- **Debitul ramane neschimbat:** La 50 de utilizatori pe trafic mixt, aplicatia duce aproape identic cu sau fara sabloane: 49,3 fata de 49,5 cereri/s in microservicii si 49,3 fata de 49,4 cereri/s in monolit. La maxim, diferentele sunt la fel de mici (103 fata de 105 si 165 fata de 167 cereri/s).
- **Timpul median de raspuns este aproape la fel:** La trafic mixt (50 de utilizatori) avem 9,1 ms in microservicii, cu si fara DP, si 7,3 fata de 7,5 ms in monolit. La inscriere, monolitul are 6,5 fata de 6,4 ms. Singura diferenta clara este la inscrierea in microservicii (19,1 fata de 24,8 ms), unde serviciul de date este aproape de limita de procesor; scenariul pereche, cu aceleasi cereri, nu o confirma (p95 de 298 fata de 296 ms).
- **Diferentele la p95 sunt doar variatii normale:** In unele teste, p95 apare cu 2 pana la 7 % mai mare la variantele cu DP (de pilda 25,2 ms fata de 24,7 ms la trafic mixt, sau 295 ms fata de 276 ms la inscriere). Insa o diferenta de 6 % (6.960 ms fata de 7.380 ms) apare si la autentificarea din monolit, unde ambele variante ruleaza exact acelasi cod.

### Observatii in urma benchmark-ului

Partea despre debit se confirma, dar incetinirea presupusa nu se vede clar in masuratori. Sabloanele adauga doar cateva apeluri de metode in memorie, fara drumuri in plus la baza de date sau in retea, asa ca diferentele de cateva procente nu se pot deosebi de variatia normala dintre rulari.

| Comparatie fara DP vs. cu DP | Microservicii | Microservicii cu DP | Monolit | Monolit cu DP |
|---|---|---|---|---|
| Trafic mixt (50 utilizatori): debit (cereri/s) | 49,3 | 49,5 | 49,3 | 49,4 |
| Trafic mixt (50 utilizatori): timp median (ms) | 9,1 | 9,1 | 7,3 | 7,5 |
| Trafic mixt (50 utilizatori): p95 (ms) | 24,7 | 25,2 | 24,9 | 25,5 |
| Inscriere (50 utilizatori): timp median (ms) | 19,1 | 24,8 | 6,5 | 6,4 |
| Inscriere (50 utilizatori): p95 (ms) | 276 | 295 | 18 | 17 |
| Autentificare (50 utilizatori, control): timp median (s) | 57,5 | 55,8 | 5,6 | 5,5 |
| Autentificare (50 utilizatori, control): p95 (ms) | 60.000 | 60.000 | 6.960 | 7.380 |
| Debit maxim atins (cereri/s) | 103 | 105 | 165 | 167 |

---


## H6: Sabloanele cresc numarul de utilizatori sustinuti - **Respinsa**

Am verificat daca o structura mai curata a codului, obtinuta prin sabloane de proiectare, ajuta aplicatia sa duca mai multi utilizatori simultan inainte ca timpul de raspuns (p95) sa treaca de 500 ms.

### Rezultatele relevante

<p align="center">
    <img src="../grafice/capacitate_utilizatori.png" alt="Utilizatori sustinuti" style="width:450px;"/>
</p>

- **Cati utilizatori duce fiecare varianta:** Urcand incarcarea din 20 in 20 de utilizatori, valorile mediane au fost 100 (Microservicii) fata de 120 (Microservicii cu DP) si 200 (Monolit) fata de 180 (Monolit cu DP).
- **Diferente nesemnificative:** Diferenta de 20 de utilizatori inseamna o singura treapta de test si merge in directii opuse (+20 in microservicii, -20 in monolit). Pe toate cele cinci repetari, intervalele sunt identice: 100-120 in microservicii si 180-200 in monolit, iar la treapta decisiva (120 de utilizatori in microservicii, 200 in monolit) p95 a oscilat intre 394 si 612 ms, de o parte si de alta a pragului de 500 ms.
- **Aceeasi limita, cu sau fara DP:** In microservicii, limita este pusa de serviciul de date la 0,5 CPU; in monolit, procesul Python nu poate folosi mai mult de aproximativ un nucleu la acest tip de trafic, limita atinsa in jur de 200 de utilizatori.

### Observatii in urma benchmark-ului

Ipoteza este respinsa. Numarul maxim de utilizatori depinde de componenta care ajunge prima la limita ei de procesor (serviciul de date in microservicii, procesul Python in monolit). Sabloanele nu reduc numarul de interogari in baza de date si nu impart munca pe mai multe nuclee, deci nu pot creste capacitatea.

| Capacitate maxima (prag p95 < 500 ms) | Microservicii | Microservicii cu DP | Monolit | Monolit cu DP |
|---|---|---|---|---|
| Utilizatori sustinuti (mediana) | 100 | 120 | 200 | 180 |
| Interval pe cele 5 repetari | 100 - 120 | 100 - 120 | 180 - 200 | 180 - 200 |
| Latenta p95 la treapta decisiva, pe cele 5 repetari (ms) | 394 - 612 (la 120 utilizatori) | 403 - 603 (la 120 utilizatori) | 404 - 529 (la 200 utilizatori) | 418 - 573 (la 200 utilizatori) |
| Debit maxim atins (cereri/s) | 103 | 105 | 165 | 167 |
| Trafic mixt la 100 utilizatori: p95 (ms) | 132 | 152 | 26 | 27 |
| Unde se blocheaza procesorul | Serviciul de date (0,5 CPU) | Serviciul de date (0,5 CPU) | Proces Python (~1 nucleu) | Proces Python (~1 nucleu) |

---

## Limite

- Defectele nu au putut fi produse identic in cele doua arhitecturi (container oprit in microservicii, respectiv eroare provocata in codul monolitului), iar rezultatele din microservicii depind de limita de timp implicita a gateway-ului Kong.
- Fiecare cerinta noua a fost implementata o singura data in fiecare varianta, deci diferentele de cateva linii nu trebuie citite ca valori exacte.
- Aplicatia foloseste serverul de dezvoltare Flask, la fel ca in codul sursa al proiectului; un server de productie ar da alte cifre absolute.
