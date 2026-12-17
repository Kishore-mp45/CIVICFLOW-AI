import {
  BarChart3Icon,
  BookOpenIcon,
  FolderTreeIcon,
  GitBranchIcon,
  HistoryIcon,
  MapIcon,
  UsersIcon,
} from 'lucide-react'

import { PortalHome } from '@/components/layout/PortalHome'
import { usePageTitle } from '@/hooks/usePageTitle'

const ADMIN_TOOLS = [
  {
    key: 'policies',
    title: 'Policy documents',
    description:
      'Upload municipal policy PDFs or Word documents, track chunking and embedding, and activate approved versions for RAG search.',
    to: '/admin/policies',
    cta: 'Manage policies',
    icon: BookOpenIcon,
  },
  {
    key: 'users',
    title: 'Users & roles',
    description:
      'Manage staff, department officer, and administrator accounts, roles, and password reset codes.',
    to: '/admin/users',
    cta: 'Manage users',
    icon: UsersIcon,
  },
  {
    key: 'reference',
    title: 'Categories, departments & config',
    description:
      'Maintain complaint categories, municipal departments, and versioned scoring, review, and duplicate thresholds.',
    to: '/admin/reference',
    cta: 'Manage configuration',
    icon: FolderTreeIcon,
  },
  {
    key: 'audit',
    title: 'Audit trail',
    description:
      'Search recorded administrative, workflow, override, and lifecycle events with before/after values.',
    to: '/admin/audit',
    cta: 'Search audit trail',
    icon: HistoryIcon,
  },
  {
    key: 'pipeline',
    title: '5-Agent AI Pipeline',
    description:
      'Inspect and simulate the sequential 5-agent AI workflow across Complaint, Verification, Prioritization, Department, and Resolution stages.',
    to: '/admin/pipeline',
    cta: 'Open 5-agent pipeline',
    icon: GitBranchIcon,
  },
  {
    key: 'dashboard',
    title: 'Operations dashboard',
    description:
      'Review city-wide complaint volumes, AI oversight rates, backlog, and resolution timelines.',
    to: '/admin/dashboard',
    cta: 'Open dashboard',
    icon: BarChart3Icon,
  },
  {
    key: 'map',
    title: 'Complaint map',
    description: 'Explore geospatial complaint distribution across wards and categories.',
    to: '/admin/map',
    cta: 'Open complaint map',
    icon: MapIcon,
  },
]

export default function AdminHome() {
  usePageTitle('Administration')
  return (
    <PortalHome
      title="Administration"
      intro="Manage municipal knowledge sources, platform configuration, users, and governance tools."
      tools={ADMIN_TOOLS}
    />
  )
}
