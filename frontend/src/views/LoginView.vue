<script setup lang="ts">
import Button from 'primevue/button'
import Checkbox from 'primevue/checkbox'
import InputOtp from 'primevue/inputotp'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Password from 'primevue/password'
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import type { TotpSetup } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

type Step = 'credentials' | 'totp' | 'enroll'
const step = ref<Step>('credentials')
const email = ref('')
const password = ref('')
const code = ref('')
const setup = ref<TotpSetup | null>(null)
const trustDays = ref(0)
const trustDevice = ref(false)
const error = ref<string | null>(null)
const busy = ref(false)

async function run(action: () => Promise<void>) {
  error.value = null
  busy.value = true
  try {
    await action()
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : 'Erreur de connexion au serveur.'
    code.value = ''
  } finally {
    busy.value = false
  }
}

async function finish() {
  const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
  await router.replace(redirect.startsWith('/') ? redirect : '/')
}

const submitCredentials = () =>
  run(async () => {
    const state = await auth.login(email.value, password.value)
    password.value = ''
    if (state.stage === 'full') return finish()
    if (state.stage === 'totp_pending') {
      trustDays.value = state.trusted_device_days ?? 0
      step.value = 'totp'
    }
    if (state.stage === 'totp_enroll') {
      setup.value = await auth.setupTotp()
      step.value = 'enroll'
    }
  })

const submitTotp = () =>
  run(async () => {
    await auth.verifyTotp(code.value, trustDevice.value)
    await finish()
  })

const submitEnroll = () =>
  run(async () => {
    await auth.enableTotp(code.value)
    await finish()
  })

function restart() {
  step.value = 'credentials'
  code.value = ''
  error.value = null
}
</script>

<template>
  <div class="login">
    <div class="card">
      <div class="brand">
        <img src="/favicon.svg" alt="" width="40" height="40" />
        <h1>Recherches Immobilières</h1>
      </div>

      <Message v-if="error" severity="error" :closable="false">{{ error }}</Message>

      <form v-if="step === 'credentials'" class="grid" @submit.prevent="submitCredentials">
        <div class="field">
          <label for="email">Adresse e-mail</label>
          <InputText id="email" v-model="email" type="email" autocomplete="username" required autofocus />
        </div>
        <div class="field">
          <label for="password">Mot de passe</label>
          <Password
            v-model="password"
            input-id="password"
            :feedback="false"
            toggle-mask
            fluid
            autocomplete="current-password"
            required
          />
        </div>
        <Button type="submit" label="Se connecter" :loading="busy" />
      </form>

      <form v-else-if="step === 'totp'" class="grid" @submit.prevent="submitTotp">
        <p>Saisissez le code à 6 chiffres affiché par votre application d'authentification.</p>
        <InputOtp v-model="code" :length="6" integer-only class="otp" />
        <div v-if="trustDays > 0" class="trust">
          <Checkbox v-model="trustDevice" input-id="trust" binary />
          <label for="trust">
            Faire confiance à cet appareil : ne plus demander le code pendant {{ trustDays }} jours
          </label>
        </div>
        <Button type="submit" label="Valider" :loading="busy" :disabled="code.length !== 6" />
        <Button type="button" label="Changer de compte" text @click="restart" />
      </form>

      <form v-else-if="step === 'enroll' && setup" class="grid" @submit.prevent="submitEnroll">
        <p>
          <strong>Activez la double authentification.</strong> Scannez ce QR code avec une application
          comme Google Authenticator, Microsoft Authenticator ou Aegis, puis saisissez le code
          affiché.
        </p>
        <!-- SVG généré par le serveur à partir du secret : pas de contenu externe. -->
        <div class="qr" v-html="setup.qr_svg" />
        <p class="muted secret">
          Saisie manuelle : <code>{{ setup.secret }}</code>
        </p>
        <InputOtp v-model="code" :length="6" integer-only class="otp" />
        <Button type="submit" label="Activer et continuer" :loading="busy" :disabled="code.length !== 6" />
      </form>
    </div>
  </div>
</template>

<style scoped>
.login {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 1rem;
}
.card {
  width: min(420px, 100%);
  background: #fff;
  border: 1px solid var(--app-border);
  border-radius: 14px;
  padding: 2rem;
  display: grid;
  gap: 1.25rem;
}
.brand {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}
.brand h1 {
  font-size: 1.3rem;
  margin: 0;
}
.otp {
  justify-content: center;
}
.trust {
  display: flex;
  gap: 0.5rem;
  align-items: flex-start;
  font-size: 0.9rem;
}
.qr {
  display: flex;
  justify-content: center;
}
.secret {
  font-size: 0.8rem;
  word-break: break-all;
  text-align: center;
}
</style>
