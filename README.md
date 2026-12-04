# TerraStriders

A Flask-based travel website starter with an admin CMS.

## Run on Windows
1. Install Python 3.11+.
2. Open this folder in VS Code.
3. In Terminal run:
   ```powershell
   py -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python app.py
   ```
4. Visit http://127.0.0.1:5000

## Default admin
- URL: http://127.0.0.1:5000/admin
- Password: `ChangeMe123!`

Change this before sharing or deploying:
- Windows PowerShell: `$env:ADMIN_PASSWORD="your-strong-password"`
- `$env:FLASK_SECRET_KEY="a-long-random-secret"`

## UPI and WhatsApp
Admin > Settings lets you configure the UPI ID and WhatsApp business number. The supplied business WhatsApp number is prefilled as +91 73046 81901. UPI payment status is pending manual verification. This starter does not verify payment receipts or automatically confirm bank transfers.

## Data files
- `data/enquiries.db`: website enquiries
- `data/bookings.db`: booking records
- `data/content.db`: destinations, pages and settings

Back up the `data` folder regularly. For production hosting use persistent storage or PostgreSQL; local SQLite files may not persist on ephemeral hosting.

## Before accepting real bookings
Verify trek route details, local permissions, safety/access conditions, prices, package inclusions, images, and destination history. Configure a real payment gateway with server-side webhooks for automatic payment verification. Add HTTPS, backups, rate limiting, CSRF protection and a stronger admin authentication system before public production use.


## TerraStriders admin/content update

- Admin settings now control the public brand name, uploaded logo, business phone, email, address, Instagram, Facebook and UPI details.
- Treks, trips, camping and destinations can be organized by State and District.
- The destination editor reloads stored values into the correct fields when Edit is clicked.
- Destination pages support multiple photo uploads and display the gallery publicly.
- Testimonials can be created, edited, published/hidden and deleted in the Admin Panel.
- The public "Get me a quote" page saves quote requests in the enquiries database and opens a WhatsApp message.
- Page and destination text fields have simple bold / text-size formatting controls.

### Important: persistent hosting storage

The app stores content in SQLite and uploaded media under `DATA_DIR`. On a hosting platform, configure a persistent disk/volume and set the environment variable `DATA_DIR` to its mounted directory (for example `/var/data`). Without a persistent disk, some hosts erase local files and SQLite databases during redeploys/restarts. Keep backups of the `content.db`, `enquiries.db`, `bookings.db`, and `uploads` folder.

### WhatsApp OTP for admin

WhatsApp OTP is supported through Twilio Verify. Set these hosting environment variables to enable the OTP step:
- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- `TWILIO_VERIFY_SERVICE_SID`
- `ADMIN_OTP_PHONE` (default `+917304681901`)

Your Twilio Verify service must be configured and approved for WhatsApp delivery. Until these credentials are configured, the app falls back to password-only admin login and displays a warning. Never put these secrets in source code or commit them to GitHub.

Before public deployment, also set strong unique values for `ADMIN_PASSWORD` and `FLASK_SECRET_KEY`.
