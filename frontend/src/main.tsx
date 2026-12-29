import '@fontsource-variable/schibsted-grotesk'
import './index.css'
import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, StrictMode, Suspense, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, Navigate, RouterProvider } from 'react-router-dom'
import { Toaster } from 'sonner'
import { Shell } from './components/Shell'
import { Skeleton } from './components/ui'
import { ApiError } from './lib/api'
import { AuthPage } from './pages/Auth'
import { DashboardPage } from './pages/Dashboard'
import { JobPage } from './pages/Job'
import { FindJobsPage, MatchesPage, SavedPage } from './pages/Jobs'

const ResumePage = lazy(() => import('./pages/Resume'))
const ApplicationsPage = lazy(() => import('./pages/Applications'))
const InterviewsPage = lazy(() => import('./pages/Interviews'))
const AssistantPage = lazy(() => import('./pages/Assistant'))
const NotificationsPage = lazy(() => import('./pages/Notifications'))
const SettingsPage = lazy(() => import('./pages/Settings'))

const expired = (e: unknown) => {
  if (e instanceof ApiError && e.status === 401 && client.getQueryData(['me'])) client.setQueryData(['me'], null)
}
const client = new QueryClient({
  queryCache: new QueryCache({ onError: expired }),
  mutationCache: new MutationCache({ onError: expired }),
  defaultOptions: { queries: { staleTime: 15_000, retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500) } },
})
const page = (el: ReactNode) => <Suspense fallback={<div className="space-y-4"><Skeleton className="h-9 w-64" /><Skeleton className="h-72" /></div>}>{el}</Suspense>

const router = createBrowserRouter([
  { path: '/login', element: <AuthPage mode="login" /> },
  { path: '/register', element: <AuthPage mode="register" /> },
  { path: '/forgot', element: <AuthPage mode="forgot" /> },
  { path: '/reset', element: <AuthPage mode="reset" /> },
  {
    path: '/', element: <Shell />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: 'jobs', element: <FindJobsPage /> },
      { path: 'jobs/:id', element: <JobPage /> },
      { path: 'matches', element: <MatchesPage /> },
      { path: 'saved', element: <SavedPage /> },
      { path: 'resume', element: page(<ResumePage />) },
      { path: 'applications', element: page(<ApplicationsPage />) },
      { path: 'interviews', element: page(<InterviewsPage />) },
      { path: 'assistant', element: page(<AssistantPage />) },
      { path: 'notifications', element: page(<NotificationsPage />) },
      { path: 'settings', element: page(<SettingsPage />) },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
      <Toaster position="bottom-center" toastOptions={{ style: { fontFamily: 'inherit', fontSize: 15 } }} />
    </QueryClientProvider>
  </StrictMode>,
)
