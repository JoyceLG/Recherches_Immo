import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { api, ApiError } from '@/api/client'
import type { AuthStage, AuthState, TotpSetup, User } from '@/api/types'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const stage = ref<AuthStage | null>(null)
  const loaded = ref(false)

  const isAdmin = computed(() => user.value?.role === 'admin')

  function apply(state: AuthState): AuthState {
    stage.value = state.stage
    user.value = state.user
    return state
  }

  async function fetchMe(): Promise<void> {
    try {
      user.value = await api.get<User>('/auth/me')
      stage.value = 'full'
    } catch (e) {
      if (!(e instanceof ApiError) || e.status !== 401) throw e
      user.value = null
    } finally {
      loaded.value = true
    }
  }

  const login = async (email: string, password: string) =>
    apply(await api.post<AuthState>('/auth/login', { email, password }))
  const verifyTotp = async (code: string, trustDevice = false) =>
    apply(await api.post<AuthState>('/auth/totp/verify', { code, trust_device: trustDevice }))
  const setupTotp = () => api.post<TotpSetup>('/auth/totp/setup')
  const enableTotp = async (code: string) =>
    apply(await api.post<AuthState>('/auth/totp/enable', { code }))
  const changePassword = async (current_password: string, new_password: string) =>
    apply(await api.post<AuthState>('/auth/password', { current_password, new_password }))

  async function logout(): Promise<void> {
    await api.post('/auth/logout').catch(() => undefined)
    reset()
  }

  function reset(): void {
    user.value = null
    stage.value = null
  }

  return {
    user, stage, loaded, isAdmin,
    fetchMe, login, verifyTotp, setupTotp, enableTotp, changePassword, logout, reset,
  }
})
