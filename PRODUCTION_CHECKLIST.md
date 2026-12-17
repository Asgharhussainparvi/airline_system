# Production readiness checklist

- [ ] Confirm a restorable Neon backup and run migrations against a staging Neon branch using a direct connection.
- [ ] Compare legacy customer, booking, conversation and draft counts and check recovery on a representative staging order.
- [ ] Verify approved legacy identity mappings using independent records and have a second operator review them.
- [ ] Bootstrap an admin, verify live account email delivery, exercise invitations and resets, and check role changes and session revocation over HTTPS.
- [ ] Verify customer isolation, employee access and browser navigation against the actual staging URLs.
- [ ] Verify the Render and Vercel rollout and rollback procedure. Review cold start latency for the expected traffic.
- [ ] Confirm cancellation operator access and refund evidence policy. Test records and provider refund quotes must remain separate from real client collections.
- [ ] Run Duffel Test Mode and Gemini end-to-end staging smoke tests using dedicated credentials.
- [ ] Configure access log retention, database expiry cleanup, alerting and account support ownership for the deployment.
- [ ] Publish the feature branch and obtain release approval before merging or deploying to production.
