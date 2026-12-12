"""Validate synthetic shipment records with JSON Schema Draft 2020-12."""
import unittest
from importlib.metadata import version
from jsonschema import Draft202012Validator


def reader(fields, required, allow_extra=True):
    schema = {"type": "object", "properties": fields, "required": required,
              "additionalProperties": allow_extra}
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


BASE = {"sku": {"type": "string"}, "units": {"type": "integer", "minimum": 0}}
V1 = reader(BASE, ["sku", "units"])
V2 = reader({**BASE, "dock": {"type": "string"}}, ["sku", "units"])
OLD = {"sku": "A7", "units": 12}
NEW = {**OLD, "dock": "west"}


class Contracts(unittest.TestCase):
    def test_rolling_upgrade(self):
        for validator in (V1, V2):
            for record in (OLD, NEW):
                self.assertTrue(validator.is_valid(record))

    def test_closed_reader(self):
        strict = reader(BASE, ["sku", "units"], False)
        self.assertFalse(strict.is_valid(NEW))

    def test_required_default(self):
        strict = reader({**BASE, "dock": {"type": "string", "default": "west"}},
                        ["sku", "units", "dock"])
        self.assertFalse(strict.is_valid(OLD))
        self.assertNotIn("dock", OLD)

    def test_null_differs_from_absence(self):
        self.assertTrue(V2.is_valid(OLD))
        self.assertFalse(V2.is_valid({**OLD, "dock": None}))

    def test_semantic_change(self):
        self.assertTrue(V1.is_valid(OLD))
        pieces_per_case = 24
        self.assertEqual(OLD["units"] * pieces_per_case, 288)
        self.assertNotEqual(OLD["units"], 288)

    def test_archive(self):
        historical = {"sku": "A7"}
        middle = reader(BASE, ["sku"])
        self.assertTrue(middle.is_valid(historical))
        self.assertFalse(V2.is_valid(historical))


if __name__ == "__main__":
    print("jsonschema", version("jsonschema"), flush=True)
    unittest.main(verbosity=2)
