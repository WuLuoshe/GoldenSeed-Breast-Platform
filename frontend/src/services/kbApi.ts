import { breastApi, readBreastSession } from './breastApi'
import { kbDemo, kbError } from '../components/agent/kbModel'
import type { KbDocument, KbInsights, KbSourceType, KbScope, KbSearchResult } from '../components/agent/kbModel'

async function call<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal) {
  const session = readBreastSession()
  if (session?.localDemo || session?.access_token?.startsWith('demo-fallback-')) throw new Error(kbDemo)
  try {
    return await breastApi<T>('/kb' + path, method, body, signal)
  } catch (failure) {
    signal?.throwIfAborted()
    const { status, code } = (failure || {}) as { status?: number; code?: string }
    throw Object.assign(new Error(kbError({ status, code })), { status, code })
  }
}

type Filter = { scope?: KbScope; q?: string; limit?: number; offset?: number; tag?: string; source_type?: KbSourceType }
export function fetchKbDocuments({ scope, q, limit, offset, tag, source_type }: Filter = {}) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries({ scope, q, limit, offset, tag, source_type })) {
    if (value !== undefined) params.set(key, String(value))
  }
  return call<{ items: KbDocument[]; total: number }>('/documents' + (params.size ? '?' + params : ''))
}
export const fetchKbDocument = (id: string) => call<KbDocument>('/documents/' + encodeURIComponent(id))
export const fetchKbInsights = () => call<KbInsights>('/insights')
export type KbPatch = Partial<Pick<KbDocument, 'title' | 'scope' | 'tags'>> & { content?: string; confirm_no_phi: true }
export const updateKbDocument = (id: string, body: KbPatch) =>
  call<KbDocument>('/documents/' + encodeURIComponent(id), 'PATCH', body)
export const deleteKbDocument = (id: string) =>
  call<{ deleted: boolean; doc_id: string }>('/documents/' + encodeURIComponent(id), 'DELETE', { confirm_no_phi: true })
type Create = { title?: string; scope: KbScope; tags: string[]; confirm_no_phi: true }
export const addKbNote = (body: Create & { title: string; content: string }) =>
  call<KbDocument>('/documents/note', 'POST', body)
export const addKbFile = (body: Create & { filename: string; content_base64: string }, signal?: AbortSignal) =>
  call<KbDocument>('/documents/file', 'POST', body, signal)
export const addKbUrl = (body: Create & { url: string }) => call<KbDocument>('/documents/url', 'POST', body)
export const searchKb = (body: { query: string; scopes?: KbScope[]; limit?: number }) =>
  call<KbSearchResult>('/search', 'POST', body)

export async function uploadKbFiles(files: File[], base: Create, signal?: AbortSignal) {
  const token = readBreastSession()?.access_token
  const active = () => !signal?.aborted && token && token === readBreastSession()?.access_token
  const failures: string[] = []
  for (const [index, file] of files.entries()) {
    try {
      if (!active()) throw new Error('上传已中止，请重新确认登录身份')
      const content_base64 = await fileBase64(file, signal)
      if (!active()) throw new Error('上传已中止，请重新确认登录身份')
      await addKbFile({ ...base, filename: file.name, content_base64 }, signal)
    } catch (error) {
      if (signal?.aborted) return { success: index - failures.length, notice: '已取消上传' }
      failures.push(file.name + '：' + (error as Error).message)
      if (!active() || (error as { status?: number }).status === 401) {
        for (const rest of files.slice(index + 1)) failures.push(rest.name + '：未上传')
        break
      }
    }
  }
  const success = files.length - failures.length
  const reason = failures.length ? '（' + failures.join('、') + '）' : ''
  return { success, notice: `成功 ${success} 份，失败 ${failures.length} 份${reason}` }
}

export function fileError(file: File) {
  if (!/\.(pdf|docx|md|markdown|txt)$/i.test(file.name)) return kbError({ code: 'KB_UNSUPPORTED_FILE' })
  if (file.size > 2 * 1024 * 1024) return kbError({ code: 'KB_FILE_TOO_LARGE' })
  if (!file.size || file.name.length > 200) return '文件为空或文件名过长'
  return ''
}
export async function fileBase64(file: File, signal?: AbortSignal) {
  if (signal?.aborted) throw new Error('已取消上传')
  const error = fileError(file)
  if (error) throw new Error(error)
  const reader = new FileReader()
  const abort = () => reader.abort()
  signal?.addEventListener('abort', abort, { once: true })
  return new Promise<string>((resolve, reject) => {
    reader.onload = () => resolve(String(reader.result).split(',')[1])
    reader.onabort = () => reject(new Error('已取消上传'))
    reader.onerror = () => reject(new Error('文件读取失败'))
    reader.readAsDataURL(file)
  }).finally(() => signal?.removeEventListener('abort', abort))
}
