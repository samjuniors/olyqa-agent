// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'

import { SETTING_IDS, settingDefinition } from './settings-manifest'
import { settingsSearchTargetQuery } from './settings-search'

describe('relocated OLYQA settings deep links', () => {
  it('routes developer disclosures to Advanced → Desktop', () => {
    for (const setting of [
      SETTING_IDS.advanced.experimentalFeatures,
      SETTING_IDS.advanced.aroTools
    ]) {
      expect(settingDefinition('config:advanced', setting)?.subpage).toBe('desktop')

      const query = new URLSearchParams(settingsSearchTargetQuery({
        view: 'config:advanced',
        setting
      }))

      expect(query.get('page')).toBe('desktop')
      expect(query.get('setting')).toBe(setting)
    }
  })
})
