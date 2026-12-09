<script setup lang="ts">
import type { EventItem } from '~/types/api'

useSeoMeta({ title: 'Изменить мероприятие', robots: 'noindex' })
const user = useUser()
const forbidden = () => createError({ status: 403, statusText: 'Forbidden', message: 'Нет прав на изменение мероприятия', fatal: true })
if (!user.value || user.value.role === 'student') throw forbidden()
const id = useRoute().params.id
const { data: event, error } = await useFetch<EventItem>(`/api/events/${id}`)
if (error.value || !event.value) {
  if (error.value?.status === 404 && user.value.role === 'organizer') throw forbidden()
  throw createError({ status: error.value?.status || 502, message: 'Не удалось загрузить мероприятие', fatal: true })
}
if (!canManageEvent(user.value, event.value.club_id)) throw forbidden()
</script>

<template><EventForm v-if="event" :initial="event" /></template>
