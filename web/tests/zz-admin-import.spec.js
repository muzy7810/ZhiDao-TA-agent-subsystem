import { expect, test } from '@playwright/test'
import { join } from 'node:path'

async function login(page, user, password) {
  await page.goto('/login')
  await page.getByPlaceholder('用户名（学号 / 工号）').fill(user)
  await page.getByPlaceholder('密码', { exact: true }).fill(password)
  await page.getByRole('button', { name: /登\s*录/ }).click()
}
async function capture(page, name) {
  if (process.env.ZHIDAO_UX_SCREENSHOTS) await page.screenshot({ path: join(process.env.ZHIDAO_UX_SCREENSHOTS, name) })
}

test('1024px: admin corrects an invalid spreadsheet without partially importing it', async ({ page, request }) => {
  await page.setViewportSize({ width: 1024, height: 850 })
  await login(page, 'r4-admin', 'TestOnly-Admin!123')
  await expect(page).toHaveURL(/\/admin\/users$/)
  await page.getByRole('link', { name: '从表格导入账号' }).click()
  const choose = async suffix => {
    const sheet = await request.get('http://127.0.0.1:18099/__fixture/accounts.xlsx' + suffix)
    await page.getByLabel('账号导入表格').setInputFiles({
      name: 'accounts.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', buffer: await sheet.body(),
    })
    await page.getByRole('button', { name: '确认导入账号' }).click()
  }
  await choose('?invalid=true')
  const error = page.getByRole('alert').filter({ hasText: '这批账号未导入' })
  await expect(error).toContainText('第3行')
  await capture(page, 'r4-account-error-1024.png')
  await choose('')
  await expect(page.getByText('已创建 1 个账号')).toBeVisible()
  await page.getByRole('link', { name: '查看账号列表' }).click()
  await expect(page.getByText('r4-import-student', { exact: true })).toBeVisible()
})
