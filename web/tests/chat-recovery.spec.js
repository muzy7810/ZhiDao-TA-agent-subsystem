import { expect, test } from '@playwright/test'

test('mobile project help recovers a lost completion without sending the question twice', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 820 })
  await page.goto('/login')
  await page.getByPlaceholder('用户名（学号 / 工号）').fill('stu101')
  await page.getByPlaceholder('密码', { exact: true }).fill('Stu@1234')
  await page.getByRole('button', { name: /登\s*录/ }).click()
  await expect(page).not.toHaveURL(/\/login$/)
  await page.goto('/chat?topic=evidence')
  await expect(page.getByRole('heading', { name: '项目助教' })).toBeVisible()
  await expect(page.getByRole('button', { name: '准备进度证据' })).toBeVisible()
  await expect(page.getByRole('button', { name: '后端开发', exact: true })).toHaveCount(0)

  const attempts = []
  let sessionId
  await page.route('**/api/v1/agent/chat', async route => {
    const payload = route.request().postDataJSON()
    const response = await route.fetch()
    const body = await response.text()
    attempts.push({ payload, body })
    const done = body.split('\n\n').find(frame => frame.startsWith('event: done'))
    sessionId = JSON.parse(done.split('\n')[1].slice(6)).session_id
    await route.fulfill({ response, body: attempts.length === 1 ? body.replace(done + '\n\n', '') : body })
  })

  const composer = page.getByLabel('你的问题')
  await page.getByRole('button', { name: '准备进度证据' }).click()
  await expect(composer).toBeFocused()
  const original = await composer.inputValue()
  expect(original).toContain('可核对的进度证据')
  expect(attempts).toHaveLength(0)
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(page.getByText(/连接中断/)).toBeVisible()
  await expect(composer).toHaveValue(original)
  await page.getByRole('button', { name: '恢复或重试' }).click()
  await expect(page.getByText('已找回保存的回复')).toBeVisible()
  await expect(composer).toHaveValue('')
  expect(attempts).toHaveLength(2)
  expect(attempts[1].payload.request_key).toBe(attempts[0].payload.request_key)
  expect(attempts[1].body).toContain('"replayed": true')
  expect(attempts[1].body).not.toContain('event: delta')
  const token = await page.evaluate(() => localStorage.getItem('token'))
  const history = await (await page.request.get('/api/v1/sessions/' + sessionId + '/messages', {
    headers: { Authorization: 'Bearer ' + token },
  })).json()
  expect(history.map(message => message.sender)).toEqual(['user', 'agent'])
  expect(history[0].content).toBe(original)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true)
})
