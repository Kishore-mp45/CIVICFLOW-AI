import { BarChart3Icon, ClipboardListIcon, MapPinIcon } from 'lucide-react'

import { PortalHome } from '@/components/layout/PortalHome'
import { usePageTitle } from '@/hooks/usePageTitle'

const PORTAL_SECTIONS = [
  {
    key: 'work-orders',
    title: 'Department work orders',
    description:
      'View assigned work orders, inspect complaint evidence and AI-suggested actions, record notes, and update field progress.',
    to: '/officer/work-orders',
    cta: 'Open work orders',
    icon: ClipboardListIcon,
  },
  {
    key: 'dashboard',
    title: 'Department dashboard',
    description:
      'Track open backlog, turnaround metrics, status breakdowns, and resolution trends for your department.',
    to: '/officer/dashboard',
    cta: 'Open dashboard',
    icon: BarChart3Icon,
  },
  {
    key: 'map',
    title: 'Complaint map',
    description:
      'Explore geographic hotspots and filter active complaints across wards and priority levels.',
    to: '/officer/map',
    cta: 'Open map',
    icon: MapPinIcon,
  },
]

export default function OfficerHome() {
  usePageTitle('Officer portal')
  return (
    <PortalHome
      title="Officer portal"
      intro="Manage your department's assigned work orders, inspect field progress, and monitor operations."
      tools={PORTAL_SECTIONS}
    />
  )
}
