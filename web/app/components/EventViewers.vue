<script setup lang="ts">
const props = defineProps<{ eventId: number }>()
const active = useStreamsActive()
const count = ref<number>()
onMounted(() => {
  watch([active, () => props.eventId], ([enabled, id], _, onCleanup) => {
    count.value = undefined
    if (!enabled) return
    const source = new EventSource('/api/live/events/' + id + '/viewers')
    source.addEventListener('viewers', message => { count.value = JSON.parse(message.data) })
    source.addEventListener('error', () => { count.value = undefined })
    onCleanup(() => source.close())
  }, { immediate: true })
})
</script>

<template>
  <p v-if="count !== undefined">Сейчас смотрят: {{ count }}</p>
</template>
