import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import update_readme as generator


def repo(name, **changes):
    return dict(name=name, full_name=f"FilippoooZ/{name}",
                html_url=f"https://github.com/FilippoooZ/{name}", private=False,
                archived=False, fork=False, **{k: v for k, v in changes.items()
                if k not in ("private", "archived", "fork")}) | changes


class ReadmeTests(unittest.TestCase):
    def setUp(self):
        self.template = (generator.ROOT / "README.md").read_text(encoding="utf-8")

    def test_only_public_original_active_repositories(self):
        repositories = [
            repo("FilippoooZ"), repo("private", private=True), repo("archived", archived=True),
            repo("forked", fork=True), repo("example", description="A [small]\nproject"),
        ]
        lines = generator.project_lines(repositories)
        self.assertEqual(len(lines), 1)
        self.assertIn("A \\[small\\] project", lines[0])
        self.assertIn("https://github.com/FilippoooZ/example", lines[0])

    def test_idempotent_and_preserves_static_content(self):
        rendered = generator.render(self.template, [], [], [])
        self.assertEqual(generator.render(rendered, [], [], []), rendered)
        self.assertIn("No public pull requests", rendered)
        self.assertIn("### 📝 Tech Stack", rendered)
        self.assertEqual(rendered.split("<!-- PUBLIC_PROJECTS_START -->")[0],
                         self.template.split("<!-- PUBLIC_PROJECTS_START -->")[0])

    def test_missing_duplicate_and_reversed_markers_are_errors(self):
        start, end = "<!-- TEST_START -->", "<!-- TEST_END -->"
        for bad in (start, f"{start}\n{start}\n{end}", f"{end}\n{start}\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                generator.replace_section(bad, "TEST", ["new"])

    @patch.object(generator, "github")
    def test_partial_api_result_leaves_file_intact(self, github):
        github.side_effect = [[], {"incomplete_results": True}]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "README.md"
            path.write_text(self.template, encoding="utf-8")
            with self.assertRaises(ValueError):
                generator.update(path, dry_run=False)
            self.assertEqual(path.read_text(encoding="utf-8"), self.template)

    @patch.object(generator, "github")
    def test_success_updates_file_only_when_needed(self, github):
        complete = [[], {"incomplete_results": False, "items": []}, []]
        github.side_effect = complete * 2
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "README.md"
            path.write_text(self.template, encoding="utf-8")
            generator.update(path, dry_run=False)
            self.assertIn("No public stars", path.read_text(encoding="utf-8"))
            before = path.stat().st_mtime_ns
            generator.update(path, dry_run=False)
            self.assertEqual(before, path.stat().st_mtime_ns)


if __name__ == "__main__":
    unittest.main()
