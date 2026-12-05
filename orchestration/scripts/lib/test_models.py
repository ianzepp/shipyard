import unittest

from models import ProviderConfig, build_provider_env, configured_tiers, legacy_model, legacy_tier, parse_llm_env, resolve_candidates


class ModelsTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_llm_env('{"A":"secret","B":"x"}'), {'A': 'secret', 'B': 'x'})
        self.assertEqual(parse_llm_env('# hi\nA="quoted"\nB=\'two words\'\nC=a=b\n'),
                         {'A': 'quoted', 'B': 'two words', 'C': 'a=b'})
        with self.assertRaisesRegex(ValueError, 'invalid SHIPYARD_LLM_ENV'):
            parse_llm_env('secret-value')
        with self.assertRaises(ValueError):
            parse_llm_env('{"A":1}')

    def test_environment(self):
        cfg = ProviderConfig('p', api_key_env='KEY', base_url_env='URL', env={'STATIC': 'ok'}, env_from={'TARGET': 'SOURCE'})
        base = {'KEY': 'ambient', 'URL': 'https://example.test', 'SOURCE': 'ambient-source',
                'SHIPYARD_LLM_ENV': '{"KEY":"override","SOURCE":"mapped"}',
                'GH_TOKEN': 'secret', 'GITHUB_TOKEN': 'secret', 'GH_READ_TOKEN': 'secret',
                'APP_TOKEN': 'secret', 'GH_ENTERPRISE_TOKEN': 'secret', 'GITHUB_ENTERPRISE_TOKEN': 'secret',
                'DISPATCH_TOKEN': 'secret', 'MODELS_TOML_TOKEN': 'secret', 'GIT_CONFIG_COUNT': '1',
                'GIT_CONFIG_KEY_0': 'secret', 'GIT_CONFIG_VALUE_0': 'secret'}
        result = build_provider_env(cfg, base)
        self.assertEqual(result['KEY'], 'override')
        self.assertEqual(result['TARGET'], 'mapped')
        self.assertEqual(result['STATIC'], 'ok')
        self.assertNotIn('secret', result.values())
        self.assertNotIn('SHIPYARD_LLM_ENV', result)
        with self.assertRaisesRegex(ValueError, 'missing provider environment variable URL') as error:
            build_provider_env(cfg, {'KEY': 'secret', 'SOURCE': 'secret'})
        self.assertNotIn('secret', str(error.exception))

    def test_candidates(self):
        cfg = {'providers': {'p': {'driver': 'codex'}},
               'models': [{'tier': 't1', 'provider': 'p', 'model': 'a', 'order': 2},
                          {'tier': 't1', 'provider': 'p', 'model': 'b', 'order': 1, 'budget_min': 4}],
               'roles': [{'name': 'review', 'tier': 't1', 'budget_min': 3},
                         {'name': 'plan', 'provider': 'p', 'route': 'custom', 'model': 'c'}]}
        candidates = resolve_candidates(cfg, tier='t1')
        self.assertEqual([c.model for c in candidates], ['b', 'a'])
        self.assertEqual(candidates[0].driver, 'codex')
        self.assertEqual(candidates[0].budget_s, 240)
        self.assertEqual([c.budget_s for c in resolve_candidates(cfg, role='review')], [180, 180])
        self.assertEqual(resolve_candidates(cfg, role='plan')[0].route, 'custom')
        self.assertEqual(configured_tiers(cfg), ['t1'])
        self.assertEqual(legacy_model('luna-go'), ('opencode-go', 'gpt-6-luna'))
        self.assertEqual(legacy_tier('luna-go'), 't2')
        self.assertEqual(resolve_candidates({}, legacy_name='luna-go')[0].route, 'opencode-go-luna')
        with self.assertRaisesRegex(ValueError, 'invalid driver'):
            resolve_candidates({'providers': {'p': {'driver': 'wrong'}}}, tier='t1')
        with self.assertRaisesRegex(ValueError, 'requires command'):
            ProviderConfig('p', driver='command')
        with self.assertRaises(ValueError):
            ProviderConfig('p', env_from={'A': 1})

    def test_missing_references_and_reserved_outputs(self):
        for cfg, missing in [(ProviderConfig('p', api_key_env='KEY'), 'KEY'),
                             (ProviderConfig('p', base_url_env='URL'), 'URL'),
                             (ProviderConfig('p', env_from={'OUT': 'SOURCE'}), 'SOURCE')]:
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, f'variable {missing}$'):
                build_provider_env(cfg, {'OTHER': 'private-value'})
        cfg = ProviderConfig('p', env={'GH_TOKEN': 'bad'}, env_from={'GIT_CONFIG_KEY_0': 'SOURCE'})
        result = build_provider_env(cfg, {'SOURCE': 'private'})
        self.assertNotIn('GH_TOKEN', result)
        self.assertNotIn('GIT_CONFIG_KEY_0', result)

    def test_legacy_overrides_and_role_order(self):
        cfg = {'models': [{'tier': 't2', 'provider': 'opencode-go', 'model': 'gpt-6-luna',
                           'route': '', 'reasoning': 'low', 'budget_min': 9},
                          {'tier': 't2', 'provider': 'x', 'model': 'ignored'}],
               'roles': [{'name': 'r', 'provider': 'x', 'model': 'disabled', 'enabled': False},
                         {'name': 'r', 'provider': 'x', 'model': 'last', 'order': 2},
                         {'name': 'r', 'provider': 'x', 'model': 'first', 'order': 1}]}
        c = resolve_candidates(cfg, legacy_name='luna-go')[0]
        self.assertEqual((c.route, c.reasoning, c.budget_s), ('opencode-go-luna', 'low', 540))
        self.assertEqual([c.model for c in resolve_candidates(cfg, role='r')], ['first', 'last'])
        with self.assertRaisesRegex(ValueError, 'no enabled role'):
            resolve_candidates(cfg, role='missing')
        with self.assertRaisesRegex(ValueError, 'no enabled model'):
            resolve_candidates(cfg, tier='t0')
        with self.assertRaisesRegex(ValueError, 'unknown legacy lane'):
            resolve_candidates(cfg, legacy_name='missing')

    def test_legacy_model_matches_enabled_rows_across_tiers_in_order(self):
        cfg = {'models': [
            {'tier': 't1', 'provider': 'codex', 'model': 'gpt-6.1-terra',
             'route': 'disabled', 'order': 0, 'enabled': False},
            {'tier': 't2', 'provider': 'codex', 'model': 'gpt-6.1-terra',
             'route': 'later', 'order': 3},
            {'tier': 't3', 'provider': 'codex', 'model': 'gpt-6.1-terra',
             'route': 'chosen', 'order': 1},
        ]}
        self.assertEqual(resolve_candidates(cfg, legacy_name='terra')[0].route, 'chosen')
        cfg['models'][1]['enabled'] = cfg['models'][2]['enabled'] = False
        self.assertEqual(resolve_candidates(cfg, legacy_name='terra')[0].route, 'codex')

    def test_provider_schema(self):
        cfg = ProviderConfig('p', driver='command', command=['tool', '--arg'], usage_limit=['429'], extra_args=['-x'])
        self.assertEqual(cfg.command[0], 'tool')
        for kwargs in ({'command': 'oops'}, {'usage_limit': ['ok', 1]}, {'extra_args': 5},
                       {'api_key_env': 'bad value'}, {'env_from': {'OUT': ''}}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                ProviderConfig('p', **kwargs)


if __name__ == "__main__":
    unittest.main()
