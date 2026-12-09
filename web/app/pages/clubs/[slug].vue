<script setup lang="ts">
import type { Club, EventPage } from '~/types/api'

const route = useRoute()
const config = useRuntimeConfig()
const slug = encodeURIComponent(String(route.params.slug))
const { data: club, error } = await useFetch<Club>(`/api/clubs/slug/${slug}`)
if (error.value || !club.value) {
  const missing = error.value?.status === 404
  throw createError({ status: missing ? 404 : 502, message: missing ? 'Клуб не найден' : 'Не удалось загрузить клуб', fatal: true })
}

const size = 6
const page = computed(() => Math.max(1, Number(route.query.page) || 1))
const { data: events, error: eventsError, refresh } = await useFetch<EventPage>('/api/events', {
  query: { club_id: club.value.id, page, size },
})
if (eventsError.value) {
  throw createError({ status: 502, message: 'Не удалось загрузить мероприятия клуба', fatal: true })
}
watch(useCatalogVersion(), () => refresh())
const pages = computed(() => Math.ceil((events.value?.total ?? 0) / size))

useSeoMeta({
  title: club.value.name,
  description: club.value.description,
  ogTitle: club.value.name,
  ogDescription: club.value.description,
  ogImage: new URL('/og-default.png', config.public.siteUrl).href,
  ogUrl: new URL(`/clubs/${slug}`, config.public.siteUrl).href,
})
</script>

<template>
  <section v-if="club">
    <h1>{{ club.name }}</h1>
    <p>{{ club.description }}</p>
    <p v-if="events?.total === 0" class="empty">У клуба пока нет мероприятий</p>
    <div v-else class="grid">
      <EventCard v-for="event in events?.items" :key="event.id" :event="event" />
    </div>
    <nav v-if="pages > 1" class="pager" aria-label="Страницы">
      <NuxtLink v-if="page > 1" :to="{ query: { page: page - 1 } }">← Раньше</NuxtLink>
      <span>Страница {{ page }} из {{ pages }}</span>
      <NuxtLink v-if="page < pages" :to="{ query: { page: page + 1 } }">Позже →</NuxtLink>
    </nav>
  </section>
</template>
