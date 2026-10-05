import { Link } from 'react-router-dom'
import { Leaf, ScanLine } from 'lucide-react'
import { GlowOrbs } from '../components/Decor'

export default function NotFound() {
  return (
    <div className="relative mx-auto flex max-w-lg flex-col items-center justify-center px-4 py-24 text-center">
      <GlowOrbs />
      <span className="relative rounded-full bg-leaf-100 p-5 shadow-sm">
        <Leaf className="h-9 w-9 text-leaf-600" aria-hidden="true" />
      </span>
      <h1 className="relative mt-5 font-display text-3xl font-extrabold tracking-tight text-slate-900">
        Page not found
      </h1>
      <p className="relative mt-2 text-sm text-slate-600">
        That page doesn&apos;t exist. Let&apos;s get you back to diagnosing crops.
      </p>
      <Link to="/detect" className="btn-primary relative mt-6">
        <ScanLine className="h-4 w-4" />
        Go to leaf detection
      </Link>
    </div>
  )
}
