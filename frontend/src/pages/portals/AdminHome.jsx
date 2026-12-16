import {
  ArrowRightIcon,
  BarChart3Icon,
  BookOpenIcon,
  FolderTreeIcon,
  GitBranchIcon,
  HistoryIcon,
  MapIcon,
  UsersIcon,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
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
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl">Administration</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Manage municipal knowledge sources, platform configuration, users, and governance tools.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {ADMIN_TOOLS.map((tool) => {
          const Icon = tool.icon
          return (
            <Card key={tool.key}>
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Icon aria-hidden="true" className="size-5 text-primary" />
                    <CardTitle>{tool.title}</CardTitle>
                  </div>
                  <Badge variant="secondary">Available</Badge>
                </div>
                <CardDescription>{tool.description}</CardDescription>
              </CardHeader>
              <CardFooter className="mt-auto">
                <Button asChild>
                  <Link to={tool.to}>
                    {tool.cta}
                    <ArrowRightIcon aria-hidden="true" data-icon="inline-end" />
                  </Link>
                </Button>
              </CardFooter>
            </Card>
          )
        })}
      </div>
    </div>
  )
}
