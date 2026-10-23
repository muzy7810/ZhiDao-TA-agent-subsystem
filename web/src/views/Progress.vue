<template>
  <div class="page">
    <header><div><span class="eyebrow">ZHIDAO / PROJECT INSIGHT</span><h1>让每一步进度，都有依据。</h1><p>项目工期、研究规划与源码证据，在同一处核对。</p></div><nav><router-link to="/team">项目与任务书</router-link><router-link to="/plan">规划看板</router-link><router-link to="/chat">返回会话</router-link></nav></header>
    <main v-loading="loading">
      <section class="workspace">
        <div><span class="eyebrow">SOURCE WORKSPACE</span><h2>{{ team?.name || '本组进度' }}</h2>
          <p>上传本地源码 ZIP，保留版本与哈希；不执行上传的代码。</p>
          <input aria-label="源码ZIP" type="file" accept=".zip" :disabled="busy" @change="file=$event.target.files[0] || null" />
          <div class="actions"><el-button type="primary" :disabled="!file || !team" :loading="busy" @click="upload">上传并分析</el-button><el-button :disabled="!data?.archive" :loading="busy" @click="refresh">重新评估</el-button></div>
          <p class="caption" v-if="data?.archive">最新源码 #{{ data.archive.id }} · {{ data.archive.filename }} · {{ data.archive.source_files }} 个源码文件 / {{ data.archive.total_source_lines }} 行</p>
          <p class="caption" v-else>最大50 MB。请移除依赖、构建产物及敏感配置。</p>
        </div>
        <aside><span class="eyebrow">MODEL CONNECTION</span><h3>{{ model?.local ? '本地模型' : '远程模型' }} · {{ model?.model || '未配置' }}</h3><p>{{ model?.configured ? '已配置，连接测试会发送一条固定测试消息。' : '尚未配置模型，将使用规则评估。' }}</p><el-button :loading="testing" :disabled="!team" @click="probe">测试模型连接</el-button><p class="caption">在 api/.env 配置服务地址、模型名称与 LLM_LOCAL。Key 不进入前端或数据库。</p></aside>
      </section>
      <ProjectSetup v-if="team" :team-id="team.id" :is-leader="data?.is_leader || false" :name="team.name" @saved="load" />
      <div v-if="current" class="snapshot-head"><span>{{ current.id === data?.current?.id ? '最新' : '历史' }}快照 #{{ current.id }} · {{ time(current.snapshot_at) }}</span><el-button v-if="current.id !== data?.current?.id" link @click="current=data.current">回到最新</el-button></div>
      <template v-if="current">
        <el-alert v-if="stale" title="当前源码或工期已更新，这份快照仍使用评估时的旧基线。请重新评估。" type="info" :closable="false" />
        <section class="stats">
          <article><span>证据支持的估计完成度</span><strong>{{ current.progress_pct }}<small>%</small></strong><el-progress :percentage="Number(current.progress_pct)" :show-text="false" color="#187361" /><p>{{ current.stage }} · {{ m.assessment_mode === 'llm' ? '规则 + 模型融合' : '纯规则估计' }}</p></article>
          <article><span>按工期应达到</span><strong>{{ schedule.configured ? schedule.expected_pct : '—' }}<small v-if="schedule.configured">%</small></strong><p>{{ schedule.configured ? schedule.elapsed_days + ' / ' + schedule.total_days + ' 天已用' : '未设置工期' }}</p></article>
          <article><span>实际与计划偏差</span><strong :class="{late:schedule.gap_pct < -10}">{{ schedule.configured ? signed(schedule.gap_pct) : '—' }}<small v-if="schedule.configured">pp</small></strong><p>{{ schedule.status }} · {{ schedule.configured ? '剩余 ' + schedule.remaining_days + ' 天 / 逾期 ' + schedule.overdue_days + ' 天' : '等待基线' }}</p></article>
          <article><span>规划任务完成率</span><strong>{{ m.task_progress == null ? '—' : Math.round(m.task_progress*100) }}<small v-if="m.task_progress != null">%</small></strong><p>人工维护的任务状态，需与成果核对</p></article>
        </section>
        <el-alert v-if="m.warning" :title="m.warning" type="warning" :closable="false" show-icon />
        <section class="panel"><div class="heading"><h2>01 / 工期判断</h2><span>{{ schedule.status }}</span></div><p v-if="schedule.configured">{{ schedule.start_date }} 开始 → {{ schedule.end_date }} 截止 · 快照评估日期 {{ schedule.as_of_date }}</p><p>{{ schedule.basis || '旧快照未保存工期信息' }}</p><p class="caption">时间流逝不会增加完成度。剩余天数不含今天；这是一条线性参考计划，不能代替实际里程碑安排。</p></section>
        <section class="panel">
          <div class="heading"><h2>02 / 识别依据</h2><span>{{ m.algorithm_version || '旧算法' }}</span></div>
          <p class="reason">{{ current.detail }}</p>
          <div class="formula">{{ m.model ? '总分 = 规则 ' + m.rule.progress + '% × 50% + 模型 ' + m.model.progress + '% × 50%' : '总分 = 规则层 ' + current.progress_pct + '%' }}<br/>{{ m.rule?.formula }}</div>
          <div class="table-wrap"><table><thead><tr><th>检查项</th><th>状态 / 得分</th><th>命中的真实路径</th><th>解释边界</th></tr></thead><tbody><tr v-for="c in m.rule?.checks || []" :key="c.label"><td>{{ c.label }}</td><td>{{ c.found ? '发现' : '未发现' }} · {{ c.points }}/{{ c.maximum }}</td><td><code v-for="p in c.paths" :key="p">{{ p }}</code><span v-if="!c.paths.length">无匹配路径</span></td><td>{{ c.limitation }}</td></tr></tbody></table></div>
          <div class="basis"><p>项目书：{{ evidence.taskbook ? evidence.taskbook.title + ' / v' + evidence.taskbook.version : '未提供，无法逐项核对项目要求' }}</p><p>规划：{{ evidence.plan_version ? 'v' + evidence.plan_version : '未创建' }} · 源码：{{ evidence.archive?.filename || '旧快照未记录' }}</p><p class="hash">SHA-256：{{ evidence.archive?.sha256 || '未记录' }}</p><p>近7天上传 {{ m.uploads_7d ?? '—' }} 次，源码净变化 {{ signed(m.net_loc_7d) }} 行；上传次数不等于 Git 提交数。</p></div>
          <details><summary>任务状态与截止日期（快照基线）</summary><ul><li v-for="t in evidence.tasks || []" :key="t.id">{{ t.title }} · {{ statuses[t.status] || t.status }} · {{ t.due_date || '无截止日期' }}<p class="caption" v-if="t.description">{{ t.description }}</p></li></ul></details>
          <details><summary>项目书正文与来源</summary><pre>{{ evidence.taskbook?.content || '未记录项目书' }}</pre><p class="hash">{{ evidence.taskbook?.source_metadata?.sha256 }}</p></details>
          <details><summary>目录证据（{{ evidence.tree?.length || 0 }} 条{{ evidence.tree_truncated ? '，已截断' : '' }}）</summary><pre>{{ evidence.tree?.join('\n') || '旧快照未保存目录' }}</pre></details>
          <ul class="caption"><li v-for="limit in evidence.limitations || []" :key="limit">{{ limit }}</li></ul>
        </section>
        <section class="panel"><div class="heading"><h2>03 / 下一步工作建议</h2><span>先处理阻塞，再补齐验收</span></div><div class="suggestions"><article v-for="(step,i) in m.next_steps || []" :key="i"><span class="priority">{{ step.priority }} · {{ step.source }}</span><h3>{{ step.action }}</h3><p>依据：{{ step.basis }}</p><p class="acceptance">验收：{{ step.acceptance }}</p></article></div></section>
      </template>
      <el-empty v-else description="先保存项目书与工期，维护规划任务，再上传源码生成第一份评估。" />
      <section class="panel" v-if="data?.history?.length"><div class="heading"><h2>04 / 历史快照</h2><span>点击记录回看当时的证据和建议</span></div>
        <svg class="trend" viewBox="0 0 800 150" role="img" aria-label="历史进度趋势，横轴为快照顺序，纵轴为百分比"><line x1="20" y1="130" x2="780" y2="130" stroke="#d6e0da"/><polyline :points="trendPoints" fill="none" stroke="#207460" stroke-width="3" stroke-dasharray="5 4"/><circle v-for="(s,i) in timeline" :key="s.id" :cx="x(i)" :cy="130-Number(s.progress_pct)*1.1" r="5" fill="#207460"><title>{{ time(s.snapshot_at) }} / {{ s.progress_pct }}%</title></circle></svg><p class="caption">点按快照顺序排列。任务、项目书、工期或模型变化会影响比较，虚线仅连接历史估计值。</p>
        <el-table :data="data.history" @row-click="row=>current=row" style="cursor:pointer"><el-table-column label="时间" min-width="180"><template #default="{row}">{{ time(row.snapshot_at) }}</template></el-table-column><el-table-column prop="stage" label="阶段"/><el-table-column prop="progress_pct" label="进度%"/><el-table-column label="计划偏差"><template #default="{row}">{{ row.metrics.schedule?.configured ? signed(row.metrics.schedule.gap_pct) + ' pp' : '未设置' }}</template></el-table-column><el-table-column label="操作"><template #default="{row}"><el-button link @click="current=row">查看依据</el-button></template></el-table-column></el-table>
      </section>
    </main>
  </div>
</template>
<script setup>
import {computed, onMounted, ref} from 'vue'
import {ElMessage} from 'element-plus'
import {api, detail} from '../api'
import {getProgress, refreshProgress, uploadArchive} from '../api/progress'
import {modelStatus, testModel} from '../api/project'
import ProjectSetup from '../components/ProjectSetup.vue'
const loading=ref(false), busy=ref(false), testing=ref(false), team=ref(null), data=ref(null), current=ref(null), model=ref(null), file=ref(null)
const statuses={todo:'待办',doing:'进行中',done:'完成（自报）',blocked:'受阻'}
const m=computed(()=>current.value?.metrics || {}), schedule=computed(()=>m.value.schedule || {}), evidence=computed(()=>m.value.evidence || {})
const stale=computed(()=>current.value && (data.value?.archive?.id !== evidence.value.archive?.id || data.value?.schedule?.start_date !== schedule.value.start_date || data.value?.schedule?.total_days !== schedule.value.total_days))
const timeline=computed(()=>[...(data.value?.history || [])].reverse())
const x=i=>timeline.value.length<2?400:20+i*760/(timeline.value.length-1)
const trendPoints=computed(()=>timeline.value.map((s,i)=>x(i)+','+(130-Number(s.progress_pct)*1.1)).join(' '))
const signed=n=>n==null?'—':(Number(n)>0?'+':'')+Number(n).toLocaleString('zh-CN',{maximumFractionDigits:2})
const time=s=>s?new Date(s).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
async function load(){
  loading.value=true
  try{
    team.value=(await api.getMyTeam()).data.teams[0]
    if(!team.value)return
    const [p,md]=await Promise.all([getProgress(team.value.id),modelStatus(team.value.id)])
    data.value=p.data;current.value=p.data.current;model.value=md.data
  }catch(e){ElMessage.error(detail(e,'加载失败'))}finally{loading.value=false}
}
async function refresh(){
  if(busy.value)return
  busy.value=true
  try{await refreshProgress(team.value.id);await load();ElMessage.success('评估完成，证据已保存到快照')}
  catch(e){ElMessage.error(detail(e,'评估失败'))}finally{busy.value=false}
}
async function upload(){
  if(busy.value)return
  if(!file.value || !file.value.name.toLowerCase().endsWith('.zip') || file.value.size>50*1024*1024)return ElMessage.error('请选择不超过50 MB的ZIP')
  busy.value=true
  let uploaded=false
  try{const form=new FormData();form.append('file',file.value);await uploadArchive(team.value.id,form);uploaded=true;await refreshProgress(team.value.id);await load();ElMessage.success('源码已上传并生成评估')}
  catch(e){if(uploaded)await load();ElMessage.error((uploaded?'源码已保存，评估失败：':'')+detail(e,'请重试'))}finally{busy.value=false}
}
async function probe(){testing.value=true;try{ElMessage.success((await testModel(team.value.id)).data.detail)}catch(e){ElMessage.error(detail(e,'连接失败'))}finally{testing.value=false}}
onMounted(load)
</script>
<style scoped>
.page{background:#f3f5ef;min-height:100vh;color:#203c33;font-family:"Microsoft YaHei",sans-serif}header{background:#173e32;color:#fff;padding:38px max(5vw,20px);display:flex;justify-content:space-between;gap:24px;align-items:center}h1{font-size:30px;margin:12px 0}header p{color:#bdd2c5}nav{display:flex;gap:22px;flex-wrap:wrap}nav a{color:#e6efdf;text-decoration:none;font-size:13px}main{max-width:1280px;margin:auto;padding:28px 24px 60px}.eyebrow{font-size:10px;letter-spacing:2px;font-weight:700;opacity:.7}.workspace{background:#fff;display:grid;grid-template-columns:1.5fr 1fr;border:1px solid #dfe5db;border-radius:14px;overflow:hidden}.workspace>div,.workspace aside{padding:28px}.workspace aside{background:#e9eee3}.workspace p{font-size:13px;line-height:1.8;color:#617066}.actions{margin:18px 0}.caption{font-size:12px;color:#66786d;line-height:1.8}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin:18px 0}.stats article{background:#fff;border:1px solid #dfe5db;border-radius:12px;padding:22px}.stats span{font-size:12px;color:#677b6b}.stats strong{font-size:36px;display:block;margin:18px 0;font-weight:650}.stats small{font-size:15px;margin-left:4px}.stats p{font-size:11px;color:#657566}.late{color:#b35b35}.panel{margin-top:22px;padding:28px;background:white;border:1px solid #dfe5db;border-radius:14px}.heading{display:flex;align-items:center;justify-content:space-between;gap:14px}.heading h2{font-size:18px}.heading span{font-size:12px;color:#768776}.reason{line-height:1.9;white-space:pre-wrap}.formula{background:#edf4eb;padding:18px;border-radius:8px;font-size:14px;line-height:2}.table-wrap{overflow:auto;margin:24px 0}table{border-collapse:collapse;width:100%;font-size:12px}th,td{text-align:left;padding:14px 10px;border-bottom:1px solid #e7ece1;vertical-align:top}th{background:#f4f6f1}code{display:block;overflow-wrap:anywhere;font-size:11px;margin:3px 0}.hash{overflow-wrap:anywhere;font-family:monospace;font-size:12px}.basis{font-size:13px;line-height:1.8}details{border-top:1px solid #e3e9df;padding:15px 0}summary{cursor:pointer;font-size:13px}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:320px;overflow:auto;background:#f6f8f3;padding:18px;font:12px/1.7 monospace}.suggestions{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}.suggestions article{border:1px solid #e2e8dd;padding:20px;border-radius:10px}.suggestions h3{font-size:15px}.suggestions p{font-size:12px;line-height:1.8;color:#66746b}.priority{font-size:11px;background:#e6eee0;padding:5px 8px;border-radius:5px}.acceptance{border-top:1px solid #edf0e9;padding-top:10px}.snapshot-head{display:flex;justify-content:space-between;margin-top:24px;font-size:12px}.trend{width:100%;height:150px}@media(max-width:850px){header{display:block}nav{margin-top:20px}.workspace{grid-template-columns:1fr}.stats{grid-template-columns:1fr 1fr}.suggestions{grid-template-columns:1fr}}@media(max-width:480px){main{padding:18px 12px}.stats{grid-template-columns:1fr}.panel{padding:18px}.heading{display:block}}
</style>
