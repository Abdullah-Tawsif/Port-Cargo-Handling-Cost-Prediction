CREATE TABLE IF NOT EXISTS public.estimates (
  id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  estimate_id varchar(32) NOT NULL UNIQUE,
  submitted_by_id integer NOT NULL REFERENCES public.users(id),
  cargo_type varchar(100) NOT NULL,
  cargo_quantity double precision NOT NULL,
  quantity_unit varchar(40) NOT NULL,
  details jsonb NOT NULL,
  predicted_cost double precision NOT NULL,
  status varchar(32) NOT NULL DEFAULT 'Pending Review',
  review_note varchar(2000),
  reviewed_by_id integer REFERENCES public.users(id),
  reviewed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_estimates_submitted_by_id
  ON public.estimates (submitted_by_id);
CREATE INDEX IF NOT EXISTS idx_estimates_status
  ON public.estimates (status);
CREATE INDEX IF NOT EXISTS idx_estimates_created_at
  ON public.estimates (created_at);

ALTER TABLE public.estimates ENABLE ROW LEVEL SECURITY;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.estimates TO service_role;
DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM information_schema.sequences
    WHERE sequence_name = 'estimates_id_seq' AND sequence_schema = 'public'
  ) THEN
    EXECUTE 'GRANT USAGE ON SEQUENCE public.estimates_id_seq TO service_role';
  END IF;
END $$;
