import os, sqlite3, csv, io, re, shutil
from datetime import datetime, date, timedelta
from functools import wraps
from urllib.parse import quote
from werkzeug.utils import secure_filename
import uuid
import json
import base64
import urllib.request
import urllib.error
from urllib.parse import urlencode
from html.parser import HTMLParser
from html import escape
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file, send_from_directory, abort

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
BUNDLED_DATA_DIR = os.path.join(BASE_DIR, "data")
DATA_DIR = os.environ.get("DATA_DIR", BUNDLED_DATA_DIR)
os.makedirs(DATA_DIR, exist_ok=True)
# On first deployment with an attached persistent disk, seed it from the bundled
# SQLite files once. Existing persistent files are never overwritten on redeploy.
if os.path.abspath(DATA_DIR) != os.path.abspath(BUNDLED_DATA_DIR):
    for db_name in ("content.db", "enquiries.db", "bookings.db"):
        bundled = os.path.join(BUNDLED_DATA_DIR, db_name)
        persistent = os.path.join(DATA_DIR, db_name)
        if os.path.isfile(bundled) and not os.path.exists(persistent):
            shutil.copy2(bundled, persistent)
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "change-this-secret-before-deployment")
app.config["ADMIN_PASSWORD"] = os.environ.get("ADMIN_PASSWORD", "ChangeMe123!")
app.config["BUSINESS_PHONE"] = "917304681901"
app.config["BUSINESS_EMAIL"] = "trekstriders@gmail.com"

ENQUIRY_DB = os.path.join(DATA_DIR, "enquiries.db")
BOOKING_DB = os.path.join(DATA_DIR, "bookings.db")
CONTENT_DB = os.path.join(DATA_DIR, "content.db")

def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db

class _RichTextSanitizer(HTMLParser):
    allowed = {"p","br","strong","b","em","i","u","ul","ol","li","h2","h3","h4","blockquote","span"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
    def handle_starttag(self, tag, attrs):
        if tag not in self.allowed:
            return
        if tag == "span":
            style = dict(attrs).get("style", "")
            safe_style = []
            for rule in style.split(";"):
                if ":" not in rule:
                    continue
                key, value = [part.strip().lower() for part in rule.split(":", 1)]
                if key == "font-size" and re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?)(?:px|em|rem|%)", value):
                    safe_style.append(f"font-size:{value}")
                elif key == "text-align" and value in {"left","center","right","justify"}:
                    safe_style.append(f"text-align:{value}")
            attr = f' style="{";".join(safe_style)}"' if safe_style else ""
            self.parts.append(f"<span{attr}>")
        else:
            self.parts.append(f"<{tag}>")
    def handle_endtag(self, tag):
        if tag in self.allowed and tag != "br":
            self.parts.append(f"</{tag}>")
    def handle_data(self, data):
        self.parts.append(escape(data))

def clean_rich_html(value):
    parser = _RichTextSanitizer()
    parser.feed(value or "")
    parser.close()
    return "".join(parser.parts)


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
            amount REAL DEFAULT 0, payment_status TEXT DEFAULT 'Pending verification',
            payment_reference TEXT, created_at TEXT NOT NULL)""")
    with connect(CONTENT_DB) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS destinations (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, state TEXT NOT NULL,
            category TEXT DEFAULT 'Destination', slug TEXT UNIQUE NOT NULL,
            short_description TEXT, history TEXT, itinerary TEXT, inclusions TEXT,
            exclusions TEXT, price REAL DEFAULT 0, duration TEXT, difficulty TEXT,
            image_url TEXT, active INTEGER DEFAULT 1)""")
        db.execute("""CREATE TABLE IF NOT EXISTS pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, slug TEXT UNIQUE NOT NULL,
            intro TEXT, body TEXT, active INTEGER DEFAULT 1)""")
        db.execute("""CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS destination_photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, destination_id INTEGER NOT NULL,
            filename TEXT NOT NULL, caption TEXT DEFAULT '', sort_order INTEGER DEFAULT 0,
            created_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS testimonials (
            id INTEGER PRIMARY KEY AUTOINCREMENT, customer_name TEXT NOT NULL,
            designation TEXT DEFAULT 'Traveller', review TEXT NOT NULL,
            photo_url TEXT DEFAULT '', rating INTEGER DEFAULT 5, active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL)""")
        dest_cols = {r["name"] for r in db.execute("PRAGMA table_info(destinations)").fetchall()}
        if "district" not in dest_cols:
            db.execute("ALTER TABLE destinations ADD COLUMN district TEXT DEFAULT ''")
        if "sort_order" not in dest_cols:
            db.execute("ALTER TABLE destinations ADD COLUMN sort_order INTEGER DEFAULT 0")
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
        defaults = {
            "upi_id":"", "upi_name":"TerraStriders", "business_phone":"917304681901",
            "business_name":"TerraStriders", "business_email":"trekstriders@gmail.com",
            "business_address":"Near Subhash Lane, near Rani Baug, Byculla East, Ghodapdeo, M-33, Mumbai, Maharashtra, India",
            "logo_path":"", "instagram_url":"", "facebook_url":"",
            "hero_eyebrow":"WEEKENDS MADE WILDER", "hero_heading":"Leave the ordinary.",
            "hero_emphasis":"Find your wild.", "hero_description":"Thoughtfully planned treks, camping escapes and weekend journeys from Mumbai & Pune.",
            "why_heading":"Good people.", "why_emphasis":"Great outdoors.",
            "why_description":"We believe the best journeys are the ones where the planning feels easy and the memories last long after you return.",
            "footer_description":"Weekend treks, escapes and journeys that bring you closer to the outdoors."
        }
        for k,v in defaults.items():
            db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(k,v))
        db.execute("UPDATE settings SET value='TerraStriders' WHERE key='upi_name' AND value='TerrakStriders'")

init_db()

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
        sql += " ORDER BY state,district,name"
        return db.execute(sql, params).fetchall()

def get_page(slug):
    with connect(CONTENT_DB) as db:
        return db.execute("SELECT * FROM pages WHERE slug=? AND active=1", (slug,)).fetchone()

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

@app.after_request
def prevent_admin_cache(response):
    if request.path.startswith("/admin"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


@app.context_processor
def inject_globals():
    return {
        "business_phone": setting("business_phone", app.config["BUSINESS_PHONE"]),
        "business_email": setting("business_email", app.config["BUSINESS_EMAIL"]),
        "business_name": setting("business_name", "TerraStriders"),
        "business_address": setting("business_address", ""),
        "logo_path": setting("logo_path", ""),
        "instagram_url": setting("instagram_url", ""),
        "facebook_url": setting("facebook_url", ""),
        "hero_eyebrow": setting("hero_eyebrow", "WEEKENDS MADE WILDER"),
        "hero_heading": setting("hero_heading", "Leave the ordinary."),
        "hero_emphasis": setting("hero_emphasis", "Find your wild."),
        "hero_description": setting("hero_description", "Thoughtfully planned treks, camping escapes and weekend journeys from Mumbai & Pune."),
        "why_heading": setting("why_heading", "Good people."),
        "why_emphasis": setting("why_emphasis", "Great outdoors."),
        "why_description": setting("why_description", "We believe the best journeys are the ones where the planning feels easy and the memories last long after you return."),
        "footer_description": setting("footer_description", "Weekend treks, escapes and journeys that bring you closer to the outdoors."),
        "now_date": date.today().isoformat()
    }

@app.route("/")
def home():
    with connect(CONTENT_DB) as db:
        testimonials = db.execute("SELECT * FROM testimonials WHERE active=1 ORDER BY id DESC").fetchall()
    return render_template("index.html", featured=get_destinations()[:6], testimonials=testimonials)

@app.route("/weekend-treks")
def weekend_treks():
    return render_template("listing.html", title="Weekend Treks", intro="Guided escapes into the Sahyadris and beyond.", items=get_destinations("Weekend Trek"))

@app.route("/weekend-trips")
def weekend_trips():
    items = get_destinations("Weekend Trip") + get_destinations("Camping")
    return render_template("listing.html", title="Weekend Trips", intro="Waterfalls, forts, nature escapes and camping.", items=items)

@app.route("/campaigns")
def campaigns():
    return render_template("listing.html", title="Campaigns", intro="Seasonal adventures and special group experiences.", items=get_destinations("Campaign"))

@app.route("/destinations")
def destinations():
    return render_template("destinations.html", items=get_destinations())

@app.route("/destination/<slug>")
def destination_detail(slug):
    with connect(CONTENT_DB) as db:
        item = db.execute("SELECT * FROM destinations WHERE slug=? AND active=1", (slug,)).fetchone()
    if not item: abort(404)
    with connect(CONTENT_DB) as db:
        photos = db.execute("SELECT * FROM destination_photos WHERE destination_id=? ORDER BY sort_order,id", (item["id"],)).fetchall()
    return render_template("destination_detail.html", item=item, photos=photos)

@app.route("/page/<slug>")
def custom_page(slug):
    page = get_page(slug)
    if not page: abort(404)
    return render_template("custom_page.html", page=page)

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/enquire", methods=["GET", "POST"])
def enquire():
    if request.method == "GET":
        return render_template("enquiry.html")
    data = request.form
    name = data.get("name", "").strip()
    phone = re.sub(r"\\D", "", data.get("phone", ""))
    country_code = re.sub(r"[^+0-9]", "", data.get("country_code", "+91"))
    full_phone = country_code + phone
    email = data.get("email", "").strip()
    travel_date = data.get("travel_date", "").strip()
    message = data.get("message", "").strip()
    if not name or len(phone) < 10 or not travel_date:
        flash("Please enter your name, a valid phone number and preferred travel date.", "error")
        return redirect(url_for("enquire"))
    with connect(ENQUIRY_DB) as db:
        db.execute("""INSERT INTO enquiries(name,phone,email,interest,departure,travel_date,travellers,message,created_at)
        VALUES(?,?,?,?,?,?,?,?,?)""", (name, full_phone, email, "Quote request", "", travel_date, 1, message,
        datetime.now().isoformat(timespec="seconds")))
    msg = f"Hello {setting('business_name','TerraStriders')}! I would like a quote. Name: {name}. Phone: {full_phone}. Email: {email}. Preferred travel date: {travel_date}. Message: {message}"
    flash("Thank you! Your quote request has been saved. We will contact you soon.", "success")
    return redirect("https://wa.me/" + setting("business_phone", app.config["BUSINESS_PHONE"]) + "?text=" + quote(msg))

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
        with connect(BOOKING_DB) as db:
            cur=db.execute("""INSERT INTO bookings(name,phone,email,trek_name,travel_date,travellers,amount,created_at)
            VALUES(?,?,?,?,?,?,?,?)""",(d["name"],phone,d.get("email",""),item["name"],d["travel_date"],guests,amount,datetime.now().isoformat(timespec="seconds")))
            booking_id=cur.lastrowid
        upi=setting("upi_id","").strip()
        pay_url=f"upi://pay?pa={quote(upi)}&pn={quote(setting('upi_name','TerraStriders'))}&am={amount:.2f}&cu=INR&tn={quote(setting('business_name','TerraStriders')+' booking '+str(booking_id)+' '+item['name'])}" if upi else ""
        return render_template("payment.html", item=item, booking_id=booking_id, amount=amount, pay_url=pay_url,
            whatsapp="https://wa.me/"+setting("business_phone",app.config["BUSINESS_PHONE"])+"?text="+quote(f"Hello {setting('business_name','TerraStriders')}, I have made/attempted payment for booking #{booking_id}. Trek: {item['name']}. Date: {d['travel_date']}. Please verify my booking."))
    return render_template("booking.html",item=item)

def twilio_verify_request(endpoint, payload):
    sid = os.environ.get("TWILIO_ACCOUNT_SID", "")
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    service = os.environ.get("TWILIO_VERIFY_SERVICE_SID", "")
    if not (sid and token and service):
        return None
    url = f"https://verify.twilio.com/v2/Services/{service}/{endpoint}"
    auth = base64.b64encode(f"{sid}:{token}".encode()).decode()
    req = urllib.request.Request(url, data=urlencode(payload).encode(),
        headers={"Authorization": "Basic " + auth, "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return json.loads(response.read().decode())
    except Exception:
        app.logger.exception("Twilio Verify request failed")
        return {"status": "error"}

@app.route("/admin")
def admin_login():
    # Opening the Admin entry point always requires a fresh password.
    session.pop("admin", None)
    return render_template("admin/login.html")

@app.route("/admin/login", methods=["POST"])
def admin_login_post():
    if request.form.get("password") != app.config["ADMIN_PASSWORD"]:
        flash("Incorrect admin password.", "error")
        return redirect(url_for("admin_login"))
    configured = all(os.environ.get(k) for k in (
        "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_VERIFY_SERVICE_SID"))
    if configured:
        phone = os.environ.get("ADMIN_OTP_PHONE", "+917304681901")
        result = twilio_verify_request("Verifications", {"To": phone, "Channel": "whatsapp"})
        if not result or result.get("status") == "error":
            flash("Could not send WhatsApp OTP. Check Twilio Verify settings.", "error")
            return redirect(url_for("admin_login"))
        session["admin_otp_pending"] = True
        session["admin_otp_phone"] = phone
        return redirect(url_for("admin_otp"))
    session["admin"] = True
    flash("OTP delivery is not configured yet; password-only access is active. Add Twilio Verify credentials to enable WhatsApp OTP.", "error")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/otp", methods=["GET", "POST"])
def admin_otp():
    if not session.get("admin_otp_pending"):
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        code = re.sub(r"\\D", "", request.form.get("code", ""))
        result = twilio_verify_request("VerificationCheck", {
            "To": session.get("admin_otp_phone", "+917304681901"), "Code": code})
        if result and result.get("status") == "approved":
            session.pop("admin_otp_pending", None)
            session["admin"] = True
            return redirect(url_for("admin_dashboard"))
        flash("OTP is invalid or expired. Please try again.", "error")
    return render_template("admin/otp.html", phone=session.get("admin_otp_phone", "+917304681901"))

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    with connect(ENQUIRY_DB) as db:
        enquiries=db.execute("SELECT * FROM enquiries ORDER BY id DESC LIMIT 10").fetchall()
        total=db.execute("SELECT COUNT(*) FROM enquiries").fetchone()[0]
    with connect(BOOKING_DB) as db:
        bookings=db.execute("SELECT * FROM bookings ORDER BY id DESC LIMIT 10").fetchall()
        booking_total=db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
    return render_template("admin/dashboard.html", enquiries=enquiries, bookings=bookings, total=total, booking_total=booking_total,
                           destinations=len(get_destinations(active_only=False)))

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

@app.route("/admin/destinations")
@admin_required
def admin_destinations():
    with connect(CONTENT_DB) as db:
        photo_rows = db.execute("SELECT * FROM destination_photos ORDER BY sort_order,id").fetchall()
    photos_by_destination = {}
    for photo in photo_rows:
        photos_by_destination.setdefault(photo["destination_id"], []).append(photo)
    return render_template("admin/destinations.html",items=get_destinations(active_only=False),
                           photos_by_destination=photos_by_destination)

@app.route("/admin/destination/save",methods=["POST"])
@admin_required
def admin_destination_save():
    d=request.form
    name=d.get("name","").strip()
    if not name: flash("Destination name is required.","error"); return redirect(url_for("admin_destinations"))
    slug=re.sub(r"[^a-z0-9]+","-",d.get("slug") or name.lower()).strip("-")
    fields=(name,d.get("state",""),d.get("category","Destination"),slug,clean_rich_html(d.get("short_description","")),clean_rich_html(d.get("history","")),
            clean_rich_html(d.get("itinerary","")),clean_rich_html(d.get("inclusions","")),clean_rich_html(d.get("exclusions","")),float(d.get("price") or 0),
            d.get("duration",""),d.get("difficulty",""),d.get("image_url",""),1 if d.get("active") else 0,
            d.get("district","").strip())
    with connect(CONTENT_DB) as db:
        if d.get("id"):
            db.execute("""UPDATE destinations SET name=?,state=?,category=?,slug=?,short_description=?,history=?,itinerary=?,inclusions=?,exclusions=?,price=?,duration=?,difficulty=?,image_url=?,active=?,district=? WHERE id=?""",fields+(d["id"],))
        else:
            db.execute("""INSERT INTO destinations(name,state,category,slug,short_description,history,itinerary,inclusions,exclusions,price,duration,difficulty,image_url,active,district)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",fields)
    flash("Destination saved.","success")
    return redirect(url_for("admin_destinations"))

@app.route("/admin/destination/delete/<int:item_id>",methods=["POST"])
@admin_required
def admin_destination_delete(item_id):
    with connect(CONTENT_DB) as db:
        photos = db.execute("SELECT filename FROM destination_photos WHERE destination_id=?", (item_id,)).fetchall()
        for photo in photos:
            try: os.remove(os.path.join(UPLOAD_DIR, photo["filename"]))
            except OSError: pass
        db.execute("DELETE FROM destination_photos WHERE destination_id=?", (item_id,))
        db.execute("DELETE FROM destinations WHERE id=?", (item_id,))
    flash("Destination and its gallery photos deleted.","success")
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
                       (title,slug,clean_rich_html(d.get("intro","")),clean_rich_html(d.get("body","")),1 if d.get("active") else 0,d["id"]))
        else:
            db.execute("INSERT INTO pages(title,slug,intro,body,active) VALUES(?,?,?,?,?)",
                       (title,slug,clean_rich_html(d.get("intro","")),clean_rich_html(d.get("body","")),1 if d.get("active") else 0))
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
    keys = ("upi_id","upi_name","business_phone","business_name","business_email",
            "business_address","instagram_url","facebook_url","hero_eyebrow","hero_heading",
            "hero_emphasis","hero_description","why_heading","why_emphasis","why_description","footer_description")
    if request.method == "POST":
        with connect(CONTENT_DB) as db:
            for key in keys:
                db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                           (key, request.form.get(key,"").strip()))
            logo = request.files.get("logo")
            if logo and logo.filename:
                ext = os.path.splitext(secure_filename(logo.filename))[1].lower()
                if ext not in (".png",".jpg",".jpeg",".webp"):
                    flash("Logo must be PNG, JPG or WEBP.", "error")
                    return redirect(url_for("admin_settings"))
                filename = "logo_" + uuid.uuid4().hex + ext
                logo.save(os.path.join(UPLOAD_DIR, filename))
                db.execute("INSERT INTO settings(key,value) VALUES('logo_path',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                           (filename,))
        flash("Website settings saved.", "success")
        return redirect(url_for("admin_settings"))
    values = {key: setting(key, "") for key in keys}
    values["logo_path"] = setting("logo_path", "")
    return render_template("admin/settings.html", **values)

@app.route("/media/<path:filename>")
def uploaded_media(filename):
    return send_from_directory(UPLOAD_DIR, filename)

@app.route("/admin/destination/photos/<int:item_id>", methods=["POST"])
@admin_required
def admin_destination_photos(item_id):
    with connect(CONTENT_DB) as db:
        exists = db.execute("SELECT id FROM destinations WHERE id=?", (item_id,)).fetchone()
        if not exists: abort(404)
        current = db.execute("SELECT COUNT(*) FROM destination_photos WHERE destination_id=?", (item_id,)).fetchone()[0]
        files = request.files.getlist("photos")
        added = 0
        for f in files:
            if not f or not f.filename: continue
            ext = os.path.splitext(secure_filename(f.filename))[1].lower()
            if ext not in (".png",".jpg",".jpeg",".webp"):
                continue
            filename = f"destination_{item_id}_{uuid.uuid4().hex}{ext}"
            f.save(os.path.join(UPLOAD_DIR, filename))
            db.execute("INSERT INTO destination_photos(destination_id,filename,caption,sort_order,created_at) VALUES(?,?,?,?,?)",
                       (item_id,filename,"",current+added,datetime.now().isoformat(timespec="seconds")))
            added += 1
    flash(f"{added} photo(s) uploaded. This destination now has {current+added} photo(s).", "success" if added else "error")
    return redirect(url_for("admin_destinations"))

@app.route("/admin/photo/delete/<int:photo_id>", methods=["POST"])
@admin_required
def admin_photo_delete(photo_id):
    with connect(CONTENT_DB) as db:
        row = db.execute("SELECT * FROM destination_photos WHERE id=?", (photo_id,)).fetchone()
        if row:
            try: os.remove(os.path.join(UPLOAD_DIR, row["filename"]))
            except OSError: pass
            db.execute("DELETE FROM destination_photos WHERE id=?", (photo_id,))
            dest_id = row["destination_id"]
        else: abort(404)
    flash("Photo deleted.", "success")
    return redirect(url_for("admin_destinations"))

@app.route("/admin/testimonials")
@admin_required
def admin_testimonials():
    with connect(CONTENT_DB) as db:
        rows = db.execute("SELECT * FROM testimonials ORDER BY id DESC").fetchall()
    return render_template("admin/testimonials.html", rows=rows)

@app.route("/admin/testimonial/save", methods=["POST"])
@admin_required
def admin_testimonial_save():
    d = request.form
    name, review = d.get("customer_name","").strip(), d.get("review","").strip()
    if not name or not review:
        flash("Customer name and review are required.", "error")
        return redirect(url_for("admin_testimonials"))
    photo_url = d.get("photo_url","").strip()
    with connect(CONTENT_DB) as db:
        if d.get("id"):
            db.execute("UPDATE testimonials SET customer_name=?,designation=?,review=?,photo_url=?,rating=?,active=? WHERE id=?",
                       (name,d.get("designation","Traveller"),review,photo_url,int(d.get("rating") or 5),1 if d.get("active") else 0,d["id"]))
        else:
            db.execute("INSERT INTO testimonials(customer_name,designation,review,photo_url,rating,active,created_at) VALUES(?,?,?,?,?,?,?)",
                       (name,d.get("designation","Traveller"),review,photo_url,int(d.get("rating") or 5),1 if d.get("active") else 0,datetime.now().isoformat(timespec="seconds")))
    flash("Testimonial saved.", "success")
    return redirect(url_for("admin_testimonials"))

@app.route("/admin/testimonial/delete/<int:item_id>", methods=["POST"])
@admin_required
def admin_testimonial_delete(item_id):
    with connect(CONTENT_DB) as db:
        db.execute("DELETE FROM testimonials WHERE id=?", (item_id,))
    flash("Testimonial deleted.", "success")
    return redirect(url_for("admin_testimonials"))

@app.errorhandler(404)
def not_found(e): return render_template("404.html"),404

if __name__ == "__main__":
    app.run(debug=True)
