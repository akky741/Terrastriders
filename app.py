import os, sqlite3, csv, io, re, json, uuid, shutil, secrets, hmac, smtplib, base64, struct, time
from datetime import datetime, date, timedelta
from email.message import EmailMessage
from functools import wraps
from urllib.parse import quote, urlencode
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file, abort, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from dotenv import load_dotenv
import os, sqlite3, csv, io, re, json, uuid, shutil, secrets, hmac, smtplib, base64, struct, time
from datetime import datetime, date, timedelta
from email.message import EmailMessage
from functools import wraps
from urllib.parse import quote, urlencode
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file, abort, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)

app = Flask(__name__)


@app.before_request
def remove_tracking_parameters():
    """Redirect URLs without tracking parameters while preserving functional query parameters."""
    tracking_names = {
        "gclid", "dclid", "fbclid", "msclkid", "twclid", "yclid",
        "ref_src", "mc_cid", "mc_eid", "_ga",
    }
    tracking_sources = {"chatgpt", "openai", "chat.openai.com"}
    kept_params = [
        (key, value)
        for key, value in request.args.items(multi=True)
        if not key.lower().startswith("utm_")
        and key.lower() not in tracking_names
        and not (key.lower() == "source" and value.strip().lower() in tracking_sources)
    ]

    if len(kept_params) != len(list(request.args.items(multi=True))):
        clean_url = request.path
        if kept_params:
            clean_url += "?" + urlencode(kept_params)
        return redirect(clean_url, code=302)
# Trust one reverse proxy only when explicitly enabled (Render deployment).
if os.environ.get("TRUST_PROXY", "0") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
_configured_secret = os.environ.get("FLASK_SECRET_KEY", "").strip()
if os.environ.get("FLASK_ENV", "").lower() == "production" and len(_configured_secret) < 32:
    raise RuntimeError("Production requires FLASK_SECRET_KEY with at least 32 characters.")
app.secret_key = _configured_secret or os.urandom(32)
app.config["ADMIN_PASSWORD"] = os.environ.get("ADMIN_PASSWORD", "").strip()
app.config["SMTP_HOST"] = os.environ.get("SMTP_HOST", "")
app.config["SMTP_PORT"] = int(os.environ.get("SMTP_PORT", "587"))
app.config["SMTP_USERNAME"] = os.environ.get("SMTP_USERNAME", "")
app.config["SMTP_PASSWORD"] = os.environ.get("SMTP_PASSWORD", "")
app.config["SMTP_FROM"] = os.environ.get("SMTP_FROM", os.environ.get("SMTP_USERNAME", ""))
app.config["SMTP_USE_TLS"] = os.environ.get("SMTP_USE_TLS", "1") == "1"
app.config["GOOGLE_MAPS_API_KEY"] = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
app.config["GOOGLE_PLACE_ID"] = os.environ.get("GOOGLE_PLACE_ID", "").strip()
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "1" if os.environ.get("FLASK_ENV", "").lower() == "production" else "0") == "1"
app.config["BUSINESS_PHONE"] = "917304681901"
app.config["BUSINESS_EMAIL"] = "info@terrastriders.com"
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

ENQUIRY_DB = os.path.join(DATA_DIR, "enquiries.db")
BOOKING_DB = os.path.join(DATA_DIR, "bookings.db")
CONTENT_DB = os.path.join(DATA_DIR, "content.db")

def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


def send_site_email(to_address, subject, body):
    if not to_address or not app.config["SMTP_HOST"] or not app.config["SMTP_FROM"]:
        app.logger.info("Email not sent: SMTP or recipient is not configured.")
        return False
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = app.config["SMTP_FROM"]
    message["To"] = to_address
    message.set_content(body)
    try:
        with smtplib.SMTP(app.config["SMTP_HOST"], app.config["SMTP_PORT"], timeout=20) as server:
            if app.config["SMTP_USE_TLS"]:
                server.starttls()
            if app.config["SMTP_USERNAME"]:
                server.login(app.config["SMTP_USERNAME"], app.config["SMTP_PASSWORD"])
            server.send_message(message)
        return True
    except Exception:
        app.logger.exception("Transactional email delivery failed.")
        return False


def email_admin(subject, body):
    recipients = setting("notification_email", setting("business_email", app.config["BUSINESS_EMAIL"]))
    for address in [x.strip() for x in recipients.split(",") if x.strip()]:
        send_site_email(address, subject, body)


def send_customer_auto_reply(form_type, email, name, details):
    subject_key = "auto_reply_" + form_type + "_subject"
    body_key = "auto_reply_" + form_type + "_body"
    subject = setting(subject_key, "We received your message — TerraStriders")
    body = setting(body_key, "Hi {name},\\n\\nThank you for contacting TerraStriders. We received your {form_type}.\\n\\nTeam TerraStriders.")
    try:
        body = body.format(name=name, form_type=form_type, details=details)
        subject = subject.format(name=name)
    except (KeyError, ValueError):
        body = body.replace("{name}", name).replace("{form_type}", form_type).replace("{details}", details)
    send_site_email(email, subject, body)

def init_db():
    with connect(ENQUIRY_DB) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS enquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT NOT NULL,
            email TEXT, interest TEXT, departure TEXT, travel_date TEXT, travellers INTEGER,
            message TEXT, created_at TEXT NOT NULL, status TEXT DEFAULT 'New')""")
    with connect(BOOKING_DB) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT NOT NULL,
            email TEXT, trek_name TEXT NOT NULL, travel_date TEXT NOT NULL, travellers INTEGER,
            amount REAL DEFAULT 0, payment_status TEXT DEFAULT 'Pending Payment',
            payment_reference TEXT, created_at TEXT NOT NULL, booking_ref TEXT)""")
        booking_cols = {r[1] for r in db.execute("PRAGMA table_info(bookings)").fetchall()}
        if "booking_ref" not in booking_cols:
            db.execute("ALTER TABLE bookings ADD COLUMN booking_ref TEXT")
        if "payment_reference" not in booking_cols:
            db.execute("ALTER TABLE bookings ADD COLUMN payment_reference TEXT")
        # Backfill stable public references for bookings created by older versions.
        for old in db.execute("SELECT id, created_at FROM bookings WHERE booking_ref IS NULL OR booking_ref='' ").fetchall():
            day = re.sub(r"\D", "", (old["created_at"] or ""))[:8] or datetime.now().strftime("%Y%m%d")
            db.execute("UPDATE bookings SET booking_ref=? WHERE id=?", (f"TS-{day}-{old['id']:06d}", old["id"]))
    with connect(CONTENT_DB) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS destinations (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, state TEXT NOT NULL,
            category TEXT DEFAULT 'Destination', slug TEXT UNIQUE NOT NULL,
            short_description TEXT, history TEXT, itinerary TEXT, inclusions TEXT,
            exclusions TEXT, price REAL DEFAULT 0, duration TEXT, difficulty TEXT,
            image_url TEXT, active INTEGER DEFAULT 1)""")
        # Additive migrations keep existing content intact.
        cols = {r[1] for r in db.execute("PRAGMA table_info(destinations)").fetchall()}
        for col, typ in (("district", "TEXT DEFAULT ''"), ("pickup_city", "TEXT DEFAULT 'Mumbai'"), ("gallery", "TEXT DEFAULT '[]'")):
            if col not in cols: db.execute(f"ALTER TABLE destinations ADD COLUMN {col} {typ}")
        db.execute("""CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, city TEXT, rating INTEGER DEFAULT 5,
            review TEXT NOT NULL, photo TEXT, source TEXT DEFAULT 'Website', review_url TEXT DEFAULT '',
            active INTEGER DEFAULT 1, created_at TEXT NOT NULL)""")
        review_cols = {r[1] for r in db.execute("PRAGMA table_info(reviews)").fetchall()}
        if "email" not in review_cols:
            db.execute("ALTER TABLE reviews ADD COLUMN email TEXT DEFAULT ''")
        db.execute("""CREATE TABLE IF NOT EXISTS awards (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, organisation TEXT DEFAULT '',
            description TEXT DEFAULT '', image TEXT DEFAULT '', link TEXT DEFAULT '',
            active INTEGER DEFAULT 0, sort_order INTEGER DEFAULT 0, created_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, slug TEXT UNIQUE NOT NULL,
            intro TEXT, body TEXT, active INTEGER DEFAULT 1)""")
        db.execute("""CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS admin_login_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ip TEXT NOT NULL, attempted_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS home_upcoming_slots (
            position INTEGER PRIMARY KEY CHECK(position BETWEEN 1 AND 4),
            destination_id INTEGER NOT NULL UNIQUE)""")
        if db.execute("SELECT COUNT(*) FROM destinations").fetchone()[0] == 0:
            seed = [
            ("Kalsubai Peak","Maharashtra","Weekend Trek","kalsubai","Summit the highest peak in Maharashtra with panoramic Sahyadri views.","Kalsubai is widely known as the highest peak in Maharashtra and is associated with local village traditions and the Kalsubai temple near the summit.","Day 1: Depart Mumbai/Pune overnight. Early morning trek via the established trail. Reach the summit, enjoy the views, descend and return.","Transport as selected, trek leader, basic first aid, meals as specified in final itinerary.","Personal expenses, meals not specified, insurance, anything not listed in inclusions.",1499,"1 Day","Moderate","",1),
            ("Harishchandragad","Maharashtra","Weekend Trek","harishchandragad","Ancient hill fort, dramatic cliffs and the famous Konkan Kada viewpoint.","Harishchandragad is a historic hill fort in the Western Ghats, with temples and structures reflecting its long regional history.","Day 1: Depart overnight. Trek through the selected route, explore the fort and viewpoints, descend and return.","Trip coordinator, trek leader, basic first aid and inclusions stated in final itinerary.","Personal expenses, insurance and items not explicitly included.",1799,"1N/1D","Moderate to Difficult","",1),
            ("Harihar Fort","Maharashtra","Weekend Trek","harihar-fort","A memorable climb up steep rock-cut steps to a historic fort.","Harihar Fort is known for its distinctive rock-cut stairway and strategic location in the Trimbakeshwar range.","Overnight departure, morning ascent, fort exploration, descent and return as per final trip schedule.","Trek leader, coordination, first aid and listed meals/transport.","Personal expenses, insurance and unlisted items.",1699,"1 Day","Difficult","",1),
            ("Ratangad Fort","Maharashtra","Weekend Trek","ratangad","A classic Sahyadri fort trek with rugged landscapes and seasonal greenery.","Ratangad is a historic fort in the Sahyadri range, associated with the region's Maratha-era fort network.","Overnight departure, village approach, trek to fort, exploration and return.","Trip coordination, trek leader and inclusions in confirmed itinerary.","Personal expenses, insurance and unlisted items.",1699,"1N/1D","Moderate","",1),
            ("Rajmachi","Maharashtra","Weekend Trip","rajmachi","Twin forts, forest trails and a scenic weekend escape.","Rajmachi comprises the historic Shrivardhan and Manaranjan forts overlooking the Bor Ghat trade route.","Travel from Mumbai/Pune, village walk or approved vehicle access, fort visit and return.","Coordinator, trek leader and inclusions stated in final itinerary.","Personal expenses and unlisted items.",1499,"1N/1D","Easy to Moderate","",1),
            ("Devkund Waterfall","Maharashtra","Weekend Trip","devkund-waterfall","A beautiful forest walk to a spectacular waterfall setting.","Devkund is a waterfall destination near Bhira in the Sahyadri region. Access and safety rules can change seasonally.","Travel to base village, guided forest walk, waterfall visit subject to local permissions, return.","Local coordination, trek leader and listed inclusions.","Personal expenses, insurance and unlisted items.",1599,"1 Day","Moderate","",1),
            ("Sandhan Valley","Maharashtra","Camping","sandhan-valley","A dramatic canyon adventure with camping options.","Sandhan Valley is a narrow rock gorge in the Sahyadri mountains, popular for guided adventure routes.","Travel to base village, guided valley route, campsite stay where included, return as per package.","Guide, campsite and meals only as specified in selected package.","Personal expenses, personal gear, insurance and unlisted items.",2499,"1N/2D","Difficult","",1),
            ]
            db.executemany("""INSERT INTO destinations
            (name,state,category,slug,short_description,history,itinerary,inclusions,exclusions,price,duration,difficulty,image_url,active)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", seed)
        if db.execute("SELECT COUNT(*) FROM pages").fetchone()[0] == 0:
            db.executemany("INSERT INTO pages(title,slug,intro,body,active) VALUES(?,?,?,?,1)", [
                ("Home","home","Find your next escape with TerraStriders.","TerraStriders brings people closer to the outdoors through thoughtfully planned treks, weekend trips and camping experiences departing from Mumbai and Pune. Our goal is to make every journey memorable, organised and welcoming.",),
                ("Weekend Treks","weekend-treks","Step away from the routine and into the mountains.","Explore guided weekend treks across Maharashtra and beyond. Trip dates, route, difficulty and inclusions are confirmed on each package page.",),
                ("Weekend Trips","weekend-trips","Short breaks, big memories.","Discover waterfalls, forts, nature escapes and camping experiences with departures from Mumbai and Pune.",),
                ("Campaigns","campaigns","Seasonal journeys and special experiences.","See our limited-period adventures, seasonal departures and group experiences. Contact us for current availability.",),
                ("Contact Us","contact-us","We would love to help plan your next journey.","Office: Near Subhash Lane, near Rani Baug, Byculla East, Ghodapdeo, M-33. Phone: 7304681901. Email: TerraStriders@gmail.com.",)
            ])
        # Category migration for the current TerraStriders navigation.
        # Earlier "Camping" records become Backpacking Trips; earlier "Campaign"
        # records become Camping. The original rows and all other fields remain intact.
        db.execute("UPDATE destinations SET category='Backpacking Trip' WHERE lower(trim(category))='camping'")
        db.execute("UPDATE destinations SET category='Camping' WHERE lower(trim(category)) IN ('campaign','campaigns')")

        defaults = {
            "upi_id":"", "upi_name":"TerraStriders", "business_phone":"917304681901", "call_phone":"7304681901",
            "business_email":"info@terrastriders.com", "notification_email":"booking@terrastriders.com", "instagram_url":"", "facebook_url":"",
            "google_review_url":"", "office_address":"Near Subhash Lane, near Rani Baug, Byculla East, Ghodapdeo, M-33",
            "logo_filename":"", "bg_home":"", "bg_weekend_treks":"", "bg_weekend_trips":"", "bg_backpacking_trips":"", "bg_camping":"", "bg_destinations":"", "bg_contact":"", "bg_enquiry":"", "bg_destination_detail":"", "bg_booking":"", "bg_custom_page":"", "bg_payment":"", "hero_eyebrow":"WEEKENDS MADE WILDER",
            "hero_heading":"Leave the ordinary.", "hero_emphasis":"Find your wild.",
            "hero_description":"Thoughtfully planned treks, camping escapes and weekend journeys from Mumbai & Pune.",
            "why_heading":"Good people.", "why_emphasis":"Great outdoors.",
            "why_description":"We believe the best journeys are the ones where the planning feels easy and the memories last long after you return.",
            "footer_description":"Weekend treks, escapes and journeys that bring you closer to the outdoors."
        }
        for k,v in defaults.items():
            db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(k,v))

        # Preserve settings names used by the earlier version of the project.
        old_address = db.execute("SELECT value FROM settings WHERE key='business_address'").fetchone()
        if old_address and old_address[0]:
            db.execute("UPDATE settings SET value=? WHERE key='office_address' AND (value='' OR value=?)",
                       (old_address[0], defaults["office_address"]))
        old_logo = db.execute("SELECT value FROM settings WHERE key='logo_path'").fetchone()
        current_logo = db.execute("SELECT value FROM settings WHERE key='logo_filename'").fetchone()
        if old_logo and old_logo[0] and (not current_logo or not current_logo[0]):
            candidate = os.path.basename(old_logo[0])
            if candidate and os.path.isfile(os.path.join(UPLOAD_DIR, candidate)):
                db.execute("UPDATE settings SET value=? WHERE key='logo_filename'", (candidate,))

        # Migrate the previous gallery table into the JSON gallery field used by
        # the current editor, without deleting the original photo records.
        existing_tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "destination_photos" in existing_tables:
            for row in db.execute("SELECT destination_id, filename FROM destination_photos ORDER BY sort_order,id").fetchall():
                dest = db.execute("SELECT gallery FROM destinations WHERE id=?", (row[0],)).fetchone()
                if dest:
                    try: gallery = json.loads(dest[0] or "[]")
                    except (TypeError, ValueError): gallery = []
                    if row[1] and row[1] not in gallery:
                        gallery.append(row[1])
                        db.execute("UPDATE destinations SET gallery=? WHERE id=?", (json.dumps(gallery), row[0]))

        # Carry forward testimonials if the older database contains any.
        if "testimonials" in existing_tables:
            old_reviews = db.execute("SELECT customer_name,designation,review,photo_url,rating,active,created_at FROM testimonials").fetchall()
            for row in old_reviews:
                already = db.execute("SELECT 1 FROM reviews WHERE name=? AND review=? LIMIT 1", (row[0], row[2])).fetchone()
                if not already:
                    db.execute("INSERT INTO reviews(name,city,rating,review,photo,source,active,created_at) VALUES(?,?,?,?,?,?,?,?)",
                               (row[0] or "Traveller", row[1] or "", row[4] or 5, row[2] or "", row[3] or "", "Previous testimonials", row[5] if row[5] is not None else 1, row[6] or datetime.now().isoformat(timespec="seconds")))

        # The environment password is only the initial bootstrap password. After
        # setup, the salted hash in SQLite is authoritative and can be reset by OTP.
        existing_admin_hash = db.execute("SELECT value FROM settings WHERE key='admin_password_hash'").fetchone()
        if not existing_admin_hash:
            if not app.config["ADMIN_PASSWORD"]:
                raise RuntimeError("Set a unique ADMIN_PASSWORD in .env before first run; the application will not create a default admin password.")
            db.execute("INSERT INTO settings(key,value) VALUES('admin_password_hash',?)",
                       (generate_password_hash(app.config["ADMIN_PASSWORD"]),))

init_db()

@app.template_filter("from_json")
def from_json_filter(value):
    try: return json.loads(value or "[]")
    except (TypeError, ValueError): return []

def setting(key, default=""):
    with connect(CONTENT_DB) as db:
        row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default

def get_destinations(category=None, active_only=True):
    with connect(CONTENT_DB) as db:
        sql = "SELECT * FROM destinations"
        clauses, params = [], []
        if active_only: clauses.append("active=1")
        if category:
            clauses.append("category=?"); params.append(category)
        if clauses: sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY state,name"
        return db.execute(sql, params).fetchall()

def get_page(slug):
    with connect(CONTENT_DB) as db:
        return db.execute("SELECT * FROM pages WHERE slug=? AND active=1", (slug,)).fetchone()

def save_upload(file, prefix="image"):
    if not file or not file.filename: return ""
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}: return ""
    filename = f"{prefix}_{uuid.uuid4().hex}{ext}"
    file.save(os.path.join(UPLOAD_DIR, filename))
    return filename

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

@app.before_request
def csrf_protect():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    if request.method == "POST":
        submitted = request.form.get("csrf_token", "")
        expected = session.get("_csrf_token", "")
        if not submitted or not expected or not hmac.compare_digest(submitted, expected):
            abort(400, description="The form security token is missing or expired. Refresh the page and try again.")


@app.context_processor
def inject_csrf_token():
    return {"csrf_token": session.get("_csrf_token", "")}


@app.after_request
def add_security_headers(response):
    # Defense-in-depth headers; HTTPS/HSTS is enabled only on secure requests.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.path.startswith("/admin"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


def build_experience_menu(items):
    categories = {
        "Weekend Treks": "Weekend Trek",
        "Weekend Trips": "Weekend Trip",
        "Backpacking Trips": "Backpacking Trip",
        "Camping": "Camping",
    }
    result = {}
    for label, db_category in categories.items():
        city_groups = {"Mumbai": [], "Pune": []}
        for item in items:
            if (item["category"] or "").casefold() != db_category.casefold():
                continue
            city = (item["pickup_city"] or "Mumbai").strip()
            if city.casefold() == "both":
                city_groups["Mumbai"].append(item)
                city_groups["Pune"].append(item)
            elif city in city_groups:
                city_groups[city].append(item)
        result[label] = {city: sorted(rows, key=lambda row: row["name"].casefold())
                         for city, rows in city_groups.items() if rows}
    return result


@app.context_processor
def inject_globals():
    # Fetch once, then build the state -> category -> destination menu from
    # published records only. Admin edits therefore appear in the menu immediately.
    active_dests = get_destinations(active_only=True)
    tree = {}
    for item in active_dests:
        state = (item["state"] or "Other").strip() or "Other"
        category = (item["category"] or "Destination").strip() or "Destination"
        tree.setdefault(state, {}).setdefault(category, []).append(item)
    destination_tree = {
        state: {cat: sorted(items, key=lambda x: x["name"].casefold())
                for cat, items in sorted(cats.items(), key=lambda pair: pair[0].casefold())}
        for state, cats in sorted(tree.items(), key=lambda pair: pair[0].casefold())
    }
    raw_call_phone = setting("call_phone", "7304681901")
    call_digits = re.sub(r"\D", "", raw_call_phone)
    raw_whatsapp_phone = setting("business_phone", app.config["BUSINESS_PHONE"])
    whatsapp_digits = re.sub(r"\D", "", raw_whatsapp_phone)
    if len(whatsapp_digits) == 10:
        whatsapp_digits = "91" + whatsapp_digits
    elif len(whatsapp_digits) == 11 and whatsapp_digits.startswith("0"):
        whatsapp_digits = "91" + whatsapp_digits[1:]
    whatsapp_url = "https://wa.me/" + (whatsapp_digits or "917304681901")
    plan_whatsapp_url = whatsapp_url + "?text=" + quote("Hello TerraStriders! I would like to plan my next escape. Please share your upcoming treks and trips.")
    if len(call_digits) == 10:
        call_href = "+91" + call_digits
    elif len(call_digits) == 11 and call_digits.startswith("0"):
        call_href = "+91" + call_digits[1:]
    elif call_digits.startswith("91"):
        call_href = "+" + call_digits
    else:
        call_href = "+" + call_digits if call_digits else "+917304681901"
    return {"business_phone": setting("business_phone", app.config["BUSINESS_PHONE"]),
            "call_phone": raw_call_phone, "call_phone_href": call_href,
            "whatsapp_number": whatsapp_digits or "917304681901",
            "whatsapp_url": whatsapp_url, "plan_whatsapp_url": plan_whatsapp_url,
            "business_email": setting("business_email", app.config["BUSINESS_EMAIL"]),
            "contact_emails": ["info@terrastriders.com", "booking@terrastriders.com", "terrastriders@gmail.com"],
            "contact_phones": ["7304681901", "9136600432"],
            "instagram_url": setting("instagram_url"), "facebook_url": setting("facebook_url"),
            "google_review_url": setting("google_review_url"), "office_address": setting("office_address"),
            "logo_filename": setting("logo_filename"), "destination_tree": destination_tree,
            "page_background": (lambda key: url_for("uploaded_file", filename=setting(key)) if setting(key) else "")( {
                "home":"bg_home", "weekend_treks":"bg_weekend_treks", "weekend_trips":"bg_weekend_trips",
                "backpacking_trips":"bg_backpacking_trips", "camping":"bg_camping", "campaigns":"bg_camping", "destinations":"bg_destinations",
                "contact":"bg_contact", "enquiry_page":"bg_enquiry", "destination_detail":"bg_destination_detail", "book":"bg_booking",
                "booking":"bg_booking", "custom_page":"bg_custom_page", "payment":"bg_payment"}.get(request.endpoint, "bg_home")),
            "hero_eyebrow": setting("hero_eyebrow", "WEEKENDS MADE WILDER"),
            "hero_heading": setting("hero_heading", "Leave the ordinary."),
            "hero_emphasis": setting("hero_emphasis", "Find your wild."),
            "hero_description": setting("hero_description", "Thoughtfully planned treks, camping escapes and weekend journeys from Mumbai & Pune."),
            "why_heading": setting("why_heading", "Good people."),
            "why_emphasis": setting("why_emphasis", "Great outdoors."),
            "why_description": setting("why_description", "We believe the best journeys are the ones where the planning feels easy and the memories last long after you return."),
            "footer_description": setting("footer_description", "Weekend treks, escapes and journeys that bring you closer to the outdoors."),
            "site_theme": setting("site_theme", "dark"),
            "site_font_color": setting("site_font_color", "#ffffff"),
            "site_font_size": setting("site_font_size", "16"),
            "site_heading_color": setting("site_heading_color", "#ffffff"),
            "site_heading_size": setting("site_heading_size", "48"),
            "site_body_color": setting("site_body_color", "#ffffff"),
            "site_body_size": setting("site_body_size", "16"),
            "site_nav_color": setting("site_nav_color", "#ffffff"),
            "site_nav_size": setting("site_nav_size", "13"),
            "site_button_color": setting("site_button_color", "#ffffff"),
            "site_button_size": setting("site_button_size", "14"),
            "experience_menu": build_experience_menu(active_dests),
            "music_card_width": setting("music_card_width", "100%"),
            "music_card_height": setting("music_card_height", "440") }

@app.route("/")
def home():
    all_items = get_destinations()
    with connect(CONTENT_DB) as db:
        awards = db.execute("SELECT * FROM awards WHERE active=1 ORDER BY sort_order,id").fetchall()
        upcoming_items = db.execute("""SELECT d.* FROM home_upcoming_slots s
            JOIN destinations d ON d.id=s.destination_id
            WHERE d.active=1 ORDER BY s.position LIMIT 4""").fetchall()
    if not upcoming_items:
        # Keep the fallback panel varied by category rather than filling it with
        # only the first alphabetical group when Admin has not picked slots yet.
        fallback = []
        for category in ("Weekend Trek", "Weekend Trip", "Backpacking Trip", "Camping"):
            match = next((item for item in all_items if item["category"] == category), None)
            if match:
                fallback.append(match)
        for item in all_items:
            if len(fallback) >= 4:
                break
            if item["id"] not in {chosen["id"] for chosen in fallback}:
                fallback.append(item)
        upcoming_items = fallback[:4]
    upcoming_category_counts = {
        category: sum(1 for item in all_items if item["category"] == category)
        for category in ("Weekend Trek", "Weekend Trip", "Backpacking Trip", "Camping")
    }
    active_adventure_count = sum(upcoming_category_counts.values())
    return render_template("index.html", featured=all_items[:6], upcoming_items=upcoming_items,
        upcoming_category_counts=upcoming_category_counts,
        active_adventure_count=active_adventure_count, awards=awards,
        trek_items=[x for x in all_items if x["category"] == "Weekend Trek"],
        trip_items=[x for x in all_items if x["category"] == "Weekend Trip"],
        backpacking_items=[x for x in all_items if x["category"] == "Backpacking Trip"],
        camp_items=[x for x in all_items if x["category"] == "Camping"],
        music_initial_query=setting("music_initial_query", "trending Indian travel songs"))

def render_experience_listing(title, intro, category):
    all_items = get_destinations(category)
    q = request.args.get("q", "").strip().casefold()
    state = request.args.get("state", "").strip()
    pickup_city = request.args.get("pickup_city", "").strip()
    if q:
        all_items = [x for x in all_items if q in " ".join([
            x["name"] or "", x["state"] or "", x["district"] or "",
            x["short_description"] or "", x["category"] or ""
        ]).casefold()]
    if state:
        all_items = [x for x in all_items if (x["state"] or "") == state]
    if pickup_city:
        all_items = [x for x in all_items if (x["pickup_city"] or "Mumbai") in (pickup_city, "Both")]
    states = sorted({x["state"] for x in get_destinations(category) if x["state"]})
    return render_template("listing.html", title=title, intro=intro, items=all_items,
        states=states, selected_state=state, selected_pickup=pickup_city, search_query=request.args.get("q", ""))


@app.route("/weekend-treks")
def weekend_treks():
    return render_experience_listing("Weekend Treks", "Guided escapes into the Sahyadris and beyond.", "Weekend Trek")


@app.route("/weekend-trips")
def weekend_trips():
    return render_experience_listing("Weekend Trips", "Waterfalls, forts and refreshing weekend escapes.", "Weekend Trip")


@app.route("/backpacking-trips")
def backpacking_trips():
    return render_experience_listing("Backpacking Trips", "Longer trails, immersive routes and journeys beyond the usual weekend.", "Backpacking Trip")


@app.route("/camping")
def camping():
    return render_experience_listing("Camping", "Sleep under the stars with curated campsite experiences.", "Camping")


@app.route("/campaigns")
def campaigns():
    # Backwards-compatible redirect for links saved from the previous site.
    return redirect(url_for("camping"), code=301)


@app.route("/destinations")
def destinations():
    all_items = get_destinations()
    q = request.args.get("q", "").strip().casefold()
    state = request.args.get("state", "").strip()
    pickup_city = request.args.get("pickup_city", "").strip()
    category = request.args.get("category", "").strip()
    if q:
        all_items = [x for x in all_items if q in " ".join([x["name"] or "", x["state"] or "", x["district"] or ""]).casefold()]
    if state: all_items = [x for x in all_items if (x["state"] or "") == state]
    if pickup_city: all_items = [x for x in all_items if (x["pickup_city"] or "Mumbai") in (pickup_city, "Both")]
    if category: all_items = [x for x in all_items if (x["category"] or "") == category]
    states = sorted({x["state"] for x in get_destinations() if x["state"]})
    categories = ["Weekend Trek", "Weekend Trip", "Backpacking Trip", "Camping"]
    return render_template("destinations.html", items=all_items, states=states, categories=categories,
        selected_state=state, selected_pickup=pickup_city, selected_category=category, search_query=request.args.get("q", ""))


@app.route("/reviews/submit", methods=["POST"])
def submit_review():
    if request.form.get("website", "").strip():
        return redirect(url_for("home") + "#testimonials")
    name = request.form.get("name", "").strip()[:100]
    city = request.form.get("city", "").strip()[:80]
    email = request.form.get("email", "").strip()[:254]
    review = request.form.get("review", "").strip()[:1200]
    photo = save_upload(request.files.get("photo"), "traveller")
    try:
        rating = max(1, min(5, int(request.form.get("rating", "5"))))
    except (TypeError, ValueError):
        rating = 5
    if len(name) < 2 or len(review) < 10:
        flash("Please add your name and a review of at least 10 characters.", "error")
        return redirect(url_for("home") + "#review-form")
    with connect(CONTENT_DB) as db:
        db.execute("""INSERT INTO reviews(name,city,rating,review,photo,source,review_url,active,created_at,email)
            VALUES(?,?,?,?,?,?,?,?,?,?)""", (name, city, rating, review, photo, "Website visitor", "",
            1, datetime.now().isoformat(timespec="seconds"), email))
    details = f"Name: {name}\\nCity: {city}\\nRating: {rating}/5\\nReview: {review}\\nPhoto: {'attached' if photo else 'not supplied'}"
    email_admin("New TerraStriders website review", details)
    send_customer_auto_reply("review", email, name, details)
    flash("Thank you! Your review and photo are now visible on TerraStriders.", "success")
    return redirect(url_for("home") + "#testimonials")


@app.route("/destination/<slug>")
def destination_detail(slug):
    with connect(CONTENT_DB) as db:
        item = db.execute("SELECT * FROM destinations WHERE slug=? AND active=1", (slug,)).fetchone()
    if not item: abort(404)
    return render_template("destination_detail.html", item=item)

@app.route("/page/<slug>")
def custom_page(slug):
    page = get_page(slug)
    if not page: abort(404)
    return render_template("custom_page.html", page=page)

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/enquiry")
def enquiry_page():
    return render_template("enquiry.html", now_date=date.today().isoformat())

@app.route("/enquire", methods=["POST"])
def enquire():
    data = request.form
    name, phone = data.get("name","").strip(), re.sub(r"\D","",data.get("phone",""))
    if not name or len(phone) < 10:
        flash("Please enter your name and a valid phone number.", "error")
        return redirect(request.referrer or url_for("home"))
    values = (name, phone, data.get("email","").strip(), data.get("interest",""),
              data.get("departure",""), data.get("travel_date",""),
              data.get("travellers","1"), data.get("message",""),
              datetime.now().isoformat(timespec="seconds"))
    with connect(ENQUIRY_DB) as db:
        db.execute("""INSERT INTO enquiries(name,phone,email,interest,departure,travel_date,travellers,message,created_at)
        VALUES(?,?,?,?,?,?,?,?,?)""", values)
    details = f"Name: {name}\\nPhone: {phone}\\nEmail: {values[2]}\\nInterest: {values[3]}\\nDeparture: {values[4]}\\nDate: {values[5]}\\nTravellers: {values[6]}\\nMessage: {values[7]}"
    email_admin("New TerraStriders enquiry", details)
    send_customer_auto_reply("enquiry", values[2], name, details)
    msg = f"Hello TerraStriders! My name is {name}. I would like to enquire about {values[3] or 'a trip'}. Departure: {values[4] or 'Not selected'}. Date: {values[5] or 'Flexible'}. Travellers: {values[6]}. {values[7]}"
    wa_digits = re.sub(r"\D", "", setting("business_phone", app.config["BUSINESS_PHONE"]))
    if len(wa_digits) == 10:
        wa_digits = "91" + wa_digits
    elif len(wa_digits) == 11 and wa_digits.startswith("0"):
        wa_digits = "91" + wa_digits[1:]
    return redirect("https://wa.me/" + (wa_digits or "917304681901") + "?text=" + quote(msg))

@app.route("/book/<slug>", methods=["GET","POST"])
def book(slug):
    with connect(CONTENT_DB) as db:
        item = db.execute("SELECT * FROM destinations WHERE slug=? AND active=1",(slug,)).fetchone()
    if not item: abort(404)
    if request.method == "POST":
        d=request.form
        phone=re.sub(r"\D","",d.get("phone",""))
        if not d.get("name") or len(phone)<10 or not d.get("travel_date"):
            flash("Please complete your name, phone and travel date.", "error")
            return redirect(url_for("book",slug=slug))
        try: guests=max(1,int(d.get("travellers",1)))
        except ValueError: guests=1
        amount=float(item["price"] or 0)*guests
        created_at = datetime.now().isoformat(timespec="seconds")
        with connect(BOOKING_DB) as db:
            cur=db.execute("""INSERT INTO bookings(name,phone,email,trek_name,travel_date,travellers,amount,payment_status,created_at)
            VALUES(?,?,?,?,?,?,?,'Pending Payment',?)""",(d["name"],phone,d.get("email",""),item["name"],d["travel_date"],guests,amount,created_at))
            booking_id=cur.lastrowid
            booking_ref = f"TS-{datetime.now().strftime('%Y%m%d')}-{booking_id:06d}"
            db.execute("UPDATE bookings SET booking_ref=? WHERE id=?", (booking_ref, booking_id))
        details = f"Booking ID: {booking_ref}\nName: {d['name']}\nPhone: {phone}\nEmail: {d.get('email','')}\nTrek: {item['name']}\nDate: {d['travel_date']}\nTravellers: {guests}\nAmount: INR {amount:.2f}\nStatus: Pending Payment"
        email_admin("New TerraStriders booking", details)
        send_customer_auto_reply("booking", d.get("email", "").strip(), d["name"], details)
        upi=setting("upi_id","").strip()
        pay_url=f"upi://pay?pa={quote(upi)}&pn={quote(setting('upi_name','TerraStriders'))}&am={amount:.2f}&cu=INR&tn={quote('TerraStriders booking '+booking_ref+' '+item['name'])}" if upi else ""
        return render_template("payment.html", item=item, booking_id=booking_ref, amount=amount, pay_url=pay_url,
            whatsapp="https://wa.me/"+setting("business_phone",app.config["BUSINESS_PHONE"])+"?text="+quote(f"Hello TerraStriders, I have made/attempted payment for booking {booking_ref}. Trek: {item['name']}. Date: {d['travel_date']}. Please verify my booking."))
    return render_template("booking.html",item=item)

def _totp_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _totp_code(secret, timestamp=None):
    timestamp = time.time() if timestamp is None else timestamp
    key = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8), casefold=True)
    counter = int(timestamp // 30)
    digest = hmac.new(key, struct.pack(">Q", counter), "sha1").digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7fffffff
    return f"{number % 1000000:06d}"


def _valid_totp(secret, code):
    if not secret or not re.fullmatch(r"\d{6}", code or ""):
        return False
    now = time.time()
    return any(hmac.compare_digest(_totp_code(secret, now + shift * 30), code) for shift in (-1, 0, 1))


@app.route("/admin")
def admin_login():
    # Opening the Admin entry point always requires a fresh password.
    session.pop("admin", None)
    return render_template("admin/login.html")

@app.route("/admin/login", methods=["POST"])
def admin_login_post():
    ip = (request.remote_addr or "unknown")[:64]
    cutoff = (datetime.now() - timedelta(minutes=15)).isoformat(timespec="seconds")
    with connect(CONTENT_DB) as db:
        db.execute("DELETE FROM admin_login_attempts WHERE attempted_at < ?", (cutoff,))
        attempts = db.execute("SELECT COUNT(*) FROM admin_login_attempts WHERE ip=? AND attempted_at>=?", (ip, cutoff)).fetchone()[0]
    if attempts >= 5:
        abort(429, description="Too many admin login attempts. Wait 15 minutes and try again.")
    supplied = request.form.get("password", "")
    stored_hash = setting("admin_password_hash", "")
    valid = check_password_hash(stored_hash, supplied) if stored_hash else False
    if valid:
        with connect(CONTENT_DB) as db:
            db.execute("DELETE FROM admin_login_attempts WHERE ip=?", (ip,))
        session.clear()
        secret = setting("admin_totp_secret", "")
        if not secret:
            secret = setting("admin_totp_pending_secret", "") or _totp_secret()
            with connect(CONTENT_DB) as db:
                db.execute("INSERT INTO settings(key,value) VALUES('admin_totp_pending_secret',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (secret,))
            session["admin_totp_setup"] = True
        else:
            session["admin_totp_setup"] = False
        session["admin_otp_started_at"] = time.time()
        return redirect(url_for("admin_login_otp"))
    with connect(CONTENT_DB) as db:
        db.execute("INSERT INTO admin_login_attempts(ip,attempted_at) VALUES(?,?)", (ip, datetime.now().isoformat(timespec="seconds")))
    flash("Incorrect admin password.", "error")
    return redirect(url_for("admin_login"))



@app.route("/admin/login-otp", methods=["GET", "POST"])
def admin_login_otp():
    setup = bool(session.get("admin_totp_setup"))
    secret = setting("admin_totp_pending_secret", "") if setup else setting("admin_totp_secret", "")
    started = float(session.get("admin_otp_started_at", 0) or 0)
    if not secret or time.time() - started > 600:
        session.pop("admin_totp_setup", None)
        flash("Your verification session expired. Please sign in again.", "error")
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        code = re.sub(r"\D", "", request.form.get("code", ""))
        if not _valid_totp(secret, code):
            flash("The 6-digit authenticator code is incorrect or expired.", "error")
        else:
            if setup:
                with connect(CONTENT_DB) as db:
                    db.execute("INSERT INTO settings(key,value) VALUES('admin_totp_secret',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (secret,))
                    db.execute("DELETE FROM settings WHERE key='admin_totp_pending_secret'")
            session.pop("admin_totp_setup", None)
            session.pop("admin_otp_started_at", None)
            session["admin"] = True
            session.permanent = True
            return redirect(url_for("admin_dashboard"))
    issuer = "TerraStriders Admin"
    account = "admin"
    otpauth_uri = f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"
    return render_template("admin/otp.html", phone="your authenticator app", setup=setup,
                           totp_secret=secret if setup else "", otpauth_uri=otpauth_uri)



@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    with connect(ENQUIRY_DB) as db:
        enquiries = db.execute(
            "SELECT * FROM enquiries ORDER BY id DESC LIMIT 10"
        ).fetchall()
        total = db.execute(
            "SELECT COUNT(*) FROM enquiries"
        ).fetchone()[0]

    with connect(BOOKING_DB) as db:
        bookings = db.execute(
            "SELECT * FROM bookings ORDER BY id DESC LIMIT 10"
        ).fetchall()
        booking_total = db.execute(
            "SELECT COUNT(*) FROM bookings"
        ).fetchone()[0]

    now = datetime.now()
    periods = {
        "daily": now.replace(hour=0, minute=0, second=0, microsecond=0),
        "weekly": (now - timedelta(days=now.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        ),
        "monthly": now.replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        ),
    }

    period_stats = {}
    for label, period_start in periods.items():
        with connect(ENQUIRY_DB) as db:
            enquiry_count = db.execute(
                "SELECT COUNT(*) FROM enquiries WHERE created_at >= ?",
                (period_start.isoformat(timespec="seconds"),),
            ).fetchone()[0]

        with connect(BOOKING_DB) as db:
            booking_count = db.execute(
                "SELECT COUNT(*) FROM bookings WHERE created_at >= ?",
                (period_start.isoformat(timespec="seconds"),),
            ).fetchone()[0]

        period_stats[label] = {
            "enquiries": enquiry_count,
            "bookings": booking_count,
        }

    return render_template(
        "admin/dashboard.html",
        enquiries=enquiries,
        bookings=bookings,
        total=total,
        booking_total=booking_total,
        destinations=len(get_destinations(active_only=False)),
        period_stats=period_stats,
    )


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("admin_login"))


@app.route("/admin/enquiries")
@admin_required
def admin_enquiries():
    with connect(ENQUIRY_DB) as db: rows=db.execute("SELECT * FROM enquiries ORDER BY id DESC").fetchall()
    return render_template("admin/table.html", title="Enquiries", rows=rows, kind="enquiries")

@app.route("/admin/bookings")
@admin_required
def admin_bookings():
    with connect(BOOKING_DB) as db: rows=db.execute("SELECT * FROM bookings ORDER BY id DESC").fetchall()
    return render_template("admin/table.html", title="Bookings", rows=rows, kind="bookings")

@app.route("/admin/booking-status/<int:item_id>", methods=["POST"])
@admin_required
def admin_booking_status(item_id):
    status = request.form.get("payment_status", "")
    if status not in {"Pending Payment", "Confirmed", "Cancelled"}:
        abort(400)
    with connect(BOOKING_DB) as db:
        changed = db.execute("UPDATE bookings SET payment_status=? WHERE id=?", (status, item_id)).rowcount
    if not changed:
        abort(404)
    flash("Booking status updated.", "success")
    return redirect(url_for("admin_bookings"))


@app.route("/admin/delete/<kind>/<int:item_id>", methods=["POST"])
@admin_required
def admin_delete(kind,item_id):
    path = ENQUIRY_DB if kind=="enquiries" else BOOKING_DB if kind=="bookings" else None
    if not path: abort(404)
    with connect(path) as db:
        db.execute(f"DELETE FROM {kind} WHERE id=?",(item_id,))
    flash("Record deleted.","success")
    return redirect(url_for("admin_enquiries" if kind=="enquiries" else "admin_bookings"))

@app.route("/admin/export/<kind>/<period>")
@admin_required
def admin_export(kind,period):
    path=ENQUIRY_DB if kind=="enquiries" else BOOKING_DB if kind=="bookings" else None
    if not path: abort(404)
    now=datetime.now()
    start = datetime.combine(now.date(),datetime.min.time())
    if period=="weekly": start=start-timedelta(days=now.weekday())
    elif period=="monthly": start=start.replace(day=1)
    elif period!="daily": abort(404)
    table=kind
    with connect(path) as db:
        rows=db.execute(f"SELECT * FROM {table} WHERE created_at >= ? ORDER BY id DESC",(start.isoformat(timespec="seconds"),)).fetchall()
    output=io.StringIO()
    writer=csv.writer(output)
    if rows:
        writer.writerow(rows[0].keys())
        for row in rows: writer.writerow([row[k] for k in row.keys()])
    else:
        with connect(path) as db:
            cols=db.execute(f"PRAGMA table_info({table})").fetchall()
        writer.writerow([c["name"] for c in cols])
    mem=io.BytesIO(("\ufeff"+output.getvalue()).encode("utf-8"))
    mem.seek(0)
    return send_file(mem,mimetype="text/csv",as_attachment=True,download_name=f"TerraStriders_{kind}_{period}_{now:%Y%m%d}.csv")

@app.route("/admin/upcoming", methods=["GET", "POST"])
@admin_required
def admin_upcoming():
    if request.method == "POST":
        chosen = []
        for position in range(1, 5):
            raw_id = request.form.get(f"slot_{position}", "").strip()
            if not raw_id:
                continue
            try:
                destination_id = int(raw_id)
            except ValueError:
                continue
            if destination_id not in chosen:
                chosen.append(destination_id)
        with connect(CONTENT_DB) as db:
            valid_ids = {row[0] for row in db.execute(
                "SELECT id FROM destinations WHERE active=1 AND id IN (%s)" % (",".join("?" for _ in chosen) or "NULL"),
                tuple(chosen)).fetchall()} if chosen else set()
            db.execute("DELETE FROM home_upcoming_slots")
            position = 1
            for destination_id in chosen:
                if destination_id in valid_ids and position <= 4:
                    db.execute("INSERT INTO home_upcoming_slots(position,destination_id) VALUES(?,?)",
                               (position, destination_id))
                    position += 1
        flash("Homepage upcoming treks and trips updated.", "success")
        return redirect(url_for("admin_upcoming"))
    with connect(CONTENT_DB) as db:
        selected_rows = db.execute("SELECT position,destination_id FROM home_upcoming_slots ORDER BY position").fetchall()
    selected = {row["position"]: str(row["destination_id"]) for row in selected_rows}
    return render_template("admin/upcoming.html", items=get_destinations(active_only=True), selected=selected)


@app.route("/admin/destinations")
@admin_required
def admin_destinations():
    return render_template("admin/destinations.html",items=get_destinations(active_only=False))

@app.route("/admin/destination/save",methods=["POST"])
@admin_required
def admin_destination_save():
    d=request.form
    name=d.get("name","").strip()
    if not name: flash("Destination name is required.","error"); return redirect(url_for("admin_destinations"))
    slug=re.sub(r"[^a-z0-9]+","-",d.get("slug") or name.lower()).strip("-")
    old_gallery=[]
    if d.get("id"):
        with connect(CONTENT_DB) as db:
            old=db.execute("SELECT gallery,image_url FROM destinations WHERE id=?",(d["id"],)).fetchone()
        if old:
            try: old_gallery=json.loads(old["gallery"] or "[]")
            except Exception: old_gallery=[]
    remove_photos=set(request.form.getlist("remove_photos"))
    gallery=[f for f in old_gallery if f not in remove_photos]
    for removed in (set(old_gallery)-set(gallery)):
        try: os.remove(os.path.join(UPLOAD_DIR, removed))
        except OSError: pass
    uploads=request.files.getlist("photos")
    new_gallery=[save_upload(f,"trek") for f in uploads if f and f.filename]
    gallery=gallery+new_gallery
    image_file=save_upload(request.files.get("cover_photo"),"cover")
    image_url=("/uploads/"+image_file) if image_file else d.get("image_url","")
    fields=(name,d.get("state",""),d.get("category","Destination"),slug,d.get("short_description",""),d.get("history",""),
            d.get("itinerary",""),d.get("inclusions",""),d.get("exclusions",""),float(d.get("price") or 0),
            d.get("duration",""),d.get("difficulty",""),image_url,1 if d.get("active") else 0,
            d.get("district",""),d.get("pickup_city","Mumbai"),json.dumps(gallery))
    with connect(CONTENT_DB) as db:
        if d.get("id"):
            db.execute("""UPDATE destinations SET name=?,state=?,category=?,slug=?,short_description=?,history=?,itinerary=?,inclusions=?,exclusions=?,price=?,duration=?,difficulty=?,image_url=?,active=?,district=?,pickup_city=?,gallery=? WHERE id=?""",fields+(d["id"],))
        else:
            db.execute("""INSERT INTO destinations(name,state,category,slug,short_description,history,itinerary,inclusions,exclusions,price,duration,difficulty,image_url,active,district,pickup_city,gallery)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",fields)
    flash("Adventure saved. Uploaded photos are stored with the project data.","success")
    return redirect(url_for("admin_destinations"))

@app.route("/admin/destination/delete/<int:item_id>",methods=["POST"])
@admin_required
def admin_destination_delete(item_id):
    with connect(CONTENT_DB) as db: db.execute("DELETE FROM destinations WHERE id=?",(item_id,))
    flash("Destination deleted.","success")
    return redirect(url_for("admin_destinations"))

@app.route("/admin/pages")
@admin_required
def admin_pages():
    with connect(CONTENT_DB) as db: pages=db.execute("SELECT * FROM pages ORDER BY id").fetchall()
    return render_template("admin/pages.html",pages=pages)

@app.route("/admin/page/save",methods=["POST"])
@admin_required
def admin_page_save():
    d=request.form
    title=d.get("title","").strip()
    slug=re.sub(r"[^a-z0-9]+","-",d.get("slug") or title.lower()).strip("-")
    if not title or not slug: flash("Page title is required.","error"); return redirect(url_for("admin_pages"))
    with connect(CONTENT_DB) as db:
        if d.get("id"):
            db.execute("UPDATE pages SET title=?,slug=?,intro=?,body=?,active=? WHERE id=?",
                       (title,slug,d.get("intro",""),d.get("body",""),1 if d.get("active") else 0,d["id"]))
        else:
            db.execute("INSERT INTO pages(title,slug,intro,body,active) VALUES(?,?,?,?,?)",
                       (title,slug,d.get("intro",""),d.get("body",""),1 if d.get("active") else 0))
    flash("Page saved. Open /page/"+slug+" to view it.","success")
    return redirect(url_for("admin_pages"))

@app.route("/admin/page/delete/<int:item_id>",methods=["POST"])
@admin_required
def admin_page_delete(item_id):
    with connect(CONTENT_DB) as db: db.execute("DELETE FROM pages WHERE id=?",(item_id,))
    flash("Page deleted.","success")
    return redirect(url_for("admin_pages"))

@app.route("/admin/settings",methods=["GET","POST"])
@admin_required
def admin_settings():
    if request.method=="POST":
        with connect(CONTENT_DB) as db:
            for key in ("upi_id","upi_name","business_phone","call_phone","business_email","instagram_url","facebook_url","google_review_url","office_address",
                        "hero_eyebrow","hero_heading","hero_emphasis","hero_description","why_heading","why_emphasis","why_description","footer_description",
                        "site_theme","site_font_color","site_font_size","site_heading_color","site_heading_size","site_body_color","site_body_size","site_nav_color","site_nav_size","site_button_color","site_button_size",
                        "music_card_width","music_card_height","music_initial_query","notification_email","google_place_id",
                        "auto_reply_enquiry_subject","auto_reply_enquiry_body","auto_reply_booking_subject","auto_reply_booking_body",
                        "auto_reply_review_subject","auto_reply_review_body"):
                db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,request.form.get(key,"").strip()))
            music_width = request.form.get("music_card_width", "100%")
            if music_width not in {"100%", "90%", "80%", "720px", "900px"}: music_width = "100%"
            try: music_height = str(max(320, min(900, int(request.form.get("music_card_height", "440")))))
            except (TypeError, ValueError): music_height = "440"
            for key, value in (("music_card_width", music_width), ("music_card_height", music_height), ("music_initial_query", request.form.get("music_initial_query", "trending Indian travel songs")[:100])):
                db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
            logo=save_upload(request.files.get("logo"),"logo")
            if logo: db.execute("INSERT INTO settings(key,value) VALUES('logo_filename',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(logo,))
            for page_key in ("home", "weekend_treks", "weekend_trips", "backpacking_trips", "camping", "destinations", "contact", "enquiry", "destination_detail", "booking", "custom_page", "payment"):
                uploaded = save_upload(request.files.get("background_" + page_key), "background_" + page_key)
                if uploaded:
                    db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", ("bg_" + page_key, uploaded))
        flash("Settings saved.","success")
        return redirect(url_for("admin_settings"))
    keys=("business_email","instagram_url","facebook_url","google_review_url","office_address","hero_eyebrow","hero_heading","hero_emphasis","hero_description","why_heading","why_emphasis","why_description","footer_description","site_theme","site_font_color","site_font_size","site_heading_color","site_heading_size","site_body_color","site_body_size","site_nav_color","site_nav_size","site_button_color","site_button_size","music_card_width","music_card_height","music_initial_query","notification_email","google_place_id",
          "auto_reply_enquiry_subject","auto_reply_enquiry_body","auto_reply_booking_subject","auto_reply_booking_body",
          "auto_reply_review_subject","auto_reply_review_body")
    defaults={"music_card_width":"100%","music_card_height":"440","music_initial_query":"trending Indian travel songs","site_theme":"dark","site_font_color":"#ffffff","site_font_size":"16","site_heading_color":"#ffffff","site_heading_size":"48","site_body_color":"#ffffff","site_body_size":"16","site_nav_color":"#ffffff","site_nav_size":"13","site_button_color":"#ffffff","site_button_size":"14"}
    values={key:setting(key,defaults.get(key,"")) for key in keys}
    values.update(upi_id=setting("upi_id"),upi_name=setting("upi_name","TerraStriders"),business_phone=setting("business_phone",app.config["BUSINESS_PHONE"]),call_phone=setting("call_phone","7304681901"))
    values["notification_email"] = setting("notification_email", setting("business_email", app.config["BUSINESS_EMAIL"]))
    for k, default in {
        "auto_reply_enquiry_subject":"We received your enquiry — TerraStriders",
        "auto_reply_enquiry_body":"Hi {name},\\n\\nThank you for your enquiry. Our team will contact you soon.\\n\\nTeam TerraStriders.",
        "auto_reply_booking_subject":"We received your booking — TerraStriders",
        "auto_reply_booking_body":"Hi {name},\\n\\nThank you for your booking. Our team will review the details and contact you shortly.\\n\\nTeam TerraStriders.",
        "auto_reply_review_subject":"Thank you for your review — TerraStriders",
        "auto_reply_review_body":"Hi {name},\\n\\nThank you for sharing your experience with TerraStriders. We appreciate it!\\n\\nTeam TerraStriders."
    }.items():
        values[k] = setting(k, default)
    values["smtp_configured"] = bool(app.config["SMTP_HOST"] and app.config["SMTP_FROM"])
    values["google_configured"] = bool(app.config["GOOGLE_MAPS_API_KEY"] and (values.get("google_place_id") or app.config["GOOGLE_PLACE_ID"]))
    values["google_place_id"] = values.get("google_place_id") or app.config["GOOGLE_PLACE_ID"]
    return render_template("admin/settings.html",**values)

@app.route("/admin/awards")
@admin_required
def admin_awards():
    with connect(CONTENT_DB) as db:
        rows = db.execute("SELECT * FROM awards ORDER BY sort_order,id").fetchall()
    return render_template("admin/awards.html", rows=rows)

@app.route("/admin/awards/save", methods=["POST"])
@admin_required
def admin_award_save():
    d=request.form
    title=d.get("title", "").strip()
    if not title:
        flash("Award / coverage title is required.", "error")
        return redirect(url_for("admin_awards"))
    image=save_upload(request.files.get("image"), "award") or d.get("existing_image", "")
    try: order=int(d.get("sort_order", 0))
    except ValueError: order=0
    values=(title,d.get("organisation", ""),d.get("description", ""),image,d.get("link", ""),1 if d.get("active") else 0,order)
    with connect(CONTENT_DB) as db:
        if d.get("id"):
            db.execute("UPDATE awards SET title=?,organisation=?,description=?,image=?,link=?,active=?,sort_order=? WHERE id=?", values+(d["id"],))
        else:
            db.execute("INSERT INTO awards(title,organisation,description,image,link,active,sort_order,created_at) VALUES(?,?,?,?,?,?,?,?)", values+(datetime.now().isoformat(timespec="seconds"),))
    flash("Award / press item saved.", "success")
    return redirect(url_for("admin_awards"))

@app.route("/admin/awards/delete/<int:item_id>", methods=["POST"])
@admin_required
def admin_award_delete(item_id):
    with connect(CONTENT_DB) as db:
        db.execute("DELETE FROM awards WHERE id=?", (item_id,))
    flash("Award / press item deleted.", "success")
    return redirect(url_for("admin_awards"))

@app.route("/admin/reviews")
@admin_required
def admin_reviews():
    with connect(CONTENT_DB) as db: rows=db.execute("SELECT * FROM reviews ORDER BY created_at DESC, id DESC").fetchall()
    return render_template("admin/reviews.html", rows=rows)

@app.route("/admin/reviews/save", methods=["POST"])
@admin_required
def admin_review_save():
    d=request.form; photo=save_upload(request.files.get("photo"),"review") or d.get("existing_photo","")
    with connect(CONTENT_DB) as db:
        if d.get("id"):
            db.execute("UPDATE reviews SET name=?,city=?,rating=?,review=?,photo=?,source=?,review_url=?,active=? WHERE id=?",
                (d.get("name",""),d.get("city",""),max(1,min(5,int(d.get("rating",5)))),d.get("review",""),photo,d.get("source","Website"),d.get("review_url",""),1 if d.get("active") else 0,d["id"]))
        else:
            db.execute("INSERT INTO reviews(name,city,rating,review,photo,source,review_url,active,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (d.get("name",""),d.get("city",""),max(1,min(5,int(d.get("rating",5)))),d.get("review",""),photo,d.get("source","Website"),d.get("review_url",""),1 if d.get("active") else 0,datetime.now().isoformat(timespec="seconds")))
    flash("Review saved.","success"); return redirect(url_for("admin_reviews"))

@app.route("/admin/reviews/delete/<int:item_id>", methods=["POST"])
@admin_required
def admin_review_delete(item_id):
    with connect(CONTENT_DB) as db: db.execute("DELETE FROM reviews WHERE id=?",(item_id,))
    flash("Review deleted.","success"); return redirect(url_for("admin_reviews"))

@app.route("/sitemap.xml")
def sitemap_xml():
    from flask import Response
    site_root = os.environ.get("SITE_URL", request.url_root).rstrip("/")
    urls = [site_root + url_for("home"), site_root + url_for("weekend_treks"),
            site_root + url_for("weekend_trips"), site_root + url_for("backpacking_trips"),
            site_root + url_for("camping"), site_root + url_for("destinations"),
            site_root + url_for("contact"), site_root + url_for("enquiry_page")]
    with connect(CONTENT_DB) as db:
        slugs = db.execute("SELECT slug FROM destinations WHERE active=1 ORDER BY name").fetchall()
        pages = db.execute("SELECT slug FROM pages WHERE active=1").fetchall()
    urls.extend(site_root + url_for("destination_detail", slug=row["slug"]) for row in slugs)
    urls.extend(site_root + url_for("custom_page", slug=row["slug"]) for row in pages if row["slug"] not in ("home", "weekend-treks", "weekend-trips", "contact-us"))
    body = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join('<url><loc>' + __import__('html').escape(u) + '</loc></url>' for u in urls) + '</urlset>'
    return Response(body, mimetype="application/xml")

@app.route("/robots.txt")
def robots_txt():
    from flask import Response
    site_root = os.environ.get("SITE_URL", request.url_root).rstrip("/")
    return Response("User-agent: *\nAllow: /\nDisallow: /admin\nSitemap: " + site_root + "/sitemap.xml\n", mimetype="text/plain")

@app.errorhandler(404)
def not_found(e): return render_template("404.html"),404

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "0") == "1")

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)

app = Flask(__name__)


@app.before_request
def remove_tracking_parameters():
    """Redirect URLs without tracking parameters while preserving functional query parameters."""
    tracking_names = {
        "gclid", "dclid", "fbclid", "msclkid", "twclid", "yclid",
        "ref_src", "mc_cid", "mc_eid", "_ga",
    }
    tracking_sources = {"chatgpt", "openai", "chat.openai.com"}
    kept_params = [
        (key, value)
        for key, value in request.args.items(multi=True)
        if not key.lower().startswith("utm_")
        and key.lower() not in tracking_names
        and not (key.lower() == "source" and value.strip().lower() in tracking_sources)
    ]

    if len(kept_params) != len(list(request.args.items(multi=True))):
        clean_url = request.path
        if kept_params:
            clean_url += "?" + urlencode(kept_params)
        return redirect(clean_url, code=302)
# Trust one reverse proxy only when explicitly enabled (Render deployment).
if os.environ.get("TRUST_PROXY", "0") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
_configured_secret = os.environ.get("FLASK_SECRET_KEY", "").strip()
if os.environ.get("FLASK_ENV", "").lower() == "production" and len(_configured_secret) < 32:
    raise RuntimeError("Production requires FLASK_SECRET_KEY with at least 32 characters.")
app.secret_key = _configured_secret or os.urandom(32)
app.config["ADMIN_PASSWORD"] = os.environ.get("ADMIN_PASSWORD", "").strip()
app.config["SMTP_HOST"] = os.environ.get("SMTP_HOST", "")
app.config["SMTP_PORT"] = int(os.environ.get("SMTP_PORT", "587"))
app.config["SMTP_USERNAME"] = os.environ.get("SMTP_USERNAME", "")
app.config["SMTP_PASSWORD"] = os.environ.get("SMTP_PASSWORD", "")
app.config["SMTP_FROM"] = os.environ.get("SMTP_FROM", os.environ.get("SMTP_USERNAME", ""))
app.config["SMTP_USE_TLS"] = os.environ.get("SMTP_USE_TLS", "1") == "1"
app.config["GOOGLE_MAPS_API_KEY"] = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
app.config["GOOGLE_PLACE_ID"] = os.environ.get("GOOGLE_PLACE_ID", "").strip()
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "1" if os.environ.get("FLASK_ENV", "").lower() == "production" else "0") == "1"
app.config["BUSINESS_PHONE"] = "917304681901"
app.config["BUSINESS_EMAIL"] = "info@terrastriders.com"
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

ENQUIRY_DB = os.path.join(DATA_DIR, "enquiries.db")
BOOKING_DB = os.path.join(DATA_DIR, "bookings.db")
CONTENT_DB = os.path.join(DATA_DIR, "content.db")

def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


def send_site_email(to_address, subject, body):
    if not to_address or not app.config["SMTP_HOST"] or not app.config["SMTP_FROM"]:
        app.logger.info("Email not sent: SMTP or recipient is not configured.")
        return False
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = app.config["SMTP_FROM"]
    message["To"] = to_address
    message.set_content(body)
    try:
        with smtplib.SMTP(app.config["SMTP_HOST"], app.config["SMTP_PORT"], timeout=20) as server:
            if app.config["SMTP_USE_TLS"]:
                server.starttls()
            if app.config["SMTP_USERNAME"]:
                server.login(app.config["SMTP_USERNAME"], app.config["SMTP_PASSWORD"])
            server.send_message(message)
        return True
    except Exception:
        app.logger.exception("Transactional email delivery failed.")
        return False


def email_admin(subject, body):
    recipients = setting("notification_email", setting("business_email", app.config["BUSINESS_EMAIL"]))
    for address in [x.strip() for x in recipients.split(",") if x.strip()]:
        send_site_email(address, subject, body)


def send_customer_auto_reply(form_type, email, name, details):
    subject_key = "auto_reply_" + form_type + "_subject"
    body_key = "auto_reply_" + form_type + "_body"
    subject = setting(subject_key, "We received your message — TerraStriders")
    body = setting(body_key, "Hi {name},\\n\\nThank you for contacting TerraStriders. We received your {form_type}.\\n\\nTeam TerraStriders.")
    try:
        body = body.format(name=name, form_type=form_type, details=details)
        subject = subject.format(name=name)
    except (KeyError, ValueError):
        body = body.replace("{name}", name).replace("{form_type}", form_type).replace("{details}", details)
    send_site_email(email, subject, body)

def init_db():
    with connect(ENQUIRY_DB) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS enquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT NOT NULL,
            email TEXT, interest TEXT, departure TEXT, travel_date TEXT, travellers INTEGER,
            message TEXT, created_at TEXT NOT NULL, status TEXT DEFAULT 'New')""")
    with connect(BOOKING_DB) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT NOT NULL,
            email TEXT, trek_name TEXT NOT NULL, travel_date TEXT NOT NULL, travellers INTEGER,
            amount REAL DEFAULT 0, payment_status TEXT DEFAULT 'Pending Payment',
            payment_reference TEXT, created_at TEXT NOT NULL, booking_ref TEXT)""")
        booking_cols = {r[1] for r in db.execute("PRAGMA table_info(bookings)").fetchall()}
        if "booking_ref" not in booking_cols:
            db.execute("ALTER TABLE bookings ADD COLUMN booking_ref TEXT")
        if "payment_reference" not in booking_cols:
            db.execute("ALTER TABLE bookings ADD COLUMN payment_reference TEXT")
        # Backfill stable public references for bookings created by older versions.
        for old in db.execute("SELECT id, created_at FROM bookings WHERE booking_ref IS NULL OR booking_ref='' ").fetchall():
            day = re.sub(r"\D", "", (old["created_at"] or ""))[:8] or datetime.now().strftime("%Y%m%d")
            db.execute("UPDATE bookings SET booking_ref=? WHERE id=?", (f"TS-{day}-{old['id']:06d}", old["id"]))
    with connect(CONTENT_DB) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS destinations (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, state TEXT NOT NULL,
            category TEXT DEFAULT 'Destination', slug TEXT UNIQUE NOT NULL,
            short_description TEXT, history TEXT, itinerary TEXT, inclusions TEXT,
            exclusions TEXT, price REAL DEFAULT 0, duration TEXT, difficulty TEXT,
            image_url TEXT, active INTEGER DEFAULT 1)""")
        # Additive migrations keep existing content intact.
        cols = {r[1] for r in db.execute("PRAGMA table_info(destinations)").fetchall()}
        for col, typ in (("district", "TEXT DEFAULT ''"), ("pickup_city", "TEXT DEFAULT 'Mumbai'"), ("gallery", "TEXT DEFAULT '[]'")):
            if col not in cols: db.execute(f"ALTER TABLE destinations ADD COLUMN {col} {typ}")
        db.execute("""CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, city TEXT, rating INTEGER DEFAULT 5,
            review TEXT NOT NULL, photo TEXT, source TEXT DEFAULT 'Website', review_url TEXT DEFAULT '',
            active INTEGER DEFAULT 1, created_at TEXT NOT NULL)""")
        review_cols = {r[1] for r in db.execute("PRAGMA table_info(reviews)").fetchall()}
        if "email" not in review_cols:
            db.execute("ALTER TABLE reviews ADD COLUMN email TEXT DEFAULT ''")
        db.execute("""CREATE TABLE IF NOT EXISTS awards (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, organisation TEXT DEFAULT '',
            description TEXT DEFAULT '', image TEXT DEFAULT '', link TEXT DEFAULT '',
            active INTEGER DEFAULT 0, sort_order INTEGER DEFAULT 0, created_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, slug TEXT UNIQUE NOT NULL,
            intro TEXT, body TEXT, active INTEGER DEFAULT 1)""")
        db.execute("""CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS admin_login_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ip TEXT NOT NULL, attempted_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS home_upcoming_slots (
            position INTEGER PRIMARY KEY CHECK(position BETWEEN 1 AND 4),
            destination_id INTEGER NOT NULL UNIQUE)""")
        if db.execute("SELECT COUNT(*) FROM destinations").fetchone()[0] == 0:
            seed = [
            ("Kalsubai Peak","Maharashtra","Weekend Trek","kalsubai","Summit the highest peak in Maharashtra with panoramic Sahyadri views.","Kalsubai is widely known as the highest peak in Maharashtra and is associated with local village traditions and the Kalsubai temple near the summit.","Day 1: Depart Mumbai/Pune overnight. Early morning trek via the established trail. Reach the summit, enjoy the views, descend and return.","Transport as selected, trek leader, basic first aid, meals as specified in final itinerary.","Personal expenses, meals not specified, insurance, anything not listed in inclusions.",1499,"1 Day","Moderate","",1),
            ("Harishchandragad","Maharashtra","Weekend Trek","harishchandragad","Ancient hill fort, dramatic cliffs and the famous Konkan Kada viewpoint.","Harishchandragad is a historic hill fort in the Western Ghats, with temples and structures reflecting its long regional history.","Day 1: Depart overnight. Trek through the selected route, explore the fort and viewpoints, descend and return.","Trip coordinator, trek leader, basic first aid and inclusions stated in final itinerary.","Personal expenses, insurance and items not explicitly included.",1799,"1N/1D","Moderate to Difficult","",1),
            ("Harihar Fort","Maharashtra","Weekend Trek","harihar-fort","A memorable climb up steep rock-cut steps to a historic fort.","Harihar Fort is known for its distinctive rock-cut stairway and strategic location in the Trimbakeshwar range.","Overnight departure, morning ascent, fort exploration, descent and return as per final trip schedule.","Trek leader, coordination, first aid and listed meals/transport.","Personal expenses, insurance and unlisted items.",1699,"1 Day","Difficult","",1),
            ("Ratangad Fort","Maharashtra","Weekend Trek","ratangad","A classic Sahyadri fort trek with rugged landscapes and seasonal greenery.","Ratangad is a historic fort in the Sahyadri range, associated with the region's Maratha-era fort network.","Overnight departure, village approach, trek to fort, exploration and return.","Trip coordination, trek leader and inclusions in confirmed itinerary.","Personal expenses, insurance and unlisted items.",1699,"1N/1D","Moderate","",1),
            ("Rajmachi","Maharashtra","Weekend Trip","rajmachi","Twin forts, forest trails and a scenic weekend escape.","Rajmachi comprises the historic Shrivardhan and Manaranjan forts overlooking the Bor Ghat trade route.","Travel from Mumbai/Pune, village walk or approved vehicle access, fort visit and return.","Coordinator, trek leader and inclusions stated in final itinerary.","Personal expenses and unlisted items.",1499,"1N/1D","Easy to Moderate","",1),
            ("Devkund Waterfall","Maharashtra","Weekend Trip","devkund-waterfall","A beautiful forest walk to a spectacular waterfall setting.","Devkund is a waterfall destination near Bhira in the Sahyadri region. Access and safety rules can change seasonally.","Travel to base village, guided forest walk, waterfall visit subject to local permissions, return.","Local coordination, trek leader and listed inclusions.","Personal expenses, insurance and unlisted items.",1599,"1 Day","Moderate","",1),
            ("Sandhan Valley","Maharashtra","Camping","sandhan-valley","A dramatic canyon adventure with camping options.","Sandhan Valley is a narrow rock gorge in the Sahyadri mountains, popular for guided adventure routes.","Travel to base village, guided valley route, campsite stay where included, return as per package.","Guide, campsite and meals only as specified in selected package.","Personal expenses, personal gear, insurance and unlisted items.",2499,"1N/2D","Difficult","",1),
            ]
            db.executemany("""INSERT INTO destinations
            (name,state,category,slug,short_description,history,itinerary,inclusions,exclusions,price,duration,difficulty,image_url,active)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", seed)
        if db.execute("SELECT COUNT(*) FROM pages").fetchone()[0] == 0:
            db.executemany("INSERT INTO pages(title,slug,intro,body,active) VALUES(?,?,?,?,1)", [
                ("Home","home","Find your next escape with TerraStriders.","TerraStriders brings people closer to the outdoors through thoughtfully planned treks, weekend trips and camping experiences departing from Mumbai and Pune. Our goal is to make every journey memorable, organised and welcoming.",),
                ("Weekend Treks","weekend-treks","Step away from the routine and into the mountains.","Explore guided weekend treks across Maharashtra and beyond. Trip dates, route, difficulty and inclusions are confirmed on each package page.",),
                ("Weekend Trips","weekend-trips","Short breaks, big memories.","Discover waterfalls, forts, nature escapes and camping experiences with departures from Mumbai and Pune.",),
                ("Campaigns","campaigns","Seasonal journeys and special experiences.","See our limited-period adventures, seasonal departures and group experiences. Contact us for current availability.",),
                ("Contact Us","contact-us","We would love to help plan your next journey.","Office: Near Subhash Lane, near Rani Baug, Byculla East, Ghodapdeo, M-33. Phone: 7304681901. Email: TerraStriders@gmail.com.",)
            ])
        # Category migration for the current TerraStriders navigation.
        # Earlier "Camping" records become Backpacking Trips; earlier "Campaign"
        # records become Camping. The original rows and all other fields remain intact.
        db.execute("UPDATE destinations SET category='Backpacking Trip' WHERE lower(trim(category))='camping'")
        db.execute("UPDATE destinations SET category='Camping' WHERE lower(trim(category)) IN ('campaign','campaigns')")

        defaults = {
            "upi_id":"", "upi_name":"TerraStriders", "business_phone":"917304681901", "call_phone":"7304681901",
            "business_email":"info@terrastriders.com", "notification_email":"booking@terrastriders.com", "instagram_url":"", "facebook_url":"",
            "google_review_url":"", "office_address":"Near Subhash Lane, near Rani Baug, Byculla East, Ghodapdeo, M-33",
            "logo_filename":"", "bg_home":"", "bg_weekend_treks":"", "bg_weekend_trips":"", "bg_backpacking_trips":"", "bg_camping":"", "bg_destinations":"", "bg_contact":"", "bg_enquiry":"", "bg_destination_detail":"", "bg_booking":"", "bg_custom_page":"", "bg_payment":"", "hero_eyebrow":"WEEKENDS MADE WILDER",
            "hero_heading":"Leave the ordinary.", "hero_emphasis":"Find your wild.",
            "hero_description":"Thoughtfully planned treks, camping escapes and weekend journeys from Mumbai & Pune.",
            "why_heading":"Good people.", "why_emphasis":"Great outdoors.",
            "why_description":"We believe the best journeys are the ones where the planning feels easy and the memories last long after you return.",
            "footer_description":"Weekend treks, escapes and journeys that bring you closer to the outdoors."
        }
        for k,v in defaults.items():
            db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(k,v))

        # Preserve settings names used by the earlier version of the project.
        old_address = db.execute("SELECT value FROM settings WHERE key='business_address'").fetchone()
        if old_address and old_address[0]:
            db.execute("UPDATE settings SET value=? WHERE key='office_address' AND (value='' OR value=?)",
                       (old_address[0], defaults["office_address"]))
        old_logo = db.execute("SELECT value FROM settings WHERE key='logo_path'").fetchone()
        current_logo = db.execute("SELECT value FROM settings WHERE key='logo_filename'").fetchone()
        if old_logo and old_logo[0] and (not current_logo or not current_logo[0]):
            candidate = os.path.basename(old_logo[0])
            if candidate and os.path.isfile(os.path.join(UPLOAD_DIR, candidate)):
                db.execute("UPDATE settings SET value=? WHERE key='logo_filename'", (candidate,))

        # Migrate the previous gallery table into the JSON gallery field used by
        # the current editor, without deleting the original photo records.
        existing_tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "destination_photos" in existing_tables:
            for row in db.execute("SELECT destination_id, filename FROM destination_photos ORDER BY sort_order,id").fetchall():
                dest = db.execute("SELECT gallery FROM destinations WHERE id=?", (row[0],)).fetchone()
                if dest:
                    try: gallery = json.loads(dest[0] or "[]")
                    except (TypeError, ValueError): gallery = []
                    if row[1] and row[1] not in gallery:
                        gallery.append(row[1])
                        db.execute("UPDATE destinations SET gallery=? WHERE id=?", (json.dumps(gallery), row[0]))

        # Carry forward testimonials if the older database contains any.
        if "testimonials" in existing_tables:
            old_reviews = db.execute("SELECT customer_name,designation,review,photo_url,rating,active,created_at FROM testimonials").fetchall()
            for row in old_reviews:
                already = db.execute("SELECT 1 FROM reviews WHERE name=? AND review=? LIMIT 1", (row[0], row[2])).fetchone()
                if not already:
                    db.execute("INSERT INTO reviews(name,city,rating,review,photo,source,active,created_at) VALUES(?,?,?,?,?,?,?,?)",
                               (row[0] or "Traveller", row[1] or "", row[4] or 5, row[2] or "", row[3] or "", "Previous testimonials", row[5] if row[5] is not None else 1, row[6] or datetime.now().isoformat(timespec="seconds")))

        # The environment password is only the initial bootstrap password. After
        # setup, the salted hash in SQLite is authoritative and can be reset by OTP.
        existing_admin_hash = db.execute("SELECT value FROM settings WHERE key='admin_password_hash'").fetchone()
        if not existing_admin_hash:
            if not app.config["ADMIN_PASSWORD"]:
                raise RuntimeError("Set a unique ADMIN_PASSWORD in .env before first run; the application will not create a default admin password.")
            db.execute("INSERT INTO settings(key,value) VALUES('admin_password_hash',?)",
                       (generate_password_hash(app.config["ADMIN_PASSWORD"]),))

init_db()

@app.template_filter("from_json")
def from_json_filter(value):
    try: return json.loads(value or "[]")
    except (TypeError, ValueError): return []

def setting(key, default=""):
    with connect(CONTENT_DB) as db:
        row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default

def get_destinations(category=None, active_only=True):
    with connect(CONTENT_DB) as db:
        sql = "SELECT * FROM destinations"
        clauses, params = [], []
        if active_only: clauses.append("active=1")
        if category:
            clauses.append("category=?"); params.append(category)
        if clauses: sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY state,name"
        return db.execute(sql, params).fetchall()

def get_page(slug):
    with connect(CONTENT_DB) as db:
        return db.execute("SELECT * FROM pages WHERE slug=? AND active=1", (slug,)).fetchone()

def save_upload(file, prefix="image"):
    if not file or not file.filename: return ""
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}: return ""
    filename = f"{prefix}_{uuid.uuid4().hex}{ext}"
    file.save(os.path.join(UPLOAD_DIR, filename))
    return filename

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

@app.before_request
def csrf_protect():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    if request.method == "POST":
        submitted = request.form.get("csrf_token", "")
        expected = session.get("_csrf_token", "")
        if not submitted or not expected or not hmac.compare_digest(submitted, expected):
            abort(400, description="The form security token is missing or expired. Refresh the page and try again.")


@app.context_processor
def inject_csrf_token():
    return {"csrf_token": session.get("_csrf_token", "")}


@app.after_request
def add_security_headers(response):
    # Defense-in-depth headers; HTTPS/HSTS is enabled only on secure requests.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.path.startswith("/admin"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


def build_experience_menu(items):
    categories = {
        "Weekend Treks": "Weekend Trek",
        "Weekend Trips": "Weekend Trip",
        "Backpacking Trips": "Backpacking Trip",
        "Camping": "Camping",
    }
    result = {}
    for label, db_category in categories.items():
        city_groups = {"Mumbai": [], "Pune": []}
        for item in items:
            if (item["category"] or "").casefold() != db_category.casefold():
                continue
            city = (item["pickup_city"] or "Mumbai").strip()
            if city.casefold() == "both":
                city_groups["Mumbai"].append(item)
                city_groups["Pune"].append(item)
            elif city in city_groups:
                city_groups[city].append(item)
        result[label] = {city: sorted(rows, key=lambda row: row["name"].casefold())
                         for city, rows in city_groups.items() if rows}
    return result


@app.context_processor
def inject_globals():
    # Fetch once, then build the state -> category -> destination menu from
    # published records only. Admin edits therefore appear in the menu immediately.
    active_dests = get_destinations(active_only=True)
    tree = {}
    for item in active_dests:
        state = (item["state"] or "Other").strip() or "Other"
        category = (item["category"] or "Destination").strip() or "Destination"
        tree.setdefault(state, {}).setdefault(category, []).append(item)
    destination_tree = {
        state: {cat: sorted(items, key=lambda x: x["name"].casefold())
                for cat, items in sorted(cats.items(), key=lambda pair: pair[0].casefold())}
        for state, cats in sorted(tree.items(), key=lambda pair: pair[0].casefold())
    }
    raw_call_phone = setting("call_phone", "7304681901")
    call_digits = re.sub(r"\D", "", raw_call_phone)
    raw_whatsapp_phone = setting("business_phone", app.config["BUSINESS_PHONE"])
    whatsapp_digits = re.sub(r"\D", "", raw_whatsapp_phone)
    if len(whatsapp_digits) == 10:
        whatsapp_digits = "91" + whatsapp_digits
    elif len(whatsapp_digits) == 11 and whatsapp_digits.startswith("0"):
        whatsapp_digits = "91" + whatsapp_digits[1:]
    whatsapp_url = "https://wa.me/" + (whatsapp_digits or "917304681901")
    plan_whatsapp_url = whatsapp_url + "?text=" + quote("Hello TerraStriders! I would like to plan my next escape. Please share your upcoming treks and trips.")
    if len(call_digits) == 10:
        call_href = "+91" + call_digits
    elif len(call_digits) == 11 and call_digits.startswith("0"):
        call_href = "+91" + call_digits[1:]
    elif call_digits.startswith("91"):
        call_href = "+" + call_digits
    else:
        call_href = "+" + call_digits if call_digits else "+917304681901"
    return {"business_phone": setting("business_phone", app.config["BUSINESS_PHONE"]),
            "call_phone": raw_call_phone, "call_phone_href": call_href,
            "whatsapp_number": whatsapp_digits or "917304681901",
            "whatsapp_url": whatsapp_url, "plan_whatsapp_url": plan_whatsapp_url,
            "business_email": setting("business_email", app.config["BUSINESS_EMAIL"]),
            "contact_emails": ["info@terrastriders.com", "booking@terrastriders.com", "terrastriders@gmail.com"],
            "contact_phones": ["7304681901", "9136600432"],
            "instagram_url": setting("instagram_url"), "facebook_url": setting("facebook_url"),
            "google_review_url": setting("google_review_url"), "office_address": setting("office_address"),
            "logo_filename": setting("logo_filename"), "destination_tree": destination_tree,
            "page_background": (lambda key: url_for("uploaded_file", filename=setting(key)) if setting(key) else "")( {
                "home":"bg_home", "weekend_treks":"bg_weekend_treks", "weekend_trips":"bg_weekend_trips",
                "backpacking_trips":"bg_backpacking_trips", "camping":"bg_camping", "campaigns":"bg_camping", "destinations":"bg_destinations",
                "contact":"bg_contact", "enquiry_page":"bg_enquiry", "destination_detail":"bg_destination_detail", "book":"bg_booking",
                "booking":"bg_booking", "custom_page":"bg_custom_page", "payment":"bg_payment"}.get(request.endpoint, "bg_home")),
            "hero_eyebrow": setting("hero_eyebrow", "WEEKENDS MADE WILDER"),
            "hero_heading": setting("hero_heading", "Leave the ordinary."),
            "hero_emphasis": setting("hero_emphasis", "Find your wild."),
            "hero_description": setting("hero_description", "Thoughtfully planned treks, camping escapes and weekend journeys from Mumbai & Pune."),
            "why_heading": setting("why_heading", "Good people."),
            "why_emphasis": setting("why_emphasis", "Great outdoors."),
            "why_description": setting("why_description", "We believe the best journeys are the ones where the planning feels easy and the memories last long after you return."),
            "footer_description": setting("footer_description", "Weekend treks, escapes and journeys that bring you closer to the outdoors."),
            "site_theme": setting("site_theme", "dark"),
            "site_font_color": setting("site_font_color", "#ffffff"),
            "site_font_size": setting("site_font_size", "16"),
            "site_heading_color": setting("site_heading_color", "#ffffff"),
            "site_heading_size": setting("site_heading_size", "48"),
            "site_body_color": setting("site_body_color", "#ffffff"),
            "site_body_size": setting("site_body_size", "16"),
            "site_nav_color": setting("site_nav_color", "#ffffff"),
            "site_nav_size": setting("site_nav_size", "13"),
            "site_button_color": setting("site_button_color", "#ffffff"),
            "site_button_size": setting("site_button_size", "14"),
            "experience_menu": build_experience_menu(active_dests),
            "music_card_width": setting("music_card_width", "100%"),
            "music_card_height": setting("music_card_height", "440") }

@app.route("/")
def home():
    all_items = get_destinations()
    with connect(CONTENT_DB) as db:
        awards = db.execute("SELECT * FROM awards WHERE active=1 ORDER BY sort_order,id").fetchall()
        upcoming_items = db.execute("""SELECT d.* FROM home_upcoming_slots s
            JOIN destinations d ON d.id=s.destination_id
            WHERE d.active=1 ORDER BY s.position LIMIT 4""").fetchall()
    if not upcoming_items:
        # Keep the fallback panel varied by category rather than filling it with
        # only the first alphabetical group when Admin has not picked slots yet.
        fallback = []
        for category in ("Weekend Trek", "Weekend Trip", "Backpacking Trip", "Camping"):
            match = next((item for item in all_items if item["category"] == category), None)
            if match:
                fallback.append(match)
        for item in all_items:
            if len(fallback) >= 4:
                break
            if item["id"] not in {chosen["id"] for chosen in fallback}:
                fallback.append(item)
        upcoming_items = fallback[:4]
    upcoming_category_counts = {category: sum(1 for item in upcoming_items if item["category"] == category)
        for category in ("Weekend Trek", "Weekend Trip", "Backpacking Trip", "Camping")}
    return render_template("index.html", featured=all_items[:6], upcoming_items=upcoming_items,
        upcoming_category_counts=upcoming_category_counts, awards=awards,
        trek_items=[x for x in all_items if x["category"] == "Weekend Trek"],
        trip_items=[x for x in all_items if x["category"] == "Weekend Trip"],
        backpacking_items=[x for x in all_items if x["category"] == "Backpacking Trip"],
        camp_items=[x for x in all_items if x["category"] == "Camping"],
        music_initial_query=setting("music_initial_query", "trending Indian travel songs"))

def render_experience_listing(title, intro, category):
    all_items = get_destinations(category)
    q = request.args.get("q", "").strip().casefold()
    state = request.args.get("state", "").strip()
    pickup_city = request.args.get("pickup_city", "").strip()
    if q:
        all_items = [x for x in all_items if q in " ".join([
            x["name"] or "", x["state"] or "", x["district"] or "",
            x["short_description"] or "", x["category"] or ""
        ]).casefold()]
    if state:
        all_items = [x for x in all_items if (x["state"] or "") == state]
    if pickup_city:
        all_items = [x for x in all_items if (x["pickup_city"] or "Mumbai") in (pickup_city, "Both")]
    states = sorted({x["state"] for x in get_destinations(category) if x["state"]})
    return render_template("listing.html", title=title, intro=intro, items=all_items,
        states=states, selected_state=state, selected_pickup=pickup_city, search_query=request.args.get("q", ""))


@app.route("/weekend-treks")
def weekend_treks():
    return render_experience_listing("Weekend Treks", "Guided escapes into the Sahyadris and beyond.", "Weekend Trek")


@app.route("/weekend-trips")
def weekend_trips():
    return render_experience_listing("Weekend Trips", "Waterfalls, forts and refreshing weekend escapes.", "Weekend Trip")


@app.route("/backpacking-trips")
def backpacking_trips():
    return render_experience_listing("Backpacking Trips", "Longer trails, immersive routes and journeys beyond the usual weekend.", "Backpacking Trip")


@app.route("/camping")
def camping():
    return render_experience_listing("Camping", "Sleep under the stars with curated campsite experiences.", "Camping")


@app.route("/campaigns")
def campaigns():
    # Backwards-compatible redirect for links saved from the previous site.
    return redirect(url_for("camping"), code=301)


@app.route("/destinations")
def destinations():
    all_items = get_destinations()
    q = request.args.get("q", "").strip().casefold()
    state = request.args.get("state", "").strip()
    pickup_city = request.args.get("pickup_city", "").strip()
    category = request.args.get("category", "").strip()
    if q:
        all_items = [x for x in all_items if q in " ".join([x["name"] or "", x["state"] or "", x["district"] or ""]).casefold()]
    if state: all_items = [x for x in all_items if (x["state"] or "") == state]
    if pickup_city: all_items = [x for x in all_items if (x["pickup_city"] or "Mumbai") in (pickup_city, "Both")]
    if category: all_items = [x for x in all_items if (x["category"] or "") == category]
    states = sorted({x["state"] for x in get_destinations() if x["state"]})
    categories = ["Weekend Trek", "Weekend Trip", "Backpacking Trip", "Camping"]
    return render_template("destinations.html", items=all_items, states=states, categories=categories,
        selected_state=state, selected_pickup=pickup_city, selected_category=category, search_query=request.args.get("q", ""))


@app.route("/reviews/submit", methods=["POST"])
def submit_review():
    if request.form.get("website", "").strip():
        return redirect(url_for("home") + "#testimonials")
    name = request.form.get("name", "").strip()[:100]
    city = request.form.get("city", "").strip()[:80]
    email = request.form.get("email", "").strip()[:254]
    review = request.form.get("review", "").strip()[:1200]
    photo = save_upload(request.files.get("photo"), "traveller")
    try:
        rating = max(1, min(5, int(request.form.get("rating", "5"))))
    except (TypeError, ValueError):
        rating = 5
    if len(name) < 2 or len(review) < 10:
        flash("Please add your name and a review of at least 10 characters.", "error")
        return redirect(url_for("home") + "#review-form")
    with connect(CONTENT_DB) as db:
        db.execute("""INSERT INTO reviews(name,city,rating,review,photo,source,review_url,active,created_at,email)
            VALUES(?,?,?,?,?,?,?,?,?,?)""", (name, city, rating, review, photo, "Website visitor", "",
            1, datetime.now().isoformat(timespec="seconds"), email))
    details = f"Name: {name}\\nCity: {city}\\nRating: {rating}/5\\nReview: {review}\\nPhoto: {'attached' if photo else 'not supplied'}"
    email_admin("New TerraStriders website review", details)
    send_customer_auto_reply("review", email, name, details)
    flash("Thank you! Your review and photo are now visible on TerraStriders.", "success")
    return redirect(url_for("home") + "#testimonials")


@app.route("/destination/<slug>")
def destination_detail(slug):
    with connect(CONTENT_DB) as db:
        item = db.execute("SELECT * FROM destinations WHERE slug=? AND active=1", (slug,)).fetchone()
    if not item: abort(404)
    return render_template("destination_detail.html", item=item)

@app.route("/page/<slug>")
def custom_page(slug):
    page = get_page(slug)
    if not page: abort(404)
    return render_template("custom_page.html", page=page)

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/enquiry")
def enquiry_page():
    return render_template("enquiry.html", now_date=date.today().isoformat())

@app.route("/enquire", methods=["POST"])
def enquire():
    data = request.form
    name, phone = data.get("name","").strip(), re.sub(r"\D","",data.get("phone",""))
    if not name or len(phone) < 10:
        flash("Please enter your name and a valid phone number.", "error")
        return redirect(request.referrer or url_for("home"))
    values = (name, phone, data.get("email","").strip(), data.get("interest",""),
              data.get("departure",""), data.get("travel_date",""),
              data.get("travellers","1"), data.get("message",""),
              datetime.now().isoformat(timespec="seconds"))
    with connect(ENQUIRY_DB) as db:
        db.execute("""INSERT INTO enquiries(name,phone,email,interest,departure,travel_date,travellers,message,created_at)
        VALUES(?,?,?,?,?,?,?,?,?)""", values)
    details = f"Name: {name}\\nPhone: {phone}\\nEmail: {values[2]}\\nInterest: {values[3]}\\nDeparture: {values[4]}\\nDate: {values[5]}\\nTravellers: {values[6]}\\nMessage: {values[7]}"
    email_admin("New TerraStriders enquiry", details)
    send_customer_auto_reply("enquiry", values[2], name, details)
    msg = f"Hello TerraStriders! My name is {name}. I would like to enquire about {values[3] or 'a trip'}. Departure: {values[4] or 'Not selected'}. Date: {values[5] or 'Flexible'}. Travellers: {values[6]}. {values[7]}"
    wa_digits = re.sub(r"\D", "", setting("business_phone", app.config["BUSINESS_PHONE"]))
    if len(wa_digits) == 10:
        wa_digits = "91" + wa_digits
    elif len(wa_digits) == 11 and wa_digits.startswith("0"):
        wa_digits = "91" + wa_digits[1:]
    return redirect("https://wa.me/" + (wa_digits or "917304681901") + "?text=" + quote(msg))

@app.route("/book/<slug>", methods=["GET","POST"])
def book(slug):
    with connect(CONTENT_DB) as db:
        item = db.execute("SELECT * FROM destinations WHERE slug=? AND active=1",(slug,)).fetchone()
    if not item: abort(404)
    if request.method == "POST":
        d=request.form
        phone=re.sub(r"\D","",d.get("phone",""))
        if not d.get("name") or len(phone)<10 or not d.get("travel_date"):
            flash("Please complete your name, phone and travel date.", "error")
            return redirect(url_for("book",slug=slug))
        try: guests=max(1,int(d.get("travellers",1)))
        except ValueError: guests=1
        amount=float(item["price"] or 0)*guests
        created_at = datetime.now().isoformat(timespec="seconds")
        with connect(BOOKING_DB) as db:
            cur=db.execute("""INSERT INTO bookings(name,phone,email,trek_name,travel_date,travellers,amount,payment_status,created_at)
            VALUES(?,?,?,?,?,?,?,'Pending Payment',?)""",(d["name"],phone,d.get("email",""),item["name"],d["travel_date"],guests,amount,created_at))
            booking_id=cur.lastrowid
            booking_ref = f"TS-{datetime.now().strftime('%Y%m%d')}-{booking_id:06d}"
            db.execute("UPDATE bookings SET booking_ref=? WHERE id=?", (booking_ref, booking_id))
        details = f"Booking ID: {booking_ref}\nName: {d['name']}\nPhone: {phone}\nEmail: {d.get('email','')}\nTrek: {item['name']}\nDate: {d['travel_date']}\nTravellers: {guests}\nAmount: INR {amount:.2f}\nStatus: Pending Payment"
        email_admin("New TerraStriders booking", details)
        send_customer_auto_reply("booking", d.get("email", "").strip(), d["name"], details)
        upi=setting("upi_id","").strip()
        pay_url=f"upi://pay?pa={quote(upi)}&pn={quote(setting('upi_name','TerraStriders'))}&am={amount:.2f}&cu=INR&tn={quote('TerraStriders booking '+booking_ref+' '+item['name'])}" if upi else ""
        return render_template("payment.html", item=item, booking_id=booking_ref, amount=amount, pay_url=pay_url,
            whatsapp="https://wa.me/"+setting("business_phone",app.config["BUSINESS_PHONE"])+"?text="+quote(f"Hello TerraStriders, I have made/attempted payment for booking {booking_ref}. Trek: {item['name']}. Date: {d['travel_date']}. Please verify my booking."))
    return render_template("booking.html",item=item)

def _totp_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _totp_code(secret, timestamp=None):
    timestamp = time.time() if timestamp is None else timestamp
    key = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8), casefold=True)
    counter = int(timestamp // 30)
    digest = hmac.new(key, struct.pack(">Q", counter), "sha1").digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7fffffff
    return f"{number % 1000000:06d}"


def _valid_totp(secret, code):
    if not secret or not re.fullmatch(r"\d{6}", code or ""):
        return False
    now = time.time()
    return any(hmac.compare_digest(_totp_code(secret, now + shift * 30), code) for shift in (-1, 0, 1))


@app.route("/admin")
def admin_login():
    # Opening the Admin entry point always requires a fresh password.
    session.pop("admin", None)
    return render_template("admin/login.html")

@app.route("/admin/login", methods=["POST"])
def admin_login_post():
    ip = (request.remote_addr or "unknown")[:64]
    cutoff = (datetime.now() - timedelta(minutes=15)).isoformat(timespec="seconds")
    with connect(CONTENT_DB) as db:
        db.execute("DELETE FROM admin_login_attempts WHERE attempted_at < ?", (cutoff,))
        attempts = db.execute("SELECT COUNT(*) FROM admin_login_attempts WHERE ip=? AND attempted_at>=?", (ip, cutoff)).fetchone()[0]
    if attempts >= 5:
        abort(429, description="Too many admin login attempts. Wait 15 minutes and try again.")
    supplied = request.form.get("password", "")
    stored_hash = setting("admin_password_hash", "")
    valid = check_password_hash(stored_hash, supplied) if stored_hash else False
    if valid:
        with connect(CONTENT_DB) as db:
            db.execute("DELETE FROM admin_login_attempts WHERE ip=?", (ip,))
        session.clear()
        secret = setting("admin_totp_secret", "")
        if not secret:
            secret = setting("admin_totp_pending_secret", "") or _totp_secret()
            with connect(CONTENT_DB) as db:
                db.execute("INSERT INTO settings(key,value) VALUES('admin_totp_pending_secret',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (secret,))
            session["admin_totp_setup"] = True
        else:
            session["admin_totp_setup"] = False
        session["admin_otp_started_at"] = time.time()
        return redirect(url_for("admin_login_otp"))
    with connect(CONTENT_DB) as db:
        db.execute("INSERT INTO admin_login_attempts(ip,attempted_at) VALUES(?,?)", (ip, datetime.now().isoformat(timespec="seconds")))
    flash("Incorrect admin password.", "error")
    return redirect(url_for("admin_login"))



@app.route("/admin/login-otp", methods=["GET", "POST"])
def admin_login_otp():
    setup = bool(session.get("admin_totp_setup"))
    secret = setting("admin_totp_pending_secret", "") if setup else setting("admin_totp_secret", "")
    started = float(session.get("admin_otp_started_at", 0) or 0)
    if not secret or time.time() - started > 600:
        session.pop("admin_totp_setup", None)
        flash("Your verification session expired. Please sign in again.", "error")
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        code = re.sub(r"\D", "", request.form.get("code", ""))
        if not _valid_totp(secret, code):
            flash("The 6-digit authenticator code is incorrect or expired.", "error")
        else:
            if setup:
                with connect(CONTENT_DB) as db:
                    db.execute("INSERT INTO settings(key,value) VALUES('admin_totp_secret',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (secret,))
                    db.execute("DELETE FROM settings WHERE key='admin_totp_pending_secret'")
            session.pop("admin_totp_setup", None)
            session.pop("admin_otp_started_at", None)
            session["admin"] = True
            session.permanent = True
            return redirect(url_for("admin_dashboard"))
    issuer = "TerraStriders Admin"
    account = "admin"
    otpauth_uri = f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"
    return render_template("admin/otp.html", phone="your authenticator app", setup=setup,
                           totp_secret=secret if setup else "", otpauth_uri=otpauth_uri)



@app.route("/admin/logout")
def admin_logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("admin_login"))
    with connect(ENQUIRY_DB) as db:
        enquiries=db.execute("SELECT * FROM enquiries ORDER BY id DESC LIMIT 10").fetchall()
        total=db.execute("SELECT COUNT(*) FROM enquiries").fetchone()[0]
    with connect(BOOKING_DB) as db:
        bookings=db.execute("SELECT * FROM bookings ORDER BY id DESC LIMIT 10").fetchall()
        booking_total=db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
    now=datetime.now()
    periods={"daily":now.replace(hour=0,minute=0,second=0,microsecond=0),"weekly":(now-timedelta(days=now.weekday())).replace(hour=0,minute=0,second=0,microsecond=0),"monthly":now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)}
    period_stats={}
    for label,start in periods.items():
        with connect(ENQUIRY_DB) as db: ec=db.execute("SELECT COUNT(*) FROM enquiries WHERE created_at >= ?",(start.isoformat(timespec="seconds"),)).fetchone()[0]
        with connect(BOOKING_DB) as db: bc=db.execute("SELECT COUNT(*) FROM bookings WHERE created_at >= ?",(start.isoformat(timespec="seconds"),)).fetchone()[0]
        period_stats[label]={"enquiries":ec,"bookings":bc}
    return render_template("admin/dashboard.html", enquiries=enquiries, bookings=bookings, total=total, booking_total=booking_total,
                           destinations=len(get_destinations(active_only=False)),period_stats=period_stats)

@app.route("/admin/enquiries")
@admin_required
def admin_enquiries():
    with connect(ENQUIRY_DB) as db: rows=db.execute("SELECT * FROM enquiries ORDER BY id DESC").fetchall()
    return render_template("admin/table.html", title="Enquiries", rows=rows, kind="enquiries")

@app.route("/admin/bookings")
@admin_required
def admin_bookings():
    with connect(BOOKING_DB) as db: rows=db.execute("SELECT * FROM bookings ORDER BY id DESC").fetchall()
    return render_template("admin/table.html", title="Bookings", rows=rows, kind="bookings")

@app.route("/admin/booking-status/<int:item_id>", methods=["POST"])
@admin_required
def admin_booking_status(item_id):
    status = request.form.get("payment_status", "")
    if status not in {"Pending Payment", "Confirmed", "Cancelled"}:
        abort(400)
    with connect(BOOKING_DB) as db:
        changed = db.execute("UPDATE bookings SET payment_status=? WHERE id=?", (status, item_id)).rowcount
    if not changed:
        abort(404)
    flash("Booking status updated.", "success")
    return redirect(url_for("admin_bookings"))


@app.route("/admin/delete/<kind>/<int:item_id>", methods=["POST"])
@admin_required
def admin_delete(kind,item_id):
    path = ENQUIRY_DB if kind=="enquiries" else BOOKING_DB if kind=="bookings" else None
    if not path: abort(404)
    with connect(path) as db:
        db.execute(f"DELETE FROM {kind} WHERE id=?",(item_id,))
    flash("Record deleted.","success")
    return redirect(url_for("admin_enquiries" if kind=="enquiries" else "admin_bookings"))

@app.route("/admin/export/<kind>/<period>")
@admin_required
def admin_export(kind,period):
    path=ENQUIRY_DB if kind=="enquiries" else BOOKING_DB if kind=="bookings" else None
    if not path: abort(404)
    now=datetime.now()
    start = datetime.combine(now.date(),datetime.min.time())
    if period=="weekly": start=start-timedelta(days=now.weekday())
    elif period=="monthly": start=start.replace(day=1)
    elif period!="daily": abort(404)
    table=kind
    with connect(path) as db:
        rows=db.execute(f"SELECT * FROM {table} WHERE created_at >= ? ORDER BY id DESC",(start.isoformat(timespec="seconds"),)).fetchall()
    output=io.StringIO()
    writer=csv.writer(output)
    if rows:
        writer.writerow(rows[0].keys())
        for row in rows: writer.writerow([row[k] for k in row.keys()])
    else:
        with connect(path) as db:
            cols=db.execute(f"PRAGMA table_info({table})").fetchall()
        writer.writerow([c["name"] for c in cols])
    mem=io.BytesIO(("\ufeff"+output.getvalue()).encode("utf-8"))
    mem.seek(0)
    return send_file(mem,mimetype="text/csv",as_attachment=True,download_name=f"TerraStriders_{kind}_{period}_{now:%Y%m%d}.csv")

@app.route("/admin/upcoming", methods=["GET", "POST"])
@admin_required
def admin_upcoming():
    if request.method == "POST":
        chosen = []
        for position in range(1, 5):
            raw_id = request.form.get(f"slot_{position}", "").strip()
            if not raw_id:
                continue
            try:
                destination_id = int(raw_id)
            except ValueError:
                continue
            if destination_id not in chosen:
                chosen.append(destination_id)
        with connect(CONTENT_DB) as db:
            valid_ids = {row[0] for row in db.execute(
                "SELECT id FROM destinations WHERE active=1 AND id IN (%s)" % (",".join("?" for _ in chosen) or "NULL"),
                tuple(chosen)).fetchall()} if chosen else set()
            db.execute("DELETE FROM home_upcoming_slots")
            position = 1
            for destination_id in chosen:
                if destination_id in valid_ids and position <= 4:
                    db.execute("INSERT INTO home_upcoming_slots(position,destination_id) VALUES(?,?)",
                               (position, destination_id))
                    position += 1
        flash("Homepage upcoming treks and trips updated.", "success")
        return redirect(url_for("admin_upcoming"))
    with connect(CONTENT_DB) as db:
        selected_rows = db.execute("SELECT position,destination_id FROM home_upcoming_slots ORDER BY position").fetchall()
    selected = {row["position"]: str(row["destination_id"]) for row in selected_rows}
    return render_template("admin/upcoming.html", items=get_destinations(active_only=True), selected=selected)


@app.route("/admin/destinations")
@admin_required
def admin_destinations():
    return render_template("admin/destinations.html",items=get_destinations(active_only=False))

@app.route("/admin/destination/save",methods=["POST"])
@admin_required
def admin_destination_save():
    d=request.form
    name=d.get("name","").strip()
    if not name: flash("Destination name is required.","error"); return redirect(url_for("admin_destinations"))
    slug=re.sub(r"[^a-z0-9]+","-",d.get("slug") or name.lower()).strip("-")
    old_gallery=[]
    if d.get("id"):
        with connect(CONTENT_DB) as db:
            old=db.execute("SELECT gallery,image_url FROM destinations WHERE id=?",(d["id"],)).fetchone()
        if old:
            try: old_gallery=json.loads(old["gallery"] or "[]")
            except Exception: old_gallery=[]
    remove_photos=set(request.form.getlist("remove_photos"))
    gallery=[f for f in old_gallery if f not in remove_photos]
    for removed in (set(old_gallery)-set(gallery)):
        try: os.remove(os.path.join(UPLOAD_DIR, removed))
        except OSError: pass
    uploads=request.files.getlist("photos")
    new_gallery=[save_upload(f,"trek") for f in uploads if f and f.filename]
    gallery=gallery+new_gallery
    image_file=save_upload(request.files.get("cover_photo"),"cover")
    image_url=("/uploads/"+image_file) if image_file else d.get("image_url","")
    fields=(name,d.get("state",""),d.get("category","Destination"),slug,d.get("short_description",""),d.get("history",""),
            d.get("itinerary",""),d.get("inclusions",""),d.get("exclusions",""),float(d.get("price") or 0),
            d.get("duration",""),d.get("difficulty",""),image_url,1 if d.get("active") else 0,
            d.get("district",""),d.get("pickup_city","Mumbai"),json.dumps(gallery))
    with connect(CONTENT_DB) as db:
        if d.get("id"):
            db.execute("""UPDATE destinations SET name=?,state=?,category=?,slug=?,short_description=?,history=?,itinerary=?,inclusions=?,exclusions=?,price=?,duration=?,difficulty=?,image_url=?,active=?,district=?,pickup_city=?,gallery=? WHERE id=?""",fields+(d["id"],))
        else:
            db.execute("""INSERT INTO destinations(name,state,category,slug,short_description,history,itinerary,inclusions,exclusions,price,duration,difficulty,image_url,active,district,pickup_city,gallery)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",fields)
    flash("Adventure saved. Uploaded photos are stored with the project data.","success")
    return redirect(url_for("admin_destinations"))

@app.route("/admin/destination/delete/<int:item_id>",methods=["POST"])
@admin_required
def admin_destination_delete(item_id):
    with connect(CONTENT_DB) as db: db.execute("DELETE FROM destinations WHERE id=?",(item_id,))
    flash("Destination deleted.","success")
    return redirect(url_for("admin_destinations"))

@app.route("/admin/pages")
@admin_required
def admin_pages():
    with connect(CONTENT_DB) as db: pages=db.execute("SELECT * FROM pages ORDER BY id").fetchall()
    return render_template("admin/pages.html",pages=pages)

@app.route("/admin/page/save",methods=["POST"])
@admin_required
def admin_page_save():
    d=request.form
    title=d.get("title","").strip()
    slug=re.sub(r"[^a-z0-9]+","-",d.get("slug") or title.lower()).strip("-")
    if not title or not slug: flash("Page title is required.","error"); return redirect(url_for("admin_pages"))
    with connect(CONTENT_DB) as db:
        if d.get("id"):
            db.execute("UPDATE pages SET title=?,slug=?,intro=?,body=?,active=? WHERE id=?",
                       (title,slug,d.get("intro",""),d.get("body",""),1 if d.get("active") else 0,d["id"]))
        else:
            db.execute("INSERT INTO pages(title,slug,intro,body,active) VALUES(?,?,?,?,?)",
                       (title,slug,d.get("intro",""),d.get("body",""),1 if d.get("active") else 0))
    flash("Page saved. Open /page/"+slug+" to view it.","success")
    return redirect(url_for("admin_pages"))

@app.route("/admin/page/delete/<int:item_id>",methods=["POST"])
@admin_required
def admin_page_delete(item_id):
    with connect(CONTENT_DB) as db: db.execute("DELETE FROM pages WHERE id=?",(item_id,))
    flash("Page deleted.","success")
    return redirect(url_for("admin_pages"))

@app.route("/admin/settings",methods=["GET","POST"])
@admin_required
def admin_settings():
    if request.method=="POST":
        with connect(CONTENT_DB) as db:
            for key in ("upi_id","upi_name","business_phone","call_phone","business_email","instagram_url","facebook_url","google_review_url","office_address",
                        "hero_eyebrow","hero_heading","hero_emphasis","hero_description","why_heading","why_emphasis","why_description","footer_description",
                        "site_theme","site_font_color","site_font_size","site_heading_color","site_heading_size","site_body_color","site_body_size","site_nav_color","site_nav_size","site_button_color","site_button_size",
                        "music_card_width","music_card_height","music_initial_query","notification_email","google_place_id",
                        "auto_reply_enquiry_subject","auto_reply_enquiry_body","auto_reply_booking_subject","auto_reply_booking_body",
                        "auto_reply_review_subject","auto_reply_review_body"):
                db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,request.form.get(key,"").strip()))
            music_width = request.form.get("music_card_width", "100%")
            if music_width not in {"100%", "90%", "80%", "720px", "900px"}: music_width = "100%"
            try: music_height = str(max(320, min(900, int(request.form.get("music_card_height", "440")))))
            except (TypeError, ValueError): music_height = "440"
            for key, value in (("music_card_width", music_width), ("music_card_height", music_height), ("music_initial_query", request.form.get("music_initial_query", "trending Indian travel songs")[:100])):
                db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
            logo=save_upload(request.files.get("logo"),"logo")
            if logo: db.execute("INSERT INTO settings(key,value) VALUES('logo_filename',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(logo,))
            for page_key in ("home", "weekend_treks", "weekend_trips", "backpacking_trips", "camping", "destinations", "contact", "enquiry", "destination_detail", "booking", "custom_page", "payment"):
                uploaded = save_upload(request.files.get("background_" + page_key), "background_" + page_key)
                if uploaded:
                    db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", ("bg_" + page_key, uploaded))
        flash("Settings saved.","success")
        return redirect(url_for("admin_settings"))
    keys=("business_email","instagram_url","facebook_url","google_review_url","office_address","hero_eyebrow","hero_heading","hero_emphasis","hero_description","why_heading","why_emphasis","why_description","footer_description","site_theme","site_font_color","site_font_size","site_heading_color","site_heading_size","site_body_color","site_body_size","site_nav_color","site_nav_size","site_button_color","site_button_size","music_card_width","music_card_height","music_initial_query","notification_email","google_place_id",
          "auto_reply_enquiry_subject","auto_reply_enquiry_body","auto_reply_booking_subject","auto_reply_booking_body",
          "auto_reply_review_subject","auto_reply_review_body")
    defaults={"music_card_width":"100%","music_card_height":"440","music_initial_query":"trending Indian travel songs","site_theme":"dark","site_font_color":"#ffffff","site_font_size":"16","site_heading_color":"#ffffff","site_heading_size":"48","site_body_color":"#ffffff","site_body_size":"16","site_nav_color":"#ffffff","site_nav_size":"13","site_button_color":"#ffffff","site_button_size":"14"}
    values={key:setting(key,defaults.get(key,"")) for key in keys}
    values.update(upi_id=setting("upi_id"),upi_name=setting("upi_name","TerraStriders"),business_phone=setting("business_phone",app.config["BUSINESS_PHONE"]),call_phone=setting("call_phone","7304681901"))
    values["notification_email"] = setting("notification_email", setting("business_email", app.config["BUSINESS_EMAIL"]))
    for k, default in {
        "auto_reply_enquiry_subject":"We received your enquiry — TerraStriders",
        "auto_reply_enquiry_body":"Hi {name},\\n\\nThank you for your enquiry. Our team will contact you soon.\\n\\nTeam TerraStriders.",
        "auto_reply_booking_subject":"We received your booking — TerraStriders",
        "auto_reply_booking_body":"Hi {name},\\n\\nThank you for your booking. Our team will review the details and contact you shortly.\\n\\nTeam TerraStriders.",
        "auto_reply_review_subject":"Thank you for your review — TerraStriders",
        "auto_reply_review_body":"Hi {name},\\n\\nThank you for sharing your experience with TerraStriders. We appreciate it!\\n\\nTeam TerraStriders."
    }.items():
        values[k] = setting(k, default)
    values["smtp_configured"] = bool(app.config["SMTP_HOST"] and app.config["SMTP_FROM"])
    values["google_configured"] = bool(app.config["GOOGLE_MAPS_API_KEY"] and (values.get("google_place_id") or app.config["GOOGLE_PLACE_ID"]))
    values["google_place_id"] = values.get("google_place_id") or app.config["GOOGLE_PLACE_ID"]
    return render_template("admin/settings.html",**values)

@app.route("/admin/awards")
@admin_required
def admin_awards():
    with connect(CONTENT_DB) as db:
        rows = db.execute("SELECT * FROM awards ORDER BY sort_order,id").fetchall()
    return render_template("admin/awards.html", rows=rows)

@app.route("/admin/awards/save", methods=["POST"])
@admin_required
def admin_award_save():
    d=request.form
    title=d.get("title", "").strip()
    if not title:
        flash("Award / coverage title is required.", "error")
        return redirect(url_for("admin_awards"))
    image=save_upload(request.files.get("image"), "award") or d.get("existing_image", "")
    try: order=int(d.get("sort_order", 0))
    except ValueError: order=0
    values=(title,d.get("organisation", ""),d.get("description", ""),image,d.get("link", ""),1 if d.get("active") else 0,order)
    with connect(CONTENT_DB) as db:
        if d.get("id"):
            db.execute("UPDATE awards SET title=?,organisation=?,description=?,image=?,link=?,active=?,sort_order=? WHERE id=?", values+(d["id"],))
        else:
            db.execute("INSERT INTO awards(title,organisation,description,image,link,active,sort_order,created_at) VALUES(?,?,?,?,?,?,?,?)", values+(datetime.now().isoformat(timespec="seconds"),))
    flash("Award / press item saved.", "success")
    return redirect(url_for("admin_awards"))

@app.route("/admin/awards/delete/<int:item_id>", methods=["POST"])
@admin_required
def admin_award_delete(item_id):
    with connect(CONTENT_DB) as db:
        db.execute("DELETE FROM awards WHERE id=?", (item_id,))
    flash("Award / press item deleted.", "success")
    return redirect(url_for("admin_awards"))

@app.route("/admin/reviews")
@admin_required
def admin_reviews():
    with connect(CONTENT_DB) as db: rows=db.execute("SELECT * FROM reviews ORDER BY created_at DESC, id DESC").fetchall()
    return render_template("admin/reviews.html", rows=rows)

@app.route("/admin/reviews/save", methods=["POST"])
@admin_required
def admin_review_save():
    d=request.form; photo=save_upload(request.files.get("photo"),"review") or d.get("existing_photo","")
    with connect(CONTENT_DB) as db:
        if d.get("id"):
            db.execute("UPDATE reviews SET name=?,city=?,rating=?,review=?,photo=?,source=?,review_url=?,active=? WHERE id=?",
                (d.get("name",""),d.get("city",""),max(1,min(5,int(d.get("rating",5)))),d.get("review",""),photo,d.get("source","Website"),d.get("review_url",""),1 if d.get("active") else 0,d["id"]))
        else:
            db.execute("INSERT INTO reviews(name,city,rating,review,photo,source,review_url,active,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (d.get("name",""),d.get("city",""),max(1,min(5,int(d.get("rating",5)))),d.get("review",""),photo,d.get("source","Website"),d.get("review_url",""),1 if d.get("active") else 0,datetime.now().isoformat(timespec="seconds")))
    flash("Review saved.","success"); return redirect(url_for("admin_reviews"))

@app.route("/admin/reviews/delete/<int:item_id>", methods=["POST"])
@admin_required
def admin_review_delete(item_id):
    with connect(CONTENT_DB) as db: db.execute("DELETE FROM reviews WHERE id=?",(item_id,))
    flash("Review deleted.","success"); return redirect(url_for("admin_reviews"))

@app.route("/sitemap.xml")
def sitemap_xml():
    from flask import Response
    site_root = os.environ.get("SITE_URL", request.url_root).rstrip("/")
    urls = [site_root + url_for("home"), site_root + url_for("weekend_treks"),
            site_root + url_for("weekend_trips"), site_root + url_for("backpacking_trips"),
            site_root + url_for("camping"), site_root + url_for("destinations"),
            site_root + url_for("contact"), site_root + url_for("enquiry_page")]
    with connect(CONTENT_DB) as db:
        slugs = db.execute("SELECT slug FROM destinations WHERE active=1 ORDER BY name").fetchall()
        pages = db.execute("SELECT slug FROM pages WHERE active=1").fetchall()
    urls.extend(site_root + url_for("destination_detail", slug=row["slug"]) for row in slugs)
    urls.extend(site_root + url_for("custom_page", slug=row["slug"]) for row in pages if row["slug"] not in ("home", "weekend-treks", "weekend-trips", "contact-us"))
    body = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join('<url><loc>' + __import__('html').escape(u) + '</loc></url>' for u in urls) + '</urlset>'
    return Response(body, mimetype="application/xml")

@app.route("/robots.txt")
def robots_txt():
    from flask import Response
    site_root = os.environ.get("SITE_URL", request.url_root).rstrip("/")
    return Response("User-agent: *\nAllow: /\nDisallow: /admin\nSitemap: " + site_root + "/sitemap.xml\n", mimetype="text/plain")

@app.errorhandler(404)
def not_found(e): return render_template("404.html"),404

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "0") == "1")
