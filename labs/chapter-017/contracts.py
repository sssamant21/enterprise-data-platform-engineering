"""Contract fixtures for a synthetic parcel-weighed event family."""
import unittest

V1 = {"type": "parcel.weighed.v1", "parcel": "P7", "mass_g": 1250}
V1_ADDITIVE = dict(V1, scale_id="S3")
V2 = {"type": "parcel.weighed.v2", "parcel": "P7", "mass_mg": 1250500}


def measurement(event, expected_type, field):
    if event.get("type") != expected_type:
        raise ValueError("unsupported event type")
    parcel = event.get("parcel")
    value = event.get(field)
    if not isinstance(parcel, str) or not parcel.strip():
        raise ValueError("parcel identity required")
    if type(value) is not int or value <= 0:
        raise ValueError("positive integer mass required")
    return parcel, value


def old_reader(event):
    """Existing display reports whole grams."""
    return measurement(event, "parcel.weighed.v1", "mass_g")


def new_reader(event):
    """Upgraded display reports integer milligrams, including on replay."""
    if event.get("type") == "parcel.weighed.v1":
        parcel, grams = old_reader(event)
        return parcel, grams * 1000
    return measurement(event, "parcel.weighed.v2", "mass_mg")


class ContractTests(unittest.TestCase):
    def test_old_reader_additive(self):
        self.assertEqual(old_reader(V1_ADDITIVE), ("P7", 1250))

    def test_new_reader_replays_old(self):
        self.assertEqual(new_reader(V1), ("P7", 1250000))
        self.assertEqual(new_reader(V1_ADDITIVE), new_reader(V1))

    def test_new_precision(self):
        self.assertEqual(new_reader(V2), ("P7", 1250500))

    def test_old_reader_rejects_new_type(self):
        with self.assertRaisesRegex(ValueError, "unsupported"):
            old_reader(V2)

    def test_bad_values(self):
        for value in [None, True, -1, 0, "1250"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                new_reader(dict(V1, mass_g=value))

    def test_mislabeled_payload(self):
        with self.assertRaises(ValueError):
            new_reader(dict(V2, type="parcel.weighed.v1"))

    def test_semantic_equivalence(self):
        self.assertEqual(new_reader(V1), new_reader(dict(V2, mass_mg=1250000)))


if __name__ == "__main__":
    for event in (V1, V1_ADDITIVE, V2):
        print(event["type"], "->", new_reader(event)[1], "mg")
