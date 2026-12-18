import {
  BarChart3Icon,
  BookOpenIcon,
  Building2Icon,
  ClipboardCheckIcon,
  ClipboardListIcon,
  FolderTreeIcon,
  GitBranchIcon,
  HistoryIcon,
  HomeIcon,
  MapIcon,
  PlusCircleIcon,
  ShieldIcon,
  UsersIcon,
  WrenchIcon,
} from 'lucide-react'

/** Icons for the role portals in the main navigation. */
export const PORTAL_ICONS = {
  citizen: ClipboardListIcon,
  staff: HomeIcon,
  officer: WrenchIcon,
  admin: ShieldIcon,
}

/** The pages inside each portal, shown under the main navigation while in that portal. */
export const SECTIONS = {
  citizen: [{ to: '/citizen/new', label: 'New complaint', icon: PlusCircleIcon }],
  staff: [
    { to: '/staff/city', label: 'City view', icon: Building2Icon },
    { to: '/staff/reviews', label: 'Review queue', icon: ClipboardCheckIcon },
    { to: '/staff/work-orders', label: 'All work orders', icon: WrenchIcon },
    { to: '/staff/pipeline', label: 'AI control', icon: GitBranchIcon },
    { to: '/staff/dashboard', label: 'Dashboard', icon: BarChart3Icon },
    { to: '/staff/map', label: 'Complaint map', icon: MapIcon },
  ],
  officer: [
    { to: '/officer/city', label: 'City view', icon: Building2Icon },
    { to: '/officer/work-orders', label: 'Assigned work', icon: ClipboardListIcon },
    { to: '/officer/dashboard', label: 'Dashboard', icon: BarChart3Icon },
    { to: '/officer/map', label: 'Complaint map', icon: MapIcon },
  ],
  admin: [
    { to: '/admin/city', label: 'City view', icon: Building2Icon },
    { to: '/admin/users', label: 'Users & roles', icon: UsersIcon },
    { to: '/admin/reference', label: 'Reference data', icon: FolderTreeIcon },
    { to: '/admin/policies', label: 'Policy documents', icon: BookOpenIcon },
    { to: '/admin/audit', label: 'Audit trail', icon: HistoryIcon },
    { to: '/admin/dashboard', label: 'Dashboard', icon: BarChart3Icon },
    { to: '/admin/map', label: 'Complaint map', icon: MapIcon },
    { to: '/admin/pipeline', label: 'AI control', icon: GitBranchIcon },
  ],
}
