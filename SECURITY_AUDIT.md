# Security audit

The baseline shared secret granted broad API access and was stored in browser session storage. Booking and conversation lookups lacked an authenticated ownership predicate. Customer email matches cannot establish legacy record ownership.

Use memory-only access tokens, digested opaque session credentials, rotating refresh cookies, exact-origin checks on ambient-cookie operations, and server-side permission checks. Require verification for self-service email accounts and use single-use, expiring account recovery credentials. Prefer deployment through a same-origin API proxy. [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), [OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)

SQLAlchemy uses parameterized statements for the queries reviewed. Render plain user content through React and keep assistant markdown on its default safe renderer. Keep provider tokens, secrets, credentials and passenger details out of logs and browser bundles. The current application has no upload endpoint. The refresh cookie uses an exact-origin check and SameSite=Lax. Hosted sessions use the Secure `__Host-` cookie prefix. Database-backed endpoint scopes apply to bookings, conversations, support and customer records. Role policy remains editable only by administrators.
