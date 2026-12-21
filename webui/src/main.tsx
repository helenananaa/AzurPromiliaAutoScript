import { createRoot } from 'react-dom/client'
import { createHashRouter, Navigate, RouterProvider } from 'react-router-dom'
import { App } from './app/App'
import './styles/modern-palette.css'
import './styles/console.css'
import './styles/settings.css'
import './styles/schedule.css'

try {
  const preference = localStorage.getItem(location.pathname.startsWith('/apas/') ? 'autoscript.theme' : 'apas.theme')
  const dark = preference ? preference === 'modern-dark' : matchMedia('(prefers-color-scheme: dark)').matches
  document.documentElement.dataset.theme = dark ? 'modern-dark' : 'modern-light'
} catch {
  /* The light palette is the default. */
}

const router = createHashRouter([
  {
    path: '/i/:instance/*',
    element: <App />,
    errorElement: (
      <main className="loading">
        界面加载失败。
        <button className="button" onClick={() => location.reload()}>
          重新加载
        </button>
      </main>
    ),
  },
  { path: '*', element: <Navigate replace to="/i/0/start" /> },
])
createRoot(document.getElementById('root')!).render(<RouterProvider router={router} />)
