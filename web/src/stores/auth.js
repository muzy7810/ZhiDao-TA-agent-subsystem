import { defineStore } from 'pinia'
import { api } from '../api'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('token') || '',
    user: JSON.parse(localStorage.getItem('user') || 'null'),
    mustChangePassword: localStorage.getItem('mustChangePassword') === '1',
  }),
  getters: {
    isLogged: (s) => !!s.token,
    roleLabel: (s) =>
      ({ admin: '管理员', teacher: '教师', ta: '助教', student: '学生' })[s.user?.role] || s.user?.role,
  },
  actions: {
    applySession(data) {
      this.token = data.access_token
      this.user = data.user
      this.mustChangePassword = data.must_change_password
      localStorage.setItem('token', data.access_token)
      localStorage.setItem('user', JSON.stringify(data.user))
      localStorage.setItem('mustChangePassword', data.must_change_password ? '1' : '0')
      return data
    },
    async login(username, password) {
      const { data } = await api.login({ username, password })
      return this.applySession(data)
    },
    async demoLogin(roleKey) {
      const { data } = await api.demoLogin(roleKey)
      return this.applySession(data)
    },
    async changePassword(oldPwd, newPwd) {
      const { data } = await api.changePassword({ old_password: oldPwd, new_password: newPwd })
      this.token = data.access_token
      localStorage.setItem('token', data.access_token)
      this.mustChangePassword = false
      localStorage.setItem('mustChangePassword', '0')
    },
    logout() {
      this.token = ''
      this.user = null
      this.mustChangePassword = false
      localStorage.clear()
      try {
        for (const key of Object.keys(sessionStorage)) {
          if (key.startsWith('zhidao:taskbook-draft:')) sessionStorage.removeItem(key)
        }
      } catch { /* storage may be unavailable */ }
    },
  },
})
