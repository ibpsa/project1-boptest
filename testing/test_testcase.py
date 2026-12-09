# -*- coding: utf-8 -*-
"""
This module implements unit tests testcase.py.

"""

import os
import unittest
import numpy as np
import pandas as pd
import testcase
import utilities

testing_root_dir = os.path.join(utilities.get_root_path(), 'testing')

reference_result_directory = 'testcase'

class Advance(unittest.TestCase, utilities.partialChecks):
    '''Unit tests for the testcase.TestCase.advance API.

    '''

    def test_check_input_for_zero(self):
        '''Test that an overwrite value of 0 given in float is used.

        '''

        self.testcase.set_step(60)
        # Advance first wih fan speed of 0.5, then with fan speed of 0.0.
        u = {'fcu_oveFan_u': 0.5,
             'fcu_oveFan_activate':1}
        status, message, payload = self.testcase.advance(u)
        u = {'fcu_oveFan_u': 0.0,
             'fcu_oveFan_activate':1}
        status, message, payload = self.testcase.advance(u)
        # Get results
        status, message, payload = self.testcase.get_results(['fcu_reaPFan_y', 'fcu_oveFan_u'],
                                                             0,
                                                             payload['time'])
        # Test results
        df = pd.DataFrame(payload).set_index('time')
        ref_filepath = os.path.join(testing_root_dir, 'references', reference_result_directory, 'check_input_for_zero.csv')
        self.compare_ref_timeseries_df(df, ref_filepath)

    def setUp(self):
        '''Set up for unit tests.  Uses bestest_air.

        '''

        os.chdir(os.path.join(testing_root_dir))
        os.chdir('..')
        from testcase import TestCase
        self.testcase = TestCase(fmupath='testcases/bestest_air/models/wrapped.fmu')

class ForecastUncertainty(unittest.TestCase):
    '''Unit tests for forecast uncertainty scenarios of the testcase.TestCase API.

    '''

    def setUp(self):
        '''Set up for unit tests.  Uses bestest_air, running an uncertain test and a second test without uncertainty for the truth.

        '''

        os.chdir(os.path.join(testing_root_dir))
        os.chdir('..')
        from testcase import TestCase
        self.points = ['TDryBul', 'HGloHor', 'HDirNor', 'HDifHor', 'solZen']
        self.start_time = 334*24*3600.
        self.testcase = TestCase(fmupath='testcases/bestest_air/models/wrapped.fmu')
        self.set_scenario(self.testcase, 'high', 'high', 7)
        self.initialize(self.testcase)
        self.truth = TestCase(fmupath='testcases/bestest_air/models/wrapped.fmu')
        self.set_scenario(self.truth, None, None, None)
        self.initialize(self.truth)

    def set_scenario(self, testcase, temperature, solar, seed):
        '''Set scenario and return the status.'''

        status, _, _ = testcase.set_scenario({'electricity_price': 'constant',
                                              'time_period': None,
                                              'temperature_uncertainty': temperature,
                                              'solar_uncertainty': solar,
                                              'seed': seed})
        return status

    def initialize(self, testcase):
        '''Initialize a test 9 hours into the day and return the forecast.'''

        testcase.set_step(3600)
        testcase.initialize(self.start_time, 24*3600.)
        for _ in range(9):
            testcase.advance({})

    def get_forecast(self, testcase, horizon=24*3600):
        '''Get the forecast of the test points.'''

        status, _, payload = testcase.get_forecast(self.points, horizon, 3600)
        self.assertEqual(status, 200)
        return payload

    @staticmethod
    def rmse(a, b):
        return float(np.sqrt(np.mean((np.array(a) - np.array(b))**2)))

    def test_solar_components_consistent(self):
        '''Test that the solar components rebuild the served global irradiance and no better than it.

        '''

        noisy = self.get_forecast(self.testcase)
        true = self.get_forecast(self.truth)
        rebuilt = np.array(noisy['HDirNor'])*np.cos(noisy['solZen']) + np.array(noisy['HDifHor'])
        # Rebuilt value equals the served noisy value
        self.assertLess(np.max(np.abs(rebuilt - np.array(noisy['HGloHor']))), 1e-6)
        # Rebuilt value is no closer to the truth than the served value
        self.assertGreater(self.rmse(noisy['HGloHor'], true['HGloHor']), 10.)
        self.assertGreaterEqual(self.rmse(rebuilt, true['HGloHor']), self.rmse(noisy['HGloHor'], true['HGloHor']) - 1e-6)
        # Components are not negative and are zero at night
        self.assertGreaterEqual(min(noisy['HDirNor']), 0.)
        self.assertGreaterEqual(min(noisy['HDifHor']), 0.)
        night = np.array(true['HGloHor']) == 0
        self.assertTrue(night.any())
        self.assertEqual(np.max(np.array(noisy['HDirNor'])[night]), 0.)
        self.assertEqual(np.max(np.array(noisy['HDifHor'])[night]), 0.)

    def test_solar_components_exact_without_uncertainty(self):
        '''Test that the solar components are not changed without solar uncertainty.

        '''

        true = self.get_forecast(self.truth)
        rebuilt = np.array(true['HDirNor'])*np.cos(true['solZen']) + np.array(true['HDifHor'])
        self.assertLess(self.rmse(rebuilt, true['HGloHor']), 1.)

    def test_settings_open_until_the_test_starts(self):
        '''Test that seed and levels may be set after initialize until the first forecast or advance,
        as test_forecast_uncertainty.py does (initialize, step, then scenario).

        '''

        from testcase import TestCase
        # setUp advanced the test, so it has started, and a later initialize keeps it fixed
        self.assertEqual(self.set_scenario(self.testcase, 'low', 'low', 5), 400)
        self.testcase.initialize(self.start_time + 9*3600., 3600.)
        self.assertEqual(self.set_scenario(self.testcase, 'high', 'high', 8), 400)
        # A test case that has not started takes settings after initialize, until a forecast
        fresh = TestCase(fmupath='testcases/bestest_air/models/wrapped.fmu')
        fresh.set_step(3600)
        fresh.initialize(self.start_time, 24*3600.)
        self.assertEqual(self.set_scenario(fresh, 'low', 'low', 5), 200)
        self.assertEqual(self.set_scenario(fresh, 'high', 'high', 7), 200)
        self.get_forecast(fresh)
        self.assertEqual(self.set_scenario(fresh, 'low', 'low', 5), 400)
        # or until the simulation advances
        fresh = TestCase(fmupath='testcases/bestest_air/models/wrapped.fmu')
        fresh.set_step(3600)
        fresh.initialize(self.start_time, 24*3600.)
        self.assertEqual(self.set_scenario(fresh, 'high', 'high', 8), 200)
        fresh.advance({})
        self.assertEqual(self.set_scenario(fresh, 'high', 'high', 7), 400)

    def test_seed_locked(self):
        '''Test that a seed change is refused once the test has started, and taken by a new test started with a time period.

        '''

        self.get_forecast(self.testcase)
        self.assertEqual(self.set_scenario(self.testcase, 'high', 'high', 8), 400)
        self.assertEqual(self.testcase.get_scenario()[2]['seed'], 7)
        # Unchanged values are accepted
        self.assertEqual(self.set_scenario(self.testcase, 'high', 'high', 7), 200)
        # A scenario with a time period starts a new test, which takes the new seed and locks it
        status, _, _ = self.testcase.set_scenario({'electricity_price': 'constant',
                                                   'time_period': 'peak_heat_day',
                                                   'temperature_uncertainty': 'high',
                                                   'solar_uncertainty': 'high',
                                                   'seed': 8})
        self.assertEqual(status, 200)
        self.assertEqual(self.testcase.get_scenario()[2]['seed'], 8)
        self.get_forecast(self.testcase)
        self.assertEqual(self.set_scenario(self.testcase, 'high', 'high', 9), 400)

    def test_levels_locked(self):
        '''Test that a change of the uncertainty levels is refused once the test has started.

        '''

        self.get_forecast(self.testcase)
        self.assertEqual(self.set_scenario(self.testcase, None, 'high', 7), 400)
        self.assertEqual(self.set_scenario(self.testcase, 'none', 'high', 7), 400)
        self.assertEqual(self.set_scenario(self.testcase, 'high', None, 7), 400)
        self.assertEqual(self.set_scenario(self.testcase, 'low', 'high', 7), 400)
        scenario = self.testcase.get_scenario()[2]
        self.assertEqual(scenario['temperature_uncertainty'], 'high')
        self.assertEqual(scenario['solar_uncertainty'], 'high')
        # The forecast is still the uncertain one
        noisy = self.get_forecast(self.testcase)
        true = self.get_forecast(self.truth)
        self.assertGreater(self.rmse(noisy['TDryBul'], true['TDryBul']), 0.1)

    def test_other_scenario_keys_not_locked(self):
        '''Test that the electricity price can still be changed after initialize.

        '''

        status, _, _ = self.testcase.set_scenario({'electricity_price': 'dynamic',
                                                   'time_period': None,
                                                   'temperature_uncertainty': 'high',
                                                   'solar_uncertainty': 'high',
                                                   'seed': 7})
        self.assertEqual(status, 200)
        self.assertEqual(self.testcase.get_scenario()[2]['electricity_price'], 'dynamic')

    def test_shorter_horizon_same_draw(self):
        '''Test that a new seed with a slightly shorter horizon gives the same forecast error draw.

        '''

        noisy = self.get_forecast(self.testcase)
        # Trying a new seed (refused) and a horizon one second shorter must not give a fresh draw
        self.set_scenario(self.testcase, 'high', 'high', 8)
        shorter = self.get_forecast(self.testcase, 24*3600 - 1)
        for point in ['TDryBul', 'HGloHor', 'HDirNor', 'HDifHor']:
            n = len(shorter[point])
            self.assertTrue(np.allclose(shorter[point], noisy[point][:n]), point)

if __name__ == '__main__':
    utilities.run_tests(os.path.basename(__file__))
