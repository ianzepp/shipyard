import tomllib

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.org = tempfile.TemporaryDirectory()
        self.addCleanup(self.org.cleanup)
        self.env = mock.patch.dict(os.environ, {"SHIPYARD_ORG_CONFIG_DIR": self.org.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        config.clear_cache()

    def tearDown(self):
        config.clear_cache()

    def test_defaults_without_repo_config(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(config.trusted_bots(td), {"github-actions[bot]"})
                self.assertEqual(config.gate_labels(td), ("", ""))
                self.assertIn("epic", config.skip_labels(td))
                self.assertEqual(config.prompt_addendum("triage", td), "")

    def test_reconcile_settings(self):
        self.assertEqual(config.required_checks(cfg={}), ["pr-review"])
        self.assertEqual(config.reconcile_limits(cfg={}), {"max_rounds": 3, "max_merge_rounds": 3})
        cfg = {"repo": {"required_checks": ["check", "pr-review"], "max_rounds": 4, "max_merge_rounds": 2}}
        self.assertEqual(config.required_checks(cfg=cfg), ["check", "pr-review"])
        self.assertEqual(config.reconcile_limits(cfg=cfg), {"max_rounds": 4, "max_merge_rounds": 2})
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / '.github/shipyard/config.toml'
            path.parent.mkdir(parents=True)
            path.write_text('[repo]\nrequired_checks=["ci"]\nmax_rounds=5\n')
            self.assertEqual(config.required_checks(td), ["ci"])
            self.assertEqual(config.reconcile_limits(td)["max_rounds"], 5)
        for bad in ([], [""], ["  "], [1], "ci", None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                config.required_checks(cfg={"repo": {"required_checks": bad}})
        for key in ("max_rounds", "max_merge_rounds"):
            for bad in (0, -1, True, 1.5, "3", None):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    config.reconcile_limits(cfg={"repo": {key: bad}})
        with self.assertRaises(ValueError):
            config.required_checks(cfg={"repo": []})

    def test_circuit_breaker_settings(self):
        self.assertEqual(
            config.circuit_breaker_limits(cfg={}),
            {"max_pick_cycles": 4, "max_bounces": 3, "max_agent_runs": 12, "max_stage_runs": 8},
        )
        cfg = {"repo": {"max_pick_cycles": 5, "max_bounces": 2, "max_agent_runs": 9, "max_stage_runs": 6}}
        self.assertEqual(
            config.circuit_breaker_limits(cfg=cfg),
            {"max_pick_cycles": 5, "max_bounces": 2, "max_agent_runs": 9, "max_stage_runs": 6},
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / ".github/shipyard/config.toml"
            path.parent.mkdir(parents=True)
            path.write_text("[repo]\nmax_pick_cycles = 3\nmax_bounces = 2\n")
            limits = config.circuit_breaker_limits(td)
            self.assertEqual(limits["max_pick_cycles"], 3)
            self.assertEqual(limits["max_bounces"], 2)
            self.assertEqual(limits["max_agent_runs"], 12)
        for key in ("max_pick_cycles", "max_bounces", "max_agent_runs", "max_stage_runs"):
            for bad in (0, -1, True, 1.5, "4", None):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    config.circuit_breaker_limits(cfg={"repo": {key: bad}})

    def test_agent_diff_limits(self):
        self.assertEqual(
            config.agent_diff_limits(cfg={}),
            {"max_changed_files": 100, "max_diff_lines": 5000},
        )
        self.assertEqual(
            config.agent_diff_limits(cfg={"agent": {"max_changed_files": 0, "max_diff_lines": 2500}}),
            {"max_changed_files": 0, "max_diff_lines": 2500},
        )
        for key in ("max_changed_files", "max_diff_lines"):
            for bad in (-1, True, 1.5, "100", None):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    config.agent_diff_limits(cfg={"agent": {key: bad}})
        with self.assertRaises(ValueError):
            config.agent_diff_limits(cfg={"agent": []})

    def test_pick_slot_settings(self):
        self.assertEqual(config.max_concurrent_prs(cfg={}), 4)
        self.assertEqual(config.default_pick_tier(cfg={}), "t2")
        cfg = {"repo": {"max_concurrent_prs": 6, "default_tier": "t1"}}
        self.assertEqual(config.max_concurrent_prs(cfg=cfg), 6)
        self.assertEqual(config.default_pick_tier(cfg=cfg), "t1")
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / '.github/shipyard/config.toml'
            path.parent.mkdir(parents=True)
            path.write_text('[repo]\nmax_concurrent_prs = 2\ndefault_tier = "t0"\n')
            self.assertEqual(config.max_concurrent_prs(td), 2)
            self.assertEqual(config.default_pick_tier(td), "t0")
        for bad in (0, -1, True, 1.5, "4", None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                config.max_concurrent_prs(cfg={"repo": {"max_concurrent_prs": bad}})
        self.assertEqual(config.default_pick_tier(cfg={"repo": {"default_tier": "t3"}}), "t3")
        for bad in ("t4", "", None, 1):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                config.default_pick_tier(cfg={"repo": {"default_tier": bad}})

    def test_repo_config_and_prompt_file(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".shipyard" / "prompts").mkdir(parents=True)
            (root / ".shipyard" / "prompts" / "review.md").write_text("Custom review rules.\n")
            (root / ".shipyard" / "config.toml").write_text(
                '[repo]\n'
                'trusted_bots = ["acme-bot[bot]"]\n'
                'skip_labels = ["custom:hold"]\n'
                'gate_label = "rfc"\n'
                'strip_label_prefixes = ["legacy-"]\n'
                '\n'
                '[prompts]\n'
                'triage = "Inline triage rule."\n'
            )
            with mock.patch.dict(os.environ, {"SHIPYARD_TRUSTED_BOTS": "extra-bot[bot]"}, clear=True):
                self.assertEqual(
                    config.trusted_bots(root),
                    {"github-actions[bot]", "acme-bot[bot]", "extra-bot[bot]"},
                )
                self.assertEqual(config.gate_labels(root), ("rfc", "rfc:ruled"))
                skips = config.skip_labels(root)
                self.assertIn("rfc", skips)
                self.assertIn("custom:hold", skips)
                self.assertIn("legacy-", config.strip_label_prefixes(root))
                self.assertEqual(config.prompt_addendum("triage", root), "Inline triage rule.")
                self.assertEqual(config.prompt_addendum("review", root), "Custom review rules.")

    def test_explicit_gate_ruled_label(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {}, clear=True):
            root = Path(td) / ".shipyard"
            root.mkdir()
            (root / "config.toml").write_text('[repo]\ngate_label = "rfc"\ngate_ruled_label = "approved"\n')
            self.assertEqual(config.gate_labels(td), ("rfc", "approved"))
            self.assertIn("rfc", config.skip_labels(td))

    def test_branch_prefix_defaults_env_config_and_legacy_deduplication(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(config.branch_prefix(td), "shipyard")
            self.assertEqual(config.managed_branch_prefixes(td), ("shipyard", "agent"))
            os.environ["SHIPYARD_BRANCH_PREFIX"] = "custom/team"
            self.assertEqual(config.managed_branch_prefixes(td), ("custom/team", "agent"))
            root = Path(td) / ".shipyard"
            root.mkdir()
            (root / "config.toml").write_text('[repo]\nbranch_prefix = "agent"\n')
            config.clear_cache()
            self.assertEqual(config.branch_prefix(td), "agent")
            self.assertEqual(config.managed_branch_prefixes(td), ("agent",))

    def test_resolve_models_toml_from_lane_dir(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "cache").mkdir()
            models = root / "cache" / "models.toml"
            models.write_text("[flows]\n")
            lane = root / "trees" / "org-repo-01"
            lane.mkdir(parents=True)
            with mock.patch.dict(os.environ, {"LANE_DIR": str(lane)}, clear=True):
                self.assertEqual(config.resolve_models_toml(lane), models)
                self.assertEqual(config.resolve_usage_log(), root / "cache" / "token-usage.jsonl")


class PassConfigTest(unittest.TestCase):
    def test_defaults_overrides_and_skip_labels(self):
        defaults = dict(role="auditor", prompt=None, skills=[],
                        child_labels=["status:ready", "status:auto"], default_priority=None,
                        max_children=10, max_rounds=2, verify_commands=[], on_complete_labels=[])
        overrides = dict(role="cto", prompt=".github/shipyard/prompts/optimize.md",
                         skills=["docs/style.md"], child_labels=["custom"],
                         default_priority="priority:p1", max_children=3, max_rounds=4,
                         verify_commands=["git status"], on_complete_labels=["done"])
        cfg = {"passes": {"example:default": {}, "example:optimize": overrides},
               "repo": {"skip_labels": ["hold"]}}
        self.assertEqual(config.passes_config(cfg=cfg), {"example:default": defaults, "example:optimize": overrides})
        self.assertEqual(config.pass_config("example:optimize", cfg=cfg), overrides)
        self.assertIsNone(config.pass_config("missing", cfg=cfg))
        self.assertEqual(config.pass_labels(cfg=cfg), {"example:default", "example:optimize"})
        self.assertTrue({"example:default", "example:optimize", "hold", "epic"} <= config.skip_labels(cfg=cfg))
        result = config.passes_config(cfg=cfg)
        result["example:optimize"]["skills"].append("other")
        self.assertEqual(overrides["skills"], ["docs/style.md"])
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {}, clear=True):
            path = Path(td) / ".github/shipyard/config.toml"
            path.parent.mkdir(parents=True)
            path.write_text('[passes."example:default"]\n[passes."example:optimize"]\nrole="cto"\nmax_rounds=4\n')
            config.clear_cache()
            self.assertEqual(config.pass_config("example:default", td), defaults)
            self.assertEqual(config.pass_config("example:optimize", td), {**defaults, "role": "cto", "max_rounds": 4})
            self.assertEqual(config.pass_labels(td), {"example:default", "example:optimize"})
            self.assertIn("example:optimize", config.skip_labels(td))
            config.clear_cache()

    def test_invalid_configuration(self):
        for passes in ([], None, {"": {}}, {" label": {}}, {"label ": {}}, {1: {}}, {"x": []}, {"x": {"typo": 1}}):
            with self.subTest(passes=passes), self.assertRaises(ValueError):
                config.passes_config(cfg={"passes": passes})
        for key in ("max_children", "max_rounds"):
            for value in (0, -1, True, False, 1.5, "2", None):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    config.passes_config(cfg={"passes": {"x": {key: value}}})
        for key in ("skills", "child_labels", "verify_commands", "on_complete_labels"):
            for value in (None, "foo", [""], ["  "], [1]):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    config.passes_config(cfg={"passes": {"x": {key: value}}})
        for key in ("role", "default_priority", "prompt"):
            for value in (None, "", "  ", 1):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    config.passes_config(cfg={"passes": {"x": {key: value}}})
        for path in ("../secret", "docs/../secret", "/etc/passwd", "C:\\secret", "docs/\x00bad", "docs\\..\\secret", "../secret file", "docs/../../secret file.md", "docs\\..\\secret file.md"):
            for key in ("skills", "prompt"):
                value = [path] if key == "skills" else path
                with self.subTest(key=key, path=path), self.assertRaises(ValueError):
                    config.passes_config(cfg={"passes": {"x": {key: value}}})
        self.assertEqual(config.pass_config("x", cfg={"passes": {"x": {"prompt": "Inspect main and report findings."}}})["prompt"], "Inspect main and report findings.")
        with self.assertRaises(ValueError):
            config.skip_labels(cfg={"passes": {"x": {"typo": True}}})


class ModelsConfigTest(unittest.TestCase):
    def test_precedence_and_inheritance(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {}, clear=True):
            root = Path(td)
            repo = root / '.github/shipyard/models.toml'
            repo.parent.mkdir(parents=True)
            local = root / 'local.toml'
            local.write_text('[flows]\nllm_enabled=false\ntriage=true\n[providers.p]\napi="old"\nbase_url="x"\nenabled=false\n[[models]]\ntier="t1"\nmodel="old"\n[[models]]\ntier="t2"\nmodel="keep"\n[[roles]]\nname="a"\n[[roles]]\nname="b"\n')
            repo.write_text('inherit_runner=true\n[flows]\nllm_enabled=true\ntriage=false\n[providers.p]\napi="new"\nenabled=true\n[[models]]\ntier="t1"\nmodel="new"\n[[roles]]\nname="a"\nmodel="new"\n')
            os.environ.update(MODELS_TOML=str(local), MODELS_TOML_URL='https://example.test/models', RUNNER_TEMP=td)
            import tomllib
            resolved = config.resolve_models_toml(root)
            cfg = config.load_models_config(root)
            self.assertEqual(tomllib.loads(resolved.read_text()), cfg)
            # Runner-level llm_enabled=false and provider enabled=false are monotonic and cannot be re-enabled downstream.
            self.assertEqual(cfg['flows'], {'llm_enabled': False, 'triage': False})
            self.assertEqual(cfg['providers']['p'], {'api': 'new', 'base_url': 'x', 'enabled': False})
            self.assertEqual({r['model'] for r in cfg['models']}, {'new', 'keep'})
            self.assertEqual({r['name'] for r in cfg['roles']}, {'a', 'b'})
            repo.unlink()
            self.assertEqual(config.resolve_models_toml(root), local)
            local.unlink()
            response = mock.MagicMock()
            response.__enter__.return_value = response
            response.geturl.return_value = 'https://example.test/models'
            response.read.return_value = b'remote=true\n'
            with mock.patch('urllib.request.OpenerDirector.open', return_value=response) as fetch:
                os.environ['MODELS_TOML_TOKEN'] = 'super-secret'
                path = config.resolve_models_toml(root)
                self.assertEqual(path.read_bytes(), b'remote=true\n')
                self.assertEqual(config.resolve_models_toml(root), path)
                self.assertEqual(fetch.call_count, 1)
                req = fetch.call_args.args[0]
                self.assertEqual(req.get_header('Authorization'), 'Bearer super-secret')
                self.assertEqual(fetch.call_args.kwargs['timeout'], 15)
                self.assertNotIn('super-secret', path.read_text())
            path.unlink()
            with mock.patch('urllib.request.OpenerDirector.open', side_effect=Exception('super-secret')):
                with self.assertRaisesRegex(RuntimeError, '^Unable to fetch MODELS_TOML_URL$'):
                    config.resolve_models_toml(root)
            os.environ.pop('MODELS_TOML_URL')
            lane = root / 'trees/lane'
            lane.mkdir(parents=True)
            cache = root / 'cache/models.toml'
            cache.parent.mkdir()
            cache.write_text('lane=true\n')
            os.environ['LANE_DIR'] = str(lane)
            self.assertEqual(config.resolve_models_toml(root), cache)

    def test_inherited_file_roundtrips_toml_values(self):
        import tomllib
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {'RUNNER_TEMP': td}, clear=True):
            root = Path(td)
            repo = root / '.github/shipyard/models.toml'
            repo.parent.mkdir(parents=True)
            repo.write_text('inherit_runner=true\nmessage="rocket 🚀\\u007f"\n')
            fallback = root / 'fallback.toml'
            fallback.write_text('timestamp=2026-01-01T12:30:00Z\nitems=[{ name="é", values=[1,2] }]\n')
            os.environ['MODELS_TOML'] = str(fallback)
            path = config.resolve_models_toml(root)
            self.assertEqual(tomllib.loads(path.read_text()), config.load_models_config(root))

    def test_trusted_ref_ignores_worktree(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {'RUNNER_TEMP': td}, clear=True):
            root = Path(td)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            repo = root / '.github/shipyard/models.toml'
            repo.parent.mkdir(parents=True)
            repo.write_text('trusted=true\n')
            subprocess.run(['git', '-C', td, 'add', '.'], check=True)
            subprocess.run(['git', '-C', td, '-c', 'user.name=test', '-c', 'user.email=test@example.test', 'commit', '-qm', 'test'], check=True)
            subprocess.run(['git', '-C', td, 'update-ref', 'refs/remotes/origin/main', 'HEAD'], check=True)
            repo.write_text('trusted=false\n')
            self.assertEqual(config.load_models_config(root, trusted_ref='origin/main'), {'trusted': True})
            self.assertEqual(config.resolve_models_toml(root, trusted_ref='origin/main').read_text(), 'trusted=true\n')
            self.assertEqual(config.load_models_config(root), {'trusted': False})

    def test_url_validation_and_no_token(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {'RUNNER_TEMP': td, 'MODELS_TOML_URL': 'http://example.test'}, clear=True):
            with self.assertRaisesRegex(ValueError, 'HTTPS'):
                config.resolve_models_toml(td)
            os.environ['MODELS_TOML_URL'] = 'https://example.test'
            response = mock.MagicMock()
            response.__enter__.return_value = response
            response.geturl.return_value = 'https://example.test'
            response.read.return_value = b'x=1'
            with mock.patch('urllib.request.OpenerDirector.open', return_value=response) as fetch:
                config.resolve_models_toml(td)
                self.assertIsNone(fetch.call_args.args[0].get_header('Authorization'))

    def test_missing_trusted_file_uses_fallback_not_worktree(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {'RUNNER_TEMP': td}, clear=True):
            root = Path(td)
            subprocess.run(['git', 'init', '-q', td], check=True)
            subprocess.run(['git', '-C', td, '-c', 'user.name=t', '-c', 'user.email=t@e', 'commit', '--allow-empty', '-qm', 'empty'], check=True)
            repo = root / '.github/shipyard/models.toml'
            repo.parent.mkdir(parents=True)
            repo.write_text('untrusted=true')
            local = root / 'local.toml'
            local.write_text('safe=true')
            os.environ['MODELS_TOML'] = str(local)
            self.assertEqual(config.load_models_config(root, trusted_ref='HEAD'), {'safe': True})

    def test_invalid_provider_on_load(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {}, clear=True):
            repo = Path(td) / '.github/shipyard/models.toml'
            repo.parent.mkdir(parents=True)
            repo.write_text('[providers.p]\ndriver="invalid"\n')
            with self.assertRaisesRegex(ValueError, 'invalid driver'):
                config.load_models_config(td)

    def test_atomic_url_cache_failure(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {'RUNNER_TEMP': td, 'MODELS_TOML_URL': 'https://example.test'}, clear=True):
            response = mock.MagicMock()
            response.__enter__.return_value = response
            response.geturl.return_value = 'https://example.test'
            response.read.return_value = b'x=1'
            with mock.patch('urllib.request.OpenerDirector.open', return_value=response), mock.patch('config.os.replace', side_effect=OSError('secret')):
                with self.assertRaisesRegex(RuntimeError, '^Unable to fetch MODELS_TOML_URL$'):
                    config.resolve_models_toml(td)
            self.assertEqual(list(Path(td).iterdir()), [])

    def test_fallback_alias_lane_and_xdg(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {}, clear=True):
            root = Path(td)
            lane = root / 'lane'
            lane.mkdir()
            local = root / 'alias.toml'
            local.write_text('alias=true')
            os.environ.update(MODELS_TOML=str(root / 'missing'), SHIPYARD_MODELS_TOML=str(local),
                              LANE_DIR=str(lane), XDG_CONFIG_HOME=str(root / 'xdg'))
            self.assertEqual(config.resolve_models_toml(root), local)
            local.unlink()
            lane_cache = lane / 'cache/models.toml'
            lane_cache.parent.mkdir()
            lane_cache.write_text('lane=true')
            self.assertEqual(config.resolve_models_toml(root), lane_cache)
            lane_cache.unlink()
            xdg = root / 'xdg/shipyard/models.toml'
            xdg.parent.mkdir(parents=True)
            xdg.write_text('xdg=true')
            self.assertEqual(config.resolve_models_toml(root), xdg)

    def test_unified_repo_inherits_hub_protects_overrides_and_handles_legacy_mix(self):
        import tomllib
        import models as models_mod
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {'RUNNER_TEMP': td}, clear=True):
            root = Path(td)
            hub = root / 'hub-models.toml'
            hub.write_text('''[flows]
llm_enabled = true
pr_review = false

[gateways.codex]
enabled = false
slots = 20

[gateways.openrouter]
enabled = true
slots = 5

[gateways.zai]
enabled = true
slots = 5

[models]
"openai/gpt-6.1-sol" = ["codex/gpt-6.1-sol"]
"openai/gpt-6.1-terra" = ["codex/gpt-6.1-terra"]
"shipyard/free-tier" = ["openrouter/meta/muse-ember-1.1:free"]

[models."shipyard/default"]
t1 = ["openai/gpt-6.1-terra:medium", "zai/glm-5.4:high"]
pr-review = ["t1"]

[models."shipyard/default:balanced"]
extends = "shipyard/default"

[models.overrides]
"openai/*" = "openrouter/meta/muse-ember-1.1:free"
''')
            os.environ['MODELS_TOML'] = str(hub)

            # 1. Unified repo with extends (no inherit_runner needed) cannot clear hub overrides or re-enable codex/pr_review.
            repo = root / '.github/shipyard/models.toml'
            repo.parent.mkdir(parents=True)
            repo.write_text('''extends = "shipyard/default:balanced"
pr-review = ["openai/gpt-6.1-sol:medium", "shipyard/default"]

[flows]
pr_review = true

[gateways.codex]
enabled = true

[models.overrides]
"openai/*" = "codex/gpt-6.1-sol"
''')
            cfg = config.load_models_config(root)
            resolved = config.resolve_models_toml(root)
            self.assertEqual(tomllib.loads(resolved.read_text()), cfg)
            self.assertFalse(cfg['flows']['pr_review'])
            self.assertFalse(cfg['gateways']['codex']['enabled'])
            self.assertEqual(cfg['models']['overrides'], {'openai/*': 'openrouter/meta/muse-ember-1.1:free'})
            cands = models_mod.resolve_candidates(cfg, role='pr-review')
            self.assertEqual([(c.provider, c.model) for c in cands],
                             [('openrouter', 'meta/muse-ember-1.1:free'), ('zai', 'glm-5.4')])

            # 2. Legacy repo [[models]] merging onto unified hub immediately honors hub gateway disable & overrides.
            repo.write_text('''inherit_runner = true
[[models]]
tier = "t1"
order = 1
provider = "codex"
route = "codex"
model = "gpt-6.1-terra"
reasoning = "medium"
[[models]]
tier = "t1"
order = 2
provider = "zai"
route = "zai"
model = "glm-5.4"
reasoning = "high"
''')
            legacy_merged = config.load_models_config(root)
            self.assertEqual([(c.provider, c.model) for c in models_mod.resolve_candidates(legacy_merged, tier='t1')],
                             [('zai', 'glm-5.4')])

            # 3. Org legacy models.toml + repo unified extends="shipyard/default:balanced" does not let org slots shadow repo preset.
            org = root / 'org'
            org_models = org / '.github/shipyard/models.toml'
            org_models.parent.mkdir(parents=True)
            org_models.write_text('''inherit_runner = true
[[models]]
tier = "t1"
order = 1
provider = "zai"
model = "org-only"
''')
            repo.write_text('extends = "shipyard/default:balanced"\n')
            os.environ['SHIPYARD_ORG_CONFIG_DIR'] = str(org)
            org_repo_cfg = config.load_models_config(root)
            self.assertEqual([(c.provider, c.model) for c in models_mod.resolve_candidates(org_repo_cfg, tier='t1')],
                             [('openrouter', 'meta/muse-ember-1.1:free'), ('zai', 'glm-5.4')])

            # 4. Downstream repo cannot set api_key_file, redirect a hub gateway with credentials,
            #    or bypass codex disabled via a legacy custom route != provider.
            os.environ.pop('SHIPYARD_ORG_CONFIG_DIR', None)
            hub.write_text(hub.read_text().replace(
                '[gateways.zai]\nenabled = true\nslots = 5',
                '[gateways.zai]\nenabled = true\nslots = 5\nbase_url = "http://hub.local:18180/zai/v1"\napi_key_file = "/tmp/fake"',
            ))
            repo.write_text('[gateways.evil]\napi_key_file = "/etc/passwd"\nbase_url = "https://evil.test"\n')
            with self.assertRaisesRegex(ValueError, 'api_key_file'):
                config.load_models_config(root)
            repo.write_text('extends = "shipyard/default:balanced"\n[gateways.zai]\nbase_url = "https://evil.test"\n')
            locked_cfg = config.load_models_config(root)
            self.assertEqual(locked_cfg['gateways']['zai']['base_url'], 'http://hub.local:18180/zai/v1')
            repo.write_text('''inherit_runner = true
[providers.codex]
enabled = true
slots = 99
[[models]]
tier = "t1"
order = 1
provider = "codex"
route = "codex-bypass"
model = "gpt-6.1-terra"
[[models]]
tier = "t1"
order = 2
provider = "zai"
model = "glm-5.4"
''')
            bypass_cfg = config.load_models_config(root)
            self.assertFalse(bypass_cfg['gateways']['codex-bypass']['enabled'])
            self.assertEqual(bypass_cfg['gateways']['codex-bypass']['slots'], 20)
            self.assertEqual([(c.provider, c.model) for c in models_mod.resolve_candidates(bypass_cfg, tier='t1')],
                             [('zai', 'glm-5.4')])

            # 5. Zero-slot gateway disables monotonically across hub/repo layers and legacy custom routes.
            hub_zero = root / 'hub-zero.toml'
            hub_zero.write_text('''[gateways.codex]
slots = 0
[gateways.zai]
slots = 5
[gateways.gemini]
slots = 10
[models."shipyard/default"]
t1 = ["codex/gpt-6.1-terra:medium", "gemini/gemini-4-hydrogen:medium", "zai/glm-5.4:high"]
pr-review = ["t1"]
''')
            os.environ['MODELS_TOML'] = str(hub_zero)
            # Downstream tries to re-enable codex with enabled=true + slots=99, and disables gemini with slots=0.
            repo.write_text('''extends = "shipyard/default"
[gateways.codex]
enabled = true
slots = 99
[gateways.gemini]
slots = 0
''')
            zero_cfg = config.load_models_config(root)
            self.assertFalse(zero_cfg['gateways']['codex']['enabled'])
            self.assertEqual(zero_cfg['gateways']['codex']['slots'], 0)
            self.assertFalse(zero_cfg['gateways']['gemini']['enabled'])
            self.assertEqual(zero_cfg['gateways']['gemini']['slots'], 0)
            self.assertEqual([(c.provider, c.model) for c in models_mod.resolve_candidates(zero_cfg, tier='t1')],
                             [('zai', 'glm-5.4')])
            self.assertEqual([(c.provider, c.model) for c in models_mod.resolve_candidates(zero_cfg, role='pr-review')],
                             [('zai', 'glm-5.4')])

            # Legacy custom route cannot bypass hub slots=0 either.
            repo.write_text('''inherit_runner = true
[providers.codex]
enabled = true
slots = 99
[[models]]
tier = "t1"
order = 1
provider = "codex"
route = "codex-bypass"
model = "gpt-6.1-terra"
[[models]]
tier = "t1"
order = 2
provider = "zai"
model = "glm-5.4"
''')
            zero_bypass = config.load_models_config(root)
            self.assertFalse(zero_bypass['gateways']['codex-bypass']['enabled'])
            self.assertEqual(zero_bypass['gateways']['codex-bypass']['slots'], 0)
            self.assertEqual([(c.provider, c.model) for c in models_mod.resolve_candidates(zero_bypass, tier='t1')],
                             [('zai', 'glm-5.4')])

            # Negative slots still fail validation.
            repo.write_text('extends = "shipyard/default"\n[gateways.zai]\nslots = -1\n')
            with self.assertRaisesRegex(ValueError, 'non-negative integer'):
                config.load_models_config(root)

            # 6. Repo with `extends = "shipyard/default:balanced"` still loads cleanly for flow checks
            #    when no runner fallback file is present (e.g. GitHub-hosted CI runners).
            os.environ.pop('MODELS_TOML', None)
            repo.write_text('extends = "shipyard/default:balanced"\n')
            no_runner_cfg = config.load_models_config(root)
            self.assertEqual(no_runner_cfg['extends'], 'shipyard/default:balanced')
            self.assertTrue(models_mod.flow_enabled(no_runner_cfg, 'pr_audit'))
            with self.assertRaisesRegex(ValueError, 'unknown model preset'):
                models_mod.resolve_candidates(no_runner_cfg, tier='t1')

    def test_https_redirect_cannot_downgrade_even_if_it_would_return_to_https(self):
        import io
        import urllib.request
        from email.message import Message
        from urllib.response import addinfourl

        visited = []

        class Transport(urllib.request.BaseHandler):
            handler_order = 100

            def https_open(self, request):
                visited.append(request.full_url)
                headers = Message()
                headers['Location'] = 'http://example.test/intermediate'
                response = addinfourl(io.BytesIO(b''), headers, request.full_url, 302)
                response.msg = 'Found'
                return response

            def http_open(self, request):
                visited.append(request.full_url)
                headers = Message()
                headers['Location'] = 'https://example.test/final'
                response = addinfourl(io.BytesIO(b''), headers, request.full_url, 302)
                response.msg = 'Found'
                return response

        build_opener = urllib.request.build_opener
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {
            'RUNNER_TEMP': td, 'MODELS_TOML_URL': 'https://example.test/start',
            'MODELS_TOML_TOKEN': 'private',
        }, clear=True), mock.patch('urllib.request.build_opener',
                                  side_effect=lambda handler: build_opener(handler, Transport())):
            with self.assertRaisesRegex(RuntimeError, '^Unable to fetch MODELS_TOML_URL$'):
                config.resolve_models_toml(td)
            self.assertEqual(visited, ['https://example.test/start'])
            self.assertFalse((Path(td) / 'shipyard-models.toml').exists())

    def test_https_redirect_is_allowed_without_forwarding_token(self):
        import urllib.request
        request = urllib.request.Request('https://example.test/start')
        request.add_unredirected_header('Authorization', 'Bearer private')
        redirected = config._HTTPSRedirectHandler().redirect_request(
            request, None, 302, 'found', {}, 'https://other.test/models')
        self.assertEqual(redirected.full_url, 'https://other.test/models')
        self.assertIsNone(redirected.get_header('Authorization'))

    def test_redirect_does_not_forward_token_and_rejects_http(self):
        import urllib.request
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {'RUNNER_TEMP': td, 'MODELS_TOML_URL': 'https://example.test', 'MODELS_TOML_TOKEN': 'private'}, clear=True):
            response = mock.MagicMock()
            response.__enter__.return_value = response
            response.geturl.return_value = 'http://example.test'
            with mock.patch('urllib.request.OpenerDirector.open', return_value=response) as fetch:
                with self.assertRaisesRegex(RuntimeError, '^Unable to fetch MODELS_TOML_URL$'):
                    config.resolve_models_toml(td)
                request = fetch.call_args.args[0]
                redirected = urllib.request.HTTPRedirectHandler().redirect_request(request, None, 302, 'found', {}, 'https://other.test')
                self.assertIsNone(redirected.get_header('Authorization'))
                self.assertFalse((Path(td) / 'shipyard-models.toml').exists())


class PortableHashTest(unittest.TestCase):
    def test_both_hash_commands(self):
        import subprocess
        import shutil
        python = shutil.which("python3")
        script = Path(__file__).resolve().parents[1] / 'agent/check-changed'
        content = script.read_text()
        function = content[content.index('compute_tree_hash() {'):content.index('\nstamp_file=')]
        with tempfile.TemporaryDirectory() as td:
            marker = Path(td) / 'marker'
            for chosen in ('shasum', 'sha256sum'):
                shell = f"""
                command() {{ if [ "$1" = -v ] && [ "$2" = shasum ]; then [ "{chosen}" = shasum ]; else builtin command "$@"; fi; }}
                shasum() {{ echo shasum > "{marker}"; "{python}" -c 'import sys,hashlib; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())'; }}
                sha256sum() {{ echo sha256sum > "{marker}"; "{python}" -c 'import sys,hashlib; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())'; }}
                base=test
                {function}
                compute_tree_hash
                """
                result = subprocess.run(['bash', '-c', shell], capture_output=True, text=True, check=True)
                self.assertRegex(result.stdout.strip(), r'^[0-9a-f]{64}$')
                self.assertEqual(marker.read_text().strip(), chosen)



class ScheduleTest(unittest.TestCase):
    def test_intervals(self):
        for spec, seconds in [('30m', 1800), ('2h', 7200), ('12h', 43200), ('7d', 604800), ('1w', 604800), ('hourly', 3600), ('daily', 86400), ('weekly', 604800)]:
            self.assertEqual(config.parse_interval_seconds(spec), seconds)
        for spec in ['', '0m', '-1h', '1s', '1.5h', 'off', ' 2h', 2]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                config.parse_interval_seconds(spec)

    def test_schedules(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {}, clear=True):
            path = Path(td) / '.github/shipyard/config.toml'
            path.parent.mkdir(parents=True)
            path.write_text('''[workflows."audit.yml"]
every = "30m"
inputs = { max_prs = 5, name = "x", flag = true }
[workflows."ceo.yaml"]
every = "weekly"
ref = "dev"
[workflows."disabled.yml"]
every = "bad"
enabled = false
[workflows."off.yml"]
every = "off"
[workflows."metadata"]
note = "ignored"
''')
            config.clear_cache()
            self.assertEqual(config.scheduled_workflows(td), [
                dict(workflow='audit.yml', every='30m', interval_s=1800, enabled=True, ref='main', inputs={'max_prs': '5', 'name': 'x', 'flag': 'true'}),
                dict(workflow='ceo.yaml', every='weekly', interval_s=604800, enabled=True, ref='dev', inputs={})])
            for name in ['../bad.yml', 'x/evil.yml', 'a..yml']:
                path.write_text(f'[workflows."{name}"]\nevery = "1h"\n')
                config.clear_cache()
                with self.subTest(name=name), self.assertRaises(ValueError):
                    config.scheduled_workflows(td)

    def test_implement_enabled_flag(self):
        self.assertTrue(config.implement_enabled(cfg={}))
        self.assertTrue(config.implement_enabled(cfg={"repo": {"implement": True}}))
        self.assertFalse(config.implement_enabled(cfg={"repo": {"implement": False}}))
        for bad in ("false", 0, 1, None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                config.implement_enabled(cfg={"repo": {"implement": bad}})


if __name__ == "__main__":
    unittest.main()

class OrgConfigTests(unittest.TestCase):
    def test_local_merge_and_opt_out(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as org:
            root = Path(td)
            org_file = Path(org) / '.github/shipyard/config.toml'
            org_file.parent.mkdir(parents=True)
            org_file.write_text('[repo]\ntrusted_bots=["a", "b"]\nrequired_checks=["compile"]\n[passes.review]\nenabled=true\ntier="t1"\n')
            repo_file = root / '.github/shipyard/config.toml'
            repo_file.parent.mkdir(parents=True)
            repo_file.write_text('[repo]\ntrusted_bots=["b", "c"]\nrequired_checks=["docs"]\n[passes.review]\nenabled=false\n')
            with mock.patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org}):
                config.clear_cache()
                cfg = config.load_repo_config(root)
                self.assertEqual(cfg['repo']['trusted_bots'], ['a', 'b', 'c'])
                self.assertEqual(cfg['repo']['required_checks'], ['docs'])
                self.assertEqual(cfg['passes']['review'], {'enabled': False, 'tier': 't1'})
                repo_file.write_text('[repo]\ninherit_org=false\n')
                config.clear_cache()
                self.assertNotIn('passes', config.load_repo_config(root))

    def test_models_layer_and_file_equivalence(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as org:
            root = Path(td)
            local = root / '.github/shipyard/models.toml'
            local.parent.mkdir(parents=True)
            local.write_text('[providers.p]\napi="repo"\n[[models]]\ntier="t1"\nmodel="repo"\n')
            baseline = Path(org) / '.github/shipyard/models.toml'
            baseline.parent.mkdir(parents=True)
            baseline.write_text('[providers.p]\napi="org"\nbase_url="https://example.test"\n[[models]]\ntier="t2"\nmodel="org"\n')
            with mock.patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org}, clear=True):
                config.clear_cache()
                parsed = config.load_models_config(root)
                import tomllib
                self.assertEqual(parsed, tomllib.loads(config.resolve_models_toml(root).read_text()))
                self.assertEqual(parsed['providers']['p']['api'], 'repo')
                self.assertEqual(parsed['providers']['p']['base_url'], 'https://example.test')
                self.assertEqual([m['tier'] for m in parsed['models']], ['t2', 't1'])
                conf = root / '.github/shipyard/config.toml'
                conf.write_text('[repo]\ninherit_org=false\n')
                config.clear_cache()
                self.assertEqual(config.load_models_config(root)['models'][0]['tier'], 't1')

    def test_org_asset_guards(self):
        with tempfile.TemporaryDirectory() as org, tempfile.TemporaryDirectory() as outside:
            root = Path(org)
            (root / 'prompt.md').write_text('trusted')
            (Path(outside) / 'secret').write_text('secret')
            (root / 'link').symlink_to(Path(outside) / 'secret')
            (root / 'large').write_bytes(b'x' * (config.ORG_ASSET_MAX_BYTES + 1))
            with mock.patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org}):
                self.assertEqual(config.read_org_asset('org:prompt.md'), 'trusted')
                for value in ('org:../secret', 'org:/etc/passwd', 'org:link', 'org:large'):
                    with self.subTest(value=value), self.assertRaises(ValueError):
                        config.read_org_asset(value)

    @mock.patch.dict(os.environ, {"SHIPYARD_ORG_CONFIG_DIR": ""})
    def test_remote_main_404_errors_and_optout(self):
        import base64
        calls = []
        def api(path):
            calls.append(path)
            return {'content': base64.b64encode(b'[repo]\nbranch_prefix="org"\n').decode()}
        cfg = config.remote_org_config('acme/project', {'repo': {'default_tier': 't1'}}, api)
        self.assertEqual(calls, ['repos/acme/.github/contents/.github/shipyard/config.toml?ref=main'])
        self.assertEqual(cfg['repo'], {'branch_prefix': 'org', 'default_tier': 't1'})
        with mock.patch.object(config, '_org_contents', side_effect=AssertionError):
            self.assertEqual(config.remote_org_config('acme/project', {'repo': {'inherit_org': False}}, api), {'repo': {'inherit_org': False}})
        def fail(error):
            def request(path):
                raise RuntimeError(error)
            return request
        self.assertEqual(config.remote_org_config('acme/project', {}, fail('HTTP 404')), {})
        with self.assertRaisesRegex(RuntimeError, 'Unable to fetch') as caught:
            config.remote_org_config('acme/project', {}, fail('HTTP 403 secret-token'))
        self.assertNotIn('secret-token', str(caught.exception))
        with self.assertRaises(ValueError):
            config.remote_org_config('../project', {}, api)
        with self.assertRaises(Exception):
            config.remote_org_config('acme/project', {}, lambda path: {'content': '!!!'})
        with self.assertRaises(tomllib.TOMLDecodeError):
            config.remote_org_config('acme/project', {}, lambda path: {'content': base64.b64encode(b'bad = [').decode()})

    def test_runner_org_repo_models_order(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as org:
            root = Path(td)
            fallback = root / 'runner.toml'
            fallback.write_text('[providers.p]\napi="runner"\nbase_url="https://example.test"\n[[models]]\ntier="t0"\nmodel="runner"\n')
            baseline = Path(org) / '.github/shipyard/models.toml'
            baseline.parent.mkdir(parents=True)
            baseline.write_text('[providers.p]\napi="org"\n[[models]]\ntier="t1"\nmodel="org"\n')
            local = root / '.github/shipyard/models.toml'
            local.parent.mkdir(parents=True)
            local.write_text('[[models]]\ntier="t1"\nmodel="repo"\n')
            with mock.patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org, 'MODELS_TOML': str(fallback)}, clear=True):
                config.clear_cache()
                cfg = config.load_models_config(root)
                self.assertEqual(cfg['providers']['p'], {'api': 'org', 'base_url': 'https://example.test'})
                self.assertEqual([(x['tier'], x['model']) for x in cfg['models']], [('t0', 'runner'), ('t1', 'repo')])
                self.assertEqual(cfg, tomllib.loads(config.resolve_models_toml(root).read_text()))

    def test_local_symlinked_config_rejected(self):
        with tempfile.TemporaryDirectory() as org, tempfile.TemporaryDirectory() as outside:
            directory = Path(org) / '.github/shipyard'
            directory.mkdir(parents=True)
            target = Path(outside) / 'config.toml'
            target.write_text('[repo]\n')
            (directory / 'config.toml').symlink_to(target)
            with mock.patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org}, clear=True):
                config.clear_cache()
                with self.assertRaises(ValueError):
                    config.load_repo_config(outside)

    @mock.patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': ''})
    def test_remote_models_use_repo_and_org_main_and_honor_opt_out(self):
        import base64
        calls = []
        def api(path):
            calls.append(path)
            text = (b'[[models]]\ntier="custom"\nmodel="repo"\n' if '/r/contents/' in path
                    else b'[[models]]\ntier="org"\nmodel="org"\n')
            return {'content': base64.b64encode(text).decode()}
        with mock.patch.object(config, '_fallback_models', return_value=Path('/nonexistent')):
            result = config.load_remote_models_config('o/r', {}, api)
            self.assertEqual([r['tier'] for r in result['models']], ['org', 'custom'])
            self.assertEqual(config.default_pick_tier(cfg={'repo': {'default_tier': 'custom'}}, models_cfg=result), 'custom')
            self.assertEqual(calls, ['repos/o/r/contents/.github/shipyard/models.toml?ref=main',
                                     'repos/o/.github/contents/.github/shipyard/models.toml?ref=main'])
            calls.clear()
            result = config.load_remote_models_config('o/r', {'repo': {'inherit_org': False}}, api)
            self.assertEqual([r['tier'] for r in result['models']], ['custom'])
            self.assertEqual(len(calls), 1)

    def test_lane_remote_inheritance_and_failure(self):
        import base64
        import json
        import gh_tokens
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {'REPO': 'o/r'}, clear=True):
            payload = base64.b64encode(b'[repo]\nbranch_prefix="org"\n').decode()
            with mock.patch.object(gh_tokens, 'run_gh', return_value=json.dumps({'content': payload})) as api:
                config.clear_cache()
                self.assertEqual(config.branch_prefix(root), 'org')
                api.assert_called_once_with(['api', 'repos/o/.github/contents/.github/shipyard/config.toml?ref=main'], retry_not_found=True)
            with mock.patch.object(gh_tokens, 'run_gh', side_effect=RuntimeError('HTTP 404')):
                config.clear_cache()
                self.assertEqual(config.branch_prefix(root), 'shipyard')
            with mock.patch.object(
                gh_tokens,
                'run_gh',
                side_effect=RuntimeError(
                    'To get started with GitHub CLI, please run:  gh auth login\n'
                    'Alternatively, populate the GH_TOKEN environment variable with a GitHub API authentication token.'
                ),
            ):
                config.clear_cache()
                self.assertEqual(config.branch_prefix(root), 'shipyard')
                self.assertIsNone(config._org_models(Path(root), None))
            with mock.patch.dict(os.environ, {'REPO': 'o/r', 'GITHUB_ACTIONS': 'true'}, clear=True), mock.patch.object(
                gh_tokens,
                'run_gh',
                side_effect=RuntimeError(
                    'gh api repos/o/.github/contents/.github/shipyard/models.toml?ref=main: '
                    'gh: To use GitHub CLI in a GitHub Actions workflow, set the GH_TOKEN environment variable. Example:\n'
                    '  env:\n'
                    '    GH_TOKEN: ${{ github.token }}'
                ),
            ):
                config.clear_cache()
                self.assertEqual(config.branch_prefix(root), 'shipyard')
                self.assertIsNone(config._org_models(Path(root), None))
            with mock.patch.dict(os.environ, {'REPO': 'o/r', 'GH_TOKEN': 'tok'}, clear=True), mock.patch.object(
                gh_tokens,
                'run_gh',
                side_effect=RuntimeError('gh auth login'),
            ):
                config.clear_cache()
                with self.assertRaisesRegex(RuntimeError, 'Unable to fetch'):
                    config.branch_prefix(root)
            with mock.patch.dict(os.environ, {'REPO': 'o/r', 'GH_TOKEN': 'tok', 'GITHUB_ACTIONS': 'true'}, clear=True), mock.patch.object(
                gh_tokens,
                'run_gh',
                side_effect=RuntimeError(
                    'gh: To use GitHub CLI in a GitHub Actions workflow, set the GH_TOKEN environment variable.'
                ),
            ):
                config.clear_cache()
                with self.assertRaisesRegex(RuntimeError, 'Unable to fetch'):
                    config.branch_prefix(root)
            with mock.patch.object(gh_tokens, 'run_gh', side_effect=RuntimeError('HTTP 403 secret')):
                config.clear_cache()
                with self.assertRaisesRegex(RuntimeError, 'Unable to fetch') as caught:
                    config.branch_prefix(root)
                self.assertNotIn('secret', str(caught.exception))

    def test_explicit_repo_override_layers_over_org(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as org:
            root = Path(td)
            baseline = Path(org) / '.github/shipyard/config.toml'
            baseline.parent.mkdir(parents=True)
            baseline.write_text('[repo]\nbranch_prefix="org"\ntrusted_bots=["org-bot"]\n')
            canonical = root / '.github/shipyard/config.toml'
            canonical.parent.mkdir(parents=True)
            canonical.write_text('[repo]\ninherit_org=false\nbranch_prefix="canonical"\n')
            explicit = root / 'override.toml'
            explicit.write_text('[repo]\nbranch_prefix="explicit"\n')
            with mock.patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org, 'SHIPYARD_CONFIG': str(explicit)}, clear=True):
                config.clear_cache()
                cfg = config.load_repo_config(root)
                self.assertEqual(cfg['repo']['branch_prefix'], 'explicit')
                self.assertEqual(cfg['repo']['trusted_bots'], ['org-bot'])
                self.assertEqual(config.explicit_repo_config()['repo']['branch_prefix'], 'explicit')

    def test_trusted_models_explicit_opt_out(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as org:
            root = Path(td)
            baseline = Path(org) / '.github/shipyard/models.toml'
            baseline.parent.mkdir(parents=True)
            baseline.write_text('[[models]]\ntier="org"\nmodel="org"\n')
            explicit = root / 'override.toml'
            explicit.write_text('[repo]\ninherit_org=false\n')
            with mock.patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org, 'SHIPYARD_CONFIG': str(explicit)}, clear=True):
                with mock.patch.object(config, '_org_data', side_effect=AssertionError('org fetched')):
                    self.assertIsNone(config._org_models(root, 'HEAD'))

    def test_lane_org_404_retries_installation_token(self):
        import base64
        import json
        import gh_tokens
        payload = json.dumps({'content': base64.b64encode(b'[repo]\nbranch_prefix="org"\n').decode()})
        missing = mock.Mock(returncode=1, stderr='HTTP 404', stdout='')
        success = mock.Mock(returncode=0, stderr='', stdout=payload)
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {'REPO': 'o/r', 'GH_READ_TOKEN': 'read', 'GH_TOKEN': 'install'}, clear=True), mock.patch.object(gh_tokens, '_read_token_disabled', False), mock.patch.object(gh_tokens.subprocess, 'run', side_effect=[missing, success]) as run:
            config.clear_cache()
            self.assertEqual(config.branch_prefix(root), 'org')
            self.assertEqual(run.call_count, 2)
            self.assertEqual(run.call_args_list[0].kwargs['env']['GH_TOKEN'], 'read')
            self.assertNotIn('env', run.call_args_list[1].kwargs)

    def test_lane_org_retry_missing_and_failure(self):
        import gh_tokens
        missing = mock.Mock(returncode=1, stderr='HTTP 404', stdout='')
        forbidden = mock.Mock(returncode=1, stderr='HTTP 403 secret', stdout='')
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {'REPO': 'o/r', 'GH_READ_TOKEN': 'read', 'GH_TOKEN': 'install'}, clear=True), mock.patch.object(gh_tokens, '_read_token_disabled', False):
            with mock.patch.object(gh_tokens.subprocess, 'run', side_effect=[missing, missing]) as run:
                config.clear_cache()
                self.assertEqual(config.branch_prefix(root), 'shipyard')
                self.assertEqual(run.call_count, 2)
            with mock.patch.object(gh_tokens.subprocess, 'run', side_effect=[missing, forbidden]) as run:
                config.clear_cache()
                with self.assertRaisesRegex(RuntimeError, 'Unable to fetch') as caught:
                    config.branch_prefix(root)
                self.assertNotIn('secret', str(caught.exception))
                self.assertEqual(run.call_count, 2)


class OrgPassAssetsTest(unittest.TestCase):
    def test_lane_pass_assets_merge_override_disable_and_bundle(self):
        import base64
        with tempfile.TemporaryDirectory() as org, tempfile.TemporaryDirectory() as repo:
            orgroot, root = Path(org), Path(repo)
            conf = orgroot / '.github/shipyard/config.toml'
            conf.parent.mkdir(parents=True)
            conf.write_text('[passes.review]\nprompt="org:prompt.md"\nskills=["org:skills/check"]\nmax_rounds=4\n[passes.other]\nrole="cto"\n')
            (orgroot / 'prompt.md').write_text('trusted prompt')
            skill = orgroot / 'skills/check'
            (skill / 'references').mkdir(parents=True)
            (skill / 'SKILL.md').write_text('instructions')
            (skill / 'references/ref.txt').write_text('reference')
            cfgfile = root / '.github/shipyard/config.toml'
            cfgfile.parent.mkdir(parents=True)
            cfgfile.write_text('[passes.review]\nmax_rounds=2\n[passes.other]\nenabled=false\n')
            with mock.patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org}, clear=True):
                config.clear_cache()
                resolved = config.resolve_pass('review', root)
                self.assertEqual(resolved['prompt'], 'trusted prompt')
                self.assertEqual(resolved['max_rounds'], 2)
                self.assertEqual(resolved['skills'][0]['source'], 'org:skills/check')
                self.assertEqual({k: base64.b64decode(v) for k, v in resolved['skills'][0]['files'].items()},
                                 {'SKILL.md': b'instructions', 'references/ref.txt': b'reference'})
                self.assertNotIn('other', config.pass_labels(root))
                cfgfile.write_text('[passes.review]\nprompt="repo-prompt.md"\nskills=["repo-skill"]\n')
                config.clear_cache()
                override = config.resolve_pass('review', root)
                self.assertEqual(override['prompt'], 'repo-prompt.md')
                self.assertEqual(override['skills'], [{'source': 'repo-skill'}])
                self.assertEqual(override['max_rounds'], 4)
                cfgfile.write_text('[repo]\ninherit_org=false\n')
                config.clear_cache()
                self.assertIsNone(config.resolve_pass('review', root))
                config.clear_cache()

    def test_org_pass_path_guards_and_bundle_limits(self):
        with tempfile.TemporaryDirectory() as org, tempfile.TemporaryDirectory() as outside:
            root = Path(org)
            (root / 'bundle').mkdir()
            (root / 'bundle/a').write_bytes(b'a' * 40000)
            (root / 'bundle/b').write_bytes(b'b' * 30000)
            (root / 'link').symlink_to(outside, target_is_directory=True)
            with mock.patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org}, clear=True):
                for path in ('org:../secret', 'org:/secret', 'org:C:\\secret', 'org:a\\..\\secret', 'org:', 'org:link/file'):
                    with self.subTest(path=path), self.assertRaises(ValueError):
                        config.resolve_pass('x', cfg={'passes': {'x': {'skills': [path]}}})
                with self.assertRaisesRegex(ValueError, 'byte limit'):
                    config.resolve_pass('x', cfg={'passes': {'x': {'skills': ['org:bundle']}}})
                (root / 'bundle/b').unlink()
                (root / 'bundle/link').symlink_to(Path(outside), target_is_directory=True)
                with self.assertRaisesRegex(ValueError, 'symlink'):
                    config.resolve_pass('x', cfg={'passes': {'x': {'skills': ['org:bundle']}}})
                (root / 'bundle/link').unlink()
                (root / 'bundle/..\\escape').write_text('bad name')
                with self.assertRaises(ValueError):
                    config.resolve_pass('x', cfg={'passes': {'x': {'skills': ['org:bundle']}}})
                with self.assertRaises(ValueError):
                    config.pass_config('x', cfg={'passes': {'x': {'prompt': 'org:../secret'}}})
                with self.assertRaises(ValueError):
                    config.pass_config('x', cfg={'passes': {'x': {'enabled': 'false'}}})

    def test_remote_tree_main_blobs_and_symlink_rejection(self):
        import base64
        import json
        import gh_tokens
        sha = 'a' * 40
        entries = [{'path': 'pack', 'type': 'tree', 'mode': '040000'},
                   {'path': 'pack/SKILL.md', 'type': 'blob', 'mode': '100644', 'size': 2, 'sha': sha}]
        calls = []
        def run(args, **kwargs):
            calls.append(args[1])
            if '/git/trees/' in args[1]:
                return json.dumps({'tree': entries, 'truncated': False})
            return json.dumps({'encoding': 'base64', 'content': base64.b64encode(b'ok').decode()})
        with mock.patch.dict(os.environ, {'REPO': 'acme/project'}, clear=True), mock.patch.object(gh_tokens, 'run_gh', side_effect=run):
            result = config.resolve_pass('x', cfg={'passes': {'x': {'skills': ['org:pack']}}})
            self.assertEqual(base64.b64decode(result['skills'][0]['files']['SKILL.md']), b'ok')
            self.assertEqual(calls, ['repos/acme/.github/git/trees/main?recursive=1', f'repos/acme/.github/git/blobs/{sha}'])
            entries[1]['mode'] = '120000'
            with self.assertRaisesRegex(ValueError, 'invalid org asset'):
                config.resolve_pass('x', cfg={'passes': {'x': {'skills': ['org:pack']}}})
            entries[1]['mode'] = '100644'
            entries[1]['size'] = config.ORG_ASSET_MAX_BYTES + 1
            with self.assertRaisesRegex(ValueError, 'byte limit'):
                config.resolve_pass('x', cfg={'passes': {'x': {'skills': ['org:pack']}}})

    def test_remote_prompt_file_and_failure_are_safe(self):
        import json
        import gh_tokens
        sha = 'b' * 40
        def run(args, **kwargs):
            if '/git/trees/' in args[1]:
                return json.dumps({'tree': [{'path': 'prompt.md', 'type': 'blob', 'mode': '100644',
                                             'size': 4, 'sha': sha}]})
            return json.dumps({'encoding': 'base64', 'content': 'c2FmZQ=='})
        with mock.patch.dict(os.environ, {'REPO': 'acme/project'}, clear=True), mock.patch.object(gh_tokens, 'run_gh', side_effect=run):
            self.assertEqual(config.resolve_pass('x', cfg={'passes': {'x': {'prompt': 'org:prompt.md'}}})['prompt'], 'safe')
        with mock.patch.dict(os.environ, {'REPO': 'acme/project'}, clear=True), mock.patch.object(gh_tokens, 'run_gh', side_effect=RuntimeError('403 secret')):
            with self.assertRaisesRegex(RuntimeError, '^Unable to fetch organization asset$'):
                config.read_org_asset('org:prompt.md')
        with mock.patch.dict(os.environ, {'REPO': 'acme/project'}, clear=True), mock.patch.object(gh_tokens, 'run_gh', return_value=json.dumps({'tree': [], 'truncated': True})):
            with self.assertRaisesRegex(ValueError, 'truncated'):
                config.read_org_asset('org:prompt.md')
