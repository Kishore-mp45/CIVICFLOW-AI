import { apiClient } from './client'

/** Active categories a complaint can be filed under. */
export async function fetchCategories() {
  const { data } = await apiClient.get('/categories')
  return data
}

/**
 * Sends a new complaint. `idempotencyKey` stays the same when the same form is sent again,
 * so a double click or a retry after a bad connection cannot create two complaints.
 */
export async function submitComplaint({ fields, files }, idempotencyKey) {
  const form = new FormData()
  Object.entries(fields).forEach(([name, value]) => {
    if (value !== null && value !== undefined && value !== '') form.append(name, value)
  })
  files.forEach((file) => form.append('files', file))
  const { data } = await apiClient.post('/complaints', form, {
    headers: { 'Idempotency-Key': idempotencyKey },
    timeout: 120000, // uploads can be slow on a mobile connection
  })
  return data
}

export async function listComplaints({ page = 1, pageSize = 20 } = {}) {
  const { data } = await apiClient.get('/complaints', { params: { page, page_size: pageSize } })
  return data
}

export async function getComplaint(id) {
  const { data } = await apiClient.get(`/complaints/${id}`)
  return data
}

export async function getTimeline(id) {
  const { data } = await apiClient.get(`/complaints/${id}/timeline`)
  return data
}

export async function withdrawComplaint(id) {
  const { data } = await apiClient.post(`/complaints/${id}/withdraw`)
  return data
}

/**
 * Sends the citizen's reply and optional supporting files for an open information request.
 */
export async function replyToInformationRequest(complaintId, { reply, files = [] }) {
  const form = new FormData()
  form.append('reply', reply ?? '')
  for (const file of files ?? []) {
    form.append('files', file)
  }
  const { data } = await apiClient.post(`/complaints/${complaintId}/information-reply`, form, {
    timeout: 120000, // uploads can be slow on a mobile connection
  })
  return data
}

export const fileUrl = (id) => `/api/v1/files/${id}`
