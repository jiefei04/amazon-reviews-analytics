# Deploy the dashboard to Cloud Run

Prerequisites: `gcloud` signed in to the team project (free-trial credits only,
do not upgrade the billing account), and the APP_SVC private key from
`scripts/make_keypair.sh`.

```bash
PROJECT=<your-gcp-project>
REGION=us-central1

gcloud config set project $PROJECT
gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
    cloudbuild.googleapis.com secretmanager.googleapis.com

# 1. Store the private key in Secret Manager (never in the image or repo)
gcloud secrets create snowflake-app-key --data-file=secrets/rsa_key.p8

# 2. Build from source and deploy
gcloud run deploy amazon-reviews-dashboard \
  --source . --region $REGION --allow-unauthenticated \
  --memory 1Gi --max-instances 1 \
  --set-env-vars DATA_BACKEND=snowflake,SNOWFLAKE_ACCOUNT=<org-account>,SNOWFLAKE_USER=APP_SVC,SNOWFLAKE_ROLE=TEAM_READER,SNOWFLAKE_WAREHOUSE=TEAM_WH,SNOWFLAKE_DATABASE=AMAZON_REVIEWS,SNOWFLAKE_SCHEMA=APP,SNOWFLAKE_PRIVATE_KEY_PATH=/secrets/rsa_key.p8 \
  --set-secrets /secrets/rsa_key.p8=snowflake-app-key:latest
```

The Cloud Run service account needs `roles/secretmanager.secretAccessor`
on the secret. `--max-instances 1` keeps cost and Snowflake load small.
After the demo, delete the service: `gcloud run services delete amazon-reviews-dashboard --region $REGION`.

Offline fallback (no Snowflake): set `DATA_BACKEND=local`. The app then reads
the aggregate CSVs in `data/local/`.
