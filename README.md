# RAN Foresight 4D — Predictive Network Intelligence (4G · 5G · 6G)

**Created By Sabir MGALLES**

Maintenance prédictive des réseaux d'accès radio : un LSTM à attention prédit, plusieurs heures à l'avance,
la panne d'une cellule 4G, 5G ou 6G, et une carte **3D + temps (4D)** sur imagerie satellite **Sentinel-2** permet de
voir le réseau, de remonter le temps et de comprendre chaque alerte.

## Fonctionnalités
- **Multi-technologies** : 4G LTE (bleu), 5G NR (violet), 6G pilote (aqua) — 18 sites du Grand Tunis, ~100 cellules sectorisées.
- **Carte 4D** (MapLibre GL) : imagerie Sentinel-2 cloudless (EOX), relief 3D, tours et secteurs extrudés par technologie,
  liaisons de transport, pastilles de sites pulsantes en cas d'alerte, mode orbite, 2D/3D.
- **Timeline 4D** : lecture/pause/vitesse, curseur sur les 48 dernières heures, bande de risque par technologie.
- **IA** : LSTM 2 couches + attention, fenêtre 24 h, horizon 6 h, 7 KPIs (trafic, drop call rate, RSRP, RSRQ, SINR, CPU, température).
- **Explicabilité** : Integrated Gradients par KPI + poids d'attention par heure + action recommandée.
- **Backend** FastAPI, persistance SQLAlchemy (SQLite, Postgres via `DATABASE_URL`), JWT (rôles admin/operator), CORS restreint.
- **Tests** : 12 tests pytest (API, auth, simulateur).

## Démarrage en double-clic (sans terminal)
1. Installer **Python 3.10+** une seule fois (python.org, cocher « Add python.exe to PATH »).
2. **Windows** : double-cliquer `RAN Foresight 4D.vbs`. Un raccourci avec l'icône du projet est créé sur le Bureau ; ensuite, double-clic sur ce raccourci.
   Au tout premier lancement, une fenêtre installe les dépendances (quelques minutes, Internet requis), puis l'application s'ouvre dans le navigateur.
   Les lancements suivants prennent quelques secondes. Une petite fenêtre « En cours d'exécution » permet d'ouvrir l'appli ou de tout arrêter.
3. **macOS** : `RAN Foresight 4D.command` · **Linux** : `ran-foresight-4d.desktop` (ou `python3 launcher.py`).
Le serveur n'écoute que sur `127.0.0.1` ; les données sont dans `data/`. L'interface est déjà compilée (`frontend/dist`) : Node.js n'est pas nécessaire.
**L'imagerie Sentinel-2 est chargée par ton navigateur : une connexion Internet est requise** (un bandeau t'avertit si elle est inaccessible).
*Lanceurs vérifiés seulement sous Linux (serveur + interface servis sur un seul port) ; le parcours Windows/macOS n'a pas pu être testé ici.*

## Lancer (mode développeur)
```bash
# Backend
cd backend && pip install -r requirements.txt
python train.py            # (optionnel) ré-entraîne ; des poids sont déjà fournis
NS_ADMIN_PASSWORD=... NS_JWT_SECRET=... uvicorn app.main:app --port 8000

# Frontend
cd frontend && npm install && npm run dev      # http://localhost:5173
```
Comptes de démo : `operator / operator123`, `admin / <NS_ADMIN_PASSWORD, défaut admin123>` — **à changer** hors démo.
Variables : `DATABASE_URL`, `NS_JWT_SECRET`, `NS_CORS_ORIGINS`, `VITE_SAT_TILES`, `VITE_DEM_TILES`.

## Limites assumées
- **Données synthétiques** : les KPIs et pannes sont simulés. Résultat sur validation simulée : precision 0,82 / recall 0,60 / F1 0,70.
  À revalider sur des KPIs opérateur réels avant toute décision d'exploitation.
- **6G** : pilote **simulé** (bande FR3), sans standard commercial.
- **Imagerie** : Sentinel-2 cloudless 2020, ~10 m/pixel (pas de résolution sub-métrique). Nécessite un accès Internet aux serveurs EOX / AWS.
- Topologie : positions des sites approximatives, équipements fictifs.
- Pas de Docker fourni ni testé dans cette version.
- Le lanceur double-clic (`.vbs`, installation automatique, fenêtre d'état) n'a pas été exécuté sous Windows.

Imagerie : Sentinel-2 cloudless – s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2020).
`tools/screenshots.py` génère les captures avec des tuiles de substitution (sandbox sans accès aux serveurs de tuiles).
