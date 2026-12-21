import type { Change, Settings, Bootstrap, CalibrationScope } from './types'

async function request<T>(path: string, signal?: AbortSignal, session?: string, body?: object): Promise<T> {
  const headers = new Headers({ 'X-Console-Client': '1' })
  if (session) {
    headers.set('X-Console-Session', session)
    headers.set('Content-Type', 'application/json')
  }
  const res = await fetch('./api/' + path, {
    method: body ? 'POST' : 'GET',
    mode: 'same-origin',
    cache: 'no-store',
    headers,
    signal: signal ?? AbortSignal.timeout(body ? 30000 : 8000),
    body: body ? JSON.stringify(body) : undefined,
  })
  const result = await res.json()
  if (!res.ok) throw new Error(result.message || '服务未能完成请求')
  return result
}
export const bootstrap = () => request<Bootstrap>('bootstrap')
export const calibrate = (id: number, session: string, revision: string, scope: CalibrationScope | 'all') =>
  request<{message: string}>('settings/' + id, undefined, session, {
    revision, action: 'calibrate_' + scope, confirmed: true, changes: [],
  })
export const readSettings = (id: number, signal: AbortSignal) => request<Settings>('settings/' + id, signal)
export const previewJoint = (id: number, session: string, revision: string, changes: Change[], signal: AbortSignal) =>
  request<import('./types').JointPlan>('settings/' + id, signal, session, {
    revision, action: 'preview', confirmed: true, changes,
  })
export const saveSettings = (id: number, session: string, revision: string, changes: Change[]) =>
  request<{ message: string; revision: string }>('settings/' + id, undefined, session, {
    revision,
    action: 'save',
    confirmed: true,
    changes,
  })
