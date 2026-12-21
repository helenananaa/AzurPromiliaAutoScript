import { CalendarClock, ClipboardCheck, CircleCheck, CircleAlert, ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { Overview } from '../api/types'
import { TaskQueue } from '../components/TaskQueue'
import { TaskConfig } from './TaskConfig'
import '../styles/schedule.css'

const states = {
  pending: '任务到期',
  waiting: '等待中',
  running: '执行中',
  paused: '已暂停',
  blocked: '无可执行任务',
  error: '异常暂停',
}

export function SchedulePage({ view, session, task }: { view: Overview; session: string; task?: string }) {
  const plan = view.schedule
  if (!plan) return <section className="panel">此实例不参与任务调度。</section>
  const selected = plan.tasks.find((t) => t.name === task)
  const byName = (name: string) => plan.tasks.find((t) => t.name === name)?.title || name
  return (
    <div className="schedule-page">
      <div className="plan-pane panel">
        <Link className="plan-summary" to={'/i/' + view.id + '/schedule'}>
          <h2>
            <CalendarClock />
            调度总开关
          </h2>
          <span>
            {states[plan.phase]} <ChevronRight size={15} />
          </span>
        </Link>
        <p>
          {plan.tasks.some(t => t.actions) ? '本机会话已允许收播。启用自动种地会改变库存。' :
            '当前仅预演种地，不发送游戏输入。'}{' '}
          暂停后仍保留采样。
        </p>
        {plan.warning && <p className="warning">{plan.warning}</p>}
        <TaskQueue instance={view.id} data={plan} />
        {plan.tasks.some((t) => t.failures >= 3) && (
          <p className="warning">任务核验未通过。请核查现场后，关闭对应任务并保存，再重新启用。实机收播失败一次即暂停。</p>
        )}
      </div>
      <TaskConfig
        key={selected?.name || 'Plan'}
        data={view}
        session={session}
        task={selected?.name || 'Plan'}
      />
      <section className="panel receipts">
        <h2>
          <ClipboardCheck />
          核验记录 <small>最近 {plan.history.length} 条 · UTC+8</small>
        </h2>
        {!plan.history.length && <p>暂无执行记录。可在调度总开关和分项设置中查看启用状态。</p>}
        <div className="receipt-list">
          {plan.history.map((r, i) => (
            <div className="receipt" key={r.at + r.name + i}>
              <small>{r.at.slice(5, 19).replace('T', ' ')}</small>
              <b>{byName(r.name)}</b>
              {r.success ? (
                <span className="good">
                  <CircleCheck size={15} />
                  通过
                </span>
              ) : (
                <span className="issue">
                  <CircleAlert size={15} />
                  未确认
                </span>
              )}
              <span>{r.detail}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
