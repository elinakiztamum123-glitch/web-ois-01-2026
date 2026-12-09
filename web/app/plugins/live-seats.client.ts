import type { SeatsUpdate } from '~/types/api'

export default defineNuxtPlugin(() => {
  const live = useLiveSeats()
  const connected = useLiveConnected()
  const active = useStreamsActive()
  const catalog = useCatalogVersion()

  onNuxtReady(() => {
    let timer: ReturnType<typeof setTimeout> | undefined
    let receivedSnapshot = false

    watch(active, (enabled, _, onCleanup) => {
      if (!enabled) return
      const source = new EventSource('/api/live/seats')
      const updateConnection = () => { connected.value = source.readyState === EventSource.OPEN }
      source.addEventListener('open', updateConnection)
      source.addEventListener('error', updateConnection)
      source.addEventListener('snapshot', (message) => {
        const items: SeatsUpdate[] = JSON.parse(message.data)
        live.value = Object.fromEntries(items.map(item => [item.event_id, item]))
        if (receivedSnapshot) catalog.value++
        receivedSnapshot = true
      })
      source.addEventListener('seats', (message) => {
        const item: SeatsUpdate = JSON.parse(message.data)
        const previous = live.value[item.event_id]
        live.value[item.event_id] = item
        if ((previous?.status === 'published') !== (item.status === 'published')) catalog.value++
      })
      onCleanup(() => {
        source.close()
        connected.value = false
      })
    }, { immediate: true })

    function visibilityChanged() {
      clearTimeout(timer)
      if (document.visibilityState === 'hidden') {
        timer = setTimeout(() => { active.value = false }, 60_000)
      }
      else active.value = true
    }
    document.addEventListener('visibilitychange', visibilityChanged)
    visibilityChanged()
  })
})
