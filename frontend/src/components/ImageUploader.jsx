import { useCallback, useEffect, useRef, useState } from 'react'
import { Camera, ImageUp, Lightbulb, RotateCcw, X } from 'lucide-react'
import { fileSize } from '../utils/format'

const ACCEPTED = ['image/jpeg', 'image/png', 'image/webp', 'image/bmp']
const MAX_MB = 10

/**
 * Drag-and-drop / tap-to-choose leaf photo picker with a live preview.
 * `capture="environment"` opens the rear camera directly on a phone, which is
 * how a farmer will actually use this.
 */
export default function ImageUploader({ file, onChange, disabled = false }) {
  const [dragging, setDragging] = useState(false)
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState(null)
  const inputRef = useRef(null)
  const cameraRef = useRef(null)

  // Build (and always revoke) the object URL for the preview.
  useEffect(() => {
    if (!file) {
      setPreview(null)
      return undefined
    }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const accept = useCallback(
    (candidate) => {
      setError(null)
      if (!candidate) return

      if (!ACCEPTED.includes(candidate.type)) {
        setError('Please choose a JPEG, PNG or WebP photograph.')
        return
      }
      if (candidate.size > MAX_MB * 1024 * 1024) {
        setError(`That image is ${fileSize(candidate.size)}. The limit is ${MAX_MB} MB.`)
        return
      }
      onChange(candidate)
    },
    [onChange],
  )

  const handleDrop = useCallback(
    (event) => {
      event.preventDefault()
      setDragging(false)
      if (disabled) return
      accept(event.dataTransfer.files?.[0])
    },
    [accept, disabled],
  )

  const clear = useCallback(() => {
    onChange(null)
    setError(null)
    if (inputRef.current) inputRef.current.value = ''
    if (cameraRef.current) cameraRef.current.value = ''
  }, [onChange])

  return (
    <div>
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED.join(',')}
        className="hidden"
        onChange={(event) => accept(event.target.files?.[0])}
        disabled={disabled}
      />
      <input
        ref={cameraRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(event) => accept(event.target.files?.[0])}
        disabled={disabled}
      />

      {file && preview ? (
        <div className="relative animate-scale-in overflow-hidden rounded-2xl border border-slate-200 bg-slate-900 shadow-sm">
          <img src={preview} alt="Selected leaf" className="mx-auto max-h-[26rem] w-full object-contain" />
          <div className="absolute inset-x-0 bottom-0 flex items-center justify-between gap-3 bg-gradient-to-t from-black/75 via-black/40 to-transparent p-4">
            <p className="truncate text-xs font-medium text-white/90">
              {file.name} · {fileSize(file.size)}
            </p>
            <button
              type="button"
              onClick={clear}
              disabled={disabled}
              className="btn min-h-0 inline-flex shrink-0 bg-white/95 px-3 py-1.5 text-xs text-slate-800 shadow hover:bg-white"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Change
            </button>
          </div>
        </div>
      ) : (
        <div
          role="button"
          tabIndex={disabled ? -1 : 0}
          onClick={() => !disabled && inputRef.current?.click()}
          onKeyDown={(event) => {
            if (!disabled && (event.key === 'Enter' || event.key === ' ')) {
              event.preventDefault()
              inputRef.current?.click()
            }
          }}
          onDragOver={(event) => {
            event.preventDefault()
            if (!disabled) setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          className={`flex cursor-pointer flex-col items-center justify-center gap-4 rounded-2xl border-2 border-dashed px-6 py-14 text-center transition-colors ${
            dragging
              ? 'border-leaf-500 bg-leaf-50'
              : 'border-slate-300 bg-slate-50 hover:border-leaf-400 hover:bg-leaf-50/50'
          } ${disabled ? 'pointer-events-none opacity-60' : ''}`}
        >
          <div className="rounded-full bg-white p-5 shadow-md">
            <ImageUp className="h-8 w-8 text-leaf-600" aria-hidden="true" />
          </div>
          <div>
            <p className="font-display text-base font-bold text-slate-800">
              Drop a leaf photo here, or choose an option
            </p>
            <p className="mt-1 text-xs text-slate-500">JPEG, PNG or WebP · up to {MAX_MB} MB</p>
          </div>
          <div className="flex w-full flex-col gap-2.5 sm:w-auto sm:flex-row">
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation()
                cameraRef.current?.click()
              }}
              className="btn-primary"
            >
              <Camera className="h-4 w-4" />
              Take a photo
            </button>
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation()
                inputRef.current?.click()
              }}
              className="btn-secondary"
            >
              <ImageUp className="h-4 w-4" />
              Browse files
            </button>
          </div>
        </div>
      )}

      {error && (
        <p className="mt-2 flex items-center gap-1.5 text-sm font-medium text-red-600">
          <X className="h-4 w-4" /> {error}
        </p>
      )}

      <div className="mt-3 flex items-start gap-2.5 rounded-xl bg-sky-50 px-3.5 py-2.5 text-xs text-sky-900">
        <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-sky-500" aria-hidden="true" />
        <p>
          <strong className="font-semibold">For the best result:</strong> photograph a single leaf in
          daylight, fill most of the frame, keep the background plain, and avoid blur or heavy shadow.
        </p>
      </div>
    </div>
  )
}
