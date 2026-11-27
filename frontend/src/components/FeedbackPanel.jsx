import { useEffect, useMemo, useState } from 'react'
import { MessageSquareText, ThumbsDown, ThumbsUp } from 'lucide-react'
import { feedback as feedbackApi, treatments as treatmentsApi } from '../api/endpoints'
import { readableError } from '../api/client'
import { useToast } from '../context/ToastContext'
import { prettyClassName } from '../utils/format'
import { Spinner } from './ui'

/**
 * "Was this diagnosis correct?" - a confirmation, or a correction naming the real
 * disease. Corrections are the field ground truth used to measure real-world
 * accuracy and to retrain the model.
 *
 * `canRevise` should only be true for saved scans: the server keeps one answer per
 * farmer per saved scan, whereas a guest re-answering would just add duplicates.
 * Remount with `key={predictionId}` when the scan changes.
 */
export default function FeedbackPanel({ predictionId, predictedClass, initial = null, canRevise = false }) {
  const toast = useToast()
  const [answer, setAnswer] = useState(initial)
  const [mode, setMode] = useState(initial ? 'done' : 'ask')
  const [options, setOptions] = useState(null)
  const [actualClass, setActualClass] = useState(initial?.actual_class || '')
  const [comment, setComment] = useState(initial?.comment || '')
  const [sending, setSending] = useState(false)

  // The disease list is only needed once the farmer says the diagnosis was wrong.
  useEffect(() => {
    if (mode !== 'correct' || options) return
    treatmentsApi
      .list()
      .then(setOptions)
      .catch(() => setOptions([]))
  }, [mode, options])

  const groups = useMemo(() => {
    const byCrop = new Map()
    for (const item of options || []) {
      if (item.class_name === predictedClass) continue
      if (!byCrop.has(item.crop)) byCrop.set(item.crop, [])
      byCrop.get(item.crop).push(item)
    }
    return [...byCrop.entries()].sort(([a], [b]) => a.localeCompare(b))
  }, [options, predictedClass])

  function labelFor(className) {
    const match = options?.find((item) => item.class_name === className)
    return match ? `${match.crop} - ${match.disease}` : prettyClassName(className)
  }

  async function submit(wasCorrect) {
    setSending(true)
    const payload = {
      prediction_id: predictionId,
      was_correct: wasCorrect,
      actual_class: wasCorrect ? null : actualClass || null,
      comment: wasCorrect ? null : comment.trim() || null,
    }
    try {
      await feedbackApi.submit(payload)
      setAnswer(payload)
      setMode('done')
      toast.success('Thank you — your feedback helps improve the model.')
    } catch (requestError) {
      toast.error(readableError(requestError))
    } finally {
      setSending(false)
    }
  }

  return (
    <section id="feedback" className="card-padded no-print scroll-mt-20">
      <h3 className="section-title text-sm">
        <MessageSquareText className="h-4 w-4 text-leaf-600" aria-hidden="true" />
        Was this diagnosis correct?
      </h3>

      {mode === 'done' && answer && (
        <div className="mt-2 text-sm">
          <p className={answer.was_correct ? 'text-leaf-700' : 'text-slate-700'}>
            {answer.was_correct
              ? 'You confirmed this diagnosis.'
              : `You reported this diagnosis as wrong${
                  answer.actual_class ? ` — it was ${labelFor(answer.actual_class)}` : ''
                }.`}
          </p>
          {!answer.was_correct && answer.comment && (
            <p className="mt-1 rounded-lg bg-slate-50 px-2.5 py-1.5 text-xs text-slate-600">“{answer.comment}”</p>
          )}
          <p className="mt-1 text-xs text-slate-500">
          Your answer helps measure real-world accuracy and inform future model updates.
          </p>
          {canRevise && (
            <button
              type="button"
              onClick={() => setMode('ask')}
              className="mt-2 text-xs font-semibold text-leaf-700 hover:underline"
            >
              Change answer
            </button>
          )}
        </div>
      )}

      {mode === 'ask' && (
        <>
          <p className="mt-1 text-sm text-slate-600">
            Your answer helps measure real-world accuracy and inform future model updates.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => submit(true)}
              disabled={sending}
              className="btn-secondary rounded-full"
            >
              {sending ? <Spinner className="h-4 w-4" /> : <ThumbsUp className="h-4 w-4 text-leaf-600" />}
              Yes, correct
            </button>
            <button
              type="button"
              onClick={() => setMode('correct')}
              disabled={sending}
              className="btn-secondary rounded-full"
            >
              <ThumbsDown className="h-4 w-4 text-red-500" />
              No, it was wrong
            </button>
          </div>
        </>
      )}

      {mode === 'correct' && (
        <form
          className="mt-3 space-y-3"
          onSubmit={(event) => {
            event.preventDefault()
            submit(false)
          }}
        >
          <div>
            <label htmlFor={`actual-${predictionId}`} className="label">
              What was it actually? <span className="font-normal text-slate-400">(optional)</span>
            </label>
            <select
              id={`actual-${predictionId}`}
              value={actualClass}
              onChange={(event) => setActualClass(event.target.value)}
              className="input"
              disabled={!options}
            >
              <option value="">{options ? "I'm not sure" : 'Loading diseases...'}</option>
              {groups.map(([crop, items]) => (
                <optgroup key={crop} label={crop}>
                  {items.map((item) => (
                    <option key={item.class_name} value={item.class_name}>
                      {item.disease}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={`comment-${predictionId}`} className="label">
              Anything else? <span className="font-normal text-slate-400">(optional)</span>
            </label>
            <textarea
              id={`comment-${predictionId}`}
              rows={2}
              maxLength={1000}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              placeholder="e.g. confirmed by the extension officer"
              className="input resize-none"
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="submit" disabled={sending} className="btn-primary">
              {sending && <Spinner className="h-4 w-4" />}
              Send correction
            </button>
            <button type="button" onClick={() => setMode(answer ? 'done' : 'ask')} className="btn-ghost">
              Cancel
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
