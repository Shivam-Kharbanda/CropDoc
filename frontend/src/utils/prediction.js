const MIN_LEAF_LIKENESS = 0.12

export function isOutsideLeafDomain(result) {
  return Number.isFinite(result?.leaf_likeness) && result.leaf_likeness < MIN_LEAF_LIKENESS
}

/** The trust layer found no known disease that fits (or the photo looks unlike training data). */
export function isUnrecognised(result) {
  // Live results carry `trust`; stored scans carry `trust_verdict`.
  return (result?.trust?.verdict ?? result?.trust_verdict) === 'unknown'
}

export function needsPredictionReview(result) {
  return Boolean(result?.low_confidence || isOutsideLeafDomain(result) || isUnrecognised(result))
}
