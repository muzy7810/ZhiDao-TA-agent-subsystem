<template>
  <section v-loading="loading">
    <router-link :to="homeFor(auth.user?.role)">← 返回{{ auth.user?.role === 'ta' ? '所带组' : '全局进度' }}</router-link>
    <h2>{{ data?.team_no }} · {{ data?.name || '教学过程资料' }}</h2><p class="intro">查看任务书、规划与评估依据。任务和项目基线由学生组维护。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" /><el-button v-if="error" @click="load">重新加载</el-button>
    <el-tabs v-if="data" v-model="tab">
      <el-tab-pane label="进度快照" name="progress">
        <el-empty v-if="!data.history.length" description="尚无进度快照，请在跟进时引导该组上传源码并评估" />
        <template v-else>
          <el-select v-model="selected" aria-label="选择快照" style="width:min(100%,440px)"><el-option v-for="s in data.history" :key="s.id" :value="s.id" :label="`${time(s.snapshot_at)} · ${s.progress_pct}% · ${s.stage}`" /></el-select>
          <el-card v-if="snapshot" shadow="never" class="block"><h3>{{ snapshot.stage }} · 估计完成度 {{ snapshot.progress_pct }}%</h3><p class="reason">{{ snapshot.detail }}</p><el-alert v-if="snapshot.metrics.warning" :title="snapshot.metrics.warning" type="warning" :closable="false" /><p v-if="snapshot.metrics.schedule?.configured">工期参考：{{ snapshot.metrics.schedule.start_date }} 至 {{ snapshot.metrics.schedule.end_date }} · {{ snapshot.metrics.schedule.status }} · 计划应达 {{ snapshot.metrics.schedule.expected_pct }}%</p><p class="intro">静态文件和任务状态只能支持估计，不能证明功能或测试已经通过。</p>
            <el-table :data="snapshot.metrics.rule?.checks || []"><el-table-column prop="label" label="检查项" width="150" /><el-table-column label="结构得分" width="110"><template #default="{row}">{{ row.points }}/{{ row.maximum }}</template></el-table-column><el-table-column label="证据路径" min-width="220"><template #default="{row}"><div v-for="p in row.paths" :key="p"><code>{{ p }}</code></div><span v-if="!row.paths.length">未发现</span></template></el-table-column></el-table>
            <h3 v-if="snapshot.metrics.next_steps?.length">跟进建议</h3><ul><li v-for="(s,i) in snapshot.metrics.next_steps || []" :key="i"><strong>{{ s.action }}</strong><p>{{ s.basis }}；验收：{{ s.acceptance }}</p></li></ul>
          </el-card>
        </template>
      </el-tab-pane>
      <el-tab-pane label="研究规划" name="plan"><el-empty v-if="!data.plan" description="尚未建立研究规划" /><template v-else><p>当前规划 v{{ data.plan.version }}</p><el-table :data="data.plan.tasks"><el-table-column prop="milestone" label="里程碑" min-width="140" /><el-table-column prop="title" label="任务" min-width="200" /><el-table-column prop="role_tag" label="建议角色" width="100" /><el-table-column label="状态" width="100"><template #default="{row}">{{ status[row.status] || row.status }}</template></el-table-column><el-table-column prop="due_date" label="截止日期" width="120" /></el-table></template></el-tab-pane>
      <el-tab-pane label="任务书版本" name="books"><el-empty v-if="!data.taskbooks.length" description="该组尚未提交任务书" /><el-card v-for="b in data.taskbooks" :key="b.id" shadow="never" class="block"><template #header>v{{ b.version }} · {{ b.title }}</template><div class="book" v-html="md.render(b.content)" /></el-card></el-tab-pane>
    </el-tabs>
  </section>
</template>
<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import MarkdownIt from 'markdown-it'
import { http, detail } from '../api'
import { homeFor } from '../roleAccess'
import { useAuthStore } from '../stores/auth'
const route = useRoute(), auth = useAuthStore(), md = new MarkdownIt({html:false,breaks:true})
const data = ref(null), loading = ref(false), error = ref(''), tab = ref('progress'), selected = ref(null)
const snapshot = computed(() => data.value?.history.find(s => s.id === selected.value))
const status = {todo:'待开始',doing:'进行中',done:'已完成',blocked:'受阻'}
const time = value => new Date(value).toLocaleString('zh-CN')
async function load(){ loading.value = true; error.value = ''; try{data.value = (await http.get('/dashboard/teams/'+route.params.teamId)).data; selected.value = data.value.history[0]?.id} catch(e){data.value=null;error.value=detail(e,'教学资料加载失败')} finally{loading.value=false} }
onMounted(load)
</script>
<style scoped>h2{margin:24px 0 12px}.intro{font-size:14px;color:#526176;line-height:1.8}.block{margin-top:20px}.reason{white-space:pre-wrap;line-height:1.9}.book{line-height:1.9;overflow-wrap:anywhere}.book :deep(pre){white-space:pre-wrap}code{overflow-wrap:anywhere}li{margin:16px 0;font-size:14px}li p{color:#526176;line-height:1.8}</style>
