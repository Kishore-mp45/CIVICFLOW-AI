import { BarChart3Icon, ClipboardCheckIcon, GitBranchIcon, MapIcon, WrenchIcon } from 'lucide-react'

import { PortalHome } from '@/components/layout/PortalHome'
import { usePageTitle } from '@/hooks/usePageTitle'

const STAFF_TOOLS = [
  {
    key: 'reviews',
    title: 'Review queue',
    description:
      'Triage complaints requiring human review, with possible safety hazards prioritized at the top. Approve, edit, request citizen details, confirm duplicates, or assign work.',
    to: '/staff/reviews',
    cta: 'Open review queue',
    icon: ClipboardCheckIcon,
  },
  {
    key: 'work-orders',
    title: 'Work orders',
    description:
      'Follow assigned work across departments, correct priority or department, and close resolved complaints.',
    to: '/staff/work-orders',
    cta: 'Open work orders',
    icon: WrenchIcon,
  },
  {
    key: 'pipeline',
    title: '5-Agent AI Pipeline',
    description:
      'Watch complaints flow sequentially through Complaint, Verification, Prioritization, Department, and Resolution agents with live trace simulation.',
    to: '/staff/pipeline',
    cta: 'Open 5-agent pipeline',
    icon: GitBranchIcon,
  },
  {
    key: 'dashboard',
    title: 'Operations dashboard',
    description:
      'Monitor intake volume, backlog age, AI review and override rates, and department resolution times.',
    to: '/staff/dashboard',
    cta: 'Open dashboard',
    icon: BarChart3Icon,
  },
  {
    key: 'map',
    title: 'Complaint map',
    description:
      'Inspect municipal complaints across wards on an interactive map filtered by status, category, and priority.',
    to: '/staff/map',
    cta: 'Open complaint map',
    icon: MapIcon,
  },
]

export default function StaffHome() {
  usePageTitle('Staff portal')
  return (
    <PortalHome
      title="Staff portal"
      intro="Review flagged complaints, inspect AI routing and priority evidence, and monitor municipal operations."
      tools={STAFF_TOOLS}
    />
  )
}
