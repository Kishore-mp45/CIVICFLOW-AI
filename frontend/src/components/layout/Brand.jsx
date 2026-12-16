import { LandmarkIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

export function Brand({ to = '/' }) {
  return (
    <Link to={to} className="flex min-h-11 items-center gap-2 text-lg font-semibold text-primary">
      <LandmarkIcon aria-hidden="true" className="size-6" />
      <span translate="no">CivicFlow AI</span>
    </Link>
  )
}
