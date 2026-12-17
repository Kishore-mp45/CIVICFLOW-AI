import { ClipboardCheckIcon } from 'lucide-react'
import { useState } from 'react'

import { recordSiteInspection } from '@/api/workOrders'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { FactorFields } from '@/features/priority/FactorFields'
import { ratedOnly } from '@/utils/priority'

/** The department records what it found on site; the server recalculates the priority. */
export function SiteInspectionCard({ workOrderId, names, onRecorded }) {
  const [values, setValues] = useState({})
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)
  const ratings = ratedOnly(values)

  async function handleSubmit(event) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await recordSiteInspection(workOrderId, ratings)
      onRecorded()
    } catch (err) {
      setError(err.fields?.ratings ?? err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Site inspection needed</CardTitle>
        <CardDescription>
          The priority is provisional. Check these on site; the score is recalculated when you save.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          {error ? (
            <Alert variant="danger" role="alert">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}
          <FactorFields names={names} values={values} onChange={setValues} />
          <div>
            <Button type="submit" disabled={saving || Object.keys(ratings).length === 0}>
              <ClipboardCheckIcon aria-hidden="true" data-icon="inline-start" />
              {saving ? 'Saving…' : 'Save findings'}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}
