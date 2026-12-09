export function nextPath(next: unknown) {
  const value = String(next ?? '/')
  return value.startsWith('/') && !value.startsWith('//') && !value.startsWith('/\\') ? value : '/'
}
