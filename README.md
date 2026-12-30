# STAT KKU | Room Booking

Bilingual Streamlit application for the Department of Statistics, Khon Kaen University. Google OpenID Connect authenticates users; a Google Apps Script web app mediates access to the existing Google Sheet and sends notification emails using MailApp. No Gmail inbox access, Sheets service account or SMTP password is required.

## Features
- Verified Google sign-in; requester email comes from the login, not the form.
- Live room and instructor directories; seat capacity checked server-side.
- Room schedule (time and status only), new booking, personal request history, assigned-instructor approval queue.
- Pending requests hold the interval; approved requests continue to hold it, disapproved requests release it. Adjacent intervals are allowed. Same-day bookings only; start must be in the future, ICT.
- Email to selected instructor containing a review link; only that instructor can approve/disapprove after signing in. Status and audit columns update in Sheets; requester receives decision email. Failed instructor notification may be retried by requester.
- Apps Script lock serializes application writes; request UUID provides retry idempotency within the current session. The spreadsheet must not be directly edited during application use. This is a departmental MVP, not a transactional database or a substitute for admin oversight.
hare Apps Script editing access with untrusted users.
