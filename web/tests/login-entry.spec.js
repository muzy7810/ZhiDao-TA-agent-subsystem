import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { join } from 'node:path'

const landing = {
  admin: { path: /\/admin\/users$/, heading: '账号管理' },
  teacher: { path: /\/admin\/dashboard$/, heading: '全局进度' },
  ta: { path: /\/admin\/my-teams$/, heading: '所带组跟进' },
  student_leader: { path: /\/home$/, heading: '项目首页' },
  student_member: { path: /\/home$/, heading: '项目首页' },
}

async function capture(page, name) {
  if (process.env.ZHIDAO_LOGIN_SCREENSHOTS) {
    await page.screenshot({ path: join(process.env.ZHIDAO_LOGIN_SCREENSHOTS, name), fullPage: true })
  }
}

test('five isolated roles enter the correct workspace without a password', async ({ browser }) => {
  for (const [roleKey, expected] of Object.entries(landing)) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
    try {
      const page = await context.newPage()
      await page.goto('/login')
      await expect(page.getByRole('region', { name: '演示账号' })).toBeVisible()
      await page.locator(`[data-demo-role="${roleKey}"]`).click()
      await expect(page).toHaveURL(expected.path)
      await expect(page.getByRole('heading', { name: expected.heading }).first()).toBeVisible()
      expect(await page.evaluate(() => Boolean(localStorage.getItem('token')))).toBe(true)
    } finally {
      await context.close()
    }
  }
})

test('account help explains managed registration and mobile entry stays clear', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/login')
  await expect(page.getByRole('region', { name: '演示账号' })).toBeVisible()
  await page.getByRole('button', { name: '如何获得账号？' }).click()
  const dialog = page.getByRole('dialog', { name: '如何获得智导账号？' })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByText('账号由课程管理员统一开通', { exact: true })).toBeVisible()
  await expect(dialog.getByText(/不开放公开注册/)).toBeVisible()
  await capture(page, 'login-help-390.png')
})

test('first-login password setup is understandable and login can be repeated', async ({ page, request }) => {
  const credential = (await (await request.get('http://127.0.0.1:18099/__fixture/first-login')).json())
  await page.goto('/login')
  await page.getByPlaceholder('用户名（学号 / 工号）').fill(credential.username)
  await page.getByPlaceholder('密码', { exact: true }).fill(credential.password)
  await page.getByRole('button', { name: /登\s*录/ }).click()
  const dialog = page.getByRole('dialog', { name: '首次登录：设置你自己的密码' })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByText(/管理员提供的密码只用于首次登录/)).toBeVisible()
  const changedPassword = 'Changed!A9-' + randomUUID().slice(0, 12)
  const oldPassword = dialog.getByLabel('原密码')
  if (!(await oldPassword.inputValue())) await oldPassword.fill(credential.password)
  await dialog.getByLabel('新密码', { exact: true }).fill(changedPassword)
  await dialog.getByLabel('确认新密码', { exact: true }).fill(changedPassword)
  await dialog.getByRole('button', { name: '确认修改' }).click()
  await expect(page).toHaveURL(/\/home$/)
  await page.getByRole('button', { name: '退出登录' }).click()
  await expect(page).toHaveURL(/\/login$/)
  await page.getByPlaceholder('用户名（学号 / 工号）').fill(credential.username)
  await page.getByPlaceholder('密码', { exact: true }).fill(changedPassword)
  await page.getByRole('button', { name: /登\s*录/ }).click()
  await expect(page).toHaveURL(/\/home$/)
})
