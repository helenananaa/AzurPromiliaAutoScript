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
  await page.getByRole('link', { name: '家园总览' }).click()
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
  await page.getByRole('link', { name: '家园总览' }).click()
  await expect(page.locator('.plot')).toHaveCount(18)
  cli('set', 'Home.Fields.ShowEmpty=true', '--yes')
  await expect(page.locator('.plot')).toHaveCount(24)
  await page.getByRole('tab', { name: '已成熟' }).click()
  await expect(page.locator('.plot')).toHaveCount(4)
  await page.locator('.plot').last().click()
  await expect(page.locator('.plot-info')).toContainText('格号 15')
  await page.getByRole('link', { name: '种子库存', exact: true }).click()
  await expect(page.locator('.low-stock')).toHaveCount(1)
  await page.getByRole('searchbox').fill('金麦')
  await expect(page.locator('tbody tr')).toHaveCount(2)
  await page.getByRole('link', { name: '任务计划' }).click()
  await expect(page.locator('.receipt')).toHaveCount(3)
  await expect(page.locator('[data-task]')).toHaveCount(5)
  await expect(page.getByRole('region', { name: '家园', exact: true }).locator('[data-task]')).toHaveCount(2)
  const master = page.getByRole('switch', { name: '启用任务调度' })
  await expect(master).toBeChecked()
  await shot('schedule')
  await master.click()
  await page.getByRole('button', { name: /保存 \(1\)/ }).click()
  await page.getByRole('button', { name: '确认保存' }).click()
  await expect(page.locator('.plan-summary')).toContainText('已暂停')
  expect(cli('tasks').enabled).toBe(false)
  await page.locator('[data-task="AutoFarm"]').click()
  await page.getByLabel('种子与品阶', { exact: true }).selectOption(JSON.stringify('310006'))
  await page.getByRole('spinbutton', { name: '每批上限' }).fill('13')
  await expect(page.getByText(/每批上限须为/)).toBeVisible()
  await page.getByRole('spinbutton', { name: '每批上限' }).fill('3')
  await page.getByRole('spinbutton', { name: '库存保留' }).fill('8')
  await page.getByLabel('策略模板', { exact: true }).selectOption(JSON.stringify('joint'))
  await expect(page.getByText('联合最优策略待接入，当前不会执行。')).toBeVisible()
  await page.getByLabel('策略模板', { exact: true }).selectOption(JSON.stringify('manual'))
  await page.getByRole('button', { name: /保存 \(3\)/ }).click()
  await page.getByRole('button', { name: '确认保存' }).click()
  await expect(page.getByRole('status')).toHaveText('家园任务已保存')
  await page.setViewportSize({width: 390, height: 844})
  await fits()
  await shot('garden-mobile')
  await page.locator('[data-task="HomeProduction"]').click()
  await page.getByRole('spinbutton', { name: '计划生产份数' }).fill('10')
  await expect(page.locator('.farm-budget')).toContainText('原料缺口 10')
  await page.getByRole('spinbutton', { name: '计划生产份数' }).fill('1')
  await fits()
  await page.setViewportSize({width: 1400, height: 950})
  await page.locator('.plan-summary').click()
  await expect(master).not.toBeChecked()
  cli('resume', '--yes')
  await expect(master).toBeChecked()
  await page.locator('[data-task="CropReview"]').click()
  await expect(page.getByRole('combobox', { name: '成功间隔' })).toBeVisible()
  await page.getByRole('combobox', { name: '成功间隔' }).selectOption({ label: '5 分钟' })
  await page.getByRole('button', { name: /保存 \(1\)/ }).click()
  await page.getByRole('button', { name: '确认保存' }).click()
  await expect(page.getByRole('status')).toHaveText('观测设置已保存')
  await expect(page.getByRole('combobox', { name: '成功间隔' })).toBeEnabled()
  await page.setViewportSize({ width: 390, height: 844 })
  await fits()
  await shot('schedule-mobile')
  await page.setViewportSize({ width: 1400, height: 950 })
  await page.getByRole('link', { name: '账号队列' }).click()
  await expect(page.locator('tbody tr')).toHaveCount(3)
  await expect(page.locator('tbody')).toContainText('ALAS')
  await shot('queue')
  await page.locator('.instance-tab').nth(2).click()
  await expect(page.getByRole('link', { name: '家园总览' })).toHaveCount(0)
  await expect(page.locator('.queue')).toBeVisible()
  await expect(page.locator('.plot')).toHaveCount(0)
  await page.locator('.instance-tab').nth(1).click()
  await page.getByRole('link', { name: '家园总览' }).click()
  await expect(page.locator('.plot')).toHaveCount(12)
  await page.locator('.instance-tab').first().click()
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
  sample.nodes = []
  sample.instances = sample.instances.slice(0, 1)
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
  expect(
    errors.filter((e) => !/ERR_INTERNET_DISCONNECTED|ERR_NETWORK_CHANGED|WebSocket connection/.test(e)),
  ).toEqual([])
  console.log('WebUI browser checks passed')
} finally {
  await browser.close()
}
