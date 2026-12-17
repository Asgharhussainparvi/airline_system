# Implementation plan

1. Introduce identities, sessions, explicit permissions, verified email and customer scoping. Adopt real deep links and independent employee and traveler layouts.
2. Bound list queries, instrument requests and reuse provider connections. Verify the migrations locally against PostgreSQL before staging.
3. Extend the existing booking workflow with customer-visible details and cancellation requests. Keep reconciliation and ambiguity handling in the current services.
4. Record finance activity in decimal amounts with evidence, currency and booking references. Add employee controls, audit history, reporting and notifications.
5. Exercise the legacy suite and new authorization cases, build the frontend, and review the staging and deployment steps before publishing the feature branch.
