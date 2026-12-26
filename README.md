# PortCargo Estimator

## Backend account setup

There is no public registration. Configure the initial administrator in the backend environment before starting the app:

- `COO_USERNAME`
- `COO_EMAIL`
- `COO_EMPLOYEE_ID`
- `COO_PASSWORD` (at least 12 characters)
- `COO_FULL_NAME` (optional; defaults to `Port Operations Admin`)

PowerShell example (replace each value with your own):

```powershell
$env:COO_USERNAME = "admin.username"
$env:COO_EMAIL = "admin@port.gov"
$env:COO_EMPLOYEE_ID = "COO-0001"
$env:COO_PASSWORD = "use-a-unique-secret-of-at-least-12-characters"
$env:COO_FULL_NAME = "Port Operations Admin"
$env:SESSION_SECRET = "set-a-long-random-session-secret"
```

On startup, the app creates the COO account if the configured identity is not already present. Existing passwords are not overwritten. If the configured identity conflicts with an existing account, the app logs an error and skips provisioning. Employee accounts are created by the COO in **User management**.

Existing accounts from before username support are migrated with their employee ID (lowercase) as their username.

Set `SESSION_SECRET` to a persistent, randomly generated secret in deployed environments. Set `SESSION_HTTPS_ONLY=true` when serving the application over HTTPS.

## Run locally

Install the packages in `requirements.txt`, set the COO environment values, then run:

```powershell
python main.py
```

The application uses `DATABASE_URL` when configured and otherwise creates/uses `port_handling.db` in the project directory.

https://port-cargo.vercel.app/
