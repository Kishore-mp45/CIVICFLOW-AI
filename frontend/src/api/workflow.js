import { apiClient } from './client'

export const PIPELINE_STAGES_META = [
  {
    agent: 'complaint',
    step_number: 1,
    title: '1. Complaint Agent',
    shortTitle: 'Complaint Agent',
    description: 'Classifies category, extracts key facts, and flags safety hazards.',
  },
  {
    agent: 'verification',
    step_number: 2,
    title: '2. Verification Agent',
    shortTitle: 'Verification Agent',
    description: 'Validates completeness, GIS jurisdiction, and nearby duplicates.',
  },
  {
    agent: 'prioritization',
    step_number: 3,
    title: '3. Prioritization Agent',
    shortTitle: 'Prioritization Agent',
    description: 'Scores severity and urgency factors from policy thresholds.',
  },
  {
    agent: 'department',
    step_number: 4,
    title: '4. Department Agent',
    shortTitle: 'Department Agent',
    description: 'Routes to the responsible municipal department with policy RAG.',
  },
  {
    agent: 'resolution',
    step_number: 5,
    title: '5. Resolution Agent',
    shortTitle: 'Resolution Agent',
    description: 'Generates the work order draft and AI-suggested field actions.',
  },
]

/** Lists recent workflow runs across visible complaints, newest first. */
export async function listWorkflowRuns(params = {}) {
  const { data } = await apiClient.get('/workflow/runs', { params })
  return data
}

/** Fetches the ordered 5-agent sequential trace for a specific complaint. */
export async function getComplaintWorkflowTrace(complaintId) {
  const { data } = await apiClient.get(`/workflow/complaints/${complaintId}/trace`)
  return data
}

/** Runs or simulates the sequential 5-agent pipeline on a complaint for live demonstration. */
export async function simulateComplaintPipeline(complaintId) {
  const { data } = await apiClient.post(`/workflow/complaints/${complaintId}/simulate`)
  return data
}
