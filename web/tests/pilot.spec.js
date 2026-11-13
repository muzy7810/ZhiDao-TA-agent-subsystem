import { expect, test } from '@playwright/test'
import { join } from 'node:path'

async function capture(page, name) {
  const dir = process.env.ZHIDAO_UX_SCREENSHOTS
  if (dir) await page.screenshot({ path: join(dir, name), animations: 'disabled' })
}

const fixtureOrigin = 'http://127.0.0.1:18099'
const requestApi = async (page, method, path, data) => {
  const token = await page.evaluate(() => localStorage.getItem('token'))
  return page.request.fetch('/api/v1' + path, {
    method, data, headers: { Authorization: 'Bearer ' + token },
  })
}
async function login(page, name, password) {
  await page.goto('/login')
  await page.getByPlaceholder('用户名（学号 / 工号）').fill(name)
  await page.getByPlaceholder('密码', { exact: true }).fill(password)
  await page.getByRole('button', { name: /登\s*录/ }).click()
}
async function withRole(browser, viewport, name, password, fn) {
  const context = await browser.newContext({ viewport })
  try {
    const page = await context.newPage()
    const errors = []
    page.on('pageerror', error => errors.push(error.message))
    await login(page, name, password)
    await fn(page)
    expect(errors).toEqual([])
  } finally {
    await context.close()
  }
}
async function fits(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true)
}

test('five roles carry evidence, approval, risk and reminder through the real app', async ({ browser, request }) => {
  const phone = { width: 375, height: 820 }
  const tablet = { width: 768, height: 900 }
  const desktop = { width: 1440, height: 960 }
  const archive = await (await request.get(fixtureOrigin + '/__fixture/source.zip')).body()

  await withRole(browser, desktop, 'admin', 'Admin@123456', async page => {
    const dialog = page.getByRole('dialog', { name: '首次登录，请修改初始密码' })
    await expect(dialog).toBeVisible()
    expect((await requestApi(page, 'GET', '/admin/users')).status()).toBe(403)
    await dialog.getByLabel('原密码', { exact: true }).fill('Admin@123456')
    await dialog.getByLabel('新密码', { exact: true }).fill('BrowserOnly-Admin!567')
    await dialog.getByLabel('确认新密码', { exact: true }).fill('BrowserOnly-Admin!567')
    await dialog.getByRole('button', { name: '确认修改' }).click()
    await expect(page).toHaveURL(/\/admin\/users$/)
    await expect(page.getByRole('heading', { name: /账号/ })).toBeVisible()
    await capture(page, '01-admin-1440.png')
    const created = await requestApi(page, 'POST', '/admin/users', {
      username: 'browser88', real_name: '隔离浏览器学生', role: 'student', password: 'BrowserOnly-Stu!567',
    })
    expect(created.ok()).toBe(true)
    expect((await requestApi(page, 'POST', '/admin/users', {
      username: 'browser88', real_name: '重复账号', role: 'student', password: 'BrowserOnly-Stu!567',
    })).ok()).toBe(false)
    await page.reload()
    await expect(page.getByText('browser88', { exact: true })).toBeVisible()
    await page.goto('/admin/logs')
    await expect(page.getByRole('heading', { name: /日志|审计/ })).toBeVisible()
    await page.goto('/admin/stats')
    await expect(page.getByRole('heading', { name: '服务与用量' })).toBeVisible()
    await fits(page)
  })

  await withRole(browser, phone, 'browser88', 'BrowserOnly-Stu!567', async page => {
    const reset = page.getByRole('dialog', { name: '首次登录，请修改初始密码' })
    await reset.getByLabel('原密码', { exact: true }).fill('BrowserOnly-Stu!567')
    await reset.getByLabel('新密码', { exact: true }).fill('BrowserOnly-Changed!908')
    await reset.getByLabel('确认新密码', { exact: true }).fill('BrowserOnly-Changed!908')
    await reset.getByRole('button', { name: '确认修改' }).click()
    await expect(page.getByRole('heading', { name: '还没有分到课题组' })).toBeVisible()
    await expect(page.getByRole('link', { name: '去录入任务书' })).toHaveCount(0)
    await page.route('**/api/v1/teams/my', route => route.fulfill({ status: 503 }), { times: 1 })
    await page.getByRole('button', { name: '查看是否已分组' }).click()
    await expect(page.getByRole('button', { name: '重新加载' })).toBeVisible()
    await page.getByRole('button', { name: '重新加载' }).click()
    await expect(page.getByRole('heading', { name: '还没有分到课题组' })).toBeVisible()
    await capture(page, '00-unassigned-375.png')
  })

  await withRole(browser, tablet, 'teacher001', 'Teacher@123', async page => {
    await expect(page).toHaveURL(/\/admin\/dashboard$/)
    await expect(page.getByText('第1组·智能校园问答助手', { exact: true })).toBeVisible()
    await capture(page, '02-teacher-768.png')
    await page.goto('/admin/manage')
    const workbook = await (await request.get(fixtureOrigin + '/__fixture/teams.xlsx')).body()
    await page.locator('input[type=file]').setInputFiles({
      name: 'teams.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', buffer: workbook,
    })
    await page.getByRole('button', { name: '开始导入' }).click()
    await expect(page.getByText('浏览器编组课题', { exact: true })).toBeVisible()
    await fits(page)
  })

  await withRole(browser, phone, 'stu101', 'Stu@1234', async page => {
    await expect(page).toHaveURL(/\/home$/)
    await expect(page.getByRole('heading', { name: '先录入任务书' })).toBeVisible()
    await capture(page, '03-leader-375.png')
    await page.getByRole('link', { name: '去录入任务书' }).click()
    await expect(page.getByLabel('任务书正文')).toBeVisible()
    await page.getByLabel('导入任务书文件').setInputFiles({
      name: 'pilot.md', mimeType: 'text/markdown', buffer: Buffer.from(
        '# 浏览器验收任务书\n\n## 项目目标\n做一个健康检查页面并核对测试证据。\n\n## 周计划\n### 第1周\n- 实现健康检查接口\n### 第2周\n- 编写回归测试\n',
      ),
    })
    const preview = page.getByRole('dialog', { name: /任务书预览/ })
    await expect(preview.getByText('实现健康检查接口')).toBeVisible()
    await preview.getByRole('navigation', { name: '任务书目录' }).getByRole('button', { name: '周计划' }).click()
    await expect(preview.getByRole('heading', { name: '周计划' })).toBeFocused()
    await preview.getByRole('button', { name: /关闭|close/i }).click()
    await expect(preview).toBeHidden()
    await page.getByLabel('课题名称', { exact: true }).fill('浏览器验收任务书')
    await page.getByRole('button', { name: '录入任务书', exact: true }).click()
    await expect(page.getByText(/当前版本 v1/)).toBeVisible()
    const saved = await requestApi(page, 'PUT', '/progress/1/schedule', { start_date: '2026-11-12', total_days: 30 })
    expect(saved.ok()).toBe(true)
    await expect(page.getByRole('status').filter({ hasText: '新任务书已保存' })).toBeVisible()
    await page.getByRole('link', { name: '下一步：查看或生成规划' }).click()
    await page.getByRole('button', { name: '生成规划', exact: true }).click()
    await expect(page.getByRole('dialog', { name: '生成研究规划' })).toHaveCount(0)
    await expect(page.getByText('实现健康检查接口', { exact: true })).toBeVisible()
    await page.getByLabel('搜索任务').fill('编写回归')
    await expect(page.locator('.task-card')).toHaveCount(1)
    await expect(page.locator('.task-card')).toContainText('编写回归测试')
    await page.getByLabel('搜索任务').fill('没有匹配的任务')
    await page.getByRole('button', { name: '清除筛选' }).click()
    await expect(page.locator('.task-card')).toHaveCount(2)
    await fits(page)
  })

  await withRole(browser, phone, 'stu102', 'Stu@1234', async page => {
    await expect(page).toHaveURL(/\/home$/)
    await page.getByRole('link', { name: '定位这项任务' }).click()
    await expect(page.locator('.task-card:focus')).toContainText('实现健康检查接口')
    await capture(page, '04-member-plan-375.png')
    await page.getByRole('button', { name: '申请新增任务', exact: true }).first().click()
    const dialog = page.getByRole('dialog', { name: '申请新增任务' })
    await dialog.getByLabel('任务名').fill('浏览器同组成员申请')
    await dialog.getByRole('button', { name: '保存', exact: true }).click()
    await expect(page.getByText(/新增任务 · 待审核/)).toBeVisible()
    expect((await requestApi(page, 'PUT', '/progress/1/schedule', { start_date: '2026-11-12', total_days: 90 })).status()).toBe(403)
  })

  await withRole(browser, desktop, 'stu101', 'Stu@1234', async page => {
    await expect(page).toHaveURL(/\/home$/)
    await page.getByRole('link', { name: '查看待审批申请' }).click()
    await expect(page.locator('#task-requests')).toBeFocused()
    await page.getByText(/新增任务 · 待审核/).click()
    await page.getByRole('button', { name: '通过', exact: true }).click()
    await page.getByRole('dialog', { name: '审核' }).getByRole('button', { name: /确定|确认|OK/i }).click()
    await expect(page.getByText('浏览器同组成员申请', { exact: true }).last()).toBeVisible()

    await page.getByRole('link', { name: '有阶段成果？提交源码' }).click()
    await page.route('**/api/v1/progress/1/refresh', route => route.fulfill({
      status: 503, json: { detail: '隔离故障：暂不能评估' },
    }), { times: 1 })
    await page.getByLabel('选择本地源码 ZIP').setInputFiles({
      name: 'pilot.zip', mimeType: 'application/zip', buffer: archive,
    })
    await page.getByRole('button', { name: '上传并分析' }).click()
    await expect(page.getByText(/源码已保存，请点击/)).toBeVisible()
    await expect(page.getByRole('button', { name: '上传并分析' })).toBeDisabled()
    const refresh = page.getByRole('button', { name: '重新评估已上传源码' })
    await refresh.click()
    await expect(page.getByRole('heading', { name: '已记录本次项目资料和源码检查' })).toBeVisible()
    await capture(page, '05-progress-1440.png')
    const firstState = await (await requestApi(page, 'GET', '/progress/1')).json()
    const first = firstState.current.id
    await refresh.click()
    await expect.poll(async () => (await (await requestApi(page, 'GET', '/progress/1')).json()).current.id).toBeGreaterThan(first)
    const latest = await (await requestApi(page, 'GET', '/progress/1')).json()
    expect(latest.archive.id).toBe(firstState.archive.id)
    expect(latest.current.metrics.evidence.archive.id).toBe(firstState.archive.id)
    await expect(page.locator('.snapshot-toolbar')).toContainText('#' + latest.current.id + ' ·')
    await page.getByRole('button', { name: '评估历史', exact: true }).click()
    await expect(page.getByRole('heading', { name: '评估历史', exact: true })).toBeFocused()
    await page.getByRole('button', { name: '查看快照' + first + '的依据' }).click()
    await expect(page.getByRole('button', { name: '回到最新' })).toBeVisible()
    await expect(page.getByText(/不是验收结果或成绩/)).toBeVisible()
    await page.getByRole('button', { name: '回到最新' }).click()
    await page.getByRole('button', { name: '使用公开 GitHub 仓库' }).click()
    await page.getByPlaceholder('https://github.com/组织/仓库').fill('https://github.com/fixture/zhidao')
    await page.getByRole('button', { name: '保存绑定' }).click()
    await expect(page.getByText('https://github.com/fixture/zhidao', { exact: true })).toBeVisible()
    await page.setViewportSize(phone)
    await fits(page)
  })

  await withRole(browser, tablet, 'teacher001', 'Teacher@123', async page => {
    await expect(page).toHaveURL(/\/admin\/dashboard$/)
    await page.goto('/admin/risks')
    await page.getByRole('button', { name: '扫描风险' }).click()
    const clue = page.locator('.el-card').filter({ hasText: /完整结构扫描未发现测试文件/ })
      .filter({ has: page.getByRole('heading', { name: /^G01 ·/ }) })
    await expect(clue).toBeVisible()
    await clue.getByRole('button', { name: '发送提醒' }).click()
    const dialog = page.getByRole('dialog', { name: '发送站内提醒' })
    await dialog.getByLabel('标题').fill('浏览器验收：补测试记录')
    await dialog.getByRole('button', { name: '确认发送' }).click()
    await expect(dialog).toBeHidden()
  })

  await withRole(browser, desktop, 'ta001', 'Ta@123456', async page => {
    await expect(page).toHaveURL(/\/admin\/my-teams$/)
    await expect(page.getByText('浏览器编组课题', { exact: true })).toBeVisible()
    await capture(page, '06-ta-1440.png')
    await page.goto('/admin/faq-admin')
    await expect(page.getByText(/仅显示所带组的候选/)).toBeVisible()
    await page.goto('/admin/personas')
    await expect(page.getByText(/调度者/).first()).toBeVisible()
    await fits(page)
  })

  await withRole(browser, phone, 'stu102', 'Stu@1234', async page => {
    await expect(page).toHaveURL(/\/home$/)
    await page.getByRole('link', { name: /站内提醒.*未读/ }).last().click()
    await expect(page.getByRole('heading', { name: /浏览器验收：补测试记录/ })).toBeVisible()
    await page.getByRole('button', { name: '标记已读' }).click()
    await expect(page.getByText('已读', { exact: true })).toBeVisible()
    await page.reload()
    await expect(page.getByText('已读', { exact: true })).toBeVisible()
    await fits(page)
  })
})

test('mobile chat keeps the draft after broken stream and stop, then saves one retry', async ({ browser }) => {
  await withRole(browser, { width: 375, height: 820 }, 'stu101', 'Stu@1234', async page => {
    await expect(page).toHaveURL(/\/home$/)
    await page.getByRole('link', { name: '向智导提问' }).click()
    await expect(page.getByRole('heading', { name: '项目助教' })).toBeVisible()
    await capture(page, '07-chat-375.png')
    const input = page.getByLabel('你的问题')
    const initialSessions = await (await requestApi(page, 'GET', '/sessions')).json()
    await input.fill('失败夹具：请分析数据库测试证据')
    await input.press('Enter')
    await expect(page.getByText(/本轮未保存/)).toBeVisible()
    await expect(input).toHaveValue(/失败夹具/)
    await expect(page.getByText('不应保存的片段')).toHaveCount(0)
    expect(await (await requestApi(page, 'GET', '/sessions')).json()).toEqual(initialSessions)

    await input.fill('停止夹具：测试取消')
    await input.press('Enter')
    await expect(page.getByText('这是暂存预览')).toBeVisible()
    await page.getByRole('button', { name: '停止等待' }).click()
    await expect(input).toHaveValue(/停止夹具/)
    await expect(page.getByText('这是暂存预览')).toHaveCount(0)

    await input.fill('请核对数据库测试证据')
    await input.press('Enter')
    await expect(page.getByText(/浏览器夹具回复/)).toBeVisible()
    await expect(page.getByRole('button', { name: '停止等待' })).toHaveCount(0)
    const allSessions = await (await requestApi(page, 'GET', '/sessions')).json()
    const sessions = allSessions.filter(row => !initialSessions.some(previous => previous.id === row.id))
    expect(sessions).toHaveLength(1)
    const history = await (await requestApi(page, 'GET', '/sessions/' + sessions[0].id + '/messages')).json()
    expect(history.map(row => row.sender)).toEqual(['user', 'agent'])
    expect(history[0].content).toBe('请核对数据库测试证据')
    await page.getByRole('button', { name: '选择专业角色' }).click()
    await page.getByRole('button', { name: '后端开发', exact: true }).click()
    await page.getByRole('button', { name: '测试工程师', exact: true }).click()
    await input.fill('从后端和测试视角核对验收')
    await page.getByRole('button', { name: '发起会诊' }).click()
    await expect(page.getByText(/调度者 · 汇总/)).toBeVisible()
    await expect(page.getByRole('button', { name: '停止等待' })).toHaveCount(0)
    const consult = await (await requestApi(page, 'GET', '/sessions/' + sessions[0].id + '/messages')).json()
    expect(consult.slice(-3).map(row => row.agent_role)).toEqual(['backend', 'test', 'dispatcher'])
    await page.reload()
    await page.getByRole('button', { name: /会话记录|会话列表|会话历史/ }).click()
    await page.getByRole('button', { name: /打开会话：请核对数据库测试证据/ }).click()
    await expect(page.getByText('从后端和测试视角核对验收', { exact: true })).toBeVisible()
    await fits(page)
  })
})

test('real snapshots drive mismatch follow-up, scoped receipts and old-plan read-only state', async ({ browser, request }) => {
  await withRole(browser, { width: 375, height: 820 }, 'stu201', 'Stu@1234', async page => {
    await expect(page).toHaveURL(/\/home$/)
    const firstBook = await requestApi(page, 'POST', '/taskbooks', {
      title: '隔离健康项目', content: '# 任务书\n\n### 第1周\n- 实现健康检查接口\n',
    })
    expect(firstBook.ok()).toBe(true)
    const initial = await requestApi(page, 'POST', '/plan/generate', {
      task_book_id: (await firstBook.json()).id, mode: 'taskbook',
    })
    expect(initial.ok()).toBe(true)
    const archive = await (await request.get(fixtureOrigin + '/__fixture/source.zip')).body()
    const token = await page.evaluate(() => localStorage.getItem('token'))
    expect((await page.request.post('/api/v1/progress/2/archives', {
      headers: { Authorization: 'Bearer ' + token },
      multipart: { file: { name: 'review.zip', mimeType: 'application/zip', buffer: archive } },
    })).ok()).toBe(true)
    expect((await requestApi(page, 'POST', '/taskbooks', {
      title: '隔离借阅项目', content: '# 任务书\n\n### 第1周\n- 实现图书借阅流程\n',
    })).ok()).toBe(true)
    await page.reload()
    await page.getByRole('link', { name: '核对当前规划' }).click()
    await expect(page.getByText('规划仍基于较早的依据。')).toBeVisible()
    await page.getByRole('button', { name: '生成新版本规划' }).click()
    const confirmation = page.getByRole('dialog', { name: '生成研究规划' })
    await expect(confirmation.getByText(/旧任务和状态仍可在历史版本查看/)).toBeVisible()
    await confirmation.getByRole('button', { name: /确定|确认|OK/i }).click()
    await expect(page.getByText('实现图书借阅流程', { exact: true })).toBeVisible()
    await page.getByRole('combobox', { name: '规划版本' }).selectOption('1')
    await expect(page.getByText('正在查看历史规划 v1')).toBeVisible()
    await expect(page.getByRole('combobox', { name: '任务状态：实现健康检查接口' })).toHaveCount(0)
    await page.getByRole('button', { name: '返回当前规划' }).click()
    await expect(page.getByText('实现图书借阅流程', { exact: true })).toBeVisible()

    const refreshed = await requestApi(page, 'POST', '/progress/2/refresh', { source: 'zip' })
    expect(refreshed.ok()).toBe(true)
    const snap = await refreshed.json()
    expect(snap.progress_pct).toBeNull()
    expect(snap.metrics.evidence_alignment).toBe('mismatch')
    await page.getByRole('link', { name: '有阶段成果？提交源码' }).click()
    await expect(page.getByText(/可能与任务书不符/).first()).toBeVisible()
    await capture(page, '08-evidence-review-375.png')
  })
  await withRole(browser, { width: 768, height: 900 }, 'teacher001', 'Teacher@123', async page => {
    await expect(page.getByText('证据待核对', { exact: true }).first()).toBeVisible()
    await page.getByRole('button', { name: '查看待核对小组 →' }).click()
    await page.getByRole('link', { name: '核对证据与跟进 →' }).and(page.locator('a[href="/admin/teams/2"]')).click()
    await expect(page.getByText('本次源码与任务书可能不匹配，暂不显示进度估计')).toBeVisible()
    await page.getByRole('link', { name: '向该组发送核对提醒' }).click()
    const dialog = page.getByRole('dialog', { name: '发送站内提醒' })
    await expect(dialog.getByLabel('课题组')).toBeVisible()
    await capture(page, '09-teacher-followup-768.png')
    await dialog.getByRole('button', { name: '确认发送' }).click()
    await expect(dialog).toBeHidden()
    await page.getByRole('link', { name: '查看发送记录与已读情况 →' }).click()
    await expect(page).toHaveURL(/team_id=2&notification_id=\d+/)
    await expect(page.getByText(/0 \/ 3 位已读/)).toBeVisible()
    await fits(page)
  })
})
