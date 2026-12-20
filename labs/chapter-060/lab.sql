-- PostgreSQL 17. Run in a fresh psql process against a disposable database.
BEGIN ISOLATION LEVEL READ COMMITTED;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '10s';

CREATE TEMP TABLE stock (
    sku text PRIMARY KEY,
    units integer NOT NULL CHECK (units >= 0)
);
CREATE TEMP TABLE requests (
    token text PRIMARY KEY,
    sku text NOT NULL REFERENCES stock(sku),
    qty integer NOT NULL CHECK (qty > 0),
    outcome text NOT NULL CHECK (outcome IN ('pending', 'accepted', 'declined'))
);
CREATE TEMP TABLE outbox (
    token text PRIMARY KEY REFERENCES requests(token),
    event_type text NOT NULL CHECK (event_type = 'reserved')
);
INSERT INTO stock VALUES ('S', 5);

CREATE FUNCTION pg_temp.reserve(p_token text, p_sku text, p_qty integer)
RETURNS text LANGUAGE plpgsql AS $body$
DECLARE
    prior requests%ROWTYPE;
    decision text;
BEGIN
    INSERT INTO requests(token, sku, qty, outcome)
    VALUES (p_token, p_sku, p_qty, 'pending')
    ON CONFLICT (token) DO NOTHING;
    IF NOT FOUND THEN
        SELECT * INTO STRICT prior FROM requests WHERE token = p_token;
        IF prior.sku IS DISTINCT FROM p_sku OR prior.qty IS DISTINCT FROM p_qty THEN
            RAISE EXCEPTION 'request token reused with different input' USING ERRCODE = '22023';
        END IF;
        RETURN prior.outcome;
    END IF;

    UPDATE stock SET units = units - p_qty
    WHERE sku = p_sku AND units >= p_qty;
    IF FOUND THEN
        INSERT INTO outbox(token, event_type) VALUES (p_token, 'reserved');
        decision := 'accepted';
    ELSE
        decision := 'declined';
    END IF;
    UPDATE requests SET outcome = decision WHERE token = p_token;
    RETURN decision;
END;
$body$;

DO $test$
BEGIN
    IF pg_temp.reserve('R1', 'S', 4) IS DISTINCT FROM 'accepted' THEN
        RAISE EXCEPTION 'initial reservation failed';
    END IF;
END;
$test$;
COMMIT;

BEGIN ISOLATION LEVEL READ COMMITTED;
SET LOCAL statement_timeout = '10s';
DO $test$
BEGIN
    IF pg_temp.reserve('R1', 'S', 4) IS DISTINCT FROM 'accepted' THEN
        RAISE EXCEPTION 'lost response replay failed';
    END IF;
    BEGIN
        PERFORM pg_temp.reserve('R1', 'S', 3);
        RAISE EXCEPTION 'changed input accepted';
    EXCEPTION WHEN invalid_parameter_value THEN
        NULL;
    END;
    IF pg_temp.reserve('R2', 'S', 3) IS DISTINCT FROM 'declined' THEN
        RAISE EXCEPTION 'oversell';
    END IF;
    BEGIN
        IF pg_temp.reserve('R3', 'S', 1) IS DISTINCT FROM 'accepted' THEN
            RAISE EXCEPTION 'last unit unavailable';
        END IF;
        RAISE EXCEPTION 'simulate caller failure' USING ERRCODE = 'P6001';
    EXCEPTION WHEN SQLSTATE 'P6001' THEN
        NULL;
    END;
    IF (SELECT units FROM stock WHERE sku = 'S') IS DISTINCT FROM 1
       OR (SELECT count(*) FROM requests) <> 2
       OR EXISTS (SELECT FROM requests WHERE outcome = 'pending')
       OR (SELECT count(*) FROM outbox) <> 1
       OR NOT EXISTS (SELECT FROM outbox WHERE token = 'R1') THEN
        RAISE EXCEPTION 'reconciliation failed';
    END IF;
END;
$test$;
COMMIT;

SELECT sku, units FROM stock;
SELECT token, outcome FROM requests ORDER BY token;
SELECT token, event_type FROM outbox;
