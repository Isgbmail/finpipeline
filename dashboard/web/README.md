# Angular dashboard

This standalone Angular 22 application is served by Nginx in Docker. Its
`/api` requests are proxied to the internal FastAPI service; no database
credentials are included in browser code.

For local development, run `npm ci` and `npm start`. The development proxy
targets `http://localhost:8000`; see the repository root README for starting
the local API with its read-only PostgreSQL role.
