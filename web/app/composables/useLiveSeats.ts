import type { MaybeRefOrGetter } from 'vue'
import type { EventItem, SeatsUpdate } from '~/types/api'

export const useLiveSeats = () => useState<Record<number, SeatsUpdate>>('live-seats', () => ({}))
export const useLiveConnected = () => useState('live-connected', () => false)
export const useStreamsActive = () => useState('streams-active', () => true)
export const useCatalogVersion = () => useState('catalog-version', () => 0)

export function useFreeSeats(event: MaybeRefOrGetter<Pick<EventItem, 'id' | 'free_seats' | 'status'>>) {
  const live = useLiveSeats()
  return computed(() => {
    const item = toValue(event)
    const update = live.value[item.id]
    if (update) return update.free_seats
    return item.status === 'published' ? item.free_seats : 0
  })
}
