import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  EntryRow,
  HandoffView,
  ImportPreview,
  OverviewResult,
  PageResult,
  RouteVersion,
  TaskDetail,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ======== 巡检路线：点位文件导入预览、版本确认、交接视图 ========

async function postAction(path: string, body?: unknown): Promise<ActionResult> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body ?? {}),
  })
  return await response.json()
}

export async function createRouteImportPreview(
  routeId: number,
  fileName: string,
  content: string,
): Promise<ActionResult> {
  return postAction(`/api/patrol_route/${routeId}/import-preview`, { file_name: fileName, content })
}

export async function fetchRouteImportPreview(routeId: number): Promise<ActionResult> {
  const response = await request(`/api/patrol_route/${routeId}/import-preview`)
  return await response.json()
}

export async function confirmRouteImport(routeId: number): Promise<ActionResult> {
  return postAction(`/api/patrol_route/${routeId}/confirm-import`)
}

export async function discardRouteImport(routeId: number): Promise<ActionResult> {
  return postAction(`/api/patrol_route/${routeId}/discard-import`)
}

export async function fetchRouteVersions(routeId: number): Promise<RouteVersion[]> {
  const response = await request(`/api/patrol_route/${routeId}/versions`)
  const payload = (await response.json()) as ActionResult
  return ((payload.entry?.versions as RouteVersion[]) ?? [])
}

export async function fetchRouteHandoff(routeId: number): Promise<HandoffView | null> {
  const response = await request(`/api/patrol_route/${routeId}/handoff`)
  const payload = (await response.json()) as ActionResult
  return (payload.entry as HandoffView) ?? null
}

// ======== 巡检任务：详情与现场点位检查 ========

export async function fetchTaskDetail(taskId: number): Promise<TaskDetail | null> {
  const response = await request(`/api/patrol_task/${taskId}/detail`)
  const payload = (await response.json()) as ActionResult
  return (payload.entry as TaskDetail) ?? null
}

export async function checkTaskPoint(
  taskId: number,
  pointCode: string,
  result = '正常',
  remark = '',
): Promise<ActionResult> {
  return postAction(`/api/patrol_task/${taskId}/points/check`, {
    point_code: pointCode,
    result,
    remark,
  })
}

export type { EntryRow }
