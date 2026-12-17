import { apiClient } from './client'

function compactParams(entries) {
  const params = {}
  for (const [key, value] of Object.entries(entries)) {
    if (value !== undefined && value !== null && value !== '') {
      params[key] = value
    }
  }
  return params
}

/** Fetches role-scoped dashboard analytics with optional ISO date bounds. */
export async function getDashboardAnalytics({ dateFrom, dateTo } = {}) {
  const params = compactParams({ date_from: dateFrom, date_to: dateTo })
  const { data } = await apiClient.get('/analytics/dashboard', { params })
  return data
}

/** Fetches GeoJSON FeatureCollection of complaints (no citizen PII). */
export async function getComplaintMapGeoJson({
  status,
  categoryId,
  priorityLevel,
  minLat,
  minLon,
  maxLat,
  maxLon,
  dateFrom,
  dateTo,
  limit,
} = {}) {
  const params = compactParams({
    status,
    category_id: categoryId,
    priority_level: priorityLevel,
    min_lat: minLat,
    min_lon: minLon,
    max_lat: maxLat,
    max_lon: maxLon,
    date_from: dateFrom,
    date_to: dateTo,
    limit,
  })
  const { data } = await apiClient.get('/geo/complaints', { params })
  return data
}

/** Lists notifications belonging to the currently signed-in user. */
export async function listNotifications({ unreadOnly = false, page = 1, pageSize = 20 } = {}) {
  const params = compactParams({
    unread_only: unreadOnly ? true : undefined,
    page,
    page_size: pageSize,
  })
  const { data } = await apiClient.get('/notifications', { params })
  return data
}

/** Returns { unread_count } for the signed-in user. */
export async function getUnreadNotificationCount() {
  const { data } = await apiClient.get('/notifications/unread-count')
  return data
}

/** Marks one of the user's notifications as read. */
export async function markNotificationRead(id) {
  const { data } = await apiClient.post(`/notifications/${id}/read`)
  return data
}

/** Marks every unread notification of the signed-in user as read. Returns { updated }. */
export async function markAllNotificationsRead() {
  const { data } = await apiClient.post('/notifications/read-all')
  return data
}

/** Searches append-only administrative and workflow audit log entries. */
export async function listAuditLogs({
  complaintId,
  actorId,
  complaintReference,
  actorEmail,
  action,
  dateFrom,
  dateTo,
  page = 1,
  pageSize = 25,
} = {}) {
  const params = compactParams({
    complaint_id: complaintId,
    actor_id: actorId,
    complaint_reference: complaintReference,
    actor_email: actorEmail,
    action,
    date_from: dateFrom,
    date_to: dateTo,
    page,
    page_size: pageSize,
  })
  const { data } = await apiClient.get('/admin/audit', { params })
  return data
}

/** Lists user accounts for administrators. */
export async function listAdminUsers({ role, isActive, q, page = 1, pageSize = 25 } = {}) {
  const params = compactParams({
    role,
    is_active: isActive,
    q,
    page,
    page_size: pageSize,
  })
  const { data } = await apiClient.get('/admin/users', { params })
  return data
}

/** Creates a user account and returns the initial one-time password reset code. */
export async function createAdminUser(payload) {
  const { data } = await apiClient.post('/admin/users', payload)
  return data
}

/** Updates role, department, or active status for a user account. */
export async function updateAdminUser(userId, payload) {
  const { data } = await apiClient.patch(`/admin/users/${userId}`, payload)
  return data
}

/** Issues a single-use password reset code for an existing user. */
export async function issuePasswordReset(userId) {
  const { data } = await apiClient.post(`/admin/users/${userId}/reset-code`)
  return data
}

/** Lists all categories (active and inactive) for administrators. */
export async function listAdminCategories() {
  const { data } = await apiClient.get('/admin/categories')
  return data
}

/** Creates a new complaint category. */
export async function createCategory(payload) {
  const { data } = await apiClient.post('/admin/categories', payload)
  return data
}

/** Updates an existing complaint category. */
export async function updateCategory(id, payload) {
  const { data } = await apiClient.patch(`/admin/categories/${id}`, payload)
  return data
}

/** Lists all municipal departments for administrators. */
export async function listAdminDepartments() {
  const { data } = await apiClient.get('/admin/departments')
  return data
}

/** Creates a new municipal department. */
export async function createDepartment(payload) {
  const { data } = await apiClient.post('/admin/departments', payload)
  return data
}

/** Updates an existing municipal department. */
export async function updateDepartment(id, payload) {
  const { data } = await apiClient.patch(`/admin/departments/${id}`, payload)
  return data
}

/** Fetches the active configuration version for scoring, review, and duplicates. */
export async function listAdminConfig() {
  const { data } = await apiClient.get('/admin/config')
  return data
}

/** Lists all historical versions for a configuration kind. */
export async function listConfigVersions(kind) {
  const { data } = await apiClient.get(`/admin/config/${kind}/versions`)
  return data
}

/** Publishes a new version for a configuration kind (never mutates earlier versions). */
export async function publishConfig(kind, payload) {
  const { data } = await apiClient.post(`/admin/config/${kind}`, payload)
  return data
}

/** Lists which department handles which category (Admin). */
export async function listResponsibilities() {
  const { data } = await apiClient.get('/admin/department-responsibilities', {
    params: { include_inactive: true },
  })
  return data
}

/** Gives a department responsibility for a category. */
export async function createResponsibility(payload) {
  const { data } = await apiClient.post('/admin/department-responsibilities', payload)
  return data
}

/** Activates or deactivates a responsibility. */
export async function updateResponsibility(id, payload) {
  const { data } = await apiClient.patch(`/admin/department-responsibilities/${id}`, payload)
  return data
}
