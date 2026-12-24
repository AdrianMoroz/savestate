import base64
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

class PreviewSecurity(unittest.TestCase):
    def test_hash_csp_and_json_script_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data={"manifest":{"generated_from":{"revision":1},"source_url":"javascript:alert(1)"},"records":[{"title":"</script><script>alert(1)</script>"}]}
            (root/"records.json").write_text(json.dumps(data))
            preview=root/"preview.html"
            subprocess.run([sys.executable,str(Path(__file__).with_name("build_preview.py")),"--records",str(root/"records.json"),"--output",str(preview)],check=True,capture_output=True)
            content=preview.read_text()
            self.assertNotIn("</script><script>alert(1)</script>",content)
            token=lambda v:base64.b64encode(hashlib.sha256(v.encode()).digest()).decode()
            script=re.search(r'<script>(.*?)</script>',content,re.S).group(1)
            style=re.search(r'<style>(.*?)</style>',content,re.S).group(1)
            self.assertIn("script-src 'sha256-"+token(script)+"'",content)
            self.assertIn("style-src 'sha256-"+token(style)+"'",content)
            self.assertIn('safeHref($("source"),manifest.source_url)',script)
