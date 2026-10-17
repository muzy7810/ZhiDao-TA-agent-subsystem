import { http } from './index'

export const listManagePersonas = () => http.get('/personas/manage')
export const updatePersona = (roleCode, data) => http.put(`/personas/manage/${roleCode}`, data)
export const testPersona = (roleCode, data) => http.post(`/personas/manage/${roleCode}/test`, data)
