import { useEffect, useRef, useState } from 'react'
import { Calculator, ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { previewJoint } from '../api/client'
import type { Change, JointPlan, Overview } from '../api/types'
import '../styles/joint.css'

type Props = {
  data: Overview
  session: string
  revision: string
  changes: Change[]
  production: boolean
  disabled: boolean
}

const format = (n: number) => n.toLocaleString('zh-CN', { maximumFractionDigits: 2 })

export function JointPreview({ data, session, revision, changes, production, disabled }: Props) {
  const [plan, setPlan] = useState<JointPlan>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  async function calculate() {
    const token = new AbortController()
    controller.current = token
    setBusy(true)
    setPlan(undefined)
    setError('')
    try {
      setPlan(await previewJoint(data.id, session, revision, changes, token.signal))
    } catch (e) {
      if (!token.signal.aborted) setError(e instanceof Error ? e.message : '未取得方案')
    } finally {
      if (!token.signal.aborted) setBusy(false)
    }
  }
  return <section aria-label="联合规划试算" className="joint-preview">
    <div className="joint-title">
      <div>
        <strong>星原档案室 · 联合规划</strong>
        <p>按{changes.length ? '当前草稿' : '已保存设置'}试算，不保存、不操作游戏。</p>
      </div>
      <button className="button" type="button" disabled={disabled || busy || !(data.payload.farm || data.payload.last_farm)} onClick={calculate}>
        <Calculator size={16}/>{busy ? '正在求解…' : plan ? '重新试算' : '立即试算'}
      </button>
    </div>
    {data.source !== 'file' && <Link to={'/i/'+data.id+'/schedule/'+(production ? 'AutoFarm' : 'HomeProduction')}>
      {production ? '种子保留和批量由自动种地设置' : '在家园生产中设置时长、行情和饱腹目标'} <ChevronRight size={14}/>
    </Link>}
    {!data.payload.farm && <p>{data.payload.last_farm ? '试算使用上次实测库存 · '+data.payload.last_farm.at : '正在等待家园快照'}</p>}
    {error && <p className="warning" role="alert">{error}</p>}
    {plan && <div className="joint-results" aria-live="polite">
      <div className="joint-numbers">
        <div>{plan.hours} 小时预计售额<b>{format(plan.value)}</b></div>
        <div>可用田地<b>{plan.plots} 块</b></div>
        <div>加工设施<b>{plan.stations} 座</b></div>
        <div>建议补饼<b>{plan.need} 份</b></div>
      </div>
      <strong>{plan.pick ? '下一批 · '+plan.pick.name+' × '+plan.pick.count : plan.reason}</strong>
      <p>餐桌 {plan.food == null ? '未知' : format(plan.food)} 点 · 背包饼可恢复 {format(plan.cakes)} 点 · 已读 {plan.materials} 组物料</p>
      {plan.notes.map(note => <p key={note}>{note}</p>)}
      <details open={!!plan.seeds.length}>
        <summary>建议播种 · {plan.seeds.length} 种</summary>
        {plan.seeds.map(row => <div key={row.name}>{row.name}<b>{row.count} 颗</b></div>)}
        {!plan.seeds.length && <p>没有新增用种需求</p>}
      </details>
      <details><summary>加工用量 · {plan.recipes.length} 项</summary>
        {plan.recipes.map((row,i) => <div key={i}>{row.station} · {row.name}<b>{format(row.count)} 批</b></div>)}
      </details>
      <details><summary>预计销售 · {plan.sales.length} 项</summary>
        {plan.sales.map(row => <div key={row.name}>{row.name} × {format(row.count)}<b>{format(row.value)} 币</b></div>)}
      </details>
      <p>快照 {plan.at.slice(5,19).replace('T',' ')} · 含库存价值。小数为期望量，不代表已完成或净利润。</p>
    </div>}
  </section>
}
