import {
  CheckCircle2Icon,
  CircleAlertIcon,
  PencilIcon,
  PlusIcon,
  SlidersHorizontalIcon,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import {
  createCategory,
  createDepartment,
  createResponsibility,
  listAdminCategories,
  listAdminConfig,
  listAdminDepartments,
  listConfigVersions,
  listResponsibilities,
  publishConfig,
  updateCategory,
  updateDepartment,
  updateResponsibility,
} from '@/api/analytics'
import { DataTable } from '@/components/common/DataTable'
import { SelectField } from '@/components/common/SelectField'
import { TextField } from '@/components/common/TextField'
import { EmptyState, ErrorState, LoadingState } from '@/components/common/states'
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
import { Field, FieldDescription, FieldError, FieldLabel } from '@/components/ui/field'
import { Spinner } from '@/components/ui/spinner'
import { Textarea } from '@/components/ui/textarea'
import { usePageTitle } from '@/hooks/usePageTitle'
import { formatDateTime } from '@/utils/format'
import { collectErrors, pickFieldErrors, validateRequired } from '@/utils/validation'

const TABS = [
  { id: 'categories', label: 'Categories' },
  { id: 'departments', label: 'Departments' },
  { id: 'responsibilities', label: 'Who handles what' },
  { id: 'config', label: 'Versioned config' },
]

const CONFIG_META = {
  scoring: {
    title: 'Priority scoring (scoring)',
    description:
      'Factor weights, qualitative rating scale (0–1), and priority level boundaries (medium < high < critical <= 100).',
    fallback: {
      factor_weights: {
        severity: 3,
        safety_risk: 3,
        location_sensitivity: 2,
        people_affected: 2,
        duration: 1,
        recurrence: 1,
        report_count: 1,
        environmental_conditions: 1,
      },
      rating_scale: { none: 0, low: 0.33, medium: 0.66, high: 1 },
      level_boundaries: { medium: 25, high: 50, critical: 75 },
    },
  },
  review: {
    title: 'Human review thresholds (review)',
    description:
      'Minimum confidence per agent before routing to staff review, pilot work-order approval flag, and max retries.',
    fallback: {
      confidence_thresholds: {
        complaint: 0.7,
        verification: 0.7,
        prioritization: 0.7,
        department: 0.7,
        resolution: 0.7,
      },
      review_every_work_order: true,
      max_agent_retries: 2,
    },
  },
  duplicates: {
    title: 'Duplicate detection (duplicates)',
    description: 'Search radius in meters and lookback window in days for nearby duplicates.',
    fallback: {
      distance_m: 50,
      window_days: 14,
    },
  },
}

const CONFIG_KINDS = ['scoring', 'review', 'duplicates']

function CategoriesTab() {
  const [refreshTick, setRefreshTick] = useState(0)
  const [result, setResult] = useState({ key: null, items: null, error: null })

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [sortOrder, setSortOrder] = useState('0')
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [creating, setCreating] = useState(false)

  const [editTarget, setEditTarget] = useState(null)
  const [editName, setEditName] = useState('')
  const [editDescription, setEditDescription] = useState('')
  const [editSortOrder, setEditSortOrder] = useState('0')
  const [editError, setEditError] = useState(null)
  const [savingEdit, setSavingEdit] = useState(false)

  const [busyId, setBusyId] = useState(null)
  const [actionMessage, setActionMessage] = useState(null)
  const [actionError, setActionError] = useState(null)

  const requestKey = `cat:${refreshTick}`

  useEffect(() => {
    let active = true
    listAdminCategories()
      .then((items) => {
        if (active)
          setResult({ key: requestKey, items: Array.isArray(items) ? items : [], error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, items: null, error })
      })
    return () => {
      active = false
    }
  }, [requestKey])

  const loading = result.key !== requestKey
  const items = result.key === requestKey ? (result.items ?? []) : []
  const loadError = result.key === requestKey ? result.error : null

  async function handleCreate(event) {
    event.preventDefault()
    setFormError(null)
    setActionMessage(null)
    const parsedOrder = Number(sortOrder)
    const found = collectErrors({
      name: validateRequired(name, 'Enter a category name.'),
      sort_order:
        Number.isNaN(parsedOrder) || parsedOrder < 0 || parsedOrder > 10000
          ? 'Sort order must be a number between 0 and 10,000.'
          : null,
    })
    setErrors(found)
    if (Object.keys(found).length > 0) return

    setCreating(true)
    try {
      const created = await createCategory({
        name: name.trim(),
        description: description.trim() || null,
        sort_order: Math.trunc(parsedOrder),
      })
      setName('')
      setDescription('')
      setSortOrder('0')
      setErrors({})
      setActionMessage(`Added category "${created.name}".`)
      setRefreshTick((tick) => tick + 1)
    } catch (err) {
      const mapped = pickFieldErrors(err, ['name', 'description', 'sort_order'])
      setErrors(mapped)
      if (Object.keys(mapped).length === 0)
        setFormError(err.message || 'Could not create category.')
    } finally {
      setCreating(false)
    }
  }

  function openEdit(category) {
    setEditTarget(category)
    setEditName(category.name)
    setEditDescription(category.description ?? '')
    setEditSortOrder(String(category.sort_order ?? 0))
    setEditError(null)
  }

  async function handleSaveEdit(event) {
    event.preventDefault()
    if (!editTarget) return
    if (!editName.trim()) {
      setEditError('Category name is required.')
      return
    }
    const parsedOrder = Number(editSortOrder)
    if (Number.isNaN(parsedOrder) || parsedOrder < 0 || parsedOrder > 10000) {
      setEditError('Sort order must be between 0 and 10,000.')
      return
    }
    setSavingEdit(true)
    setEditError(null)
    try {
      const updated = await updateCategory(editTarget.id, {
        name: editName.trim(),
        description: editDescription.trim() || null,
        sort_order: Math.trunc(parsedOrder),
      })
      setEditTarget(null)
      setActionMessage(`Updated category "${updated.name}".`)
      setRefreshTick((tick) => tick + 1)
    } catch (err) {
      setEditError(err.message || 'Could not update category.')
    } finally {
      setSavingEdit(false)
    }
  }

  async function handleToggleActive(category) {
    setBusyId(category.id)
    setActionError(null)
    setActionMessage(null)
    try {
      const updated = await updateCategory(category.id, { is_active: !category.is_active })
      setActionMessage(
        `Category "${updated.name}" is now ${updated.is_active ? 'active' : 'inactive'}.`,
      )
      setRefreshTick((tick) => tick + 1)
    } catch (err) {
      setActionError(err.message || 'Could not update category status.')
    } finally {
      setBusyId(null)
    }
  }

  const columns = [
    {
      key: 'name',
      header: 'Category',
      cell: (cat) => (
        <div className="flex flex-col">
          <span className="font-medium">{cat.name}</span>
          {cat.description ? (
            <span className="max-w-md text-xs text-muted-foreground">{cat.description}</span>
          ) : null}
        </div>
      ),
    },
    {
      key: 'sort_order',
      header: 'Sort order',
      cell: (cat) => cat.sort_order,
    },
    {
      key: 'is_active',
      header: 'Status',
      cell: (cat) =>
        cat.is_active ? (
          <Badge className="bg-tone-success text-tone-success-foreground">Active</Badge>
        ) : (
          <Badge className="bg-tone-neutral text-tone-neutral-foreground">Inactive</Badge>
        ),
    },
    {
      key: 'actions',
      header: 'Actions',
      className: 'text-right',
      cell: (cat) => (
        <div className="flex flex-wrap justify-end gap-2">
          <Button type="button" variant="outline" size="sm" onClick={() => openEdit(cat)}>
            <PencilIcon aria-hidden="true" data-icon="inline-start" />
            Edit
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={busyId !== null}
            onClick={() => handleToggleActive(cat)}
          >
            {busyId === cat.id ? <Spinner aria-hidden="true" role="presentation" /> : null}
            {cat.is_active ? 'Deactivate' : 'Activate'}
          </Button>
        </div>
      ),
    },
  ]

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Add complaint category</CardTitle>
          <CardDescription>
            Categories appear on the citizen intake form and guide AI classification.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} noValidate className="flex flex-col gap-4">
            {formError ? (
              <Alert variant="danger" role="alert">
                <CircleAlertIcon aria-hidden="true" />
                <AlertDescription>{formError}</AlertDescription>
              </Alert>
            ) : null}
            <div className="grid gap-4 sm:grid-cols-3">
              <TextField
                label="Category name"
                name="category_name"
                maxLength={100}
                value={name}
                onChange={(event) => {
                  setName(event.target.value)
                  setErrors((prev) => ({ ...prev, name: undefined }))
                }}
                error={errors.name}
                placeholder="e.g. Fallen Tree"
                required
              />
              <TextField
                label="Description (optional)"
                name="category_description"
                maxLength={500}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                error={errors.description}
              />
              <TextField
                label="Sort order"
                name="sort_order"
                type="number"
                min={0}
                max={10000}
                value={sortOrder}
                onChange={(event) => {
                  setSortOrder(event.target.value)
                  setErrors((prev) => ({ ...prev, sort_order: undefined }))
                }}
                error={errors.sort_order}
              />
            </div>
            <div>
              <Button type="submit" disabled={creating}>
                {creating ? (
                  <Spinner aria-hidden="true" role="presentation" />
                ) : (
                  <PlusIcon aria-hidden="true" data-icon="inline-start" />
                )}
                {creating ? 'Adding…' : 'Add category'}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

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

      {loadError ? (
        <ErrorState
          error={loadError}
          title="Categories could not be loaded"
          onRetry={() => setRefreshTick((tick) => tick + 1)}
        />
      ) : (
        <DataTable
          caption="Complaint categories"
          columns={columns}
          rows={items}
          getRowId={(cat) => cat.id}
          loading={loading}
          emptyTitle="No categories defined"
          emptyDescription="Create your first complaint category above."
        />
      )}

      <Dialog open={Boolean(editTarget)} onOpenChange={(open) => !open && setEditTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Edit category</DialogTitle>
            <DialogDescription>
              Update the display name, description, or sort order.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSaveEdit} noValidate className="flex flex-col gap-4">
            {editError ? (
              <Alert variant="danger" role="alert">
                <CircleAlertIcon aria-hidden="true" />
                <AlertDescription>{editError}</AlertDescription>
              </Alert>
            ) : null}
            <TextField
              label="Category name"
              name="edit_category_name"
              maxLength={100}
              value={editName}
              onChange={(event) => setEditName(event.target.value)}
              required
            />
            <TextField
              label="Description (optional)"
              name="edit_category_description"
              maxLength={500}
              value={editDescription}
              onChange={(event) => setEditDescription(event.target.value)}
            />
            <TextField
              label="Sort order"
              name="edit_sort_order"
              type="number"
              min={0}
              max={10000}
              value={editSortOrder}
              onChange={(event) => setEditSortOrder(event.target.value)}
            />
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                disabled={savingEdit}
                onClick={() => setEditTarget(null)}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={savingEdit}>
                {savingEdit ? <Spinner aria-hidden="true" role="presentation" /> : null}
                Save changes
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function DepartmentsTab() {
  const [refreshTick, setRefreshTick] = useState(0)
  const [result, setResult] = useState({ key: null, items: null, error: null })

  const [name, setName] = useState('')
  const [nameError, setNameError] = useState(null)
  const [creating, setCreating] = useState(false)

  const [busyId, setBusyId] = useState(null)
  const [actionMessage, setActionMessage] = useState(null)
  const [actionError, setActionError] = useState(null)
  const [renameTarget, setRenameTarget] = useState(null)
  const [newName, setNewName] = useState('')
  const [renameError, setRenameError] = useState(null)

  const requestKey = `dept:${refreshTick}`

  useEffect(() => {
    let active = true
    listAdminDepartments()
      .then((items) => {
        if (active)
          setResult({ key: requestKey, items: Array.isArray(items) ? items : [], error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, items: null, error })
      })
    return () => {
      active = false
    }
  }, [requestKey])

  const loading = result.key !== requestKey
  const items = result.key === requestKey ? (result.items ?? []) : []
  const loadError = result.key === requestKey ? result.error : null

  async function handleCreate(event) {
    event.preventDefault()
    setActionMessage(null)
    if (!name.trim()) {
      setNameError('Enter a department name.')
      return
    }
    setNameError(null)
    setCreating(true)
    try {
      const created = await createDepartment({ name: name.trim() })
      setName('')
      setActionMessage(`Added department "${created.name}".`)
      setRefreshTick((tick) => tick + 1)
    } catch (err) {
      setNameError(err.fields?.name || err.message || 'Could not create department.')
    } finally {
      setCreating(false)
    }
  }

  async function handleRename(event) {
    event.preventDefault()
    if (!newName.trim()) {
      setRenameError('Enter a department name.')
      return
    }
    try {
      const updated = await updateDepartment(renameTarget.id, { name: newName.trim() })
      setRenameTarget(null)
      setActionMessage(`Renamed to "${updated.name}".`)
      setRefreshTick((tick) => tick + 1)
    } catch (err) {
      setRenameError(err.fields?.name || err.message)
    }
  }

  async function handleToggleActive(department) {
    setBusyId(department.id)
    setActionError(null)
    setActionMessage(null)
    try {
      const updated = await updateDepartment(department.id, { is_active: !department.is_active })
      setActionMessage(
        `Department "${updated.name}" is now ${updated.is_active ? 'active' : 'inactive'}.`,
      )
      setRefreshTick((tick) => tick + 1)
    } catch (err) {
      setActionError(err.message || 'Could not update department status.')
    } finally {
      setBusyId(null)
    }
  }

  const columns = [
    {
      key: 'name',
      header: 'Department',
      cell: (dept) => <span className="font-medium">{dept.name}</span>,
    },
    {
      key: 'id',
      header: 'ID',
      cell: (dept) => `#${dept.id}`,
    },
    {
      key: 'is_active',
      header: 'Status',
      cell: (dept) =>
        dept.is_active ? (
          <Badge className="bg-tone-success text-tone-success-foreground">Active</Badge>
        ) : (
          <Badge className="bg-tone-neutral text-tone-neutral-foreground">Inactive</Badge>
        ),
    },
    {
      key: 'actions',
      header: 'Actions',
      className: 'text-right',
      cell: (dept) => (
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              setRenameTarget(dept)
              setNewName(dept.name)
              setRenameError(null)
            }}
          >
            Rename
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={busyId !== null}
            onClick={() => handleToggleActive(dept)}
          >
            {busyId === dept.id ? <Spinner aria-hidden="true" role="presentation" /> : null}
            {dept.is_active ? 'Deactivate' : 'Activate'}
          </Button>
        </div>
      ),
    },
  ]

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Add municipal department</CardTitle>
          <CardDescription>
            Departments receive routed work orders and scope Department Officer access.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} noValidate className="flex flex-wrap items-end gap-4">
            <div className="w-full max-w-sm">
              <TextField
                label="Department name"
                name="department_name"
                maxLength={200}
                value={name}
                onChange={(event) => {
                  setName(event.target.value)
                  setNameError(null)
                }}
                error={nameError}
                placeholder="e.g. Parks and Forestry"
                required
              />
            </div>
            <Button type="submit" disabled={creating}>
              {creating ? (
                <Spinner aria-hidden="true" role="presentation" />
              ) : (
                <PlusIcon aria-hidden="true" data-icon="inline-start" />
              )}
              {creating ? 'Adding…' : 'Add department'}
            </Button>
          </form>
        </CardContent>
      </Card>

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

      {loadError ? (
        <ErrorState
          error={loadError}
          title="Departments could not be loaded"
          onRetry={() => setRefreshTick((tick) => tick + 1)}
        />
      ) : (
        <DataTable
          caption="Municipal departments"
          columns={columns}
          rows={items}
          getRowId={(dept) => dept.id}
          loading={loading}
          emptyTitle="No departments defined"
          emptyDescription="Create your first municipal department above."
        />
      )}

      <Dialog open={Boolean(renameTarget)} onOpenChange={(open) => !open && setRenameTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Rename department</DialogTitle>
            <DialogDescription>Work orders and officers stay with it.</DialogDescription>
          </DialogHeader>
          <form onSubmit={handleRename} noValidate className="flex flex-col gap-4">
            <TextField
              label="Department name"
              maxLength={200}
              value={newName}
              onChange={(event) => setNewName(event.target.value)}
              error={renameError}
              required
            />
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setRenameTarget(null)}>
                Cancel
              </Button>
              <Button type="submit">Save name</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function ResponsibilitiesTab() {
  const [refreshTick, setRefreshTick] = useState(0)
  const [result, setResult] = useState({ key: null, data: null, error: null })
  const [categoryId, setCategoryId] = useState('')
  const [departmentId, setDepartmentId] = useState('')
  const [actionError, setActionError] = useState(null)
  const [saving, setSaving] = useState(false)

  const requestKey = `resp:${refreshTick}`

  useEffect(() => {
    let active = true
    Promise.all([listResponsibilities(), listAdminCategories(), listAdminDepartments()])
      .then(([rows, categories, departments]) => {
        if (active)
          setResult({ key: requestKey, data: { rows, categories, departments }, error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, data: null, error })
      })
    return () => {
      active = false
    }
  }, [requestKey])

  // The last list stays on screen while a change reloads it.
  const { data, error } = result

  if (error) {
    return (
      <ErrorState
        error={error}
        title="Responsibilities could not be loaded"
        onRetry={() => setRefreshTick((tick) => tick + 1)}
      />
    )
  }
  if (!data) return <LoadingState label="Loading responsibilities" />

  const names = (items) => new Map(items.map((item) => [item.id, item.name]))
  const categoryNames = names(data.categories)
  const departmentNames = names(data.departments)
  const options = (items) =>
    items
      .filter((item) => item.is_active)
      .map((item) => ({ value: String(item.id), label: item.name }))

  async function run(action) {
    setActionError(null)
    setSaving(true)
    try {
      await action()
      setRefreshTick((tick) => tick + 1)
    } catch (err) {
      setActionError(Object.values(err.fields ?? {})[0] ?? err.message)
    } finally {
      setSaving(false)
    }
  }

  function handleAdd(event) {
    event.preventDefault()
    if (!categoryId || !departmentId) {
      setActionError('Choose a category and a department.')
      return
    }
    run(() =>
      createResponsibility({
        category_id: Number(categoryId),
        department_id: Number(departmentId),
      }),
    )
  }

  const columns = [
    { key: 'category', header: 'Category', cell: (row) => categoryNames.get(row.category_id) },
    {
      key: 'department',
      header: 'Department',
      cell: (row) => departmentNames.get(row.department_id),
    },
    {
      key: 'area',
      header: 'Area',
      cell: (row) => (row.area_id ? `Area #${row.area_id}` : 'Everywhere'),
    },
    { key: 'status', header: 'Status', cell: (row) => (row.is_active ? 'Active' : 'Inactive') },
    {
      key: 'actions',
      header: 'Actions',
      className: 'text-right',
      cell: (row) => (
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={saving}
          onClick={() => run(() => updateResponsibility(row.id, { is_active: !row.is_active }))}
        >
          {row.is_active ? 'Deactivate' : 'Activate'}
        </Button>
      ),
    },
  ]

  return (
    <div className="flex flex-col gap-6">
      <form onSubmit={handleAdd} noValidate className="grid items-end gap-4 sm:grid-cols-3">
        <SelectField
          label="Category"
          options={options(data.categories)}
          value={categoryId}
          onValueChange={setCategoryId}
        />
        <SelectField
          label="Handled by"
          options={options(data.departments)}
          value={departmentId}
          onValueChange={setDepartmentId}
        />
        <Button type="submit" disabled={saving}>
          Add responsibility
        </Button>
      </form>
      {actionError ? (
        <Alert variant="danger" role="alert">
          <CircleAlertIcon aria-hidden="true" />
          <AlertDescription>{actionError}</AlertDescription>
        </Alert>
      ) : null}
      <DataTable
        caption="Which department handles which category"
        columns={columns}
        rows={data.rows}
        getRowId={(row) => row.id}
        emptyTitle="No responsibilities yet"
        emptyDescription="Complaints go to staff review until their category has a department."
      />
    </div>
  )
}

function ConfigKindCard({ kind, activeVersion, onPublished }) {
  const meta = CONFIG_META[kind]
  const initialJson = JSON.stringify(activeVersion?.content ?? meta.fallback, null, 2)
  const [draftJson, setDraftJson] = useState(initialJson)
  const [note, setNote] = useState('')
  const [jsonError, setJsonError] = useState(null)
  const [publishError, setPublishError] = useState(null)
  const [publishSuccess, setPublishSuccess] = useState(null)
  const [publishing, setPublishing] = useState(false)

  const [historyOpen, setHistoryOpen] = useState(false)
  const [versions, setVersions] = useState(null)
  const [loadingVersions, setLoadingVersions] = useState(false)

  async function handlePublish(event) {
    event.preventDefault()
    setJsonError(null)
    setPublishError(null)
    setPublishSuccess(null)

    let parsed
    try {
      parsed = JSON.parse(draftJson)
    } catch (err) {
      setJsonError(`Invalid JSON: ${err.message}`)
      return
    }
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      setJsonError('Configuration content must be a JSON object.')
      return
    }

    setPublishing(true)
    try {
      const created = await publishConfig(kind, {
        content: parsed,
        note: note.trim() || null,
      })
      setNote('')
      setPublishSuccess(`Published ${kind} configuration version v${created.version}.`)
      setVersions(null)
      onPublished()
    } catch (err) {
      setPublishError(err.message || `Could not publish ${kind} configuration.`)
    } finally {
      setPublishing(false)
    }
  }

  async function toggleHistory() {
    const nextOpen = !historyOpen
    setHistoryOpen(nextOpen)
    if (nextOpen && versions === null) {
      setLoadingVersions(true)
      try {
        const list = await listConfigVersions(kind)
        setVersions(Array.isArray(list) ? list : [])
      } catch {
        setVersions([])
      } finally {
        setLoadingVersions(false)
      }
    }
  }

  const textareaId = `config-json-${kind}`

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-lg">
              <SlidersHorizontalIcon aria-hidden="true" className="size-4 text-primary" />
              {meta.title}
            </CardTitle>
            <CardDescription>{meta.description}</CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {activeVersion ? (
              <Badge variant="default">Active v{activeVersion.version}</Badge>
            ) : (
              <Badge variant="outline">Not published yet</Badge>
            )}
            {activeVersion?.is_sample ? (
              <Badge className="bg-tone-warning text-tone-warning-foreground">
                Sample defaults
              </Badge>
            ) : null}
          </div>
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {publishError ? (
          <Alert variant="danger" role="alert">
            <CircleAlertIcon aria-hidden="true" />
            <AlertDescription>{publishError}</AlertDescription>
          </Alert>
        ) : null}
        {publishSuccess ? (
          <Alert variant="success" role="status">
            <CheckCircle2Icon aria-hidden="true" />
            <AlertDescription>{publishSuccess}</AlertDescription>
          </Alert>
        ) : null}

        <form onSubmit={handlePublish} noValidate className="flex flex-col gap-4">
          <Field data-invalid={jsonError ? true : undefined}>
            <FieldLabel htmlFor={textareaId}>Configuration JSON</FieldLabel>
            <Textarea
              id={textareaId}
              rows={10}
              value={draftJson}
              onChange={(event) => {
                setDraftJson(event.target.value)
                setJsonError(null)
              }}
              className="font-mono text-xs"
              aria-invalid={jsonError ? true : undefined}
              aria-describedby={`${textareaId}-hint`}
            />
            <FieldDescription id={`${textareaId}-hint`}>
              Publishing creates an immutable new version so earlier workflow runs stay traceable.
            </FieldDescription>
            {jsonError ? <FieldError>{jsonError}</FieldError> : null}
          </Field>

          <TextField
            label="Change note (optional)"
            name={`config-note-${kind}`}
            maxLength={500}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            placeholder="Describe why this version is being published"
          />

          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={publishing}>
              {publishing ? <Spinner aria-hidden="true" role="presentation" /> : null}
              {publishing ? 'Publishing…' : 'Publish new version'}
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={toggleHistory}>
              {historyOpen ? 'Hide version history' : 'View version history'}
            </Button>
          </div>
        </form>

        {historyOpen ? (
          <div className="rounded-lg border bg-muted/20 p-3">
            <h3 className="mb-2 text-sm font-medium">Version history</h3>
            {loadingVersions ? (
              <LoadingState label={`Loading ${kind} versions`} />
            ) : !versions || versions.length === 0 ? (
              <p className="text-sm text-muted-foreground">No published versions yet.</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {versions.map((ver) => (
                  <li key={ver.id} className="rounded-md border bg-card p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold">v{ver.version}</span>
                        {ver.is_active ? <Badge variant="default">Active</Badge> : null}
                        {ver.is_sample ? <Badge variant="outline">Sample</Badge> : null}
                      </div>
                      <span className="text-muted-foreground">
                        {ver.created_at ? formatDateTime(ver.created_at) : ''}
                      </span>
                    </div>
                    {ver.note ? <p className="mt-1 text-muted-foreground">{ver.note}</p> : null}
                    <pre className="mt-2 overflow-x-auto rounded bg-muted/40 p-2 font-mono text-[11px]">
                      {JSON.stringify(ver.content, null, 2)}
                    </pre>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : null}
      </CardContent>
    </Card>
  )
}

function ConfigTab() {
  const [refreshTick, setRefreshTick] = useState(0)
  const [result, setResult] = useState({ key: null, data: null, error: null })

  const requestKey = `config:${refreshTick}`

  useEffect(() => {
    let active = true
    listAdminConfig()
      .then((data) => {
        if (active) setResult({ key: requestKey, data, error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, data: null, error })
      })
    return () => {
      active = false
    }
  }, [requestKey])

  const loading = result.key !== requestKey
  const data = result.key === requestKey ? result.data : null
  const error = result.key === requestKey ? result.error : null

  if (error) {
    return (
      <ErrorState
        error={error}
        title="Configuration could not be loaded"
        onRetry={() => setRefreshTick((tick) => tick + 1)}
      />
    )
  }

  if (loading && !data) {
    return <LoadingState label="Loading versioned configuration" />
  }

  if (!data) {
    return (
      <EmptyState
        title="No configuration found"
        description="Publish an initial version below for scoring, review, or duplicate settings."
      />
    )
  }

  return (
    <div className="flex flex-col gap-6">
      {CONFIG_KINDS.map((kind) => {
        const activeVersion = data[kind] ?? null
        return (
          <ConfigKindCard
            key={`${kind}:${activeVersion?.version ?? 'none'}`}
            kind={kind}
            activeVersion={activeVersion}
            onPublished={() => setRefreshTick((tick) => tick + 1)}
          />
        )
      })}
    </div>
  )
}

export default function AdminReferencePage() {
  usePageTitle('Reference & configuration')
  const [activeTab, setActiveTab] = useState('categories')

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Link to="/admin" className="text-sm text-primary underline underline-offset-4">
          Back to administration
        </Link>
        <h1 className="mt-2 text-2xl">Categories, departments &amp; configuration</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Maintain complaint categories, municipal departments, and versioned scoring, review, and
          duplicate thresholds.
        </p>
      </div>

      <div
        role="group"
        aria-label="Reference and configuration sections"
        className="flex flex-wrap gap-2 border-b pb-3"
      >
        {TABS.map((tab) => {
          const selected = activeTab === tab.id
          return (
            <Button
              key={tab.id}
              type="button"
              aria-pressed={selected}
              variant={selected ? 'default' : 'outline'}
              onClick={() => setActiveTab(tab.id)}
            >
              {tab.label}
            </Button>
          )
        })}
      </div>

      {activeTab === 'categories' ? <CategoriesTab /> : null}
      {activeTab === 'departments' ? <DepartmentsTab /> : null}
      {activeTab === 'responsibilities' ? <ResponsibilitiesTab /> : null}
      {activeTab === 'config' ? <ConfigTab /> : null}
    </div>
  )
}
