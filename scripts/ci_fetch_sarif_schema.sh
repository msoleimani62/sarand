#!/bin/sh
# Download the official SARIF 2.1.0 JSON schema for the CI job `sarif` (D9) and print
# its SHA-256, so a change of the published schema shows in the job log.
# شمای رسمی SARIF 2.1.0 را برای job به نام `sarif` می‌گیرد و SHA-256 آن را چاپ می‌کند.
set -eu
destination="${1:?usage: ci_fetch_sarif_schema.sh DESTINATION}"
curl --fail --silent --show-error --location --retry 4 --retry-delay 3 \
    --output "$destination" "https://json.schemastore.org/sarif-2.1.0.json"
sha256sum "$destination"
