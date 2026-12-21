import { useState } from 'react'
import { Clock3, Wheat, Factory, Soup, RefreshCw } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { CalibrationScope, HomeState, Overview } from '../api/types'
import { calibrate } from '../api/client'
import { Overview as FarmOverview } from './Farm'
import '../styles/home-state.css'

const scopes = { planting: '种植与小屋', production: '手工与加工', food: '餐桌' }
const phases: Record<string,string> = {
  empty: '空地', growing: '生长', dry: '需水', ripe: '成熟', unsupported: '特殊地块', unknown: '待核验',
}
const actions = { planted: '播种', harvested: '收割', watered: '浇水' }
const job = (n: number | null) => n === 1 ? '已驻守' : n === 0 ? '空闲' : '未知'
const duration = (n: number) => n < 60 ? n+' 秒' : Math.floor(n/60)+' 分 '+n%60+' 秒'

export function HomeStatus({ view, state, session }: {view: Overview; state: HomeState; session: string}) {
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [selected, select] = useState('')
  const planting = state.planting
  const observed = view.payload.farm ?? view.payload.last_farm
  const plot = planting?.plots.find(p => p.id === selected) ?? planting?.plots[0]
  const pending = state.pending.length > 0
  const disabled = busy || pending || !session || !view.config_revision

  async function refresh(scope: CalibrationScope | 'all') {
    if (!view.config_revision || disabled) return
    setBusy(true)
    setMessage('')
    try {
      await calibrate(view.id, session, view.config_revision, scope)
    } catch (e) {
      setMessage(e instanceof Error ? e.message : '请求未完成')
    } finally {
      setBusy(false)
    }
  }
  function caption(scope: CalibrationScope) {
    const age = state.ages[scope]
    const text = age == null ? '暂无读数' : state.stale.includes(scope) ? '已过期' :
      age < 2 ? '刚刚校准' : duration(age)+'前校准'
    return <div className="cal-heading">
      <div><h2>{scopes[scope]}</h2><small>{text}</small></div>
      <button className="text-button" disabled={disabled} onClick={() => refresh(scope)}>校准{scopes[scope]}</button>
    </div>
  }
  return <div className="home-status">
    <div className="cal-heading panel">
      <div><h2><Clock3/> {pending ? '等待新观测' : state.next == null ? '仅手动校准' :
          state.next ? duration(state.next)+'后校准' : '等待校准'}</h2>
        <small>假设奇波持续在线，按小屋顺序接续播种。未计移动、作业耗时、天赋和随机返种，执行前重新核实。</small>
      </div>
      <button className="button primary" disabled={disabled} onClick={() => refresh('all')}>
        <RefreshCw size={15}/>立即校准
      </button>
    </div>
    {message && <p className="warning" role="alert">{message}</p>}
    <div className="home-columns">
      <section className="panel">
        {caption('planting')}
        {planting ? <>
          <div className="cal-stats">
            <span>地块 <b>{planting.plots.length}</b></span>
            <span>预计队列 <b>{planting.queue} 颗</b></span>
            <span>预计收割 <b>{planting.counts.harvested} 次</b></span>
            <span>预计补种 <b>{planting.counts.planted} 次</b></span>
          </div>
          <div className="model-plots">{planting.plots.map(p => <button key={p.id}
            className={'model-plot '+p.state} onClick={() => select(p.id)} aria-pressed={p.id === plot?.id}>
            <small>{p.id}</small><strong>{p.name || phases[p.state]}</strong>
            <span>{p.estimated ? '预计' : ''}{p.name ? phases[p.state] : ''}</span>
          </button>)}</div>
          {plot && <p className="model-current">地块 {plot.id} · {plot.name || phases[plot.state]}
            {plot.grade != null && ' · '+plot.grade+' 星'} · {plot.estimated ? '推算' : '上次实测'}
            {plot.remaining != null && plot.remaining > 0 && ' · 预计 '+duration(plot.remaining)+' 后成熟'}</p>}
          {state.corrections.planting != null && <small>上轮校准发现 {state.corrections.planting} 块地与推算不符，队列差值 {state.corrections.queue} 颗。已按实测修正。</small>}
          {planting.warnings.map(w => <p key={w} className="warning">{w}</p>)}
          <h2><Wheat/>下一小时内的预计作业</h2>
          {planting.events.slice(0,6).map((e,i) => <div className="model-row" key={i}>
            <span>{e.after ? duration(e.after)+'后' : '尽快'}</span><span>地块 {e.plot}</span><b>{actions[e.action]} {e.name}</b>
          </div>)}
          {!planting.events.length && <p>当前没有可推算的农务事件。</p>}
          {planting.exhausted != null && <p>小屋队列{planting.exhausted ? '预计 '+duration(planting.exhausted)+' 后用尽' : '预计已用尽'}</p>}
          <Link className="more" to={'/i/'+view.id+'/stock'}>查看种子库存与小屋</Link>
        </> : <p>暂无有效地块，等待校准。</p>}
      </section>
      <div className="home-side">
        <section className="panel">
          {caption('food')}
          <div className="model-row"><span><Soup size={16}/> 餐桌上次余量</span><b>{state.food ?? '—'} 点</b></div>
          <div className="model-row"><span>推算余量</span><b>{state.foodEstimate ?? '—'} 点</b></div>
          <small>{state.foodRate ? '按两次读数间净消耗约 '+state.foodRate+' 点/小时推算。' : '需要连续、可比较的下降读数才能估计消耗。'}</small>
          <h2>农务驻守</h2>
          {planting?.jobs.map(j => <div className="model-row" key={j.name}>
            <span>{j.name}</span><b>{job(j.assigned)}</b><span>{j.hourly == null ? '—' : j.hourly+' 点/工作小时'}</span>
          </div>)}
          <small>工时耗量是基础饱食消耗。暂未读取个体饱食度，不直接扣减餐桌。</small>
        </section>
        <section className="panel">
          {caption('production')}
          {state.production?.map((s,i) => <div className="model-row" key={i}>
            <span><Factory size={15}/> {s.name}</span><span>{job(s.assigned)}</span>
            <b>{s.queued == null ? '队列未知' : s.queued ? '排队 '+s.queued : s.state === 1 ? '空闲' : '待核实'}</b>
          </div>)}
          {!state.production?.length && <p>{state.production ? '没有观测到加工设施' : '缺少生产观测'}</p>}
          {state.corrections.production && <p>设施队列或工位有变化，已更新。</p>}
          <small>设施显示上次观测的队列。工单剩余时间未核实。</small>
        </section>
      </div>
    </div>
    {observed && <details className="panel">
      <summary>上次实测详情 · {observed.at}</summary>
      <FarmOverview farm={observed} id={view.id}/>
    </details>}
  </div>
}
