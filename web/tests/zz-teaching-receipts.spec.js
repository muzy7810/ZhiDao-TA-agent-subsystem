import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { join } from 'node:path'

const fixtureOrigin = process.env.ZHIDAO_TEST_FIXTURE_ORIGIN || 'http://127.0.0.1:18099'

async function openRole(browser, width, username, password) {
  const page = await browser.newPage({ viewport: { width, height: 900 } })
  await page.goto('/login')
  await page.getByPlaceholder('用户名（学号 / 工号）').fill(username)
  await page.getByPlaceholder('密码', { exact: true }).fill(password)
  await page.getByRole('button', { name: /登\s*录/ }).click()
  await expect(page).not.toHaveURL(/\/login$/)
  return page
}

test('teaching follows risk to a scoped receipt and records resolution', async ({ browser, request }) => {
  // Choose the current synthetic group, seed only the ZIP/snapshot prerequisite,
  // and distinguish this test's message from any earlier fixture activity.
  const auth = await request.post('/api/v1/auth/login', {
    data: { username: 'stu101', password: 'Stu@1234' },
  })
  expect(auth.ok()).toBe(true)
  const headers = { Authorization: 'Bearer ' + (await auth.json()).access_token }
  const teams = await request.get('/api/v1/teams/my', { headers })
  expect(teams.ok()).toBe(true)
  const group = (await teams.json()).teams[0]
  const snapshotZip = await request.get(fixtureOrigin + '/__fixture/source.zip')
  expect(snapshotZip.ok()).toBe(true)
  expect((await request.post('/api/v1/progress/' + group.id + '/archives', {
    headers, multipart: { file: { name: 'teaching-receipts.zip', mimeType: 'application/zip', buffer: await snapshotZip.body() } },
  })).ok()).toBe(true)
  expect((await request.post('/api/v1/progress/' + group.id + '/refresh', {
    headers, data: { source: 'zip' },
  })).ok()).toBe(true)

  const pages = []
  try {
    const teacher = await openRole(browser, 768, 'teacher001', 'Teacher@123')
    pages.push(teacher)
    const teacherToken = await teacher.evaluate(() => localStorage.getItem('token'))
    const managed = await teacher.request.get('/api/v1/teams', { headers: { Authorization: 'Bearer ' + teacherToken } })
    expect(managed.ok()).toBe(true)
    const absentGroup = Math.max(...(await managed.json()).map(team => team.id)) + 1
    await teacher.getByRole('link', { name: '处理风险线索 →' }).click()
    await teacher.getByRole('button', { name: '扫描风险' }).click()
    const risk = teacher.locator('.el-card')
      .filter({ hasText: group.team_no })
      .filter({ hasText: /完整结构扫描未发现测试文件/ })
    await risk.getByRole('button', { name: '发送提醒' }).click()
    const composer = teacher.getByRole('dialog', { name: '发送站内提醒' })
    const title = composer.getByLabel('标题')
    await expect(title).toHaveValue('测试证据提醒')
    const message = '独立教学闭环 ' + randomUUID().slice(0, 8)
    await title.fill(message)
    const result = teacher.waitForResponse(response =>
      response.request().method() === 'POST' && new URL(response.url()).pathname === '/api/v1/teams/' + group.id + '/notify',
    )
    await composer.getByRole('button', { name: '确认发送' }).click()
    const delivery = await result
    expect(delivery.status()).toBe(201)
    const { id, recipients } = await delivery.json()
    expect(recipients).toBeGreaterThan(0)

    await teacher.getByRole('link', { name: '查看发送记录与已读情况 →' }).click()
    await expect(teacher).toHaveURL(url =>
      url.pathname === '/admin/notifications' && url.searchParams.get('team_id') === String(group.id) &&
      url.searchParams.get('notification_id') === String(id),
    )
    const sent = teacher.locator('.notification-card').filter({ hasText: message })
    await expect(sent.getByText(new RegExp('当前 0 / ' + recipients + ' 位已读'))).toBeVisible()

    const student = await openRole(browser, 375, 'stu102', 'Stu@1234')
    pages.push(student)
    await student.goto('/notifications')
    const inbox = student.locator('.notification-card').filter({ hasText: message })
    await expect(inbox.getByRole('link', { name: '查看本组项目' })).toHaveAttribute('href', '/team')
    await inbox.getByRole('button', { name: '标记已读' }).click()
    await expect(inbox.getByText('已读', { exact: true })).toBeVisible()
    await teacher.getByRole('button', { name: '刷新' }).click()
    await expect(sent.getByText(new RegExp('当前 1 / ' + recipients + ' 位已读'))).toBeVisible()
    if (process.env.ZHIDAO_UX_SCREENSHOTS) {
      await teacher.screenshot({ path: join(process.env.ZHIDAO_UX_SCREENSHOTS, '11-teaching-receipt-768.png'), animations: 'disabled' })
    }

    await teacher.getByRole('link', { name: '返回风险跟进' }).click()
    await risk.getByRole('button', { name: '标记已解决' }).click()
    const resolution = teacher.getByRole('dialog', { name: '记录解决结果' })
    await resolution.getByRole('button', { name: '确认解决' }).click()
    await expect(resolution).toBeHidden()
    await expect(teacher.getByText(/线索标记为已解决/)).toBeVisible()
    await teacher.getByRole('combobox', { name: '风险状态' }).press('ArrowDown')
    await teacher.getByRole('option', { name: '已解决', exact: true }).click()
    await expect(risk.getByText(/已解决/)).toBeVisible()

    const ta = await openRole(browser, 1440, 'ta001', 'Ta@123456')
    pages.push(ta)
    await expect(ta.getByRole('link', { name: '审核常见问题 →' })).toBeVisible()
    await ta.goto('/admin/risks?team_id=' + absentGroup + '&compose=1')
    await expect(ta.getByText(/无法查看指定课题组/)).toBeVisible()
    await expect(ta.getByRole('dialog', { name: '发送站内提醒' })).toHaveCount(0)
  } finally {
    await Promise.all(pages.map(page => page.close()))
  }
})
