import {
  ArrowRightIcon,
  BarChart3Icon,
  ClipboardCheckIcon,
  GitBranchIcon,
  MapIcon,
  WrenchIcon,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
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
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl">Staff portal</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Review flagged complaints, inspect AI routing and priority evidence, and monitor municipal
          operations.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {STAFF_TOOLS.map((tool) => {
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
