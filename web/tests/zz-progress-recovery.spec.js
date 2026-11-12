import { expect, test } from '@playwright/test'

test.use({ viewport: { width: 375, height: 820 } })

test('a saved assessment with a lost reply is recovered without uploading or evaluating again', async ({ page, request }) => {
  await page.goto('/login')
  await page.getByPlaceholder('用户名（学号 / 工号）').fill('stu101')
  await page.getByPlaceholder('密码', { exact: true }).fill('Stu@1234')
  await page.getByRole('button', { name: /登\s*录/ }).click()
  await expect(page).not.toHaveURL(/\/login$/)

  const token = await page.evaluate(() => localStorage.getItem('token'))
  const headers = { Authorization: 'Bearer ' + token }
  const readProgress = async () => {
    const response = await page.request.get('/api/v1/progress/1', { headers })
    expect(response.ok()).toBe(true)
    return response.json()
  }
  const before = await readProgress()
  const fixtureOrigin = process.env.ZHIDAO_PROGRESS_FIXTURE_ORIGIN || 'http://127.0.0.1:18099'
  const archive = await request.get(fixtureOrigin + '/__fixture/source.zip')
  expect(archive.ok()).toBe(true)
  const buffer = await archive.body()

  await page.goto('/progress')
  await expect(page.getByPlaceholder('https://github.com/组织/仓库')).toBeHidden()
  let saved
  let completeResponse
  const holdResponse = new Promise(resolve => { completeResponse = resolve })
  await page.route('**/api/v1/progress/1/refresh', async route => {
    const response = await route.fetch()
    if (response.ok()) saved = await response.json()
    await holdResponse
    await route.fulfill({ status: 502, json: { detail: '隔离故障：转发响应丢失' } })
  }, { times: 1 })

  await page.getByLabel('选择本地源码 ZIP').setInputFiles({
    name: 'pilot-recovery.zip', mimeType: 'application/zip', buffer,
  })
  try {
    await page.getByRole('button', { name: '上传并分析' }).click()
    await expect(page.getByRole('status')).toContainText('源码已保存，正在核对')
  } finally {
    completeResponse()
  }
  await expect(page.getByText(/暂时无法确认评估是否保存/)).toBeVisible()
  await expect(page.getByRole('button', { name: '重新评估已上传源码' })).toBeDisabled()
  expect(saved?.id).toBeGreaterThan(before.current?.id || 0)

  const afterWrite = await readProgress()
  expect(afterWrite.current.id).toBe(saved.id)
  await page.getByRole('button', { name: '先查看最新结果' }).click()
  await expect(page.getByText(/已读取到新的评估记录/)).toBeVisible()
  await expect(page.locator('.snapshot-toolbar')).toContainText('#' + saved.id + ' ·')
  await expect(page.getByRole('button', { name: '重新评估已上传源码' })).toBeEnabled()
  const afterRecovery = await readProgress()
  expect(afterRecovery.history.map(row => row.id)).toEqual(afterWrite.history.map(row => row.id))
  expect(afterRecovery.archive.id).toBe(afterWrite.archive.id)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true)
})
