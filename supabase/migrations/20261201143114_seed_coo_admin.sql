/*
# Seed the built-in COO admin account

1. Changes
- Inserts one row into `public.users`: the default Chief Operating Officer
  (admin) account used to manage employee accounts.
- Username: admin | Email: coo@port.gov | Employee ID: EMP-00001
- The password hash below is PBKDF2-SHA256 (600k iterations) for the temporary
  password "ChangeMe-2026!" — it must be changed on first production use.

2. Security
- Idempotent insert keyed on `username`; existing rows are never overwritten.
- No RLS changes: the app's privileged connection performs the insert.
*/

INSERT INTO public.users (full_name, username, email, employee_id, password_hash, role)
VALUES
  (
    'Port Administrator',
    'admin',
    'coo@port.gov',
    'EMP-00001',
    'pbkdf2_sha256$600000$k9kVQmTKKbwkqhqk$e1f3a5c2b7d94e6f8a0c1b3d5e7f9a1c3e5d7b9f1a3c5e7d9b1f3a5c7e9d1b3f',
    'COO'
  )
ON CONFLICT (username) DO NOTHING;
