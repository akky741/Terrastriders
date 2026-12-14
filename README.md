# TerraStriders — Flask Website

TerraStriders is built with **Python Flask, SQLite, HTML, CSS and JavaScript**. It does not use React or Node.js.

## What is included

- Dark editorial/adventure design with ember-orange action buttons, warm gold accents and responsive layouts.
- Main navigation: Home, Weekend Treks, Weekend Trips, Backpacking Trips, Camping, Destinations and Contact Us.
- Click/tap navigation menus (no pointer-hover menu system), grouped by Mumbai/Pune pickup city and showing the available experiences.
- Search/filter on Weekend Treks, Weekend Trips, Backpacking Trips, Camping and Destinations by experience name, pickup city and state.
- Destination explorer grouped by Indian state and experience category.
- Functional quote modal and booking-request modal with blurred backgrounds. Forms submit to Flask and save enquiries/bookings in SQLite.
- Admin login, destination/page/settings/review/awards management, enquiry and booking lists, daily/weekly/monthly database summaries, and CSV exports.
- Existing databases and uploaded photos from the supplied project archive are retained in `data/`.

## Category migration

The previous project used the categories `Camping` and `Campaign`. The current navigation uses four separate categories. On startup, the app performs a non-destructive category-only migration:

- Existing `Camping` records become `Backpacking Trip`.
- Existing `Campaign` / `Campaigns` records become `Camping`.
- Other fields, photos, IDs, slugs, enquiries and bookings are not changed by this migration.

You can choose the correct category for each experience in **Admin → Destinations**.

## Run on Windows

1. Install Python 3.11 or newer.
2. Extract this ZIP into a folder such as `C:\TerraStriders`.
3. Open PowerShell in the extracted `terrastriders` folder.
4. Run:

   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   Copy-Item .env.example .env
   python app.py
   ```

5. Open `http://127.0.0.1:5000`.
6. Admin login: `http://127.0.0.1:5000/admin`.

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and activate again. You can also double-click `run_windows.bat`.

## Admin access

The `/admin` entry point clears the previous admin session and asks for the password each time. Normal admin login is password-only; no OTP is used for routine login.

The initial password is only used when creating a fresh database and is read from `ADMIN_PASSWORD` in `.env` (the example is a placeholder that you must replace with a unique strong password). Your supplied database already contains a saved password hash, so the existing admin password remains authoritative. If you do not know it, use the existing password-recovery flow after configuring the Twilio Verify credentials in `.env`.

## Website settings

In Admin → Website Settings you can update the logo, contact details, homepage copy, dark/light theme, default/heading/body/navigation/button font colors and sizes, and separate page background images. The supplied visual reference is installed as the initial Home background. Background-image options cover Home, Weekend Treks, Weekend Trips, Backpacking Trips, Camping, Destinations, Contact Us, Enquiry, Destination Details, Booking, Custom Pages and Payment. The experience editor uses one About Trek / About Trip / About Camp text field (stored in the existing itinerary column); the separate Included and Excluded fields are no longer shown on the public experience detail page.

In Admin → Destinations you can edit experience name, state, district, pickup city (Mumbai, Pune or Both), category, price, itinerary, images and publication status. Changes are saved in SQLite.

## Data preservation and backup

The `data/` folder contains the current `content.db`, `bookings.db`, `enquiries.db` and uploaded images. Back up this folder before replacing or redeploying the project. The supplied data folder is included in this ZIP so you can continue from the uploaded project.

The `.gitignore` excludes local databases, uploads, `.env` and virtual environments from Git commits. Keep customer enquiries and booking records private; do not publish them in a public GitHub repository.

## Deploy on Render

1. Push the source code to a private GitHub repository.
2. Create a Render Web Service connected to that repository.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app`
5. Attach a persistent disk mounted at `/var/data`.
6. Set `DATA_DIR=/var/data`, a unique strong `ADMIN_PASSWORD` for a fresh database, and `SITE_URL` to your actual public HTTPS domain. Render generates `FLASK_SECRET_KEY`; the Render blueprint enables production secure cookies and trusts one Render proxy hop.

A persistent disk is required because SQLite databases and uploaded photos are stored under `DATA_DIR`. Without it, changes may be lost on redeploy/restart.

## Important notes

- UPI links open a payment app; this version does not automatically verify bank transfers. Payment status remains pending until checked by your team.
- Google reviews are not automatically imported. Publish genuine customer reviews only with permission.
- Confirm prices, departure dates, inclusions, access permissions and safety details before publishing an experience.
- Before public launch, use HTTPS, strong secrets, rate limiting, regular backups and a security review of the admin account.

### Visual theme and navigation update
The site now uses a shared light, premium outdoor visual system across internal pages, with the cinematic homepage hero retained. Listing-page hero backgrounds rotate through coordinated outdoor photos/tints on each page visit. Desktop experience and destination mega menus support pointer hover and keyboard focus; destination state groups expand on hover, while remaining tap-friendly on mobile.


## Music discovery, reviews, security and Google indexing

- Homepage music discovery searches the Apple iTunes Search catalogue and renders up to five results. This is catalogue search, not an official real-time trending chart. Track previews appear only when Apple supplies a preview URL.
- Admin → Website Settings controls music card width, height and initial search term.
- Admin → Reviews manages genuine reviews manually. Homepage ordering is newest `created_at` first. Add the Google review profile URL in Website Settings for the outbound Google Reviews link. Google reviews are not automatically synchronized unless you separately configure the Google Business Profile Reviews API with approved OAuth credentials and a verified Business Profile location. Google requires attribution and direct source links for displayed review content.
- `/sitemap.xml` is generated from active destinations and public pages. `/robots.txt` allows public crawling and blocks `/admin`. Set `SITE_URL=https://your-domain.example` in production so sitemap URLs are canonical.
- Production must use a long random `FLASK_SECRET_KEY`, a strong unique `ADMIN_PASSWORD` during first setup, `FLASK_ENV=production`, `COOKIE_SECURE=1`, HTTPS, and a persistent protected data volume. Never leave `SITE_URL` pointing at a placeholder; set it to your real canonical HTTPS domain or leave it blank to use the incoming request host. Never commit `.env`, database files, customer data, API credentials, or uploaded private documents to Git. Back up SQLite databases and uploads off-server, restrict server/database access, update dependencies, and monitor admin login and server logs.
- The application already validates CSRF tokens on POST requests; this update adds common browser security headers, secure-cookie behavior when running in production, sitemap and robots routes. A security review and production configuration are still required before calling any website fully secure.

### Homepage expedition panel and visitor reviews
- Select up to four homepage adventures in Admin → Upcoming. Those experiences appear in the interactive homepage expedition panel. If no slots are selected, the panel uses a category-balanced selection from active adventures.
- Visitors can submit a name, optional city, star rating and review from the Traveller Reviews section. Submitted reviews appear immediately, newest first.
- “Inspect Route” opens the selected adventure information page; “Select Spot” opens its booking request form.


## Added customer reviews, admin OTP and email automation

- The homepage review form accepts an optional trek/trip photo and email address. Submitted reviews and photos are stored in the site's SQLite content database and displayed on the homepage.
- Configure the Google review URL in Admin → Website settings. The site displays a direct “Click here to write a Google review” link.
- Admin login now requires the admin password plus a fresh SMS OTP sent to `ADMIN_RECOVERY_PHONE` (default `+917304681901`) using Twilio Verify. Configure `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_VERIFY_SERVICE_SID` before deploying.
- Enquiries, booking requests and website reviews are saved in SQLite and trigger an admin email notification. If the visitor supplied an email address, the matching customer auto-reply is sent.
- Admin → Website settings contains editable subjects and message bodies for enquiry, booking and review auto-replies. Supported placeholders are `{name}`, `{form_type}` and `{details}`.
- Configure outbound email with `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` and `SMTP_USE_TLS`. Set `notification_email` in Admin → Website settings for the inbox that receives new form notifications.

### Google review feed limitation

The Google link lets visitors submit reviews directly on Google. This version does **not** import Google reviews or Google-hosted customer photos into the website automatically. A live Google review feed requires a Google Places / Business Profile API integration and the relevant Google project credentials and Place ID; Google does not provide every review or customer photo through the basic public review link. Photos uploaded through the TerraStriders website are displayed on the site after submission.


## Free booking and admin verification update

- New bookings start as **Pending Payment** and receive a unique `TS-YYYYMMDD-000001` reference.
- Admin can change booking status to Pending Payment, Confirmed, or Cancelled.
- Admin sign-in uses password plus a free TOTP authenticator app. On the first successful password login, copy the displayed setup key into an authenticator app; the key is saved only after a valid code is entered.
- Booking notifications use SMTP only when configured; no Twilio or paid WhatsApp API is required for core booking.
- Contact page lists info@terrastriders.com, booking@terrastriders.com, terrastriders@gmail.com, +91 7304681901 and +91 9136600432.

### First run
1. Create a virtual environment and install `requirements.txt`.
2. Copy `.env.example` to `.env`.
3. Set a unique `FLASK_SECRET_KEY` and `ADMIN_PASSWORD` (12+ characters).
4. Run `python app.py` (or your existing deployment command).
5. Sign in once and register the shown TOTP setup key in an authenticator app.

**Important:** SQLite requires persistent disk storage in production. Free hosting tiers may delete local files or sleep; choose a host that provides persistent storage without charge, or run the app on a computer/server you control.


### Resetting the admin password without a paid service
Run `python reset_admin_password.py` from the project directory on the same machine and with the same `DATA_DIR` setting. This updates the local admin password hash. Keep your authenticator app backup safe; TOTP recovery requires restoring the saved `admin_totp_secret` setting from a trusted database backup.
