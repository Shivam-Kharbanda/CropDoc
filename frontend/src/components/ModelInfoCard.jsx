import { useEffect, useState } from 'react'
import { Cpu, MessageSquareText } from 'lucide-react'
import { detection, feedback as feedbackApi, system } from '../api/endpoints'
import { percent } from '../utils/format'

// Display names for ml/cropdoc/models.py SUPPORTED_ARCHITECTURES.
const ARCHITECTURES = {
  efficientnet_b0: 'EfficientNet-B0',
  efficientnet_b1: 'EfficientNet-B1',
  resnet50: 'ResNet-50',
  resnet18: 'ResNet-18',
  mobilenet_v3_small: 'MobileNetV3-Small',
}

/**
 * What the loaded model can recognise and how well it scored, straight from the
 * checkpoint metadata - so nobody expects a diagnosis for a crop it never saw.
 * `showFeedback` adds the accuracy farmers report through the feedback buttons.
 */
export default function ModelInfoCard({ showFeedback = false, className = '' }) {
  const [model, setModel] = useState(null)
  const [classes, setClasses] = useState(null)
  const [fieldStats, setFieldStats] = useState(null)

  useEffect(() => {
    system.model().then(setModel).catch(() => setModel(null))
    detection.classes().then(setClasses).catch(() => setClasses(null))
    if (showFeedback) feedbackApi.summary().then(setFieldStats).catch(() => setFieldStats(null))
  }, [showFeedback])

  if (!model?.loaded || !classes) return null

  const metrics = model.training_metrics || {}
  const diseases = classes.classes.filter((item) => item.pathogen_type !== 'none').length

  return (
    <section className={`card-padded ${className}`}>
      <h2 className="section-title text-sm">
        <Cpu className="h-4 w-4 text-leaf-600" aria-hidden="true" />
        About the detection model
      </h2>

      <dl className="mt-3 grid grid-cols-2 gap-2.5 text-sm">
        <div className="rounded-xl bg-slate-50 p-2.5">
          <dt className="text-xs text-slate-500">Architecture</dt>
          <dd className="font-display font-semibold text-slate-800">
            {ARCHITECTURES[model.architecture] || model.architecture}
          </dd>
        </div>
        <div className="rounded-xl bg-slate-50 p-2.5">
          <dt className="text-xs text-slate-500">Conditions</dt>
          <dd className="font-display font-semibold text-slate-800">
            {model.num_classes} <span className="text-xs font-normal text-slate-500">({diseases} diseases)</span>
          </dd>
        </div>
        {metrics.val_accuracy != null && (
          <div className="rounded-xl bg-slate-50 p-2.5">
            <dt className="text-xs text-slate-500">PlantVillage validation accuracy</dt>
            <dd className="font-display font-semibold text-slate-800">{percent(metrics.val_accuracy)}</dd>
          </div>
        )}
        {metrics.val_f1_macro != null && (
          <div className="rounded-xl bg-slate-50 p-2.5">
            <dt className="text-xs text-slate-500">PlantVillage validation macro F1</dt>
            <dd className="font-display font-semibold text-slate-800">{percent(metrics.val_f1_macro)}</dd>
          </div>
        )}
      </dl>
      {(metrics.val_accuracy != null || metrics.val_f1_macro != null) && (
        <p className="mt-2 text-xs leading-relaxed text-slate-500">
          Measured on held-out PlantVillage photos. Real field performance may differ; a model score is
          not a guarantee of a correct diagnosis.
        </p>
      )}

      {model.calibration?.calibrated ? (
        <p className="mt-3 rounded-xl bg-leaf-50 p-2.5 text-xs leading-relaxed text-leaf-900">
          <strong>Calibrated:</strong> answers come with a {Math.round(model.calibration.coverage * 100)}% conformal
          guarantee, fitted on {model.calibration.num_calibration} held-out photos
          {model.calibration.evaluation?.test?.empirical_coverage != null &&
            ` (test coverage ${percent(model.calibration.evaluation.test.empirical_coverage)})`}
          .
        </p>
      ) : (
        <p className="mt-3 rounded-xl bg-amber-50 p-2.5 text-xs leading-relaxed text-amber-950">
          <strong>Not calibrated yet.</strong> Uncertainty is estimated without a statistical guarantee.
        </p>
      )}

      <p className="mt-3 text-xs font-semibold uppercase tracking-wide text-slate-500">Crops it recognises</p>
      <div className="mt-1.5 flex flex-wrap gap-1.5">
        {classes.crops.map((crop) => (
          <span key={crop} className="badge bg-leaf-50 text-leaf-800">
            {crop}
          </span>
        ))}
      </div>
      <p className="mt-2 text-xs text-slate-500">
        Photos of other crops cannot be diagnosed reliably by this model.
      </p>

      {showFeedback && fieldStats && (
        <div className="mt-4 border-t border-slate-100 pt-3">
          <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
            Accuracy reported by farmers
          </p>
          {fieldStats.total_feedback > 0 ? (
            <p className="mt-1 text-sm text-slate-700">
              <span className="font-display text-lg font-bold text-slate-900">
                {percent(fieldStats.field_accuracy, 0)}
              </span>{' '}
              of {fieldStats.total_feedback} answer{fieldStats.total_feedback === 1 ? '' : 's'} confirmed the
              diagnosis.
            </p>
          ) : (
            <p className="mt-1 text-sm text-slate-500">
              No feedback yet. Use “Was this diagnosis correct?” after a scan.
            </p>
          )}
        </div>
      )}
    </section>
  )
}
