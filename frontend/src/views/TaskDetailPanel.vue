<template>
  <section class="task-panel" data-testid="task-detail-panel">
    <header class="panel-head">
      <h3>巡检任务详情 · 凭据版本与应查点位核对</h3>
      <p class="panel-tip">
        签到凭据锁定出发时的路线版本；路线后续发布新版本不改变本任务应查点位，
        已登记结果始终保留来源路线与来源点位。
      </p>
    </header>

    <div v-if="!detail" class="empty-state">
      <button class="btn" type="button" data-testid="load-task-detail" @click="load">
        打开巡检任务详情页
      </button>
    </div>

    <template v-else>
      <div class="credential-bar">
        <article class="credential-card">
          <span class="impact-label">签到凭据</span>
          <strong>{{ detail.credential?.credential_id ?? '尚未签到' }}</strong>
          <p v-if="detail.credential">
            路线 V{{ detail.credential.route_version }} ·
            应查 {{ detail.credential.points.join('、') }}
          </p>
          <p v-else class="error-text">没有可执行的路线版本，现场不能登记点位检查</p>
        </article>
        <article class="credential-card">
          <span class="impact-label">关联路线</span>
          <strong>{{ detail.route?.路线名称 ?? '—' }}</strong>
          <p>路线状态：{{ detail.route?.status ?? '—' }}</p>
        </article>
        <article class="credential-card">
          <span class="impact-label">核对进度</span>
          <strong>{{ detail.checked_points.length }} / {{ detail.required_points.length }}</strong>
          <p>缺查：{{ detail.missing_points.join('、') || '无' }}</p>
        </article>
      </div>

      <div v-if="detail.credential" class="point-action" data-testid="point-action">
        <label>
          <span>现场测点位</span>
          <select v-model="pointCode" data-testid="point-select">
            <option v-for="point in detail.credential.points" :key="point" :value="point">
              {{ point }}
            </option>
          </select>
        </label>
        <label>
          <span>检查结果</span>
          <select v-model="result">
            <option>正常</option>
            <option>异常</option>
          </select>
        </label>
        <label class="remark-input">
          <span>备注</span>
          <input v-model="remark" :placeholder="result === '异常' ? '描述异常现象' : '可选'" />
        </label>
        <button class="btn primary" type="button" data-testid="submit-point" :disabled="busy" @click="onCheckPoint">
          登记检查
        </button>
      </div>

      <table class="data-table result-table" data-testid="result-table">
        <thead>
          <tr>
            <th>来源点位</th><th>来源路线</th><th>来源版本</th>
            <th>检查结果</th><th>检查时间</th><th>检查人员</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in detail.results" :key="String(row.id)">
            <td>{{ row['来源点位'] || '—' }}</td>
            <td>{{ row['来源路线'] || '—' }}</td>
            <td>V{{ row['来源版本'] || '—' }}</td>
            <td>{{ row['检查结果'] }}</td>
            <td>{{ row['检查时间'] }}</td>
            <td>{{ row['检查人员'] }}</td>
          </tr>
          <tr v-if="!detail.results.length">
            <td colspan="6" class="empty-state">暂无已登记的点位检查结果</td>
          </tr>
        </tbody>
      </table>

      <div v-if="detail.handoff" class="handoff-strip" data-testid="task-handoff">
        <h4>本次确认后 B / D 归属</h4>
        <p>
          原班 V{{ detail.handoff.current_shift.version ?? '—' }}
          撤下 B：{{ detail.handoff.current_shift.removed.join('、') || '—' }}；
          下一班 V{{ detail.handoff.next_shift.version ?? '—' }}
          新增 D：{{ detail.handoff.next_shift.added.join('、') || '—' }}
        </p>
      </div>

      <p v-if="errorMessage" class="error-text" data-testid="task-panel-error">{{ errorMessage }}</p>
      <p v-if="infoMessage" class="info-text" data-testid="task-panel-info">{{ infoMessage }}</p>

      <div class="panel-actions">
        <button class="btn" type="button" data-testid="reload-task-detail" @click="load">刷新详情</button>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue'

import { checkTaskPoint, fetchTaskDetail } from '@/api/backend-service'
import type { TaskDetail } from '@/data/types'

const props = defineProps<{ taskId: number }>()

const detail = ref<TaskDetail | null>(null)
const pointCode = ref('')
const result = ref('正常')
const remark = ref('')
const busy = ref(false)
const errorMessage = ref('')
const infoMessage = ref('')

const emit = defineEmits<{ (event: 'changed'): void }>()

async function load() {
  errorMessage.value = ''
  try {
    detail.value = await fetchTaskDetail(props.taskId)
    if (detail.value?.credential && !pointCode.value) {
      pointCode.value = detail.value.credential.points[0] ?? ''
    }
  } catch {
    errorMessage.value = '巡检任务详情读取失败'
  }
}

async function onCheckPoint() {
  if (!pointCode.value) return
  busy.value = true
  errorMessage.value = ''
  infoMessage.value = ''
  try {
    const payload = await checkTaskPoint(props.taskId, pointCode.value, result.value, remark.value)
    if (!payload.ok) {
      errorMessage.value = payload.message
      return
    }
    infoMessage.value = payload.message
    remark.value = ''
    await load()
    emit('changed')
  } catch {
    errorMessage.value = '点位检查登记失败'
  } finally {
    busy.value = false
  }
}

void load()
</script>

<style scoped>
.task-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px;
  margin: 14px 0;
}
.panel-head h3 {
  margin: 0 0 6px;
}
.panel-tip {
  color: var(--muted);
  font-size: 12px;
  margin: 4px 0;
}
.credential-bar {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin: 12px 0;
}
.credential-card {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px;
}
.credential-card strong {
  display: block;
  margin: 4px 0;
}
.credential-card p {
  margin: 0;
  font-size: 13px;
}
.impact-label {
  color: var(--muted);
  font-size: 12px;
}
.point-action {
  display: flex;
  gap: 12px;
  align-items: flex-end;
  flex-wrap: wrap;
  border: 1px dashed var(--border);
  border-radius: 8px;
  padding: 12px;
  margin-bottom: 12px;
}
.point-action label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
}
.point-action select,
.point-action input {
  padding: 6px 10px;
  border: 1px solid var(--border);
  border-radius: 6px;
  font-size: 13px;
}
.remark-input {
  flex: 1;
  min-width: 180px;
}
.remark-input input {
  width: 100%;
  box-sizing: border-box;
}
.result-table {
  margin: 8px 0;
}
.handoff-strip {
  background: #f8fafc;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
  margin-top: 12px;
}
.handoff-strip h4 {
  margin: 0 0 6px;
}
.handoff-strip p {
  margin: 0;
  font-size: 13px;
}
.info-text {
  color: #1d4ed8;
  font-size: 13px;
}
.panel-actions {
  display: flex;
  gap: 10px;
  margin-top: 10px;
}
</style>
