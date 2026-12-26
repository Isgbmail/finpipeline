# Fin-Pipeline

Plateforme locale d'ingestion de cours, stockage objet, traitements Spark et
modélisation dbt. Le tableau de bord a été remplacé par une application Angular
servie par Nginx et alimentée par une API FastAPI en lecture seule.

## Préparer l'environnement local

Dans PowerShell, générez les variables et secrets requis sans afficher leur
valeur :

```powershell
.\scripts\initialize-local-secrets.ps1
```

Le script préserve les valeurs personnalisées existantes et ne renouvelle que
les variables absentes ou les mots de passe par défaut connus. `.env` est ignoré
par Git. Gardez-le hors du dépôt.

Si les bases existent déjà, toute rotation d'un mot de passe PostgreSQL doit
également être appliquée au rôle correspondant dans la base avant le
redémarrage. Pour le volume Airflow historique, alignez le mot de passe du rôle
`airflow` sur `AIRFLOW_DB_PASSWORD`. Les comptes Airflow déjà créés peuvent
également nécessiter une réinitialisation de leur mot de passe. Les volumes
existants ne sont pas supprimés ni réinitialisés automatiquement.

## Démarrer l'application

L'interface Angular, l'API FastAPI et les consommateurs Bronze / Silver / Gold
du flux streaming sont lancés avec le socle :

```powershell
docker compose up --build -d
```

Accès locaux :

- Tableau de bord : <http://localhost:4200>
- PostgreSQL : `localhost:5433` (ou `POSTGRES_PORT`)
- Kafka : `localhost:9094`
- Console RustFS : <http://localhost:9001>
- Kafka UI : <http://localhost:8085>
- Interfaces Spark : <http://localhost:8090> et <http://localhost:8091>

Les ports publiés sont liés à `127.0.0.1`. L'API n'est pas publiée sur l'hôte. Elle interroge uniquement
`gold.price_bars_1m_stream` via un rôle PostgreSQL sans privilèges d'écriture.
La période et le nombre de lignes retournées sont bornés côté serveur.

Le dashboard propose une comparaison multi-actifs, des plages personnalisées
sur les 30 derniers jours, une courbe zoomable avec moyenne mobile, des
indicateurs de rendement et de volatilité, ainsi qu'un historique triable,
filtrable et exportable en CSV ou en rapport JSON.

Pour alimenter les données, créez les trois topics Kafka une fois, puis lancez
le producteur local. Les consommateurs Bronze, Silver et Gold sont déjà lancés
par `docker compose up --build -d`.

```powershell
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --create --topic prices.raw --bootstrap-server kafka:9092 --partitions 1 --replication-factor 1
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --create --topic prices.silver --bootstrap-server kafka:9092 --partitions 1 --replication-factor 1
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --create --topic prices.gold --bootstrap-server kafka:9092 --partitions 1 --replication-factor 1
.\load_env.ps1
python ingestion\producer.py
```

Laissez le producteur ouvert. Les consommateurs mettent à jour
`gold.price_bars_1m_stream`, que l'API lit pour le dashboard. Pour alimenter
également le chemin batch historique, utilisez les DAGs Airflow
`load_lake_to_warehouse` et `spark_silver_gold`, puis lancez dbt avec
`docker compose run --rm dbt build`.

Pour le frontend hors Docker :

```powershell
Set-Location dashboard\web
npm ci
npm start
```

Angular est alors disponible sur <http://localhost:4200> et utilise le proxy
local `/api`. Dans un autre terminal, démarrez l'API locale en lui donnant le
rôle PostgreSQL en lecture seule :

```powershell
.\load_env.ps1
$env:POSTGRES_HOST = "localhost"
$env:POSTGRES_USER = $env:DASHBOARD_DB_USER
$env:POSTGRES_PASSWORD = $env:DASHBOARD_DB_PASSWORD
Set-Location dashboard\api
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Le port 4200 doit être libre si le frontend Docker est déjà lancé.

## Lancer Airflow

```powershell
docker compose -f docker-compose.airflow.yml up --build -d
```

Airflow est disponible sur <http://localhost:8080>. Le DAG
`spark_silver_gold` soumet les traitements depuis le conteneur Airflow au
cluster Spark, puis publie Gold dans `gold.price_bars_1m`. Airflow n'a plus
accès au socket Docker de l'hôte.

Les DAG sont créés en pause par défaut. Activez-les dans l'interface Airflow
après le premier démarrage. Les variables de connexion et les secrets requis
sont générés/complétés dans le fichier local `.env`.

## Vérifications

```powershell
Set-Location dashboard\web
npm test -- --watch=false
npm run build
Set-Location ..\..
docker compose config --quiet
docker compose -f docker-compose.airflow.yml config --quiet
```

## Flux streaming Bronze / Silver / Gold

Le socle Docker lance aussi trois consommateurs Kafka indépendants. Après `docker compose up --build -d`, créez les topics une fois :

```powershell
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --create --topic prices.raw --bootstrap-server kafka:9092 --partitions 1 --replication-factor 1
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --create --topic prices.silver --bootstrap-server kafka:9092 --partitions 1 --replication-factor 1
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --create --topic prices.gold --bootstrap-server kafka:9092 --partitions 1 --replication-factor 1
```

Le producteur envoie les ticks dans `prices.raw`. `consumer-bronze` les conserve en JSONL dans le bucket `bronze`. `consumer-silver` valide et normalise les ticks, les conserve sous `silver/stream/prices/` et les publie sur `prices.silver`. `consumer-gold` agrège les ticks en bougies 1 minute et conserve les mises à jour dans le bucket `gold`, `gold.price_bars_1m_stream` et `prices.gold`.

Les DAGs Airflow restent actifs comme chemin batch : ils continuent à lire le bucket `raw`, calculent les tables batch et publient dans `gold.price_bars_1m`. La Gold streaming est isolée dans `gold.price_bars_1m_stream` pour éviter que les remplacements batch ne suppriment ses données. Les consommateurs ont une sémantique de livraison au moins une fois ; les offsets Kafka ne sont validés qu'après les écritures de couche correspondantes. Le ledger de ticks rend l'agrégation PostgreSQL Gold rejouable.

Pour suivre les services : `docker compose logs -f consumer-bronze consumer-silver consumer-gold`. Le chemin batch existant reste en parallèle du flux streaming.
