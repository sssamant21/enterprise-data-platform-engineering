"""Offline checks by default. --live creates a disposable, isolated container."""
import json
import subprocess
import sys
import time
import unittest

VERSION = "8.19.26"
IMAGE = "docker.elastic.co/elasticsearch/elasticsearch:" + VERSION
INDEX = "catalog-070"
MAPPING = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {"dynamic": "strict", "properties": {
        "tenant": {"type": "keyword"}, "title": {"type": "text"},
        "zone": {"type": "keyword"}, "units": {"type": "integer"},
    }},
}
ROWS = [
    ("A-1", "A", "pump kit", "north", 2),
    ("A-2", "A", "pump motor", "south", 3),
    ("A-3", "A", "pump seal", "west", 0),
    ("B-1", "B", "pump kit", "east", 9),
]


def batch():
    lines = []
    for key, tenant, title, zone, units in ROWS:
        lines.append(json.dumps({"index": {"_id": key, "version": 2, "version_type": "external"}}))
        lines.append(json.dumps(dict(tenant=tenant, title=title, zone=zone, units=units)))
    return "\n".join(lines) + "\n"


def query(tenant):
    return {
        "query": {"bool": {
            "must": [{"match": {"title": "pump"}}],
            "filter": [{"term": {"tenant": tenant}}, {"range": {"units": {"gt": 0}}}],
        }},
        "sort": [{"units": "desc"}, {"zone": "asc"}],
        "aggs": {"zones": {"terms": {"field": "zone"}}},
    }


def check_bulk(reply):
    items = [entry["index"] for entry in reply["items"]]
    if reply["errors"] or len(items) != len(ROWS):
        raise ValueError("incomplete bulk load")
    for item, row in zip(items, ROWS):
        if item["_id"] != row[0] or item["status"] != 201 or item["_version"] != 2:
            raise ValueError("unexpected bulk item")


def check_search(reply, expected_ids, expected_zones):
    if reply["timed_out"] or reply["_shards"]["failed"]:
        raise ValueError("partial search")
    ids = [hit["_id"] for hit in reply["hits"]["hits"]]
    zones = {b["key"]: b["doc_count"] for b in reply["aggregations"]["zones"]["buckets"]}
    if ids != expected_ids or zones != expected_zones:
        raise ValueError(f"unexpected results: {ids}, {zones}")


def request(container, method, path, body=None, expected=200):
    args = ["docker", "exec", "-i", container, "curl", "-sS", "--max-time", "20",
            "-X", method, "-w", "\\n%{http_code}", "http://127.0.0.1:9200/" + path]
    data = None
    if body is not None:
        bulk = isinstance(body, str)
        media = "application/x-ndjson" if bulk else "application/json"
        args.extend(["-H", "Content-Type: " + media, "--data-binary", "@-"])
        data = (body if bulk else json.dumps(body)).encode()
    result = subprocess.run(args, input=data, capture_output=True, check=True, timeout=30)
    payload, status = result.stdout.rsplit(b"\n", 1)
    if int(status) != expected:
        raise ValueError(f"{method} {path}: HTTP {status!r} {payload[:400]!r}")
    return json.loads(payload)


def live():
    container = subprocess.check_output([
        "docker", "run", "--rm", "-d", "--network", "none", "--memory", "2g",
        "-e", "discovery.type=single-node", "-e", "network.host=127.0.0.1",
        "-e", "xpack.security.enabled=false", "-e", "ES_JAVA_OPTS=-Xms512m -Xmx512m",
        IMAGE,
    ], text=True).strip()
    print("Disposable container", container, flush=True)
    try:
        deadline = time.monotonic() + 120
        while True:
            try:
                info = request(container, "GET", "")
                break
            except (subprocess.CalledProcessError, ValueError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(2)
        if info["version"]["number"] != VERSION:
            raise ValueError("unexpected server version")
        created = request(container, "PUT", INDEX, MAPPING)
        if not created["shards_acknowledged"]:
            raise ValueError("primary unavailable")
        check_bulk(request(container, "POST", INDEX + "/_bulk?refresh=wait_for", batch()))
        path = INDEX + "/_search?allow_partial_search_results=false"
        check_search(request(container, "POST", path, query("A")),
                     ["A-2", "A-1"], {"north": 1, "south": 1})
        stale = request(container, "PUT", INDEX + "/_doc/A-1?version=1&version_type=external",
                        {"tenant": "A", "title": "obsolete", "zone": "north", "units": 2}, 409)
        if stale["error"]["type"] != "version_conflict_engine_exception":
            raise ValueError("unexpected conflict")
        updated = {"tenant": "A", "title": "pump kit", "zone": "north", "units": 0}
        request(container, "PUT", INDEX + "/_doc/A-1?version=3&version_type=external&refresh=wait_for",
                updated)
        check_search(request(container, "POST", path, query("A")), ["A-2"], {"south": 1})
        check_search(request(container, "POST", path, query("B")), ["B-1"], {"east": 1})
    finally:
        subprocess.run(["docker", "stop", container], check=True, timeout=45)
    print("Elasticsearch", VERSION, "checks passed and container stopped")


class OfflineTests(unittest.TestCase):
    def test_framing(self):
        self.assertTrue(batch().endswith("\n"))
        lines = [json.loads(line) for line in batch().splitlines()]
        self.assertEqual(len(lines), 8)
        self.assertEqual([line["index"]["_id"] for line in lines[::2]],
                         ["A-1", "A-2", "A-3", "B-1"])
        for doc in lines[1::2]:
            self.assertEqual(set(doc), set(MAPPING["mappings"]["properties"]))

    def test_item_failure(self):
        items = [{"index": {"_id": row[0], "status": 201, "_version": 2}} for row in ROWS]
        check_bulk({"errors": False, "items": items})
        items[-1]["index"]["status"] = 429
        with self.assertRaises(ValueError):
            check_bulk({"errors": True, "items": items})

    def test_scope(self):
        filters = query("B")["query"]["bool"]["filter"]
        self.assertEqual(filters, [{"term": {"tenant": "B"}}, {"range": {"units": {"gt": 0}}}])

    def test_partial_response(self):
        with self.assertRaisesRegex(ValueError, "partial"):
            check_search({"timed_out": False, "_shards": {"failed": 1}}, [], {})

    def test_unexpected_bucket(self):
        reply = {"timed_out": False, "_shards": {"failed": 0}, "hits": {"hits": []},
                 "aggregations": {"zones": {"buckets": [{"key": "east", "doc_count": 1}]}}}
        with self.assertRaisesRegex(ValueError, "unexpected results"):
            check_search(reply, [], {})


if __name__ == "__main__":
    if sys.argv[1:] == ["--live"]:
        live()
    else:
        unittest.main(verbosity=2)
