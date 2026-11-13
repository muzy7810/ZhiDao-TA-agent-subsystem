import { createRouter, createWebHistory } from 'vue-router'
import { homeFor } from '../roleAccess'
export { homeFor } from '../roleAccess'

const currentUser = () => {
  try {
    return JSON.parse(localStorage.getItem('user') || 'null')
  } catch {
    return null
  }
}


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
    redirect: () => homeFor(currentUser()?.role),
    children: [
      { path: 'risks', component: () => import('../views/RiskList.vue'), meta: { roles: ['teacher', 'ta'] } },
      { path: 'notifications', component: () => import('../views/NotifyCenter.vue'), meta: { roles: ['teacher', 'ta'] } },
      { path: 'dashboard', component: () => import('../views/Dashboard.vue'), meta: { roles: ['teacher'] } },
      { path: 'my-teams', component: () => import('../views/Dashboard.vue'), meta: { roles: ['ta'] } },
      { path: 'teams/:teamId', component: () => import('../views/TeachingDetail.vue'), meta: { roles: ['teacher', 'ta'] } },
      { path: 'faq-stats', component: () => import('../views/FaqStats.vue'), meta: { roles: ['teacher'] } },
      { path: 'faq-admin', component: () => import('../views/FaqAdmin.vue'), meta: { roles: ['ta'] } },
      { path: 'personas', component: () => import('../views/PersonaAdmin.vue'), meta: { roles: ['ta'] } },
      { path: 'manage', component: () => import('../views/Manage.vue'), meta: { roles: ['teacher'] } },
      { path: 'stats', component: () => import('../views/AdminStats.vue'), meta: { roles: ['admin'] } },
      { path: 'logs', component: () => import('../views/AdminLogs.vue'), meta: { roles: ['admin'] } },
      { path: 'users/import', component: () => import('../views/AccountImport.vue'), meta: { roles: ['admin'] } },
      { path: 'users', component: () => import('../views/AdminUsers.vue'), meta: { roles: ['admin'] } },
    ],
  },
  { path: '/notifications', component: () => import('../views/NotifyCenter.vue'), meta: { roles: ['student'] } },
  { path: '/home', component: () => import('../views/StudentHome.vue'), meta: { roles: ['student'] } },
  { path: '/chat', component: () => import('../views/Chat.vue'), meta: { roles: ['student'] } },
  { path: '/team', component: () => import('../views/TeamView.vue'), meta: { roles: ['student'] } },
  { path: '/plan', component: () => import('../views/PlanView.vue'), meta: { roles: ['student'] } },
  { path: '/progress', component: () => import('../views/Progress.vue'), meta: { roles: ['student'] } },
  { path: '/:pathMatch(.*)*', component: () => import('../views/RouteNotice.vue'), props: { missing: true } },
  { path: '/access-denied', component: () => import('../views/RouteNotice.vue') },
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
  if (to.meta.roles && (!role || !to.meta.roles.includes(role))) return '/access-denied'
})

export default router
