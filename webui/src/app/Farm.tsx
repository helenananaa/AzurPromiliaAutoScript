import { useState } from 'react'
import {
  ArrowRight,
  Boxes,
  CircleDashed,
  Clock3,
  Droplets,
  Flower2,
  Grid2X2,
  House,
  Leaf,
  PackageOpen,
  Search,
  Sprout,
  Wheat,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import type { Farm, Plot, Stack } from '../api/types'
import { SegmentedControl } from '../components/SegmentedControl'

const stages = ['无种子', '已播种', '生长一阶段', '生长二阶段', '已成熟']
const total = (rows: Stack[]) => rows.reduce((n, s) => n + s.quantity, 0)
const plotKey = (p: Plot) => p.block + '-' + p.grid
const flag = (n: number | null) => (n == null ? '未知' : n ? '是' : '否')
const grade = (n: number | null) => (n == null ? '未知品阶' : n + ' 星')
const stamp = (iso: string) => iso.slice(5, 16).replace('T', ' ')

function PlotInfo({ plot }: { plot: Plot }) {
  const crop = plot.crop
  return (
    <div className="plot-info" aria-live="polite">
      <div className="row">
        <strong>
          {crop ? crop.name || '未知作物' : '无种子记录'} {crop && ' · ' + grade(crop.grade)}
        </strong>
        <small>
          区块 {plot.block}　格号 {plot.grid}
        </small>
      </div>
      {crop ? (
        <>
          <div className="row">
            <span>{stages[crop.state]}</span>
            {crop.progress != null && (
              <>
                <progress value={crop.progress} max={100} aria-label="当前阶段进度" />
                <b>{crop.progress.toFixed(1)}%</b>
              </>
            )}
            <span className="water">
              <Droplets size={15} />
              {crop.water.map((n) => n ?? '—').join(' / ')}
            </span>
          </div>
          <div className="facts">
            <span>
              <Clock3 size={14} />{' '}
              {crop.state === 4
                ? '已成熟'
                : crop.finish
                  ? '预计 ' + stamp(crop.finish) + ' 成熟'
                  : '成熟时间未知'}
            </span>
            <span>需浇水 {flag(crop.needs_water)}</span>
            <span>奇波作业 {flag(crop.worker)}</span>
          </div>
        </>
      ) : (
        <p>当前地块未读到作物，能否播种还取决于田地类型和工位。</p>
      )}
    </div>
  )
}

function Fields({ farm }: { farm: Farm }) {
  const [selected, select] = useState('')
  const [filter, setFilter] = useState('all')
  const plots = farm.plots.filter((p) =>
    filter === 'all'
      ? farm.show_empty !== false || !!p.crop
      : filter === 'ready'
        ? p.crop?.state === 4
        : p.crop?.needs_water === 1,
  )
  const active = plots.find((p) => plotKey(p) === selected) ?? plots[0]
  return (
    <section className="panel">
      <div className="row heading">
        <h2>
          <Grid2X2 />
          农田分布
        </h2>
        <SegmentedControl
          label="筛选地块"
          value={filter}
          onChange={setFilter}
          options={[
            { value: 'all', label: farm.show_empty === false ? '有作物' : '全部' },
            { value: 'ready', label: '已成熟' },
            { value: 'dry', label: '需浇水' },
          ]}
        />
      </div>
      <div className="legend">
        <span>生长中</span>
        <span>已成熟</span>
        <span>无种子</span>
      </div>
      <div className="plots">
        {plots.map((p) => {
          const c = p.crop
          const Icon = !c ? CircleDashed : c.state === 4 ? Wheat : c.state === 3 ? Flower2 : Sprout
          const label = c ? c.name || '未知作物' : '无种子'
          const hint =
            '区块 ' + p.block + ' 格号 ' + p.grid + ' · ' + label + (c ? ' · ' + stages[c.state] : '')
          return (
            <button
              key={plotKey(p)}
              className={'plot stage' + (c?.state ?? 0)}
              title={hint}
              aria-label={hint}
              aria-pressed={active === p}
              onClick={() => select(plotKey(p))}
            >
              <Icon size={22} />
              <small>{label}</small>
              {c?.needs_water === 1 && <Droplets className="drop" size={12} aria-label="需浇水" />}
            </button>
          )
        })}
      </div>
      {active ? <PlotInfo plot={active} /> : <p>没有符合条件的地块。</p>}
    </section>
  )
}

function Stacks({ farm, kind }: { farm: Farm; kind: 'queue' | 'pending' }) {
  const rows = farm[kind]
  return (
    <div className="stacks">
      <div className="row">
        <h3>{kind === 'queue' ? '排队种子' : '待领产物'}</h3>
        <small>共 {total(rows)} 件</small>
      </div>
      {rows.length === 0 ? (
        <p>暂无记录</p>
      ) : (
        rows.map((r, i) => {
          const seed = farm.stock.find((s) => s.item === r.item)
          return (
            <div key={i} className="stack">
              {kind === 'queue' ? <Leaf size={16} /> : <PackageOpen size={16} />}
              <span>{seed?.name ? seed.name + ' · ' + grade(seed.grade) : '物品 #' + r.item}</span>
              <b>× {r.quantity}</b>
            </div>
          )
        })
      )}
    </div>
  )
}

export function Overview({ farm, id }: { farm: Farm; id: number }) {
  const planted = farm.plots.filter((p) => p.crop).length
  const ready = farm.plots.filter((p) => p.crop?.state === 4).length
  const stats = [
    { label: '田地总数', n: farm.plots.length, Icon: Grid2X2 },
    { label: '生长中', n: planted - ready, Icon: Sprout },
    { label: '已成熟', n: ready, Icon: Wheat },
    { label: '背包种子', n: total(farm.stock), Icon: Boxes },
  ]
  return (
    <>
      <div className="panel metrics">
        {stats.map(({ label, n, Icon }) => (
          <div key={label}>
            <i>
              <Icon size={22} />
            </i>
            <div>
              <small>{label}</small>
              <strong>{n}</strong>
            </div>
          </div>
        ))}
      </div>
      <div className="columns">
        <Fields farm={farm} />
        <section className="panel hut">
          <div className="row heading">
            <h2>
              <House />
              耕作小屋
            </h2>
            <small>经验 {farm.exp ?? '未知'}</small>
          </div>
          <div className="workers">
            {['播种', '浇水', '收割'].map((s, i) => (
              <div key={s}>
                <small>{s}</small>
                <strong className={farm.workers[i] ? 'good' : ''}>
                  {farm.workers[i] == null ? '未知' : farm.workers[i] ? '已驻守' : '未驻守'}
                </strong>
              </div>
            ))}
          </div>
          <Stacks farm={farm} kind="queue" />
          <Stacks farm={farm} kind="pending" />
          <Link className="more" to={'/i/' + id + '/stock'}>
            查看种子库存 <ArrowRight size={15} />
          </Link>
        </section>
      </div>
    </>
  )
}

export function Inventory({ farm }: { farm: Farm }) {
  const [search, setSearch] = useState('')
  const filtered = farm.stock.filter((s) =>
    [s.name, s.item, grade(s.grade)].join(' ').includes(search.trim()),
  )
  return (
    <section className="panel">
      <div className="row heading">
        <h2>
          <Boxes />
          背包种子 · {total(filtered)} 颗
        </h2>
        <label className="search">
          <Search size={16} />
          <input
            type="search"
            placeholder="名称、物品号或星级"
            value={search}
            aria-label="搜索种子"
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
      </div>
      <table>
        <thead>
          <tr>
            <th>种子</th>
            <th>物品号</th>
            <th>品阶</th>
            <th>数量</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((s, i) => (
            <tr key={i}>
              <td>{s.name || '未知'}</td>
              <td>{s.item}</td>
              <td>{grade(s.grade)}</td>
              <td>
                {s.low && <small className="low-stock">库存偏低</small>}
                {s.quantity}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!filtered.length && <p>没有符合条件的种子。</p>}
    </section>
  )
}
