# DistribPlus BI

Plateforme décisionnelle DistribPlus.
Stack : Python, PostgreSQL, dbt Core, Prefect, Metabase.

## Démarrage rapide

```bash
cp .env.example .env
# Renseigner des mots de passe robustes dans .env
docker compose up -d
```

Metabase est accessible sur http://localhost:3000.
PostgreSQL est exposé uniquement sur l'interface locale, sur le port `POSTGRES_PORT`.

Installation locale du pipeline (Python 3.11+) :

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

Exécution conteneurisée du pipeline (une fois la stack démarrée) :

```bash
docker compose --profile pipeline run --rm pipeline
```

Le répertoire `data/` doit être accessible en écriture par l'utilisateur applicatif
du conteneur (UID 1001).

## Pipeline complet

```bash
python -m src.orchestration
```

Le flux Prefect exécute, dans l'ordre :

1. chargement des référentiels (produits, clients, correspondances, tarifs) ;
2. ingestion et validation qualité des flux caisse, B2B et stock ;
3. application idempotente des index analytiques et rafraîchissement des
   statistiques du planificateur (`ANALYZE`) ;
4. construction de l'instantané de stock et des vues KPI avec dbt ;
5. tests de qualité dbt ;
6. provisionnement idempotent des tableaux de bord Metabase.

Pour ne pas provisionner Metabase :

```bash
python -c "from src.orchestration.flows import distribplus_pipeline; distribplus_pipeline(run_bi=False)"
```

## Transformations dbt

Le projet dbt vit dans `dbt/` et remplace les vues KPI historiques.

```bash
dbt run  --project-dir dbt --profiles-dir dbt
dbt test --project-dir dbt --profiles-dir dbt
```

Les modèles sont organisés en trois couches :

| Couche | Schéma | Rôle |
|---|---|---|
| `staging` | `staging` | typage des faits et commandes brutes |
| `ref_layer` | `ref` | versions courantes des dimensions et correspondances |
| `marts` | `dwh` | `fait_stock_jour`, `v_kpi_ventes`, `v_kpi_stock` |

`fait_stock_jour` est matérialisé en incrémental avec clé métier
`(date_sk, produit_sk, entrepot_sk)`. Le seuil des produits dormants est
configurable via la variable dbt `dormant_days` (90 jours par défaut).

## Performances

- `infra/sql/init/07_performance_indexes.sql` crée les index analytiques de
  façon idempotente (`IF NOT EXISTS`).
- Le flux applique ce fichier puis exécute `ANALYZE` sur les dimensions, les
  faits et le staging après l'ingestion, afin que le planificateur PostgreSQL
  dispose de statistiques à jour.
- Le modèle `fait_stock_jour` exécute `ANALYZE` en post-hook après chaque
  chargement incrémental.

Sans statistiques à jour, le calcul de `fait_stock_jour` peut choisir un plan
catastrophique (jointures estimées à plusieurs millions de lignes).

## Tableaux de bord Metabase

Après le chargement des données et l'exécution de dbt :

```bash
python -m src.bi.metabase_setup
```

Le script est idempotent. Il configure la source PostgreSQL, puis crée ou met à
jour les tableaux de bord **Ventes**, **Stock** et **Qualité des données**.

Variables d'environnement utilisées (voir `.env.example`) :

| Variable | Rôle |
|---|---|
| `APP_ENV` | `dev`, `test` ou `prod` |
| `METABASE_URL` | URL de Metabase (défaut : `http://localhost:3000`) |
| `METABASE_ADMIN_EMAIL` | Compte administrateur Metabase |
| `METABASE_ADMIN_PASSWORD` | Mot de passe administrateur (obligatoire) |
| `METABASE_PG_HOST` | Hôte PostgreSQL vu depuis le conteneur Metabase |
| `METABASE_PG_INTERNAL_PORT` | Port PostgreSQL interne au réseau Docker |

## Sécurité

- Les ports PostgreSQL et Metabase sont liés à `127.0.0.1`.
- `POSTGRES_PASSWORD` est obligatoire au démarrage de la stack.
- En `APP_ENV=prod`, les mots de passe faibles ou trop courts sont refusés.
- Les conteneurs appliquent `no-new-privileges` ; l'image pipeline tourne avec
  un utilisateur non privilégié.
- Les identifiants SQL construits dynamiquement sont validés par liste blanche.
- `.env` et les données locales ne sont jamais versionnés.

## Structure du projet

```
.
├── src/
│   ├── generator/        # génération des données sources
│   ├── connectors/       # connecteurs (caisse, b2b, stock)
│   ├── quality/          # validation, normalisation, rejets
│   ├── loading/          # ingestion et chargement
│   ├── bi/               # provisionnement Metabase (source + dashboards)
│   └── orchestration/    # flux Prefect et exécution dbt
├── dbt/                  # modèles analytiques (staging, ref, marts)
├── infra/
│   └── sql/init/         # scripts DDL PostgreSQL
├── tests/                # tests
├── data/                 # données locales (ignoré par git)
├── docker-compose.yml
├── Dockerfile
├── pyproject.toml
└── .env.example
```

## Tests et qualité

```bash
ruff check src tests
ruff format --check src tests
pytest -q
```
