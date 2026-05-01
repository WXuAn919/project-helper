const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

function apiUrl(path) {
  if (/^https?:\/\//.test(path)) return path
  return `${API_BASE_URL}${path}`
}

export async function streamPost(url, payload, handlers = {}) {
  const response = await fetch(apiUrl(url), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })

  if (!response.ok || !response.body) {
    const text = await response.text()
    throw new Error(text || `Request failed: ${response.status}`)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const events = buffer.split('\n\n')
    buffer = events.pop() || ''
    for (const raw of events) {
      const lines = raw.split('\n')
      const eventLine = lines.find((line) => line.startsWith('event:'))
      const dataLine = lines.find((line) => line.startsWith('data:'))
      if (!eventLine || !dataLine) continue
      const event = eventLine.replace('event:', '').trim()
      const dataText = dataLine.replace('data:', '').trim()
      let data = dataText
      try {
        data = JSON.parse(dataText)
      } catch {
        data = dataText
      }
      handlers[event]?.(data)
    }
  }
}

export async function getProjects() {
  const response = await fetch(apiUrl('/api/projects'))
  if (!response.ok) throw new Error('Failed to load project list')
  return response.json()
}

export async function getProjectFiles(projectId) {
  const response = await fetch(apiUrl(`/api/projects/${projectId}/files`))
  if (!response.ok) throw new Error('Failed to load source files')
  return response.json()
}

export async function getFileContent(projectId, path) {
  const response = await fetch(apiUrl('/api/files/content'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ project_id: projectId, path })
  })
  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `Request failed: ${response.status}`)
  }
  return response.json()
}

export async function getChatHistory(projectId) {
  const response = await fetch(apiUrl(`/api/projects/${projectId}/chat/history`))
  if (!response.ok) throw new Error('Failed to load chat history')
  return response.json()
}
