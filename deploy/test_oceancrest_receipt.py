import importlib
import json
import unittest

activation = importlib.import_module("activate-oceancrest-beginners")


class ReceiptTest(unittest.TestCase):
    def test_pins_and_status(self):
        manifest, binary = "a" * 64, "b" * 64
        def record(status):
            return json.dumps(dict(status=status, manifest=manifest, binary=binary)).encode()
        raw, failed = record("passed"), record("failed")
        digest = activation.support.digest
        activation.check_receipt(raw, digest(raw), manifest, binary)
        for args in [(raw, digest(raw), binary, binary), (raw, digest(raw), manifest, manifest),
                     (raw, binary, manifest, binary), (failed, digest(failed), manifest, binary)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                activation.check_receipt(*args)


if __name__ == "__main__":
    unittest.main()
