"""Exercise distribution and discovery through the public skill installer."""
import tempfile
import unittest
from pathlib import Path

from gepa_engine.install import install


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / '.audit' / 'gepa-preflight-skills-20261106'


class PreflightSkillInstallation(unittest.TestCase):
    def test_installed_entrypoints_reach_preflight_with_same_engine(self):
        WORK.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=WORK) as directory:
            project = Path(directory) / 'proyecto con espacios'
            result = install(host='codex', target=project, mcp=False)
            skills = project / '.agents' / 'skills'
            preflight = skills / 'preflight-gepa-experiment'
            self.assertTrue((preflight / 'SKILL.md').is_file(), 'Installer omitted preflight skill')
            self.assertTrue((preflight / 'checks.md').is_file(), 'Installed checklist is unavailable')
            for name in ('prepare-gepa-experiment', 'optimize-with-gepa'):
                entry = (skills / name / 'SKILL.md').read_text(encoding='utf-8')
                self.assertIn('../preflight-gepa-experiment/SKILL.md', entry)
                self.assertEqual(
                    (skills / name / 'engine.md').read_bytes(),
                    (preflight / 'engine.md').read_bytes(),
                )
            self.assertEqual(result['mcp'], 'skipped')
            self.assertFalse((project / '.mcp.json').exists())
            self.assertIn(str(project / '.gepa'), (preflight / 'engine.md').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
