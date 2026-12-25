-- Run once in a fresh, dedicated lab session. Stop on any SQL error.
CREATE TEMPORARY TABLE ch090_lines (
    batch_id INTEGER NOT NULL, line_id VARCHAR NOT NULL,
    region VARCHAR NOT NULL, cents INTEGER NOT NULL
);
CREATE TEMPORARY TABLE ch090_controls (
    batch_id INTEGER NOT NULL, region VARCHAR NOT NULL,
    expected_n INTEGER NOT NULL, expected_cents INTEGER NOT NULL
);
CREATE TEMPORARY TABLE ch090_releases (batch_id INTEGER NOT NULL);

CREATE TEMPORARY VIEW ch090_totals AS
SELECT batch_id, region, COUNT(*) AS n, SUM(cents) AS net_cents
FROM ch090_lines GROUP BY batch_id, region;

CREATE TEMPORARY VIEW ch090_issues AS
SELECT COALESCE(t.batch_id, c.batch_id) AS batch_id,
       COALESCE(t.region, c.region) AS region, 'control' AS reason
FROM ch090_totals t FULL OUTER JOIN ch090_controls c
  ON t.batch_id = c.batch_id AND t.region = c.region
WHERE t.n IS DISTINCT FROM c.expected_n
   OR t.net_cents IS DISTINCT FROM c.expected_cents
UNION ALL
SELECT batch_id, MIN(region), 'duplicate line'
FROM ch090_lines GROUP BY batch_id, line_id HAVING COUNT(*) > 1
UNION ALL
SELECT batch_id, region, 'duplicate control'
FROM ch090_controls GROUP BY batch_id, region HAVING COUNT(*) > 1;

CREATE TEMPORARY VIEW ch090_current AS
SELECT batch_id, region, n, net_cents FROM ch090_totals
WHERE batch_id = (SELECT MAX(batch_id) FROM ch090_releases);

-- Baseline, balanced error, corrected snapshot.
BEGIN TRANSACTION;
INSERT INTO ch090_lines VALUES
 (1,'A','East',2000),(1,'B','West',2500),
 (2,'A','East',2000),(2,'B','West',2500),(2,'C','East',400),(2,'D','West',-300),
 (3,'A','East',2000),(3,'B','West',2500),(3,'C','East',300),(3,'D','West',-200);
INSERT INTO ch090_controls VALUES
 (1,'East',1,2000),(1,'West',1,2500),
 (2,'East',2,2300),(2,'West',2,2300),
 (3,'East',2,2300),(3,'West',2,2300);
COMMIT;

-- Each attempt is a single atomic statement. One publisher, immutable inputs.
-- attempt 1
INSERT INTO ch090_releases
SELECT DISTINCT t.batch_id FROM ch090_totals t
WHERE t.batch_id = 1
  AND t.batch_id > (SELECT COALESCE(MAX(batch_id),0) FROM ch090_releases)
  AND NOT EXISTS (SELECT 1 FROM ch090_issues i WHERE i.batch_id = t.batch_id);
SELECT * FROM ch090_current ORDER BY region;

-- attempt 2
INSERT INTO ch090_releases
SELECT DISTINCT t.batch_id FROM ch090_totals t
WHERE t.batch_id = 2
  AND t.batch_id > (SELECT COALESCE(MAX(batch_id),0) FROM ch090_releases)
  AND NOT EXISTS (SELECT 1 FROM ch090_issues i WHERE i.batch_id = t.batch_id);
SELECT * FROM ch090_issues ORDER BY batch_id, region, reason;
SELECT * FROM ch090_current ORDER BY region;

-- rollback drill
BEGIN TRANSACTION;
INSERT INTO ch090_releases
SELECT DISTINCT t.batch_id FROM ch090_totals t
WHERE t.batch_id = 3
  AND t.batch_id > (SELECT COALESCE(MAX(batch_id),0) FROM ch090_releases)
  AND NOT EXISTS (SELECT 1 FROM ch090_issues i WHERE i.batch_id = t.batch_id);
SELECT * FROM ch090_current ORDER BY region;
ROLLBACK;
SELECT * FROM ch090_current ORDER BY region;

-- attempt 3
INSERT INTO ch090_releases
SELECT DISTINCT t.batch_id FROM ch090_totals t
WHERE t.batch_id = 3
  AND t.batch_id > (SELECT COALESCE(MAX(batch_id),0) FROM ch090_releases)
  AND NOT EXISTS (SELECT 1 FROM ch090_issues i WHERE i.batch_id = t.batch_id);
SELECT * FROM ch090_current ORDER BY region;
SELECT batch_id FROM ch090_releases ORDER BY batch_id;
