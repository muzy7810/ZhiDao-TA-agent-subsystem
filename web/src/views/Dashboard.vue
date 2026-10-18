<template>
  <div v-loading="loading">
    <h3 class="page-title">{{ isTa ? '所带组跟进' : '全局进度看板' }}</h3>
    <p class="health-guide" role="note">
      颜色按最新快照的估算进度划分：绿色 ≥60%，黄色 20%–不足60%，红色 &lt;20%，灰色表示未采集。
      估算进度仅作跟进参考，请结合任务书和里程碑判断。
    </p>
    <el-alert
      v-if="!teams.length && !loading"
      type="info"
      :closable="false"
      title="暂无课题组：可在「组管理」页通过 Excel 批量导入"
    />
    <el-row v-if="loading && !teams.length" :gutter="14">
      <el-col v-for="n in 4" :key="n" :xs="24" :sm="12" :md="8" :lg="6" style="margin-bottom: 14px">
        <el-card shadow="hover" class="team-card">
          <el-skeleton :rows="4" animated />
        </el-card>
      </el-col>
    </el-row>
    <el-row v-else :gutter="14">
      <el-col v-for="t in teams" :key="t.id" :xs="24" :sm="12" :md="8" :lg="6" style="margin-bottom: 14px">
        <el-card shadow="hover" class="team-card">
          <div class="tc-head">
            <el-tag :type="healthType(t.health)" effect="dark" size="small">{{ healthLabel(t.health) }}</el-tag>
            <span class="tc-no">{{ t.team_no }}</span>
          </div>
          <div class="tc-name">{{ t.name }}</div>
          <el-progress
            :percentage="t.progress_pct ?? 0"
            :stroke-width="10"
            :color="healthColor(t.health)"
            style="margin-top: 8px"
          />
          <div class="tc-meta">
            <div>阶段：<b>{{ t.stage || '未采集' }}</b></div>
            <div>成员：{{ t.member_count }} 人</div>
            <div>助教：{{ t.ta_name || '未指定' }}</div>
            <div v-if="t.snapshot_at">快照：{{ fmtTime(t.snapshot_at) }}</div>
            <div v-else class="muted">未绑定仓库或未刷新</div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" style="margin-top: 6px">
      <template #header>
        {{ isTa ? 'FAQ 跟进' : 'FAQ 热点（共性问题 TOP10）' }}
      </template>
      <template v-if="isTa">
        <el-skeleton v-if="statsLoading" :rows="2" animated />
        <template v-else>
          <el-row :gutter="20">
            <el-col :span="10">
              <div class="ta-stat">
                <div class="ta-stat-num">{{ stats.candidate_pending ?? 0 }}</div>
                <div class="ta-stat-label">候选待审</div>
              </div>
            </el-col>
            <el-col :span="10">
              <div class="ta-stat">
                <div class="ta-stat-num">{{ stats.today_confirmed ?? 0 }}</div>
                <div class="ta-stat-label">今日入库</div>
              </div>
            </el-col>
          </el-row>
          <div class="ta-hint">
            FAQ 为全局共性沉淀（{{ stats.team_count ?? 0 }} 个所带组共用），可前往
            <router-link to="/admin/faq-admin">FAQ 管理</router-link>
            审核候选入库
          </div>
        </template>
      </template>
      <el-row v-else :gutter="20">
        <el-col :span="14">
          <el-table :data="stats.top" size="small" v-loading="statsLoading">
            <el-table-column type="index" label="#" width="44" />
            <el-table-column prop="question" label="标准问法" min-width="220" show-overflow-tooltip />
            <el-table-column prop="frequency" label="频次" width="70" />
            <el-table-column label="标签" min-width="120">
              <template #default="{ row }">
                <el-tag v-for="tg in row.tags" :key="tg" size="small" effect="plain" style="margin-right: 4px">{{ tg }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-col>
        <el-col :span="10">
          <div class="tag-cloud">
            <el-tag
              v-for="t in stats.tags"
              :key="t.tag"
              :size="t.count >= 3 ? 'large' : 'default'"
              effect="plain"
              class="cloud-tag"
            >
              {{ t.tag }} × {{ t.count }}
            </el-tag>
            <span v-if="!stats.tags.length" class="muted">暂无标签</span>
          </div>
        </el-col>
      </el-row>
    </el-card>
  </div>
</template>

<script setup>
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { dashboardTeams, faqStats } from '../api/faq'
import { detail } from '../api'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const loading = ref(false)
const statsLoading = ref(false)
const teams = ref([])
const stats = ref({ top: [], tags: [], candidate_pending: 0, today_confirmed: 0, team_count: 0 })

const isTa = computed(() => auth.user?.role === 'ta')

const healthType = (h) => ({ green: 'success', yellow: 'warning', red: 'danger', none: 'info' })[h] || 'info'
const healthLabel = (h) => ({ green: '良好', yellow: '关注', red: '滞后', none: '未采集' })[h] || h
const healthColor = (h) => ({ green: '#67c23a', yellow: '#e6a23c', red: '#f56c6c', none: '#c0c4cc' })[h] || '#c0c4cc'
const fmtTime = (iso) => (iso ? new Date(iso).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '')

onMounted(async () => {
  loading.value = true
  try {
    const { data } = await dashboardTeams()
    teams.value = data
  } catch (e) {
    ElMessage.error(detail(e, '看板加载失败'))
  } finally {
    loading.value = false
  }
  statsLoading.value = true
  try {
    const { data } = await faqStats()
    // 助教响应没有热点数组；退出时角色先清空，视图切换仍需安全的空数组。
    stats.value = { top: [], tags: [], ...data }
  } catch (e) {
    ElMessage.error(detail(e, 'FAQ 统计加载失败'))
  } finally {
    statsLoading.value = false
  }
})
</script>

<style scoped>
.page-title { margin: 4px 0 14px; }
.health-guide { margin: 0 0 14px; color: #606266; font-size: 13px; line-height: 1.7; }
.team-card { height: 100%; }
.tc-head { display: flex; justify-content: space-between; align-items: center; }
.tc-no { font-weight: 700; }
.tc-name { font-size: 14px; margin-top: 6px; min-height: 20px; color: #303133; }
.tc-meta { font-size: 12px; color: #909399; margin-top: 8px; line-height: 1.9; }
.muted { color: #c0c4cc; }
.tag-cloud { display: flex; flex-wrap: wrap; gap: 8px; align-content: flex-start; }
.cloud-tag { cursor: default; }
.ta-stat { text-align: center; padding: 10px 0; }
.ta-stat-num { font-size: 34px; font-weight: 700; color: #303133; }
.ta-stat-label { font-size: 13px; color: #909399; margin-top: 4px; }
.ta-hint { font-size: 12px; color: #909399; margin-top: 10px; }
.ta-hint a { color: #409eff; text-decoration: none; }
</style>
