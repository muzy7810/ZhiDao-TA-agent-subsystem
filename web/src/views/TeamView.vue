<template>
  <el-container class="team-page">
    <el-header class="page-header">
      <div>
        <span class="brand">智导 · 我的课题组</span>
        <span class="role-tag">{{ auth.roleLabel }}</span>
      </div>
      <div>
        <router-link to="/chat" class="back-link">← 返回会话</router-link>
        <router-link to="/plan" class="back-link">研究规划 →</router-link>
        <span class="who">{{ auth.user?.real_name }}</span>
        <el-button link type="danger" @click="onLogout">退出</el-button>
      </div>
    </el-header>

    <el-main v-loading="loading">
      <ProjectSetup v-if="myTeam" :team-id="myTeam.id" :is-leader="isLeader" :name="myTeam.name" @saved="reloadTaskBooks" />
      <el-card class="card" shadow="never">
        <template #header>组信息</template>
        <template v-if="myTeam">
          <div class="team-line">
            <el-tag type="primary">{{ myTeam.team_no }}</el-tag>
            <span class="team-title">{{ myTeam.name }}</span>
            <span class="ta-name" v-if="myTeam.ta_name">指导助教：{{ myTeam.ta_name }}</span>
          </div>
          <div class="skill-edit">
            <span class="label">我的技能标签：</span>
            <el-select
              v-model="myTags"
              multiple
              filterable
              allow-create
              default-first-option
              placeholder="选择或输入标签（最多 10 个）"
              style="width: 420px"
              :multiple-limit="10"
            >
              <el-option v-for="opt in PRESET_TAGS" :key="opt" :label="opt" :value="opt" />
            </el-select>
            <el-button type="primary" :loading="savingTags" @click="saveTags">保存</el-button>
          </div>
        </template>
        <el-empty v-else description="尚未归属任何课题组" :image-size="60" />
      </el-card>

      <el-card class="card" shadow="never">
        <template #header>成员（{{ members.length }}）</template>
        <el-table :data="members" size="small">
          <el-table-column label="姓名" width="140">
            <template #default="{ row }">
              {{ row.real_name || row.username }}
              <el-tag v-if="row.is_leader" size="small" type="warning">组长</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="username" label="学号" width="140" />
          <el-table-column label="技能标签">
            <template #default="{ row }">
              <el-tag
                v-for="t in row.skill_tags"
                :key="t"
                size="small"
                effect="plain"
                class="tag-chip"
              >
                {{ t }}
              </el-tag>
              <span v-if="!row.skill_tags?.length" class="no-tags">未填写</span>
            </template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card class="card" shadow="never">
        <template #header>
          课题任务书
          <span class="header-hint">组长录入；全组可回看历史版本</span>
        </template>
        <div v-if="taskBooks.length" class="tb-content" v-html="render(taskBooks[0].content)"></div>
        <p v-if="taskBooks.length">当前版本 v{{ taskBooks[0].version }} · {{ taskBooks[0].title }}</p>
        <el-button v-if="isLeader && !editingTb" type="primary" @click="beginEdit">
          {{ taskBooks.length ? '修改 / 提交新版本' : '录入任务书' }}
        </el-button>
        <template v-if="isLeader && editingTb">
          <p>粘贴正文或导入 PDF / DOCX / Markdown / TXT，预览校正后确认保存。最大 10 MB、20000 字符；扫描件需先识别文字，原文件不保留。</p>
          <input type="file" accept=".pdf,.docx,.md,.txt" aria-label="导入任务书文件" :disabled="importing" @change="importFile" />
          <p v-if="importing">正在解析文件…</p>
          <el-input v-model="tbTitle" placeholder="课题名称" style="margin-bottom: 8px" />
          <el-input
            v-model="tbContent"
            type="textarea"
            :rows="8"
            placeholder="粘贴任务书正文（支持 Markdown）…"
          />
          <div class="tb-actions">
            <el-button type="primary" :loading="savingTb" :disabled="!tbTitle.trim() || !tbContent.trim()" @click="saveTaskBook">
              {{ taskBooks.length ? '提交新版本' : '录入任务书' }}
            </el-button>
            <span class="header-hint">提交将产生 v{{ (taskBooks[0]?.version || 0) + 1 }}，旧版本保留可回看</span>
            <el-button @click="editingTb=false">取消编辑</el-button>
            <el-button @click="previewImport">预览正文</el-button>
          </div>
        </template>
        <el-empty v-if="!taskBooks.length" description="暂无任务书" :image-size="50" />
        <el-timeline v-else style="margin-top: 12px">
          <el-timeline-item
            v-for="tb in taskBooks"
            :key="tb.id"
            :timestamp="`v${tb.version} · ${fmtTime(tb.created_at)}`"
            :type="tb.version === taskBooks[0].version ? 'primary' : ''"
          >
            <div class="tb-item">
              <span class="tb-title">{{ tb.title }}</span>
              <el-button link type="primary" size="small" @click="openTaskBook(tb)">查看全文</el-button>
            </div>
          </el-timeline-item>
        </el-timeline>
      </el-card>
    </el-main>

    <el-dialog v-model="tbDlgVisible" :title="viewTb ? `v${viewTb.version} · ${viewTb.title}` : ''" width="720px">
      <div class="tb-content" v-html="render(viewTb?.content || '')"></div>
    </el-dialog>
  </el-container>
</template>

<script setup>
import { ElMessage } from 'element-plus'
import MarkdownIt from 'markdown-it'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, detail } from '../api'
import { workflows } from '../api/workflows'
import { useAuthStore } from '../stores/auth'
import ProjectSetup from '../components/ProjectSetup.vue'

const auth = useAuthStore()
const router = useRouter()

const PRESET_TAGS = ['前端', '后端', '算法', '测试', 'UI', '产品', '项目管理', '部署']

const loading = ref(false)
const myTeam = ref(null)
const members = ref([])
const isLeader = ref(false)
const myTags = ref([])
const savingTags = ref(false)
const tbTitle = ref('')
const tbContent = ref('')
const savingTb = ref(false)
const taskBooks = ref([])
const viewTb = ref(null)
const tbDlgVisible = ref(false)
const editingTb = ref(false)
const importing = ref(false)

function beginEdit() {
  tbTitle.value = taskBooks.value[0]?.title || ''
  tbContent.value = taskBooks.value[0]?.content || ''
  editingTb.value = true
}
function previewImport() {
  viewTb.value = { version: '草稿', title: tbTitle.value, content: tbContent.value }
  tbDlgVisible.value = true
}
async function importFile(event) {
  const file = event.target.files?.[0]
  if (!file) return
  importing.value = true
  try {
    const { data } = await workflows.importDocument(file)
    tbTitle.value = data.title
    tbContent.value = data.content
    ElMessage.success('正文已提取，请校正并确认保存')
    previewImport()
  } catch (e) { ElMessage.error(detail(e, '导入失败，原有草稿已保留')) }
  finally { importing.value = false; event.target.value = '' }
}

const md = new MarkdownIt({ html: false, linkify: true, breaks: true })
const render = (text) => md.render(text || '')
const fmtTime = (iso) => (iso ? new Date(iso).toLocaleString('zh-CN') : '')

const membersOfTeam = computed(() => members.value)

onMounted(async () => {
  loading.value = true
  try {
    const { data } = await api.getMyTeam()
    const t = data.teams[0]
    if (t) {
      myTeam.value = t
      members.value = t.members
      isLeader.value = t.is_leader
      const me = t.members.find((m) => m.username === auth.user?.username)
      myTags.value = me?.skill_tags || []
    }
    const tbResp = await api.listTaskBooks()
    taskBooks.value = tbResp.data.items
    editingTb.value = false
    isLeader.value = isLeader.value || tbResp.data.is_leader
  } catch (e) {
    ElMessage.error(detail(e, '数据加载失败'))
  } finally {
    loading.value = false
  }
})

async function saveTags() {
  savingTags.value = true
  try {
    await api.updateMySkills(myTags.value)
    ElMessage.success('技能标签已保存')
    const me = members.value.find((m) => m.username === auth.user?.username)
    if (me) me.skill_tags = [...myTags.value]
  } catch (e) {
    ElMessage.error(detail(e, '保存失败'))
  } finally {
    savingTags.value = false
  }
}

async function reloadTaskBooks() {
  try { taskBooks.value = (await api.listTaskBooks()).data.items }
  catch(e) { ElMessage.error(detail(e, '项目书列表刷新失败')) }
}

async function saveTaskBook() {
  savingTb.value = true
  try {
    await api.createTaskBook({ title: tbTitle.value.trim(), content: tbContent.value })
    ElMessage.success('任务书已录入')
    editingTb.value = false
    tbTitle.value = ''
    tbContent.value = ''
    const tbResp = await api.listTaskBooks()
    taskBooks.value = tbResp.data.items
  } catch (e) {
    ElMessage.error(detail(e, '录入失败'))
  } finally {
    savingTb.value = false
  }
}

function openTaskBook(tb) {
  viewTb.value = tb
  tbDlgVisible.value = true
}

function onLogout() {
  auth.logout()
  router.push('/login')
}
</script>

<style scoped>
.team-page { min-height: 100vh; background: #f5f7fa; }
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
.back-link { font-size: 13px; margin-right: 12px; color: #409eff; text-decoration: none; }
.who { font-size: 13px; color: #606266; margin: 0 10px; }
.card { margin-bottom: 16px; }
.team-line { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
.team-title { font-size: 16px; font-weight: 600; }
.ta-name { color: #909399; font-size: 13px; }
.skill-edit { display: flex; align-items: center; gap: 10px; }
.skill-edit .label { font-size: 13px; color: #606266; }
.tag-chip { margin-right: 6px; }
.no-tags { color: #c0c4cc; font-size: 12px; }
.header-hint { font-size: 12px; color: #909399; margin-left: 8px; font-weight: 400; }
.tb-actions { margin-top: 10px; display: flex; align-items: center; gap: 10px; }
.tb-item { display: flex; align-items: center; gap: 10px; }
.tb-title { font-weight: 600; }
.tb-content { max-height: 60vh; overflow-y: auto; line-height: 1.7; }
</style>
