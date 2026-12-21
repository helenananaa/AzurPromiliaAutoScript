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
import { HomeStatus } from './HomeStatus'

import { SchedulePage } from '../pages/SchedulePage'
import { TaskConfig } from '../pages/TaskConfig'

const pages = [
  { path: 'schedule', label: '运行总览', Icon: CalendarClock },
  { path: 'overview', label: '家园状态', Icon: LayoutGrid },
  { path: 'planner', label: '联合规划', Icon: CalendarClock },
  { path: 'stock', label: '种子库存', Icon: Boxes },
  { path: 'settings', label: '观测设置', Icon: Settings2 },
  { path: 'device', label: '运行状态', Icon: Monitor },
]
const sources = { demo: '模拟演示', file: '离线快照', device: '设备观测' }
const time = (n: number | null) =>
  n == null ? '—' : new Date(n * 1000).toLocaleTimeString('zh-CN', { hour12: false })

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
            <Link to="/i/0/overview">返回控制台</Link>
          </>
        )}
      </main>
    )
  const { view } = packet
  const farm = view.payload.farm
  const runtime = view.payload.runtime
  const base = '/i/' + instance + '/'
  if (section === 'start' || (section === 'schedule' && !view.schedule && view.game === 'apas')) {
    return <Navigate replace to={base + (view.schedule ? 'schedule' : 'overview')} />
  }
  const home = view.payload.home_state
  const title = runtime && runtime.goal !== 'home' && page.path === 'overview' ? '设备总览' : page.label
  const dashboard = page.path === 'schedule'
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
        {location.pathname.startsWith('/apas/') && packet.instances.length > 1 ? (
          <InstanceTabs instances={packet.instances} />
        ) : (
          <div className="instance-tabs">
            <span className={'instance-tab current ' + view.status}>
              <Monitor size={15} /> {view.name} · {statusLabel[view.status]}
            </span>
          </div>
        )}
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
              runtime.goal === 'home' || ['overview', 'device'].includes(p.path),
          )
          .filter((p) => p.path !== 'schedule' || view.schedule)
          .filter((p) => p.path !== 'planner' || view.source === 'file')
          .map(({ Icon, path, label }) => (
            <NavLink className="nav" key={path} end to={base + path}>
              <Icon size={18} />
              {runtime && runtime.goal !== 'home' && path === 'overview' ? '设备总览' : label}
            </NavLink>
          ))}
        {view.schedule && <TaskCatalog key={view.id} plan={view.schedule} base={base}/>}
        <footer>
          <span>
            <Radio size={16} /> 本机服务已连接
          </span>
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
            {farm
              ? (view.source === 'demo' ? '模拟快照' : '家园快照') +
                '　' + farm.at.slice(0, 19).replace('T', ' ') + '  UTC+8'
              : view.currentTask}
          </span>
        </div>}
        {runtime && (page.path === 'device' || (page.path === 'overview' && runtime.goal !== 'home')) &&
          <Lifecycle runtime={runtime} />}
        {page.path === 'overview' && home ? (
          <HomeStatus view={view} state={home} session={session} />
        ) : runtime && runtime.goal !== 'home' && page.path === 'overview' ? null : page.path === 'device' ? (
          <Device packet={packet} />
        ) : page.path === 'schedule' ? (
          <SchedulePage view={view} session={session} task={task} />
        ) : page.path === 'planner' && view.source === 'file' ? (
          <TaskConfig key="offline" data={view} session={session} task="HomeProduction" />
        ) : page.path === 'settings' ? (
          <TaskConfig data={view} session={session} />
        ) : page.path === 'stock' && view.payload.last_farm ? (
          <><p className="warning">上次实测库存 · {view.payload.last_farm.at}，不包含推算产物。</p>
          <Inventory farm={view.payload.last_farm} /></>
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
            在「运行总览」启停调度，查看任务与运行日志。手机端点击左上角菜单配置任务。
          </p>
          <p>暂停调度后仍保留采样。仅单独授权的实机收播会话可以投种、领取整箱产物。</p>
          <p>
            地块按区块和格号排序。家园状态中的推算仅用于参考，展开上次实测详情可核对地块和小屋。立即校准只请求读取。
          </p>
          <p>设备观测需要匹配的空渲染观察器和前台家园场景。连接或核验失败时，请查看运行状态。</p>
        </Dialog>
      )}
    </>
  )
}
