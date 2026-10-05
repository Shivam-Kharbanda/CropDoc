import { useEffect, useMemo, useState } from 'react'
import { KeyRound, LogOut, MapPin, Save, User } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { readableError } from '../api/client'
import { treatments as treatmentsApi } from '../api/endpoints'
import { Spinner } from '../components/ui'
import { formatDate } from '../utils/format'
import { passwordProblem } from '../utils/password'

export default function Profile() {
  const { user, updateProfile, signOut } = useAuth()
  const toast = useToast()

  const [fullName, setFullName] = useState('')
  const [farmLocation, setFarmLocation] = useState('')
  const [crops, setCrops] = useState([])
  const [cropOptions, setCropOptions] = useState([])
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (user) {
      setFullName(user.full_name || '')
      setFarmLocation(user.farm_location || '')
      setCrops(user.preferred_crops || [])
    }
  }, [user])

  // Same crop names as diagnoses and the disease library use.
  useEffect(() => {
    treatmentsApi
      .crops()
      .then((data) => setCropOptions(data.crops.map((item) => item.crop)))
      .catch(() => setCropOptions([]))
  }, [])

  // Crops saved under older names stay visible so they can still be removed.
  const allCrops = useMemo(() => [...new Set([...cropOptions, ...crops])], [cropOptions, crops])

  function toggleCrop(crop) {
    setCrops((current) =>
      current.includes(crop) ? current.filter((item) => item !== crop) : [...current, crop],
    )
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setSaving(true)
    try {
      await updateProfile({
        full_name: fullName,
        farm_location: farmLocation || null,
        preferred_crops: crops,
      })
      toast.success('Profile updated.')
    } catch (requestError) {
      toast.error(readableError(requestError))
    } finally {
      setSaving(false)
    }
  }

  if (!user) return null

  const initial = user.full_name?.trim()?.[0]?.toUpperCase() || 'U'

  return (
    <div className="mx-auto max-w-2xl px-4 py-8 sm:px-6">
      <div className="flex items-center gap-4">
        <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-leaf-600 to-leaf-800 font-display text-xl font-bold text-white shadow-glow">
          {initial}
        </span>
        <div>
          <h1 className="font-display text-2xl font-extrabold tracking-tight text-slate-900">Your profile</h1>
          <p className="mt-0.5 text-sm text-slate-600">Member since {formatDate(user.created_at)}</p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="card-padded mt-6 space-y-5">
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
              value={fullName}
              onChange={(event) => setFullName(event.target.value)}
              className="input pl-9"
            />
          </div>
        </div>

        <div>
          <label className="label" htmlFor="email">
            Email address
          </label>
          <input id="email" type="email" value={user.email} disabled className="input bg-slate-50 text-slate-500" />
          <p className="mt-1.5 text-xs text-slate-500">Your email address cannot be changed.</p>
        </div>

        <div>
          <label htmlFor="farm_location" className="label">
            Farm location
          </label>
          <div className="relative">
            <MapPin className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              id="farm_location"
              type="text"
              value={farmLocation}
              onChange={(event) => setFarmLocation(event.target.value)}
              className="input pl-9"
              placeholder="e.g. Ludhiana,IN"
            />
          </div>
          <p className="mt-1.5 text-xs text-slate-500">
            Pre-fills the weather forecast when you scan a leaf.
          </p>
        </div>

        <div>
          <span className="label">Crops you grow</span>
          <div className="flex flex-wrap gap-2">
            {allCrops.map((crop) => (
              <button
                key={crop}
                type="button"
                onClick={() => toggleCrop(crop)}
                className={`badge border transition ${
                  crops.includes(crop)
                    ? 'border-leaf-300 bg-leaf-100 text-leaf-800'
                    : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                }`}
                aria-pressed={crops.includes(crop)}
              >
                {crop}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap gap-3 border-t border-slate-100 pt-5">
          <button type="submit" disabled={saving} className="btn-primary">
            {saving ? <Spinner className="h-4 w-4" /> : <Save className="h-4 w-4" />}
            {saving ? 'Saving...' : 'Save changes'}
          </button>
          <button type="button" onClick={signOut} className="btn-secondary text-red-600">
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      </form>

      <ChangePasswordForm />
    </div>
  )
}

function ChangePasswordForm() {
  const { changePassword } = useAuth()
  const toast = useToast()
  const [form, setForm] = useState({ current: '', next: '', confirm: '' })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  const problem = form.next ? passwordProblem(form.next) : null
  const mismatch = Boolean(form.confirm) && form.confirm !== form.next
  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value })

  async function handleSubmit(event) {
    event.preventDefault()
    if (problem || mismatch) {
      setError(problem || 'The new passwords do not match.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      await changePassword(form.current, form.next)
      setForm({ current: '', next: '', confirm: '' })
      toast.success('Password changed. Any other signed-in devices have been signed out.')
    } catch (requestError) {
      setError(readableError(requestError))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="card-padded mt-6 space-y-4">
      <h2 className="section-title">
        <KeyRound className="h-4 w-4 text-leaf-600" aria-hidden="true" />
        Change password
      </h2>

      {error && (
        <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-medium text-red-800">{error}</p>
      )}

      <div>
        <label htmlFor="current_password" className="label">
          Current password
        </label>
        <input
          id="current_password"
          type="password"
          autoComplete="current-password"
          required
          value={form.current}
          onChange={update('current')}
          className="input"
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="new_password" className="label">
            New password
          </label>
          <input
            id="new_password"
            type="password"
            autoComplete="new-password"
            required
            value={form.next}
            onChange={update('next')}
            className="input"
            aria-describedby="new-password-hint"
          />
        </div>
        <div>
          <label htmlFor="confirm_password" className="label">
            Repeat new password
          </label>
          <input
            id="confirm_password"
            type="password"
            autoComplete="new-password"
            required
            value={form.confirm}
            onChange={update('confirm')}
            className="input"
          />
        </div>
      </div>
      <p id="new-password-hint" className={`text-xs ${problem || mismatch ? 'text-orange-600' : 'text-slate-500'}`}>
        {problem || (mismatch ? 'The new passwords do not match.' : 'At least 8 characters, including a letter and a number.')}
      </p>

      <button type="submit" disabled={saving} className="btn-primary">
        {saving ? <Spinner className="h-4 w-4" /> : <KeyRound className="h-4 w-4" />}
        {saving ? 'Changing...' : 'Change password'}
      </button>
    </form>
  )
}
