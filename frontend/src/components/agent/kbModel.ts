export type KbScope = 'public' | 'clinical_staff'
export type KbSourceType = 'note' | 'file' | 'url'
export type KbChunkPreview = {
  chunk_id: string; ordinal: number; locator: string; preview: string; char_count: number
}
export type KbInsights = {
  total: number
  by_scope: Record<string, number>
  by_source: Record<string, number>
  top_tags: { tag: string; count: number }[]
  missing_kb_total: number
  missing_kb_by_tab: { workspace_tab: string | null; count: number }[]
}
type Metadata = {
  title: string; scope: KbScope; filename?: string | null; source_url?: string | null
  tags: string[]; created_at: string
}
export type KbDocument = Metadata & {
  id: string; source_type: KbSourceType; media_type?: string | null; chunk_count: number
  char_count: number; created_by_role: string; can_delete: boolean; chunks?: KbChunkPreview[] | null
}
export type KbSearchHit = Metadata & {
  chunk_id: string; doc_id: string; locator: string; snippet: string; score: number
}
export type KbSearchResult = { query: string; scope_filter: KbScope[]; results: KbSearchHit[]; total: number }

export const scopeLabels = { public: '公共科普库', clinical_staff: '医护专业库' }
export const sourceLabels = { note: '粘贴文本', file: '上传文件', url: '导入网页' }
export const kbDisclaimer = '知识库内容仅供健康科普与专业参考，不替代医生面诊；请勿上传患者个人隐私信息。'
export const kbDemo = '本地演示模式暂不支持知识库'
export const canManageKb = (role: string) => ['clinician', 'admin', 'screener'].includes(role)
export const kbDate = (date: string) => new Date(date).toLocaleDateString('zh-CN')
export function safeHttpUrl(url?: string | null) {
  if (!url || !/^https?:\/\//i.test(url)) return
  try { return new URL(url).href } catch { return }
}

const messages: Record<string, string> = {
  KB_PHI_DETECTED: '资料疑似包含个人隐私信息，请脱敏后再导入',
  KB_DUPLICATE: '该库已有相同内容', KB_LIMIT_EXCEEDED: '知识库容量已达上限',
  KB_FILE_TOO_LARGE: '文件不能超过 2 MiB', KB_CONTENT_TOO_LARGE: '内容过长，请拆分后导入',
  KB_ZIP_BOMB: '文档解压超出安全限制', KB_UNSUPPORTED_FILE: '请选择 PDF、DOCX、MD 或 TXT 文件',
  KB_PDF_PARSER_MISSING: 'PDF 解析组件未安装，请上传 DOCX/MD/TXT 或粘贴文本',
  KB_URL_UNSUPPORTED_TYPE: '网页类型不支持', KB_PARSE_FAILED: '文档解析失败',
  KB_EMPTY_CONTENT: '未提取到足够的正文', KB_INVALID_BASE64: '文件编码无效，请重新上传',
  KB_UNSUPPORTED_ENCODING: '请将文本转换为 UTF-8', KB_PDF_ENCRYPTED: '不支持加密 PDF',
  KB_URL_BLOCKED: '该网址不允许导入', KB_URL_INVALID: '请输入有效的 HTTP 或 HTTPS 网址',
  KB_URL_UNREACHABLE: '无法连接该网站', KB_URL_FETCH_FAILED: '读取网页失败',
  KB_URL_TOO_MANY_REDIRECTS: '网页跳转次数过多', KB_URL_UNSUPPORTED_ENCODING: '网页编码不支持',
  KB_URL_TOO_LARGE: '网页超过 2 MiB', KB_URL_TIMEOUT: '读取网页超时',
  KB_FORBIDDEN: '无权操作该文档', KB_SCOPE_FORBIDDEN: '无权访问该知识库'
}
const statuses: Record<number, string> = {
  401: '登录已过期，请重新登录', 403: '当前身份无权操作', 404: '文档不存在或无权访问',
  409: '文档冲突，请刷新后重试', 413: '内容过大', 415: '不支持该格式',
  422: '请检查输入内容和长度', 504: '请求超时，请稍后重试'
}
export function kbError({ code, status }: { code?: string; status?: number }) {
  return messages[code || ''] || statuses[status || 0] || '知识库暂不可用，请稍后重试'
}
