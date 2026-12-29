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

## Estimate review workflow

Officer submissions are saved with a unique estimate ID, submitted cargo and operational details, predicted total and per-unit costs, submitter, submission date, and review status. Officers can revisit their estimate history, download a PDF report, and edit an estimate when the COO requests corrections. Resubmitted corrections return to **Pending Review**.

The COO overview provides estimate counts, average estimated cost, cargo-category totals, six-month submission trends, employee activity, and a pending review queue. COO decisions can approve, reject, or request corrections; rejection and correction requests require a note. Estimate records are created automatically on startup for the configured SQLAlchemy database. For Supabase deployments, apply the estimates-table migration in `supabase/migrations/20261229100000_create_estimates_table.sql`.

## Train the cost prediction model

Install the packages in `requirements.txt`, then train and compare the baseline models:

```powershell
python scripts/process_dataset.py
python scripts/train_model.py
```

The processing step validates the current raw CSV, removes identifiers and cost-component/disruption leakage, and writes the model-ready CSV. Training makes a reproducible 80/20 train/test split and evaluates Ridge Regression, Extra Trees, and Random Forest using MAE and RMSE in BDT plus R². It selects the lowest-MAE model, refits its complete preprocessing-and-regression pipeline on all processed rows, and saves it to `artifacts/cargo_cost_model.joblib`. Categorical encoding and numeric/categorical imputation are fitted inside each pipeline, so no manual CSV encoding or imputation is needed.

The `/predict-cost` officer form matches the model feature schema and uses the saved pipeline for estimates. Vercel runs `scripts/build_pipeline.py` during its build to process the raw CSV and train the matching model artifact; keep the edited raw CSV in the deployed repository. The Vercel build fails clearly if processing or training fails instead of deploying an app that cannot make predictions.

For Vercel, configure `DATABASE_URL` to a persistent PostgreSQL database, plus `COO_PASSWORD` and a persistent `SESSION_SECRET` in the project’s environment settings. Do not rely on the local SQLite fallback for deployed user accounts.

https://port-cargo.vercel.app/
