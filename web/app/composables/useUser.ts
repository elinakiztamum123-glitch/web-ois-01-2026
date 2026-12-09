import type { User } from '~/types/api'


export const useUser = () => useState<User | null>('user', () => null)