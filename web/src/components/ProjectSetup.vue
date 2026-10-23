<template>
  <el-card class="project-setup" shadow="never">
    <template #header><strong>项目创建 · 项目书与总工期</strong><span class="hint">组长维护，组内共享</span></template>
    <p class="hint">上传项目书建立项目基线，再到研究规划看板生成或填写任务。项目书正文将参与进度评估。</p>
    <el-form label-position="top" :disabled="!isLeader || saving">
      <div class="fields">
        <el-form-item label="项目名称"><el-input v-model="title" maxlength="200" placeholder="项目书标题" /></el-form-item>
        <el-form-item label="开始日期"><el-date-picker v-model="start" type="date" value-format="YYYY-MM-DD" /></el-form-item>
        <el-form-item label="总工期（自然日）"><el-input-number v-model="days" :min="1" :max="3650" :precision="0" /></el-form-item>
      </div>
      <el-form-item label="项目书文件">
        <input aria-label="项目书文件" type="file" accept=".pdf,.docx,.md,.txt" :disabled="!isLeader || saving" @change="file = $event.target.files[0] || null" />
        <p class="hint">PDF / DOCX / MD / TXT，最大10 MB、提取文字不超过20000字。扫描件需先OCR。保留提取文字和文件哈希，原文件不留存。</p>
      </el-form-item>
      <el-button type="primary" :disabled="!file || !title.trim() || !start" :loading="saving" @click="upload">上传项目书并保存基线</el-button>
      <el-button :disabled="!start" :loading="saving" @click="save">仅保存工期</el-button>
    </el-form>
    <p class="hint">{{ summary }} 修改基线不会改写旧快照；请重新评估。</p>
  </el-card>
</template>
<script setup>
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { detail } from '../api'
import { getProgress } from '../api/progress'
import { saveSchedule, uploadTaskbook } from '../api/project'
const props = defineProps({ teamId: Number, isLeader: Boolean, name: {type: String, default: ''} })
const emit = defineEmits(['saved'])
const title = ref(props.name), start = ref(''), days = ref(28), file = ref(null), saving = ref(false), summary = ref('')
watch(() => props.teamId, async id => {
  if (!id) return
  try {
    const {data} = await getProgress(id, 1)
    start.value = data.schedule.start_date || ''
    days.value = data.schedule.total_days || 28
    summary.value = data.schedule.configured ? '当前截止日期：' + data.schedule.end_date + '。' : '当前尚未设置工期。'
  } catch (e) { ElMessage.error(detail(e, '工期加载失败')) }
}, {immediate: true})
async function save() {
  saving.value = true
  try {
    const {data} = await saveSchedule(props.teamId, {start_date: start.value, total_days: days.value})
    summary.value = '当前截止日期：' + data.end_date + '。'
    ElMessage.success('工期已保存'); emit('saved')
  } catch(e) { ElMessage.error(detail(e, '保存失败')) } finally {saving.value = false}
}
async function upload() {
  if (!file.value || file.value.size > 10*1024*1024) return ElMessage.error('请选择不超过10 MB的项目书')
  saving.value = true
  try {
    const form = new FormData()
    form.append('file', file.value); form.append('title', title.value.trim())
    form.append('start_date', start.value); form.append('total_days', String(days.value))
    const {data} = await uploadTaskbook(form)
    ElMessage.success('项目基线已保存：项目书 v' + data.version + '，提取 ' + data.source_metadata.characters + ' 字')
    emit('saved')
  } catch(e) { ElMessage.error(detail(e, '项目书上传失败')) } finally {saving.value = false}
}
</script>
<style scoped>
.project-setup{margin:20px 0}.hint{font-size:12px;color:#62736d;line-height:1.8;margin-left:8px}.fields{display:grid;grid-template-columns:2fr 1fr 1fr;gap:20px}input[type=file]{max-width:100%}@media(max-width:800px){.fields{grid-template-columns:1fr}}
</style>
