"""Check reserved private paths; never inspect or print private contents."""
import subprocess
import unittest
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
RESERVED_DIRS = {".private", ".state", "private-instructions", "private-state"}

def reserved(path):
    parts = PurePosixPath(path).parts
    if not parts:
        return False
    lowered = tuple(p.casefold() for p in parts)
    name = lowered[-1]
    return (any(p in RESERVED_DIRS for p in lowered[:-1])
            or name in {"agents.private.md", "claude.private.md", ".env", ".envrc"}
            or name.startswith(".env.")
            or (name.startswith("private-") and name.endswith(".md"))
            or (name.startswith("regula-generalna") and name.endswith(".txt"))
            or (name.startswith("prywatna_konfiguracja_ai") and name.endswith(".zip")))

class PrivacyBoundaryTests(unittest.TestCase):
    def test_reserved_paths(self):
        for path in (".private/rules.md", ".state/observations.json",
                     "sub/private-instructions/rules.md", "AGENTS.private.md",
                     "CLAUDE.private.md", "PRIVATE-STATE.md", ".env", ".env.local",
                     "Regula-generalna-2.3.1.txt", "Prywatna_konfiguracja_AI.zip"):
            self.assertTrue(reserved(path))
        for path in ("AGENTS.md", "CLAUDE.md", "PRIVACY.md", "test_collector.py",
                     "notification_memory.py", "docs/state.md"):
            self.assertFalse(reserved(path))

    def test_no_reserved_paths_tracked(self):
        if not (ROOT / ".git").exists():
            self.skipTest("Requires a Git checkout")
        out = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        paths = out.decode("utf-8", errors="surrogateescape").split("\0")
        self.assertFalse(any(reserved(p) for p in paths if p),
                         "Reserved private path is tracked; inspect locally")

    def test_local_private_paths_ignored(self):
        if not (ROOT / ".git").exists():
            self.skipTest("Requires a Git checkout")
        for path in (".private/rules.md", ".state/observations.json",
                     "private-instructions/rules.md", "private-state/report.json",
                     "AGENTS.private.md", "CLAUDE.private.md", "PRIVATE-STATE.md",
                     ".env.local", "Regula-generalna-2.3.1.txt",
                     "Prywatna_konfiguracja_AI.zip"):
            result = subprocess.run(["git", "check-ignore", "--no-index", "-q", "--", path],
                                    cwd=ROOT, capture_output=True)
            self.assertEqual(result.returncode, 0, "Reserved path not ignored")
