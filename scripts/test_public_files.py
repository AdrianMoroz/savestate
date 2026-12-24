import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("public_files", Path(__file__).with_name("check-public-files.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class FilePolicyTests(unittest.TestCase):
    def test_denies_sensitive_files(self):
        for path in [".env", "backend/.env.local", "private.pem", "id_ed25519", "credentials.json",
                     "pipeline/data/staging.sqlite", "backups/database.dump", "cloud/terraform.tfstate",
                     ".oci/config", "pipeline/export/review.json", "deploy/nginx.conf",
                     "compose.override.yaml", "frontend/.npmrc", "artifacts/output.json"]:
            with self.subTest(path=path):
                self.assertTrue(module.forbidden(path))

    def test_permits_public_files(self):
        for path in [".env.example", "deploy/nginx.conf.example", "backend/migrations/0001_public_catalog.sql",
                     "dataset/records.json", "pipeline/data/source/rev-969.json", "backend/Cargo.lock"]:
            with self.subTest(path=path):
                self.assertFalse(module.forbidden(path))
