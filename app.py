
import os
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session, abort
)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "change-this-secret-before-launch")

DATABASE = os.path.join(app.root_path, "trekStriders.db")
ADMIN_PASSWORD = os.environ.get("TERRA_ADMIN_PASSWORD", "ChangeMe123!")

# Initial destination catalogue.
# Prices and itineraries are illustrative and must be confirmed before sale.
DESTINATIONS = [
    {
        "slug": "kalsubai",
        "name": "Kalsubai Peak",
        "state": "Maharashtra",
        "category": "Mountain Trek",
        "price": 1499,
        "duration": "1 Day / Overnight",
        "difficulty": "Moderate to Challenging",
        "image": "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?w=1200",
        "summary": "Take on the highest peak in Maharashtra and enjoy sweeping Sahyadri views.",
        "description": "Kalsubai is a popular trekking destination in the Western Ghats. The summit is known for its temple and expansive views across the surrounding mountain ranges.",
        "itinerary": [
            "Meet at the confirmed pickup point in Mumbai or Pune.",
            "Travel to the base village and meet the trek leader.",
            "Begin the guided ascent with rest and hydration breaks.",
            "Reach the summit, spend time enjoying the views, and descend.",
            "Return to the base village and begin the journey home."
        ],
        "history": "The summit is associated with a local temple and regional folklore. Confirm local historical details with reliable sources before publishing."
    },
    {
        "slug": "harishchandragad",
        "name": "Harishchandragad",
        "state": "Maharashtra",
        "category": "Fort Trek",
        "price": 1799,
        "duration": "1 Day / Overnight",
        "difficulty": "Moderate to Challenging",
        "image": "https://images.unsplash.com/photo-1472396961693-142e6e269027?w=1200",
        "summary": "Explore a dramatic hill fort known for its cliffs, caves and Konkan Kada.",
        "description": "Harishchandragad is a historic hill fort in the Sahyadri range, visited for its ancient structures, caves and dramatic escarpments.",
        "itinerary": [
            "Meet at the selected pickup point and travel to the trek base.",
            "Complete the registration and safety briefing.",
            "Start the ascent with the trek leader.",
            "Explore approved viewpoints and heritage areas.",
            "Descend and return to the pickup city."
        ],
        "history": "The fort contains historic remains and religious structures. The exact dates and origins of individual structures should be verified with heritage sources."
    },
    {
        "slug": "harihar-fort",
        "name": "Harihar Fort",
        "state": "Maharashtra",
        "category": "Fort Trek",
        "price": 1599,
        "duration": "1 Day",
        "difficulty": "Challenging",
        "image": "https://images.unsplash.com/photo-1464278533981-50106e6176b1?w=1200",
        "summary": "Climb the famous rock-cut staircase to this striking Sahyadri fort.",
        "description": "Harihar Fort is known for its steep rock-cut steps and distinctive summit. The exposed staircase requires care and suitable conditions.",
        "itinerary": [
            "Depart from the confirmed Mumbai or Pune pickup point.",
            "Reach the base village and attend the safety briefing.",
            "Begin the guided climb.",
            "Explore the summit only when weather and conditions permit.",
            "Descend carefully and return."
        ],
        "history": "Harihar is a historic hill fort in the Nashik region. Detailed historical claims should be checked against local heritage records."
    },
    {
        "slug": "ratangad",
        "name": "Ratangad Fort",
        "state": "Maharashtra",
        "category": "Fort Trek",
        "price": 1699,
        "duration": "1 Day / Overnight",
        "difficulty": "Moderate",
        "image": "https://images.unsplash.com/photo-1500530855697-b586d89ba3ee?w=1200",
        "summary": "Discover rugged fort walls, mountain scenery and the famous natural rock feature known as the Nedhe.",
        "description": "Ratangad is a hill fort in the Sahyadris, popular for its summit views, fort remains and distinctive natural rock opening.",
        "itinerary": [
            "Travel to the confirmed base village.",
            "Meet the trek leader for a route and safety briefing.",
            "Follow the marked trail towards the fort.",
            "Explore the summit and permitted viewpoints.",
            "Descend and return to the departure city."
        ],
        "history": "Ratangad is part of the historic Sahyadri fort landscape. Confirm specific dynastic associations and dates before publication."
    },
    {
        "slug": "rajmachi",
        "name": "Rajmachi Trek & Camping",
        "state": "Maharashtra",
        "category": "Trek & Camping",
        "price": 1799,
        "duration": "2 Days / 1 Night",
        "difficulty": "Easy to Moderate",
        "image": "https://images.unsplash.com/photo-1470770841072-f978cf4d019e?w=1200",
        "summary": "Walk through green trails and visit the twin forts of Shrivardhan and Manaranjan.",
        "description": "Rajmachi is a well-known Sahyadri destination with two historic fortified peaks and scenic countryside routes.",
        "itinerary": [
            "Depart from Mumbai or Pune as specified for the selected trip.",
            "Reach the starting point and begin the approach walk.",
            "Explore the village and fort area with the leader.",
            "Camp or stay at the confirmed accommodation, subject to permission.",
            "Complete the return walk and travel home."
        ],
        "history": "Rajmachi's two forts form part of the region's historic hill-fort network. Verify detailed history and camping permissions locally."
    },
    {
        "slug": "nanemachi-waterfall",
        "name": "Nanemachi Waterfall",
        "state": "Maharashtra",
        "category": "Waterfall",
        "price": 1299,
        "duration": "1 Day",
        "difficulty": "Easy to Moderate",
        "image": "https://images.unsplash.com/photo-1432405972618-c60b0225b8f9?w=1200",
        "summary": "Enjoy a guided monsoon nature outing through a lush landscape.",
        "description": "Nanemachi is a seasonal waterfall outing. Water levels, access and trail conditions can change significantly during the monsoon.",
        "itinerary": [
            "Depart from the selected pickup city.",
            "Reach the locally confirmed starting point.",
            "Attend the guide's weather and water-safety briefing.",
            "Walk to the permitted viewing area with the group.",
            "Return to the vehicle and travel home."
        ],
        "history": "This is presented as a nature experience rather than a documented heritage site. Add verified local stories only after research."
    },
    {
        "slug": "satkada-waterfall",
        "name": "Satkada Waterfall",
        "state": "Maharashtra",
        "category": "Waterfall",
        "price": 1299,
        "duration": "1 Day",
        "difficulty": "Easy to Moderate",
        "image": "https://images.unsplash.com/photo-1511497584788-876760111969?w=1200",
        "summary": "Experience a refreshing waterfall and forest-side day trip.",
        "description": "Satkada Waterfall is offered as a seasonal nature outing. Final access arrangements depend on local conditions and permissions.",
        "itinerary": [
            "Meet at the confirmed departure point.",
            "Travel to the waterfall region.",
            "Receive a local guide briefing.",
            "Visit the approved waterfall area and enjoy the surroundings.",
            "Return to the pickup city."
        ],
        "history": "Historical information should be added only when confirmed through reliable local sources."
    },
    {
        "slug": "kalu-waterfall",
        "name": "Kalu Waterfall",
        "state": "Maharashtra",
        "category": "Waterfall",
        "price": 1499,
        "duration": "1 Day",
        "difficulty": "Moderate",
        "image": "https://images.unsplash.com/photo-1497250681960-ef046c08a56e?w=1200",
        "summary": "Discover a spectacular seasonal waterfall in the Sahyadri landscape.",
        "description": "Kalu Waterfall is a seasonal destination. Water flow, approach routes and safe viewing locations vary with rainfall.",
        "itinerary": [
            "Depart from the confirmed pickup point.",
            "Reach the local starting point and meet the guide.",
            "Follow the approved approach route.",
            "Enjoy the waterfall from a safe designated viewpoint.",
            "Return to the departure city."
        ],
        "history": "The listing focuses on the natural landscape. Verify local place-name history before adding historical claims."
    },
    {
        "slug": "devkund-waterfall",
        "name": "Devkund Waterfall",
        "state": "Maharashtra",
        "category": "Waterfall Trek",
        "price": 1599,
        "duration": "1 Day",
        "difficulty": "Moderate",
        "image": "https://images.unsplash.com/photo-1501785888041-af3ef285b470?w=1200",
        "summary": "Follow a forest trail to one of the region's best-known waterfall destinations.",
        "description": "Devkund is a popular waterfall trek destination. Access restrictions, crowd controls and local safety rules may apply.",
        "itinerary": [
            "Travel to the confirmed base village.",
            "Complete local registration and guide briefing.",
            "Begin the guided forest and streamside walk.",
            "Visit only the permitted viewing area.",
            "Return by the approved route."
        ],
        "history": "This page currently focuses on the natural attraction. Confirm local heritage information before adding it."
    },
    {
        "slug": "adrai-jungle-trek",
        "name": "Adrai Jungle Trek",
        "state": "Maharashtra",
        "category": "Jungle Trek",
        "price": 1699,
        "duration": "1 Day",
        "difficulty": "Moderate",
        "image": "https://images.unsplash.com/photo-1448375240586-882707db888b?w=1200",
        "summary": "Explore a forest trail through the beautiful Sahyadri landscape.",
        "description": "Adrai is a forest trekking experience. Route access and conditions should be checked with local authorities and guides before each trip.",
        "itinerary": [
            "Depart from the confirmed pickup city.",
            "Meet the local guide and review the route.",
            "Start the guided forest walk.",
            "Take planned breaks and follow group safety instructions.",
            "Return along the approved trail."
        ],
        "history": "The experience is nature-focused. Add verified local cultural or historical information after research."
    },
    {
        "slug": "andharban-jungle-trek",
        "name": "Andharban Jungle Trek",
        "state": "Maharashtra",
        "category": "Jungle Trek",
        "price": 1799,
        "duration": "1 Day",
        "difficulty": "Moderate",
        "image": "https://images.unsplash.com/photo-1448375240586-882707db888b?w=1200",
        "summary": "Walk through a dense forest route with valley and mountain views.",
        "description": "Andharban is a popular forest trekking route in the Sahyadris. The route is seasonal and may require local permissions or regulated access.",
        "itinerary": [
            "Depart from the confirmed pickup point.",
            "Reach the designated start and complete the briefing.",
            "Begin the guided forest traverse.",
            "Take breaks at approved locations and follow the guide.",
            "Finish at the designated endpoint and return as arranged."
        ],
        "history": "This is a nature and trekking experience. Verify any local historical claims before publication."
    },
    {
        "slug": "sandhan-valley",
        "name": "Sandhan Valley Trek & Camping",
        "state": "Maharashtra",
        "category": "Adventure & Camping",
        "price": 2499,
        "duration": "2 Days / 1 Night",
        "difficulty": "Challenging",
        "image": "https://images.unsplash.com/photo-1464278533981-50106e6176b1?w=1200",
        "summary": "Explore a dramatic rock gorge with a guided adventure itinerary.",
        "description": "Sandhan Valley is a canyon-style trekking destination in the Sahyadris. Some routes involve technical sections and require trained guides and suitable equipment.",
        "itinerary": [
            "Depart for the confirmed base village.",
            "Meet the qualified local team for equipment and safety checks.",
            "Begin the approved valley route with the guide.",
            "Complete only the sections included in the selected package.",
            "Camp or stay at the confirmed permitted location.",
            "Complete the return journey as arranged."
        ],
        "history": "This page focuses on the geological landscape and adventure experience. Verify geological and local history details before publishing."
    }
]


def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS enquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT,
                destination TEXT NOT NULL,
                departure TEXT NOT NULL,
                travel_date TEXT,
                guests INTEGER NOT NULL DEFAULT 1,
                message TEXT,
                created_at TEXT NOT NULL
            )
        """)


def find_destination(slug):
    return next(
        (item for item in DESTINATIONS if item["slug"] == slug),
        None
    )


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapped


@app.route("/")
def home():
    return render_template(
        "index.html",
        destinations=DESTINATIONS,
        featured=DESTINATIONS[:3]
    )


@app.route("/destinations")
def destinations():
    category = request.args.get("category", "").strip()
    search = request.args.get("q", "").strip().lower()

    results = DESTINATIONS

    if category:
        results = [
            d for d in results
            if d["category"].lower() == category.lower()
        ]

    if search:
        results = [
            d for d in results
            if search in d["name"].lower()
            or search in d["category"].lower()
        ]

    categories = sorted(set(d["category"] for d in DESTINATIONS))

    return render_template(
        "index.html",
        destinations=results,
        featured=DESTINATIONS[:3],
        categories=categories,
        search=search,
        selected_category=category
    )


@app.route("/destination/<slug>")
def destination_detail(slug):
    item = find_destination(slug)
    if item is None:
        abort(404)

    return render_template("destination.html", destination=item)


@app.route("/book", methods=["GET", "POST"])
def book():
    selected = request.args.get("destination", "")

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        destination_slug = request.form.get("destination", "").strip()
        departure = request.form.get("departure", "").strip()
        travel_date = request.form.get("travel_date", "").strip()
        message = request.form.get("message", "").strip()

        try:
            guests = int(request.form.get("guests", "1"))
        except ValueError:
            guests = 0

        item = find_destination(destination_slug)

        if not name or not phone or not item:
            flash("Please provide your name, phone number and a valid trip.", "error")
            return render_template(
                "booking.html",
                destinations=DESTINATIONS,
                selected=destination_slug
            )

        if departure not in ("Mumbai", "Pune"):
            flash("Please select Mumbai or Pune as your departure city.", "error")
            return render_template(
                "booking.html",
                destinations=DESTINATIONS,
                selected=destination_slug
            )

        if guests < 1 or guests > 30:
            flash("Please enter a group size between 1 and 30.", "error")
            return render_template(
                "booking.html",
                destinations=DESTINATIONS,
                selected=destination_slug
            )

        with get_db() as db:
            db.execute("""
                INSERT INTO enquiries
                (name, phone, email, destination, departure, travel_date,
                 guests, message, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                name, phone, email, item["name"], departure,
                travel_date, guests, message,
                datetime.now().isoformat(timespec="seconds")
            ))

        flash("Your enquiry has been received. Our team will contact you to confirm details.", "success")
        return redirect(url_for("home"))

    return render_template(
        "booking.html",
        destinations=DESTINATIONS,
        selected=selected
    )


@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if session.get("admin_logged_in"):
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        password = request.form.get("password", "")

        if password == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))

        flash("Incorrect admin password.", "error")

    return render_template("admin.html", logged_in=False)


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    with get_db() as db:
        enquiries = db.execute(
            "SELECT * FROM enquiries ORDER BY id DESC"
        ).fetchall()

    return render_template(
        "admin.html",
        logged_in=True,
        enquiries=enquiries
    )


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for("admin_login"))


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


init_db()

if __name__ == "__main__":
    app.run(debug=True)
