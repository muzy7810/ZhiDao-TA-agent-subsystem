import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'

async function login(page, name = 'stu201') {
  await page.goto('/login')
  await page.getByPlaceholder('用户名（学号 / 工号）').fill(name)
  await page.getByPlaceholder('密码', { exact: true }).fill('Stu@1234')
  await page.getByRole('button', { name: /登\s*录/ }).click()
  await expect(page).toHaveURL(/\/home$/)
  const token = await page.evaluate(() => localStorage.getItem('token'))
  const headers = { Authorization: 'Bearer ' + token }
  return (method, path, options = {}) => page.request.fetch('/api/v1' + path, { method, headers, ...options })
}

async function upload(api, request) {
  const source = await request.get('http://127.0.0.1:18099/__fixture/source.zip')
  expect((await api('POST', '/progress/2/archives', { multipart: { file: {
    name: 'audit.zip', mimeType: 'application/zip', buffer: await source.body(),
  } } })).status()).toBe(201)
}

test('a repeated logical assessment must return its old receipt without replacing a newer snapshot', async ({ page, request }) => {
  const api = await login(page)
  await upload(api, request)
  const refresh = async (request_key, source = 'zip') => api('POST', '/progress/2/refresh', { data: { source, request_key } })
  const key = randomUUID()
  const first = await refresh(key)
  const newer = await refresh(randomUUID())
  const replay = await refresh(key)
  expect(first.ok() && newer.ok() && replay.ok()).toBe(true)
  const ids = await Promise.all([first, newer, replay].map(async r => (await r.json()).id))
  const state = await (await api('GET', '/progress/2')).json()
  const evidence = { ids, current: state.current.id, recent: state.history.slice(0, 3).map(s => s.id) }
  await test.info().attach('audit-refresh-state', { body: JSON.stringify(evidence), contentType: 'application/json' })
  console.log('AUDIT_REFRESH', JSON.stringify(evidence))
  expect(ids[1]).not.toBe(ids[0])
  expect(ids[2]).toBe(ids[0])
  expect(state.current.id).toBe(ids[1])
  expect((await refresh(key, 'git')).status()).toBe(409)
})

test('a stale browser cannot mutate a task from a superseded plan', async ({ page }) => {
  const api = await login(page)
  async function create(title) {
    const response = await api('POST', '/taskbooks', { data: {
      title, content: '# 验收项目\n\n### 第1周\n- 核对交付证据\n',
    } })
    expect(response.ok()).toBe(true)
    const book = await response.json()
    const plan = await api('POST', '/plan/generate', { data: { task_book_id: book.id, mode: 'taskbook' } })
    expect(plan.ok()).toBe(true)
    return plan.json()
  }
  const old = await create('第一次独立验收计划')
  const task = old.tasks[0]
  await page.goto('/plan')
  await expect(page.getByText(task.title, { exact: true })).toBeVisible()
  const current = await create('第二次独立验收计划')
  const write = await api('PATCH', '/plan/tasks/' + task.id, { data: { status: 'done' } })
  const read = async version => (await (await api('GET', '/plan?version=' + version)).json()).current.tasks[0].status
  const evidence = { status: write.status(), oldBefore: task.status, oldAfter: await read(old.version), current: await read(current.version) }
  await test.info().attach('audit-plan-state', { body: JSON.stringify(evidence), contentType: 'application/json' })
  await page.reload()
  await page.getByRole('combobox', { name: '规划版本' }).selectOption(String(old.version))
  await expect(page.getByText('正在查看历史规划 v' + old.version)).toBeVisible()
  const screenshot = process.env.ZHIDAO_AUDIT_SCREENSHOT
  if (screenshot) await page.screenshot({ path: screenshot, animations: 'disabled' })
  console.log('AUDIT_PLAN', JSON.stringify(evidence))
  expect(write.status()).toBe(409)
  expect(evidence.oldAfter).toBe(task.status)
  expect(evidence.current).toBe(current.tasks[0].status)
})


test('rule-only structure is reviewable evidence but cannot create a high teaching risk', async ({ page, request }) => {
  const api = await login(page)
  const book = await api('POST', '/taskbooks', { data: {
    title: '语义待核对',
    content: '实现工位预约、拒绝重复预约并提供运行证据。',
  } })
  expect(book.ok()).toBe(true)
  await upload(api, request)
  const snap = await (await api('POST', '/progress/2/refresh', { data: { source: 'zip' } })).json()
  expect(snap.metrics.assessment_mode).toBe('rule_fallback')
  expect(snap.metrics.rule.structure_score).toBeGreaterThan(0)

  const loginTeacher = await page.request.post('/api/v1/auth/login', {
    data: { username: 'teacher001', password: 'Teacher@123' },
  })
  expect(loginTeacher.ok()).toBe(true)
  const headers = { Authorization: 'Bearer ' + (await loginTeacher.json()).access_token }
  const scan = await page.request.post('/api/v1/risks/scan?team_id=2', { headers })
  expect(scan.ok()).toBe(true)
  const dashboard = await (await page.request.get('/api/v1/dashboard/teams', { headers })).json()
  const state = dashboard.find(row => row.id === 2)
  console.log('AUDIT_FALLBACK', JSON.stringify({ structure: snap.metrics.rule.structure_score, score: state.progress_pct, health: state.health, highRisks: state.high_risk_count }))
  expect(state.health).toBe('review')
  expect(state.progress_pct).toBeNull()
  expect(state.high_risk_count).toBe(0)
  expect(state.open_risk_count).toBeGreaterThan(0)
})
