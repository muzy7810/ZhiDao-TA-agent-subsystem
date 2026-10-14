import { createRouter, createWebHistory } from 'vue-router'

const currentUser = () => {
  try {
    return JSON.parse(localStorage.getItem('user') || 'null')
  } catch {
    return null
  }
}

export const homeFor = (role) => (role === 'student' ? '/chat' : '/manage')

const routes = [
  {
    path: '/',
    redirect: () => homeFor(currentUser()?.role),
  },
  { path: '/login', component: () => import('../views/Login.vue'), meta: { public: true } },
  { path: '/chat', component: () => import('../views/Chat.vue'), meta: { roles: ['student'] } },
  {
    path: '/manage',
    component: () => import('../views/Manage.vue'),
    meta: { roles: ['teacher', 'ta', 'admin'] },
  },
  { path: '/team', component: () => import('../views/TeamView.vue'), meta: { roles: ['student'] } },
  { path: '/plan', component: () => import('../views/PlanView.vue'), meta: { roles: ['student'] } },
  { path: '/progress', component: () => import('../views/Progress.vue'), meta: { roles: ['student'] } },
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  if (!to.meta.public && !token) return '/login'
  const role = currentUser()?.role
  if (to.path === '/login' && token) return homeFor(role)
  if (to.meta.roles && (!role || !to.meta.roles.includes(role))) return homeFor(role)
})

export default router
