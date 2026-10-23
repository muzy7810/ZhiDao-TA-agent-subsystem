import { http } from './index'
export const workflows = {
  users: (params) => http.get('/admin/users', { params }),
  createUser: (body) => http.post('/admin/users', body),
  patchUser: (id, body) => http.patch('/admin/users/' + id, body),
  resetPassword: (id, password) =>
    http.post('/admin/users/' + id + '/reset-password', { password }),
  logs: (page) => http.get('/admin/logs', { params: { page } }),
  requests: () => http.get('/plan/requests'),
  review: (id, decision, reason) =>
    http.post('/plan/requests/' + id + '/review', { decision, reason }),
  bulk: (body) => http.post('/plan/tasks/bulk', body),
  importDocument: (file) => {
    const data = new FormData()
    data.append('file', file)
    return http.post('/taskbooks/import', data)
  },
  dispatch: (body) => http.post('/agent/dispatch', body),
}
