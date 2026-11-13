import { http } from './index'

/** 代码感知（进度感知）接口封装。契约见 docs/05 任务书。 */
export const bindRepo = (teamId, repoUrl) =>
  http.post(`/progress/${teamId}/repo`, { repo_url: repoUrl })

export const refreshProgress = (teamId, source = 'zip', requestKey) =>
  http.post(`/progress/${teamId}/refresh`, { source, request_key: requestKey }, {timeout: 310000})

export const uploadArchive = (teamId, form) => http.post(`/progress/${teamId}/archives`, form, {timeout: 120000})

export const getProgress = (teamId, limit = 30, requestKey) =>
  http.get(`/progress/${teamId}`, { params: { limit, request_key: requestKey } })
