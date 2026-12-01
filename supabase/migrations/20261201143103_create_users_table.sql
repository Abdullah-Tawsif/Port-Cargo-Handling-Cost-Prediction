/*
# Create users table for Port Cargo Handling Cost Estimation System

1. New Tables
- `users`
  - `id` (integer, primary key, auto-increment identity)
  - `full_name` (text, not null) — employee's display name
  - `username` (text, unique, not null) — login name assigned by the COO
  - `email` (text, unique, not null) — company email
  - `employee_id` (text, unique, not null) — HR employee identifier
  - `password_hash` (text, not null) — PBKDF2-SHA256 hash (salt:iterations:hex digest)
  - `role` (text, not null, check in 'COO' or 'Officer/Executive')
  - `is_active` (boolean, default true) — account enabled flag
  - `created_at` (timestamptz, default now())
  - `updated_at` (timestamptz, default now())

2. Security
- Enable Row Level Security on `users`.
- This app is a server-rendered FastAPI application that connects with a
  privileged (service) connection string; the browser never talks to Postgres
  directly. All access flows through the app after its own login check.
- RLS is enabled and denies the `anon`/`authenticated` API roles by default
  (no policies granted to them), while `service_role` retains full access via
  explicit GRANTs.

3. Notes
- Idempotent: safe to re-run.
- The `role` check constraint matches the two supported roles in the app.
- The seed COO row is inserted by a later bootstrap step, not here.
*/

CREATE TABLE IF NOT EXISTS public.users (
  id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  full_name text NOT NULL,
  username text NOT NULL UNIQUE,
  email text NOT NULL UNIQUE,
  employee_id text NOT NULL UNIQUE,
  password_hash text NOT NULL,
  role text NOT NULL CHECK (role IN ('COO', 'Officer/Executive')),
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_users_role ON public.users (role);

ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;

-- The server-rendered app connects as the privileged DB user (service role);
-- anon/authenticated Data API roles get no policies and therefore no access.
GRANT SELECT, INSERT, UPDATE, DELETE ON public.users TO service_role;
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.sequences WHERE sequence_name = 'users_id_seq' AND sequence_schema = 'public') THEN
    EXECUTE 'GRANT USAGE ON SEQUENCE public.users_id_seq TO service_role';
  END IF;
END $$;
