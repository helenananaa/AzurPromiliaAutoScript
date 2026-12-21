/* Adapted wess09/AzurPilot frontend/src/pages/TaskConfig.tsx · c8ddc0c6f · GPL-3.0-only · modified 2026-12-20 */
import { useEffect, useState } from 'react'
import { useBlocker } from 'react-router-dom'
import { LockKeyhole, Save, Undo2, Settings2 } from 'lucide-react'
import { readSettings, saveSettings } from '../api/client'
import { htmlToPlainText } from '../app/htmlText'
import type { Field, Overview, Settings, Value } from '../api/types'
import { FieldInput } from '../components/FieldInput'
import { Dialog } from '../components/Dialog'
import { JointPreview } from '../components/JointPreview'

export function TaskConfig({
  data,
  session,
  task = 'Home',
  onDirty,
}: {
  data: Overview
  session: string
  task?: string
  onDirty?: (dirty: boolean) => void
}) {
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState('')
  const [loaded, setLoaded] = useState<Settings>()
  const [edits, setEdits] = useState<Record<string, Value>>({})
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const changes = Object.entries(edits).map(([path, value]) => ({ path, value }))
  const dirty = changes.length > 0
  useEffect(() => {
    onDirty?.(dirty)
    return () => onDirty?.(false)
  }, [onDirty, dirty])
  const stale = loaded && loaded.revision !== data.config_revision
  const blocker = useBlocker(dirty)
  const revision = dirty && loaded ? loaded.revision : data.config_revision
  useEffect(() => {
    if (!dirty) return
    function before(event: BeforeUnloadEvent) {
      event.preventDefault()
      event.returnValue = true
    }
    window.addEventListener('beforeunload', before)
    return () => window.removeEventListener('beforeunload', before)
  }, [dirty])
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    readSettings(data.id, controller.signal)
      .then((doc) => {
        if (!controller.signal.aborted) setLoaded(doc)
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message)
      })
    return () => controller.abort()
  }, [revision, data.id, attempt])
  const panel = loaded?.panels.find((t) => t.name === task)
  const inactive = !!stale || !session || busy || !loaded?.writable || !!error
  const reload = () => {
    setEdits({})
    setLoaded(undefined)
    setAttempt((n) => n + 1)
  }
  async function submit() {
    if (!loaded || inactive || !dirty) return
    setBusy(true)
    try {
      const result = await saveSettings(data.id, session, loaded.revision, changes)
      setSaved(result.message)
      reload()
    } catch (e) {
      setError(e instanceof Error ? e.message : '保存失败')
    } finally {
      setBusy(false)
      setConfirming(false)
    }
  }
  if (error && !loaded)
    return (
      <div className="page-card empty">
        <p>{error}</p>
        <button className="button" onClick={reload}>
          重试
        </button>
      </div>
    )
  if (!loaded) return <div className="page-card empty">正在读取观测设置…</div>
  if (!panel) return <div className="page-card empty">当前实例未提供此配置。</div>
  const live = data.schedule?.tasks.some(t => t.actions) && (task === 'AutoFarm' || task === 'Plan')
  const fields = panel.groups.flatMap(g => g.items)
  const val = (arg: string) => {
    const f = fields.find(item => item.arg === arg)
    return f ? edits[f.path] ?? f.value : ''
  }
  const invalid = fields.find(f => f.bounds && (!/^(0|[1-9]\d*)$/.test(String(val(f.arg))) ||
    Number(val(f.arg)) < f.bounds[0] || Number(val(f.arg)) > f.bounds[1]))
  const item = Number(val('Seed'))
  const farm = data.payload.farm
  const stack = farm?.stock.find(r => r.item === item)
  const amount = farm ? (stack?.quantity ?? 0) : undefined
  const planted = stack?.name ? farm?.plots.filter(p => p.crop?.name === stack.name).length : undefined
  const status = !farm ? '等待家园快照' : !amount ? '没有该品阶库存' :
    farm.pending.length ? (val('Collect') ? '先领取整箱，再核对库存' : '收获箱有待领物品') :
    farm.queue.length ? '已有种子排队' : planted ? '同品种正在生长' :
    farm.workers.some(w => w !== 1) ? '工位未就绪' : ''
  const preview = Math.min(Number(val('Batch')), Math.max(0,(amount ?? 0)-Number(val('Reserve'))),
    farm?.plots.filter(p => !p.crop).length ?? 0)
  const target = Number(val('Orders')) * Number(val('Cost'))
  const shortage = Math.max(0, target - Number(val('Stock')))
  const allowEdit = panel.groups.some((group) => group.items.some((item) => item.editable))
  const joint = val('Mode') === 'joint' || (data.source === 'file' && task === 'HomeProduction')
  const production = task === 'HomeProduction'
  function shown(f: Field) {
    const group = f.path.split('.')[1]
    if (group === 'Scheduler') return f.arg === 'SuccessInterval'
    if (group === 'JointFarm' && !live) return false
    if (task === 'AutoFarm' && f.arg === 'Collect' && !live) return false
    if (group === 'Joint' || group === 'JointFarm') return joint
    if (!joint || f.arg === 'Mode') return true
    return group !== 'Materials' && f.arg !== 'Seed'
  }
  const enable = fields.find(f => f.path === task + '.Scheduler.Enable')
  function edit(field: Field, next: Value) {
    setSaved('')
    setEdits(prev => {
      const result = { ...prev }
      if (next === field.value) delete result[field.path]
      else result[field.path] = next
      return result
    })
  }
  return (
    <section className="task-config-settings panel">
      {enable ? (
        <div className="task-enable">
          <div>
            <label htmlFor={enable.path}>{enable.title}</label>
            <small>{enable.help}</small>
          </div>
          <div className="field-control">
            <FieldInput id={enable.path} value={edits[enable.path] ?? enable.value}
              label={enable.title} type={enable.type} disabled={inactive || !enable.editable}
              options={[]} translateOption={String} onChange={value => edit(enable, value)}/>
          </div>
        </div>
      ) : <div className="page-title">
        <Settings2 size={21} />
        <h2>{panel.title}</h2>
        <code>{panel.name}</code>
        {(!allowEdit || inactive) && (
          <span className="count">
            <LockKeyhole size={14} />
            只读
          </span>
        )}
      </div>}
      {stale && dirty ? (
        <div className="warning">
          配置已被更新。草稿保留在本页，请核对后重载。
          <button className="text-button" onClick={reload}>
            放弃草稿并重载
          </button>
        </div>
      ) : error ? (
        <div className="warning">
          {error} <button onClick={reload}>重试</button>
        </div>
      ) : (
        <p className="muted">
          {allowEdit ? loaded.note + (live ? ' 本机会话允许自动领取和消耗种子。' :
            production ? (joint && data.source !== 'file' ?
              ' 不自动下单。保存的联合条件也会影响已启用的联合选种。' : ' 仅计算生产备料，不自动下单。') :
            ' 设置仅影响观测或预演，不会触发游戏操作。') : '当前配置只读。'}
        </p>
      )}
      {invalid ? <p className="warning">{invalid.title}须为 {invalid.bounds?.join('–')} 的整数。</p> :
        joint ? <JointPreview key={JSON.stringify([revision, edits])} data={data} session={session}
          revision={loaded.revision} changes={changes} production={production} disabled={inactive}/> :
        task === 'HomeProduction' ? <div className="farm-budget">
          <span>需求 <b>{target}</b></span><span>原料缺口 <b>{shortage}</b></span>
          <span>折合 <b>{Math.ceil(shortage / Number(val('Yield')))}</b> 株</span>
          <small>调度执行时还会扣除在田和排队数量。此估算不会下单或修改种植策略。</small>
        </div> : task === 'AutoFarm' && <div className="farm-budget">
          <span>背包 <b>{amount ?? '—'}</b></span><span>保留 <b>{val('Reserve')}</b></span>
          <span>本批最多 <b>{amount == null ? '—' : status ? 0 : preview}</b></span>
          <small>{status || (preview ? '按库存预估，提交前还将核对仓库和地块。' : '已达保留量或无空地')} · 物品号 {item}</small>
        </div>}
      <div className="task-config-settings-inner">
        {[...panel.groups].filter(group => group.items.some(shown)).sort((a,b) => Number(a.group_name === 'Scheduler') - Number(b.group_name === 'Scheduler')).map((group) => (
          <section className={'config-group group-' + group.group_name} key={group.group_name}>
            <h3>{joint && group.group_name === 'Materials' ? '生产策略' : group.group_title}</h3>
            {group.items.filter(field => field !== enable && shown(field)).map((field) => {
              const { path, title: label, help } = field
              const value = edits[path] ?? field.value
              const readonly = !field.editable
              return (
                <div className={'field-row' + (edits[path] !== undefined ? ' changed' : '')} key={path}>
                  <div className="field-label">
                    <label htmlFor={path}>{label}</label>
                    {field.native && <span className="small-label">系统管理</span>}
                    {help && help !== 'help' && help !== field.arg && <p>{joint && field.arg === 'Reserve' ?
                      '每种种子、每个品阶分别保留，已排队的不计入库存。' : htmlToPlainText(help)}</p>}
                    {!enable && <div className="field-meta">
                      <code>{field.arg}</code>
                      <span>{field.evidence}</span>
                    </div>}
                  </div>
                  <div className="field-control">
                    {readonly ? (
                      <output id={path}>{String(value)}</output>
                    ) : (
                      <FieldInput
                        id={path}
                        value={value}
                        label={label}
                        type={field.type}
                        bounds={field.bounds}
                        disabled={inactive}
                        options={field.options.map((pair) => pair[0])}
                        translateOption={(option) =>
                          field.options.find((pair) => pair[0] === option)?.[1] || String(option)
                        }
                        onChange={(next) => edit(field, next)}
                      />
                    )}
                  </div>
                </div>
              )
            })}
          </section>
        ))}
        {!panel.groups.length && <p className="empty">此任务没有可显示的设置。</p>}
      </div>
      {allowEdit && (
        <div className="save-bar">
          <button className="text-button" disabled={!dirty || busy} onClick={() => setEdits({})}>
            <Undo2 size={16} />
            撤销更改
          </button>
          <button
            className="button primary"
            disabled={!dirty || inactive || !!invalid}
            onClick={() => setConfirming(true)}
          >
            <Save size={16} />
            保存{dirty ? ' (' + changes.length + ')' : ''}
          </button>
        </div>
      )}
      {saved && (
        <p role="status" className="good">
          {saved}
        </p>
      )}
      {confirming && (
        <Dialog
          title={'保存到 ' + data.name + '？'}
          busy={busy}
          close={() => setConfirming(false)}
          footer={
            <>
              <button className="button" disabled={busy} onClick={() => setConfirming(false)}>
                取消
              </button>
              <button className="button primary" disabled={inactive || !!invalid} onClick={submit}>
                确认保存
              </button>
            </>
          }
        >
          {live && <p className="warning">启用后会按计划向游戏发送操作，可能消耗种子或领取整箱产物。</p>}
          {production && joint && data.source !== 'file' && <p>这些条件也会用于自动种地的联合选种。仅试算不会触发操作。</p>}
          {changes.map((c) => {
            const field = panel.groups.flatMap((g) => g.items).find((f) => f.path === c.path)!
            const label = (v: Value) =>
              typeof v === 'boolean' ? (v ? '开' : '关') : field.options.find((o) => o[0] === v)?.[1] || v
            return (
              <p key={c.path}>
                {field.title}　{label(field.value)} → {label(c.value)}
              </p>
            )
          })}
          <small>{stale ? '设置已被更新，请关闭后重载。' : loaded.note}</small>
        </Dialog>
      )}
      {blocker.state === 'blocked' && (
        <Dialog
          title="放弃未保存的修改？"
          close={() => blocker.reset()}
          footer={
            <>
              <button className="button" onClick={() => blocker.reset()}>
                继续编辑
              </button>
              <button className="button danger" onClick={() => blocker.proceed()}>
                放弃并离开
              </button>
            </>
          }
        >
          当前实例有 {changes.length} 项修改还未保存。
        </Dialog>
      )}
    </section>
  )
}
