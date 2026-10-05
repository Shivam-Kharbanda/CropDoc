/** Mirrors the backend rule (schemas/auth.py): >= 8 characters, a letter and a digit. */
export function passwordProblem(password) {
  if (password.length < 8) return 'Use at least 8 characters.'
  if (!/\p{L}/u.test(password)) return 'Include at least one letter.'
  if (!/\p{Nd}/u.test(password)) return 'Include at least one number.'
  if (new TextEncoder().encode(password).length > 72) return 'Use at most 72 characters.'
  return null
}
