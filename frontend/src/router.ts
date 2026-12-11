import { createRouter, createWebHistory } from 'vue-router'

import { onUnauthorized } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/connexion', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { public: true } },
    {
      path: '/',
      component: () => import('@/layouts/AppLayout.vue'),
      children: [
        { path: '', name: 'dashboard', component: () => import('@/views/DashboardView.vue') },
        { path: 'resultats', name: 'results', component: () => import('@/views/ResultsView.vue') },
        { path: 'biens/:id', name: 'property', component: () => import('@/views/PropertyView.vue'), props: true },
        { path: 'annonces', name: 'listings', component: () => import('@/views/ListingsView.vue') },
        { path: 'recherches', name: 'searches', component: () => import('@/views/SearchesView.vue') },
        { path: 'recherches/nouvelle', name: 'search-new', component: () => import('@/views/SearchEditView.vue') },
        { path: 'recherches/:id', name: 'search-edit', component: () => import('@/views/SearchEditView.vue'), props: true },
        { path: 'sources', name: 'sources', component: () => import('@/views/SourcesView.vue') },
        { path: 'journal', name: 'jobs', component: () => import('@/views/JobsView.vue') },
        { path: 'utilisateurs', name: 'users', component: () => import('@/views/UsersView.vue'), meta: { admin: true } },
        { path: 'compte', name: 'account', component: () => import('@/views/AccountView.vue') },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.loaded) await auth.fetchMe()
  if (to.meta.public) return true
  if (!auth.user) return { name: 'login', query: to.fullPath !== '/' ? { redirect: to.fullPath } : {} }
  if (to.meta.admin && !auth.isAdmin) return { name: 'dashboard' }
  return true
})

onUnauthorized(() => {
  useAuthStore().reset()
  if (router.currentRoute.value.name !== 'login') {
    void router.push({ name: 'login', query: { redirect: router.currentRoute.value.fullPath } })
  }
})
