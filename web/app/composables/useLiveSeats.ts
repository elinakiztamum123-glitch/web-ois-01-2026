import type { MaybeRefOrGetter } from 'vue'
import type { EventItem, SeatsUpdate } from '~/types/api'

export const useLiveSeats = () => useState<Record<number, SeatsUpdate>>('live-seats', () => ({}))
export const useLiveConnected = () => useState('live-connected', () => false)
export const useStreamsActive = () => useState('streams-active', () => true)
export const useCatalogVersion = () => useState('catalog-version', () => 0)

export function useFreeSeats(event: MaybeRefOrGetter<Pick<EventItem, 'id' | 'free_seats'>>) {
  const live = useLiveSeats()
  return computed(() => live.value[toValue(event).id]?.free_seats ?? toValue(event).free_seats)
}
