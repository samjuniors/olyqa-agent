/** OLYQA-owned accessibility, density and motion preferences. */

import { useCallback, useEffect, useState } from 'react'

import { ListRow, SectionHeading } from '@/app/settings/primitives'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { useI18n } from '@/i18n'
import { triggerHaptic } from '@/lib/haptics'
import { Palette } from '@/lib/icons'

import {
  type Density,
  DENSITY_VALUES,
  getDensity,
  getMotion,
  type Motion,
  MOTION_VALUES,
  setDensity,
  setMotion
} from './design-axes'

export function AroAppearanceSettings() {
  const { t } = useI18n()

  const [currentDensity, setCurrentDensity] = useState<Density>(getDensity)
  const [currentMotion, setCurrentMotion] = useState<Motion>(getMotion)

  // Listen for storage events (e.g. from peer windows)
  useEffect(() => {
    const handleStorage = () => {
      setCurrentDensity(getDensity())
      setCurrentMotion(getMotion())
    }

    window.addEventListener('storage', handleStorage)

    return () => window.removeEventListener('storage', handleStorage)
  }, [])

  const handleSelectDensity = useCallback((density: Density) => {
    setCurrentDensity(density)
    setDensity(density)
    triggerHaptic('selection')
  }, [])

  const handleSelectMotion = useCallback((motion: Motion) => {
    setCurrentMotion(motion)
    setMotion(motion)
    triggerHaptic('selection')
  }, [])

  return (
    <section className="mt-3" id="aro-appearance-settings">
      <SectionHeading icon={Palette} title={t.settings.appearance.title} />
      <p className="mb-1 text-aro-sm text-(--ui-text-tertiary)">{t.settings.appearance.intro}</p>
      <ListRow
        action={
          <SegmentedControl
            onChange={handleSelectDensity}
            options={DENSITY_VALUES.map(id => ({ id, label: t.aroAppearance[id] }))}
            value={currentDensity}
          />
        }
        description={t.aroAppearance.layoutDensityHint}
        title={t.aroAppearance.layoutDensity}
      />
      <ListRow
        action={
          <SegmentedControl
            onChange={handleSelectMotion}
            options={MOTION_VALUES.map(id => ({ id, label: t.aroAppearance[id] }))}
            value={currentMotion}
          />
        }
        description={t.aroAppearance.animationMotionHint}
        title={t.aroAppearance.animationMotion}
      />
    </section>
  )
}
