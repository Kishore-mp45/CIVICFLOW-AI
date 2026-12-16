import { apiClient } from './client'

/** Lists review tasks for Municipal Staff and Admin, hazard-first then oldest first. */
export async function listReviews({ status = 'open', page = 1, pageSize = 20 } = {}) {
  const params = { page, page_size: pageSize }
  if (status) params.status = status
  const { data } = await apiClient.get('/reviews', { params })
  return data
}

/** Fetches full review task context: complaint, evidence, extractions, AI outputs, citations, and reference options. */
export async function getReviewDetail(reviewId) {
  const { data } = await apiClient.get(`/reviews/${reviewId}`)
  return data
}

/** Submits a staff/admin review decision for an open review task. */
export async function submitReviewDecision(reviewId, payload) {
  const { data } = await apiClient.post(`/reviews/${reviewId}/decision`, payload)
  return data
}
