import test from 'node:test'
import assert from 'node:assert/strict'
import { streamChat } from './chat.js'

globalThis.localStorage = { getItem: () => 'test-token' }

async function run(chunks, contentType = 'text/event-stream') {
  const events = []
  globalThis.fetch = async () => new Response(new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(new TextEncoder().encode(chunk))
      controller.close()
    },
  }), { headers: { 'content-type': contentType } })
  await streamChat({}, {
    onDelta: x => events.push(['delta', x]),
    onDone: x => events.push(['done', x]),
    onError: x => events.push(['error', x]),
  })
  return events
}

test('fragmented SSE reaches exactly one terminal state', async () => {
  const events = await run(['event: delta\ndata: {"content":"你', '好"}\n\n',
    'event: done\ndata: {"ok":true}\n\n'])
  assert.deepEqual(events, [['delta', '你好'], ['done', { ok: true }]])
})
test('premature EOF clears generating state with an error', async () => {
  const events = await run(['event: delta\ndata: {"content":"partial"}\n\n'])
  assert.equal(events.at(-1)[0], 'error')
})
test('error terminates without a second completion or EOF error', async () => {
  assert.deepEqual(await run(['event: error\ndata: {"message":"failed"}\n\n',
    'event: done\ndata: {}\n\n']), [['error', 'failed']])
})
test('HTML fallback is rejected instead of silently leaving a pending response', async () => {
  assert.equal((await run(['<html>'], 'text/html'))[0][0], 'error')
})
