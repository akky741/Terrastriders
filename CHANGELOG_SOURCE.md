# TerraStriders source update notes

This delivery is based on the uploaded `Terrastriders.rar` project and retains its SQLite databases and uploaded destination images.

## Updated
- Added a round SVG TerraStriders mark as the default logo; the admin can upload a replacement logo.
- Added the nested Destinations navigation: State → Category → Adventure.
- Added missing `terra-home.css` and completed the homepage styling and responsive navigation.
- Made hero, Why TerraStriders and footer copy editable from Admin → Website settings.
- Added database migration for the older `business_address`, `logo_path`, `destination_photos` and `testimonials` fields/tables.
- Added password-only admin sign-in plus SMS OTP password recovery locked to `+91 7304681901` through Twilio Verify.
- Added salted password hashing, a short password-reset verification window, and CSRF checks on POST forms.
- Added `.env.example`, Windows run script and Render deployment blueprint.

## Important setup
- SMS recovery requires a configured Twilio Verify Service and its credentials in `.env` / deployment environment variables.
- The initial password is the `ADMIN_PASSWORD` value at first database initialization. The stored password hash is authoritative afterward.
- The supplied databases contain the existing project data; keep them private and do not commit customer records to a public repository.

## December 2026 website update
- Removed the homepage intro block beginning “YOUR NEXT ESCAPE STARTS HERE”.
- Added a dedicated Campaigns homepage collection alongside Camping; Campaign and Camping remain separate destination categories and routes.
- Added a standalone `/enquiry` page and moved the enquiry form off Contact Us. Contact Us now contains office/contact information and a map.
- Updated the header/footer logo to the user's supplied mountain wordmark.
- Added admin upload controls for a replacement logo and independent background images for the main public page types (including destination detail, booking, custom and payment pages). Background filenames are stored in the existing settings database.
- Existing SQLite databases and destination uploads are retained in the package.


## Update — December 2026
- Reworked the shared navigation for Weekend Treks, Weekend Trips, Backpacking Trips, Camping, Destinations and Contact Us.
- Added pickup-city grouped hover mega menus for the four experience categories.
- Added server-side search and filters for experience name, pickup city and state on all experience listings and Destinations.
- Added the Backpacking Trips category and updated the legacy category migration: old Camping → Backpacking Trip; old Campaign(s) → Camping.
- Updated home experience sections, enquiry category options and admin destination category options.
- Added blurred overlay quote and booking request modals connected to the existing Flask POST routes and SQLite storage.
- Added the TerraStriders black / ember-orange / warm-gold editorial style layer inspired by the supplied visual reference.
- Preserved the supplied databases and uploaded media; excluded the uploaded virtual environment from the delivery ZIP.

## Visual refinement update — 2026-12-09
- Rebalanced the site from a near-black theme to a brighter, premium outdoor palette with consistent typography, surfaces, buttons, forms and footer styling across pages.
- Kept the cinematic home hero while softening its dark overlay for better image detail and readable text.
- Added coordinated rotating hero photo/tint combinations on internal listing and content pages.
- Fixed desktop mega-menu hover continuity so the panel remains open while moving the pointer from the tab into the menu; added keyboard focus support.
- Made destination state groups expand on hover on desktop and remain usable by click/tap on mobile.
- Removed duplicate “plan your next escape” wording from the quote flow.
- Preserved the existing SQLite databases and uploads in the package.

## Homepage call button and upcoming adventures
- Added a fixed green phone-call button linking to `tel:+917304681901` (7304681901).
- Added a homepage Upcoming Treks & Trips showcase with up to four selectable adventure cards.
- Added the admin page `/admin/upcoming` and a dashboard shortcut so administrators can select and order up to four published destinations.
- Each homepage card links directly to its selected destination detail page.
- Added a dedicated responsive stylesheet for the new section and call control.
- Added the `home_upcoming_slots` table additively during database initialization; existing destination, enquiry, booking, and content records are not rewritten.


## Homepage background and direct call control
- Cleared the legacy screenshot-based `bg_home` setting and removed its uploaded screenshot asset.
- Forced the homepage hero to use the clean text-free shared mountain photograph.
- Added a green direct `tel:` call button across public pages.
- Added a dedicated editable call-button number in Admin > Website Settings (default: 7304681901).


## December 10, 2026 – Enquiry, WhatsApp CTA, typography and logo wiring
- Renamed the header quote action to a direct Enquiry navigation link.
- Reworked the Enquiry page as a dark frosted-glass form over a blurred mountain background. Submissions are saved before redirecting to the admin-configured WhatsApp number.
- Added a centered homepage “Plan your next Escape” CTA that opens WhatsApp with a prefilled message. The homepage “Get me a quote” CTA also opens WhatsApp.
- Reused the logo selected in Website Settings in the public header and footer.
- Clarified the admin WhatsApp number setting and added a current-logo preview.
- Increased small public text sizes and improved light-text contrast for dark-theme surfaces.

## 2026-12-11 — Dark admin and motion polish
- Applied a consistent dark-glass theme to every admin page, card, form, dashboard tile, and data table; admin typography now uses high-contrast white/light text with gold accents.
- Unified dark styling for remaining public booking, enquiry, detail, and content cards so text remains legible in the dark theme.
- Added lightweight IntersectionObserver scroll reveals, hero text stagger-in, card image hover zoom, button lift/press/arrow micro-interactions, and reduced-motion support.
- Added a decorative trail elevation profile to the admin dashboard; its SVG path draws itself on entering the viewport. It is explicitly an illustrative profile, not operational telemetry or measured elevation data.
- Added a subtle spinning gold accent ring around the header crest on hover.
- Motion is implemented with opacity and transform (plus SVG stroke-dashoffset for the profile line); no width, height, or margin animation is used.

## 2026-12-11 — Music discovery, Google reviews, security and SEO
- Changed trek, trip and camp destination title text to light white in dark theme.
- Added a homepage music discovery card with online song search, five-result display, available previews, and Apple Music/iTunes track links; YouTube Music search is the fallback if catalogue search is unavailable.
- Added admin controls for music card width, height and initial search phrase.
- Moved the reviews section to the bottom of the homepage, ordered reviews newest-first by timestamp, and added a visible Google Reviews hyperlink plus per-review source links.
- Added production security headers, secure-cookie defaults for production, admin login throttling, and a requirement for a configured secret/admin password on first database initialization.
- Added generated `/sitemap.xml` and `/robots.txt` routes and canonical/Open Graph metadata.
- Documented production secret, HTTPS, persistent storage, Google Business Profile API, backup and Search Console setup requirements.

## 2026-12-12 — Homepage expedition dashboard and visitor reviews
- Added a right-side homepage expedition console inspired by the supplied reference image.
- The console uses the Admin-selected upcoming adventures (and falls back to active catalogue items if no upcoming slots are configured), with selectable tabs and a category-wise column chart.
- Added direct Inspect Route links to each selected destination detail page and Select Spot links to its booking form.
- Added a public visitor review form with CSRF protection, basic validation and a honeypot field; submitted reviews are immediately visible and newest-first.
- Standardised homepage review cards to a fixed size and retained horizontal left-to-right scrolling.
