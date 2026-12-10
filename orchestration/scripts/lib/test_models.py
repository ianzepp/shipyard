import unittest

from models import (
    ProviderConfig,
    build_provider_env,
    candidate_max_slots,
    configured_tiers,
    explain_candidates,
    flow_enabled,
    llm_enabled,
    materialize_legacy_view,
    model_alias,
    model_selector_map,
    parse_llm_env,
    parse_model_spec,
    resolve_candidates,
    resolve_model_selector,
    validate_models_config,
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
                       {'api_key_env': 'bad value'}, {'env_from': {'OUT': ''}}, {'enabled': 'false'},
                       {'api_key_file': ''}, {'context_window': 0}, {'max_tokens': True},
                       {'compat': 'nope'}, {'reasoning': 'yes'}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                ProviderConfig('p', **kwargs)

    def test_parse_model_spec_handles_free_balanced_and_reasoning(self):
        tbl = {'shipyard/default:balanced': {'extends': 'shipyard/default'}}
        self.assertEqual(parse_model_spec('openrouter/meta/muse-ember-1.1:free', tbl),
                         ('openrouter/meta/muse-ember-1.1:free', None))
        self.assertEqual(parse_model_spec('openrouter/meta/muse-ember-1.1:free:medium', tbl),
                         ('openrouter/meta/muse-ember-1.1:free', 'medium'))
        self.assertEqual(parse_model_spec('openai/gpt-6.1-sol:high', tbl),
                         ('openai/gpt-6.1-sol', 'high'))
        self.assertEqual(parse_model_spec('openai/gpt-6.1-sol:none', tbl),
                         ('openai/gpt-6.1-sol', ''))
        self.assertEqual(parse_model_spec('shipyard/default:balanced', tbl),
                         ('shipyard/default:balanced', None))

    def test_unified_presets_pools_overrides_and_gateway_disable(self):
        cfg = {
            'gateways': {
                'codex': {'enabled': True, 'slots': 20},
                'zai': {'enabled': True, 'slots': 5},
                'openrouter': {'enabled': True, 'slots': 5},
                'pepper': {'enabled': True, 'slots': 8},
            },
            'budgets': {'t0': 40, 't1': 30, 'pr-review': 25, 'default': 20},
            'limits': {'t0:codex/gpt-6.2-sol': 2},
            'aliases': {'sol': 'codex/gpt-6.2-sol', 'terra': 'codex/gpt-6.1-terra'},
            'models': {
                'openai/gpt-6.2-sol': ['codex/gpt-6.2-sol'],
                'openai/gpt-6.1-sol': ['codex/gpt-6.1-sol'],
                'openai/gpt-6.1-terra': ['codex/gpt-6.1-terra'],
                'shipyard/free-tier': ['openrouter/meta/muse-ember-1.1:free', 'pepper/qwen4-35b-a3b:low'],
                'shipyard/default': {
                    't0': ['openai/gpt-6.2-sol:medium', 'zai/glm-5.4:max'],
                    't1': ['openai/gpt-6.1-terra:medium', 'zai/glm-5.4:high'],
                    'pr-review': ['t1'],
                },
                'shipyard/default:balanced': {'extends': 'shipyard/default'},
                'shipyard/default:light': {
                    'extends': 'shipyard/default',
                    't1': ['openai/gpt-6.1-terra:low', 'zai/glm-5.4:high'],
                },
            },
            'extends': 'shipyard/default:balanced',
            'slots': {
                'pr-review': ['openai/gpt-6.1-sol:medium', 'shipyard/free-tier', 'shipyard/default'],
            },
        }
        # Repo preference -> free-tier -> shipyard/default's pr-review (which expands t1)
        cands, trace = explain_candidates(cfg, role='pr-review')
        self.assertEqual(
            [(c.provider, c.model, c.reasoning) for c in cands],
            [
                ('codex', 'gpt-6.1-sol', 'medium'),
                ('openrouter', 'meta/muse-ember-1.1:free', ''),
                ('pepper', 'qwen4-35b-a3b', 'low'),
                ('codex', 'gpt-6.1-terra', 'medium'),
                ('zai', 'glm-5.4', 'high'),
            ],
        )
        self.assertEqual(cands[0].budget_s, 1500)
        self.assertTrue(any('preset' in line for line in trace))
        self.assertEqual(configured_tiers(cfg), ['t0', 't1'])
        self.assertEqual(candidate_max_slots(cfg, 't0', 'codex', 'gpt-6.2-sol'), 2)
        self.assertEqual(resolve_candidates(cfg, model_name='sol')[0].model, 'gpt-6.2-sol')
        self.assertEqual(model_selector_map(cfg)['terra'], ('codex', 'gpt-6.1-terra'))

        # Light preset flows through pr-review = ["t1"]
        light_cfg = {**cfg, 'extends': 'shipyard/default:light', 'slots': {}}
        self.assertEqual(
            [(c.provider, c.model, c.reasoning) for c in resolve_candidates(light_cfg, role='pr-review')],
            [('codex', 'gpt-6.1-terra', 'low'), ('zai', 'glm-5.4', 'high')],
        )

        # Disabling codex skips codex models and advances cleanly
        no_codex = {**cfg, 'gateways': {**cfg['gateways'], 'codex': {'enabled': False, 'slots': 20}}}
        self.assertEqual(
            [(c.provider, c.model) for c in resolve_candidates(no_codex, role='pr-review')],
            [('openrouter', 'meta/muse-ember-1.1:free'), ('pepper', 'qwen4-35b-a3b'), ('zai', 'glm-5.4')],
        )

        # Hub glob override rewrites openai/* in-place without cycles and deduplicates
        with_override = {
            **cfg,
            'models': {
                **cfg['models'],
                'overrides': {'openai/*': 'openrouter/meta/muse-ember-1.1:free'},
            },
        }
        over_cands, over_trace = explain_candidates(with_override, role='pr-review')
        self.assertEqual(
            [(c.provider, c.model, c.reasoning) for c in over_cands],
            [
                ('openrouter', 'meta/muse-ember-1.1:free', 'medium'),
                ('openrouter', 'meta/muse-ember-1.1:free', ''),
                ('pepper', 'qwen4-35b-a3b', 'low'),
                ('zai', 'glm-5.4', 'high'),
            ],
        )
        self.assertTrue(any('override' in line for line in over_trace))

        # Role-level override replaces the entire role chain
        role_override = {
            **cfg,
            'models': {
                **cfg['models'],
                'overrides': {'role:pr-review': {'to': 'shipyard/free-tier'}},
            },
        }
        self.assertEqual(
            [(c.provider, c.model) for c in resolve_candidates(role_override, role='pr-review')],
            [('openrouter', 'meta/muse-ember-1.1:free'), ('pepper', 'qwen4-35b-a3b')],
        )

        # Materialized legacy view reflects overrides and limits
        view = materialize_legacy_view(with_override)
        self.assertEqual(view['models'][0]['tier'], 't0')
        self.assertEqual(view['models'][0]['provider'], 'openrouter')
        self.assertTrue(flow_enabled({'flows': {'pr_review': True}}, 'pr_review'))
        self.assertFalse(flow_enabled({'flows': {'pr_review': False}}, 'pr_review'))
        self.assertFalse(flow_enabled({'flows': {'llm_enabled': False, 'pr_review': True}}, 'pr_review'))

    def test_unified_cycle_detection(self):
        cyclic_preset = {
            'models': {
                'shipyard/a': {'extends': 'shipyard/b'},
                'shipyard/b': {'extends': 'shipyard/a'},
            },
            'extends': 'shipyard/a',
        }
        with self.assertRaisesRegex(ValueError, 'cyclic preset'):
            resolve_candidates(cyclic_preset, tier='t0')

        cyclic_alias = {
            'gateways': {'g': {'enabled': True}},
            'models': {
                'a/x': ['b/y'],
                'b/y': ['a/x'],
                'shipyard/default': {'t0': ['a/x']},
            },
        }
        with self.assertRaisesRegex(ValueError, 'cyclic model alias'):
            resolve_candidates(cyclic_alias, tier='t0')

    def test_cold_review_edge_cases(self):
        cfg = {
            'gateways': {
                'codex': {'enabled': False, 'slots': 20},
                'openrouter': {'enabled': True, 'slots': 5},
                'zai': {'enabled': True, 'slots': 5},
            },
            'aliases': {'sol': 'codex/gpt-6.2-sol'},
            'models': {
                'openai/gpt-6.1-sol': ['codex/gpt-6.1-sol'],
                'openai/gpt-6.1-sol:medium': ['codex/gpt-6.1-sol:medium'],
                'shipyard/default': {
                    't0': ['codex/gpt-6.2-sol:medium', 'zai/glm-5.4:max'],
                    't1': ['codex/gpt-6.1-terra:medium', 'zai/glm-5.4:high'],
                    'pr-review': ['t1'],
                    'fast-review': ['t1:low'],
                },
                'overrides': {
                    'tier:t1': ['openrouter/meta/muse-ember-1.1:free', 't1'],
                    'openai/gpt-6.1-sol': 'openrouter/meta/muse-ember-1.1:free',
                    'codex/*': 'zai/glm-5.4:high',
                },
            },
        }
        # 1. Prepending tier override on referenced slot (pr-review -> t1) does not cycle and applies tier:t1.
        self.assertEqual(
            [(c.provider, c.model) for c in resolve_candidates(cfg, role='pr-review')],
            [('openrouter', 'meta/muse-ember-1.1:free'), ('zai', 'glm-5.4')],
        )
        # 2. Caller reasoning suffix (`t1:low`) wins over inner default (`:medium`/`:high`).
        no_t1_over = {**cfg, 'models': {**cfg['models'], 'overrides': {}}}
        self.assertEqual(
            [(c.provider, c.model, c.reasoning) for c in resolve_candidates(no_t1_over, role='fast-review')],
            [('zai', 'glm-5.4', 'low')],
        )
        # 3. Verbatim `<alias>:<reasoning>` key cannot dodge exact override on `<alias>`.
        with_alias = {**cfg, 'slots': {'pr-review': ['openai/gpt-6.1-sol:medium']}}
        self.assertEqual(
            [(c.provider, c.model) for c in resolve_candidates(with_alias, role='pr-review')],
            [('openrouter', 'meta/muse-ember-1.1:free')],
        )
        # 4. Direct gateway/model selector still honors [models.overrides] and rejects empty model.
        self.assertEqual(resolve_model_selector(cfg, 'codex/gpt-6.1-sol')['provider'], 'zai')
        self.assertIsNone(resolve_model_selector(cfg, 'codex/'))
        # 5. include_disabled=True and model_selector_map still see disabled gateway aliases.
        self.assertIsNotNone(resolve_model_selector(no_t1_over, 'sol', include_disabled=True))
        self.assertEqual(model_selector_map(no_t1_over)['sol'], ('codex', 'gpt-6.2-sol'))

    def test_zero_slots_disables_gateway_monotonically(self):
        cfg = {
            'gateways': {
                'codex': {'slots': 0},
                'zai': {'slots': 4},
            },
            'limits': {'t0:codex/gpt-6.2-sol': 2},
            'models': {
                'shipyard/default': {
                    't0': ['codex/gpt-6.2-sol:medium', 'zai/glm-5.4:max'],
                    'pr-review': ['t0'],
                },
            },
        }
        validate_models_config(cfg)
        self.assertEqual([(c.provider, c.model) for c in resolve_candidates(cfg, tier='t0')], [('zai', 'glm-5.4')])
        self.assertEqual([(c.provider, c.model) for c in resolve_candidates(cfg, role='pr-review')], [('zai', 'glm-5.4')])
        self.assertEqual(candidate_max_slots(cfg, 't0', 'codex', 'gpt-6.2-sol'), 0)

        view = materialize_legacy_view(cfg)
        self.assertFalse(view['providers']['codex']['enabled'])
        self.assertEqual(view['providers']['codex']['slots'], 0)
        self.assertEqual([(r['provider'], r['model']) for r in view['models']], [('zai', 'glm-5.4')])

        # Explicit enabled=True cannot override slots=0, and [providers] slots=0 stays 0 under [gateways].
        contradictory = {
            **cfg,
            'providers': {'codex': {'slots': 0}},
            'gateways': {'codex': {'enabled': True, 'slots': 10}, 'zai': {'slots': 4}},
        }
        self.assertEqual([(c.provider, c.model) for c in resolve_candidates(contradictory, tier='t0')], [('zai', 'glm-5.4')])
        self.assertFalse(materialize_legacy_view(contradictory)['providers']['codex']['enabled'])
        self.assertEqual(materialize_legacy_view(contradictory)['providers']['codex']['slots'], 0)

        # Negative and boolean slots are still rejected.
        for bad in (-1, False):
            bad_cfg = {**cfg, 'gateways': {'codex': {'slots': bad}}}
            with self.assertRaisesRegex(ValueError, 'non-negative integer'):
                validate_models_config(bad_cfg)

    def test_implement_round_role_and_run_driver_role_resolution(self):
        from models import configured_roles, implement_round_role
        import importlib.machinery
        import importlib.util

        cfg = {
            'gateways': {
                'zai': {'enabled': True, 'slots': 4, 'base_url': 'http://h/zai/v1', 'api_key_env': 'K'},
                'gemini': {'enabled': True, 'slots': 15, 'base_url': 'http://h/gemini/v1', 'api_key_env': 'K'},
            },
            'budgets': {
                'implement-r1': 30,
                'implement-r1-heavy': 35,
                'implement-r2': 20,
                'implement-r3': 25,
            },
            'models': {
                'shipyard/default': {
                    't0': ['gemini/gemini-4-hydrogen:high', 'zai/glm-5.4:medium'],
                    't1': ['gemini/gemini-4-hydrogen:medium'],
                    't2': ['gemini/gemini-4-hydrogen:low'],
                    'implement-r1': ['zai/glm-5.4:low'],
                    'implement-r1-heavy': ['zai/glm-5.4:medium'],
                    'implement-r2': ['gemini/gemini-4-hydrogen:low'],
                    'implement-r3': ['gemini/gemini-4-hydrogen:medium'],
                },
            },
        }
        validate_models_config(cfg)
        self.assertIn('implement-r1', configured_roles(cfg))
        self.assertEqual(implement_round_role(cfg, 't2', round_num=1, mode='implement'), 'implement-r1')
        self.assertEqual(implement_round_role(cfg, 't3', round_num=1, mode='part'), 'implement-r1')
        self.assertEqual(implement_round_role(cfg, 't1', round_num=1, mode='implement'), 'implement-r1-heavy')
        self.assertEqual(implement_round_role(cfg, 't0', round_num=1, mode='implement'), 'implement-r1-heavy')
        self.assertEqual(implement_round_role(cfg, 't2', round_num=2, mode='fix'), 'implement-r2')
        self.assertEqual(implement_round_role(cfg, 't1', round_num=1, mode='merge'), 'implement-r2')
        self.assertEqual(implement_round_role(cfg, 't2', round_num=3, mode='fix'), 'implement-r3')

        # Legacy/materialized view resolves identically.
        view = materialize_legacy_view(cfg, include_disabled=True)
        self.assertEqual(implement_round_role(view, 't2', round_num=1), 'implement-r1')
        self.assertEqual(implement_round_role(view, 't1', round_num=1), 'implement-r1-heavy')
        self.assertEqual(implement_round_role(view, 't2', round_num=2, mode='fix'), 'implement-r2')
        self.assertEqual(implement_round_role(view, 't2', round_num=3, mode='fix'), 'implement-r3')

        # Without implement-r* roles configured, returns None (backwards-compatible).
        plain_cfg = {
            'gateways': cfg['gateways'],
            'models': {'shipyard/default': {'t2': ['gemini/gemini-4-hydrogen:low'], 'triage': ['t2']}},
        }
        self.assertIsNone(implement_round_role(plain_cfg, 't2', round_num=1))
        self.assertIsNone(implement_round_role(plain_cfg, 't2', round_num=2, mode='fix'))

        # Empty [slots] override must not be treated as a configured role.
        empty_slot_cfg = {**plain_cfg, 'slots': {'implement-r1': []}}
        self.assertIsNone(implement_round_role(empty_slot_cfg, 't2', round_num=1))

        # Concrete selector resolves role-only models (e.g. glm-5.4 on :light preset where t0 has no GLM).
        light_cfg = {
            'gateways': cfg['gateways'],
            'models': {
                'shipyard/default': {
                    't0': ['gemini/gemini-4-hydrogen:high'],
                    'implement-r1': ['zai/glm-5.4:low'],
                },
            },
        }
        from models import resolve_model_selector, model_selector_map
        self.assertIsNotNone(resolve_model_selector(light_cfg, 'glm-5.4'))
        self.assertEqual(model_selector_map(light_cfg).get('glm-5.4'), ('zai', 'glm-5.4'))

        # Standalone repo overlay (`extends` without `[models]` presets) materializes without crashing.
        standalone = {'extends': 'shipyard/default:balanced', 'flows': {'status_pick': True}}
        self.assertEqual(materialize_legacy_view(standalone, include_disabled=True), {'providers': {}, 'models': [], 'roles': [], 'flows': {'status_pick': True}})

    def test_label_aligned_role_and_round_keys(self):
        from models import has_enabled_role, implement_round_role

        cfg = {
            'gateways': {
                'zai': {'enabled': True, 'slots': 4, 'base_url': 'http://h/zai/v1', 'api_key_env': 'K'},
                'gemini': {'enabled': True, 'slots': 15, 'base_url': 'http://h/gemini/v1', 'api_key_env': 'K'},
            },
            'budgets': {
                'round:1': 30,
                'round:1:heavy': 35,
                'round:2': 20,
                'round:3': 25,
                'status:triage': 25,
                'needs:cto': 20,
            },
            'models': {
                'shipyard/default': {
                    'round:1': ['zai/glm-5.4:low'],
                    'round:1:heavy': ['zai/glm-5.4:medium'],
                    'round:2': ['gemini/gemini-4-hydrogen:low'],
                    'round:3': ['gemini/gemini-4-hydrogen:medium'],
                    'status:triage': ['gemini/gemini-4-hydrogen:low'],
                    'status:plan': ['gemini/gemini-4-hydrogen:low'],
                    'status:reject': ['gemini/gemini-4-hydrogen:medium'],
                    'needs:cto': ['gemini/gemini-4-hydrogen:medium', 'zai/glm-5.4:medium'],
                    'needs:ceo': ['gemini/gemini-4-hydrogen:medium', 'zai/glm-5.4:medium'],
                    'needs:corpus': ['gemini/gemini-4-hydrogen:low'],
                },
            },
        }
        validate_models_config(cfg)
        self.assertEqual(implement_round_role(cfg, 't2', round_num=1), 'round:1')
        self.assertEqual(implement_round_role(cfg, 't1', round_num=1), 'round:1:heavy')
        self.assertEqual(implement_round_role(cfg, 't2', round_num=2, mode='fix'), 'round:2')
        self.assertEqual(implement_round_role(cfg, 't2', round_num=1, mode='merge'), 'round:2')
        self.assertEqual(implement_round_role(cfg, 't2', round_num=3, mode='fix'), 'round:3')

        # Both label-aligned and legacy short role names resolve identically.
        for short_name, label_name in (
            ('triage', 'status:triage'),
            ('plan', 'status:plan'),
            ('reject', 'status:reject'),
            ('cto', 'needs:cto'),
            ('ceo', 'needs:ceo'),
            ('corpus', 'needs:corpus'),
        ):
            self.assertTrue(has_enabled_role(cfg, short_name))
            self.assertTrue(has_enabled_role(cfg, label_name))
            self.assertEqual(
                [(c.provider, c.model, c.reasoning, c.budget_s) for c in resolve_candidates(cfg, role=short_name)],
                [(c.provider, c.model, c.reasoning, c.budget_s) for c in resolve_candidates(cfg, role=label_name)],
            )

        # run-driver resolves round:* keys cleanly.
        import importlib.machinery, importlib.util
        from pathlib import Path as _Path
        from unittest import mock as _mock
        rd_path = _Path(__file__).resolve().parents[1] / 'agent' / 'run-driver'
        loader = importlib.machinery.SourceFileLoader('run_driver_label_mod', str(rd_path))
        spec = importlib.util.spec_from_loader('run_driver_label_mod', loader)
        rd = importlib.util.module_from_spec(spec)
        loader.exec_module(rd)
        with _mock.patch.object(rd.drivers, 'load_config', return_value=cfg):
            c1, _ = rd.resolve('round:1')
            c2, _ = rd.resolve('round:2')
            c3, _ = rd.resolve('round:3')
        self.assertEqual([(c.provider, c.model, c.reasoning, c.budget_s) for c in c1], [('zai', 'glm-5.4', 'low', 1800)])
        self.assertEqual([(c.provider, c.model, c.reasoning, c.budget_s) for c in c2], [('gemini', 'gemini-4-hydrogen', 'low', 1200)])
        self.assertEqual([(c.provider, c.model, c.reasoning, c.budget_s) for c in c3], [('gemini', 'gemini-4-hydrogen', 'medium', 1500)])

        # Preset-referenced slot (e.g. repo overlay `status:triage = ["shipyard/default"]`) resolves identically via short and label names.
        preset_ref_cfg = {
            **cfg,
            'slots': {'status:triage': ['shipyard/default']},
        }
        self.assertEqual(
            [(c.provider, c.model, c.reasoning) for c in resolve_candidates(preset_ref_cfg, role='triage')],
            [(c.provider, c.model, c.reasoning) for c in resolve_candidates(preset_ref_cfg, role='status:triage')],
        )
        self.assertEqual(
            [(c.provider, c.model, c.reasoning) for c in resolve_candidates(preset_ref_cfg, role='triage')],
            [('gemini', 'gemini-4-hydrogen', 'low')],
        )

        # run-driver resolves implement-r* role names directly via role= lookup.
        from pathlib import Path as _Path
        from unittest import mock as _mock
        rd_path = _Path(__file__).resolve().parents[1] / 'agent' / 'run-driver'
        loader = importlib.machinery.SourceFileLoader('run_driver_mod', str(rd_path))
        spec = importlib.util.spec_from_loader('run_driver_mod', loader)
        rd = importlib.util.module_from_spec(spec)
        loader.exec_module(rd)
        with _mock.patch.object(rd.drivers, 'load_config', return_value=cfg):
            r1_cands, _ = rd.resolve('implement-r1')
            r1h_cands, _ = rd.resolve('implement-r1-heavy')
            r2_cands, _ = rd.resolve('implement-r2')
            r3_cands, _ = rd.resolve('implement-r3')
        self.assertEqual([(c.provider, c.model, c.reasoning, c.budget_s) for c in r1_cands], [('zai', 'glm-5.4', 'low', 1800)])
        self.assertEqual([(c.provider, c.model, c.reasoning, c.budget_s) for c in r1h_cands], [('zai', 'glm-5.4', 'medium', 2100)])
        self.assertEqual([(c.provider, c.model, c.reasoning, c.budget_s) for c in r2_cands], [('gemini', 'gemini-4-hydrogen', 'low', 1200)])
        self.assertEqual([(c.provider, c.model, c.reasoning, c.budget_s) for c in r3_cands], [('gemini', 'gemini-4-hydrogen', 'medium', 1500)])


if __name__ == "__main__":
    unittest.main()
