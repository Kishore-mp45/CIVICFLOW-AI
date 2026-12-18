/**
 * The four user roles (CLAUDE.md, "User roles"). The string values are the frontend's
 * proposal for what `/auth/me` returns in `role`; task P3-T07 must use the same values.
 *
 * This file only decides what to *show*. The server enforces all access.
 */
export const ROLES = {
  CITIZEN: 'citizen',
  STAFF: 'staff',
  OFFICER: 'officer',
  ADMIN: 'admin',
}

export const ROLE_LABELS = {
  [ROLES.CITIZEN]: 'Citizen',
  [ROLES.STAFF]: 'Municipal Staff',
  [ROLES.OFFICER]: 'Department Officer',
  [ROLES.ADMIN]: 'Admin',
}

/** Staff Portal is for Municipal Staff and Admin; Admin Dashboard for Admin only. */
export const PORTALS = [
  { key: 'citizen', path: '/citizen', label: 'My complaints', roles: [ROLES.CITIZEN] },
  { key: 'staff', path: '/staff', label: 'Staff portal', roles: [ROLES.STAFF, ROLES.ADMIN] },
  { key: 'officer', path: '/officer', label: 'Work orders', roles: [ROLES.OFFICER] },
  { key: 'admin', path: '/admin', label: 'Administration', roles: [ROLES.ADMIN] },
]

export function portalsFor(role) {
  return PORTALS.filter((portal) => portal.roles.includes(role))
}

/** Where a signed-in user lands: the last portal their role can open is the most specific. */
export function homePathFor(role) {
  const portals = portalsFor(role)
  if (portals.length === 0) return '/forbidden'
  return role === ROLES.ADMIN ? '/admin' : portals[0].path
}

/**
 * Whether a remembered page may be reopened after sign-in. It can belong to whoever was signed in
 * before, so another role's portal (and the "no access" page itself) is not followed.
 */
export function canOpen(role, path) {
  const bare = path.split(/[?#]/)[0]
  if (bare === '/forbidden') return false
  const owner = PORTALS.find((p) => bare === p.path || bare.startsWith(`${p.path}/`))
  return !owner || owner.roles.includes(role)
}
