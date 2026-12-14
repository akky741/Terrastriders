TerraStriders update — public reviews/testimonials removed

Changes:
- Removed the Traveller Reviews / Testimonials section from the homepage.
- Removed the public review submission form.
- Removed footer links to Testimonials and the Google review submission page.
- Removed the Reviews manager shortcut from the admin dashboard.
- Removed the homepage's unused reviews database query/context variable.

Data safety:
- Existing SQLite databases and uploaded media are preserved in this project archive.
- Existing review records are NOT deleted from the database; they are simply no longer displayed on the public homepage.
- Legacy review/admin routes and tables are retained to avoid destructive schema changes.

Validation performed:
- app.py Python syntax compilation passed.
- All 25 Jinja templates parsed successfully.
- A live Flask request test could not be run in this environment because Flask dependencies could not be installed here. Run the project locally with its requirements installed before deployment.
