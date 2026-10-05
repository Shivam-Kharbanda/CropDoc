import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Lock, Mail, MapPin, User } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { readableError } from '../api/client'
import { Spinner } from '../components/ui'
import AuthShell from '../components/AuthShell'
import { passwordProblem } from '../utils/password'

export default function Register() {
  const { register } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()

  const [form, setForm] = useState({
    full_name: '',
    email: '',
    password: '',
    farm_location: '',
  })
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value })
  const problem = form.password ? passwordProblem(form.password) : null

  async function handleSubmit(event) {
    event.preventDefault()
    if (problem) {
      setError(problem)
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      const user = await register({
        full_name: form.full_name,
        email: form.email,
        password: form.password,
        farm_location: form.farm_location || null,
        preferred_crops: [],
      })
      toast.success(`Account created. Welcome, ${user.full_name.split(' ')[0]}.`)
      navigate('/detect', { replace: true })
    } catch (requestError) {
      setError(readableError(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthShell
      title="Create your free account"
      description="Keep a history of every scan, track your fields and download treatment reports."
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-medium text-red-800">
            {error}
          </p>
        )}

        <div>
          <label htmlFor="full_name" className="label">
            Full name
          </label>
          <div className="relative">
            <User className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              id="full_name"
              type="text"
              required
              minLength={2}
              value={form.full_name}
              onChange={update('full_name')}
              className="input pl-9"
              placeholder="Your name"
            />
          </div>
        </div>

        <div>
          <label htmlFor="email" className="label">
            Email address
          </label>
          <div className="relative">
            <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={form.email}
              onChange={update('email')}
              className="input pl-9"
              placeholder="you@example.com"
            />
          </div>
        </div>

        <div>
          <label htmlFor="password" className="label">
            Password
          </label>
          <div className="relative">
            <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              id="password"
              type="password"
              autoComplete="new-password"
              required
              value={form.password}
              onChange={update('password')}
              className="input pl-9"
              placeholder="At least 8 characters"
              aria-describedby="password-hint"
            />
          </div>
          <p
            id="password-hint"
            className={`mt-1.5 text-xs ${problem ? 'text-orange-600' : 'text-slate-500'}`}
          >
            {problem || 'At least 8 characters, including a letter and a number.'}
          </p>
        </div>

        <div>
          <label htmlFor="farm_location" className="label">
            Farm location <span className="font-normal text-slate-400">(optional)</span>
          </label>
          <div className="relative">
            <MapPin className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              id="farm_location"
              type="text"
              value={form.farm_location}
              onChange={update('farm_location')}
              className="input pl-9"
              placeholder="e.g. Ludhiana,IN"
            />
          </div>
          <p className="mt-1.5 text-xs text-slate-500">
            Used to pre-fill the weather forecast for disease-spread warnings.
          </p>
        </div>

        <button type="submit" disabled={submitting} className="btn-primary w-full py-2.5">
          {submitting ? <Spinner className="h-4 w-4" /> : null}
          {submitting ? 'Creating account...' : 'Create account'}
        </button>

        <p className="text-center text-sm text-slate-600">
          Already registered?{' '}
          <Link to="/login" className="font-semibold text-leaf-700 hover:underline">
            Sign in
          </Link>
        </p>
      </form>
    </AuthShell>
  )
}
