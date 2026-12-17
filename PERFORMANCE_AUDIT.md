# Performance audit

The baseline workspace fetched customers, airlines and all bookings together on entry. The booking list loaded every matching passenger collection. The provider service allocated a client on construction, and the UI bundled chat into the first page.

Changes include bounded booking and directory lists, customer and status indexes, a six-connection maximum per backend worker, a persistent Duffel HTTP client, Gemini timeouts and a bounded context of complete turns. The React workspace, staff pages and chat load as separate chunks. Request logs carry route templates, status and timing, without request bodies or query strings.

Measure first request after idle separately from warm requests. Use route-template timing, bounded page sizes and database indexes before tuning deployment size. Configure the runtime for pooled Neon connections and migrations for a direct connection. Treat fares and offers as short-lived provider data.

Render Free services spin down after inactivity. An always-on instance is appropriate for production where users need predictable first-response times. [Render cold starts](https://render.com/articles/do-render-apps-sleep-or-have-cold-starts)
