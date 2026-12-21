import { useState } from 'react'
import { NavLink } from 'react-router-dom'
import { ChevronDown, ClipboardCheck, House, Search, X } from 'lucide-react'
import type { Schedule } from '../api/types'

// A stable directory. Scheduler ordering is only used by the enabled queue.
const order = ['AutoFarm', 'HomeProduction', 'HomeCheck', 'CropReview', 'HutReview']

export function TaskCatalog({ plan, base, close }: { plan: Schedule; base: string; close?: () => void }) {
  const [search, setSearch] = useState('')
  const [closed, setClosed] = useState<string[]>([])
  const query = search.trim().toLowerCase()
  const tasks = plan.tasks.filter(t => [t.title, t.name, t.group].some(s => s?.toLowerCase().includes(query)))
    .sort((a, b) => order.indexOf(a.name) - order.indexOf(b.name))
  const categories = Array.from(new Set(tasks.map(t => t.group || '其他')))
  return (
    <nav className="task-directory" aria-label="任务配置">
      <div className="directory-title">任务配置</div>
      <div className="directory-search">
        <Search size={15} />
        <input type="search" aria-label="搜索任务" placeholder="搜索任务" value={search}
          onChange={e => setSearch(e.target.value)} onKeyDown={e => { if (e.key === 'Escape') setSearch('') }} />
        {search && <button aria-label="清空搜索" onClick={() => setSearch('')}><X size={14}/></button>}
      </div>
      {categories.map(group => {
        const open = Boolean(query) || !closed.includes(group)
        const Icon = group === '家园' ? House : ClipboardCheck
        const rows = tasks.filter(t => (t.group || '其他') === group)
        return <section key={group} aria-label={group}>
          <button className="directory-group" aria-expanded={open} disabled={!!query}
            onClick={() => setClosed(open ? [...closed, group] : closed.filter(k => k !== group))}>
            <Icon size={17}/>{group}<ChevronDown size={15}/>
          </button>
          {open && rows.map(t => (
            <NavLink key={t.name} className="directory-item" data-catalog={t.name}
              to={base+'schedule/'+t.name} onClick={close}>
              {t.title}
              <i className={t.failures >= 3 ? 'fault' : t.enabled ? 'on' : ''}
                 title={t.failures >= 3 ? '失败暂停' : t.enabled ? '已启用' : '已停用'} />
            </NavLink>
          ))}
        </section>
      })}
      {!tasks.length && <p>未找到匹配任务</p>}
    </nav>
  )
}
