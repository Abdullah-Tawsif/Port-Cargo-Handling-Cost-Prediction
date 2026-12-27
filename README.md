# PortCargo Estimator

## Backend account setup

There is no public registration. The built-in administrator uses username `admin`, email `coo@port.gov`, and employee ID `EMP-00001`. Set only the administrator password in the backend environment:

- `COO_PASSWORD` (at least 12 characters)

PowerShell example (replace each value with your own):

```powershell
$env:COO_PASSWORD = "use-a-unique-secret-of-at-least-12-characters"
$env:SESSION_SECRET = "set-a-long-random-session-secret"
```

On startup, the app creates the COO account if that identity is not already present. Existing passwords are not overwritten. If the identity conflicts with an existing account, the app logs an error and skips provisioning. Employee accounts are created by the COO in **User management**.

Existing accounts from before username support are migrated with their employee ID (lowercase) as their username. Set `COO_PASSWORD` in Vercel's backend environment settings; do not put the password in source code, where it would be visible to anyone who can access the repository or deployed assets.

`SESSION_SECRET` is generated automatically if omitted, so it is not required to start locally. Set it to a persistent, randomly generated value in deployed environments so signed login sessions remain valid across app restarts and instances. Set `SESSION_HTTPS_ONLY=true` when serving the application over HTTPS.

## Run locally

Install the packages in `requirements.txt`, set `COO_PASSWORD`, then run:

```powershell
python main.py
```

The application uses `DATABASE_URL` when configured and otherwise creates/uses `port_handling.db` in the project directory.

https://port-cargo.vercel.app/
