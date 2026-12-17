import { apiClient } from './client'

/** Lists work orders visible to the signed-in officer/staff/admin. */
export async function listWorkOrders({ status, priority, sort, page = 1, pageSize = 20 } = {}) {
  const params = { page, page_size: pageSize }
  if (status && status !== 'ALL') {
    params.status = status
  }
  if (priority && priority !== 'ALL') {
    params.priority_level = priority
  }
  if (sort) {
    params.sort = sort
  }
  const { data } = await apiClient.get('/work-orders', { params })
  return data
}

/** Fetches full detail for a single work order, including complaint context, files, notes, and citations. */
export async function getWorkOrder(id) {
  const { data } = await apiClient.get(`/work-orders/${id}`)
  return data
}

/** Transitions an OPEN work order to IN_PROGRESS. */
export async function startWorkOrder(id) {
  const { data } = await apiClient.post(`/work-orders/${id}/start`)
  return data
}

/** Adds an internal or public note to a work order. */
export async function addWorkOrderNote(id, { body, visibility = 'internal' }) {
  const { data } = await apiClient.post(`/work-orders/${id}/notes`, { body, visibility })
  return data
}

/**
 * Completes an IN_PROGRESS work order with a required resolution note and optional completion photo.
 */
export async function completeWorkOrder(id, { resolutionNote, photo = null }) {
  const form = new FormData()
  form.append('resolution_note', resolutionNote ?? '')
  if (photo) {
    form.append('photo', photo)
  }
  const { data } = await apiClient.post(`/work-orders/${id}/complete`, form, {
    timeout: 120000,
  })
  return data
}

/** Returns an OPEN or IN_PROGRESS work order back to staff review with a required reason. */
export async function returnWorkOrder(id, { reason }) {
  const { data } = await apiClient.post(`/work-orders/${id}/return`, { reason })
  return data
}

/** Citizen confirms resolution and closes a RESOLVED complaint. */
export async function closeComplaint(complaintId, { note } = {}) {
  const payload = note?.trim() ? { note: note.trim() } : {}
  const { data } = await apiClient.post(`/complaints/${complaintId}/close`, payload)
  return data
}

/** Citizen requests reopening of a RESOLVED complaint with a required reason. */
export async function reopenComplaint(complaintId, { reason }) {
  const { data } = await apiClient.post(`/complaints/${complaintId}/reopen`, { reason })
  return data
}

/** Citizen submits a 1-5 star rating and optional comment on a RESOLVED or CLOSED complaint. */
export async function submitFeedback(complaintId, { rating, comment } = {}) {
  const payload = { rating: Number(rating) }
  if (comment?.trim()) {
    payload.comment = comment.trim()
  }
  const { data } = await apiClient.post(`/complaints/${complaintId}/feedback`, payload)
  return data
}

/** Fetches any existing citizen feedback submitted for a complaint. */
export async function getFeedback(complaintId) {
  const { data } = await apiClient.get(`/complaints/${complaintId}/feedback`)
  return data
}

/** Staff/Admin override complaint fields (category, priority, department) with a required reason. */
export async function overrideComplaint(complaintId, payload) {
  const { data } = await apiClient.post(`/complaints/${complaintId}/override`, payload)
  return data
}

/** Staff/Admin manually assign a complaint to a department work order. */
export async function manualAssignComplaint(complaintId, payload) {
  const { data } = await apiClient.post(`/complaints/${complaintId}/manual-assign`, payload)
  return data
}

/** Records scoring factors the department checked on site. */
export async function recordSiteInspection(id, ratings) {
  const { data } = await apiClient.post(`/work-orders/${id}/inspection`, { ratings })
  return data
}
