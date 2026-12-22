import { chromium, expect } from '@playwright/test'
import { join } from 'node:path'
import { execFileSync } from 'node:child_process'

const browser = await chromium.launch({ channel: process.env.APAS_BROWSER || 'chrome' })
try {
  const page = await browser.newPage({ viewport: { width: 1400, height: 950 }, colorScheme: 'light' })
  const errors = []
  let sample
  page.on('websocket', (socket) =>
    socket.on('framereceived', ({ payload }) => {
      if (!socket.url().endsWith('/api/live/0') || sample) return
      const packet = JSON.parse(payload)
      if (packet.view?.payload?.farm) sample = packet
    }),
  )
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(msg.text())
  })
  const shot = async (name) => {
    if (process.env.APAS_PREVIEW)
      await page.screenshot({ path: join(process.env.APAS_PREVIEW, name + '.png'), fullPage: true })
  }
  const fits = async () =>
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await page.goto(process.argv[2])
  await expect(page.getByRole('button',{name:'任务配置'})).toBeHidden()
  await expect(page.getByRole('heading', {name:'运行总览'})).toBeVisible()
  await expect(page.locator('.monitor-entry').first()).toBeVisible()
  await expect(page.locator('[data-task]')).toHaveCount(1)
  await expect(page.locator('[data-catalog]')).toHaveCount(3)
  await expect(page.locator('[data-task="AutoFarm"]')).toHaveCount(0)
  await expect(page.locator('[data-catalog="HomeCheck"]')).toContainText('状态校准')
  await expect(page.locator('[data-catalog="CropReview"], [data-catalog="HutReview"]')).toHaveCount(0)
  await expect(page.getByRole('searchbox', {name:'搜索任务'})).toHaveCount(0)
  await fits()
  await expect(page.locator('.monitor-entry').nth(1)).toBeVisible()
  await page.getByRole('link', {name:'家园状态', exact:true}).click()
  await expect(page.locator('.plot')).toHaveCount(24)
  await fits()
  await shot('home')
  const cli = (...args) =>
    JSON.parse(
      execFileSync(
        process.env.APAS_PYTHON,
        ['-B', '-X', 'utf8', '-m', 'apas.cli', '--connect', new URL(process.argv[2]).port, '--json', ...args],
        { cwd: '..', encoding: 'utf8' },
      ),
    )
  await page.getByRole('link', { name: '观测设置' }).click()
  const toggle = page.getByRole('switch', { name: '显示无种子地块' })
  await expect(toggle).toBeChecked()
  await shot('settings')
  await page.setViewportSize({ width: 390, height: 844 })
  await fits()
  await page.setViewportSize({ width: 1400, height: 950 })
  await toggle.click()
  await page.getByRole('link', { name: '家园状态' }).click()
  await page.getByRole('button', { name: '继续编辑' }).click()
  await page.getByRole('button', { name: /保存 \(1\)/ }).click()
  await page.getByRole('button', { name: '确认保存' }).click()
  await expect(page.getByRole('status')).toHaveText('观测设置已保存')
  expect(cli('farm').show_empty).toBe(false)
  await expect(toggle).toBeEnabled()
  await toggle.click()
  cli('set', 'Home.Inventory.Low=5', '--yes')
  await expect(page.getByText(/草稿保留/)).toBeVisible()
  await page.getByRole('button', { name: '放弃草稿并重载' }).click()
  await expect(toggle).not.toBeChecked()
  await page.getByRole('link', { name: '家园状态' }).click()
  await expect(page.locator('.plot')).toHaveCount(18)
  cli('set', 'Home.Fields.ShowEmpty=true', '--yes')
  await expect(page.locator('.plot')).toHaveCount(24)
  await page.getByRole('tab', { name: '已成熟' }).click()
  await expect(page.locator('.plot')).toHaveCount(4)
  await page.locator('.plot').last().click()
  await expect(page.locator('.plot-info')).toContainText('格号 15')
  await page.getByRole('link', { name: '种子库存', exact: true }).click()
  await expect(page.locator('.low-stock')).toHaveCount(1)
  await page.getByRole('searchbox',{name:'搜索种子'}).fill('金麦')
  await expect(page.locator('tbody tr')).toHaveCount(2)
  await page.getByRole('link', { name: '运行总览' }).click()
  await page.getByRole('button',{name:'核验记录'}).click()
  await expect(page.locator('.receipt')).toHaveCount(1)
  await expect(page.locator('[data-task]')).toHaveCount(1)
  const master = page.getByRole('button', { name: '暂停调度' })
  await expect(master).toBeEnabled()
  await shot('schedule')
  await master.click()
  await expect(page.locator('.scheduler-phase')).toContainText('已暂停')
  expect(cli('tasks').enabled).toBe(false)
  await page.locator('[data-catalog="AutoFarm"]').click()
  await expect(page.getByLabel('策略模板', {exact:true})).toHaveValue(JSON.stringify('joint'))
  await page.getByLabel('策略模板', {exact:true}).selectOption(JSON.stringify('manual'))
  await page.getByLabel('种子与品阶', { exact: true }).selectOption(JSON.stringify('310006'))
  await page.getByRole('spinbutton', { name: '每批上限' }).fill('13')
  await expect(page.getByText(/每批上限须为/)).toBeVisible()
  await page.getByRole('spinbutton', { name: '每批上限' }).fill('3')
  await page.getByRole('spinbutton', { name: '库存保留' }).fill('8')
  await page.getByLabel('策略模板', { exact: true }).selectOption(JSON.stringify('joint'))
  await expect(page.getByLabel('联合规划试算')).toBeVisible()
  await expect(page.getByLabel('种子与品阶', { exact: true })).toHaveCount(0)
  await expect(page.getByRole('switch', { name: '执行联合选种' })).toHaveCount(0)
  if (process.env.APAS_TEST_JOINT) {
    await page.getByRole('button', { name: '立即试算' }).click()
    await expect(page.locator('.joint-results')).toContainText('建议播种')
    await shot('joint-farm')
  }
  await page.getByLabel('策略模板', { exact: true }).selectOption(JSON.stringify('manual'))
  await page.getByRole('button', { name: /保存 \(4\)/ }).click()
  await page.getByRole('button', { name: '确认保存' }).click()
  await expect(page.getByRole('status')).toHaveText('家园任务已保存')
  await page.getByRole('switch',{name:'启用自动种地'}).click()
  await page.getByRole('button', { name: /保存 \(1\)/ }).click()
  await page.getByRole('button', { name: '确认保存' }).click()
  await expect(page.locator('[data-task="AutoFarm"]')).toHaveCount(1)
  await expect(page.getByRole('switch',{name:'启用自动种地'})).toBeChecked()
  await page.waitForTimeout(420)
  await shot('garden')
  await page.setViewportSize({width: 390, height: 844})
  await fits()
  await shot('garden-mobile')
  await page.getByRole('button', {name:'任务配置'}).click()
  await page.getByRole('dialog').locator('[data-catalog="HomeProduction"]').click()
  await page.getByLabel('策略模板', {exact:true}).selectOption(JSON.stringify('manual'))
  await page.getByRole('spinbutton', { name: '计划生产份数' }).fill('10')
  await expect(page.locator('.farm-budget')).toContainText('原料缺口 10')
  await page.getByRole('spinbutton', { name: '计划生产份数' }).fill('1')
  await page.getByLabel('策略模板', { exact: true }).selectOption(JSON.stringify('joint'))
  await expect(page.getByRole('spinbutton', { name: '计划生产份数' })).toHaveCount(0)
  await expect(page.getByLabel('售价依据', { exact: true })).toBeVisible()
  if (process.env.APAS_TEST_JOINT) {
    await page.getByRole('button', { name: '立即试算' }).click()
    await expect(page.locator('.joint-results')).toContainText('普通金麦腿扒千层')
    await fits()
    await shot('joint-production-mobile')
  }
  await fits()
  await page.setViewportSize({width: 1400, height: 950})
  await page.getByRole('link',{name:'返回运行总览'}).click()
  await expect(page.getByRole('button',{name:'启动调度'})).toBeEnabled()
  cli('resume', '--yes')
  await expect(master).toBeEnabled()
  await page.getByRole('button',{name:'运行日志'}).click()
  await page.getByRole('textbox',{name:'筛选记录'}).fill('不存在的日志')
  await expect(page.getByText('没有匹配的记录')).toBeVisible()
  await page.getByRole('button',{name:'清空筛选'}).click()
  await expect(page.locator('.monitor-entry').first()).toBeVisible()
  for (const width of [1100, 980, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 844 })
    await fits()
    if (width === 390) {
      await shot('queue-mobile')
      await page.getByRole('button', {name:/任务队列/}).click()
      await expect(page.locator('[data-task="AutoFarm"]')).toBeVisible()
      await page.getByRole('button', {name:/任务队列/}).click()
    }
  }
  await page.setViewportSize({ width:1400, height:950 })
  await page.locator('[data-task="HomeCheck"]').click()
  await expect(page.getByRole('combobox', { name: '最长校准间隔' })).toBeVisible()
  await page.getByRole('combobox', { name: '最长校准间隔' }).selectOption({ label: '5 分钟' })
  await page.getByRole('button', { name: /保存 \(1\)/ }).click()
  await page.getByRole('button', { name: '确认保存' }).click()
  await expect(page.getByRole('status')).toHaveText('观测设置已保存')
  await expect(page.getByRole('combobox', { name: '最长校准间隔' })).toBeEnabled()
  await page.getByRole('link', {name:'返回运行总览'}).click()
  await expect(page.locator('.monitor-entry').first()).toBeVisible()
  await page.waitForTimeout(440)
  await shot('dashboard')
  await page.getByRole('button', { name:'切换明暗主题' }).click()
  await shot('dashboard-dark')
  await page.getByRole('button', { name:'切换明暗主题' }).click()
  await page.getByRole('button',{name:'暂停调度'}).click()
  await page.getByRole('button',{name:'启动调度'}).click()
  await expect(page.getByRole('button',{name:'暂停调度'})).toBeEnabled()
  expect(cli('tasks').enabled).toBe(true)
  await page.locator('[data-task="HomeCheck"]').click()
  await page.setViewportSize({ width: 390, height: 844 })
  await fits()
  await shot('schedule-mobile')
  await page.setViewportSize({ width: 1400, height: 950 })
  await expect(page.getByRole('link', { name: '账号队列' })).toHaveCount(0)
  await expect(page.getByRole('navigation', { name: '切换实例' })).toHaveCount(0)
  await page.getByRole('link', { name: '家园状态' }).click()
  await expect(page.locator('.plot')).toHaveCount(24)
  for (const width of [1024, 810, 390, 320]) {
    await page.setViewportSize({ width, height: 844 })
    await fits()
    if (width === 390) await shot('mobile')
  }
  await page.getByRole('button', { name: '切换明暗主题' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'modern-dark')
  await page.getByRole('button', { name: '使用说明' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await page.getByRole('link', { name: '运行状态' }).click()
  await expect(page.locator('dl')).toContainText('模拟演示')
  await page.context().setOffline(true)
  await expect(page.getByText('重新连接', { exact: true })).toBeVisible({ timeout: 12000 })
  await page.context().setOffline(false)
  await expect(page.locator('dl')).toBeVisible({ timeout: 12000 })
  // Feed an isolated device view through the same client, with synthetic counters.
  expect(sample).not.toHaveProperty("nodes")
  expect(sample.instances).toHaveLength(1)
  sample.view.payload.runtime = {
    mode: 'attached',
    index: 3,
    goal: 'home',
    render: 'null_trial',
    phase: 'home',
    detail: '家园已核验',
    ready: true,
    released: false,
    error: '',
    events: [{ at: 1700000000, phase: 'home', detail: '家园已核验' }],
    observer: { backend: 'null_trial', fps: 12, generation: 43, frame: 320, skipped: 640 },
  }
  await page.routeWebSocket('**/api/live/0', (ws) => ws.send(JSON.stringify(sample)))
  await page.reload()
  await expect(page.locator('.null-state')).toContainText('Vulkan 空渲染 · 已核验')
  await expect(page.locator('.null-state')).toContainText('已跳过 640 次绘制')
  await fits()
  await page.setViewportSize({ width: 1400, height: 950 })
  await fits()
  sample.view.payload.runtime.phase = 'unknown'
  await page.reload()
  await expect(page.locator('.null-state')).toContainText('环境恢复待核实')
  // The "start" dialog must not write anything until explicitly confirmed.
  sample.view.payload.runtime.phase = 'home'
  sample.view.source = 'device'
  sample.view.schedule.enabled = false
  sample.view.schedule.phase = 'paused'
  sample.view.schedule.tasks = sample.view.schedule.tasks.map(t => t.name === 'AutoFarm'
    ? { ...t, actions:true, enabled:true, state:'pending', nextRun:sample.view.read_at } : t)
  let writes = 0
  await page.route('**/api/settings/0', async route => {
    if (route.request().method() === 'POST') {
      writes++
      await route.abort()
    } else await route.continue()
  })
  await page.reload()
  await page.getByRole('link', {name:'运行总览'}).click()
  await page.getByRole('button', {name:'启动调度'}).click()
  await expect(page.getByRole('dialog')).toContainText('消耗背包种子')
  await page.getByRole('button', {name:'取消'}).click()
  await expect(page.getByRole('button', {name:'启动调度'})).toBeEnabled()
  expect(writes).toBe(0)
  sample.view.payload.home_state = JSON.parse(process.env.APAS_TEST_STATE)
  delete sample.view.payload.farm
  await page.reload()
  await page.locator('aside').getByRole('link', {name:'家园状态'}).click()
  await expect(page.locator('.model-plot')).toHaveCount(24)
  await expect(page.locator('.home-status')).toContainText('3200')
  await expect(page.locator('.home-status')).toContainText('农务驻守')
  await expect(page.getByRole('button', {name:'立即校准'})).toBeEnabled()
  await expect(page.getByRole('button', {name:'校准手工与加工'})).toBeVisible()
  await page.locator('.model-plot').nth(5).click()
  await expect(page.locator('.model-current')).toContainText('1-6')
  for (const width of [1400, 850, 390, 320]) {
    await page.setViewportSize({width, height:844})
    await fits()
  }
  expect(writes).toBe(0)
  expect(
    errors.filter((e) => !/ERR_INTERNET_DISCONNECTED|ERR_NETWORK_CHANGED|WebSocket connection/.test(e)),
  ).toEqual([])
  console.log('WebUI browser checks passed')
} finally {
  await browser.close()
}
