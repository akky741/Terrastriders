# TerraStriders integration setup

The admin settings page now shows whether SMTP, Twilio Verify, and Google Business configuration values are present. Secret values are intentionally read from deployment environment variables rather than stored in the SQLite settings table or rendered in the admin page.

## Configure on Render (or another hosting provider)

Add the following as private environment variables in the service dashboard, then redeploy:

### SMTP email
- `SMTP_HOST` — provider SMTP hostname
- `SMTP_PORT` — usually `587` for STARTTLS
- `SMTP_USERNAME` — SMTP account username
- `SMTP_PASSWORD` — SMTP password or provider app password
- `SMTP_FROM` — verified sender address
- `SMTP_USE_TLS` — `1` to use STARTTLS

### Twilio Verify
- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- `TWILIO_VERIFY_SERVICE_SID`

### Google Business / Places
- `GOOGLE_MAPS_API_KEY` — restrict this key to the APIs and server IPs/origins needed by your deployment; do not expose it in frontend JavaScript.
- `GOOGLE_PLACE_ID` — optional default Place ID. The admin settings page also lets an administrator save the non-secret Place ID.

After setting variables, redeploy and open **Admin → Website settings → Secure integrations** to check the configuration indicators.

## Important status note

The admin page currently reports configuration presence only. This source version does not yet fetch or display live Google Business reviews or Google-hosted photos. The Google key and Place ID are groundwork for a separately implemented and tested Places/Business Profile integration; do not describe the live feed as active until that work is completed and verified.

## Local development

Copy `.env.example` to `.env`, fill in private values locally, and install dependencies from `requirements.txt`. Never commit `.env` or share real credentials in screenshots, source archives, chat, or public repositories.
