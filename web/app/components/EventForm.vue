<script setup lang="ts">
import type { Club, EventItem, Room } from '~/types/api'

const props = defineProps<{ initial?: EventItem }>()
const { data: options, error: loadError } = await useFetch<{ clubs: Club[], rooms: Room[] }>('/bff/event-form')
if (loadError.value) throw createError({ status: loadError.value.status || 502, message: 'Не удалось загрузить форму' })
const initial = props.initial
const heading = initial ? 'Изменить мероприятие' : 'Новое мероприятие'

function localTime(value?: string) {
  if (!value) return ''
  const parts = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Tomsk', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  }).formatToParts(new Date(value))
  const part = Object.fromEntries(parts.map(p => [p.type, p.value]))
  return `${part.year}-${part.month}-${part.day}T${part.hour}:${part.minute}:${part.second}`
}
function instant(local: string, original?: string) {
  // Браузер может убрать нулевые секунды. Сохраняем точность исходного времени.
  const normalized = local.length === 16 ? local + ':00' : local
  return original && normalized === localTime(original) ? original : normalized + '+07:00'
}

const form = reactive({
  title: initial?.title ?? '', description: initial?.description ?? '',
  club_id: initial?.club_id ?? (options.value?.clubs.length === 1 ? options.value.clubs[0]!.id : null),
  room_id: initial?.room_id ?? null, capacity: initial?.capacity ?? 30,
  start: localTime(initial?.starts_at), end: localTime(initial?.ends_at),
})
const error = ref('')
const pending = ref(false)
async function submit() {
  if (pending.value) return
  pending.value = true
  error.value = ''
  try {
    const body = {
      title: form.title, description: form.description, room_id: form.room_id, capacity: form.capacity,
      starts_at: instant(form.start, initial?.starts_at), ends_at: instant(form.end, initial?.ends_at),
    }
    const result = initial
      ? await $fetch<EventItem>(`/bff/events/${initial.id}`, { method: 'PATCH', body })
      : await $fetch<EventItem>('/bff/events', { method: 'POST', body: { ...body, club_id: form.club_id } })
    await navigateTo(`/events/${result.id}`)
  } catch (e) { error.value = apiErrorMessage(e) }
  finally { pending.value = false }
}
</script>

<template>
  <form class="form form--wide" @submit.prevent="submit">
    <h1>{{ heading }}</h1>
    <label class="field"><span>Название</span><input v-model.trim="form.title" required minlength="3" maxlength="200"></label>
    <label class="field"><span>Описание</span><textarea v-model.trim="form.description" rows="4" maxlength="5000" /></label>
    <div class="form__row">
      <label class="field"><span>Клуб</span>
        <select v-model.number="form.club_id" required :disabled="!!initial">
          <option :value="null" disabled>Выберите клуб</option>
          <option v-for="club in options?.clubs" :key="club.id" :value="club.id">{{ club.name }}</option>
        </select>
      </label>
      <label class="field"><span>Аудитория</span>
        <select v-model.number="form.room_id" required>
          <option :value="null" disabled>Выберите аудиторию</option>
          <option v-for="r in options?.rooms" :key="r.id" :value="r.id">{{ r.name }} · {{ r.capacity }} мест</option>
        </select>
      </label>
    </div>
    <p class="form__hint">Дата и время указаны по Томску.</p>
    <div class="form__row">
      <label class="field"><span>Начало</span><input v-model="form.start" type="datetime-local" step="1" required></label>
      <label class="field"><span>Конец</span><input v-model="form.end" type="datetime-local" step="1" required></label>
      <label class="field"><span>Мест</span><input v-model.number="form.capacity" type="number" min="1" max="1000" required></label>
    </div>
    <p v-if="!initial" class="form__hint">После создания мероприятие уходит на модерацию.</p>
    <p v-if="error" class="form__error" role="alert">{{ error }}</p>
    <button class="button" :disabled="pending">{{ initial ? 'Сохранить' : 'Создать' }}</button>
  </form>
</template>
