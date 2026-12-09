import unittest

from models import (
    ProviderConfig,
    build_provider_env,
    configured_tiers,
    llm_enabled,
    model_alias,
    model_selector_map,
    parse_llm_env,
    resolve_candidates,
    resolve_model_selector,
)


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
               'models': [{'tier': 't1', 'provider': 'p', 'model': 'a', 'order': 2, 'alias': 'alpha'},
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
        self.assertEqual(model_alias(cfg['models'][0]), 'alpha')
        self.assertEqual(model_alias(cfg['models'][1]), 'b')
        self.assertEqual(resolve_candidates(cfg, model_name='alpha')[0].model, 'a')
        self.assertEqual(resolve_candidates(cfg, model_name='p/a')[0].model, 'a')
        self.assertEqual(resolve_candidates(cfg, legacy_name='b')[0].budget_s, 240)
        self.assertEqual(model_selector_map(cfg)['alpha'], ('p', 'a'))
        self.assertEqual(model_selector_map(cfg)['p/b'], ('p', 'b'))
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

    def test_config_driven_selectors_and_role_order(self):
        cfg = {'models': [{'tier': 't2', 'provider': 'prov-a', 'model': 'custom-v9',
                           'alias': 'fast-lane', 'route': 'custom-route', 'reasoning': 'low', 'budget_min': 9},
                          {'tier': 't2', 'provider': 'x', 'model': 'ignored'}],
               'roles': [{'name': 'r', 'provider': 'x', 'model': 'disabled', 'enabled': False},
                         {'name': 'r', 'provider': 'x', 'model': 'last', 'order': 2},
                         {'name': 'r', 'provider': 'x', 'model': 'first', 'order': 1}]}
        c = resolve_candidates(cfg, model_name='fast-lane')[0]
        self.assertEqual((c.provider, c.route, c.model, c.reasoning, c.budget_s),
                         ('prov-a', 'custom-route', 'custom-v9', 'low', 540))
        self.assertEqual(resolve_candidates(cfg, model_name='custom-v9')[0].route, 'custom-route')
        self.assertEqual([c.model for c in resolve_candidates(cfg, role='r')], ['first', 'last'])
        with self.assertRaisesRegex(ValueError, 'no enabled role'):
            resolve_candidates(cfg, role='missing')
        with self.assertRaisesRegex(ValueError, 'no enabled model'):
            resolve_candidates(cfg, tier='t0')
        with self.assertRaisesRegex(ValueError, 'unknown or disabled model selector'):
            resolve_candidates(cfg, model_name='missing')

    def test_selector_matches_enabled_rows_across_tiers_in_order(self):
        cfg = {'models': [
            {'tier': 't1', 'provider': 'p', 'model': 'shared-m',
             'alias': 'sh', 'route': 'disabled', 'order': 0, 'enabled': False},
            {'tier': 't2', 'provider': 'p', 'model': 'shared-m',
             'alias': 'sh', 'route': 'later', 'order': 3},
            {'tier': 't3', 'provider': 'p', 'model': 'shared-m',
             'alias': 'sh', 'route': 'chosen', 'order': 1},
        ]}
        self.assertEqual(resolve_candidates(cfg, model_name='sh')[0].route, 'chosen')
        self.assertEqual(resolve_candidates(cfg, model_name='shared-m')[0].route, 'chosen')
        cfg['models'][1]['enabled'] = cfg['models'][2]['enabled'] = False
        self.assertIsNone(resolve_model_selector(cfg, 'sh'))
        self.assertIsNotNone(resolve_model_selector(cfg, 'sh', include_disabled=True))
        with self.assertRaisesRegex(ValueError, 'unknown or disabled model selector'):
            resolve_candidates(cfg, model_name='sh')

    def test_duplicate_model_across_providers_qualifies_alias_and_honors_provider_disable(self):
        cfg = {
            'providers': {'p1': {'enabled': False}, 'p2': {'enabled': True}},
            'models': [
                {'tier': 't1', 'provider': 'p1', 'model': 'shared', 'order': 1},
                {'tier': 't1', 'provider': 'p2', 'model': 'shared', 'order': 2},
            ],
        }
        self.assertEqual(model_alias(cfg['models'][0], cfg), 'p1/shared')
        self.assertEqual(model_alias(cfg['models'][1], cfg), 'p2/shared')
        # Provider p1 is disabled so bare 'shared' resolves to p2, and p1/shared is rejected.
        self.assertEqual(resolve_candidates(cfg, model_name='shared')[0].provider, 'p2')
        self.assertEqual(model_selector_map(cfg)['shared'], ('p2', 'shared'))
        self.assertIsNone(resolve_model_selector(cfg, 'p1/shared'))
        # Tier and role resolution also skip disabled providers.
        self.assertEqual([c.provider for c in resolve_candidates(cfg, tier='t1')], ['p2'])
        cfg['roles'] = [
            {'name': 'tier-role', 'tier': 't1', 'order': 1},
            {'name': 'direct-role', 'provider': 'p1', 'model': 'm1', 'order': 1},
            {'name': 'direct-role', 'provider': 'p2', 'model': 'm2', 'order': 2},
            {'name': 'only-disabled', 'provider': 'p1', 'model': 'm1', 'order': 1},
        ]
        self.assertEqual([c.provider for c in resolve_candidates(cfg, role='tier-role')], ['p2'])
        self.assertEqual([(c.provider, c.model) for c in resolve_candidates(cfg, role='direct-role')], [('p2', 'm2')])
        with self.assertRaisesRegex(ValueError, 'no enabled role'):
            resolve_candidates(cfg, role='only-disabled')
        cfg['providers']['p2']['enabled'] = False
        with self.assertRaisesRegex(ValueError, 'no enabled model for tier'):
            resolve_candidates(cfg, tier='t1')
        with self.assertRaisesRegex(ValueError, 'no enabled model for tier'):
            resolve_candidates(cfg, role='tier-role')

    def test_role_falls_back_past_tier_when_all_tier_providers_disabled(self):
        cfg = {
            'providers': {'p1': {'enabled': False}, 'p2': {'enabled': True}},
            'models': [{'tier': 't1', 'provider': 'p1', 'model': 'm1', 'order': 1}],
            'roles': [
                {'name': 'review', 'tier': 't1', 'order': 1},
                {'name': 'review', 'provider': 'p2', 'model': 'backup', 'order': 2},
            ],
        }
        self.assertEqual([(c.provider, c.model) for c in resolve_candidates(cfg, role='review')], [('p2', 'backup')])

    def test_llm_enabled_master_kill_switch(self):
        cfg = {
            'flows': {'llm_enabled': False},
            'models': [{'tier': 't1', 'provider': 'p', 'model': 'm', 'order': 1}],
            'roles': [{'name': 'review', 'tier': 't1', 'order': 1}],
        }
        self.assertFalse(llm_enabled(cfg))
        for kw in ({'tier': 't1'}, {'role': 'review'}, {'model_name': 'm'}):
            with self.subTest(kw=kw), self.assertRaisesRegex(ValueError, 'LLM execution disabled'):
                resolve_candidates(cfg, **kw)
        self.assertTrue(llm_enabled({}))
        self.assertTrue(llm_enabled({'flows': {'llm_enabled': True}}))
        for bad in ({'flows': 'nope'}, {'flows': {'llm_enabled': 'false'}}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                llm_enabled(bad)

    def test_provider_schema(self):
        cfg = ProviderConfig('p', driver='command', command=['tool', '--arg'], usage_limit=['429'], extra_args=['-x'])
        self.assertEqual(cfg.command[0], 'tool')
        self.assertTrue(cfg.enabled)
        self.assertFalse(ProviderConfig('p', enabled=False).enabled)
        for kwargs in ({'command': 'oops'}, {'usage_limit': ['ok', 1]}, {'extra_args': 5},
                       {'api_key_env': 'bad value'}, {'env_from': {'OUT': ''}}, {'enabled': 'false'}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                ProviderConfig('p', **kwargs)


if __name__ == "__main__":
    unittest.main()
