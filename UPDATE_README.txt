UPDATED FULL PROJECT
====================
This is the complete TerraStriders project, not a code-only patch.

For the safest update:
1. Stop Flask with Ctrl+C.
2. Back up your existing terrastriders.db and static/uploads folder.
3. Extract this ZIP to a NEW folder first, such as C:\TerraStriders-Updated.
4. Open that new folder in VS Code and follow README.txt.
5. If you need to retain newer website data from your old project, copy your
   backed-up/current terrastriders.db and static/uploads into the new folder
   before starting the app (replace the included snapshot with your newer copy).
6. Install requirements, reset the admin password if needed, and run py app.py.

The first successful password login for an account without a TOTP secret opens
Google Authenticator enrollment. Scan the QR code and verify the six-digit code.
After enrollment, every new admin login requires username, password, and TOTP.
