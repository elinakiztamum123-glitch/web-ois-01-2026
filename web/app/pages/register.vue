<script setup lang="ts">
import type { User } from '~/types/api'

useSeoMeta({ title: 'Регистрация', robots: 'noindex' })
const route = useRoute()
const next = computed(() => nextPath(route.query.next))
const user = useUser()
const form = reactive({ full_name: '', email: '', password: '' })
const errors = ref<Partial<Record<keyof typeof form, string>>>({})
const message = ref('')
const pending = ref(false)
const created = ref(false)

async function submit() {
  if (pending.value || created.value) return
  errors.value = {}
  message.value = ''
  pending.value = true
  try {
    user.value = await $fetch<User>('/bff/register', { method: 'POST', body: form })
    await navigateTo(next.value)
  }
  catch (e) {
    const err = e as { status?: number, data?: { account_created?: boolean, detail?: unknown } }
    const detail = err.data?.detail
    if (err.status === 409) errors.value.email = 'Этот email уже зарегистрирован'
    else if (err.status === 422 && Array.isArray(detail)) {
      for (const item of detail) {
        const field = item.loc?.at(-1)
        if (field === 'email') errors.value.email = 'Проверьте адрес почты'
        else if (field === 'password') errors.value.password = item.type === 'string_too_long'
          ? 'Пароль не длиннее 128 символов' : 'Пароль — не короче 15 символов'
        else if (field === 'full_name') errors.value.full_name = 'Имя должно содержать от 2 до 200 символов'
        else message.value = 'Проверьте поля формы'
      }
    } else {
      created.value = !!err.data?.account_created
      message.value = apiErrorMessage(e)
    }
  }
  finally { pending.value = false }
}
</script>

<template>
  <form class="form" @submit.prevent="submit">
    <h1>Регистрация</h1>
    <label class="field">
      <span>Имя</span>
      <input v-model.trim="form.full_name" required minlength="2" maxlength="200" autocomplete="name">
      <span v-if="errors.full_name" class="form__error" role="alert">{{ errors.full_name }}</span>
    </label>
    <label class="field">
      <span>Email</span>
      <input v-model.trim="form.email" type="email" required autocomplete="email"
        @invalid="errors.email = 'Проверьте адрес почты'" @input="delete errors.email">
      <span v-if="errors.email" class="form__error" role="alert">{{ errors.email }}</span>
    </label>
    <label class="field">
      <span>Пароль</span>
      <input v-model="form.password" type="password" required minlength="15" maxlength="128" autocomplete="new-password"
        @invalid="errors.password = 'Пароль — не короче 15 символов'" @input="delete errors.password">
      <span v-if="errors.password" class="form__error" role="alert">{{ errors.password }}</span>
    </label>
    <p v-if="message" class="form__error" role="alert">{{ message }}</p>
    <NuxtLink v-if="created" :to="{ path: '/login', query: { next } }">Войти</NuxtLink>
    <button v-else class="button" :disabled="pending">Зарегистрироваться</button>
  </form>
</template>
