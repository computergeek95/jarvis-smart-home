import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

@unittest.skipUnless(shutil.which("openssl"), "OpenSSL required")
class TLSSetupTests(unittest.TestCase):
    def test_generate_and_reuse_ca(self):
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, JARVIS_STATE_DIR=folder)
            def generate(host):
                return subprocess.run([sys.executable, str(ROOT/"code/setup_tls.py"), "--host", host], env=env, capture_output=True, timeout=90)
            first = generate("192.168.10.20")
            self.assertEqual(first.returncode, 0, first.stderr.decode(errors="replace"))
            state = Path(folder)/"mobile"
            ca = (state/"ca.pem").read_bytes()
            self.assertTrue((state/"JARVIS-Root.cer").is_file())
            second = generate("192.168.10.21")
            self.assertEqual(second.returncode, 0, second.stderr.decode(errors="replace"))
            self.assertEqual(ca, (state/"ca.pem").read_bytes())
            self.assertNotEqual(generate("8.8.8.8").returncode, 0)

if __name__ == "__main__":
    unittest.main()
