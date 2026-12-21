import { useState } from 'react'
import { Link, Navigate, NavLink, useParams } from 'react-router-dom'
import {
  CalendarClock,
  Boxes,
  CircleHelp,
  Clock3,
  Eye,
  House,
  LayoutGrid,
  ListOrdered,
  Menu,
  Monitor,
  Moon,
  Radio,
  Settings2,
  Sprout,
  Sun,
  TriangleAlert,
} from 'lucide-react'
import { InstanceTabs } from '../components/InstanceTabs'
import { TaskCatalog } from '../components/TaskCatalog'
import { Dialog } from '../components/Dialog'
import { statusLabel, useSession } from '../api/session'
import type { DeviceRuntime, Packet } from '../api/types'
import { Inventory, Overview } from './Farm'

import { SchedulePage } from '../pages/SchedulePage'
import { TaskConfig } from '../pages/TaskConfig'

const pages = [
  { path: 'schedule', label: '运行总览', Icon: CalendarClock },
  { path: 'overview', label: '家园总览', Icon: LayoutGrid },
  { path: 'planner', label: '联合规划', Icon: CalendarClock },
  { path: 'stock', label: '种子库存', Icon: Boxes },
  { path: 'queue', label: '账号队列', Icon: ListOrdered },
  { path: 'settings', label: '观测设置', Icon: Settings2 },
  { path: 'device', label: '运行状态', Icon: Monitor },
]
const sources = { demo: '模拟演示', file: '离线快照', device: '设备观测' }
const time = (n: number | null) =>
  n == null ? '—' : new Date(n * 1000).toLocaleTimeString('zh-CN', { hour12: false })
const policy = { resident: '常驻', elastic: '弹性', queued: '轮换' }

function Queue({ packet }: { packet: Packet }) {
  const node = packet.nodes[0]
  if (!node)
    return (
      <section className="panel">
        <h2>
          <Eye />
          只读观测
        </h2>
        <p>当前来源未加入调度。使用 --demo 可以查看跨游戏模拟轮换。</p>
      </section>
    )
  return (
    <section className="panel">
      <div className="row heading">
        <h2>
          <ListOrdered />
          本机队列
        </h2>
        <b>
          槽位 {node.used} / {node.slots}
        </b>
      </div>
      <p>{location.pathname.startsWith('/apas/') ? '本页列出星原实例。全部游戏及共享槽位请查看本机总览。' : '演示使用模拟驱动，槽位会自动交接。家园样例保持不变。'}</p>
      <div className="scroll">
        <table className="queue">
          <thead>
            <tr>
              {['实例', '游戏', '模式', '优先级', '状态', '排位', '唤醒时间', '任务到期'].map((v) => (
                <th key={v}>{v}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {node.profiles.map((row) => {
              const account = packet.instances.find((i) => i.key === row.id)!
              return (
                <tr key={row.id}>
                  <td>
                    <Link to={'/i/' + account.id + '/overview'}>{account.name}</Link>
                  </td>
                  <td>{row.game.toUpperCase()}</td>
                  <td>{policy[row.mode]}</td>
                  <td>{row.priority}</td>
                  <td>
                    {statusLabel[account.status]} {row.successor && '→ ' + row.successor}
                  </td>
                  <td>{row.position ?? '—'}</td>
                  <td>{time(row.wake_at)}</td>
                  <td>{time(row.next_run)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function Lifecycle({ runtime: r }: { runtime: DeviceRuntime }) {
  const goal = {
    android: 'Android 就绪',
    foreground: '游戏前台',
    world: '场景加载完成',
    home: '家园快照核验',
  }[r.goal]
  return (
    <section className="panel lifecycle">
      <div className="row heading">
        <h2>
          <Monitor /> MuMu {r.index} · {r.mode === 'managed' ? '本轮托管' : '外部连接'}
        </h2>
        <b className={r.error || r.phase === 'unknown' ? 'issue' : 'good'}>{r.detail}</b>
      </div>
      <p>
        目标 · {goal}。
        {r.mode === 'managed'
          ? '结束时仅关闭本轮启动且归属匹配的实例。'
          : r.render === 'null_trial'
            ? '结束时撤销临时图形层，保留外部模拟器。'
            : '结束时保留游戏和模拟器。'}
      </p>
      {r.render === 'null_trial' && (
        <div className="null-state">
          <strong>
            {r.restored
              ? '环境已恢复'
              : r.phase === 'unknown'
                ? '环境恢复待核实'
                : r.phase === 'restoring'
                  ? '正在恢复环境'
                  : r.phase === 'failed'
                    ? '空渲染未通过'
                    : r.observer
                      ? 'Vulkan 空渲染 · 已核验'
                      : 'Vulkan 空渲染 · 待核验'}
          </strong>
          {r.observer && (
            <>
              <span>限制 {r.observer.fps} Hz</span>
              <span>采样 #{r.observer.generation}</span>
              <span>逻辑帧 {r.observer.frame.toLocaleString()}</span>
              <span>已跳过 {r.observer.skipped.toLocaleString()} 次绘制</span>
            </>
          )}
        </div>
      )}
      <div className="milestones">
        {r.events.map((e, i) => (
          <div key={i}>
            <small>{time(e.at)}</small>
            <strong>{e.detail}</strong>
          </div>
        ))}
      </div>
      {r.error && r.error !== r.detail && <p className="warning">{r.error}</p>}
      {r.goal !== 'home' && r.render !== 'null_trial' && (
        <p>普通游戏进程不提供家园观测。家园巡检需要单独核验观察器和场景。</p>
      )}
    </section>
  )
}

function Device({ packet: { view } }: { packet: Packet }) {
  const data = view.payload
  return (
    <section className="panel">
      <h2>
        <Radio />
        数据来源
      </h2>
      <dl>
        {[
          ['实例', view.name],
          ['游戏', view.game.toUpperCase()],
          ['来源', sources[view.source]],
          ['状态', statusLabel[view.status] + ' · ' + view.currentTask],
          ['渲染后端', data.backend],
          ['快照代次', data.generation],
          ['采样时间', data.sampled_at],
          ['家园时间', data.farm?.at],
          ['服务心跳', view.read_at],
        ].map(
          ([k, v]) =>
            v != null && (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ),
        )}
      </dl>
      <h2>
        <Clock3 />
        观测记录
      </h2>
      {[...view.logs.entries].reverse().map((e) => (
        <p key={e.id}>
          {e.at.slice(11, 19)}　{statusLabel[e.level]} · {e.text}
        </p>
      ))}
    </section>
  )
}

export function App() {
  const { instance, '*': path } = useParams()
  const { packet, session, failure, reconnect } = useSession(Number(instance))
  const [help, setHelp] = useState(false)
  const [menu, setMenu] = useState(false)
  const [dark, setDark] = useState(document.documentElement.dataset.theme === 'modern-dark')
  const [section, task] = (path || '').split('/')
  const page = pages.find((p) => p.path === section) ?? pages[1]!
  if (!packet)
    return (
      <main className="loading">
        <Sprout />
        {failure || '正在连接本机控制台…'}
        {failure && (
          <>
            <button onClick={reconnect}>重新连接</button>
            <Link to="/i/0/overview">返回首个实例</Link>
          </>
        )}
      </main>
    )
  const { view, nodes } = packet
  const farm = view.payload.farm
  const node = nodes[0]
  const runtime = view.payload.runtime
  const base = '/i/' + instance + '/'
  if (section === 'start' || (section === 'schedule' && !view.schedule && view.game === 'apas')) {
    return <Navigate replace to={base + (view.schedule ? 'schedule' : 'overview')} />
  }
  const other = view.game !== 'apas' && !['device', 'queue'].includes(page.path)
  const title = runtime && page.path === 'overview' && !farm ? '设备总览' : other ? view.name : page.label
  const dashboard = page.path === 'schedule' && !other
  return (
    <>
      <header>
        {view.schedule && <button className="catalog-mobile icon-button" aria-label="任务配置"
          onClick={() => setMenu(true)}><Menu size={18}/></button>}
        {location.pathname.startsWith('/apas/') ? (
          <a href="/" className="brand" aria-label="返回本机总览" style={{fontSize: 15}}>← 总览 · APAS</a>
        ) : <Link className="brand" to={base + 'start'}>
          <i>
            <Sprout size={23} />
          </i>
          APAS
        </Link>}
        <InstanceTabs instances={packet.instances} />
        <span className="source">
          <Eye size={15} />
          {sources[view.source]} · {runtime?.render === 'null_trial' ? '空渲染会话' : '游戏只读'}
        </span>
        <button
          className="icon-button"
          aria-label="切换明暗主题"
          onClick={() => {
            const theme = dark ? 'modern-light' : 'modern-dark'
            setDark(!dark)
            document.documentElement.dataset.theme = theme
            try {
              localStorage.setItem(location.pathname.startsWith('/apas/') ? 'autoscript.theme' : 'apas.theme', theme)
            } catch {
              /* optional preference */
            }
          }}
        >
          {dark ? <Sun /> : <Moon />}
        </button>
        <button className="icon-button" aria-label="使用说明" onClick={() => setHelp(true)}>
          <CircleHelp />
        </button>
      </header>
      <aside aria-label="控制台">
        <small>控制台</small>
        {pages
          .filter(
            (p) =>
              !runtime ||
              (p.path !== 'queue' && (runtime.goal === 'home' || ['overview', 'device'].includes(p.path))),
          )
          .filter((p) => p.path !== 'schedule' || view.schedule)
          .filter((p) => p.path !== 'planner' || view.source === 'file')
          .filter((p) => view.game === 'apas' || ['queue', 'device'].includes(p.path))
          .map(({ Icon, path, label }) => (
            <NavLink className="nav" key={path} end to={base + path}>
              <Icon size={18} />
              {runtime && path === 'overview' && !farm ? '设备总览' : label}
            </NavLink>
          ))}
        {view.schedule && <TaskCatalog key={view.id} plan={view.schedule} base={base}/>}
        <footer>
          <span>
            <Radio size={16} /> 本机服务已连接
          </span>
          {node && (
            <Link to={base + 'queue'}>
              {location.pathname.startsWith('/apas/') ? '共享槽位' : '模拟槽位'} {node.used} / {node.slots}
            </Link>
          )}
        </footer>
      </aside>
      {menu && view.schedule && <Dialog title="选择任务" close={() => setMenu(false)}>
        <TaskCatalog plan={view.schedule} base={base} close={() => setMenu(false)}/>
      </Dialog>}
      <main key={instance} className={dashboard ? 'dashboard' : ''}>
        {!dashboard && <div className="hero">
          <small>
            <House size={14} />
            {view.game.toUpperCase()}　/　{view.name}
          </small>
          <h1>{title}</h1>
          <span>
            {page.path === 'queue' || other
                ? node
                  ? '本机模拟调度 · ' + node.profiles.length + ' 个实例'
                  : '未启用调度'
                : farm
                  ? (view.source === 'demo' ? '模拟快照' : '家园快照') +
                    '　' +
                    farm.at.slice(0, 19).replace('T', ' ') +
                    '  UTC+8'
                  : view.currentTask}
          </span>
        </div>}
        {runtime && ['device', 'overview'].includes(page.path) && <Lifecycle runtime={runtime} />}
        {runtime && !farm && page.path === 'overview' ? null : page.path === 'queue' || other ? (
          <Queue packet={packet} />
        ) : page.path === 'device' ? (
          <Device packet={packet} />
        ) : page.path === 'schedule' ? (
          <SchedulePage view={view} session={session} task={task} />
        ) : page.path === 'planner' && view.source === 'file' ? (
          <TaskConfig key="offline" data={view} session={session} task="HomeProduction" />
        ) : page.path === 'settings' ? (
          <TaskConfig data={view} session={session} />
        ) : !farm ? (
          <section className="panel">
            <h2>
              <TriangleAlert />
              {statusLabel[view.status]}
            </h2>
            <p>{view.currentTask}</p>
            <Link to={base + 'device'}>查看运行状态</Link>
          </section>
        ) : page.path === 'stock' ? (
          <Inventory farm={farm} />
        ) : (
          <Overview farm={farm} id={view.id} />
        )}
      </main>
      {help && (
        <Dialog title="使用说明" close={() => setHelp(false)}>
          <p>观测设置仅影响本机数据展示和采样，不会启动游戏、播种或领取产物。</p>
          <p>
            在「运行总览」启停调度，查看已启用的任务与运行日志。通过任务配置目录选择任一任务，包括未启用的任务。移动端点击左上角菜单打开目录。
          </p>
          <p>暂停调度后仍保留采样。演示数据不会影响游戏。实机授权会话可以投种、领取整箱产物。</p>
          <p>
            地块按区块和格号排序，排列不代表地图位置。选择地块可查看当前阶段进度与预计成熟时间。无种子不代表可以播种。
          </p>
          <p>设备观测需要匹配的空渲染观察器和前台家园场景。连接或核验失败时，请查看运行状态。</p>
        </Dialog>
      )}
    </>
  )
}
