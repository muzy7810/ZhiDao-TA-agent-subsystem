import { http } from './index'

export const searchFaq = (params) => http.get('/faq', { params })
export const faqStats = () => http.get('/faq/stats')
export const faqCandidates = () => http.get('/faq/candidates')
export const createFaq = (data) => http.post('/faq', data)
export const confirmFaq = (id, data) => http.post(`/faq/${id}/confirm`, data)
export const patchFaq = (id, data) => http.patch(`/faq/${id}`, data)
export const dashboardTeams = () => http.get('/dashboard/teams')
