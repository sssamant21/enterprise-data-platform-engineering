"""Synthetic format contract. Use --parquet for the optional PyArrow check."""
import io
import json
import re
import struct
import sys
import unittest

DOCS = [
    '{"id":"001","cents":2000,"note":null}',
    '{"id":"002","cents":-200}',
    '{"id":"9007199254740993","cents":300,"note":""}',
]


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def parse(text):
    obj = json.loads(text, object_pairs_hook=unique)
    if type(obj) is not dict or set(obj) not in ({"id", "cents"}, {"id", "cents", "note"}):
        raise ValueError("schema")
    key, cents, note = obj["id"], obj["cents"], obj.get("note")
    if type(key) is not str or not re.fullmatch("[0-9]+", key):
        raise ValueError("identifier")
    if type(cents) is not int or not -(2**63) <= cents < 2**63:
        raise ValueError("amount")
    if note is not None and type(note) is not str:
        raise ValueError("note")
    return dict(id=key, cents=cents, note_present="note" in obj, note=note)


def batch(docs):
    rows = [parse(doc) for doc in docs]
    if not rows or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("empty batch or duplicate id")
    return rows


def bson_amount(cents):
    # One fixed-field teaching fixture, not a general BSON codec.
    element = b"\x12cents\x00" + struct.pack("<q", cents)
    return struct.pack("<i", len(element) + 5) + element + b"\x00"


def commit(history, base, files):
    """Single-process illustration, no catalog or concurrency guarantees."""
    if base != len(history) - 1:
        raise ValueError("stale base")
    history.append(tuple(files))


def parquet_check(rows):
    import pyarrow as pa
    import pyarrow.parquet as pq
    schema = pa.schema([pa.field("id", pa.string(), nullable=False),
                        pa.field("cents", pa.int64(), nullable=False),
                        pa.field("note_present", pa.bool_(), nullable=False),
                        pa.field("note", pa.string())])
    buf = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), buf,
                   row_group_size=2, compression="NONE", version="2.6")
    buf.seek(0)
    file = pq.ParquetFile(buf)
    if file.num_row_groups != 2 or file.read().to_pylist() != rows:
        raise ValueError("round trip")
    if file.read(columns=["cents"]).column(0).to_pylist() != [2000, -200, 300]:
        raise ValueError("projection")
    print("PyArrow", pa.__version__, "two groups, round trip and projection passed")


class Contract(unittest.TestCase):
    def test_identifiers(self):
        self.assertEqual([r["id"] for r in batch(DOCS)], ["001", "002", "9007199254740993"])

    def test_presence(self):
        self.assertEqual([(r["note_present"], r["note"]) for r in batch(DOCS)],
                         [(True, None), (False, None), (True, "")])

    def test_duplicate_field(self):
        with self.assertRaisesRegex(ValueError, "duplicate field"):
            parse('{"id":"1","cents":20,"cents":30}')

    def test_amount_bounds(self):
        for x in (True, 0.1, 2**63, -(2**63)-1):
            with self.assertRaisesRegex(ValueError, "amount"):
                parse(json.dumps({"id": "1", "cents": x}))
        for x in (-(2**63), 2**63-1):
            self.assertEqual(parse(json.dumps({"id": "1", "cents": x}))["cents"], x)

    def test_schema(self):
        for text in ('{"id":1,"cents":2}', '{"id":"1","dollars":2}'):
            with self.assertRaises(ValueError):
                parse(text)

    def test_retry(self):
        with self.assertRaises(ValueError):
            batch(DOCS + DOCS[:1])
        self.assertEqual(sum(r["cents"] for r in batch(DOCS)), 2100)

    def test_bson_fixture(self):
        self.assertEqual(bson_amount(-200).hex(), "140000001263656e74730038ffffffffffffff00")

    def test_stale_writer(self):
        history = [("a",)]
        commit(history, 0, ["a", "b"])
        with self.assertRaises(ValueError):
            commit(history, 0, ["a", "c"])
        self.assertEqual(history, [("a",), ("a", "b")])


if __name__ == "__main__":
    data = batch(DOCS)
    print(len(data), "rows", sum(r["cents"] for r in data), "cents", flush=True)
    print("BSON", bson_amount(-200).hex(), flush=True)
    if sys.argv[1:] == ["--parquet"]:
        parquet_check(data)
    else:
        unittest.main(verbosity=2)
