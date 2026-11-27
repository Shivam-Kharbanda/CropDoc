import { Suspense, lazy } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import ProtectedRoute from './components/ProtectedRoute'
import { LoadingBlock } from './components/ui'

// Detect is the landing experience, so it loads eagerly; the rest are split out
// to keep the first paint fast on a rural connection.
import Detect from './pages/Detect'

const Dashboard = lazy(() => import('./pages/Dashboard'))
const History = lazy(() => import('./pages/History'))
const ScanDetail = lazy(() => import('./pages/ScanDetail'))
const Weather = lazy(() => import('./pages/Weather'))
const Treatments = lazy(() => import('./pages/Treatments'))
const TreatmentDetail = lazy(() => import('./pages/TreatmentDetail'))
const Login = lazy(() => import('./pages/Login'))
const Register = lazy(() => import('./pages/Register'))
const Profile = lazy(() => import('./pages/Profile'))
const NotFound = lazy(() => import('./pages/NotFound'))
const Fields = lazy(() => import('./pages/Fields'))
const FieldDetail = lazy(() => import('./pages/FieldDetail'))
const Outbreaks = lazy(() => import('./pages/Outbreaks'))

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/detect" replace />} />
        <Route path="/detect" element={<Detect />} />

        <Route
          path="/dashboard"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <ProtectedRoute>
                <Dashboard />
              </ProtectedRoute>
            </Suspense>
          }
        />
        <Route
          path="/history"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <ProtectedRoute>
                <History />
              </ProtectedRoute>
            </Suspense>
          }
        />
        <Route
          path="/history/:id"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <ProtectedRoute>
                <ScanDetail />
              </ProtectedRoute>
            </Suspense>
          }
        />
        <Route
          path="/profile"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <ProtectedRoute>
                <Profile />
              </ProtectedRoute>
            </Suspense>
          }
        />

        <Route
          path="/fields"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <ProtectedRoute>
                <Fields />
              </ProtectedRoute>
            </Suspense>
          }
        />
        <Route
          path="/fields/:id"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <ProtectedRoute>
                <FieldDetail />
              </ProtectedRoute>
            </Suspense>
          }
        />
        <Route
          path="/outbreaks"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <Outbreaks />
            </Suspense>
          }
        />

        <Route
          path="/weather"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <Weather />
            </Suspense>
          }
        />
        <Route
          path="/treatments"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <Treatments />
            </Suspense>
          }
        />
        <Route
          path="/treatments/:className"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <TreatmentDetail />
            </Suspense>
          }
        />

        <Route
          path="/login"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <Login />
            </Suspense>
          }
        />
        <Route
          path="/register"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <Register />
            </Suspense>
          }
        />

        <Route
          path="*"
          element={
            <Suspense fallback={<LoadingBlock className="py-24" />}>
              <NotFound />
            </Suspense>
          }
        />
      </Route>
    </Routes>
  )
}
