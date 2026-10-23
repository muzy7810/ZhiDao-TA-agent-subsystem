import { http } from './index'

export const uploadTaskbook = (form) => http.post('/taskbooks/upload', form, { timeout: 120000 })
export const saveSchedule = (id, body) => http.put('/progress/' + id + '/schedule', body)
