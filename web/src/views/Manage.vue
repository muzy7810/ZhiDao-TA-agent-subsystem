<template>
  <div>
      <!-- 导入区（仅教师/助教） -->
      <el-card class="card" shadow="never">
        <template #header>Excel 批量建组</template>
        <div class="import-row">
          <el-button @click="downloadTemplate">下载导入模板</el-button>
          <el-upload
            :auto-upload="false"
            :limit="1"
            accept=".xlsx"
            :on-change="onFileChange"
            :on-remove="() => (file = null)"
            class="upload"
          >
            <el-button>选择 .xlsx 文件</el-button>
          </el-upload>
          <el-button type="primary" :loading="importing" :disabled="!file" @click="doImport">
            开始导入
          </el-button>
        </div>
        <div class="tips">每行一个成员；每组恰好一个「是否组长=是」；助教工号须为系统已有账号；初始密码 Zd@+学号后6位。</div>

        <template v-if="result">
          <el-alert
            :type="result.failed ? 'warning' : 'success'"
            :closable="false"
            class="result-alert"
            :title="`导入完成：共 ${result.total} 组，新建 ${result.created}，更新 ${result.updated}，失败 ${result.failed}`"
          />
          <el-alert
            v-for="(w, i) in result.warnings"
            :key="`w${i}`"
            type="info"
            :closable="false"
            class="result-alert"
            :title="w"
          />
          <el-table v-if="result.errors.length" :data="result.errors" size="small" class="err-table">
            <el-table-column prop="team_no" label="组号" width="100" />
            <el-table-column prop="row" label="行号" width="80" />
            <el-table-column prop="reason" label="失败原因" />
          </el-table>
        </template>
      </el-card>

      <!-- 组列表 -->
      <el-card class="card" shadow="never">
        <template #header>课题组列表（{{ teams.length }}）</template>
        <el-table :data="teams" v-loading="loading">
          <el-table-column prop="team_no" label="组号" width="90" />
          <el-table-column prop="name" label="课题名称" min-width="180" />
          <el-table-column label="成员" min-width="260">
            <template #default="{ row }">
              <span v-for="(m, i) in row.members" :key="m.username" class="member">
                <el-tag v-if="m.is_leader" size="small" type="warning">组长</el-tag>
                {{ m.real_name || m.username }}
                <span class="username">{{ m.username }}</span><span v-if="i < row.members.length - 1">、</span>
              </span>
            </template>
          </el-table-column>
          <el-table-column prop="ta_name" label="指导助教" width="120" />
          <el-table-column v-if="canViewTaskbooks" label="操作" width="100" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="openTaskBooks(row)">任务书</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-card>

      <!-- 任务书只读查看（教师/管理员） -->
      <el-dialog v-model="tbDlgVisible" :title="`任务书 · ${tbTeam?.team_no || ''} ${tbTeam?.name || ''}`" width="640px">
        <div v-loading="tbLoading">
          <el-alert
            v-if="!tbItems.length && !tbLoading"
            type="info"
            :closable="false"
            title="该组尚未录入任务书（组长在「我的课题组」页录入）"
          />
          <el-timeline v-else style="padding-left: 4px">
            <el-timeline-item
              v-for="tb in tbItems"
              :key="tb.id"
              :timestamp="`v${tb.version} · ${fmtTime(tb.created_at)}`"
              :type="tb.version === tbItems[0].version ? 'primary' : ''"
            >
              <div class="tb-row">
                <span class="tb-row-title">{{ tb.title }}</span>
                <el-button link type="primary" size="small" @click="viewTaskBook(tb)">查看全文</el-button>
              </div>
            </el-timeline-item>
          </el-timeline>
        </div>
      </el-dialog>

      <el-dialog v-model="tbViewVisible" :title="viewTb ? `v${viewTb.version} · ${viewTb.title}` : ''" width="720px" append-to-body>
        <div class="tb-content" v-html="render(viewTb?.content || '')"></div>
      </el-dialog>
  </div>
</template>

<script setup>
import { ElMessage } from 'element-plus'
import MarkdownIt from 'markdown-it'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, detail } from '../api'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const teams = ref([])
const loading = ref(false)
const importing = ref(false)
const file = ref(null)
const result = ref(null)

const canImport = computed(() => ['teacher', 'ta', 'admin'].includes(auth.user?.role))
const canViewTaskbooks = computed(() => ['teacher', 'admin'].includes(auth.user?.role))

const tbDlgVisible = ref(false)
const tbViewVisible = ref(false)
const tbLoading = ref(false)
const tbTeam = ref(null)
const tbItems = ref([])
const viewTb = ref(null)

const md = new MarkdownIt({ html: false, linkify: true, breaks: true })
const render = (text) => md.render(text || '')
const fmtTime = (iso) => (iso ? new Date(iso).toLocaleString('zh-CN') : '')

async function openTaskBooks(team) {
  tbTeam.value = team
  tbItems.value = []
  tbDlgVisible.value = true
  tbLoading.value = true
  try {
    const { data } = await api.listTeamTaskBooks(team.id)
    tbItems.value = data.items
  } catch (e) {
    ElMessage.error(detail(e, '任务书加载失败'))
  } finally {
    tbLoading.value = false
  }
}

function viewTaskBook(tb) {
  viewTb.value = tb
  tbViewVisible.value = true
}

async function loadTeams() {
  loading.value = true
  try {
    const { data } = await api.listTeams()
    teams.value = data
  } catch (e) {
    ElMessage.error(detail(e, '组列表加载失败'))
  } finally {
    loading.value = false
  }
}

async function downloadTemplate() {
  try {
    const resp = await api.downloadTeamTemplate()
    const url = URL.createObjectURL(resp.data)
    const a = document.createElement('a')
    a.href = url
    a.download = 'team_import_template.xlsx'
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    ElMessage.error(detail(e, '模板下载失败'))
  }
}

function onFileChange(f) {
  file.value = f.raw || null
}

async function doImport() {
  if (!file.value || importing.value) return
  importing.value = true
  result.value = null
  try {
    const fd = new FormData()
    fd.append('file', file.value)
    const { data } = await api.importTeams(fd)
    result.value = data
    ElMessage.success(`导入完成：新建 ${data.created}，更新 ${data.updated}，失败 ${data.failed}`)
    loadTeams()
  } catch (e) {
    ElMessage.error(detail(e, '导入失败'))
  } finally {
    importing.value = false
  }
}

function onLogout() {
  auth.logout()
  router.push('/login')
}

onMounted(loadTeams)
</script>

<style scoped>
.manage-page { min-height: 100vh; background: #f5f7fa; }
.page-header {
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.brand { font-weight: 700; }
.role-tag {
  margin-left: 8px;
  font-size: 12px;
  color: #409eff;
  background: #ecf5ff;
  border-radius: 4px;
  padding: 2px 8px;
}
.who { font-size: 13px; color: #606266; margin-right: 10px; }
.card { margin-bottom: 16px; }
.import-row { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
.upload { display: inline-block; }
.tips { font-size: 12px; color: #909399; margin-top: 8px; }
.result-alert { margin-top: 12px; }
.err-table { margin-top: 12px; }
.member { margin-right: 4px; }
.username { color: #909399; font-size: 12px; }
.tb-row { display: flex; align-items: center; gap: 10px; }
.tb-row-title { font-weight: 600; }
.tb-content { max-height: 60vh; overflow-y: auto; line-height: 1.7; }
</style>
