import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_skill():
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise AssertionError("SKILL.md deve começar com frontmatter YAML")
    end = text.index("\n---", 4)
    block = text[4:end]
    body = text[end + 4 :]
    fields = {}
    for line in block.splitlines():
        if not line.strip() or line.startswith((" ", "\t")):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip()
    return fields, body


class SkillMetadataTests(unittest.TestCase):
    def test_name_matches_directory(self):
        fields, _ = read_skill()
        self.assertEqual(fields["name"], ROOT.name)
        self.assertRegex(fields["name"], r"^[a-z0-9-]+$")

    def test_description_is_discoverable(self):
        fields, _ = read_skill()
        description = fields["description"]
        self.assertGreater(len(description), 0)
        self.assertLessEqual(len(description), 1024)
        self.assertIn("clinic", description.lower())
        self.assertIn("clínicas", description.lower())

    def test_license_is_declared(self):
        fields, _ = read_skill()
        self.assertEqual(fields["license"], "MIT")
        self.assertTrue((ROOT / "LICENSE").is_file())

    def test_body_stays_concise(self):
        _, body = read_skill()
        self.assertLessEqual(len(body.splitlines()) + 1, 400)

    def test_body_covers_the_pipeline(self):
        _, body = read_skill()
        for term in ("filter", "validate", "merge", "url_fonte", "whatsapp"):
            self.assertIn(term, body)

    def test_referenced_files_exist(self):
        expected = [
            "scripts/process_csv.py",
            "scripts/locate.py",
            "scripts/validation.py",
            "scripts/deduplicate.py",
            "scripts/export_xlsx.py",
            "tests/test_xlsx.py",
            "tests/test_dedup_regressions.py",
            "tests/test_report_guard.py",
            "references/csv-format.md",
            "references/research-playbook.md",
            "references/troubleshooting.md",
            "examples/records_exemplo.json",
        ]
        for relative in expected:
            self.assertTrue((ROOT / relative).is_file(), relative)

    def test_readme_documents_install_and_usage(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("## Installation", readme)
        self.assertIn("SKILL.md", readme)
        self.assertIn("python scripts/process_csv.py", readme)


if __name__ == "__main__":
    unittest.main()
