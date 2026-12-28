export default defineEventHandler(async (event) => {
  const body = await readBody(event)
  const created = await callApi(event, '/api/auth/register', { method: 'POST', body })
  if (created.status !== 201) {
    setResponseStatus(event, created.status)
    return created.data
  }
  try {
    const login = await callApi(event, '/api/auth/login', {
      method: 'POST', body: { email: body.email, password: body.password },
    })
    if (login.status >= 200 && login.status < 300) {
      setResponseStatus(event, 201)
      return login.data
    }
  }
  catch {
    // Создание уже подтверждено. Повторять регистрацию не нужно.
  }
  setResponseStatus(event, 502)
  return { account_created: true, detail: 'Аккаунт создан. Автоматический вход не удался. Войдите со своим паролем.' }
})
