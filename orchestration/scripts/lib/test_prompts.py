import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config
import prompts


class PromptTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.env = mock.patch.dict(os.environ, {}, clear=True)
        self.env.start()
        config.clear_cache()

    def tearDown(self):
        config.clear_cache()
        self.env.stop()
        self.temp.cleanup()

    def put(self, path, text):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def test_config_resolution(self):
        legacy = self.put('.shipyard/config.toml', '[repo]\nbranch_prefix="legacy"')
        single = self.put('.github/shipyard.toml', '[repo]\nbranch_prefix="single"')
        canonical = self.put('.github/shipyard/config.toml', '[repo]\nbranch_prefix="canonical"')
        override = self.put('override.toml', '[repo]\nbranch_prefix="override"')
        for expected, env, remove in [('override', str(override), override), ('canonical', '', canonical),
                                       ('single', '', single), ('legacy', '', legacy)]:
            os.environ['SHIPYARD_CONFIG'] = env
            config.clear_cache()
            self.assertEqual(config.branch_prefix(self.root), expected)
            remove.unlink()

    def test_layers_order_and_sources(self):
        self.put('.github/shipyard/config.toml', '''[repo]
archetypes = ["first", "second"]
[context]
environment = "ENV"
trust_boundaries = ["BOUNDARY"]
[review]
focus = "FOCUS"
[prompts]
review = "custom.md"
''')
        self.put('.github/shipyard/AGENTS.md', 'REPO AGENTS')
        self.put('.github/shipyard/context.md', 'REPO CONTEXT')
        self.put('custom.md', 'ROLE FILE')
        packs = self.root / 'packs'
        for name, context, role in [('first', 'FIRST', 'FIRST ROLE'), ('second', 'SECOND', 'SECOND ROLE')]:
            self.put(f'packs/{name}/context.md', context)
            self.put(f'packs/{name}/review.md', role)
        with mock.patch.object(prompts, 'ARCHETYPES', packs):
            result = prompts.compose_role_overlay('review', self.root)
        terms = ['Layer 1 safety', 'Layer 2:', 'FIRST\n', 'FIRST ROLE', 'SECOND\n', 'SECOND ROLE',
                 'Layer 3:', 'REPO AGENTS', 'REPO CONTEXT', 'ENV', 'BOUNDARY', 'Layer 4:', 'ROLE FILE', 'FOCUS']
        positions = [result.index(term) for term in terms]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('**Ruling:**', result)

    def test_caps_each_layer_utf8(self):
        self.put('.github/shipyard/config.toml', '[repo]\narchetypes=["large"]\n[review]\nfocus="' + 'x'*5000 + '"')
        self.put('.github/shipyard/context.md', 'é'*5000)
        self.put('packs/large/context.md', 'a'*5000)
        with mock.patch.object(prompts, 'ARCHETYPES', self.root / 'packs'):
            result = prompts.compose_role_overlay('review', self.root)
        for n in (2, 3, 4):
            layer = result.split(f'Layer {n}:\n', 1)[1].split('\n\nLayer ', 1)[0]
            self.assertLessEqual(len(layer.encode()), prompts.MAX_LAYER_BYTES)
            self.assertTrue(layer.endswith(prompts.TRUNCATION))

    def test_builtin_archetype_packs_compose_without_truncation(self):
        packs = prompts.ARCHETYPES
        expected = {
            'github-automation': {'context', 'cso', 'review'},
            'cloudflare-worker': {'context', 'cso', 'cto', 'review'},
            'web-api': {'context', 'cso', 'cto', 'review'},
            'compiler': {'context', 'cso', 'cto', 'review'},
            'ios-app': {'context', 'cso', 'cto', 'review'},
        }
        directories = {p.name for p in packs.iterdir() if p.is_dir()}
        self.assertTrue(expected.keys() <= directories)
        for name in sorted(directories):
            with self.subTest(pack=name):
                files = sorted((packs / name).glob('*.md'))
                self.assertIn('context', {p.stem for p in files})
                self.assertTrue(expected.get(name, set()) <= {p.stem for p in files})
                self.put('.github/shipyard/config.toml', f'[repo]\narchetypes = ["{name}"]\n')
                config.clear_cache()
                for file in files:
                    text = file.read_text(encoding='utf-8').strip()
                    self.assertTrue(text, str(file))
                    self.assertLessEqual(file.stat().st_size, 2048, str(file))
                roles = {p.stem for p in files} - {'context'}
                for role in sorted(roles | {'ceo'}):
                    with self.subTest(role=role):
                        result = prompts.compose_role_overlay(role, self.root)
                        layer = result.split('Layer 2:\n', 1)[1]
                        self.assertLessEqual(len(layer.encode('utf-8')), prompts.MAX_LAYER_BYTES)
                        self.assertNotIn(prompts.TRUNCATION, layer)
                        for file in (packs / name / 'context.md', packs / name / f'{role}.md'):
                            if file.exists():
                                self.assertIn(f'Archetype {name}/{file.name}:\n{file.read_text(encoding="utf-8").strip()}', layer)

    def test_review_ref_isolates_config_and_files(self):
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        subprocess.run(['git', '-C', str(self.root), 'config', 'user.email', 'test@example.com'], check=True)
        subprocess.run(['git', '-C', str(self.root), 'config', 'user.name', 'Test'], check=True)
        self.put('.github/shipyard/config.toml', '[prompts]\nreview="review.md"\n[review]\nfocus="TRUSTED"')
        self.put('review.md', 'SAFE')
        self.put('.github/shipyard/AGENTS.md', 'SAFE AGENTS')
        self.put('.github/shipyard/context.md', 'SAFE CONTEXT')
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.root), 'commit', '-qm', 'base'], check=True)
        subprocess.run(['git', '-C', str(self.root), 'update-ref', 'refs/remotes/origin/main', 'HEAD'], check=True)
        self.put('.github/shipyard/config.toml', '[prompts]\nreview="EVIL"')
        self.put('review.md', 'EVIL FILE')
        self.put('.github/shipyard/AGENTS.md', 'EVIL AGENTS')
        self.put('.github/shipyard/context.md', 'EVIL CONTEXT')
        os.environ['SHIPYARD_CONFIG'] = str(self.put('override.toml', '[prompts]\nreview="EVIL ENV"'))
        result = prompts.compose_role_overlay('review', self.root, from_ref='origin/main')
        self.assertIn('SAFE', result)
        self.assertIn('SAFE AGENTS', result)
        self.assertIn('SAFE CONTEXT', result)
        self.assertIn('TRUSTED', result)
        self.assertNotIn('EVIL', result)

    def test_org_prompt_uses_trusted_ref_optout(self):
        with tempfile.TemporaryDirectory() as org:
            root = Path(org)
            (root / '.github/shipyard').mkdir(parents=True)
            (root / '.github/shipyard/config.toml').write_text('[prompts]\nreview="org:review.md"\n')
            (root / 'review.md').write_text('ORG SAFE')
            os.environ['SHIPYARD_ORG_CONFIG_DIR'] = org
            subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
            subprocess.run(['git', '-C', str(self.root), 'config', 'user.email', 'test@example.com'], check=True)
            subprocess.run(['git', '-C', str(self.root), 'config', 'user.name', 'Test'], check=True)
            self.put('.github/shipyard/config.toml', '[repo]\ninherit_org=false\n')
            subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
            subprocess.run(['git', '-C', str(self.root), 'commit', '-qm', 'base'], check=True)
            self.put('.github/shipyard/config.toml', '[repo]\ninherit_org=true\n')
            self.assertNotIn('ORG SAFE', prompts.compose_role_overlay('review', self.root, from_ref='HEAD'))
            self.assertIn('ORG SAFE', prompts.compose_role_overlay('review', self.root))
            (root / 'review.md').write_bytes(b'x' * (config.ORG_ASSET_MAX_BYTES + 1))
            with self.assertRaises(ValueError):
                prompts.compose_role_overlay('review', self.root)

    def test_empty_canonical_config_blocks_ref_fallback(self):
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        subprocess.run(['git', '-C', str(self.root), 'config', 'user.email', 'test@example.com'], check=True)
        subprocess.run(['git', '-C', str(self.root), 'config', 'user.name', 'Test'], check=True)
        self.put('.github/shipyard/config.toml', '')
        self.put('.shipyard/config.toml', '[prompts]\nreview="LEGACY"')
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.root), 'commit', '-qm', 'base'], check=True)
        self.assertNotIn('LEGACY', prompts.compose_role_overlay('review', self.root, from_ref='HEAD'))

    def test_empty_prompt_file_is_not_rendered_as_path(self):
        self.put('.github/shipyard/config.toml', '[prompts]\nreview="empty.md"')
        self.put('empty.md', '')
        self.assertEqual('', prompts.compose_role_overlay('review', self.root))

    def test_local_check_changed_hook_precedence(self):
        script = Path(__file__).resolve().parents[1] / 'agent/check-changed'
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        legacy = self.put('.shipyard/check-changed', '#!/bin/sh\necho legacy:$1\n')
        canonical = self.put('.github/shipyard/check-changed', '#!/bin/sh\necho canonical:$1\n')
        legacy.chmod(0o755)
        canonical.chmod(0o755)
        def run():
            return subprocess.check_output(['bash', str(script), 'main'], cwd=self.root, text=True).strip()
        self.assertEqual('canonical:main', run())
        canonical.unlink()
        self.assertEqual('legacy:main', run())

    def test_workflows_prefer_canonical_agent_hook(self):
        root = Path(__file__).resolve().parents[3]
        canonical = self.put('.github/shipyard/run-agent', '#!/bin/sh\n')
        legacy = self.put('.shipyard/run-agent', '#!/bin/sh\n')
        canonical.chmod(0o755)
        legacy.chmod(0o755)
        for name in ('shipyard-agent.yml', 'shipyard-status-claimed.yml'):
            workflow = (root / '.github/workflows' / name).read_text()
            start = workflow.index('          if [ -x "$repo/.github/shipyard/run-agent" ]')
            end = workflow.index('          fi', start) + len('          fi')
            block = workflow[start:end]
            def choose():
                return subprocess.check_output(['bash', '-c',
                    'repo="$1"; agent_script=default\n' + block + '\nprintf "%s" "$agent_script"',
                    'bash', str(self.root)], text=True)
            self.assertEqual(str(canonical), choose())
            canonical.chmod(0o644)
            self.assertEqual(str(legacy), choose())
            legacy.chmod(0o644)
            self.assertEqual('default', choose())
            canonical.chmod(0o755)
            legacy.chmod(0o755)

    def test_role_scripts_use_composer_and_review_uses_ref(self):
        scripts = Path(__file__).resolve().parents[1]
        roles = {'triage': 'triage/run-status-triage', 'plan': 'plan/run-status-plan',
                 'agent': 'agent/run-agent', 'review': 'review/run-review',
                 'cto': 'cto/run-needs-cto', 'judge': 'judge/run-needs-judge',
                 'ceo': 'ceo/run-needs-ceo', 'audit': 'audit/run-audit',
                 'reject': 'reject/run-status-reject', 'compact': 'compact/run-needs-compact'}
        for role, name in roles.items():
            with self.subTest(role=role):
                source = (scripts / name).read_text()
                self.assertIn(f'prompts.compose_role_overlay("{role}"', source)
                if role == 'review':
                    self.assertIn('from_ref="origin/main"', source)
                if role == 'agent':
                    self.assertIn('archetypes_dir=sys.argv[3]', source)
                    self.assertIn('cp -R "$TOOLS/../archetypes" "$RUNNER_TEMP/archetypes"', source)

    def test_legacy_default_prompt_precedence_worktree(self):
        self.put('.shipyard/prompts/triage.md', 'LEGACY')
        self.assertIn('LEGACY', prompts.compose_role_overlay('triage', self.root))
        canonical = self.put('.github/shipyard/prompts/triage.md', 'CANONICAL')
        result = prompts.compose_role_overlay('triage', self.root)
        self.assertIn('CANONICAL', result)
        self.assertNotIn('LEGACY', result)
        canonical.write_text('', encoding='utf-8')
        self.assertEqual('', prompts.compose_role_overlay('triage', self.root))
        canonical.unlink()
        self.put('.github/shipyard/config.toml', '[prompts]\ntriage="INLINE"')
        config.clear_cache()
        result = prompts.compose_role_overlay('triage', self.root)
        self.assertIn('INLINE', result)
        self.assertNotIn('LEGACY', result)

    def test_legacy_default_prompt_ref_precedence_and_isolation(self):
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        subprocess.run(['git', '-C', str(self.root), 'config', 'user.email', 'test@example.com'], check=True)
        subprocess.run(['git', '-C', str(self.root), 'config', 'user.name', 'Test'], check=True)
        self.put('.shipyard/prompts/review.md', 'TRUSTED LEGACY')
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.root), 'commit', '-qm', 'legacy'], check=True)
        subprocess.run(['git', '-C', str(self.root), 'update-ref', 'refs/remotes/origin/main', 'HEAD'], check=True)
        canonical = self.put('.github/shipyard/prompts/review.md', 'UNTRUSTED CANONICAL')
        self.put('.shipyard/prompts/review.md', 'UNTRUSTED LEGACY')
        result = prompts.compose_role_overlay('review', self.root, from_ref='origin/main')
        self.assertIn('TRUSTED LEGACY', result)
        self.assertNotIn('UNTRUSTED', result)
        canonical.write_text('TRUSTED CANONICAL', encoding='utf-8')
        subprocess.run(['git', '-C', str(self.root), 'add', str(canonical)], check=True)
        subprocess.run(['git', '-C', str(self.root), 'commit', '-qm', 'canonical'], check=True)
        result = prompts.compose_role_overlay('review', self.root, from_ref='HEAD')
        self.assertIn('TRUSTED CANONICAL', result)
        self.assertNotIn('TRUSTED LEGACY', result)

    def test_default_and_inline_and_invalid_role(self):
        self.put('.github/shipyard/prompts/triage.md', 'DEFAULT')
        self.assertIn('DEFAULT', prompts.compose_role_overlay('triage', self.root))
        self.put('.github/shipyard/config.toml', '[prompts]\ntriage="INLINE"')
        config.clear_cache()
        self.assertIn('INLINE', prompts.compose_role_overlay('triage', self.root))
        with self.assertRaises(ValueError):
            prompts.compose_role_overlay('../evil', self.root)

    def test_context_budget_preserves_full_text_below_ceiling_and_drops_oldest_above(self):
        body = "B" * 12_000
        comments = ["C1:" + ("x" * 30_000), "C2:" + ("y" * 6_000)]
        b_out, c_out, rem = prompts.budget_issue_and_comments(body, comments, ceiling=200_000)
        self.assertEqual(b_out, body)
        self.assertIn(comments[0], c_out)
        self.assertIn(comments[1], c_out)
        self.assertEqual(rem, 200_000 - len(b_out) - len(c_out))

        # Above ceiling: drops oldest entries first while keeping newest entries whole and within ceiling.
        old1 = "OLD1:" + ("a" * 500)
        old2 = "OLD2:" + ("b" * 500)
        newest = "NEWEST:" + ("z" * 400)
        joined = prompts.join_newest_bounded([old1, old2, newest], max_chars=700)
        self.assertLessEqual(len(joined), 700)
        self.assertIn("2 earlier entry(ies) omitted", joined)
        self.assertIn(newest, joined)
        self.assertNotIn("OLD1:", joined)
        self.assertNotIn("OLD2:", joined)

        # Giant body + comments: never starves comments and respects combined ceiling.
        b2, c2, rem2 = prompts.budget_issue_and_comments("B" * 1800, ["C:" + ("m" * 400)], ceiling=1000)
        self.assertLessEqual(len(b2) + len(c2), 1000)
        self.assertIn("truncated at", b2)
        self.assertEqual(c2, "C:" + ("m" * 400))
        self.assertGreaterEqual(rem2, 0)


if __name__ == '__main__':
    unittest.main()
