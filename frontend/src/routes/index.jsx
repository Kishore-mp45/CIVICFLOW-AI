import { RedirectIfAuthenticated, RequireAuth, RequireRole } from '@/auth/guards'
import { ROLES } from '@/auth/roles'
import { PortalLayout } from '@/components/layout/PortalLayout'
import { PublicLayout } from '@/components/layout/PublicLayout'

import { AppLoading } from './AppLoading'
import { RootRedirect } from './RootRedirect'

/** Loads a page's code only when someone opens it, which keeps the first download small. */
const page = (load) => async () => ({ Component: (await load()).default })

/**
 * Which role opens which portal. The server enforces the same rules; these routes only
 * decide what the browser shows.
 */
export const routes = [
  {
    HydrateFallback: AppLoading,
    children: [
      { index: true, Component: RootRedirect },
      // Design v4 preview. The original landing page stays at "/".
      { path: 'landing-v4', lazy: page(() => import('@/features/landing/LandingPageV4')) },
      {
        Component: PublicLayout,
        children: [
          {
            Component: RedirectIfAuthenticated,
            children: [
              { path: 'login', lazy: page(() => import('@/pages/auth/LoginPage')) },
              { path: 'register', lazy: page(() => import('@/pages/auth/RegisterPage')) },
            ],
          },
          {
            path: 'password-reset',
            lazy: page(() => import('@/pages/auth/PasswordResetPage')),
          },
          { path: '*', lazy: page(() => import('@/pages/NotFoundPage')) },
        ],
      },
      {
        Component: RequireAuth,
        children: [
          {
            Component: PortalLayout,
            children: [
              {
                element: <RequireRole allow={[ROLES.CITIZEN]} />,
                children: [
                  {
                    path: 'citizen',
                    children: [
                      {
                        index: true,
                        lazy: page(() => import('@/features/complaints/MyComplaintsPage')),
                      },
                      {
                        path: 'new',
                        lazy: page(() => import('@/features/complaints/NewComplaintPage')),
                      },
                      {
                        path: 'complaints/:id',
                        lazy: page(() => import('@/features/complaints/ComplaintDetailPage')),
                      },
                    ],
                  },
                ],
              },
              {
                element: <RequireRole allow={[ROLES.STAFF, ROLES.ADMIN]} />,
                children: [
                  {
                    path: 'staff',
                    children: [
                      { index: true, lazy: page(() => import('@/pages/portals/StaffHome')) },
                      {
                        path: 'work-orders',
                        lazy: page(() => import('@/features/work-orders/WorkOrdersPage')),
                      },
                      {
                        path: 'work-orders/:id',
                        lazy: page(() => import('@/features/work-orders/WorkOrderDetailPage')),
                      },
                      {
                        path: 'reviews',
                        lazy: page(() => import('@/features/reviews/ReviewQueuePage')),
                      },
                      {
                        path: 'reviews/:id',
                        lazy: page(() => import('@/features/reviews/ReviewDetailPage')),
                      },
                      {
                        path: 'pipeline',
                        lazy: page(() => import('@/features/workflow/AgentPipelinePage')),
                      },
                      {
                        path: 'dashboard',
                        lazy: page(() => import('@/features/dashboard/DashboardPage')),
                      },
                      {
                        path: 'city',
                        lazy: page(() => import('@/features/city/CityDashboardPage')),
                      },
                      {
                        path: 'map',
                        lazy: page(() => import('@/features/dashboard/ComplaintMapPage')),
                      },
                    ],
                  },
                ],
              },
              {
                element: <RequireRole allow={[ROLES.OFFICER]} />,
                children: [
                  {
                    path: 'officer',
                    children: [
                      { index: true, lazy: page(() => import('@/pages/portals/OfficerHome')) },
                      {
                        path: 'work-orders',
                        lazy: page(() => import('@/features/work-orders/WorkOrdersPage')),
                      },
                      {
                        path: 'work-orders/:id',
                        lazy: page(() => import('@/features/work-orders/WorkOrderDetailPage')),
                      },
                      {
                        path: 'dashboard',
                        lazy: page(() => import('@/features/dashboard/DashboardPage')),
                      },
                      {
                        path: 'city',
                        lazy: page(() => import('@/features/city/CityDashboardPage')),
                      },
                      {
                        path: 'map',
                        lazy: page(() => import('@/features/dashboard/ComplaintMapPage')),
                      },
                    ],
                  },
                ],
              },
              {
                element: <RequireRole allow={[ROLES.ADMIN]} />,
                children: [
                  {
                    path: 'admin',
                    children: [
                      { index: true, lazy: page(() => import('@/pages/portals/AdminHome')) },
                      {
                        path: 'policies',
                        lazy: page(() => import('@/features/policies/AdminPoliciesPage')),
                      },
                      {
                        path: 'users',
                        lazy: page(() => import('@/features/admin/AdminUsersPage')),
                      },
                      {
                        path: 'reference',
                        lazy: page(() => import('@/features/admin/AdminReferencePage')),
                      },
                      {
                        path: 'audit',
                        lazy: page(() => import('@/features/admin/AdminAuditPage')),
                      },
                      {
                        path: 'pipeline',
                        lazy: page(() => import('@/features/workflow/AgentPipelinePage')),
                      },
                      {
                        path: 'dashboard',
                        lazy: page(() => import('@/features/dashboard/DashboardPage')),
                      },
                      {
                        path: 'city',
                        lazy: page(() => import('@/features/city/CityDashboardPage')),
                      },
                      {
                        path: 'map',
                        lazy: page(() => import('@/features/dashboard/ComplaintMapPage')),
                      },
                    ],
                  },
                ],
              },
              {
                path: 'notifications',
                lazy: page(() => import('@/features/notifications/NotificationsPage')),
              },
              { path: 'forbidden', lazy: page(() => import('@/pages/ForbiddenPage')) },
            ],
          },
        ],
      },
    ],
  },
]
