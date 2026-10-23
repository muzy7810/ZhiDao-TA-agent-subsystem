<template>
  <section v-loading="loading">
    <div class="heading"><div><h2>{{ isTa ? '所带组跟进' : '全局进度' }}</h2><p>{{ isTa ? '优先查看需要关注的课题组，再结合任务书和快照安排指导。' : '查看全班项目态势，识别需要集中指导的课题组。' }}</p></div><el-button @click="load">刷新</el-button></div>
    <div class="overview"><article><span>{{ isTa ? '所带课题组' : '全班课题组' }}</span><strong>{{ teams.length }}</strong></article><article><span>需要关注</span><strong>{{ teams.filter(t=>['red','yellow'].includes(t.health)).length }}</strong></article><article><span>尚未采集</span><strong>{{ teams.filter(t=>t.health==='none').length }}</strong></article></div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-if="isTa" class="ta-work"><router-link to="/admin/faq-admin">FAQ 候选待审 {{ stats.candidate_pending ?? '—' }} 条 →</router-link><router-link to="/admin/personas">维护人设与试问 →</router-link></div>
    <p class="guide">颜色仅按最新估计值划分：绿色 ≥60%，黄色 20%–不足60%，红色 &lt;20%；灰色表示无快照。请结合工期、任务与实际成果判断。</p>
    <div class="filters"><el-input v-model="keyword" aria-label="查找课题组" placeholder="查找组号 / 课题名称" clearable /><el-select v-model="filter" placeholder="全部进度状态" aria-label="筛选进度状态"><el-option label="全部状态" value=""/><el-option label="需要关注" value="attention"/><el-option label="尚未采集" value="none"/></el-select></div>
    <el-empty v-if="!loading && !visibleTeams.length" :description="teams.length ? '没有符合条件的课题组' : isTa ? '暂无所带课题组，请联系教师安排' : '暂无课题组，请在教学编组中导入名单'" />
    <div class="team-grid"><el-card v-for="t in visibleTeams" :key="t.id" shadow="never"><div class="tc-head"><span>{{ t.team_no }}</span><el-tag :type="healthType(t.health)">{{ healthLabel(t.health) }}</el-tag></div><h3>{{ t.name }}</h3><el-progress v-if="t.progress_pct != null" :percentage="t.progress_pct" :color="healthColor(t.health)"/><p>阶段：{{ t.stage || '未采集' }} · 成员 {{ t.member_count }} 人</p><p>指导助教：{{ t.ta_name || '未指定' }}</p><p>{{ t.snapshot_at ? '最新快照：'+fmtTime(t.snapshot_at) : '尚未生成快照' }}</p><router-link :to="'/admin/teams/'+t.id">查看任务书、规划与进度依据 →</router-link></el-card></div>
  </section>
</template>
<script setup>
import { computed, onMounted, ref } from 'vue'
import { dashboardTeams,faqStats } from '../api/faq'
import { detail } from '../api'
import { useAuthStore } from '../stores/auth'
const auth=useAuthStore(),teams=ref([]),stats=ref({}),loading=ref(false),error=ref(''),keyword=ref(''),filter=ref('')
const isTa=computed(()=>auth.user?.role==='ta')
const visibleTeams=computed(()=>teams.value.filter(t=>(t.team_no+' '+t.name).toLowerCase().includes(keyword.value.toLowerCase()) && (!filter.value || (filter.value==='attention' ? ['red','yellow'].includes(t.health) : t.health===filter.value))))
const healthType=h=>({green:'success',yellow:'warning',red:'danger',none:'info'})[h] || 'info'
const healthLabel=h=>({green:'估计较高',yellow:'需要关注',red:'估计较低',none:'未采集'})[h] || h
const healthColor=h=>({green:'#16a34a',yellow:'#d97706',red:'#dc2626',none:'#94a3b8'})[h]
const fmtTime=iso=>new Date(iso).toLocaleString('zh-CN')
async function load(){loading.value=true;error.value='';try{teams.value=(await dashboardTeams()).data;if(isTa.value)stats.value=(await faqStats()).data}catch(e){error.value=detail(e,'课题组进度加载失败')}finally{loading.value=false}}
onMounted(load)
</script>
<style scoped>
h2{margin:0 0 12px;font-size:24px}.heading{display:flex;align-items:center;justify-content:space-between;gap:16px}.heading p,.guide{font-size:14px;color:#526176;line-height:1.8}.overview{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin:24px 0}.overview article{background:#fff;border:1px solid #e5e9ef;border-radius:10px;padding:24px}.overview span{display:block;font-size:13px;color:#526176}.overview strong{font-size:32px;display:block;margin-top:12px}.ta-work{display:flex;gap:24px;flex-wrap:wrap;padding:20px;background:#eaf2ff;border-radius:8px;margin:24px 0}.ta-work a,a{color:#125cbd;text-decoration:none;font-size:14px}a:hover{text-decoration:underline}.filters{display:flex;gap:12px;margin:24px 0}.filters .el-input{max-width:360px}.team-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,290px),1fr));gap:20px}.tc-head{display:flex;justify-content:space-between;align-items:center;font-size:13px;font-weight:600}h3{font-size:16px;line-height:1.7}.team-grid p{font-size:12px;line-height:1.8;color:#526176}.team-grid a{display:inline-block;margin-top:12px}.guide{font-size:12px}a:focus-visible{outline:3px solid #1677ff;outline-offset:4px}@media(max-width:600px){.overview{gap:8px}.overview article{padding:16px 12px}.overview strong{font-size:26px}.filters{flex-wrap:wrap}}
</style>
