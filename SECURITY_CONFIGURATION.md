# Security configuration

The API and browser panel use separate credentials.

## Required environment variables

- `API_KEY`: long random secret sent as the `X-API-Key` header for `/data` and `/admin/info`.
- `PANEL_PASSWORD`: separate strong password used only at `/panel/login`.
- `SESSION_SECRET_KEY`: independent random secret used to sign browser sessions. Keep it stable across restarts and never commit it.

Generate independent values with:

```sh
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Run the command separately for each secret. Store the values in the deployment platform's secret manager or environment configuration, not in source control.

## Production settings

Set:

```sh
APP_ENV=production
SESSION_COOKIE_SECURE=true
```

Serve the panel only over HTTPS. The session cookie is HttpOnly, SameSite=Lax, Secure in production by default, and expires after eight hours of inactivity/refreshing use.

## Endpoints

- `/panel/login`: browser login.
- `/panel`: authenticated browser panel.
- Panel write forms require a session CSRF token.
- `/data` and `/admin/info`: continue to require `X-API-Key`.

Do not put API keys or session secrets in HTML, JavaScript, URLs, logs, or client-side storage.

## Operational limitation

Application-level login throttling is not implemented. Before exposing the panel to the public internet, configure request-rate limiting at the reverse proxy or hosting edge and monitor failed login attempts. Rotate credentials if they are exposed.
