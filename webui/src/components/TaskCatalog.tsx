import { NavLink } from 'react-router-dom'
import { ClipboardCheck, Factory, Sprout } from 'lucide-react'
import type { Schedule } from '../api/types'

const order: Record<string, number> = { HomeCheck: 0, AutoFarm: 1, HomeProduction: 2 }

export function TaskCatalog({ plan, base, close }: { plan: Schedule; base: string; close?: () => void }) {
  const tasks = [...plan.tasks].sort((a, b) =>
    (order[a.name] ?? 3) - (order[b.name] ?? 3))
  return <nav className="task-directory" aria-label="任务配置">
    <div className="directory-title">任务配置</div>
    {tasks.map(t => {
      const Icon = t.name === 'AutoFarm' ? Sprout : t.name === 'HomeProduction' ? Factory : ClipboardCheck
      return <NavLink key={t.name} className="directory-item" data-catalog={t.name}
        to={base+'schedule/'+t.name} onClick={close}>
        <Icon size={17}/>{t.title}
        <i className={t.failures >= 3 ? 'fault' : t.enabled ? 'on' : ''}
          title={t.failures >= 3 ? '失败暂停' : t.enabled ? '已启用' : '已停用'} />
      </NavLink>
    })}
  </nav>
}
