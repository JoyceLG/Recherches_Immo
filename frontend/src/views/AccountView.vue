<script setup lang="ts">
import Button from 'primevue/button'
import Message from 'primevue/message'
import Password from 'primevue/password'
import Tag from 'primevue/tag'
import { useToast } from 'primevue/usetoast'
import { onMounted, ref } from 'vue'

import { api, ApiError } from '@/api/client'
import type { TrustedDevice } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { formatDate, formatDateTime } from '@/utils/format'

const auth = useAuthStore()
const toast = useToast()
const current = ref('')
const next = ref('')
const confirmNext = ref('')
const error = ref<string | null>(null)
const devices = ref<TrustedDevice[]>([])

async function loadDevices() {
  devices.value = await api.get<TrustedDevice[]>('/auth/devices')
}

async function revoke(d: TrustedDevice) {
  await api.delete(`/auth/devices/${d.id}`)
  toast.add({ severity: 'success', summary: 'Appareil retiré', detail: d.label, life: 3000 })
  await loadDevices()
}

onMounted(loadDevices)

async function submit() {
  error.value = null
  if (next.value !== confirmNext.value) {
    error.value = 'Les deux mots de passe ne correspondent pas.'
    return
  }
  try {
    await auth.changePassword(current.value, next.value)
    current.value = next.value = confirmNext.value = ''
    toast.add({ severity: 'success', summary: 'Mot de passe modifié', detail: 'Vos autres sessions et appareils de confiance ont été déconnectés.', life: 4000 })
    await loadDevices()
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : String(e)
  }
}
</script>

<template>
  <div class="page">
    <div class="page-header"><h1>Mon compte</h1></div>
    <div class="grid grid-2">
      <div class="panel">
        <h2>Profil</h2>
        <p><strong>{{ auth.user?.display_name }}</strong><br /><span class="muted">{{ auth.user?.email }}</span></p>
        <p>Rôle : {{ auth.isAdmin ? 'Administrateur' : 'Membre' }}</p>
        <p>Double authentification : <Tag value="Active" severity="success" /></p>
        <p class="muted small">
          En cas de perte du téléphone, un administrateur peut réinitialiser votre 2FA.
        </p>
      </div>
      <form class="panel grid" @submit.prevent="submit">
        <h2>Changer de mot de passe</h2>
        <Message v-if="error" severity="error" :closable="false">{{ error }}</Message>
        <div class="field"><label for="cur">Mot de passe actuel</label><Password v-model="current" input-id="cur" :feedback="false" toggle-mask fluid autocomplete="current-password" required /></div>
        <div class="field"><label for="new">Nouveau mot de passe</label><Password v-model="next" input-id="new" toggle-mask fluid autocomplete="new-password" required /></div>
        <div class="field"><label for="new2">Confirmation</label><Password v-model="confirmNext" input-id="new2" :feedback="false" toggle-mask fluid autocomplete="new-password" required /></div>
        <Button type="submit" label="Enregistrer" :disabled="next.length < 12" />
      </form>
      <div class="panel">
        <h2>Appareils de confiance</h2>
        <p class="muted small">
          Sur ces appareils, seul le mot de passe est demandé ; le code de double authentification
          est redemandé à la date indiquée. Changer de mot de passe les retire tous.
        </p>
        <p v-if="!devices.length" class="muted">
          Aucun appareil. Cochez « Faire confiance à cet appareil » lors de la saisie du code.
        </p>
        <ul class="devices">
          <li v-for="d in devices" :key="d.id">
            <div>
              <strong>{{ d.label }}</strong>
              <Tag v-if="d.current" value="Cet appareil" severity="info" class="ml" />
              <div class="muted small">
                Dernière utilisation {{ formatDateTime(d.last_used_at) }} · code redemandé le
                {{ formatDate(d.expires_at) }}
              </div>
            </div>
            <Button icon="pi pi-times" text rounded severity="danger" aria-label="Retirer" v-tooltip="'Retirer'" @click="revoke(d)" />
          </li>
        </ul>
      </div>
    </div>
  </div>
</template>

<style scoped>
h2 {
  margin-top: 0;
  font-size: 1.1rem;
}
.small {
  font-size: 0.85rem;
}
.devices {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.5rem;
}
.devices li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
}
.ml {
  margin-left: 0.4rem;
}
</style>
