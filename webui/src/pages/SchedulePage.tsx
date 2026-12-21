import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowLeft, CalendarClock, ChevronDown, ClipboardCheck, Clock3, ListOrdered, Pause, Play,
  Sprout, PackageOpen, Wheat, Grid2X2, Terminal, ArrowDownToLine, Search, X,
} from 'lucide-react'
import type { Overview, Schedule } from '../api/types'
import { saveSettings } from '../api/client'
import { statusLabel } from '../api/session'
import { Dialog } from '../components/Dialog'
import { TaskQueue } from '../components/TaskQueue'
import { TaskConfig } from './TaskConfig'

const labels = {
  pending: '待执行', waiting: '等待中', running: '运行中', paused: '已暂停',
  blocked: '无任务', error: '异常暂停',
}
const stats = [['running', '运行中'], ['pending', '待执行'], ['waiting', '等待中']] as const

function countdown(epoch: number, readAt: string) {
  const seconds = Math.ceil(epoch - Date.parse(readAt) / 1000)
  if (!Number.isFinite(seconds)) return '—'
  if (seconds <= 0) return '已到期'
  return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map(n => String(n).padStart(2, '0')).join(':')
}

type Props = { view: Overview; session: string; task?: string }
type PanelProps = Props & { plan: Schedule }

function Scheduler({ plan, session, view, dirty }: PanelProps & { dirty: boolean }) {
  const [confirm, setConfirm] = useState<string>()
  const [submitting, setSubmitting] = useState<string>()
  const [error, setError] = useState('')
  const revision = view.config_revision
  const enabled = plan.enabled
  const active = plan.tasks.find(t => t.name === plan.current)
  const next = plan.tasks.find(t => t.enabled && t.state !== 'running')
  const live = plan.tasks.some(t => t.actions)
  const disabled = !session || !revision || !!submitting || !!plan.warning
  const waiting = enabled && !active && !view.payload.farm && !view.payload.home_state && plan.phase === 'pending'
  const status = active && !enabled ? '暂停中' : waiting ? '等待家园' : labels[plan.phase]
  useEffect(() => {
    if (!submitting) return
    if (submitting === revision) {
      setSubmitting(undefined)
      return
    }
    const timer = window.setTimeout(() => {
      setError('尚未收到调度状态，请核对后重试。')
      setSubmitting(undefined)
    }, 10000)
    return () => clearTimeout(timer)
  }, [submitting, revision])

  async function change(expected: string) {
    if (disabled) return
    setError('')
    setSubmitting('saving')
    try {
      const result = await saveSettings(view.id, session, expected, [
        { path: 'Plan.Scheduler.Enable', value: !enabled },
      ])
      setSubmitting(result.revision)
    } catch (e) {
      setError(e instanceof Error ? e.message : '无法更新任务调度')
      setSubmitting(undefined)
    } finally {
      setConfirm(undefined)
    }
  }

  return <section className="scheduler-widget panel" aria-label="调度器">
    <div className="scheduler-title">
      <h2><CalendarClock/>调度器</h2>
      <span className={'scheduler-phase '+plan.phase}>{status}</span>
    </div>
    <div className="scheduler-stats">
      {stats.map(([key, title]) => <div key={key} className={key}>
        <strong>{plan.tasks.filter(t => t.state === key).length}</strong>
        <span>{title}</span>
      </div>)}
    </div>
    <div className="next-up">
      <Clock3 size={14}/>
      <span>{active ? '当前' : enabled ? '下一个' : '恢复后'}</span>
      <b>{active?.title ?? next?.title ?? '暂无任务'}</b>
      {!active && enabled && !waiting && plan.next_run != null && <time>{countdown(plan.next_run,view.read_at)}</time>}
    </div>
    <button type="button" className={'schedule-switch ' + (enabled ? 'pause' : 'start')}
      disabled={disabled || (!enabled && dirty)}
      onClick={() => {
        if (!revision) return
        if (!enabled && live && plan.tasks.some(t => t.actions && t.enabled)) setConfirm(revision)
        else void change(revision)
      }}>
      {enabled ? <Pause size={15} fill="currentColor"/> : <Play size={15} fill="currentColor"/>}
      {submitting ? '正在更新…' : enabled ? '暂停调度' : '启动调度'}
    </button>
    {dirty && !enabled && <small>请先保存或撤销修改，再启动调度。</small>}
    {(error || plan.warning) && <p role="alert" className="warning">{error || plan.warning}</p>}
    {confirm && <Dialog title={'启动 ' + view.name + ' 的调度？'} busy={!!submitting}
      close={() => setConfirm(undefined)} footer={<>
        <button className="button" onClick={() => setConfirm(undefined)}>取消</button>
        <button className="button primary" disabled={disabled || confirm !== revision}
          onClick={() => change(confirm)}>确认启动</button>
      </>}>
      <p>自动种地已启用，运行后可能消耗背包种子并领取整箱产物。</p>
      {confirm !== revision && <p role="alert">设置已更新，请关闭后重新核对。</p>}
    </Dialog>}
  </section>
}

function Resources({ view }: { view: Overview }) {
  const farm = view.payload.farm
  const state = view.payload.home_state
  if (!farm && state) return <section className="panel waiting-home">
    <Sprout size={22}/><div><strong>家园推算中</strong>
      <p>小屋预计剩余 {state.planting?.queue ?? '—'} 颗种子 · 上次餐桌读数 {state.food ?? '—'} 点</p>
    </div><Link to={'/i/'+view.id+'/overview'}>家园状态</Link>
  </section>
  if (!farm) return <section className="panel waiting-home" aria-label="家园观测状态">
    <Sprout size={22} />
    <div><strong>{view.currentTask}</strong>
      <p>核验家园后显示作物、库存与待领产物。当前不会执行家园任务。</p>
    </div>
    <Link to={'/i/'+view.id+'/device'}>运行状态</Link>
  </section>
  const crops = farm?.plots.flatMap(p => p.crop ? [p.crop] : [])
  const summaries = [
    { title: '在田作物', value: crops?.length, extra: farm ? ' / '+farm.plots.length : '', Icon: Grid2X2 },
    { title: '已成熟', value: crops?.filter(c => c.state === 4).length, Icon: Wheat },
    { title: '种子库存', value: farm?.stock.reduce((n, s) => n+s.quantity, 0), Icon: Sprout },
    { title: '待领取', value: farm?.pending.reduce((n, s) => n+s.quantity, 0), Icon: PackageOpen },
  ]
  return <div className="resource-strip" aria-label="家园资源">
    {summaries.map(({ title, value, extra, Icon }, i) =>
      <Link key={title} to={'/i/'+view.id+(i > 1 ? '/stock' : '/overview')}>
        <i><Icon size={19}/></i>
        <div><span>{title}</span><strong>{value?.toLocaleString('zh-CN') ?? '—'}<small>{extra}</small></strong></div>
      </Link>)}
  </div>
}

function Monitor({view, plan}: {view: Overview; plan: Schedule}) {
  const [history, setHistory] = useState(false)
  const [query, setQuery] = useState('')
  const [follow, setFollow] = useState(true)
  const scroller = useRef<HTMLDivElement>(null)
  const log = view.logs.entries
  const rows = history ? plan.history.map((r, i) => ({
    key: r.at+r.name+i, at: r.at,
    label: r.success ? '通过' : '未确认', issue: !r.success,
    message: (plan.tasks.find(t => t.name === r.name)?.title ?? r.name) + ' · ' + r.detail,
  })) : log.map(e => ({
    key: e.id, at: e.at, label: statusLabel[e.level], issue: ['error','unknown','failed'].includes(e.level),
    message: e.text,
  }))
  const matches = rows.filter(r => (r.label + r.message).toLowerCase().includes(query.trim().toLowerCase()))
  useEffect(() => {
    const el = scroller.current
    if (el && !history && follow) el.scrollTop = el.scrollHeight
  }, [follow, history, log.at(-1)?.id, query])
  return <section className="activity-monitor panel" aria-label="运行监视">
    <div className="monitor-toolbar">
      <div className="monitor-modes">
        <button aria-pressed={!history} onClick={() => setHistory(false)}><Terminal size={16}/>运行日志</button>
        <button aria-pressed={history} onClick={() => setHistory(true)}><ClipboardCheck size={16}/>核验记录</button>
      </div>
      <div className="log-filter"><Search size={14}/>
        <input value={query} placeholder="筛选内容" aria-label="筛选记录" onChange={e => setQuery(e.target.value)}/>
        {query && <button aria-label="清空筛选" onClick={() => setQuery('')}><X size={14}/></button>}
      </div>
    </div>
    <div className="monitor-scroll" key={String(history)} ref={scroller} tabIndex={0}
      onScroll={e => {
        const el = e.currentTarget
        if (!history) setFollow(el.scrollTop + el.clientHeight >= el.scrollHeight - 12)
      }}>
      {matches.map(row => <div className={'monitor-entry ' + (history ? 'receipt ' : '') + (row.issue ? 'issue' : '')}
        key={row.key}>
        <time title={row.at}>{row.at.slice(11, 19)}</time><b>{row.label}</b><span>{row.message}</span>
      </div>)}
      {!matches.length && <p className="monitor-empty">{query ? '没有匹配的记录' : history ? '暂无核验记录' : '等待运行日志'}</p>}
    </div>
    <div className="monitor-bottom">
      <span>{history ? '最近核验' : '本次会话'} · {matches.length} 条</span>
      {!history && <button aria-pressed={follow} onClick={() => setFollow(!follow)}>
        <ArrowDownToLine size={14}/>{follow ? '自动跟随' : '恢复跟随'}
      </button>}
    </div>
  </section>
}

export function SchedulePage({view, session, task}: Props) {
  const [dirty, setDirty] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const plan = view.schedule
  if (!plan) return null
  const selected = plan.tasks.find(t => t.name === task)
  const live = plan.tasks.some(t => t.actions)
  const tripped = plan.tasks.filter(t => t.failures >= 3)
  return <div className="schedule-page">
    <div className="dashboard-heading">
      <h1>{selected ? <><Link aria-label="返回运行总览" to={'/i/'+view.id+'/schedule'}><ArrowLeft size={18}/></Link>
        <span>{selected.group} /</span> {selected.title}</> : '运行总览'}</h1>
      <small>{view.source === 'demo' ? '模拟演示' : live ? '实机收播已授权' : '种地仅预演'} · {view.read_at.slice(11,19)}</small>
    </div>
    <div className="scheduler-rail">
      <Scheduler plan={plan} session={session} view={view} dirty={dirty}/>
      <button className="queue-mobile" aria-expanded={expanded} onClick={()=>setExpanded(!expanded)}>
        <ListOrdered size={16}/>任务队列 · {plan.tasks.filter(t=>t.enabled).length}<ChevronDown size={16}/>
      </button>
      <div className={'queue-panel panel' + (expanded ? ' expanded' : '')}>
        <TaskQueue instance={view.id} data={plan}/>
        {tripped.map(t => <Link className="trip-link" key={t.name} to={'/i/'+view.id+'/schedule/'+t.name}>
          {t.title}核验失败，已暂停。核对后关闭并重新启用。
        </Link>)}
      </div>
    </div>
    <div key={selected?.name ?? 'monitor'} className={'scheduler-main'+(selected ? ' editing' : '')}>
      {selected ? <TaskConfig key={selected.name} data={view} session={session} task={selected.name} onDirty={setDirty}/>
        : <><Resources view={view}/><Monitor view={view} plan={plan}/></>}
    </div>
  </div>
}
