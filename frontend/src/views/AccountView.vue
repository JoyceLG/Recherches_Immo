<script setup lang="ts">
import Button from 'primevue/button'
import Message from 'primevue/message'
import Password from 'primevue/password'
import Tag from 'primevue/tag'
import { useToast } from 'primevue/usetoast'
import { ref } from 'vue'

import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const toast = useToast()
const current = ref('')
const next = ref('')
const confirmNext = ref('')
const error = ref<string | null>(null)

async function submit() {
  error.value = null
  if (next.value !== confirmNext.value) {
    error.value = 'Les deux mots de passe ne correspondent pas.'
    return
  }
  try {
    await auth.changePassword(current.value, next.value)
    current.value = next.value = confirmNext.value = ''
    toast.add({ severity: 'success', summary: 'Mot de passe modifié', detail: 'Vos autres sessions ont été déconnectées.', life: 4000 })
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
</style>
