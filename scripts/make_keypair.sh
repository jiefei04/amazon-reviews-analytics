#!/usr/bin/env bash
# Generate a key pair for the APP_SVC Snowflake service user.
# The private key stays on your machine and in the Streamlit app Secrets. Never commit it.
# Only the PUBLIC key is pasted into sql/app/00_admin_setup.sql.
set -euo pipefail
mkdir -p secrets
openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out secrets/rsa_key.p8 -nocrypt
openssl rsa -in secrets/rsa_key.p8 -pubout -out secrets/rsa_key.pub
chmod 600 secrets/rsa_key.p8
echo "Public key (send this to the account owner):"
grep -v "PUBLIC KEY" secrets/rsa_key.pub | tr -d '\n'; echo
