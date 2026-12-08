# DistribPlus BI

Plateforme décisionnelle DistribPlus.
Stack : Python, PostgreSQL, dbt Core, Prefect, Metabase.

## Démarrage rapide

```bash
cp .env.example .env
docker compose up -d
```

Metabase accessible sur http://localhost:3000

## Tableaux de bord Metabase

Après le démarrage des conteneurs et le chargement des données :

```bash
python -m src.bi.metabase_setup
```

Le script est idempotent. Il configure la source PostgreSQL, puis crée ou met à
jour les tableaux de bord **Ventes**, **Stock** et **Qualité des données**.

Variables d'environnement utilisées (voir `.env.example`) :

| Variable | Rôle |
|---|---|
| `METABASE_URL` | URL de Metabase (défaut : `http://localhost:3000`) |
| `METABASE_ADMIN_EMAIL` | Compte administrateur Metabase |
| `METABASE_ADMIN_PASSWORD` | Mot de passe administrateur (obligatoire) |
| `METABASE_PG_HOST` | Hôte PostgreSQL vu depuis le conteneur Metabase |
| `METABASE_PG_INTERNAL_PORT` | Port PostgreSQL interne au réseau Docker |

## Structure du projet

```
.
├── src/
│   ├── generator/        # génération des données sources
│   ├── connectors/       # connecteurs (caisse, b2b, stock)
│   ├── quality/          # validation, normalisation, rejets
│   ├── loading/          # ingestion et chargement
│   ├── bi/               # provisionnement Metabase (source + dashboards)
│   └── orchestration/    # ordonnancement des flux
├── dbt/                  # modèles analytiques (staging, ref, marts)
├── infra/
│   └── sql/init/         # scripts DDL PostgreSQL
├── tests/                # tests
├── data/                 # données locales (ignoré par git)
│   ├── inbox/
│   ├── rejects/
│   └── archive/
├── docker-compose.yml
├── pyproject.toml
└── .env.example
```
