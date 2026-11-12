import { expect, test } from '@playwright/test'

test('a refreshed tab reconciles a saved turn without sending another request', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 820 })
  await page.goto('/login')
  await page.getByPlaceholder('用户名（学号 / 工号）').fill('stu101')
  await page.getByPlaceholder('密码', { exact: true }).fill('Stu@1234')
  await page.getByRole('button', { name: /登\s*录/ }).click()
  await expect(page).toHaveURL(/\/home$/)
  await page.goto('/chat')
  const question = '第三轮独立验收：终态丢失后刷新'
  let sends = 0
  let sessionId
  await page.route('**/api/v1/agent/chat', async route => {
    sends++
    const response = await route.fetch()
    const content = await response.text()
    const terminal = content.split('\n\n').find(frame => frame.startsWith('event: done'))
    sessionId = JSON.parse(terminal.split('\n')[1].slice(6)).session_id
    await route.fulfill({ response, body: content.replace(terminal + '\n\n', '') })
  })
  await page.getByLabel('你的问题').fill(question)
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(page.getByText(/连接中断/)).toBeVisible()
  await page.reload()
  const token = await page.evaluate(() => localStorage.getItem('token'))
  const history = await (await page.request.get('/api/v1/sessions/' + sessionId + '/messages', {
    headers: { Authorization: 'Bearer ' + token },
  })).json()
  console.log('AUDIT_CHAT', JSON.stringify({ sends, savedMessages: history.length, questionMatches: history[0].content === question }))
  expect(history.map(row => row.sender)).toEqual(['user', 'agent'])
  await expect(page.getByText(question, { exact: true }).filter({ visible: true })).toBeVisible()
  await expect(page.getByText('已找回保存的回复')).toBeVisible()
  expect(sends).toBe(1)
})
