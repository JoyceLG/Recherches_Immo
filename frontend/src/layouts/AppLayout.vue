<script setup lang="ts">
import Button from 'primevue/button'
import { computed } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

const links = computed(() => [
  { to: '/', label: 'Tableau de bord', icon: 'pi pi-chart-line' },
  { to: '/resultats', label: 'Résultats', icon: 'pi pi-home' },
  { to: '/annonces', label: 'Annonces', icon: 'pi pi-inbox' },
  { to: '/recherches', label: 'Recherches', icon: 'pi pi-search' },
  { to: '/sources', label: 'Sources', icon: 'pi pi-globe' },
  { to: '/journal', label: 'Journal', icon: 'pi pi-list' },
  ...(auth.isAdmin ? [{ to: '/utilisateurs', label: 'Utilisateurs', icon: 'pi pi-users' }] : []),
])

async function logout() {
  await auth.logout()
  await router.push({ name: 'login' })
}
</script>

<template>
  <div class="layout">
    <header class="topbar">
      <RouterLink to="/" class="brand">
        <img src="/favicon.svg" alt="" width="28" height="28" />
        <span>Recherches Immobilières</span>
      </RouterLink>
      <nav>
        <RouterLink
          v-for="link in links"
          :key="link.to"
          :to="link.to"
          class="nav-link"
          :class="{ exact: link.to === '/' }"
        >
          <i :class="link.icon" />
          <span>{{ link.label }}</span>
        </RouterLink>
      </nav>
      <div class="user">
        <RouterLink to="/compte" class="nav-link">
          <i class="pi pi-user" />
          <span>{{ auth.user?.display_name }}</span>
        </RouterLink>
        <Button
          icon="pi pi-sign-out"
          text
          rounded
          aria-label="Se déconnecter"
          v-tooltip.bottom="'Se déconnecter'"
          @click="logout"
        />
      </div>
    </header>
    <main>
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.topbar {
  display: flex;
  align-items: center;
  gap: 1.5rem;
  padding: 0.5rem 1.5rem;
  background: #fff;
  border-bottom: 1px solid var(--app-border);
  position: sticky;
  top: 0;
  z-index: 10;
  flex-wrap: wrap;
}
.brand {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-weight: 700;
  text-decoration: none;
  color: inherit;
}
nav {
  display: flex;
  gap: 0.25rem;
  flex: 1;
  flex-wrap: wrap;
}
.nav-link {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.5rem 0.75rem;
  border-radius: 8px;
  text-decoration: none;
  color: #334155;
  font-size: 0.925rem;
}
.nav-link:hover {
  background: #f1f5f9;
}
.nav-link.router-link-active:not(.exact),
.nav-link.exact.router-link-exact-active {
  background: var(--p-primary-50);
  color: var(--p-primary-800);
  font-weight: 600;
}
.user {
  display: flex;
  align-items: center;
  gap: 0.25rem;
}
</style>
