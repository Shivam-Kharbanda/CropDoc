const MIN_LEAF_LIKENESS = 0.12

export function isOutsideLeafDomain(result) {
  return Number.isFinite(result?.leaf_likeness) && result.leaf_likeness < MIN_LEAF_LIKENESS
}

export function needsPredictionReview(result) {
  return Boolean(result?.low_confidence || isOutsideLeafDomain(result))
}
