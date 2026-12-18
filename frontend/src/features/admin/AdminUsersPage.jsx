import {
  CheckCircle2Icon,
  CircleAlertIcon,
  CopyIcon,
  KeyRoundIcon,
  RefreshCwIcon,
  UserPlusIcon,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import {
  createAdminUser,
  issuePasswordReset,
  listAdminDepartments,
  listAdminUsers,
  updateAdminUser,
} from '@/api/analytics'
import { ROLE_LABELS } from '@/auth/roles'
import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { DataTable } from '@/components/common/DataTable'
import { PaginationBar } from '@/components/common/PaginationBar'
import { SelectField } from '@/components/common/SelectField'
import { TextField } from '@/components/common/TextField'
import { ErrorState } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Spinner } from '@/components/ui/spinner'
import { useFocusFirstError } from '@/hooks/useFocusFirstError'
import { usePageTitle } from '@/hooks/usePageTitle'
import { cn } from '@/lib/utils'
import { formatDateTime } from '@/utils/format'
import { collectErrors, pickFieldErrors, validateEmail } from '@/utils/validation'

const PAGE_SIZE = 25

const CREATE_ROLE_OPTIONS = [
  { value: 'staff', label: 'Municipal Staff' },
  { value: 'officer', label: 'Department Officer' },
  { value: 'admin', label: 'Admin' },
]

const FILTER_ROLE_OPTIONS = [
  { value: 'ALL', label: 'All roles' },
  { value: 'citizen', label: 'Citizen' },
  { value: 'staff', label: 'Municipal Staff' },
  { value: 'officer', label: 'Department Officer' },
  { value: 'admin', label: 'Admin' },
]

const FILTER_ACTIVE_OPTIONS = [
  { value: 'ALL', label: 'All statuses' },
  { value: 'true', label: 'Active only' },
  { value: 'false', label: 'Inactive only' },
]

function ChangeRoleDialog({ user, departmentOptions, onClose, onSaved }) {
  const [role, setRole] = useState(user.role)
  const [departmentId, setDepartmentId] = useState(String(user.department_id ?? ''))
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)

  async function handleSave(event) {
    event.preventDefault()
    if (role === 'officer' && !departmentId) {
      setError('Select a department for the department officer.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      await updateAdminUser(user.id, {
        role,
        department_id: role === 'officer' ? Number(departmentId) : null,
      })
      onSaved()
    } catch (err) {
      setError(Object.values(err.fields ?? {})[0] ?? err.message)
      setSaving(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Change role</DialogTitle>
          <DialogDescription>
            {user.email} is signed out and uses the new role at the next sign-in.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSave} noValidate className="flex flex-col gap-4">
          {error ? (
            <Alert variant="danger" role="alert">
              <CircleAlertIcon aria-hidden="true" />
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}
          <SelectField
            label="Role"
            value={role}
            onValueChange={setRole}
            options={FILTER_ROLE_OPTIONS.filter((option) => option.value !== 'ALL')}
          />
          {role === 'officer' ? (
            <SelectField
              label="Department"
              value={departmentId}
              onValueChange={setDepartmentId}
              options={departmentOptions}
              placeholder="Choose department"
            />
          ) : null}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={saving} onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving}>
              Save role
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default function AdminUsersPage() {
  usePageTitle('Users & roles')
  const formRef = useRef(null)
  const [params, setParams] = useSearchParams()

  const roleFilter = params.get('role') || 'ALL'
  const activeFilter = params.get('active') || 'ALL'
  const queryFilter = params.get('q') || ''
  const page = Math.max(1, Number(params.get('page')) || 1)
  const [searchInput, setSearchInput] = useState(queryFilter)
  const [refreshTick, setRefreshTick] = useState(0)

  const [departments, setDepartments] = useState([])
  const [result, setResult] = useState({ key: null, data: null, error: null })

  const [email, setEmail] = useState('')
  const [role, setRole] = useState('staff')
  const [departmentId, setDepartmentId] = useState('')
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [creating, setCreating] = useState(false)

  const [resetDialog, setResetDialog] = useState(null)
  // idle | copied | failed: the result of the last "Copy" on the reset code.
  const [copyState, setCopyState] = useState('idle')
  const [issuingUserId, setIssuingUserId] = useState(null)
  const [toggleTarget, setToggleTarget] = useState(null)
  const [toggling, setToggling] = useState(false)
  const [roleTarget, setRoleTarget] = useState(null)
  const [actionMessage, setActionMessage] = useState(null)
  const [actionError, setActionError] = useState(null)

  useFocusFirstError(formRef, errors)

  useEffect(() => {
    let active = true
    listAdminDepartments()
      .then((items) => {
        if (active && Array.isArray(items)) setDepartments(items)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [])

  const requestKey = `${roleFilter}:${activeFilter}:${queryFilter}:${page}:${refreshTick}`

  useEffect(() => {
    let active = true
    listAdminUsers({
      role: roleFilter !== 'ALL' ? roleFilter : undefined,
      isActive: activeFilter === 'ALL' ? undefined : activeFilter === 'true',
      q: queryFilter || undefined,
      page,
      pageSize: PAGE_SIZE,
    })
      .then((data) => {
        if (active) setResult({ key: requestKey, data, error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, data: null, error })
      })
    return () => {
      active = false
    }
  }, [roleFilter, activeFilter, queryFilter, page, requestKey])

  const loading = result.key !== requestKey
  const data = result.key === requestKey ? result.data : null
  const error = result.key === requestKey ? result.error : null
  const rows = data?.items ?? []

  const departmentMap = useMemo(() => {
    const map = new Map()
    for (const dept of departments) {
      map.set(dept.id, dept.name)
    }
    return map
  }, [departments])

  const activeDepartmentOptions = useMemo(
    () =>
      departments
        .filter((dept) => dept.is_active)
        .map((dept) => ({ value: String(dept.id), label: dept.name })),
    [departments],
  )

  function updateSearchParams(updates) {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(updates)) {
      if (value === undefined || value === null || value === '' || value === 'ALL') {
        next.delete(key)
      } else {
        next.set(key, String(value))
      }
    }
    setParams(next)
  }

  async function handleCreateUser(event) {
    event.preventDefault()
    setFormError(null)
    setActionMessage(null)

    const found = collectErrors({
      email: validateEmail(email, "Enter the new user's email address."),
      department_id:
        role === 'officer' && !departmentId
          ? 'Select a department for the department officer.'
          : null,
    })
    setErrors(found)
    if (Object.keys(found).length > 0) return

    setCreating(true)
    try {
      const payload = {
        email: email.trim().toLowerCase(),
        role,
        department_id: role === 'officer' ? Number(departmentId) : null,
      }
      const created = await createAdminUser(payload)
      setEmail('')
      setRole('staff')
      setDepartmentId('')
      setErrors({})
      setCopyState('idle')
      setResetDialog({
        title: 'User account created',
        email: created.user?.email ?? payload.email,
        code: created.reset_code,
        expiresAt: created.reset_code_expires_at,
      })
      setRefreshTick((tick) => tick + 1)
    } catch (err) {
      const mapped = pickFieldErrors(err, ['email', 'role', 'department_id'])
      setErrors(mapped)
      if (Object.keys(mapped).length === 0) {
        setFormError(err.message || 'Could not create user account.')
      }
    } finally {
      setCreating(false)
    }
  }

  async function handleIssueReset(user) {
    setIssuingUserId(user.id)
    setActionError(null)
    setActionMessage(null)
    try {
      const res = await issuePasswordReset(user.id)
      setCopyState('idle')
      setResetDialog({
        title: 'One-time password reset code',
        email: user.email,
        code: res.code,
        expiresAt: res.expires_at,
      })
    } catch (err) {
      setActionError(err.message || 'Could not issue password reset code.')
    } finally {
      setIssuingUserId(null)
    }
  }

  async function handleConfirmToggleActive() {
    if (!toggleTarget) return
    setToggling(true)
    setActionError(null)
    setActionMessage(null)
    try {
      const nextActive = !toggleTarget.is_active
      await updateAdminUser(toggleTarget.id, { is_active: nextActive })
      setActionMessage(
        `${toggleTarget.email} has been ${nextActive ? 'reactivated' : 'deactivated'}.`,
      )
      setToggleTarget(null)
      setRefreshTick((tick) => tick + 1)
    } catch (err) {
      setToggleTarget(null)
      setActionError(err.message || 'Could not update user status.')
    } finally {
      setToggling(false)
    }
  }

  // The browser can refuse the clipboard (no permission, or not a secure page), so a failure
  // is said out loud instead of leaving the button unchanged.
  async function copyResetCode() {
    if (!resetDialog?.code) return
    try {
      if (!navigator.clipboard) throw new Error('Clipboard not available')
      await navigator.clipboard.writeText(resetDialog.code)
      setCopyState('copied')
    } catch {
      setCopyState('failed')
    }
  }

  const columns = [
    {
      key: 'email',
      header: 'User',
      cell: (user) => (
        <div className="flex flex-col">
          <span className="font-medium wrap-anywhere">{user.email}</span>
          <span className="text-xs text-muted-foreground">ID #{user.id}</span>
        </div>
      ),
    },
    {
      key: 'role',
      header: 'Role',
      cell: (user) => (
        <div className="flex flex-col gap-0.5">
          <span>{ROLE_LABELS[user.role] ?? user.role}</span>
          {user.department_id ? (
            <span className="text-xs text-muted-foreground">
              {departmentMap.get(user.department_id) ?? `Department #${user.department_id}`}
            </span>
          ) : null}
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      cell: (user) =>
        user.is_active ? (
          <Badge className="bg-tone-success text-tone-success-foreground">Active</Badge>
        ) : (
          <Badge className="bg-tone-neutral text-tone-neutral-foreground">Inactive</Badge>
        ),
    },
    {
      key: 'created_at',
      header: 'Created',
      cell: (user) => (
        <span className="text-sm whitespace-nowrap">{formatDateTime(user.created_at)}</span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      className: 'text-right',
      cell: (user) => (
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={issuingUserId !== null}
            onClick={() => handleIssueReset(user)}
          >
            {issuingUserId === user.id ? (
              <Spinner aria-hidden="true" role="presentation" />
            ) : (
              <KeyRoundIcon aria-hidden="true" data-icon="inline-start" />
            )}
            Reset code
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={() => setRoleTarget(user)}>
            Change role
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={() => setToggleTarget(user)}>
            {user.is_active ? 'Deactivate' : 'Activate'}
          </Button>
        </div>
      ),
    },
  ]

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to="/admin" className="text-sm text-primary underline underline-offset-4">
            Back to administration
          </Link>
          <h1 className="mt-2 text-2xl">Users &amp; roles</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Create staff, department officer, and administrator accounts, manage active access, and
            issue single-use password reset codes.
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setRefreshTick((tick) => tick + 1)}
        >
          <RefreshCwIcon aria-hidden="true" data-icon="inline-start" />
          Refresh
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <UserPlusIcon aria-hidden="true" className="size-5 text-primary" />
            Create staff, officer, or admin account
          </CardTitle>
          <CardDescription>
            Accounts are created without a password. Share the generated one-time reset code so the
            user can set their own password.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            ref={formRef}
            onSubmit={handleCreateUser}
            noValidate
            className="flex flex-col gap-4"
          >
            {formError ? (
              <Alert variant="danger" role="alert">
                <CircleAlertIcon aria-hidden="true" />
                <AlertDescription>{formError}</AlertDescription>
              </Alert>
            ) : null}

            <div className="grid gap-4 sm:grid-cols-3">
              <TextField
                label="Email address"
                name="email"
                type="email"
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value)
                  setErrors((prev) => ({ ...prev, email: undefined }))
                }}
                error={errors.email}
                placeholder="officer@example.gov"
                required
              />
              <SelectField
                label="Role"
                value={role}
                onValueChange={(next) => {
                  setRole(next)
                  if (next !== 'officer') setDepartmentId('')
                  setErrors((prev) => ({ ...prev, role: undefined, department_id: undefined }))
                }}
                options={CREATE_ROLE_OPTIONS}
                error={errors.role}
              />
              {role === 'officer' ? (
                <SelectField
                  label="Department"
                  value={departmentId}
                  onValueChange={(next) => {
                    setDepartmentId(next)
                    setErrors((prev) => ({ ...prev, department_id: undefined }))
                  }}
                  options={activeDepartmentOptions}
                  placeholder={
                    activeDepartmentOptions.length > 0
                      ? 'Choose department'
                      : 'No active departments'
                  }
                  error={errors.department_id}
                />
              ) : null}
            </div>

            <div>
              <Button type="submit" disabled={creating}>
                {creating ? <Spinner aria-hidden="true" role="presentation" /> : null}
                {creating ? 'Creating account…' : 'Create user'}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <section aria-labelledby="user-directory-heading" className="flex flex-col gap-4">
        <h2 id="user-directory-heading" className="text-lg">
          User directory
        </h2>

        {actionError ? (
          <Alert variant="danger" role="alert">
            <CircleAlertIcon aria-hidden="true" />
            <AlertDescription>{actionError}</AlertDescription>
          </Alert>
        ) : null}
        {actionMessage ? (
          <Alert variant="success" role="status">
            <CheckCircle2Icon aria-hidden="true" />
            <AlertDescription>{actionMessage}</AlertDescription>
          </Alert>
        ) : null}

        <Card>
          <CardContent className="pt-6">
            <form
              onSubmit={(event) => {
                event.preventDefault()
                updateSearchParams({ q: searchInput.trim(), page: 1 })
              }}
              className="grid items-end gap-4 sm:grid-cols-4"
            >
              <TextField
                label="Search email"
                name="q"
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
                placeholder="name@example.com"
              />
              <SelectField
                label="Filter by role"
                value={roleFilter}
                onValueChange={(next) => updateSearchParams({ role: next, page: 1 })}
                options={FILTER_ROLE_OPTIONS}
              />
              <SelectField
                label="Account status"
                value={activeFilter}
                onValueChange={(next) => updateSearchParams({ active: next, page: 1 })}
                options={FILTER_ACTIVE_OPTIONS}
              />
              <div className="flex gap-2">
                <Button type="submit" variant="outline">
                  Search
                </Button>
                {roleFilter !== 'ALL' || activeFilter !== 'ALL' || queryFilter ? (
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => {
                      setSearchInput('')
                      setParams({})
                    }}
                  >
                    Reset
                  </Button>
                ) : null}
              </div>
            </form>
          </CardContent>
        </Card>

        {error ? (
          <ErrorState
            error={error}
            title="Users could not be loaded"
            onRetry={() => setRefreshTick((tick) => tick + 1)}
          />
        ) : (
          <>
            <DataTable
              caption="Municipal user accounts"
              columns={columns}
              rows={rows}
              getRowId={(user) => user.id}
              loading={loading}
              emptyTitle="No users match the current filters"
              emptyDescription="Try clearing the search query or filters, or create a new user above."
            />
            {data ? (
              <PaginationBar
                page={page}
                pageCount={Math.max(1, Math.ceil(data.total / PAGE_SIZE))}
                onPageChange={(next) => updateSearchParams({ page: next })}
              />
            ) : null}
          </>
        )}
      </section>

      <Dialog open={Boolean(resetDialog)} onOpenChange={(open) => !open && setResetDialog(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{resetDialog?.title}</DialogTitle>
            <DialogDescription>
              Share this single-use code securely with <strong>{resetDialog?.email}</strong>. For
              security, it cannot be viewed again after you close this dialog.
            </DialogDescription>
          </DialogHeader>
          {resetDialog ? (
            <div className="flex flex-col gap-3 rounded-lg border bg-muted/40 p-4">
              <div className="flex items-center justify-between gap-2">
                <code className="font-mono text-lg font-semibold tracking-wider select-all">
                  {resetDialog.code}
                </code>
                <Button type="button" variant="outline" size="sm" onClick={copyResetCode}>
                  <CopyIcon aria-hidden="true" data-icon="inline-start" />
                  {copyState === 'copied' ? 'Copied' : 'Copy'}
                </Button>
              </div>
              <p
                role="status"
                className={cn(
                  'text-sm',
                  copyState === 'failed' ? 'text-destructive' : 'text-muted-foreground',
                )}
              >
                {copyState === 'copied' ? 'Code copied to the clipboard.' : null}
                {copyState === 'failed'
                  ? 'Copy did not work here. Select the code and copy it yourself.'
                  : null}
              </p>
              {resetDialog.expiresAt ? (
                <p className="text-xs text-muted-foreground">
                  Expires {formatDateTime(resetDialog.expiresAt)}. The user can redeem it on the
                  password reset page.
                </p>
              ) : null}
            </div>
          ) : null}
          <DialogFooter>
            <Button type="button" onClick={() => setResetDialog(null)}>
              Done
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {roleTarget ? (
        <ChangeRoleDialog
          user={roleTarget}
          departmentOptions={activeDepartmentOptions}
          onClose={() => setRoleTarget(null)}
          onSaved={() => {
            setActionError(null)
            setActionMessage(`Updated the role of ${roleTarget.email}.`)
            setRoleTarget(null)
            setRefreshTick((tick) => tick + 1)
          }}
        />
      ) : null}

      <ConfirmDialog
        open={Boolean(toggleTarget)}
        onOpenChange={(open) => !open && setToggleTarget(null)}
        title={toggleTarget?.is_active ? 'Deactivate user account?' : 'Reactivate user account?'}
        description={
          toggleTarget?.is_active
            ? `${toggleTarget.email} will no longer be able to sign in or perform actions.`
            : `${toggleTarget?.email} will regain access with their assigned role.`
        }
        confirmLabel={toggleTarget?.is_active ? 'Deactivate' : 'Activate'}
        destructive={Boolean(toggleTarget?.is_active)}
        pending={toggling}
        onConfirm={handleConfirmToggleActive}
      />
    </div>
  )
}
