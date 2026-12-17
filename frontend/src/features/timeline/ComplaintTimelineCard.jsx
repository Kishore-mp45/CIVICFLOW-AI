import { RefreshCwIcon } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'

import { getComplaint, getTimeline } from '@/api/complaints'
import { getComplaintWorkflowTrace } from '@/api/workflow'
import { ErrorState, LoadingState } from '@/components/common/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { usePolling } from '@/hooks/usePolling'
import { mergeAgentSteps } from '@/utils/timeline'

import { ComplaintTimeline } from './ComplaintTimeline'

const REFRESH_MS = 15000
const FINISHED = ['CLOSED', 'REJECTED', 'DUPLICATE', 'WITHDRAWN']

/**
 * A timeline that loads and refreshes itself, for pages that do not already hold the
 * complaint (staff review and work order pages). Uses the same two endpoints as the citizen page.
 */
export function ComplaintTimelineCard({ complaintId, includeAgentSteps = false }) {
  const [state, setState] = useState({ events: null, files: [], status: null, error: null })

  const load = useCallback(async () => {
    try {
      const [complaint, events, trace] = await Promise.all([
        getComplaint(complaintId),
        getTimeline(complaintId),
        // The AI steps are a bonus: if they cannot be read, the recorded events still show.
        includeAgentSteps ? getComplaintWorkflowTrace(complaintId).catch(() => null) : null,
      ])
      setState({
        events: mergeAgentSteps(events, trace),
        files: complaint.files ?? [],
        status: complaint.status,
        error: null,
      })
    } catch (error) {
      setState((prev) => ({ ...prev, error }))
    }
  }, [complaintId, includeAgentSteps])

  useEffect(() => {
    // Fetching when the card appears is the intended use of this effect.
    if (complaintId) load()
  }, [complaintId, load])

  usePolling(load, REFRESH_MS, Boolean(complaintId) && !FINISHED.includes(state.status))

  if (!complaintId) return null

  return (
    <Card aria-labelledby="timeline-heading">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle id="timeline-heading" className="text-lg">
            Complaint timeline
          </CardTitle>
          <Button type="button" variant="outline" size="sm" onClick={load}>
            <RefreshCwIcon aria-hidden="true" data-icon="inline-start" />
            Refresh
          </Button>
        </div>
        <CardDescription>
          Updates every {REFRESH_MS / 1000} seconds while this complaint is open.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {state.events === null && state.error ? (
          <ErrorState error={state.error} title="The timeline could not be loaded" onRetry={load} />
        ) : state.events === null ? (
          <LoadingState label="Loading timeline" />
        ) : (
          <ComplaintTimeline events={state.events} files={state.files} />
        )}
      </CardContent>
    </Card>
  )
}
