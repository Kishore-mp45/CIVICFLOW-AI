import { useReducedMotion } from 'framer-motion'

import { CityScene } from '@/components/city/CityScene'
import { useDemoCity } from '@/features/city/useDemoCity'

/** The illustrated city beside the sign-in forms. Loaded on its own, after the form. */
export default function SideCity() {
  const reduce = useReducedMotion()
  const demo = useDemoCity({ playing: !reduce })
  return (
    <CityScene
      sites={demo.sites}
      routes={demo.routes}
      markers={demo.markers}
      bubbles={demo.bubbles}
      focusRouteIds={demo.focusRouteIds}
      ambient={false}
    />
  )
}
