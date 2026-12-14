import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import update_readme as generator


def repo(name, **changes):
    return {
        "name": name, "full_name": f"FilippoooZ/{name}",
        "html_url": f"https://github.com/FilippoooZ/{name}",
        "private": False, "archived": False, "fork": False,
    } | changes


class ReadmeTests(unittest.TestCase):
    def setUp(self):
        readme = (generator.ROOT / "README.md").read_text(encoding="utf-8")
        self.template = generator.replace_section(readme, "PUBLIC_ACTIVITY", [])

    @patch.object(generator, "urlopen")
    def test_runner_token_raises_request_quota(self, urlopen):
        urlopen.return_value = io.BytesIO(b"[]")
        with patch.dict(os.environ, {"GITHUB_TOKEN": "fixture-token"}):
            self.assertEqual(generator.github("/users/example/starred"), [])
        self.assertEqual(urlopen.call_args.args[0].get_header("Authorization"),
                         "Bearer fixture-token")

    def test_only_public_original_active_repositories(self):
        repositories = [
            repo("FilippoooZ"), repo("private", private=True), repo("archived", archived=True),
            repo("forked", fork=True), repo("example"),
        ]
        lines = generator.project_lines(repositories)
        self.assertEqual(len(lines), 1)
        self.assertIn("https://github.com/FilippoooZ/example", lines[0])

    def test_idempotent_and_preserves_static_content(self):
        rendered = generator.render(self.template, [], [])
        self.assertEqual(generator.render(rendered, [], []), rendered)
        self.assertEqual(rendered, self.template)
        self.assertNotIn("### Recent", rendered)

    def test_visible_activity_is_plain_and_does_not_repeat(self):
        pulls = [{
            "title": "🚀 Fix [parsing] ✅",
            "html_url": "https://github.com/Example/Repo/pull/42",
        }]
        rendered = generator.render(self.template, [repo("sample")], pulls)
        self.assertIn("### Recent projects", rendered)
        self.assertIn("### Recent pull requests", rendered)
        self.assertIn(r"[Fix \[parsing\]]", rendered)
        self.assertNotIn("🚀", rendered)
        self.assertNotIn("✅", rendered)
        self.assertEqual(generator.render(rendered, [repo("sample")], pulls), rendered)
        self.assertEqual(generator.render(rendered, [], []), self.template)

    def test_stars_are_public_capped_and_without_descriptions(self):
        stars = [
            repo("private", private=True),
            *(repo(f"star-{i}", description="Decorative text") for i in range(5)),
        ]
        rendered = generator.render(self.template, [], [], stars)
        self.assertIn("### Recently starred", rendered)
        self.assertIn("FilippoooZ/star-2", rendered)
        self.assertNotIn("FilippoooZ/star-3", rendered)
        self.assertNotIn("FilippoooZ/private", rendered)
        self.assertNotIn("Decorative text", rendered)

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
        complete = [[repo("sample")], {"incomplete_results": False, "items": []}, []]
        github.side_effect = complete * 2
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "README.md"
            path.write_text(self.template, encoding="utf-8")
            generator.update(path, dry_run=False)
            self.assertIn("### Recent projects", path.read_text(encoding="utf-8"))
            before = path.stat().st_mtime_ns
            generator.update(path, dry_run=False)
            self.assertEqual(before, path.stat().st_mtime_ns)


if __name__ == "__main__":
    unittest.main()
