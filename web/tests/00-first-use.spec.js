import { expect, test } from '@playwright/test'
import { join } from 'node:path'

const baseline = process.env.ZHIDAO_R4_BASELINE === '1'
async function login(page, user, password) {
  await page.goto('/login')
  await page.getByPlaceholder('用户名（学号 / 工号）').fill(user)
  await page.getByPlaceholder('密码', { exact: true }).fill(password)
  await page.getByRole('button', { name: /登\s*录/ }).click()
}
async function capture(page, name) {
  if (process.env.ZHIDAO_UX_SCREENSHOTS) await page.screenshot({ path: join(process.env.ZHIDAO_UX_SCREENSHOTS, name) })
}

test('360px touch: first taskbook entry goes directly to the editable form', async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 360, height: 780 }, hasTouch: true, isMobile: true })
  try {
    const page = await context.newPage()
    await login(page, 'stu201', 'Stu@1234')
    await expect(page).toHaveURL(/\/home$/)
    const cta = page.getByRole('link', { name: '去录入任务书' })
    await cta.tap()
    const form = page.getByLabel('任务书正文')
    if (baseline) await page.getByRole('button', { name: '录入任务书', exact: true }).tap()
    await expect(form).toBeVisible()
    await form.fill('需要保留的草稿')
    await capture(page, 'r4-taskbook-360.png')
    if (!baseline) {
      await page.reload()
      await expect(form).toHaveCount(0)
      await page.getByRole('button', { name: '恢复草稿' }).tap()
      await expect(form).toHaveValue('需要保留的草稿')
      await page.goto('/home')
      await page.goto('/team?action=write')
      await page.getByRole('button', { name: '丢弃草稿' }).tap()
      await page.reload()
      await expect(page.getByRole('button', { name: '恢复草稿' })).toHaveCount(0)
    }
    console.log('R4_TASKBOOK taps=' + (baseline ? 2 : 1))
  } finally {
    await context.close()
  }
})

test('390px touch: reminders are reachable with one action and full navigation works by keyboard', async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })
  try {
    const page = await context.newPage()
    await login(page, 'stu102', 'Stu@1234')
    await expect(page).toHaveURL(/\/home$/)
    await page.goto('/team')
    await expect(page.getByRole('heading', { name: '我的课题组' })).toBeVisible()
    await capture(page, 'r4-member-390.png')
    const trigger = page.getByRole('button', { name: '打开主导航' })
    if (baseline) {
      await trigger.tap()
      await page.getByRole('dialog').getByRole('link', { name: '站内提醒' }).tap()
    } else {
      await page.getByRole('navigation', { name: '快捷导航' }).getByRole('link', { name: /提醒/ }).tap()
    }
    await expect(page).toHaveURL(/\/notifications$/)
    await trigger.focus()
    await page.keyboard.press('Enter')
    const drawer = page.getByRole('dialog')
    await expect(drawer).toBeVisible()
    await drawer.getByRole('link', { name: /智导问答/ }).focus()
    await page.keyboard.press('Enter')
    await expect(page).toHaveURL(/\/chat$/)
    await expect(drawer).toBeHidden()
    await expect(page.getByLabel('你的问题')).toBeVisible()
    console.log('R4_REMINDERS taps=' + (baseline ? 2 : 1))
  } finally {
    await context.close()
  }
})


test('375px: after a lost evaluation response, reload finds the saved receipt without writing again', async ({ page, request }) => {
  await page.setViewportSize({ width: 375, height: 820 })
  await login(page, 'stu201', 'Stu@1234')
  await expect(page).toHaveURL(/\/home$/)
  await page.goto('/progress')
  const zip = await request.get('http://127.0.0.1:18099/__fixture/source.zip')
  let submissions = 0
  await page.route('**/api/v1/progress/2/refresh', async route => {
    submissions++
    const real = await route.fetch()
    expect(real.ok()).toBe(true)
    await route.fulfill({ status: 502, body: 'fixture lost response' })
  })
  await page.getByLabel('选择本地源码 ZIP').setInputFiles({
    name: 'refresh-recovery.zip', mimeType: 'application/zip', buffer: await zip.body(),
  })
  await page.getByRole('button', { name: '上传并分析' }).click()
  await expect(page.getByText(/暂时无法确认评估是否保存/)).toBeVisible()
  await page.reload()
  await expect(page.getByText(/已读取到新的评估记录/)).toBeVisible()
  expect(submissions).toBe(1)
  await page.getByRole('link', { name: '问问怎样核对证据' }).click()
  await page.getByRole('button', { name: '为什么显示待核对？' }).click()
  await expect(page.getByLabel('你的问题')).toHaveValue(/还没有在对话里提供任务书或源码/)
})
