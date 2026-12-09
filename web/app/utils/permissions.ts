import type { User } from '~/types/api'

export function canManageEvent(user: User | null, clubId: number) {
  return user?.role === 'admin' || (user?.role === 'organizer' && user.clubs.some(club => club.id === clubId))
}
