export default defineEventHandler(async (event) => {
  const id = idParam(event)
  return relayApi(event, `/api/events/${id}`, { method: 'PATCH', body: await readBody(event) })
})
