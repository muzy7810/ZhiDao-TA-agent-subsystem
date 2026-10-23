import { http } from './index'

export const uploadTaskbook = (form) => http.post('/taskbooks/upload', form, { timeout: 120000 })
export const saveSchedule = (id, body) => http.put('/progress/' + id + '/schedule', body)
export const modelStatus = (id) => http.get('/progress/' + id + '/model')
export const testModel = (id) => http.post('/progress/' + id + '/model/test', null, { timeout: 310000 })
