import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from site_enriched import expanded
from site_samples import splits, LABELS
from site_clock_audit import fresh


class SitePlusTest(unittest.TestCase):
    def test_growing_only_training(self):
        baseline, original = splits()
        train, evaluation = expanded()
        self.assertEqual(evaluation, original)
        self.assertEqual(len(train), len(baseline)+320)
        self.assertEqual(set(row["category"] for row in train), set(LABELS))
        self.assertEqual(expanded()[0], train)
        self.assertEqual(len(baseline), 560)

    def test_prefer_verified_adapter_and_keep_previous(self):
        from route_chat import site_adapter
        with TemporaryDirectory() as root, patch('train_lora.OUTPUTS', Path(root).resolve()):
            self.assertIsNone(site_adapter())
            for tag in ['v0.7.1', 'v0.7.2']:
                bundle = Path(root).resolve() / tag / 'adapter'
                bundle.mkdir(parents=True)
                (bundle / 'adapter_model.safetensors').write_bytes(b'sample')
                with self.assertRaises(ValueError):
                    site_adapter()
                (bundle / 'adapter_config.json').write_bytes(b'{}')
                self.assertEqual(site_adapter(), bundle)

    def test_unseen(self):
        self.assertEqual(sum(map(len, fresh())), 30)
        keys = {r['messages'][1]['content'] for r in expanded()[0]}
        self.assertFalse(any(q in keys for group in fresh() for _, _, q in group))
