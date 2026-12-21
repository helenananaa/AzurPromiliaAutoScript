export type Mode = 'readonly' | 'demo' | 'automation'
export type Status =
  | 'queued'
  | 'sleeping'
  | 'paused'
  | 'idle'
  | 'starting'
  | 'running'
  | 'stopping'
  | 'stopped'
  | 'failed'
  | 'error'
  | 'unknown'
  | 'foreign'
export type Instance = {
  id: number
  key: string
  game: string
  name: string
  status: Status
  currentTask: string
}
export type LogEntry = { id: number; text: string; level: Status; at: string }
export type CalibrationScope = 'planting' | 'production' | 'food'
export type HomeState = {
  ages: Partial<Record<CalibrationScope, number>>
  stale: CalibrationScope[]
  pending: CalibrationScope[]
  corrections: { planting?: number; queue?: number; production?: boolean }
  next: number | null
  food: number | null
  foodRate: number | null
  foodEstimate: number | null
  production: { name: string; assigned: number | null; queued: number | null; state: number | null }[] | null
  planting: {
    plots: {id: string; name: string | null; grade: number | null; state: string; remaining: number | null; estimated: boolean}[]
    queue: number
    jobs: {name: string; assigned: number | null; hourly: number | null}[]
    events: {after: number; plot: string; action: 'planted' | 'harvested' | 'watered'; name: string | null}[]
    counts: { planted: number; harvested: number; watered: number }
    exhausted: number | null
    warnings: string[]
  } | null
}
export type Logs = { cursor: number; entries: LogEntry[]; reset: boolean }
export type Stack = { item: number; quantity: number }
export type Stock = Stack & { low?: boolean; name: string | null; grade: number | null }
export type Plot = {
  block: number
  grid: number
  crop: {
    name: string | null
    grade: number | null
    state: 1 | 2 | 3 | 4
    water: (number | null)[]
    worker: number | null
    needs_water: number | null
    finish: string | null
    remaining: number | null
    progress: number | null
  } | null
}
export type Farm = {
  at: string
  show_empty?: boolean
  plots: Plot[]
  stock: Stock[]
  pending: Stack[]
  queue: Stack[]
  workers: (number | null)[]
  exp: number | null
}
export type QueueNode = {
  node: string
  slots: number
  used: number
  closing: boolean
  profiles: {
    id: string
    game: string
    mode: 'queued' | 'elastic' | 'resident'
    priority: number
    position: number | null
    wake_at: number | null
    next_run: number | null
    successor: string
  }[]
}
export type Task = {
  name: string
  group?: string
  actions?: boolean
  title: string
  state: 'running' | 'pending' | 'waiting' | 'disabled'
  nextRun: string
  enabled: boolean
  failures: number
}
export type Schedule = {
  phase: 'paused' | 'pending' | 'waiting' | 'running' | 'blocked' | 'error'
  current: string | null
  warning: string
  enabled: boolean
  next_run: number | null
  tasks: Task[]
  history: { name: string; success: boolean; detail: string; at: string }[]
}
export type DeviceRuntime = {
  render?: 'external' | 'null_trial'
  restored?: boolean
  observer?: { backend: string; fps: number; frame: number; generation: number; skipped: number } | null
  index: number
  mode: 'attached' | 'managed'
  goal: 'android' | 'foreground' | 'world' | 'home'
  phase: string
  ready: boolean
  released: boolean
  error: string
  detail: string
  events: { phase: string; at: number; detail: string }[]
}
export type Overview = Instance & {
  schedule: Schedule | null
  config_revision: string | null
  source: 'file' | 'device' | 'demo'
  payload: {
    home_state?: HomeState
    last_farm?: Farm
    runtime?: DeviceRuntime
    farm?: Farm
    backend?: string
    generation?: number
    sampled_at?: string
  }
  logs: Logs
  read_at: string
}
export type Packet = { view: Overview; mode: Mode; instances: Instance[]; nodes: QueueNode[] }
export type Bootstrap = { session: string; mode: Mode; labels: string[]; version: number }

export type Value = boolean | string
export type JointPlan = {
  at: string
  hours: number
  value: number
  plots: number
  stations: number
  materials: number
  food: number | null
  cakes: number
  need: number
  pick: { item: number; name: string; count: number } | null
  reason: string
  notes: string[]
  seeds: {name: string; count: number}[]
  recipes: {name: string; count: number; station: string}[]
  sales: {name: string; count: number; value: number}[]
}
export type Change = { path: string; value: Value }
export type Field = {
  bounds?: [number, number] | null
  path: string
  arg: string
  title: string
  help: string
  native: boolean
  evidence: string
  type: string
  value: Value
  editable: boolean
  options: [string, string][]
}
export type Group = { group_name: string; group_title: string; items: Field[] }
export type Panel = { name: string; title: string; groups: Group[] }
export type Settings = { note: string; revision: string; writable: boolean; panels: Panel[] }
