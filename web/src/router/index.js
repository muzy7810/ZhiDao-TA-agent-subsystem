import { createRouter, createWebHistory } from 'vue-router'

const currentUser = () => {
  try {
    return JSON.parse(localStorage.getItem('user') || 'null')
  } catch {
    return null
  }
}

export const homeFor = (role) =>
  role === 'student' ? '/chat' : role ? '/admin/dashboard' : '/login'

const routes = [
  {
    path: '/',
    redirect: () => homeFor(currentUser()?.role),
  },
  { path: '/login', component: () => import('../views/Login.vue'), meta: { public: true } },
  {
    path: '/admin',
    component: () => import('../layouts/AdminLayout.vue'),
    meta: { roles: ['teacher', 'ta', 'admin'] },
    redirect: '/admin/dashboard',
    children: [
      { path: 'dashboard', component: () => import('../views/Dashboard.vue') },
      { path: 'faq-admin', component: () => import('../views/FaqAdmin.vue') },
      { path: 'personas', component: () => import('../views/PersonaAdmin.vue'), meta: { roles: ['ta', 'teacher'] } },
      { path: 'manage', component: () => import('../views/Manage.vue') },
      { path: 'stats', component: () => import('../views/AdminStats.vue'), meta: { roles: ['admin'] } },
      { path: 'users', component: () => import('../views/AdminUsers.vue'), meta: { roles: ['admin'] } },
    ],
  },
  { path: '/chat', component: () => import('../views/Chat.vue'), meta: { roles: ['student'] } },
  { path: '/team', component: () => import('../views/TeamView.vue'), meta: { roles: ['student'] } },
  { path: '/plan', component: () => import('../views/PlanView.vue'), meta: { roles: ['student'] } },
  { path: '/progress', component: () => import('../views/Progress.vue'), meta: { roles: ['student'] } },
  { path: '/faq', component: () => import('../views/FaqView.vue'), meta: { roles: ['student'] } },
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  if (!to.meta.public && !token) return '/login'
  const role = currentUser()?.role
  if (token && localStorage.getItem('mustChangePassword') === '1' && to.path !== '/login') return '/login'
  if (to.path === '/login' && localStorage.getItem('mustChangePassword') === '1') return true
  if (to.path === '/login' && token) return homeFor(role)
  if (to.meta.roles && (!role || !to.meta.roles.includes(role))) return homeFor(role)
})

export default router
