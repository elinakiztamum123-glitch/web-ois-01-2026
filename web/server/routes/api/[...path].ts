export default defineEventHandler(async (event) => {
  const target = useRuntimeConfig(event).apiInternalUrl + event.path
  if (!event.path.startsWith('/api/live/')) return proxyRequest(event, target)

  const controller = new AbortController()
  event.node.res.once('close', () => controller.abort())
  try {
    return await proxyRequest(event, target, { fetchOptions: { signal: controller.signal } })
  }
  catch (error) {
    if (!controller.signal.aborted) throw error
  }
})
