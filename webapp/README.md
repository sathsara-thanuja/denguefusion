# DengueFusion web app (Weeks 15-16): FastAPI + PostgreSQL/PostGIS + React/Leaflet

Engine eka (`C:\denguefusion\engine\`) **wenas kale naha**, web code ekak engine eke naha. Web app eka
`C:\denguefusion\webapp\` eke wenama thiyenawa, engine eka `import` karala call karanawa witharai
(`webapp\backend\app\engineService.py` eka witharai engine ekata katha karanne).

Settings okkoma `config\frozenParams.json` eken (method P): theta_low, theta_high, E_min, phi, weights, lambda...
CCN IDF eka train split eke (`data\dummy\splits\train.csv`) fit karanawa, tuning / final test eke widihatama.

## 0. Ona deval (eka parak witharai)

1. **PostGIS** (pgAdmin eke PostgreSQL ekata). Start menu -> **Application Stack Builder** -> oyage PostgreSQL
   eka select -> **Spatial Extensions** -> **PostGIS 3.x Bundle** -> install. (Installer eken "create spatial
   database" ahuwoth **no** denna; database eka app eka hadanawa.)
2. Python venv eka dan thiyena eka (`C:\denguefusion\venv`). Node.js **ona naha**: frontend eka build karala
   (`webapp\frontend\dist\`) zip ekema thiyenawa.

## 1. Extract saha install (PowerShell)

```
cd C:\denguefusion
Expand-Archive -Path $HOME\Downloads\denguefusion_webapp.zip -DestinationPath C:\denguefusion -Force
venv\Scripts\activate
pip install -r webapp\backend\requirements.txt
```

## 2. `.env` file eka hadanna (password eka code eke naha, meke witharai)

```
cd C:\denguefusion\webapp\backend
Copy-Item .env.example .env
notepad .env
```

Notepad eke:
- `DB_PASSWORD=` -> oyage pgAdmin / postgres password eka
- `JWT_SECRET=` -> me command eken ena string eka paste karanna:
  `python -c "import secrets; print(secrets.token_hex(32))"`
- `DF_ROOT=` his thiyanna (webapp eka `C:\denguefusion` athule nisa)

Save karala close karanna. `.env` eka kawadawath zip / git ekata danna epa.

## 3. Database eka hadanna (eka parak)

```
python -m app.initDb
```

Meka `denguefusion` database eka hadala, `CREATE EXTENSION postgis` karala, tables 5 hadanawa
(users, incidents, reports, reviews, review_actions), passe **admin** saha **PHI** account dekak ahanawa
(username + password type karanna). Aye run kalath kalin thiyena deval wenas wenne naha.
"PostGIS is not installed" kiyala awoth step 0.1 karanna.

## 4. Demo data (dummy reports 1,239) load karanna (optional, ~15 s)

```
python -m app.importDummy
```

Hama report ekakma time order eke, citizen kenek submit karana **ekama duplicate check eka** haraha yanawa,
e nisa map, incidents, PHI queue walata data thiyenawa. Mage sandbox eke: Duplicate 624, Non-Duplicate 567,
Possible Duplicate 48 (PHI review 48). Meka demo data witharai, evaluation eka nemei (eka `finalTest.py`).

## 5. Server eka run karanna

```
uvicorn app.main:app --port 8000
```

Browser eke **http://localhost:8000** open karanna.
- Citizen: "ස්ථානයක් වාර්තා කරන්න" -> description, map eke pin eka (ho "මගේ ස්ථානය ගන්න" = browser GPS + accuracy),
  category / site type / area -> send -> tracking code (DF-XXXXXX) -> status page eke steps 4.
  Bhasha 3 (සිංහල / தமிழ் / English) uda dropdown eken.
- PHI: "ඇතුල් වන්න" -> step 3 eke PHI account eka -> **Review queue** (S ta anuwa), review page eka
  (reports deka side by side, map eka, T/G/M/C evidence table, gates, coverage), **Confirm duplicate** / **Not a duplicate**,
  **Incident map**, incident page eke status (Being checked / Site inspected / **Close as cleared**), Detach,
  **Dashboard** (counts, check time, NFR-01), **Action log** (NFR-06).
- Admin: **Users** page eken thawa PHI accounts.

Nawaththanna: PowerShell eke `Ctrl+C`. Aye patan ganna: `cd C:\denguefusion\webapp\backend`, `..\..\venv\Scripts\activate`,
`uvicorn app.main:app --port 8000`.

## 6. Tests

```
cd C:\denguefusion\webapp\backend
python -m unittest discover -s tests -v
```

Tests 3 i (submit -> duplicate check -> PHI confirm -> status / cleared -> recurrence, deferred review, map / stats / roles).
Ewa **`denguefusion_test`** kiyala wena database ekak hadala his karala use karanawa; oyage real data walata atha gahanne naha.
Engine tests (`C:\denguefusion\tests`) wenas wela naha.

## Design eka (thesis Chapter 4 / implementation ekata)

- **Engine boundary**: `engineService.py` eka witharai `engine` import karanne. Aluth report ekak awama:
  1. report eke geohash-7 cell eka saha neighbours 8 (module (g) blocking cells) wala member kenek inna incidents
     DB eken load karanawa (members okkoma, arrival order eke);
  2. ewa witharak thiyena engine `ClusterStore` ekak hadala `store.process(report)` call karanawa: decision eka
     (blocking window 3 lambda, medoid S, f_K, theta_low / theta_high, E_min, phi) **engine ekama** gannawa;
     web app eke decision logic ekak naha;
  3. engine cluster eka DB incident ekata map karanawa. Possible Duplicate = engine eke widihatama aluth incident ekak
     + PHI ta `reviews` row ekak. Confirm = merge, Not a duplicate = wenama.
- **Check**: dummy reports 1,239 DB path eken giya decisions saha incidents, engine eke in-memory stream eka
  (ekama order) ekka **100% samanai** (1,239 / 1,239 decisions, partition eka ekamai). Ekama frozen engine eka.
- **Status gate**: PHI "Close as cleared" kalama incident eke reports walata `status = Cleared`, `closedAt` set wenawa;
  passe ekama thanata ena report eka engine eke status gate eken recurrence (aluth incident) ekak wenawa (test eken check kala).
- **Explanation**: hama decision ekakatama S, E, gates, T/G/M/C score / mask / weight / contribution, details
  (shared concepts, distance / sigma, delta days) `reports.explanation` (JSONB) eke save wenawa.
- **PostGIS**: `reports.geom` = `geography(Point, 4326)` + GiST index; map eka `ST_Centroid(ST_Collect(..))` +
  `ST_MakeEnvelope` bbox; "within 200 m" list eka `ST_DWithin`; review page distance eka `ST_Distance`.
- **NFR-01**: hama check ekakama ms `reports.engineMs` eke; dashboard eke mean / p95 / < 2 s count.
  Mage sandbox: mean ~4 ms, p95 ~9 ms (1,241 checks).
- **NFR-06**: hama PHI / admin action ekakma `review_actions` eke (kawda, mokadda, kawadada, note).
- **Security**: passwords PBKDF2-SHA256, login JWT (12 h), roles citizen / phi / admin. DB password saha JWT secret
  `.env` eke witharai.
- **Controlled lists** (module (d)): `app\vocab.py` (category, site type, area; bhasha 3). Dummy data wala
  me fields naha (e nisa dummy reports wala C missing); web form eken ena reports wala thiyenawa.
  Sinhala / Tamil labels mama liwwe, eka parak balanna.

## Frontend eka wenas karanna nam (optional, Node.js 18+ ona)

```
cd C:\denguefusion\webapp\frontend
npm install
npm run dev        # http://localhost:5173 (API eka :8000 ta proxy), backend eka wenama run wenna ona
npm run build      # dist\ aluth karanawa; passe :8000 eken ekama penawa
```

## Files

```
webapp\
  README.md
  backend\
    .env.example            # copy -> .env (password meke witharai)
    requirements.txt
    app\main.py             # FastAPI app, /api + frontend dist serve karanawa
    app\engineService.py    # engine boundary (frozen params, CCN fit, ClusterStore.process)
    app\models.py           # tables (PostGIS geography)
    app\routes\public.py    # vocab, submit, track, login / register
    app\routes\phi.py       # queue, review, confirm / reject, incidents, map, log, stats, admin users
    app\actions.py          # merge / detach / status + log
    app\security.py, settings.py, db.py, schemas.py, serialize.py, vocab.py
    app\initDb.py           # database + PostGIS + tables + first users
    app\importDummy.py      # demo data load
    tests\testApi.py
  frontend\
    src\                    # React + react-leaflet source
    dist\                   # build eka (Node nathuwa run karanna)
```
