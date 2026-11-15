"""Guards against committing credentials.

Two failure modes this catches:

  1. config/notify.env, which holds the real PushPlus token, becoming
     tracked. It is listed in .gitignore, but a `git add -f` or a rename
     would silently defeat that.
  2. A token pasted straight into source, docs or config.

The check only reads files git would actually publish, so a token in a
local untracked file is not treated as a leak.
"""
import os
import re
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# Real credential shapes. Kept narrow on purpose: a generic "long hex
# string" rule would fire on hashes and fixture text.
SECRET_PATTERNS = [
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "GitHub fine-grained token"),
    (re.compile(r"\bghp_[A-Za-z0-9]{30,}"), "GitHub classic token"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"), "GitHub token"),
    (re.compile(r"qyapi\.weixin\.qq\.com/cgi-bin/webhook/send\?key=[0-9a-f-]{20,}"),
     "WeCom webhook with key"),
    (re.compile(r"\bsk-[A-Za-z0-9]{32,}"), "OpenAI-style key"),
]

# A token in these files is the leak; a token in the .example is a
# placeholder.
CREDENTIAL_FILES = {"config/notify.env"}

TEXT_SUFFIXES = {".py", ".md", ".txt", ".csv", ".yml", ".yaml", ".json",
                 ".bat", ".env", ".example", ".toml", ".cfg", ".ini", ""}

# Keys whose value is a credential rather than a setting.
CREDENTIAL_KEYS = re.compile(r"TOKEN|KEY|SECRET|WEBHOOK|PASSWORD", re.I)


def tracked_files():
    """Files git tracks, i.e. what would be published."""
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


class TestNoCommittedCredentials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = tracked_files()
        if not cls.files:
            raise unittest.SkipTest("not a git checkout or git unavailable")

    def test_env_file_is_not_tracked(self):
        for path in self.files:
            self.assertNotIn(path.replace("\\", "/"), CREDENTIAL_FILES,
                             "config/notify.env holds a real token and must "
                             "never be tracked; CI injects secrets instead")

    def test_no_secret_shapes_in_tracked_files(self):
        findings = []
        for path in self.files:
            full = os.path.join(ROOT, path)
            if os.path.splitext(path)[1].lower() not in TEXT_SUFFIXES:
                continue
            if not os.path.isfile(full):
                continue
            try:
                with open(full, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                for pattern, label in SECRET_PATTERNS:
                    if pattern.search(line):
                        findings.append(f"{path}:{lineno} {label}")
        self.assertEqual(findings, [], "possible secrets in tracked files:\n  "
                         + "\n  ".join(findings))

    def test_example_file_uses_placeholders_only(self):
        """Credential keys in the template must be empty or an obvious
        placeholder. Non-secret keys such as GH_BRANCH=main are allowed to
        carry a real default."""
        full = os.path.join(ROOT, "config", "notify.env.example")
        if not os.path.isfile(full):
            self.skipTest("template missing")
        with open(full, encoding="utf-8-sig") as fh:
            for lineno, line in enumerate(fh, 1):
                if "=" not in line or line.lstrip().startswith("#"):
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if not value or not CREDENTIAL_KEYS.search(key):
                    continue
                self.assertRegex(value, r"^(x+|X+|\.\.\.|<.*>)$",
                                 f"notify.env.example:{lineno} {key} "
                                 f"looks like a real value, not a placeholder")


class TestNotifyEnvPrecedence(unittest.TestCase):
    """The env file must never overwrite a variable that is already set,
    which is what makes CI secret injection work without a notify.env."""

    def test_env_file_does_not_override(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "qdii"))
        os.environ["PUSHPLUS_TOKEN"] = "from-environment"
        try:
            import notify
            import importlib
            importlib.reload(notify)
            self.assertEqual(os.environ["PUSHPLUS_TOKEN"], "from-environment")
            self.assertEqual(notify.configured(), "pushplus")
        finally:
            os.environ.pop("PUSHPLUS_TOKEN", None)


if __name__ == "__main__":
    unittest.main()
