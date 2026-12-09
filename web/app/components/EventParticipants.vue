<script setup lang="ts">
const props = defineProps<{ eventId: number }>()
const { data, error } = await useFetch<{ full_name: string, created_at: string }[]>(
  () => `/bff/events/${props.eventId}/participants`, { server: false },
)
const dateTime = new Intl.DateTimeFormat('ru-RU', {
  timeZone: 'Asia/Tomsk', dateStyle: 'short', timeStyle: 'short',
})
</script>

<template>
  <p v-if="error" class="form__error" role="alert">{{ apiErrorMessage(error) }}</p>
  <section v-else-if="data">
    <h2>Участники ({{ data.length }})</h2>
    <ol v-if="data.length">
      <li v-for="(person, i) in data" :key="i">
        {{ person.full_name }} · <time :datetime="person.created_at">{{ dateTime.format(new Date(person.created_at)) }}</time>
      </li>
    </ol>
  </section>
</template>
