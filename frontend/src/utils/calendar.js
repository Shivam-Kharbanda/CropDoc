/** Calendar (.ics) files, so spray rounds and rescans land in the farmer's phone calendar. */

const encoder = new TextEncoder()
const pad = (value) => String(value).padStart(2, '0')

function compactDay(date) {
  return `${date.getUTCFullYear()}${pad(date.getUTCMonth() + 1)}${pad(date.getUTCDate())}`
}

function parseDay(isoDay) {
  const [year, month, day] = isoDay.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day))
}

/** `YYYY-MM-DD` plus `days`, without time-zone or daylight-saving drift. */
export function addDays(isoDay, days) {
  const date = parseDay(isoDay)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

function escapeText(value) {
  return String(value ?? '')
    .replace(/\\/g, '\\\\')
    .replace(/\r?\n/g, '\\n')
    .replace(/[,;]/g, (char) => `\\${char}`)
}

// Lines may hold at most 75 octets; longer ones continue on the next line after one space.
function fold(line) {
  const parts = []
  let current = ''
  let size = 0
  for (const char of line) {
    const bytes = encoder.encode(char).length
    if (size + bytes > (parts.length ? 74 : 75)) {
      parts.push(current)
      current = ''
      size = 0
    }
    current += char
    size += bytes
  }
  parts.push(current)
  return parts.join('\r\n ')
}

/**
 * @param {{date: string, title: string, description?: string}[]} events all-day events, `date` as YYYY-MM-DD
 * @returns {string} an iCalendar document with a 7 AM reminder on each day
 */
export function buildCalendar(events) {
  const now = new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '')
  const batch = Math.random().toString(36).slice(2, 10)
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//CropDoc//Crop care planner//EN', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH']
  events.forEach((event, index) => {
    const start = parseDay(event.date)
    const end = parseDay(addDays(event.date, 1))
    lines.push(
      'BEGIN:VEVENT',
      `UID:${compactDay(start)}-${index}-${batch}@cropdoc`,
      `DTSTAMP:${now}`,
      `DTSTART;VALUE=DATE:${compactDay(start)}`,
      `DTEND;VALUE=DATE:${compactDay(end)}`,
      `SUMMARY:${escapeText(event.title)}`,
      ...(event.description ? [`DESCRIPTION:${escapeText(event.description)}`] : []),
      'BEGIN:VALARM',
      'ACTION:DISPLAY',
      `DESCRIPTION:${escapeText(event.title)}`,
      'TRIGGER:PT7H',
      'END:VALARM',
      'END:VEVENT',
    )
  })
  lines.push('END:VCALENDAR')
  return `${lines.map(fold).join('\r\n')}\r\n`
}

/** Save the events as an .ics file; phones open it straight in their calendar app. */
export function downloadCalendar(filename, events) {
  const url = URL.createObjectURL(new Blob([buildCalendar(events)], { type: 'text/calendar;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
