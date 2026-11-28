<template>
  <section class="route-panel" data-testid="route-import-panel">
    <header class="panel-head">
      <h3>点位表批量导入与路线版本</h3>
      <p class="panel-tip">
        上传点位文件后只生成导入预览，<strong>未经确认不会改变班组可检查的点位</strong>；
        确认后发布新版本，已签到班组仍按出发版本执行。
      </p>
    </header>

    <div class="panel-actions">
      <label class="btn primary file-picker" data-testid="upload-point-file">
        上传点位文件
        <input type="file" accept=".csv,.txt,.tsv" hidden @change="onFileChange" />
      </label>
      <button class="btn" type="button" data-testid="load-sample" @click="loadSample">
        填充示例（A→C→D）
      </button>
      <button class="btn ghost" type="button" data-testid="refresh-versions" @click="refreshAll">
        刷新版本与交接
      </button>
    </div>

    <p v-if="fileName" class="file-name">当前文件：{{ fileName }}</p>
    <p v-if="errorMessage" class="error-text" data-testid="route-panel-error">{{ errorMessage }}</p>
    <p v-if="infoMessage" class="info-text" data-testid="route-panel-info">{{ infoMessage }}</p>

    <!-- 导入预览：D/B 影响 + 漏填原始行号 -->
    <div v-if="preview" class="preview-card" data-testid="import-preview">
      <header class="preview-head">
        <div>
          <h4>导入预览（候选版本 V{{ preview.candidate_version }}）· {{ preview.status }}</h4>
          <p class="panel-tip">基于当前可执行版本 V{{ preview.base_version ?? '—' }} 比对生成</p>
        </div>
        <span class="badge" :class="preview.can_confirm ? 'badge-ok' : 'badge-bad'">
          {{ preview.can_confirm ? '可确认发布' : '存在错误，禁止发布' }}
        </span>
      </header>

      <div class="impact-grid">
        <article class="impact-card impact-add">
          <span class="impact-label">新增 D（下一班检查）</span>
          <strong>{{ preview.impact.added_count }}</strong>
          <p>{{ preview.impact.added.join('、') || '—' }}</p>
        </article>
        <article class="impact-card impact-remove">
          <span class="impact-label">撤下 B（原班收尾）</span>
          <strong>{{ preview.impact.removed_count }}</strong>
          <p>{{ preview.impact.removed.join('、') || '—' }}</p>
        </article>
        <article class="impact-card impact-keep">
          <span class="impact-label">保留 K（两班都查）</span>
          <strong>{{ preview.impact.kept_count }}</strong>
          <p>{{ preview.impact.kept.join('、') || '—' }}</p>
        </article>
      </div>

      <table class="data-table preview-table">
        <thead>
          <tr><th>上传表原始行号</th><th>点位号</th><th>顺序</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in preview.point_rows" :key="row.source_line">
            <td>第 {{ row.source_line }} 行</td>
            <td>{{ row.point_code }}</td>
            <td>{{ row.sequence || '—' }}</td>
          </tr>
        </tbody>
      </table>

      <ul v-if="preview.errors.length" class="error-list" data-testid="preview-errors">
        <li v-for="(err, idx) in preview.errors" :key="idx" class="error-text">
          <strong>第 {{ err.source_line }} 行</strong>：{{ err.message.replace(/^第\d+行/, '') }}
        </li>
      </ul>

      <div class="panel-actions">
        <button
          class="btn primary"
          type="button"
          data-testid="confirm-import"
          :disabled="!preview.can_confirm || busy"
          @click="onConfirm"
        >
          确认并发布 V{{ preview.candidate_version }}
        </button>
        <button class="btn" type="button" data-testid="discard-import" :disabled="busy" @click="onDiscard">
          作废预览
        </button>
      </div>
    </div>

    <!-- 版本历史 -->
    <div class="version-block" data-testid="route-versions">
      <h4>路线版本（班组可检查点位只取自最近已确认版本）</h4>
      <ul class="version-list">
        <li v-for="version in versions" :key="version.version" class="version-item">
          <span class="badge" :class="version.status === '已确认' ? 'badge-ok' : 'badge-warn'">
            V{{ version.version }} · {{ version.status }}
          </span>
          <span class="version-points">{{ version.points.join(' → ') || '—' }}</span>
          <span class="version-meta">{{ version.published_at }} · {{ version.source }}</span>
        </li>
        <li v-if="!versions.length" class="empty-state">暂无已发布版本</li>
      </ul>
    </div>

    <!-- 交接视图 -->
    <div v-if="handoff" class="handoff-block" data-testid="route-handoff">
      <h4>班次交接影响（B/D 各归哪班）</h4>
      <div class="handoff-grid">
        <article class="handoff-card">
          <h5>原班 · 凭据 V{{ handoff.current_shift.version ?? '—' }}</h5>
          <p>应查：{{ handoff.current_shift.points.join('、') || '—' }}</p>
          <p class="impact-remove">撤下 B（仍归原班）：{{ handoff.current_shift.removed.join('、') || '—' }}</p>
          <p class="panel-tip">{{ handoff.current_shift.note }}</p>
        </article>
        <article class="handoff-card">
          <h5>下一班 · 新版本 V{{ handoff.next_shift.version ?? '—' }}</h5>
          <p>应查：{{ handoff.next_shift.points.join('、') || '—' }}</p>
          <p class="impact-add">新增 D（归下一班）：{{ handoff.next_shift.added.join('、') || '—' }}</p>
          <p class="panel-tip">{{ handoff.next_shift.note }}</p>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue'

import {
  confirmRouteImport,
  createRouteImportPreview,
  discardRouteImport,
  fetchRouteHandoff,
  fetchRouteImportPreview,
  fetchRouteVersions,
} from '@/api/backend-service'
import type { HandoffView, ImportPreview, RouteVersion } from '@/data/types'

const props = defineProps<{ routeId: number }>()

const preview = ref<ImportPreview | null>(null)
const versions = ref<RouteVersion[]>([])
const handoff = ref<HandoffView | null>(null)
const fileName = ref('')
const errorMessage = ref('')
const infoMessage = ref('')
const busy = ref(false)

const emit = defineEmits<{ (event: 'changed'): void }>()

function setError(message: string) {
  errorMessage.value = message
  infoMessage.value = ''
}

async function refreshAll() {
  errorMessage.value = ''
  try {
    const [previewResult, versionResult, handoffResult] = await Promise.all([
      fetchRouteImportPreview(props.routeId),
      fetchRouteVersions(props.routeId),
      fetchRouteHandoff(props.routeId),
    ])
    preview.value = previewResult.ok ? (previewResult.entry as ImportPreview) : null
    versions.value = versionResult
    handoff.value = handoffResult
  } catch {
    setError('路线版本数据读取失败')
  }
}

async function uploadContent(name: string, content: string) {
  errorMessage.value = ''
  infoMessage.value = ''
  busy.value = true
  try {
    const result = await createRouteImportPreview(props.routeId, name, content)
    if (!result.ok) {
      setError(result.message)
      return
    }
    preview.value = result.entry as ImportPreview
    infoMessage.value = result.message
    await refreshAll()
  } catch {
    setError('点位文件上传失败')
  } finally {
    busy.value = false
  }
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  fileName.value = file.name
  const reader = new FileReader()
  reader.onload = () => {
    void uploadContent(file.name, String(reader.result ?? ''))
  }
  reader.onerror = () => setError('文件读取失败，请重试')
  reader.readAsText(file, 'utf-8')
  input.value = ''
}

function loadSample() {
  fileName.value = 'sample-route-v2.csv'
  void uploadContent(fileName.value, '点位号,备注\nA,保留点位\nC,保留点位\nD,新增点位\n')
}

async function onConfirm() {
  if (!preview.value?.can_confirm) return
  busy.value = true
  try {
    const result = await confirmRouteImport(props.routeId)
    if (!result.ok) {
      setError(result.message)
      return
    }
    infoMessage.value = result.message
    preview.value = null
    await refreshAll()
    emit('changed')
  } catch {
    setError('版本确认请求失败')
  } finally {
    busy.value = false
  }
}

async function onDiscard() {
  busy.value = true
  try {
    const result = await discardRouteImport(props.routeId)
    if (!result.ok) {
      setError(result.message)
      return
    }
    infoMessage.value = result.message
    preview.value = null
    await refreshAll()
  } catch {
    setError('作废预览请求失败')
  } finally {
    busy.value = false
  }
}

void refreshAll()
</script>

<style scoped>
.route-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px;
  margin: 14px 0;
}
.panel-head h3,
.version-block h4,
.handoff-block h4 {
  margin: 0 0 6px;
}
.panel-tip {
  color: var(--muted);
  font-size: 12px;
  margin: 4px 0;
}
.panel-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  margin: 10px 0;
}
.file-picker {
  display: inline-flex;
  align-items: center;
}
.file-name {
  font-size: 13px;
  color: var(--muted);
}
.info-text {
  color: #1d4ed8;
  font-size: 13px;
}
.preview-card,
.version-block,
.handoff-block {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px;
  margin-top: 12px;
}
.preview-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  white-space: nowrap;
}
.badge-ok {
  background: #dcfce7;
  color: #166534;
}
.badge-bad {
  background: #fee2e2;
  color: #991b1b;
}
.badge-warn {
  background: #fef3c7;
  color: #92400e;
}
.impact-grid,
.handoff-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin: 10px 0;
}
.handoff-grid {
  grid-template-columns: repeat(2, 1fr);
}
.impact-card,
.handoff-card {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px;
}
.impact-card strong {
  font-size: 22px;
}
.impact-card p,
.handoff-card p {
  margin: 4px 0 0;
  font-size: 13px;
}
.impact-label {
  color: var(--muted);
  font-size: 12px;
}
.impact-add {
  border-color: #86efac;
}
.impact-remove {
  border-color: #fca5a5;
}
.impact-keep {
  border-color: #93c5fd;
}
.preview-table {
  margin: 8px 0;
}
.error-list {
  margin: 8px 0;
  padding-left: 18px;
}
.version-list {
  list-style: none;
  padding: 0;
  margin: 8px 0 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.version-item {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
  font-size: 13px;
}
.version-points {
  font-weight: 600;
}
.version-meta {
  color: var(--muted);
  font-size: 12px;
}
.handoff-card h5 {
  margin: 0 0 6px;
}
</style>
