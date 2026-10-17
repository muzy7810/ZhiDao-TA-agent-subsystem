import { http } from './index'

export const getAdminStats = () => http.get('/admin/stats')
