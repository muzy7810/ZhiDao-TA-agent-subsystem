import axios from 'axios'

export const http = axios.create({ baseURL: '/api/v1', timeout: 30000 })

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (resp) => resp,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
      localStorage.removeItem('mustChangePassword')
      if (location.pathname !== '/login') location.href = '/login'
    }
    return Promise.reject(err)
  },
)

const detail = (e, fallback) => {
  const value = e?.response?.data?.detail
  return typeof value === 'string' ? value : (Array.isArray(value) ? '请检查输入内容、长度与必填字段' : fallback)
}

export const api = {
  getEntryOptions: () => http.get('/auth/entry-options'),
  demoLogin: (roleKey) => http.post('/auth/demo-login', { role_key: roleKey }),
  login: (data) => http.post('/auth/login', data),
  changePassword: (data) => http.post('/auth/change-password', data),
  getMyTeam: () => http.get('/teams/my'),
  getChatReceipt: (key) => http.get(`/agent/chat/receipts/${key}`),
  getPersonas: () => http.get('/personas'),
  listSessions: (includeArchived = true, keyword = '') =>
    http.get('/sessions', {
      params: { include_archived: includeArchived, ...(keyword.trim() ? { keyword: keyword.trim() } : {}) },
    }),
  getMessages: (sessionId) => http.get(`/sessions/${sessionId}/messages`),
  patchSession: (sessionId, data) => http.patch(`/sessions/${sessionId}`, data),
  listTeams: () => http.get('/teams'),
  downloadTeamTemplate: () => http.get('/teams/import-template', { responseType: 'blob' }),
  importTeams: (formData) =>
    http.post('/teams/import', formData, { headers: { 'Content-Type': 'multipart/form-data' } }),
  createTaskBook: (data) => http.post('/taskbooks', data),
  listTaskBooks: () => http.get('/taskbooks'),
  listTeamTaskBooks: (teamId) => http.get('/taskbooks', { params: { team_id: teamId } }),
  getPlan: (version) => http.get('/plan', { params: version ? { version } : {} }),
  generatePlan: (taskBookId) => http.post('/plan/generate', { task_book_id: taskBookId, mode:"auto" }, {timeout:180000}),
  createTask: (data) => http.post('/plan/tasks', data),
  patchTask: (id, data, revision) => http.patch(`/plan/tasks/${id}`, data, { headers: { "X-Task-Revision": revision } }),
  deleteTask: (id, revision) => http.delete(`/plan/tasks/${id}`, { headers: { "X-Task-Revision": revision } }),
  updateMySkills: (tags) => http.patch('/teams/my/skills', { skill_tags: tags }),
}

export { detail }
