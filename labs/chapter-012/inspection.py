"""Project a synthetic inspection into parent, child and evidence records."""
import hashlib
import unittest


def project(event, objects):
    if event.get("schema") != "inspection.v1":
        raise ValueError("unsupported schema")
    key = event.get("inspection_id")
    if not isinstance(key, str) or not key:
        raise ValueError("missing inspection identity")
    readings = event.get("readings")
    if not isinstance(readings, list):
        raise ValueError("readings array required")
    rows = []
    seen = set()
    for reading in readings:
        if not isinstance(reading, dict):
            raise ValueError("invalid reading")
        sensor = reading.get("sensor")
        value = reading.get("temperature_c")
        if not isinstance(sensor, str) or not sensor or sensor in seen:
            raise ValueError("sensor identity missing or repeated")
        if type(value) is not int:
            raise ValueError("whole degrees Celsius required")
        seen.add(sensor)
        rows.append((key, sensor, value))
    ref = event.get("note_ref")
    if not isinstance(ref, str) or ref not in objects:
        raise ValueError("note unavailable")
    digest = hashlib.sha256(objects[ref]).hexdigest()
    if digest != event.get("note_sha256"):
        raise ValueError("note differs from manifest")
    return (key, ref, digest), rows


NOTE = b"Door opened briefly during loading."
OBJECTS = {"N7-v1": NOTE}
EVENT = {"schema": "inspection.v1", "inspection_id": "I7",
         "readings": [{"sensor": "front", "temperature_c": 4},
                      {"sensor": "rear", "temperature_c": 6}],
         "note_ref": "N7-v1", "note_sha256": hashlib.sha256(NOTE).hexdigest()}


class ProjectionTests(unittest.TestCase):
    def test_grain(self):
        parent, children = project(EVENT, OBJECTS)
        self.assertEqual(parent[0], "I7")
        self.assertEqual(children, [("I7", "front", 4), ("I7", "rear", 6)])

    def test_empty_vs_missing(self):
        self.assertEqual(project(dict(EVENT, readings=[]), OBJECTS)[1], [])
        with self.assertRaises(ValueError):
            project(dict(EVENT, readings=None), OBJECTS)

    def test_duplicate_sensor(self):
        with self.assertRaises(ValueError):
            project(dict(EVENT, readings=EVENT["readings"] * 2), OBJECTS)

    def test_type_drift(self):
        with self.assertRaises(ValueError):
            project(dict(EVENT, readings=[{"sensor": "front", "temperature_c": "4"}]), OBJECTS)

    def test_evidence_repair(self):
        for objects in [{}, {"N7-v1": b"Different note"}]:
            with self.subTest(objects=objects), self.assertRaises(ValueError):
                project(EVENT, objects)
        self.assertEqual(project(EVENT, OBJECTS)[0][1], "N7-v1")

    def test_version_policy(self):
        self.assertEqual(project(dict(EVENT, optional_label="shift A"), OBJECTS),
                         project(EVENT, OBJECTS))
        with self.assertRaises(ValueError):
            project(dict(EVENT, schema="inspection.v2"), OBJECTS)


if __name__ == "__main__":
    parent, children = project(EVENT, OBJECTS)
    print("Inspection:", parent[0], "| readings:", len(children), "| note:", parent[1])
    print("Mean sensor temperature:", sum(r[2] for r in children) / len(children), "C")
