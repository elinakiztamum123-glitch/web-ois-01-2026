interface Participant { full_name: string, created_at: string }
export default defineEventHandler(async (event) => {
  setResponseHeader(event, 'Cache-Control', 'private, no-store')
  const result = await callApi<Participant[]>(event, `/api/events/${idParam(event)}/registrations`)
  setResponseStatus(event, result.status)
  if (result.status !== 200) return result.data
  return result.data.map(({ full_name, created_at }) => ({ full_name, created_at }))
})
