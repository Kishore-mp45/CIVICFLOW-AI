import { apiClient } from './client'

/** Lists all policy documents and their versions for administrators. */
export async function listPolicies() {
  const { data } = await apiClient.get('/admin/policies')
  return data
}

/** Uploads a new policy document or a new version of an existing document. */
export async function uploadPolicy({ title, versionLabel, file }) {
  const form = new FormData()
  form.append('title', title)
  form.append('version_label', versionLabel)
  form.append('file', file)
  const { data } = await apiClient.post('/admin/policies', form, {
    timeout: 120000, // policy PDFs can be large and slow on slower connections
  })
  return data
}

/** Activates an indexed policy version (and deactivates any prior active version). */
export async function activatePolicyVersion(versionId) {
  const { data } = await apiClient.post(`/admin/policies/versions/${versionId}/activate`)
  return data
}

/** Withdraws an active version so the AI agents stop citing it. */
export async function deactivatePolicyVersion(versionId) {
  const { data } = await apiClient.post(`/admin/policies/versions/${versionId}/deactivate`)
  return data
}

/** Re-queues indexing for a failed or uploaded policy version. */
export async function reindexPolicyVersion(versionId) {
  const { data } = await apiClient.post(`/admin/policies/versions/${versionId}/reindex`)
  return data
}

/** Fetches the full cited passage and metadata for a policy chunk. */
export async function getCitationSource(chunkId) {
  const { data } = await apiClient.get(`/policies/citations/${chunkId}`)
  return data
}
