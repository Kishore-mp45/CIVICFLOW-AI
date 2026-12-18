/* Building style -> drawing and roof height (for labels above it). */
import {
  AiCenter,
  Drainage,
  Hub,
  Municipal,
  Power,
  Roads,
  Sanitation,
  Services,
  Water,
} from './buildings'

export const BUILDINGS = {
  water: { Component: Water, height: 70 },
  power: { Component: Power, height: 54 },
  roads: { Component: Roads, height: 32 },
  sanitation: { Component: Sanitation, height: 36 },
  drainage: { Component: Drainage, height: 34 },
  municipal: { Component: Municipal, height: 90 },
  services: { Component: Services, height: 96 },
  ai: { Component: AiCenter, height: 148 },
  hub: { Component: Hub, height: 22 },
}
