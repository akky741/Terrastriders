"""Offline admin password reset helper. Run from the project directory."""
from getpass import getpass
from app import CONTENT_DB, connect, generate_password_hash

password = getpass("New admin password (minimum 12 characters): ")
confirm = getpass("Confirm new password: ")
if len(password) < 12:
    raise SystemExit("Password must be at least 12 characters.")
if password != confirm:
    raise SystemExit("Passwords do not match.")
with connect(CONTENT_DB) as db:
    db.execute(
        "INSERT INTO settings(key,value) VALUES('admin_password_hash',?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (generate_password_hash(password),),
    )
print("Admin password updated. Sign in with the new password and your authenticator code.")
