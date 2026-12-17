import { priorityLabel } from '@/utils/priority'
import { CircleAlertIcon } from 'lucide-react'
import { useEffect, useId, useState } from 'react'

import { fetchCategories } from '@/api/complaints'
import { closeComplaint, overrideComplaint } from '@/api/workOrders'
import { SelectField } from '@/components/common/SelectField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldError, FieldLabel } from '@/components/ui/field'
import { Spinner } from '@/components/ui/spinner'
import { Textarea } from '@/components/ui/textarea'

const PRIORITIES = [
  { value: 'low', label: priorityLabel('low') },
  { value: 'medium', label: priorityLabel('medium') },
  { value: 'high', label: priorityLabel('high') },
  { value: 'critical', label: priorityLabel('critical') },
]

const FINAL_STATUSES = ['CLOSED', 'REJECTED', 'DUPLICATE', 'WITHDRAWN']

function toOptions(items) {
  return items.map((item) => ({ value: String(item.id), label: item.name }))
}

/** What Municipal Staff and Admins can change on a work order, and closing a resolved complaint. */
export function StaffActionsCard({ workOrder, complaint, onChanged }) {
  const reasonId = useId()
  const [categories, setCategories] = useState([])
  const [priority, setPriority] = useState(workOrder.priority_level ?? '')
  const [department, setDepartment] = useState(String(workOrder.department_id ?? ''))
  const [category, setCategory] = useState(String(complaint?.category?.id ?? ''))
  const [reason, setReason] = useState('')
  const [reasonError, setReasonError] = useState(null)
  const [error, setError] = useState(null)
  const [pending, setPending] = useState(false)

  useEffect(() => {
    let active = true
    fetchCategories()
      .then((items) => {
        if (active) setCategories(items)
      })
      .catch(() => {
        // The category can stay as it is; the other fields still work.
      })
    return () => {
      active = false
    }
  }, [])

  const isActive = workOrder.status === 'OPEN' || workOrder.status === 'IN_PROGRESS'
  if (FINAL_STATUSES.includes(complaint?.status)) return null

  async function run(action, message) {
    setError(null)
    setPending(true)
    try {
      await action()
      setReason('')
      onChanged(message)
    } catch (err) {
      setError(Object.values(err.fields ?? {})[0] ?? err.message)
    } finally {
      setPending(false)
    }
  }

  function handleSave(event) {
    event.preventDefault()
    const changes = {}
    if (priority && priority !== workOrder.priority_level) changes.priority_level = priority
    if (isActive && department !== String(workOrder.department_id)) {
      changes.department_id = Number(department)
    }
    if (category && category !== String(complaint?.category?.id ?? '')) {
      changes.category_id = Number(category)
    }
    if (Object.keys(changes).length === 0) {
      setError('Change at least one value before saving.')
      return
    }
    if (!reason.trim()) {
      setReasonError('Enter a reason for this change.')
      return
    }
    run(
      () => overrideComplaint(complaint.id, { ...changes, reason: reason.trim() }),
      'Change saved.',
    )
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg">Staff actions</CardTitle>
        <CardDescription>
          Every change needs a reason and is recorded. The values calculated by AI are kept.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {error ? (
          <Alert variant="danger" role="alert">
            <CircleAlertIcon aria-hidden="true" />
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}

        <form onSubmit={handleSave} noValidate className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <SelectField
              label="Priority"
              options={PRIORITIES}
              value={priority}
              onValueChange={setPriority}
              disabled={pending}
            />
            <SelectField
              label="Department"
              options={toOptions(workOrder.available_departments ?? [])}
              value={department}
              onValueChange={setDepartment}
              disabled={pending || !isActive}
              description={isActive ? undefined : 'No open work order to move.'}
            />
            <SelectField
              label="Category"
              options={toOptions(categories)}
              value={category}
              onValueChange={setCategory}
              disabled={pending}
            />
          </div>
          <Field data-invalid={reasonError ? true : undefined}>
            <FieldLabel htmlFor={reasonId}>Reason for the change</FieldLabel>
            <Textarea
              id={reasonId}
              rows={2}
              maxLength={2000}
              value={reason}
              disabled={pending}
              onChange={(event) => {
                setReason(event.target.value)
                setReasonError(null)
              }}
              aria-invalid={reasonError ? true : undefined}
            />
            {reasonError ? <FieldError>{reasonError}</FieldError> : null}
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={pending}>
              {pending ? <Spinner aria-hidden="true" role="presentation" /> : null}
              Save change
            </Button>
            {complaint?.status === 'RESOLVED' ? (
              <Button
                type="button"
                variant="outline"
                disabled={pending}
                onClick={() => run(() => closeComplaint(complaint.id), 'Complaint closed.')}
              >
                Close complaint
              </Button>
            ) : null}
          </div>
        </form>
      </CardContent>
    </Card>
  )
}
