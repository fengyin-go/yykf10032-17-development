/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean | object | null
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: Record<string, unknown> | null
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

// ======== 巡检路线版本化 ========

export type PointRow = {
  source_line: number
  point_code: string
  sequence: string
  raw: string
}

export type PreviewError = {
  source_line: number
  message: string
}

export type ImportPreview = {
  preview_id: string
  file_name: string
  created_at: string
  status: string
  base_version: number | null
  candidate_version: number
  points: string[]
  point_rows: PointRow[]
  impact: {
    added: string[]
    removed: string[]
    kept: string[]
    added_count: number
    removed_count: number
    kept_count: number
  }
  errors: PreviewError[]
  missing_code_lines: string[]
  can_confirm: boolean
}

export type RouteVersion = {
  version: number
  status: string
  points: string[]
  published_at: string
  source: string
  source_file: string
}

export type HandoffView = {
  route_id: number
  route_name: string
  current_version: number | null
  preview_status: string
  candidate_version: number | null
  current_shift: {
    version: number | null
    points: string[]
    kept: string[]
    removed: string[]
    note: string
  }
  next_shift: {
    version: number | null
    points: string[]
    added: string[]
    kept: string[]
    note: string
  }
  impact: { added: string[]; removed: string[]; kept: string[] }
}

export type Credential = {
  credential_id: string
  route_id: number
  route_version: number
  points: string[]
  signed_at: string
}

export type TaskDetail = {
  task: EntryRow
  route: { id: number; 路线名称: string; status: string } | null
  credential: Credential | null
  required_points: string[]
  checked_points: string[]
  missing_points: string[]
  results: EntryRow[]
  handoff: HandoffView | null
}
