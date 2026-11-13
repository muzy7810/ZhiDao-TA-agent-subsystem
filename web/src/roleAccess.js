export const homeFor = (role) => ({ student: '/home', teacher: '/admin/dashboard', ta: '/admin/my-teams', admin: '/admin/users' })[role] || '/login'
export const workspaces = {
  teacher: { title: '教学总览', description: '掌握全班进度与共性问题，安排课题组和指导助教。', items: [
    ['/admin/dashboard', '全局进度'], ['/admin/risks', '风险跟进'], ['/admin/notifications', '已发送提醒'], ['/admin/faq-stats', '共性问题'], ['/admin/manage', '教学编组'],
  ] },
  ta: { title: '助教工作台', description: '跟进所带课题组，维护 FAQ 与智能体指导内容。', items: [
    ['/admin/my-teams', '所带组跟进'], ['/admin/risks', '风险跟进'], ['/admin/notifications', '已发送提醒'], ['/admin/faq-admin', '审核常见问题'], ['/admin/personas', '助教回答设置'],
  ] },
  admin: { title: '系统管理', description: '管理账号生命周期，检查操作记录与服务用量。', items: [
    ['/admin/users', '账号管理'], ['/admin/users/import', '批量导入账号'], ['/admin/logs', '操作审计'], ['/admin/stats', '服务与用量'],
  ] },
}
