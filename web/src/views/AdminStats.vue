<template>
  <div>
    <h2 class="page-title">服务与用量</h2><p class="scope">模型连接配置与系统运行统计。下方调用量按问答消息统计，不包含规划、快照、分类和试问等全部请求，不能作为供应商账单。</p>
    <el-card shadow="never" style="margin:24px 0"><template #header>模型服务</template><p>{{ model?.local ? '本地服务' : '远程服务' }} · {{ model?.model || '状态未加载' }} · {{ model?.configured ? '已配置' : '未配置' }}</p><el-button :loading="testing" @click="probe">测试服务连接</el-button><p class="scope">测试仅发送固定验证文字。已配置状态不代表连接正常，实际响应以测试结果为准。</p></el-card>

    <el-card shadow="never" style="margin:24px 0"><template #header>每日快照与风险扫描</template><p>{{ schedule?.running ? '正在运行' : schedule?.enabled ? '已启用，当前进程未运行' : '已关闭' }} · 北京时间每日 {{ schedule?.hour ?? '—' }}:00</p><p>下次执行：{{schedule?.next_run_at ? new Date(schedule.next_run_at).toLocaleString('zh-CN') : '暂无'}}</p><p>最近结果：{{schedule?.last_run ? JSON.stringify(schedule.last_run.result) : '尚无运行记录'}}</p></el-card>
    <el-row :gutter="14">
      <el-col :xs="12" :md="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-num">{{ stats.llm_total?.calls ?? '-' }}</div>
          <div class="stat-label">LLM 调用次数（累计）</div>
        </el-card>
      </el-col>
      <el-col :xs="12" :md="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-num">{{ fmtTokens(stats.llm_total?.tokens_total) }}</div>
          <div class="stat-label">Token 消耗（累计）</div>
        </el-card>
      </el-col>
      <el-col :xs="12" :md="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-num">{{ stats.users?.total ?? '-' }}</div>
          <div class="stat-label">用户总数</div>
        </el-card>
      </el-col>
      <el-col :xs="12" :md="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-num">{{ storageRow('chat_message') }}</div>
          <div class="stat-label">消息条数</div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" style="margin-top: 14px">
      <template #header>LLM 用量按日（近 14 天，不含 FAQ 直答）</template>
      <el-table :data="stats.llm_daily || []" size="small" v-loading="loading">
        <el-table-column prop="date" label="日期" width="120" />
        <el-table-column label="调用量" min-width="260">
          <template #default="{ row }">
            <div class="bar-wrap">
              <div class="bar calls" :style="{ width: barPct(row.calls, maxCalls) }"></div>
              <span class="bar-num">{{ row.calls }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="Token（入 / 出）" min-width="240">
          <template #default="{ row }">
            <div class="bar-wrap">
              <div class="bar tokens" :style="{ width: barPct(row.tokens_in + row.tokens_out, maxTokens) }"></div>
              <span class="bar-num">{{ fmtTokens(row.tokens_in) }} / {{ fmtTokens(row.tokens_out) }}</span>
            </div>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!loading && !(stats.llm_daily || []).length" description="暂无 LLM 调用记录" :image-size="60" />
    </el-card>

    <el-row :gutter="14" style="margin-top: 14px">
      <el-col :xs="24" :md="10">
        <el-card shadow="never">
          <template #header>用户规模（按角色）</template>
          <div class="role-row">
            <el-tag v-for="(count, role) in stats.users?.by_role || {}" :key="role" size="large" effect="plain" class="role-tag">
              {{ roleLabel(role) }} × {{ count }}
            </el-tag>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="14">
        <el-card shadow="never">
          <template #header>存储概况（行数）</template>
          <div class="storage-grid">
            <div v-for="s in stats.storage || []" :key="s.table" class="storage-item">
              <span class="storage-rows">{{ s.rows }}</span>
              <span class="storage-table">{{ s.table }}</span>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { http, detail } from '../api'
import { getAdminStats } from '../api/admin'

const schedule=ref(null)
const stats = ref({}), model = ref(null), testing = ref(false)
async function probe(){testing.value=true;try{ElMessage.success((await http.post('/admin/model/test')).data.detail)}catch(e){ElMessage.error(detail(e,'连接测试失败'))}finally{testing.value=false}}
const loading = ref(false)

const ROLE_LABEL = { student: '学生', ta: '助教', teacher: '教师', admin: '管理员' }
const roleLabel = (r) => ROLE_LABEL[r] || r

const maxCalls = computed(() => Math.max(1, ...(stats.value.llm_daily || []).map((d) => d.calls)))
const maxTokens = computed(() => Math.max(1, ...(stats.value.llm_daily || []).map((d) => d.tokens_in + d.tokens_out)))
const barPct = (v, max) => `${Math.max(2, Math.round(((v || 0) / max) * 100))}%`
const fmtTokens = (n) => (n == null ? '-' : n >= 10000 ? `${(n / 10000).toFixed(1)} 万` : String(n))
const storageRow = (t) => (stats.value.storage || []).find((s) => s.table === t)?.rows ?? '-'

onMounted(async () => {
  loading.value = true
  try {
    const { data } = await getAdminStats()
    stats.value = data
    model.value = (await http.get('/admin/model')).data
    schedule.value=(await http.get('/admin/scheduler')).data
  } catch (e) {
    ElMessage.error(detail(e, '统计数据加载失败'))
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.scope {color:#526176;line-height:1.8;font-size:13px}
.page-title { margin: 4px 0 14px; }
.stat-card { text-align: center; }
.stat-num { font-size: 30px; font-weight: 700; color: #303133; }
.stat-label { font-size: 12px; color: #909399; margin-top: 4px; }
.bar-wrap { display: flex; align-items: center; gap: 8px; }
.bar { height: 12px; border-radius: 6px; min-width: 2px; }
.bar.calls { background: #409eff; }
.bar.tokens { background: #67c23a; }
.bar-num { font-size: 12px; color: #606266; flex-shrink: 0; }
.role-row { display: flex; flex-wrap: wrap; gap: 10px; }
.role-tag { cursor: default; }
.storage-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; }
.storage-item { background: #f5f7fa; border-radius: 6px; padding: 8px 12px; display: flex; justify-content: space-between; align-items: center; }
.storage-rows { font-weight: 700; color: #303133; }
.storage-table { font-size: 12px; color: #909399; }
</style>
