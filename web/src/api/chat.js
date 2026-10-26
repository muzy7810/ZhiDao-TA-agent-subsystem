/** POST + SSE 流式对话（EventSource 不支持 POST，用 fetch + ReadableStream 解析）。 */
export async function streamChat(body, handlers = {}) {
  const token = localStorage.getItem('token')
  let resp
  try {
    resp = await fetch('/api/v1/agent/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify(body),
    })
  } catch {
    handlers.onError?.('网络异常，请检查服务是否已启动')
    return
  }

  if (!resp.ok) {
    let msg = '服务暂时不可用，请稍后重试'
    try {
      const j = await resp.json()
      msg = typeof j.detail === 'string' ? j.detail : msg
    } catch { /* ignore */ }
    handlers.onError?.(msg)
    return
  }

  if (!resp.body || !resp.headers.get('content-type')?.includes('text/event-stream')) {
    handlers.onError?.('回复格式异常，请稍后重试')
    return
  }
  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  while (true) {
    let r
    try {
      r = await reader.read()
    } catch {
      handlers.onError?.('连接中断')
      return
    }
    if (r.done) {
      handlers.onError?.('连接提前结束，回复可能不完整，请重试')
      return
    }
    buf += decoder.decode(r.value, { stream: true })
    let idx
    while ((idx = buf.indexOf('\n\n')) >= 0) {
      const raw = buf.slice(0, idx)
      buf = buf.slice(idx + 2)
      let event = 'message'
      let data = ''
      for (const line of raw.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        else if (line.startsWith('data:')) data += line.slice(5).trim()
      }
      if (!data) continue
      let payload
      try {
        payload = JSON.parse(data)
      } catch {
        continue
      }
      if (event === 'notice') handlers.onNotice?.(payload)
      else if (event === 'meta') handlers.onMeta?.(payload)
      else if (event === 'segment') handlers.onSegment?.(payload)
      else if (event === 'delta') handlers.onDelta?.(payload.content)
      else if (event === 'done' || event === 'error') {
        // A terminal event ends the UI even when the upstream keeps its socket open.
        reader.cancel().catch(() => {})
        if (event === 'done') handlers.onDone?.(payload)
        else handlers.onError?.(payload.message || '生成失败，请重试')
        return
      }
    }
  }
}
