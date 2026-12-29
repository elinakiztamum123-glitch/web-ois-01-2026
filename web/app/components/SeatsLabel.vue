<script setup lang="ts">
import type { EventItem } from '~/types/api'

const props = defineProps<{ event: EventItem, showCapacity?: boolean }>()
const free = useFreeSeats(() => props.event)

const live = useLiveSeats()
const changed = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined
watch(free, () => {
  changed.value = true
  clearTimeout(timer)
  timer = setTimeout(() => (changed.value = false), 1500)
})
</script>

<template>
  <span class="seats" :class="{ 'seats--none': free <= 0, 'seats--changed': changed }">
    {{ seatsLabel(free) }}<template v-if="showCapacity"> из {{ live[event.id]?.capacity ?? event.capacity }}</template>
  </span>
</template>