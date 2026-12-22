TERRASTRIDERS — FULL WEBSITE + ADMIN PANEL (UPDATED)
====================================================

This package contains the Flask website, admin panel, SQLite database snapshot,
Google Authenticator (TOTP) setup/login flow, editable expedition records,
customer enquiries, website settings, and page text/image editor.

WINDOWS SETUP (VS CODE)
-----------------------
1. Extract this folder to a location such as C:\TerraStriders.
2. Open that folder in Visual Studio Code.
3. Open Terminal > New Terminal.
4. Create and activate the virtual environment:
      py -m venv .venv
      .venv\Scripts\activate
   If activation is blocked in PowerShell, run:
      Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
      .venv\Scripts\Activate.ps1
5. Install packages:
      py -m pip install -r requirements.txt
6. If you do not know the password for the admin account already stored in the
   included database, reset it safely:
      py reset_admin_password.py
   Enter username (usually admin), then choose a new password of at least
   12 characters. The script makes a timestamped database backup first and
   does not delete expeditions, enquiries, settings, or page edits.
7. Start the website:
      py app.py
8. Open the public website:
      http://127.0.0.1:5000
9. Open the admin login:
      http://127.0.0.1:5000/admin/login

GOOGLE AUTHENTICATOR — FIRST-TIME SETUP
---------------------------------------
1. On the admin login page, enter your admin username and password.
2. If authenticator has not yet been activated for the admin account, the app
   redirects to the authenticator setup page and displays a QR code.
3. On your phone, install/open Google Authenticator, tap +, choose Scan a QR
   code, and scan the QR code displayed on your computer.
4. Enter the current six-digit code from Google Authenticator on the setup
   page and click Activate authenticator.
5. You will return to login. Sign in again using username, password, and the
   current six-digit code. Every subsequent new login requires all three.
6. Save the authenticator account securely. The manual setup key is equivalent
   to a password; never share it or post a screenshot of it.

IF LOGIN DOES NOT WORK
----------------------
- Make sure only one copy of `py app.py` is running.
- If the password is unknown, run `py reset_admin_password.py` again.
- Check that the computer's date/time and phone's date/time are set
  automatically; TOTP codes depend on accurate time.
- Do not delete `terrastriders.db`; it stores admin credentials, expeditions,
  enquiries, settings, and page content.
- Do not delete `static/uploads`; it stores uploaded website images.

ADMIN FEATURES
--------------
- Dashboard: summary of expeditions and customer enquiries.
- Treks & Trips: add, edit, and delete expedition records.
- Customer Enquiries: view, edit, and delete saved quote requests.
- Website Settings: update brand name, contact details, tagline, logo, and
  background image.
- Edit / Reset Every Page Word & Image: manage the editable content fields
  discovered from the supplied website content manifest.
- Change Password: update the signed-in admin password.

IMPORTANT DATA / UPDATE NOTE
----------------------------
The ZIP includes the database snapshot that was in the project you uploaded.
Before extracting it over an existing working project, make a copy of your
current `terrastriders.db` and `static/uploads` folder. If you already made
new edits or received enquiries after creating the uploaded ZIP, keep your
newer database and uploads instead of overwriting them with this snapshot.

BACKUPS
-------
Stop Flask and regularly copy `terrastriders.db` and `static/uploads` to a
separate safe location. These files contain your saved website data.

SECURITY
--------
- Admin passwords are stored as one-way hashes.
- Authenticator codes are verified using TOTP; the QR setup secret is private.
- Use a unique, strong admin password and keep your phone secure.
- The included Flask development server is for local testing only. For public
  deployment, use HTTPS, a production WSGI server, persistent storage, CSRF
  protection, login rate limiting, and secure environment-managed secrets.
- Do not commit database files, authenticator secrets, or secret-key files to
  a public GitHub repository.
