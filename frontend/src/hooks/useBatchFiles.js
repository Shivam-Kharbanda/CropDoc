import { useCallback, useEffect, useRef, useState } from 'react'

// Mirrors the backend defaults MAX_BATCH_IMAGES, MAX_UPLOAD_MB and ALLOWED_IMAGE_TYPES.
export const MAX_BATCH_FILES = 10
export const MAX_BATCH_FILE_MB = 10
export const BATCH_ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/bmp']

/** Selected photos for a batch scan, each with a preview URL that is always revoked. */
export default function useBatchFiles() {
  const [items, setItems] = useState([])
  const [problems, setProblems] = useState([])
  const itemsRef = useRef([])
  const nextId = useRef(0)

  useEffect(() => () => itemsRef.current.forEach((item) => URL.revokeObjectURL(item.url)), [])

  const commit = useCallback((next) => {
    itemsRef.current = next
    setItems(next)
  }, [])

  const add = useCallback(
    (fileList) => {
      const issues = []
      const accepted = []
      for (const file of Array.from(fileList || [])) {
        if (!BATCH_ACCEPTED_TYPES.includes(file.type)) issues.push(`${file.name}: not a JPEG, PNG, WebP or BMP image.`)
        else if (file.size > MAX_BATCH_FILE_MB * 1024 * 1024) issues.push(`${file.name}: larger than ${MAX_BATCH_FILE_MB} MB.`)
        else accepted.push(file)
      }
      const room = Math.max(MAX_BATCH_FILES - itemsRef.current.length, 0)
      if (accepted.length > room) {
        issues.push(`A batch holds ${MAX_BATCH_FILES} photos — ${accepted.length - room} not added.`)
      }
      const added = accepted.slice(0, room).map((file) => {
        nextId.current += 1
        return { id: nextId.current, file, url: URL.createObjectURL(file) }
      })
      commit([...itemsRef.current, ...added])
      setProblems(issues)
    },
    [commit],
  )

  const remove = useCallback(
    (id) => {
      const target = itemsRef.current.find((item) => item.id === id)
      if (target) URL.revokeObjectURL(target.url)
      commit(itemsRef.current.filter((item) => item.id !== id))
      setProblems([])
    },
    [commit],
  )

  const clear = useCallback(() => {
    itemsRef.current.forEach((item) => URL.revokeObjectURL(item.url))
    commit([])
    setProblems([])
  }, [commit])

  return { items, problems, add, remove, clear }
}
