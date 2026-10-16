<template>
  <el-container class="progress-page">
    <el-header class="page-header">
      <div>
        <span class="brand">智导 · 本组进度</span>
      </div>
      <div>
        <router-link to="/chat" class="back-link">← 返回会话</router-link>
        <router-link to="/team" class="back-link">我的课题组 →</router-link>
        <el-button type="primary" size="small" :loading="refreshing" @click="onRefresh">
          手动刷新
        </el-button>
        <span class="who">{{ auth.user?.real_name }}</span>
        <el-button link type="danger" @click="onLogout">退出</el-button>
      </div>
    </el-header>

    <el-main v-loading="loading">
      <el-card class="card" shadow="never">
        <template #header>Git 仓库（组内共享，一次绑定全组生效）</template>
        <div class="repo-row">
          <el-input v-model="repoUrl" placeholder="https://github.com/xxx/yyy.git（当前仅支持公开仓库）" />
          <el-button type="primary" :loading="binding" :disabled="!repoUrl.trim()" @click="bindRepo">
            {{ data?.repo_url ? '更新绑定' : '绑定仓库' }}
          </el-button>
        </div>
      </el-card>

      <el-card v-if="loading && !current" class="card" shadow="never">
        <el-skeleton :rows="5" animated />
      </el-card>

      <template v-if="current">
        <el-card class="card" shadow="never">
          <template #header>
            当前状态
            <span class="header-hint">快照时间：{{ fmtTime(current.snapshot_at) }} · {{ current.detail }}</span>
          </template>
          <div class="status-row">
            <div class="stage-box">
              <div class="stat-label">当前阶段</div>
              <el-tag size="large" type="primary">{{ current.stage }}</el-tag>
            </div>
            <div class="progress-box">
              <div class="stat-label">进度百分比</div>
              <el-progress
                type="dashboard"
                :percentage="Number(current.progress_pct) || 0"
                :color="progressColor"
                :width="130"
              />
            </div>
          </div>
          <div class="metrics">
            <div class="metric">
              <div class="stat-label">近 7 天 commit</div>
              <div class="stat-value">{{ current.metrics.commits_7d ?? '-' }}</div>
            </div>
            <div class="metric">
              <div class="stat-label">代码净增（行）</div>
              <div class="stat-value">{{ current.metrics.net_loc_7d ?? '-' }}</div>
            </div>
            <div class="metric">
              <div class="stat-label">新增 / 删除</div>
              <div class="stat-value">
                {{ current.metrics.loc_add_7d ?? '-' }} / {{ current.metrics.loc_del_7d ?? '-' }}
              </div>
            </div>
            <div class="metric">
              <div class="stat-label">任务完成率</div>
              <div class="stat-value">
                {{ current.metrics.task_progress != null ? Math.round(current.metrics.task_progress * 100) + '%' : '暂无规划' }}
              </div>
            </div>
          </div>
        </el-card>

        <el-card class="card" shadow="never">
          <template #header>历史快照（{{ history.length }}）</template>
          <el-table :data="history" size="small">
            <el-table-column label="时间" width="170">
              <template #default="{ row }">{{ fmtTime(row.snapshot_at) }}</template>
            </el-table-column>
            <el-table-column prop="stage" label="阶段" width="100" />
            <el-table-column label="进度" width="200">
              <template #default="{ row }">
                <el-progress :percentage="Number(row.progress_pct) || 0" :stroke-width="10" />
              </template>
            </el-table-column>
            <el-table-column label="近 7 天 commit" width="140">
              <template #default="{ row }">{{ row.metrics.commits_7d ?? '-' }}</template>
            </el-table-column>
            <el-table-column label="净增行" width="100">
              <template #default="{ row }">{{ row.metrics.net_loc_7d ?? '-' }}</template>
            </el-table-column>
            <el-table-column prop="detail" label="判定依据" min-width="240" show-overflow-tooltip />
          </el-table>
        </el-card>
      </template>
      <el-empty v-else-if="!loading" description="还没有进度快照：绑定仓库后点「手动刷新」生成第一份快照" />
    </el-main>
  </el-container>
</template>

<script setup>
import { ElMessage } from 'element-plus'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api as baseApi, detail } from '../api'
import { bindRepo as bindRepoApi, getProgress, refreshProgress } from '../api/progress'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const loading = ref(false)
const refreshing = ref(false)
const binding = ref(false)
const data = ref(null)
const current = ref(null)
const history = ref([])
const repoUrl = ref('')
const teamId = ref(null)

const progressColor = [
  { color: '#f56c6c', percentage: 30 },
  { color: '#e6a23c', percentage: 60 },
  { color: '#67c23a', percentage: 100 },
]
const fmtTime = (iso) => (iso ? new Date(iso).toLocaleString('zh-CN') : '')

async function load() {
  loading.value = true
  try {
    const teamResp = await baseApi.getMyTeam()
    const t = teamResp.data.teams[0]
    if (!t) {
      ElMessage.warning('尚未归属任何课题组')
      return
    }
    teamId.value = t.id
    const { data: d } = await getProgress(t.id)
    data.value = d
    current.value = d.current
    history.value = d.history
    repoUrl.value = d.repo_url || ''
  } catch (e) {
    ElMessage.error(detail(e, '进度数据加载失败'))
  } finally {
    loading.value = false
  }
}

async function bindRepo() {
  binding.value = true
  try {
    await bindRepoApi(teamId.value, repoUrl.value.trim())
    ElMessage.success('仓库已绑定')
    await load()
  } catch (e) {
    ElMessage.error(detail(e, '绑定失败'))
  } finally {
    binding.value = false
  }
}

async function onRefresh() {
  if (!data.value?.repo_url) {
    ElMessage.warning('请先绑定 Git 仓库')
    return
  }
  refreshing.value = true
  try {
    const { data: snap } = await refreshProgress(teamId.value)
    ElMessage.success(`快照已生成：${snap.stage} ${snap.progress_pct}%`)
    await load()
  } catch (e) {
    ElMessage.error(detail(e, '刷新失败'))
  } finally {
    refreshing.value = false
  }
}

function onLogout() {
  auth.logout()
  router.push('/login')
}

onMounted(load)
</script>

<style scoped>
.progress-page { min-height: 100vh; background: #f5f7fa; }
.page-header {
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.brand { font-weight: 700; }
.back-link { font-size: 13px; margin-right: 12px; color: #409eff; text-decoration: none; }
.who { font-size: 13px; color: #606266; margin: 0 10px; }
.card { margin-bottom: 16px; }
.repo-row { display: flex; gap: 10px; }
.header-hint { font-size: 12px; color: #909399; margin-left: 8px; font-weight: 400; }
.status-row { display: flex; align-items: center; gap: 60px; justify-content: space-around; }
.stage-box { text-align: center; }
.progress-box { text-align: center; }
.stat-label { font-size: 13px; color: #909399; margin-bottom: 8px; }
.stat-value { font-size: 26px; font-weight: 700; color: #303133; }
.metrics { display: flex; justify-content: space-around; margin-top: 18px; border-top: 1px solid #ebeef5; padding-top: 16px; }
.metric { text-align: center; }
</style>
