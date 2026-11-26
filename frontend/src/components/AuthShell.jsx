import { Link } from 'react-router-dom'
import { CloudSun, Leaf, ScanLine, ShieldCheck, Sparkles } from 'lucide-react'
import { GlowOrbs } from './Decor'

const FEATURES = [
  { icon: ScanLine, text: 'See the model’s best match and alternatives for a supported leaf.' },
  { icon: ShieldCheck, text: 'Review general care guidance; confirm uncertain results before treatment.' },
  { icon: CloudSun, text: 'Check weather-based spread risk when the forecast service is configured.' },
]

/** Shared split-panel shell for Login/Register - a brand story on the left, the form on the right. */
export default function AuthShell({ title, description, children, footer }) {
  return (
    <div className="mx-auto w-full max-w-6xl px-0 py-0 sm:px-4 sm:py-10 lg:py-14">
      <div className="grid overflow-hidden bg-white sm:rounded-3xl sm:border sm:border-slate-200 sm:shadow-elevated lg:grid-cols-2">
        {/* Brand panel */}
        <div className="relative hidden overflow-hidden bg-gradient-to-br from-leaf-800 via-leaf-900 to-emerald-950 px-10 py-12 text-white lg:flex lg:flex-col lg:justify-between">
          <GlowOrbs className="opacity-70" />
          <div
            className="bg-dot-grid pointer-events-none absolute inset-0 opacity-[0.08] [mask-image:radial-gradient(ellipse_at_top_left,black,transparent_70%)]"
            aria-hidden="true"
          />

          <div className="relative">
            <Link to="/detect" className="inline-flex items-center gap-2.5">
              <span className="rounded-xl bg-white/15 p-1.5 ring-1 ring-white/25">
                <Leaf className="h-5 w-5 text-white" aria-hidden="true" />
              </span>
              <span className="font-display text-lg font-extrabold tracking-tight">CropDoc</span>
            </Link>

            <h2 className="mt-12 font-display text-3xl font-extrabold leading-tight tracking-tight">
              Better crop decisions start with a clear leaf photo.
            </h2>
            <p className="mt-3 max-w-sm text-sm leading-relaxed text-leaf-100/80">
              Get an AI-assisted estimate and review it alongside the photo. Model scores are not
              guarantees, and field accuracy can differ from test results.
            </p>

            <ul className="mt-10 space-y-5">
              {FEATURES.map(({ icon: Icon, text }) => (
                <li key={text} className="flex items-start gap-3">
                  <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/10 ring-1 ring-white/20">
                    <Icon className="h-4 w-4 text-leaf-200" aria-hidden="true" />
                  </span>
                  <span className="text-sm leading-relaxed text-leaf-50/90">{text}</span>
                </li>
              ))}
            </ul>
          </div>

          <p className="relative mt-10 flex items-center gap-1.5 text-xs text-leaf-200/70">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            Minor Project · CSE Dept, UIET Panjab University
          </p>
        </div>

        {/* Form panel */}
        <div className="flex flex-col justify-center px-4 py-10 sm:px-10 lg:px-12">
          <div className="mx-auto w-full max-w-sm">
            <span className="mb-6 inline-flex rounded-2xl bg-leaf-700 p-2.5 shadow-glow lg:hidden">
              <Leaf className="h-6 w-6 text-white" aria-hidden="true" />
            </span>

            <h1 className="font-display text-2xl font-extrabold tracking-tight text-slate-900">{title}</h1>
            {description && <p className="mt-1.5 text-sm text-slate-600">{description}</p>}

            <div className="mt-6">{children}</div>
            {footer && <div className="mt-6">{footer}</div>}
          </div>
        </div>
      </div>
    </div>
  )
}
