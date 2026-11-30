# STAT KKU | Room Booking

Bilingual Streamlit application for the Department of Statistics, Khon Kaen University. Google OpenID Connect authenticates users; a Google Apps Script web app mediates access to the existing Google Sheet and sends notification emails using MailApp. No Gmail inbox access, Sheets service account or SMTP password is required.

## Features
- Verified Google sign-in; requester email comes from the login, not the form.
- Live room and instructor directories; seat capacity checked server-side.
- Room schedule (time and status only), new booking, personal request history, assigned-instructor approval queue.
- Pending requests hold the interval; approved requests continue to hold it, disapproved requests release it. Adjacent intervals are allowed. Same-day bookings only; start must be in the future, ICT.
- Email to selected instructor containing a review link; only that instructor can approve/disapprove after signing in. Status and audit columns update in Sheets; requester receives decision email. Failed instructor notification may be retried by requester.
- Apps Script lock serializes application writes; request UUID provides retry idempotency within the current session. The spreadsheet must not be directly edited during application use. This is a departmental MVP, not a transactional database or a substitute for admin oversight.

## 1. Google Sheet and Apps Script

The inspected workbook is `STAT room booking`. Back it up (and preferably test with a copy before going live). No data was modified during development. Sheet ID: `1dLnQKDTfDEm9GD2n_qn2Lh9-VDluvYCet2c_in1j_gs`. Use the copy ID during testing.

1. In the spreadsheet, Extensions > Apps Script. Paste `apps_script/Code.gs` into the editor. Set project and spreadsheet time zone to Asia/Bangkok.
2. Project Settings > Script Properties, add:
   - `SPREADSHEET_ID`: spreadsheet ID above (or test copy ID).
   - `API_SECRET`: cryptographically random secret, at least 32 characters. Generate locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
   - `APP_URL`: final Streamlit URL, e.g. `https://YOUR-APP.streamlit.app` (no path).
   - `ALLOWED_DOMAINS` (optional): comma-separated Google email domains, e.g. `kku.ac.th,gmail.com`. Blank permits any verified Google account; exact instructor addresses listed in the directory are allowed even if outside these domains. Set your department policy before launch.
3. Run `setup()` once in the editor; approve Google permissions as spreadsheet owner. It validates the exact existing headers and adds metadata headers M:S only if those columns are free. It will not silently replace existing unrelated content. If setup fails, resolve the reported conflict on the backup/test copy first.
4. Deploy > New deployment > Web app. Execute as **Me**; Who has access **Anyone** (including unauthenticated callers). The endpoint is protected by the private API secret shared only with Streamlit; it rejects unauthenticated backend calls. If your institution disallows anonymous web app deployment, an alternative authenticated backend is required. Copy the `/exec` URL (not `/dev`). When updating code, edit deployment and publish a new version.
5. Restrict Sheet edit access to trusted administrators only. Students must not have direct Sheet access; instructors use the app rather than editing Status directly. Protect the Booking, Rooms, Instructor/Advisor tabs from untrusted edits and keep sharing private. Spreadsheet owners/admins remain able to edit and are trusted. Do not publish the Sheet to the web. Do not share Apps Script editing access with untrusted users.

### Existing schema (preserved)

Booking: A Date, B Room, C Start, D Duration, E End (formula =C[row]+D[row]), F Propose (purpose), G Description, H Email, I Name, J Instructor/Advisor, K Status, L Notes. Added M Request ID, N Participants, O Advisor Email, P Created At, Q Decision By, R Decision At, S Advisor Notification. `Rooms`: Room, Capacity. `Instructor/Advisor`: Name, Email (unique name; valid email). App writes numeric date/time/duration and preserves the end-time formula pattern. Existing records with room names but no request ID are visible as appropriate and reserve their time unless rejected, but cannot be approved via the app; administrator should migrate or resolve those before launch. Blank template rows without room names are ignored. Unrecognized existing statuses are treated as Pending, and malformed intervals block that room until corrected.

## 2. Google OAuth

1. Visit https://console.cloud.google.com/ and select/create the department's project. Google Auth Platform > Branding, Audience and Clients. Configure the consent screen, create a Web application OAuth client. Select Internal for institution-only Google Workspace accounts if permitted; External for personal Gmail, and add test users during testing. Publish the consent screen when ready according to Google requirements.
2. Register exact Authorized redirect URI `https://YOUR-APP.streamlit.app/oauth2callback`. For local testing also register `http://localhost:8501/oauth2callback`. Use your actual selected Streamlit subdomain. Configure authorized domains as required by Google/Streamlit.
3. Copy client ID and secret. Generate a **separate** random `cookie_secret` with the same Python command. Never commit any of these secrets to GitHub, expose them to students, or paste them in public chats.

## 3. GitHub and Streamlit Community Cloud

1. Create a new repository (suggested: `stat-kku-room-booking`) under your GitHub account. Extract the ZIP. Upload **all** files/folders including `.streamlit` and `.gitignore`; do not upload real secrets. Alternatively:

   ```bash
   git init -b main
   git add .
   git commit -m "Initial STAT KKU room booking app"
   git remote add origin https://github.com/YOUR-USERNAME/stat-kku-room-booking.git
   git push -u origin main
   ```

2. Visit https://share.streamlit.io/ > Create app > Deploy from GitHub. Select repository, branch `main`, main file `app.py`, and the chosen subdomain. Choose an app visibility that permits intended users to reach its own Google Sign-In page.
3. Advanced settings > Secrets: copy contents of `.streamlit/secrets.example.toml` and fill in your real OAuth values, redirect URI, Apps Script `/exec` URL and matching `API_SECRET`. Save secrets only in the dashboard or local `.streamlit/secrets.toml` (ignored by Git). Deploy.
4. If the final URL differs, update Google OAuth redirect URI, Streamlit secrets and Apps Script `APP_URL` together.

### Local run

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .streamlit/secrets.example.toml .streamlit/secrets.toml
# Fill in secrets and use http://localhost:8501/oauth2callback for local testing.
streamlit run app.py
```

## 4. Acceptance test before production

Use a copy of the real Sheet, test-only advisor and requester accounts, and a separate Apps Script deployment. Never use real instructor emails for test notifications unless authorized.

- Sign in as requester; check room capacity, schedule, and verified requester email. Submit a future reservation; check A:S and End formula, Pending status and instructor email.
- Try an overlapping interval, over-capacity request, past start or reversed interval; verify rejection. Check back-to-back interval works. Try simultaneous requests from two accounts; one should be rejected.
- Sign in as a different instructor; verify request cannot be accessed or approved. Sign in as assigned instructor and follow email link; approve. Verify K, L, Q, R and requester email. Repeat with disapproval and verify slot becomes available.
- Verify ordinary user sees only own requests; public schedule excludes requester details. Check invalid secret requests return Unauthorized. Check quota/failed notification and retry path. Review Apps Script execution logs.

## Tests and limitations

`node tests/backend.test.js` checks conflict, authorization, privacy filtering, validation and audit-column logic using mock services. `python -m py_compile app.py` checks Python syntax. These are not live integration tests; deployment, OAuth, actual mail delivery, and Sheet writes require your credentials/configuration and must be tested before launch. Apps Script email/execution quotas apply. Pending requests do not expire automatically; an assigned advisor should reject stale requests, and an administrator should manage exceptional cancellations. No real users, credentials or directory records are stored in source code. Streamlit session state is not a durable request queue; if a network error follows a write, check My requests before starting a new submission. Anyone with access to the backend secret or spreadsheet owner access is trusted; rotate the secret immediately if compromised.

Documentation: https://docs.streamlit.io/develop/tutorials/authentication/google · https://developers.google.com/apps-script/guides/web · https://developers.google.com/apps-script/reference/lock/ · https://developers.google.com/apps-script/reference/mail/mail-app
