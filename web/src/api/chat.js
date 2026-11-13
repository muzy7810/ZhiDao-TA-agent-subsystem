/** POST SSE；只有服务端 done 表示整轮已保存。 */
export async function streamChat(body, handlers = {}, { signal } = {}) {
  const token = localStorage.getItem('token')
  let reader
  const interrupted = () => handlers.onError?.(
    signal?.aborted ? '已停止等待。可以恢复或重试这次提问。'
      : '连接中断。恢复或重试这次提问时，会先检查是否已保存。',
  )
  try {
    const resp = await fetch('/api/v1/agent/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
      body: JSON.stringify(body),
      signal,
    })
    if (!resp.ok) {
      let msg = '服务暂时不可用，请稍后重试'
      try {
        const j = await resp.json()
        if (typeof j.detail === 'string') msg = j.detail
        else if (resp.status === 422) msg = '请检查问题长度和角色选择'
      } catch { /* use the default message */ }
      handlers.onError?.(msg)
      return
    }
    if (!resp.body || !resp.headers.get('content-type')?.includes('text/event-stream')) {
      await resp.body?.cancel()
      handlers.onError?.('回复异常。可以恢复或重试这次提问。')
      return
    }
    reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    while (true) {
      const { value, done } = await reader.read()
      if (done) {
        interrupted()
        return
      }
      buf += decoder.decode(value, { stream: true })
      if (buf.length > 128 * 1024) {
        handlers.onError?.('回复异常。可以恢复或重试这次提问。')
        return
      }
      let sep
      while ((sep = /\r?\n\r?\n/.exec(buf))) {
        const raw = buf.slice(0, sep.index)
        buf = buf.slice(sep.index + sep[0].length)
        let event = 'message'
        const lines = []
        for (const line of raw.split(/\r?\n/)) {
          if (line.startsWith('event:')) event = line.slice(6).trim()
          else if (line.startsWith('data:')) lines.push(line.slice(5).replace(/^ /, ''))
        }
        if (!lines.length) continue
        let payload
        try {
          payload = JSON.parse(lines.join('\n'))
          if (!payload || typeof payload !== 'object') throw new Error()
        } catch {
          handlers.onError?.('回复异常。可以恢复或重试这次提问。')
          return
        }
        if (event === 'notice') handlers.onNotice?.(payload)
        else if (event === 'meta') handlers.onMeta?.(payload)
        else if (event === 'segment') handlers.onSegment?.(payload)
        else if (event === 'delta') handlers.onDelta?.(payload.content)
        else if (event === 'done' || event === 'error') {
          if (event === 'done') handlers.onDone?.(payload)
          else handlers.onError?.(payload.message || '生成失败，请重试')
          return
        }
      }
    }
  } catch {
    interrupted()
  } finally {
    if (reader) {
      reader.cancel().catch(() => {})
      reader.releaseLock()
    }
  }
}
