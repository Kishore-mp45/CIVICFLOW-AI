import { ArrowRightIcon, BarChart3Icon, ClipboardListIcon, MapPinIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { Card, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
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
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl">Officer portal</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Manage your department&apos;s assigned work orders, inspect field progress, and monitor
          operations.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {PORTAL_SECTIONS.map((section) => {
          const Icon = section.icon
          return (
            <Card key={section.key} className="flex flex-col">
              <CardHeader>
                <div className="flex items-center gap-2">
                  <Icon aria-hidden="true" className="size-5 text-primary" />
                  <CardTitle>{section.title}</CardTitle>
                </div>
                <CardDescription>{section.description}</CardDescription>
              </CardHeader>
              <CardFooter className="mt-auto">
                <Button asChild>
                  <Link to={section.to}>
                    {section.cta}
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
