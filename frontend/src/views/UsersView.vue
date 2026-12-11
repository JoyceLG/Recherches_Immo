<script setup lang="ts">
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Password from 'primevue/password'
import Select from 'primevue/select'
import Tag from 'primevue/tag'
import { useConfirm } from 'primevue/useconfirm'
import { useToast } from 'primevue/usetoast'
import { onMounted, ref } from 'vue'

import { api, ApiError } from '@/api/client'
import type { Role, User } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/format'

const auth = useAuthStore()
const toast = useToast()
const confirm = useConfirm()
const users = ref<User[]>([])
const roles = [
  { label: 'Membre', value: 'member' },
  { label: 'Administrateur', value: 'admin' },
]

const creating = ref<{ email: string; display_name: string; password: string; role: Role } | null>(null)
const resetting = ref<{ user: User; password: string } | null>(null)
const error = ref<string | null>(null)

const load = async () => (users.value = await api.get<User[]>('/users'))
onMounted(load)

async function update(user: User, changes: Record<string, unknown>, message: string) {
  try {
    Object.assign(user, await api.patch<User>(`/users/${user.id}`, changes))
    toast.add({ severity: 'success', summary: message, life: 3000 })
  } catch (e) {
    toast.add({ severity: 'error', summary: 'Erreur', detail: (e as ApiError).message, life: 5000 })
  }
}

function resetTotp(user: User) {
  confirm.require({
    message: `Réinitialiser la double authentification de ${user.display_name} ? Il ou elle devra la reconfigurer à la prochaine connexion.`,
    header: 'Confirmation',
    acceptProps: { label: 'Réinitialiser', severity: 'danger' },
    rejectProps: { label: 'Annuler', severity: 'secondary', outlined: true },
    accept: () => update(user, { reset_totp: true }, '2FA réinitialisée'),
  })
}

async function create() {
  if (!creating.value) return
  error.value = null
  try {
    await api.post('/users', creating.value)
    creating.value = null
    await load()
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : String(e)
  }
}

async function savePassword() {
  if (!resetting.value) return
  await update(resetting.value.user, { password: resetting.value.password }, 'Mot de passe modifié')
  resetting.value = null
}
</script>

<template>
  <div class="page">
    <div class="page-header">
      <h1>Utilisateurs du foyer</h1>
      <Button label="Ajouter" icon="pi pi-user-plus" @click="creating = { email: '', display_name: '', password: '', role: 'member' }; error = null" />
    </div>
    <DataTable :value="users" striped-rows>
      <Column field="display_name" header="Nom" />
      <Column field="email" header="E-mail" />
      <Column header="Rôle">
        <template #body="{ data }">
          <Select :model-value="data.role" :options="roles" option-label="label" option-value="value" size="small" :disabled="data.id === auth.user?.id" @update:model-value="(v: string) => update(data, { role: v }, 'Rôle modifié')" />
        </template>
      </Column>
      <Column header="2FA">
        <template #body="{ data }"><Tag :value="data.totp_enabled ? 'Active' : 'À configurer'" :severity="data.totp_enabled ? 'success' : 'warn'" /></template>
      </Column>
      <Column header="Dernière connexion"><template #body="{ data }">{{ formatDateTime(data.last_login_at) }}</template></Column>
      <Column header="" body-class="actions">
        <template #body="{ data }">
          <template v-if="data.id !== auth.user?.id">
            <Button icon="pi pi-key" text rounded v-tooltip="'Nouveau mot de passe'" @click="resetting = { user: data, password: '' }" />
            <Button icon="pi pi-mobile" text rounded v-tooltip="'Réinitialiser la 2FA'" :disabled="!data.totp_enabled" @click="resetTotp(data)" />
            <Button :icon="data.is_active ? 'pi pi-lock' : 'pi pi-lock-open'" text rounded :severity="data.is_active ? 'danger' : 'success'" v-tooltip="data.is_active ? 'Désactiver' : 'Réactiver'" @click="update(data, { is_active: !data.is_active }, data.is_active ? 'Compte désactivé' : 'Compte réactivé')" />
          </template>
        </template>
      </Column>
    </DataTable>

    <Dialog :visible="creating !== null" modal header="Ajouter un membre" :style="{ width: 'min(480px, 95vw)' }" @update:visible="creating = null">
      <form v-if="creating" class="grid" @submit.prevent="create">
        <Message v-if="error" severity="error" :closable="false" class="pre">{{ error }}</Message>
        <div class="field"><label for="u-name">Nom</label><InputText id="u-name" v-model="creating.display_name" required /></div>
        <div class="field"><label for="u-email">E-mail</label><InputText id="u-email" v-model="creating.email" type="email" required /></div>
        <div class="field">
          <label for="u-pass">Mot de passe provisoire</label>
          <Password v-model="creating.password" input-id="u-pass" toggle-mask :feedback="false" fluid required />
          <small>12 caractères minimum. La 2FA sera configurée à la première connexion.</small>
        </div>
        <div class="field"><label for="u-role">Rôle</label><Select v-model="creating.role" input-id="u-role" :options="roles" option-label="label" option-value="value" /></div>
        <Button type="submit" label="Créer" />
      </form>
    </Dialog>

    <Dialog :visible="resetting !== null" modal :header="`Nouveau mot de passe : ${resetting?.user.display_name ?? ''}`" :style="{ width: 'min(420px, 95vw)' }" @update:visible="resetting = null">
      <form v-if="resetting" class="grid" @submit.prevent="savePassword">
        <Password v-model="resetting.password" toggle-mask :feedback="false" fluid required />
        <Button type="submit" label="Enregistrer" :disabled="resetting.password.length < 12" />
      </form>
    </Dialog>
  </div>
</template>

<style scoped>
:deep(.actions) {
  white-space: nowrap;
  text-align: right;
}
</style>
